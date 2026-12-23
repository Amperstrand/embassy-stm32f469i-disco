#!/usr/bin/env python3
"""The camera tools against images whose truth is known.

Two kinds of input, neither needing a camera:

- the host's own renders of the measuring cards (`hil-screens`, drawn by the code that
  drives the panel). They are a perfect input: a measure that gets one wrong is the
  measure's fault, and no camera's.
- photographs made here from those renders: a card standing at a known place in a dark
  frame, through the kind of homography the tools undo, blurred and made noisy. The
  geometry — reading the panel's frame off the `edges` card, taking the tilt out — is
  then checked against where the photograph was told to put things.

    cargo run -p hil-screens --features std --example render
    python -m unittest discover -s tools/panel-cam/tests

What this does not see: a real lens (its distortion away from the centre), a real
sensor's noise and demosaicing, and the panel's own scan. Those are the camera's, and
the bench measures them when it has one.

(Why this file exists: on 2026-12-22 the tools were run on the renders for the first
time, and the grating period read 4 px for the 8 and 16 tiles of a flawless card.)
"""
import functools
import json
import os
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(os.path.dirname(TOOLS))
sys.path.insert(0, TOOLS)
import panelbench as pb  # noqa: E402
import panelmeasure as pm  # noqa: E402

PANEL_W, PANEL_H = pm.PANEL_W, pm.PANEL_H
RENDERS = os.path.join(ROOT, "hil-screens", "target", "screens")
# The panel's corners as the rectified image has them, clockwise from the top left.
RECT = [(0, 0), (PANEL_W - 1, 0), (PANEL_W - 1, PANEL_H - 1), (0, PANEL_H - 1)]
CARDS = ("white", "black", "red", "green", "blue", "grey16", "ramps", "rulerx", "rulery",
         "gratings", "edges", "checker8", "bars", "corner", "text")


def render_path(card):
    return os.path.join(RENDERS, "bench-%s.ppm" % card)


def render(card):
    path = render_path(card)
    if not os.path.exists(path):
        raise FileNotFoundError("%s is not there: `cargo run -p hil-screens --features std --example render` writes it" % path)
    return Image.open(path).convert("RGB")


def as_array(card):
    return np.asarray(render(card)).astype(float)


def photo_of(card, quad, canvas, blur=1.0, noise=2.0, seed=7):
    """A photograph as `_make_photo` makes it; one asked for twice is made once."""
    flat = np.round(np.asarray(quad, dtype=float), 6).ravel().tolist()
    return _make_photo(card, tuple(zip(flat[0::2], flat[1::2], strict=True)), canvas, blur, noise, seed)


@functools.lru_cache(maxsize=None)
def _make_photo(card, quad, canvas, blur, noise, seed):
    quad = np.array(quad, dtype=float)
    """The render of `card` as a camera above the bench could photograph it: standing at
    `quad` (its four corners, clockwise from the top left) in a dark frame `canvas` pixels
    wide and high, through a homography, then blurred by `blur` and with noise of `noise`
    levels added. The card, where it was put, and nothing else in the frame.

    The card is first laid on a black sheet four pixels larger every way, so that its outer
    line — the panel's own first row — has dark on both sides as it does on the bench. It is
    resampled by the tools' own `warp`, which places a pixel where it is told to: not by
    PIL's `transform`, which is out by a fraction of a pixel that depends on the position
    (see `test_pil_s_transform_places_a_line_by_the_fraction_of_its_position`)."""
    sheet = Image.new("RGB", (PANEL_W + 8, PANEL_H + 8), (0, 0, 0))
    sheet.paste(render(card), (4, 4))
    coeffs = pm.homography([(x + 4, y + 4) for x, y in RECT], quad)  # the photo's pixels onto the sheet
    img = Image.fromarray(np.clip(np.rint(pm.warp(np.asarray(sheet).astype(float), coeffs, canvas)), 0, 255).astype(np.uint8))
    if blur:
        img = img.filter(ImageFilter.GaussianBlur(blur))
    rng = np.random.default_rng(seed)
    a = np.asarray(img).astype(float) + rng.normal(0.0, noise, (canvas[1], canvas[0], 3))
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def tilted_quad(cx, cy, w, h, turn_deg=1.5, taper=0.97):
    """A rectangle `w` by `h` pixels about (cx, cy) as a tilted camera sees it: turned by
    `turn_deg`, its top edge `taper` times as long as its bottom. Clockwise from the top
    left."""
    local = np.array([[-w / 2 * taper, -h / 2], [w / 2 * taper, -h / 2], [w / 2, h / 2], [-w / 2, h / 2]])
    t = np.radians(turn_deg)
    turn = np.array([[np.cos(t), -np.sin(t)], [np.sin(t), np.cos(t)]])
    return local @ turn.T + np.array([cx, cy])


class TheMeasuresOnTheRenders(unittest.TestCase):
    """A flawless card in, the truth out: whatever a measure says of its own render."""

    def test_every_card_has_its_render(self):
        for card in CARDS:
            self.assertEqual(render(card).size, (PANEL_W, PANEL_H), card)

    def test_flat_cards(self):
        for card, rgb in (("white", (255, 255, 255)), ("red", (255, 0, 0)), ("green", (0, 255, 0)), ("blue", (0, 0, 255)), ("black", (0, 0, 0))):
            got = pb.flat(as_array(card))
            self.assertEqual(got["median_rgb"], list(rgb), card)
            self.assertEqual(got["min_over_centre"], got["max_over_centre"], card)

    def test_the_grey_ramp_is_the_codes_and_a_straight_line(self):
        got = pb.grey_ramp(as_array("grey16"))
        self.assertEqual(got["rows"], [float(i * 17) for i in range(16)])
        self.assertTrue(got["monotonic"])
        self.assertEqual(got["smallest_step"], got["largest_step"])
        self.assertEqual(got["first_over_black"], 17.0)
        self.assertAlmostEqual(got["gamma"], 1.0, places=2)  # the code value is the light, straight

    def test_the_colour_ramps_rise_in_their_own_channel_only(self):
        got = pb.ramps(as_array("ramps"))
        for name, full in (("red", [255, 0, 0]), ("green", [0, 255, 0]), ("blue", [0, 0, 255])):
            self.assertEqual(got[name]["full"], full, name)
            self.assertEqual(got[name]["others_over_main"], 0.0, name)
            self.assertTrue(got[name]["step_is_monotonic"], name)

    def test_every_ruler_tick_is_where_it_was_drawn(self):
        for axis, n in (("x", 24), ("y", 40)):
            got = pb.ruler(as_array("ruler" + axis), axis)
            self.assertEqual((got["ticks_found"], got["ticks_drawn"], got["ticks_seen"]), (n, n, n), axis)
            self.assertEqual((got["mean_error_px"], got["max_error_px"]), (0.0, 0.0), axis)

    def test_each_grating_is_seen_at_its_own_period_and_fully_modulated(self):
        got = pb.gratings(as_array("gratings"))
        self.assertEqual([(g["direction"], g["pitch_px"]) for g in got],
                         [(d, p) for p in (2, 4, 8, 16) for d in ("across", "down")])
        for g in got:
            self.assertAlmostEqual(g["period_seen_px"], g["pitch_px"], delta=0.05, msg=g)
            self.assertEqual(g["modulation"], 1.0, g)

    def test_a_line_train_has_a_flat_spectrum_so_the_tallest_bin_is_not_the_period(self):
        # Why the test above is needed: one-pixel lines every 8 samples, 220 samples long.
        profile = np.zeros(220)
        profile[::8] = 255.0
        k = int(np.abs(np.fft.rfft(profile - profile.mean()))[1:].argmax()) + 1
        self.assertAlmostEqual(220 / k, 4.0, places=6)  # a harmonic, exactly in the window
        self.assertAlmostEqual(pb.period(profile), 8.0, places=1)
        for pitch, n in ((2, 220), (4, 220), (8, 220), (16, 220), (8, 80), (16, 80), (3, 100), (5, 101), (24, 220)):
            profile = np.zeros(n)
            profile[::pitch] = 255.0
            self.assertAlmostEqual(pb.period(profile), float(pitch), delta=0.05, msg=(pitch, n))

    def test_the_edges_card_has_its_line_on_the_first_and_last_row_and_column(self):
        got = pb.edges(as_array("edges"))
        self.assertEqual(got["background"], 0.0)
        self.assertEqual(got["top_rows_0_1_2"], [255.0, 0.0, 0.0])
        self.assertEqual(got["bottom_rows_797_798_799"], [0.0, 0.0, 255.0])
        self.assertEqual(got["left_cols_0_1_2"], [255.0, 0.0, 0.0])
        self.assertEqual(got["right_cols_477_478_479"], [0.0, 0.0, 255.0])
        self.assertEqual(got["line_10_in_top_9_10_11"], [0.0, 255.0, 0.0])
        self.assertEqual(got["line_10_in_left_9_10_11"], [0.0, 255.0, 0.0])

    def test_the_checkerboard_is_two_values_everywhere(self):
        got = pb.checker(as_array("checker8"))
        self.assertEqual(got["cell_contrast"], 1.0)
        self.assertEqual(got["mean_abs_neighbour_diff"], 255.0)

    def test_the_bars_are_named_in_the_drawn_order(self):
        got = pb.bars(as_array("bars"))
        self.assertTrue(got["as_drawn"], got["order"])
        self.assertEqual(got["order"], list(pb.BARS))
        self.assertEqual(got["chroma"][0], [0.333, 0.333, 0.333])  # white: no cast

    def test_the_corner_mark_is_where_it_was_drawn(self):
        got = pb.corner(as_array("corner"))
        self.assertEqual(got["mark_centre"], [69.5, 69.5])  # pixels 40..100: their centre
        self.assertEqual(got["area_px"], got["drawn_area"])

    def test_the_text_card_agrees_with_its_render_to_the_pixel(self):
        got = pb.text(as_array("text"), render_path("text"))
        self.assertEqual(got["shift_of_panel_px"], [0, 0])
        self.assertEqual(got["correlation"], 1.0)

    def test_every_card_is_measured_and_written_up(self):
        # The report names a row for every card; a measure that returns nothing is a card
        # the camera showed for nothing.
        with tempfile.TemporaryDirectory() as d:
            rig = os.path.join(d, "rig.json")
            pm.save_quad(RECT, rig, 0, False, "the renders are their own photographs")
            for card in CARDS:
                render(card).save(os.path.join(d, "01-rgb888_%s.png" % card))
            pb.RIG = pb.Rig(rig)
            results = {"rig": {"roll": 0, "mirror": False, "corners": RECT}, "rgb888": {"photographs": len(CARDS), "cards": {}}}
            for card in CARDS:
                results["rgb888"]["cards"][card] = pb.measure(os.path.join(d, "01-rgb888_%s.png" % card), card, os.path.join(RENDERS, "bench-%s.ppm" % card))
            self.assertEqual(json.loads(json.dumps(results))["rgb888"]["cards"]["rulerx"]["mean_error_px"], 0.0)
            table = pb.markdown(results)
            for card in CARDS:
                self.assertIn("| %s | " % card, table, "the report has no row for %s" % card)
            self.assertIn("| checker8 | cell contrast | 1.0 |", table)
            self.assertIn("| gratings | modulation, across, 8 px | 1.00 (period 8.0) |", table)


class TheFrameOnPhotographs(unittest.TestCase):
    """The panel's frame read off a photograph, and the tilt taken out again."""

    ZOOMS = ((1.3, (1920, 1440)), (3.4, (2200, 3200)))  # camera pixels to the panel's one; the frame

    def test_the_homography_puts_the_rectangle_on_the_quad(self):
        quad = tilted_quad(900, 1200, 620, 1040)
        coeffs = pm.homography([tuple(p) for p in quad], RECT)
        for (x, y), (u, v) in zip(RECT, quad, strict=False):
            a, b, c, d, e, f, g, h = coeffs
            w = g * x + h * y + 1
            self.assertAlmostEqual((a * x + b * y + c) / w, u, places=6)
            self.assertAlmostEqual((d * x + e * y + f) / w, v, places=6)

    def test_a_rectangle_turned_eight_ways(self):
        quad = [(0, 0), (1, 0), (1, 1), (0, 1)]
        self.assertEqual(pm.turned(quad, 1, False), [(1, 0), (1, 1), (0, 1), (0, 0)])
        self.assertEqual(pm.turned(quad, 0, True), [(0, 1), (1, 1), (1, 0), (0, 0)])
        orders = {tuple(pm.turned(quad, r, m)) for r in range(4) for m in (False, True)}
        self.assertEqual(len(orders), 8)

    def test_the_lit_rectangle_is_found(self):
        canvas = (1920, 1440)
        quad = tilted_quad(canvas[0] * 0.5, canvas[1] * 0.5, 624, 1040, turn_deg=0.0, taper=1.0)
        corners, frac = pm.find_panel(photo_of("white", quad, canvas))
        self.assertIsNotNone(corners)
        # on a grid of 12-pixel cells: each corner within a cell and a half of where it was put
        self.assertLess(np.abs(np.array(corners) - quad).max(), 18.0, corners)
        self.assertAlmostEqual(frac, 624 * 1040 / (canvas[0] * canvas[1]), delta=0.02)

    def test_the_frame_s_corners_are_where_the_photograph_put_them(self):
        for zoom, canvas in self.ZOOMS:
            quad = tilted_quad(canvas[0] * 0.5, canvas[1] * 0.5, PANEL_W * zoom, PANEL_H * zoom)
            quad = quad + np.array([0.37, -0.29])  # awkward fractions: a corner read to the whole pixel is off by up to half of one
            found = pm.frame_quad(photo_of("edges", quad, canvas))
            self.assertIsNotNone(found, (zoom, canvas))
            off = float(np.abs(np.array(found) - quad).max())
            self.assertLess(off, 0.05, "zoom %.1f: the corners %s against %s" % (zoom, found, quad.tolist()))

    def test_pil_s_transform_places_a_line_by_the_fraction_of_its_position(self):
        # One bright sample, magnified, landed at fractions of a pixel: where its light ends
        # up against where it was put. PIL's `transform` takes the same eight coefficients as
        # `warp`; this is why `rectify` does not use it (Pillow 10.2: out by 0.08 to 0.20
        # at 1.3 times, by more than a pixel at 3.4). `warp` is checked exactly, against the
        # kernel itself: a centroid of samples would be off by the sampling, not the sampler.
        src = np.array([[0.0] * 50 + [255.0] + [0.0] * 77])[:, :, None]  # one row, one channel
        xs = np.arange(240, dtype=float)

        def kernel(d):  # Catmull-Rom: what a cubic reconstruction makes of one sample
            d = np.abs(d)
            return np.where(d < 1, 1.5 * d ** 3 - 2.5 * d ** 2 + 1.0, np.where(d < 2, 0.5 * (2 - d) ** 3 - 0.5 * (2 - d) ** 2, 0.0))

        for zoom in (1.3, 3.4):
            by_pil = []
            for frac in (0.0, 0.25, 0.37, 0.5, 0.75):
                c = 50 - (60 + frac) / zoom  # u = x/zoom + c: the sample lands where x is 60 + frac
                coeffs = (1 / zoom, 0, c, 0, 1, 0, 0, 0)
                ours = pm.warp(src, coeffs, (240, 1))[0, :, 0]
                self.assertLess(float(np.abs(ours - 255.0 * kernel((xs - 60 - frac) / zoom)).max()), 1e-6, (zoom, frac))
                pil = np.asarray(Image.fromarray(src.astype(np.uint8)[:, :, 0]).transform((240, 1), Image.PERSPECTIVE, coeffs, Image.BICUBIC)).astype(float)[0]
                v = pil[45:76]
                w = v - v.min()
                by_pil.append(45 + float((w * np.arange(len(w))).sum() / w.sum()) - (60 + frac))
            if zoom == 1.3:
                self.assertTrue(0.05 < max(abs(e) for e in by_pil) < 0.3, by_pil)
            else:
                self.assertGreater(max(abs(e) for e in by_pil), 0.5, by_pil)

    def test_warp_round_trips_and_bilinear_conserves_a_line_s_light(self):
        a = np.asarray(render("text")).astype(float)
        quad = tilted_quad(960, 1200, 624, 1040)
        photo = pm.warp(a, pm.homography(RECT, quad), (1920, 2400))
        back, _ = pm.rectify(Image.fromarray(np.clip(np.rint(photo), 0, 255).astype(np.uint8)), [tuple(p) for p in quad])
        # sharp text through two cubic resamplings: not the same pixels, but the same picture
        corr = float(np.corrcoef(pb.lum(np.asarray(back).astype(float))[200:660, 20:460].ravel(), pb.lum(a)[200:660, 20:460].ravel())[0, 1])
        self.assertGreater(corr, 0.98, corr)
        self.assertEqual(pm.shift(render("text"), back)[:2], (0, 0))

    def centre_of_light(self, line1d, at, half=6):
        """Where a line's light is centred along a row or column, by a way of the reader's
        own none: midway between where it rises through half its height and where it falls
        through it. (A mean of all the light is no check: the tails carry the noise, and the
        answer moved by three tenths of a pixel with the window.)"""
        v = line1d[at - half:at + half + 1].astype(float)
        v = v - (v[0] + v[-1]) / 2.0  # the dark on either side
        mid, i = v.max() / 2.0, int(v.argmax())
        left = i  # out to where it has risen through half its height
        while left > 0 and v[left] > mid:
            left -= 1
        right = i  # and to where it has fallen through it
        while right < len(v) - 1 and v[right] > mid:
            right += 1
        rise = left + (mid - v[left]) / (v[left + 1] - v[left])
        fall = right - 1 + (v[right - 1] - mid) / (v[right - 1] - v[right])
        return at - half + (rise + fall) / 2.0

    def test_the_frame_s_sides_are_the_lines_centres_of_light(self):
        # The reader against the photograph, without the corners: each fitted side against the
        # centre of the line's own light where that side crosses the middle of the card.
        for zoom, canvas in self.ZOOMS:
            quad = tilted_quad(canvas[0] * 0.5, canvas[1] * 0.5, PANEL_W * zoom, PANEL_H * zoom) + np.array([0.37, -0.29])
            photo = photo_of("edges", quad, canvas)
            found = np.array(pm.frame_quad(photo), dtype=float)
            lum = pm.luminance(np.asarray(photo.convert("RGB")).astype(float)) / 10000
            tl, tr, br, bl = found
            xm, ym = canvas[0] // 2, canvas[1] // 2
            on_top = tl[1] + (tr[1] - tl[1]) * (xm - tl[0]) / (tr[0] - tl[0])
            on_bottom = bl[1] + (br[1] - bl[1]) * (xm - bl[0]) / (br[0] - bl[0])
            on_left = tl[0] + (bl[0] - tl[0]) * (ym - tl[1]) / (bl[1] - tl[1])
            on_right = tr[0] + (br[0] - tr[0]) * (ym - tr[1]) / (br[1] - tr[1])
            got = (self.centre_of_light(lum[:, xm], round(on_top)) - on_top, self.centre_of_light(lum[:, xm], round(on_bottom)) - on_bottom,
                   self.centre_of_light(lum[ym, :], round(on_left)) - on_left, self.centre_of_light(lum[ym, :], round(on_right)) - on_right)
            # Seen (2026-12-23): within 0.06 at both zooms. Two estimators of a blurred,
            # noisy line's place need not agree closer than that.
            self.assertLess(max(abs(g) for g in got), 0.1, (zoom, got))

    def test_what_the_frame_costs_the_rulers(self):
        # The frame read off one photograph, used to straighten another: the rulers are then
        # read to a tenth of a pixel of where they were drawn, or the frame is off.
        for zoom, canvas in self.ZOOMS:
            quad = tilted_quad(canvas[0] * 0.5, canvas[1] * 0.5, PANEL_W * zoom, PANEL_H * zoom)
            quad = quad + np.array([0.37, -0.29])
            edges = photo_of("edges", quad, canvas)
            found = pm.frame_quad(edges)
            self.assertIsNotNone(found, zoom)
            for axis in ("x", "y"):
                rect, _ = pm.rectify(photo_of("ruler" + axis, quad, canvas), found)
                got = pb.ruler(np.asarray(rect).astype(float), axis)
                self.assertEqual(got["ticks_found"], got["ticks_drawn"], (zoom, axis, got))
                self.assertLess(abs(got["mean_error_px"]), 0.1, (zoom, axis, got))
                self.assertLess(got["max_error_px"], 0.2, (zoom, axis, got))

    def test_the_edges_card_comes_back_with_its_lines_on_the_border(self):
        zoom, canvas = self.ZOOMS[0]
        quad = tilted_quad(canvas[0] * 0.5, canvas[1] * 0.5, PANEL_W * zoom, PANEL_H * zoom)
        rect, _ = pm.rectify(photo_of("edges", quad, canvas), [tuple(p) for p in quad])
        got = pb.edges(np.asarray(rect).astype(float))
        self.assertGreater(got["top_rows_0_1_2"][0], 100.0, got)
        self.assertGreater(got["bottom_rows_797_798_799"][2], 100.0, got)
        self.assertGreater(got["left_cols_0_1_2"][0], 100.0, got)
        self.assertGreater(got["right_cols_477_478_479"][2], 100.0, got)
        self.assertLess(got["top_rows_0_1_2"][2], 25.0, got)
        self.assertLess(got["background"], 8.0, got)
        self.assertGreater(got["line_10_in_top_9_10_11"][1], 100.0, got)

    def test_a_shift_is_found_and_none_is_none(self):
        a = render("text")
        self.assertEqual(pm.shift(a, a)[:2], (0, 0))
        moved = Image.fromarray(np.roll(np.asarray(a), (3, 5), axis=(0, 1)))  # down 3, right 5
        dx, dy, peak = pm.shift(a, moved)
        self.assertEqual((dx, dy), (-5, -3))  # it must move up 3 and left 5 to lie on the original
        self.assertGreater(peak, 20.0)

    def test_the_high_pass_keeps_the_edges_and_drops_the_flat(self):
        flat = np.full((40, 50), 7.0)
        self.assertLess(np.abs(pm.highpass(flat)).max(), 1e-9)
        step = np.where(np.arange(50) < 25, 0.0, 200.0) * np.ones((40, 1))
        hp = pm.highpass(step)
        self.assertLess(hp[:, 24].max(), -50.0)  # the dark side, pulled below zero
        self.assertGreater(hp[:, 25].min(), 50.0)  # the bright side, pushed above
        self.assertLess(np.abs(hp[:, 0]).max(), 1e-9)  # far from the edge: nothing

    def test_the_channels_are_named(self):
        ref = render("ramps")
        self.assertEqual(pm.channel_order(ref, ref)[0], "RGB")
        r, g, b = ref.split()
        # the name lists the photo's channels by the expected one each matches
        for merged, name in (((b, r, g), "BRG"), ((g, b, r), "GBR"), ((r, b, g), "RBG"), ((g, r, b), "GRB")):
            self.assertEqual(pm.channel_order(Image.merge("RGB", merged), ref)[0], name, name)

    def test_the_upright_way_is_found_among_the_eight(self):
        canvas, zoom = (1920, 1440), 1.3
        upright = tilted_quad(canvas[0] * 0.5, canvas[1] * 0.5, PANEL_W * zoom, PANEL_H * zoom)
        for roll in range(4):
            # the panel lying a quarter-turn round: its own top-left corner is where the
            # rectangle's corner `roll` is. The frame is given as frame_quad gives it, in the
            # picture's order, and `roll` is how far round the panel is found to be.
            lying = np.roll(upright, -roll, axis=0)
            photo = photo_of("text", lying, canvas)
            best = pm.orient(photo, [tuple(p) for p in upright], render("text"))
            self.assertEqual((best[1], best[2]), (roll, False), roll)
            self.assertGreater(best[0], 0.8, roll)  # a blur of one camera pixel takes the rest


if __name__ == "__main__":
    unittest.main()
