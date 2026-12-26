"""A camera above the panel, with nothing on the bench: any card, in any rig.

The one place the tests make a photograph. A card — one of the host's renders, or any
image of the panel's size — is put at a known place in a dark frame, through the kind of
homography the tools undo, and then what a real rig adds to it is added: the camera's
exposure and colour gains, a lens that is darker at the edges, the bench light's glare on
the panel, something standing in front of the panel, LEDs beside it, noise, blur and
JPEG. Every one of those is a number the caller chooses, so a test knows the truth: where
the panel was put, what covers it, where the LEDs are.

    cargo run -p hil-screens --features std --example render
    python -m unittest discover -s tools/panel-cam/tests

What this does not know: a real lens's distortion away from the centre, a real sensor's
noise and demosaicing, and the panel's own scan. Those are the camera's, and the bench
measures them when it has one (`fixtures/` holds its photographs, for the tests that need
the real thing).
"""
import functools
import io
import os
import sys

import numpy as np
from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(os.path.dirname(TOOLS))
sys.path.insert(0, TOOLS)
import panelmeasure as pm  # noqa: E402

PANEL_W, PANEL_H = pm.PANEL_W, pm.PANEL_H
RENDERS = os.path.join(ROOT, "hil-screens", "target", "screens")
# The panel's corners as the rectified image has them, clockwise from the top left.
RECT = [(0, 0), (PANEL_W - 1, 0), (PANEL_W - 1, PANEL_H - 1), (0, PANEL_H - 1)]
# The bench's own photographs, and the frame they were taken in: the phone's, 1920x1440, at half scale.
FIXTURES = os.path.join(HERE, "fixtures")


def render_path(card):
    return os.path.join(RENDERS, "bench-%s.ppm" % card)


def render(card):
    """The host's render of a measuring card, at the panel's size."""
    path = render_path(card)
    if not os.path.exists(path):
        raise FileNotFoundError("%s is not there: `cargo run -p hil-screens --features std --example render` writes it" % path)
    return Image.open(path).convert("RGB")


def tilted_quad(cx, cy, w, h, turn_deg=1.5, taper=0.97):
    """A rectangle `w` by `h` pixels about (cx, cy) as a tilted camera sees it: turned by
    `turn_deg`, its top edge `taper` times as long as its bottom. Clockwise from the top
    left."""
    local = np.array([[-w / 2 * taper, -h / 2], [w / 2 * taper, -h / 2], [w / 2, h / 2], [-w / 2, h / 2]])
    t = np.radians(turn_deg)
    turn = np.array([[np.cos(t), -np.sin(t)], [np.sin(t), np.cos(t)]])
    return local @ turn.T + np.array([cx, cy])


def turned_quad(quad, roll):
    """The same panel as a camera turned a quarter turn sees it: `roll` of these is a
    quarter turn, and the corners come back clockwise from the one with the least x + y,
    the order the tools find them in."""
    q = [tuple(p) for p in np.asarray(quad, dtype=float)]
    q = q[-roll:] + q[:-roll] if roll else q
    k = int(np.argmin([x + y for x, y in q]))
    return np.array(q[k:] + q[:k])


def _blob(sheet, x, y, rx, ry, level):
    """A soft round highlight on the sheet, panel pixels: level at the centre, gone at the edge."""
    x0, x1 = max(0, int(x - 3 * rx)), min(sheet.shape[1], int(x + 3 * rx) + 1)
    y0, y1 = max(0, int(y - 4 - 3 * ry)), min(sheet.shape[0], int(y + 4 + 3 * ry) + 1)
    if x0 >= x1 or y0 >= y1:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1]
    g = np.exp(-(((xx - 4 - x) / rx) ** 2 + ((yy - 4 - y) / ry) ** 2))
    sheet[y0:y1, x0:x1] += (level * g)[..., None]


def photo_of(card, quad, canvas, blur=1.0, noise=2.0, seed=7, exposure=1.0, gains=(1.0, 1.0, 1.0), vignette=0.0,
             lift=0.0, ambient=0.0, glare=None, occluders=(), leds=(), jpeg=None):
    """A photograph; one asked for twice is made once.

    `card` is a measuring card's name or an image of the panel's size; `quad` its four corners
    in the photograph, clockwise from the top left (None for no panel in the frame: the LEDs'
    photographs). `canvas` is the photograph's (width, height).

    exposure multiplies the panel; gains each of its channels; vignette is how much darker
    (0 to 1) the panel's corners are than its centre; lift is added to the panel's black (a
    backlight's bleed); ambient is added to everything in the frame. glare is (x, y, rx, ry,
    level) of one highlight in panel pixels. occluders are (x0, y0, x1, y1) boxes in panel
    pixels that something in front of the panel hides: they show (16, 16, 16), whatever the
    panel draws under them. leds are (x, y, r, (r, g, b)) discs in photograph pixels, drawn
    over the frame. jpeg, if a quality, is what the photograph went through.
    """
    args = (blur, noise, seed, exposure, tuple(gains), vignette, lift, ambient, glare, tuple(tuple(o) for o in occluders),
            tuple(leds), jpeg)
    if isinstance(card, str):
        flat = None if quad is None else tuple(np.round(np.asarray(quad, dtype=float), 6).ravel().tolist())
        return _make_photo(card, flat, canvas, *args)
    return _shoot(np.asarray(card.convert("RGB")), quad, canvas, *args)


@functools.lru_cache(maxsize=256)
def _make_photo(card, flat, canvas, *args):
    return _shoot(np.asarray(render(card)), None if flat is None else tuple(zip(flat[0::2], flat[1::2], strict=True)), canvas, *args)


def _shoot(card, quad, canvas, blur, noise, seed, exposure, gains, vignette, lift, ambient, glare, occluders, leds, jpeg):
    sheet = np.zeros((PANEL_H + 8, PANEL_W + 8, 3), dtype=float) + ambient
    if quad is not None:
        # The card is laid on a black sheet four pixels larger every way, so that its outer line — the panel's own
        # first row — has dark on both sides as it does on the bench.
        sheet[4:-4, 4:-4] = card * exposure * np.array(gains) + lift
        if vignette:
            yy, xx = np.mgrid[0:PANEL_H, 0:PANEL_W]
            r2 = ((xx - PANEL_W / 2) / (PANEL_W / 2)) ** 2 + ((yy - PANEL_H / 2) / (PANEL_H / 2)) ** 2
            sheet[4:-4, 4:-4] *= (1.0 - vignette * np.clip(r2 / 2, 0, 1))[..., None]
        if glare is not None:
            _blob(sheet, *glare)
        for x0, y0, x1, y1 in occluders:
            sheet[4 + int(y0):4 + int(y1), 4 + int(x0):4 + int(x1)] = (16.0, 16.0, 16.0)
        # Resampled by the tools' own `warp`, which places a pixel where it is told to: not by PIL's
        # `transform`, which is out by a fraction of a pixel that depends on the position.
        coeffs = pm.homography([(x + 4, y + 4) for x, y in RECT], quad)  # the photo's pixels onto the sheet
        img = pm.warp(sheet, coeffs, canvas)
    else:
        img = np.zeros((canvas[1], canvas[0], 3)) + ambient
    for x, y, r, rgb in leds:
        yy, xx = np.mgrid[0:canvas[1], 0:canvas[0]]
        img += (np.array(rgb, dtype=float) / 255.0)[None, None, :] * np.clip(r + 0.5 - np.hypot(xx - x, yy - y), 0, 1)[..., None] * 255.0
    out = Image.fromarray(np.clip(np.rint(img), 0, 255).astype(np.uint8))
    if blur:
        out = out.filter(ImageFilter.GaussianBlur(blur))
    rng = np.random.default_rng(seed)
    a = np.asarray(out).astype(float) + rng.normal(0.0, noise, (canvas[1], canvas[0], 3))
    out = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    if jpeg:
        buf = io.BytesIO()
        out.save(buf, format="JPEG", quality=jpeg)
        out = Image.open(io.BytesIO(buf.getvalue()))
        out.load()
    return out
