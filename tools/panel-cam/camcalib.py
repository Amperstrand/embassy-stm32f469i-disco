#!/usr/bin/env python3
"""camcalib — the rig file, found from the calibration cards, in any rig.

    python3 camcalib.py WHITE.jpg EDGES.jpg [CORNER.jpg] --quad rig.json [--roll N]
                                  [--black BLACK.jpg] [--led NAME ON.jpg OFF.jpg ...]
                                  [--work 1400] [--px-per-panel S]

The white card and the black card, subtracted, give the part of the panel the camera can
actually see: what changes between the two photographs is the panel, and what does not is
the bench — a light's reflection on the glass, a part of the harness standing in front of
it. The corners come from that region's four sides, each read on its own: a line fitted
where the side is seen; where the photograph cuts it off, or something hides it, a line
parallel to the side across the panel, where the panel's own 5:3 puts it. The `edges`
card's outer line — the panel's first and last row and column — gives the corners to a
hundredth of a pixel where the whole panel is in view. The `corner` card's one mark says
which way is upright (a camera cannot see the panel mirrored, so that is not tried:
2026-12-21). Each LED is found from a photograph with it lit against one with it dark.

The rig file the older tools read still reads: `corners`, `roll`, `mirror`. Added:
`visible` and `mask` — what share of the panel is seen, and which of its pixels, as a PNG
beside the rig file, white where the panel can be seen — `sides` and `extent` (how each
side and each dimension was read), `px_per_panel`, and `leds`.

The rig moves between sessions, and within one: calibrate in every run, at the zoom the run
uses. The measuring cards are held twelve seconds each, so a calibration is four
photographs of them. Nothing here is calibrated in absolute units.

OpenCV does the geometry; of the camera tools only this one and `panelaudit` need it
(`pip install opencv-python-headless`).
"""
import argparse
import itertools
import json
import os
import sys

import cv2
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import panelmeasure as pm  # noqa: E402

PANEL = (pm.PANEL_W, pm.PANEL_H)
ASPECT = PANEL[0] / PANEL[1]
# How much of a side must be in the photograph for it to be read as itself, and how far
# from the panel's proportions the lit region's may lie to be taken for them.
SIDE_SEEN = 0.5
PROPORTIONS = 0.12
# How much of the panel's width the lit region is thinned by before its sides are taken: more than the
# width of anything beside the panel that its light reaches, and far less than the panel's own width.
OPENING = 0.16
# The `corner` card's mark is drawn at (40..100, 40..100); farther than this from there, it is not the mark.
MARK_TOLERANCE = 150
# Below Otsu's threshold, how dim a pixel joined to the panel's region may be and still be the panel's.
LOW = 0.6


class CalibrationError(Exception):
    """What the photographs did not say, in words."""


def gray(a):
    """Luminance of an RGB array, 0 to 255."""
    return a[..., 0] * 0.2126 + a[..., 1] * 0.7152 + a[..., 2] * 0.0722


def opened(path):
    return Image.open(path).convert("RGB")


def working(img, work=1400):
    """The photograph brought down until its longest side is `work` pixels: (the array, the
    scale). The geometry is found at that size, and the corners put back in the photograph's
    own pixels."""
    w, h = img.size
    s = min(1.0, work / max(w, h))
    if s == 1.0:
        return np.asarray(img), s
    return np.asarray(img.resize((round(w * s), round(h * s)), Image.BOX)), s


def lit_region(white, black=None):
    """Where the panel can be seen, as a mask of the largest region that is lit.

    With the black card: where the two photographs differ. What is the same in both — the
    bench, a reflection, something in front of the glass — is not the panel, and a highlight
    that has used up all of the white card's range is left out too: nothing can be read there.
    The threshold is Otsu's: the valley in the two photographs' difference. A lit panel
    lights what is around it — the bezel, the harness — to a quarter or a third of its own
    brightness, so the difference has the panel on one side of that valley and the halo it
    throws, with every reflection, on the other.

    Without the black card: where the white card is nearly as bright as its brightest
    pixel, as `panelmeasure.find_panel` has it — sound where the white card is not reflected
    beside itself, and a few per cent inside the panel's edge where the lens is darker at the
    corners.

    Returns (the mask, the panel's brightness as the two photographs differ), or (None, 0) where
    nothing is lit.
    """
    if black is not None:
        d = gray(white.astype(np.float32)) - gray(black.astype(np.float32))
    else:
        d = white.max(axis=2).astype(np.float32)
    level = float(np.percentile(d, 99.9))
    if level < 40:
        return None, 0.0
    if black is None:
        mask = (d > 0.92 * level).astype(np.uint8)
    else:
        # Otsu's threshold, kept between a third and four fifths of the panel's brightness: a panel that
        # fills little of the frame gives it few pixels to divide on.
        t, _ = cv2.threshold(np.clip(d / (level + 10) * 255, 0, 255).astype(np.uint8), 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
        mask = (d > min(max(t / 255, 0.35), 0.8) * level).astype(np.uint8)
    mask = cv2.morphologyEx(mask.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
    if n < 2:
        return None, level
    k = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    return (lab == k).astype(np.uint8), level


def _line(pts):
    """A line through points, the outliers carrying little weight: (a point on it, its direction)."""
    vx, vy, x0, y0 = cv2.fitLine(pts.astype(np.float32), cv2.DIST_HUBER, 0, 0.01, 0.01).ravel()
    return (float(x0), float(y0)), (float(vx), float(vy))


def _meet(a, b):
    (p, d), (q, e) = a, b
    t, _ = np.linalg.solve(np.array([[d[0], -e[0]], [d[1], -e[1]]]), np.array(q) - np.array(p))
    return [float(p[0] + t * d[0]), float(p[1] + t * d[1])]


def clockwise(points):
    """Four corners, clockwise in the photograph from the one with the least x + y — the order
    `panelmeasure.corners` gives, which the rig file's `roll` counts from."""
    p = np.array(points, dtype=float)
    c = p.mean(axis=0)
    order = np.argsort(np.arctan2(p[:, 1] - c[1], p[:, 0] - c[0]))
    p = p[order]
    k = int(np.argmin(p[:, 0] + p[:, 1]))
    return [[round(float(x), 3), round(float(y), 3)] for x, y in np.roll(p, -k, axis=0)]


def _join(poly, i):
    """The polygon with the edge `i` gone: its neighbours — the edges before it and after it —
    become one side where they are nearly parallel, and meet in a corner where they are not."""
    poly = np.asarray(poly, dtype=float)
    k = len(poly)
    a, b, c, d = poly[(i - 1) % k], poly[i], poly[(i + 1) % k], poly[(i + 2) % k]
    u, v = b - a, d - c
    if float(u @ v) / (np.linalg.norm(u) * np.linalg.norm(v)) > np.cos(np.radians(8)):
        corner = c + v * (float((a - c) @ v) / float(v @ v))  # on the second: where the first's line, through `a`, is closest
    else:
        m = np.array([u, -v])
        corner = b + u * np.linalg.solve(m, c - b)[0]
    return np.vstack([poly[:i], corner[None, :], poly[i + 2:]])


def _side(poly, i, thinned):
    """Side `i` of the polygon, as a line moved out from the panel's core by what was thinned away."""
    p, q = poly[i], poly[(i + 1) % len(poly)]
    d = (q - p) / np.linalg.norm(q - p)
    n = np.array([-d[1], d[0]])
    if n @ (p + q - 2 * poly.mean(axis=0)) < 0:
        n = -n  # out of the polygon
    return (tuple(p + thinned * n), tuple(d))


def _read(pts, line, shape, length):
    """What the lit region's boundary says of a line it may be the side of: `seen` when half or
    more of the side has the boundary along it, off the photograph's edge; `cut` when what is
    along it lies on that edge (the panel goes on beyond the photograph); else `hidden`."""
    h, w = shape
    p, d = np.array(line[0]), np.array(line[1])
    rel = pts - p
    along, across = rel @ d, rel @ np.array([-d[1], d[0]])
    sel = (np.abs(across) <= max(3.0, 0.004 * length)) & (along >= -0.05 * length) & (along <= 1.05 * length)
    on = pts[sel]
    seen = float((along[sel].max() - along[sel].min()) / length) if sel.any() else 0.0
    edge = float(np.mean((on[:, 0] <= 1) | (on[:, 0] >= w - 2) | (on[:, 1] <= 1) | (on[:, 1] >= h - 2))) if sel.any() else 1.0
    how = "cut" if edge >= 0.8 else "seen" if min(seen, 1.0) >= SIDE_SEEN and edge < 0.5 and len(on) >= 8 else "hidden"
    return {"how": how, "seen": round(min(seen, 1.0), 3), "on_edge": round(edge, 3), "points": on}


def quad_from_region(region, px_per_panel=None, aspect=ASPECT):
    """The panel's four corners from where it is lit, and how each of its sides was read.

    A lit panel lights what is around it, and a glossy edge beside it takes that light a long
    way: so the lit region is first opened — thinned from its edge by a sixth of the width its
    area says the panel has, which takes off anything narrower and leaves the panel's core —
    and the sides are the core's four sides, each moved back out by what was thinned away.
    They are read on their own, each from the boundary points of the lit region that lie
    within three pixels of it: a side is `seen` when half or more of it has that boundary
    along it, off the photograph's edge, `cut` when it lies on that edge (the panel goes on
    beyond the photograph), else `hidden` — a side with no boundary along it, as across a
    corner that something hides. A seen side is a line fitted to its points.

    Where both sides of one dimension are seen, that dimension is the distance between them
    and the other is had from the panel's proportions — so a panel cut off by the photograph's
    edge still rectifies whole. Where no dimension has both its sides seen, the outline's
    proportions are taken for the panel's where they are close, and otherwise `px_per_panel`
    (camera pixels to the panel's) is needed.

    Returns (the quad, what was read of each side, what was read of each dimension).
    Raises CalibrationError when the photographs do not say.
    """
    contours, _ = cv2.findContours(region, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    pts = max(contours, key=cv2.contourArea).reshape(-1, 2).astype(float)
    core, thinned = region, 0
    r = int(round(OPENING * np.sqrt(aspect * float(region.sum()))))
    if r >= 2:
        eroded = cv2.erode(region, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)))
        n, lab, stats, _ = cv2.connectedComponentsWithStats(eroded, 8)
        if n >= 2 and stats[1:, cv2.CC_STAT_AREA].max() >= 0.25 * float(region.sum()):
            k = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
            core, thinned = (lab == k).astype(np.uint8), r
    hull = cv2.convexHull(max(cv2.findContours(core, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], key=cv2.contourArea).reshape(-1, 1, 2).astype(np.float32))
    poly = cv2.approxPolyDP(hull, 0.01 * cv2.arcLength(hull, True), True).reshape(-1, 2).astype(float)
    if len(poly) < 4:
        raise CalibrationError("the lit region's outline has %d corners: not a panel" % len(poly))
    read = []
    while len(poly) > 4:
        read = [_read(pts, _side(poly, i, thinned), region.shape, float(np.linalg.norm(poly[(i + 1) % len(poly)] - poly[i]))) for i in range(len(poly))]
        odd = [i for i, v in enumerate(read) if v["how"] != "seen"]
        poly = _join(poly, odd[0] if odd else int(np.argmin([v["seen"] for v in read])))
    sides = {str(k): v for k, v in enumerate(read)} if len(read) == 4 else {
        str(k): _read(pts, _side(poly, k, thinned), region.shape, float(np.linalg.norm(poly[(k + 1) % 4] - poly[k]))) for k in range(4)}
    for k, v in sides.items():
        v["line"] = _line(v["points"]) if v["how"] == "seen" else _side(poly, int(k), thinned)
    quad = [np.array(_meet(sides[str(k)]["line"], sides[str((k + 1) % 4)]["line"])) for k in range(4)]
    c = np.mean(quad, axis=0)
    lengths = [np.linalg.norm(quad[(k + 1) % 4] - quad[k]) for k in range(4)]  # lengths[k]: the side between corners k and k + 1, which is side k + 1's

    def separation(k):
        """How far the side `k` is from the quad's centre, along the normal of the side across from it."""
        (p, _), (q, d) = sides[str((k + 2) % 4)]["line"], sides[str(k)]["line"]
        n = np.array([-d[1], d[0]])
        return abs(float((np.array(p) - c) @ n)) + abs(float((np.array(q) - c) @ n))

    # sides k and k + 2 are across the panel from each other; the pair with the longer sides is
    # separated by the panel's width (480), the other by its height (800).
    wide = 0 if lengths[1] + lengths[3] >= lengths[0] + lengths[2] else 1
    pairs = {"u": (wide, (wide + 2) % 4), "v": ((wide + 1) % 4, (wide + 3) % 4)}
    both = {axis: all(sides[str(k)]["how"] == "seen" for k in pair) for axis, pair in pairs.items()}
    sep = {axis: separation(pair[0]) for axis, pair in pairs.items()}
    extent = {}
    for axis, other, ratio in (("u", "v", aspect), ("v", "u", 1 / aspect)):
        if both[axis]:
            extent[axis] = ("both sides seen", sep[axis])
        elif both[other]:
            extent[axis] = ("from the panel's proportions", sep[other] * ratio)
        elif abs(sep["v"] / sep["u"] - 1 / aspect) <= PROPORTIONS:
            extent[axis] = ("the lit region's proportions", sep[axis])
        else:
            extent[axis] = (None, None)
    for axis, n in (("u", PANEL[0]), ("v", PANEL[1])):
        if extent[axis][0] is None:
            if px_per_panel:
                extent[axis] = ("from the scale given", n * px_per_panel)
            else:
                raise CalibrationError(
                    "the photographs do not say how %s the panel is: (%s). A photograph with the whole panel in "
                    "view, or --px-per-panel" % ("wide" if axis == "u" else "tall", "; ".join(
                        "side %s %s, %.0f%% seen" % (k, v["how"], 100 * v["seen"]) for k, v in sides.items())))
    for axis, pair in pairs.items():
        for k in pair:
            if sides[str(k)]["how"] == "seen":
                continue
            p, d = sides[str((k + 2) % 4)]["line"]
            n = np.array([-d[1], d[0]])
            if n @ (np.array(sides[str(k)]["line"][0]) - c) < 0:
                n = -n  # from the side across the panel, towards this one
            whole = extent[axis][1] if sides[str((k + 2) % 4)]["how"] == "seen" else extent[axis][1] / 2
            sides[str(k)]["line"] = (tuple((np.array(p) if sides[str((k + 2) % 4)]["how"] == "seen" else c) + whole * n), tuple(d))
    quad = clockwise([_meet(sides[str(k)]["line"], sides[str((k + 1) % 4)]["line"]) for k in range(4)])
    return quad, {k: {kk: vv for kk, vv in v.items() if kk not in ("line", "points")} for k, v in sides.items()}, {
        axis: [how, round(float(size), 1)] for axis, (how, size) in extent.items()}


def _peaks(q):
    """The local maxima of a profile as (place, height, prominence): how far each stands over
    the lowest ground between it and the next higher maximum on either side."""
    out = []
    for i in np.flatnonzero((q[1:-1] >= q[:-2]) & (q[1:-1] > q[2:])) + 1:
        floors = []
        for way in (q[:i][::-1], q[i + 1:]):
            higher = np.flatnonzero(way > q[i])
            floors.append(float(way[: higher[0] + 1].min() if len(higher) else way.min()) if len(way) else float(q[i]))
        out.append((int(i), float(q[i]), float(q[i] - max(floors))))
    return out


def _line_place(profile, zoom):
    """Where the `edges` card's outer line crosses a profile that runs from outside the panel
    inward over forty panel pixels either side of where the lit region put the panel's edge:
    the place of the centre of that line, to a fraction of a pixel, or None where the card is
    not made out.

    The card's lines are three panel pixels wide, their centres nine apart, and both as bright,
    so two peaks nine panel pixels apart are the card, whatever broader and dimmer halo the
    cover glass and the bezel raise beside them: of two such pairs the brighter is the card's.
    Where the far end of the panel is out of focus the two lines run into one wide peak, twice
    a line's width and more, and its centre less half of nine is the outer line. A narrow peak
    on its own is nothing to go by: one line of the card's with the other lost. Each profile is
    judged against its own darkest and brightest, so a panel the lens makes darker and blurrier
    at one end reads the same there: `panelmeasure.frame_quad`'s one threshold for the whole
    card lost the far end's lines on the bench of 2026-12-25, where the near end was 1.7 times
    as bright."""
    k = np.exp(-0.5 * np.arange(-3, 4) ** 2)
    q = np.convolve(np.asarray(profile, dtype=float), k / k.sum(), mode="same")
    top = float(q.max())
    peaks = [p for p in _peaks(q) if p[2] >= max(0.03 * top, 2.0)]
    if top < 8 or not peaks:
        return None
    dark = float(np.percentile(q, 10))

    def centre(start, end):
        weights = q[start:end] - dark
        return float(start + (weights * np.arange(end - start)).sum() / weights.sum())

    offers = []
    for i, height, _ in peaks:
        level = dark + 0.5 * (q[i] - dark)
        start, end = i, i + 1
        while start > 0 and q[start - 1] >= level:
            start -= 1
        while end < len(q) and q[end] >= level:
            end += 1
        if end - start > 7.5 * zoom:
            offers.append((-height, centre(start, end) - 4.5 * zoom))
    for (i, first, _), (j, second, _) in itertools.combinations(peaks, 2):
        if 6.5 * zoom <= j - i <= 11.5 * zoom:
            offers.append((-min(first, second), centre(max(0, i - 3 * zoom), i + int(np.argmin(q[i:j + 1])) + 1)))
    return min(offers)[1] if offers else None


def _straight(places, along):
    """A line through places read along a side, the outliers dropped four times over: the line
    as (slope, intercept), and the share of the places kept."""
    keep = np.ones(len(places), dtype=bool)
    for _ in range(4):
        fit = np.polyfit(along[keep], places[keep], 1)
        off = np.abs(places - np.polyval(fit, along))
        keep = off < max(1.5, 2.5 * float(np.median(off[keep])))
    return fit, float(keep.mean())


def edge_lines(g, zoom, margin, band=40):
    """The four sides of the `edges` card in a rectified copy of it — `g`, grey, `zoom` pixels to
    the panel's and `margin` pixels of photograph around it — as {side: (slope, intercept,
    share)}, x = slope * y + intercept for left and right and y = slope * x + intercept for top
    and bottom, each through the centres of the outer line, with `share` of the rows or columns
    read having shown the card. The card is read over the middle two fifths of each side, away
    from the corners, within `band` panel pixels of either side of where the rectification put
    the panel's edge.

    None where the card does not read: a side seen on fewer than half of its rows or columns, a
    line outside the band it was read in, or sides not near square to the frame. How far the
    card's rectangle is from the panel's size is not asked: the rectified copy has the scale the
    lit region gave it, two and a half percent wide on the bench of 2026-12-25, and the corners
    go back to the photograph whatever it was."""
    h, w = g.shape
    reach = band * zoom
    out = {}
    for upright in (True, False):
        span = zoom * PANEL[0 if upright else 1]
        along = np.arange(int(0.3 * (h if upright else w)), int(0.7 * (h if upright else w)), 2)
        for flip in (False, True):
            places = []
            for t in along:
                start = margin + span - reach if flip else margin - reach
                profile = (g[t] if upright else g[:, t])[start:start + 2 * reach]
                place = _line_place(profile[::-1] if flip else profile, zoom)
                origin = start + 2 * reach - 1 if flip else start
                places.append(None if place is None else origin - place if flip else origin + place)
            good = np.array([i for i, v in enumerate(places) if v is not None])
            if len(good) < 0.5 * len(along):
                return None
            (slope, intercept), share = _straight(np.array([places[i] for i in good]), along[good])
            out[("left", "right", "top", "bottom")[(0 if upright else 2) + flip]] = (float(slope), float(intercept), share)
    for side, (slope, intercept, _) in out.items():
        axis = 0 if side in ("left", "right") else 1
        at = intercept + slope * (PANEL[1 - axis] * zoom + 2 * margin) / 2
        edge = margin if side in ("left", "top") else margin + zoom * (PANEL[axis] - 1)
        if abs(slope) > 0.15 or abs(at - edge) > band * zoom:
            return None
    return out


def from_edges_card(edges, quad, roll, zoom=2, margin=120):
    """The corners from the `edges` card's outer line — the panel's first and last row and column —
    read once the card has been rectified with `quad` at `roll`, where its lines are square to
    the frame whatever the rig's turn and tilt, and put back into the photograph.

    The lit region's boundary is where the panel's light has fallen to Otsu's threshold, and
    that is a little outside the panel: the bezel beside a lit panel takes some of its light,
    and a glossy edge at a corner takes more. On the bench of 2026-12-25 it was ten panel
    pixels out on every side and thirty at one corner, where a harness edge caught the light.
    This card is black but for its lines, and its outer line lies on the panel's first and last
    row and column: each side is read along the rows (or columns) of a rectified copy of the
    card at `zoom` pixels to the panel's one, with `margin` pixels of the photograph around it
    (`_line_place`), and the corners are where the four lines meet, by the centres of the
    corner pixels as `panelmeasure.frame_quad` has them.

    Returns None when the card does not read — a line out of the photograph or under something
    — or when what it says is more than a tenth of the panel from `quad`."""
    q = np.array(quad, dtype=float)
    size = (zoom * PANEL[0] + 2 * margin, zoom * PANEL[1] + 2 * margin)
    dst = np.float32([(margin, margin), (margin + zoom * (PANEL[0] - 1), margin),
                      (margin + zoom * (PANEL[0] - 1), margin + zoom * (PANEL[1] - 1)), (margin, margin + zoom * (PANEL[1] - 1))])
    h = cv2.getPerspectiveTransform(np.float32(pm.turned([tuple(p) for p in q], roll, False)), dst)
    g = cv2.warpPerspective(gray(edges).astype(np.float32), h, size, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    lines = edge_lines(g, zoom, margin)
    if lines is None:
        return None
    corners = []
    for v, hz in (("left", "top"), ("right", "top"), ("right", "bottom"), ("left", "bottom")):
        a, b, _ = lines[v]  # x = a y + b, through the outer line's centre: a pixel in
        c, d, _ = lines[hz]  # y = c x + d; the corner pixel's centre is a pixel further out
        b += zoom if v == "right" else -zoom
        d += zoom if hz == "bottom" else -zoom
        corners.append([(a * d + b) / (1 - a * c), (c * (a * d + b) / (1 - a * c)) + d])
    back = cv2.perspectiveTransform(np.float32(corners).reshape(1, -1, 2), np.linalg.inv(h)).reshape(-1, 2)
    fine = clockwise(back)
    if np.abs(np.array(fine) - q).max() > 0.1 * max(np.linalg.norm(q[2] - q[0]), np.linalg.norm(q[3] - q[1])):
        return None
    return fine


def matrix(quad, roll, size):
    """The homography that takes the panel, as the photograph has it at `roll`, to a rectangle of `size`."""
    src = np.float32(pm.turned([tuple(p) for p in quad], roll, False))
    dst = np.float32([(0, 0), (size[0] - 1, 0), (size[0] - 1, size[1] - 1), (0, size[1] - 1)])
    return cv2.getPerspectiveTransform(src, dst)


def roll_from_corner(img, quad):
    """Which quarter turn puts the panel upright: the `corner` card's mark is drawn at
    (40..100, 40..100), so upright is the turn that brings what is brightest to the top left.
    Returns (roll, the mark's place in panel pixels, its distance from where it was drawn)."""
    small = (120, 200)
    g = gray(img.astype(np.float32)).astype(np.uint8)
    best = None
    for roll in range(4):
        r = cv2.warpPerspective(g, matrix(quad, roll, small), small, flags=cv2.INTER_AREA)
        ys, xs = np.nonzero(r > (r.max() + np.median(r)) / 2)
        if len(xs) == 0:
            continue
        at = (float(xs.mean()) * PANEL[0] / small[0], float(ys.mean()) * PANEL[1] / small[1])
        d = float(np.hypot(at[0] - 70, at[1] - 70))
        if best is None or d < best[2]:
            best = (roll, at, d)
    return best


def find_leds(pairs, work=1400):
    """Each LED from a photograph with it lit against one with it dark: where the two differ
    is the LED — its centre and radius in the photograph's pixels, and its colour as the
    camera sees it. An LED the two photographs do not differ on is None."""
    out = {}
    for name, on_path, off_path in pairs:
        on, s = working(opened(on_path), work)
        d = gray(on.astype(np.float32)) - gray(working(opened(off_path), work)[0].astype(np.float32))
        n, lab, stats, cent = cv2.connectedComponentsWithStats((d > 0.5 * d.max()).astype(np.uint8), 8) if d.max() >= 20 else (1, None, None, None)
        if n < 2:
            out[name] = None
            continue
        k = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        out[name] = {"xy": [round(float(cent[k][0]) / s, 1), round(float(cent[k][1]) / s, 1)],
                     "radius": round(float(np.sqrt(stats[k, cv2.CC_STAT_AREA] / np.pi)) / s, 1),
                     "rgb": [int(v) for v in on[lab == k].reshape(-1, 3).mean(axis=0).round()]}
    return out


def calibrate(white_path, edges_path=None, corner_path=None, black_path=None, roll=None, leds=(), work=1400, px_per_panel=None):
    """The rig: the panel's corners in the photograph, the quarter turn that puts it upright,
    which of its pixels can be seen, and the LEDs. Returns (the rig file's contents, the mask
    of the panel's seen pixels, 480 by 800)."""
    white_img = opened(white_path)
    white, s = working(white_img, work)
    black = working(opened(black_path), work)[0] if black_path else None
    region, thr = lit_region(white, black)
    if region is None:
        raise CalibrationError("nothing lit enough to tell from the dark in %s. %s" % (
            white_path, "" if black_path else "The black card (--black) tells the panel from what is reflected beside it."))
    quad, sides, extent = quad_from_region(region, None if px_per_panel is None else px_per_panel * s)
    method = "the lit region's sides"
    quad = [[round(p / s, 3) for p in c] for c in quad]
    corner = None
    if corner_path:
        found = roll_from_corner(working(opened(corner_path), work)[0], np.array(quad) * s)
        if found is None:
            raise CalibrationError("no mark found in %s" % corner_path)
        roll, corner = found[0], found[1:3]
        if found[2] > MARK_TOLERANCE:
            raise CalibrationError("the brightest thing in %s is %.0f panel pixels from where the mark is drawn: something is in front of it. --roll says which way is upright" % (corner_path, found[2]))
    if roll is None:
        raise CalibrationError("no corner photograph and no --roll: which way is upright is unknown")
    if edges_path:
        fine = from_edges_card(working(opened(edges_path), work)[0], np.array(quad) * s, roll)
        if fine is not None:
            quad, method = [[round(p / s, 3) for p in c] for c in fine], "the edges card's outer line"
            if corner_path:
                again = roll_from_corner(working(opened(corner_path), work)[0], np.array(quad) * s)
                if again is not None and again[0] == roll:
                    corner = again[1:3]
    mask = cv2.warpPerspective(region, matrix(np.array(quad) * s, roll, PANEL), PANEL, flags=cv2.INTER_NEAREST)
    mask = cv2.erode(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
    a = np.array(quad, dtype=float)
    lengths = [np.linalg.norm(a[(i + 1) % 4] - a[i]) for i in range(4)]
    rig = {"corners": quad, "roll": int(roll), "mirror": False, "panel": list(PANEL), "photo": list(white_img.size),
           "px_per_panel": round(float((lengths[roll % 4] + lengths[(roll + 2) % 4]) / 2 / PANEL[0]), 4),
           "visible": round(float(mask.mean()), 4), "extent": extent, "method": method,
           "sides": {k: {kk: vv for kk, vv in v.items() if kk != "line"} for k, v in sides.items()},
           "corner_mark": corner, "leds": find_leds(leds, work) if leds else {},
           "note": "the panel's corners in a %dx%d photograph, from %s; the lit region read at %.0f of 255" % (
               white_img.size[0], white_img.size[1], method, thr)}
    return rig, mask


def save(rig, mask, path):
    """The rig file, and its mask beside it: `<path>` without its suffix, then `-mask.png`."""
    mask_path = os.path.splitext(path)[0] + "-mask.png"
    Image.fromarray((mask * 255).astype(np.uint8), "L").save(mask_path)
    rig["mask"] = os.path.basename(mask_path)
    with open(path, "w") as f:
        json.dump(rig, f)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("white", help="the white card")
    ap.add_argument("edges", help="the edges card, or - for none")
    ap.add_argument("corner", nargs="?", help="the corner card")
    ap.add_argument("--quad", required=True, help="the rig file to write")
    ap.add_argument("--roll", type=int, choices=range(4), help="the turn to use when no corner photograph is given")
    ap.add_argument("--black", help="the black card: tells the panel from what is reflected on it, and from what hides it")
    ap.add_argument("--led", nargs=3, action="append", default=[], metavar=("NAME", "ON", "OFF"), help="an LED: a photograph with it lit and one with it dark")
    ap.add_argument("--work", type=int, default=1400, help="the longest side the geometry is found at (default 1400)")
    ap.add_argument("--px-per-panel", type=float, help="camera pixels to the panel's one, for a panel the photographs cut on two sides")
    a = ap.parse_args(argv)
    try:
        rig, mask = calibrate(a.white, None if a.edges == "-" else a.edges, a.corner, a.black, a.roll, a.led, a.work, a.px_per_panel)
        save(rig, mask, a.quad)
    except CalibrationError as e:
        print("no rig: %s" % e, file=sys.stderr)
        return 2
    print(json.dumps({k: rig[k] for k in ("corners", "roll", "mirror", "px_per_panel", "visible", "method")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
