#!/usr/bin/env python3
"""panelmeasure — what the camera saw on the panel, as numbers.

The rig: a phone above the panel, tilted, in the dark; the panel is the only
light. This finds the panel in a photograph, takes the tilt and the
perspective out of it, and lays it beside the image the host meant to draw.

    python3 panelmeasure.py find    PHOTO.jpg                 # the panel's four corners in the photo
    python3 panelmeasure.py rectify PHOTO.jpg OUT.png         # the panel, upright, 480x800
    python3 panelmeasure.py compare PHOTO.jpg EXPECTED.ppm    # shift, scale, colour order, mismatch

Nothing here is calibrated in absolute units: the camera's colour response is
unknown. What it measures is what does not need that — where things are, and
which channel is which — and it says so.

Only numpy and Pillow: no OpenCV on the bench host.
"""
import argparse
import json
import sys

import numpy as np
from PIL import Image

PANEL_W, PANEL_H = 480, 800


def luminance(a):
    return a[..., 0].astype(np.int32) * 2126 + a[..., 1].astype(np.int32) * 7152 + a[..., 2].astype(np.int32) * 722


def largest_blob(mask, cell=12):
    """The connected component of a boolean mask with the most pixels, found on a
    grid of `cell`-pixel cells: small enough to hold a corner, few enough to walk
    in Python. Good for one lit rectangle in a dark frame."""
    h, w = mask.shape
    gh, gw = -(-h // cell), -(-w // cell)
    padded = np.zeros((gh * cell, gw * cell), dtype=bool)
    padded[:h, :w] = mask
    cells = padded.reshape(gh, cell, gw, cell).mean(axis=(1, 3)) > 0.5
    best, seen = [], np.zeros_like(cells, dtype=bool)
    for y0 in range(gh):
        for x0 in range(gw):
            if seen[y0, x0] or not cells[y0, x0]:
                continue
            blob, stack = [], [(y0, x0)]
            seen[y0, x0] = True
            while stack:
                y, x = stack.pop()
                blob.append((y, x))
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        yy, xx = y + dy, x + dx
                        if 0 <= yy < gh and 0 <= xx < gw and cells[yy, xx] and not seen[yy, xx]:
                            seen[yy, xx] = True
                            stack.append((yy, xx))
            if len(blob) > len(best):
                best = blob
    out = np.zeros_like(padded)
    for y, x in best:
        out[y * cell:(y + 1) * cell, x * cell:(x + 1) * cell] = True
    return (out & padded)[:h, :w]


def corners(mask):
    """The four corners of a convex blob: the extremes of x+y, x-y, y-x, -x-y.
    Returned clockwise from the one with the smallest x+y, as (x, y)."""
    ys, xs = np.nonzero(mask)
    s, d = xs + ys, xs - ys
    pts = [(xs[s.argmin()], ys[s.argmin()]), (xs[d.argmax()], ys[d.argmax()]),
           (xs[s.argmax()], ys[s.argmax()]), (xs[d.argmin()], ys[d.argmin()])]
    return [(int(x), int(y)) for x, y in pts]


def find_panel(img, threshold=None):
    """The lit rectangle in a dark photograph: (corners, what fraction of the frame it is).
    The threshold is on the brightest channel of a pixel, so a saturated screen is
    found and the glow of LEDs around it is not: by default 92% of the frame's own
    top brightness, so it follows the camera's exposure. (Luminance failed here on
    2026-12-21: the board's red glow merges with a red screen.)"""
    a = np.asarray(img.convert("RGB"))
    top = np.percentile(a.max(axis=2), 99.9)
    if threshold is None:
        threshold = 0.92 * top
    mask = a.max(axis=2) > threshold
    blob = largest_blob(mask)
    if not blob.any():
        return None, 0.0
    return corners(blob), blob.mean()


def frame_quad(img, roi=None, reach=60):
    """The corners of the outer line of the `edges` card — the panel's first and last row and
    column, by the centres of their pixels — read from the card's dark centre outward.

    Along each row of the middle three fifths of the card (and each column), going out from
    the centre: the first line that lights up is the one drawn 10 px in, the next is the
    outer line. Each line's place is the centre of its light — the mean of the luminance over
    the line and a little of the dark beside it, less that dark — which a symmetric blur does
    not move, where it moves the place where a threshold is crossed. The sides are fitted as
    lines with the outliers dropped; the corners are where the lines meet, not rounded.

    `roi`, if given, is where the card's centre is looked for; the frame's centre otherwise.

    How this was found wrong (2026-12-22, on a photograph made from the render, with the
    corners known): the search "beyond the inner line" started one pixel short of leaving it,
    and took the bright pixel nearest the inner line for left and top — the inner line
    itself, 10 px into the panel — and, for right and bottom, a place counted back from the
    end of the reach, some 40 px outside it. The rig of 2026-12-21 was not made with it: it
    was taken from the white card, and put the corner mark 17 px from where it was drawn."""
    a = np.asarray(img.convert("RGB")).astype(float)
    lum = luminance(a) / 10000
    thr = 0.45 * np.percentile(lum, 99.5)
    H, W = lum.shape
    cy, cx = ((roi[1] + roi[3]) // 2, (roi[0] + roi[2]) // 2) if roi is not None else (H // 2, W // 2)
    if (lum[cy - 10:cy + 10, cx - 10:cx + 10] > thr).mean() > 0.2:
        return None

    def first_going(direction, fixed, start):  # the first pixel past a threshold from `start` along a row or column
        seg = (lum[fixed, :start] if direction == "left" else lum[fixed, start + 1:] if direction == "right"
               else lum[:start, fixed] if direction == "up" else lum[start + 1:, fixed])
        if direction in ("left", "up"):
            seg = seg[::-1]
        bright = np.nonzero(seg > thr)[0]
        return int(bright[0]) if len(bright) else None

    # the inner rectangle, from the centre row and column
    fl = first_going("left", cy, cx)
    fr = first_going("right", cy, cx)
    ft = first_going("up", cx, cy)
    fb = first_going("down", cx, cy)
    if fl is None or fr is None or ft is None or fb is None or not (fl and fr and ft and fb):
        return None
    il, ir = cx - 1 - fl, cx + 1 + fr
    it, ib = cy - 1 - ft, cy + 1 + fb

    def outward(direction, fixed, p):
        """The luminance from four pixels inward of `p` to `reach` pixels outward of it, in
        that order; zero beyond the frame."""
        span = (4, -reach - 1, -1) if direction in ("left", "up") else (-4, reach + 1, 1)
        idx = p + np.arange(*span)
        if direction in ("left", "right"):
            return np.where((idx >= 0) & (idx < W), lum[fixed, np.clip(idx, 0, W - 1)], 0.0)
        return np.where((idx >= 0) & (idx < H), lum[np.clip(idx, 0, H - 1), fixed], 0.0)

    def outer_line(direction, fixed, p):
        """The centre of the outer line along this row or column, as a distance outward from
        `p` — the first pixel of the line 10 px in: past that line, over the dark, to the next."""
        w = outward(direction, fixed, p)
        on, runs, k = w > thr, [], 0
        while k < len(on) and len(runs) < 2:
            if on[k]:
                start = k
                while k < len(on) and on[k]:
                    k += 1
                runs.append((start, k))
            else:
                k += 1
        if len(runs) < 2:
            return None
        centres = []
        for start, end in runs:
            lo = max(0, start - 3)
            v = w[lo:end + 3]
            v = v - v.min()
            if v.sum() <= 0:
                return None
            centres.append(lo + float((v * np.arange(len(v))).sum() / v.sum()) - 4.0)
        return centres[1]

    points = {"left": [], "right": [], "top": [], "bottom": []}
    for y in range(it + (ib - it) // 5, ib - (ib - it) // 5, 2):
        f = first_going("left", y, cx)
        d = outer_line("left", y, cx - 1 - f) if f is not None else None
        if d is not None:
            points["left"].append((y, cx - 1 - f - d))
        f = first_going("right", y, cx)
        d = outer_line("right", y, cx + 1 + f) if f is not None else None
        if d is not None:
            points["right"].append((y, cx + 1 + f + d))
    for x in range(il + (ir - il) // 5, ir - (ir - il) // 5, 2):
        f = first_going("up", x, cy)
        d = outer_line("up", x, cy - 1 - f) if f is not None else None
        if d is not None:
            points["top"].append((x, cy - 1 - f - d))
        f = first_going("down", x, cy)
        d = outer_line("down", x, cy + 1 + f) if f is not None else None
        if d is not None:
            points["bottom"].append((x, cy + 1 + f + d))
    if min(len(v) for v in points.values()) < 20:
        return None

    def line(pts):  # across = a * along + b, the outliers dropped twice
        along = np.array([p[0] for p in pts], dtype=float)
        across = np.array([p[1] for p in pts], dtype=float)
        for _ in range(2):
            a_, b_ = np.polyfit(along, across, 1)
            off = np.abs(across - (a_ * along + b_))
            keep = off < max(4.0, 2.5 * float(np.median(off)))
            along, across = along[keep], across[keep]
        a_, b_ = np.polyfit(along, across, 1)
        return float(a_), float(b_)

    def meet(v, h_):  # x = a*y + b with y = c*x + d: x (1 - a c) = a d + b
        a_, b_ = v
        c_, d_ = h_
        x = (a_ * d_ + b_) / (1 - a_ * c_)
        # Not rounded: the lines were fitted to a hundredth of a pixel, and a corner rounded
        # to the whole pixel moves the rectified panel by up to half of one.
        return [round(float(x), 3), round(float(c_ * x + d_), 3)]

    L, R, T, B = (line(points[k]) for k in ("left", "right", "top", "bottom"))
    return [meet(L, T), meet(R, T), meet(R, B), meet(L, B)]


def homography(src, dst):
    """The 8 coefficients PIL wants to turn the quad `src` (in the photo) into the
    rectangle `dst` (in the panel): PIL maps output -> input."""
    m, b = [], []
    for (x, y), (u, v) in zip(dst, src, strict=False):
        m.append([x, y, 1, 0, 0, 0, -u * x, -u * y]); b.append(u)
        m.append([0, 0, 0, x, y, 1, -v * x, -v * y]); b.append(v)
    return np.linalg.solve(np.array(m, dtype=float), np.array(b, dtype=float))


def warp(a, coeffs, size, rows=128):
    """`a` (height, width, channels) resampled to `size` through PIL's eight perspective
    coefficients — but exactly: each output pixel takes what lies where the coefficients put
    it, by a cubic through the sixteen pixels around that place, with no fixed point in
    between. Beyond the source: black.

    Not PIL's `transform`, which takes the same coefficients: that places a line by the
    fraction of its position — a fifth of a pixel out at 1.3 times, more than a pixel at 3.4
    (2026-12-23, Pillow 10.2; `tools/panel-cam/tests` measures it). It was what rectified the
    bench's photographs."""
    A, B, C, D, E, F, G, H = (float(c) for c in coeffs)
    w, h = size
    sh, sw = a.shape[:2]
    out = np.zeros((h, w) + a.shape[2:], dtype=float)
    xs = np.arange(w, dtype=float)

    def cubic(t):  # Catmull-Rom, as PIL's bicubic: the weights of the pixels at -1, 0, 1, 2
        return (-0.5 * t ** 3 + t ** 2 - 0.5 * t, 1.5 * t ** 3 - 2.5 * t ** 2 + 1.0,
                -1.5 * t ** 3 + 2.0 * t ** 2 + 0.5 * t, 0.5 * t ** 3 - 0.5 * t ** 2)

    def at(y, x):  # the source at integer indices, black beyond it
        ok = (y >= 0) & (y < sh) & (x >= 0) & (x < sw)
        return np.where(ok[..., None], a[np.clip(y, 0, sh - 1), np.clip(x, 0, sw - 1)], 0.0)

    for y0 in range(0, h, rows):
        y = np.arange(y0, min(h, y0 + rows), dtype=float)[:, None] + np.zeros_like(xs)[None, :]
        x = xs[None, :] + np.zeros_like(y)
        den = G * x + H * y + 1.0
        u, v = (A * x + B * y + C) / den, (D * x + E * y + F) / den
        u0, v0 = np.floor(u).astype(int), np.floor(v).astype(int)
        wx, wy = cubic(u - u0), cubic(v - v0)
        acc = np.zeros((y.shape[0], w) + a.shape[2:], dtype=float)
        for m, wm in enumerate(wy):  # along the rows, then down the columns: separable
            row = sum(at(v0 + m - 1, u0 + n - 1) * wx[n][..., None] for n in range(4))
            acc += wm[..., None] * row
        out[y0:y0 + y.shape[0]] = acc
    return out


def rectify(img, quad, size=(PANEL_W, PANEL_H)):
    """The panel as if looked at straight on, at the framebuffer's size. `quad` is the
    panel's corners in the order that maps to the framebuffer's: top-left, top-right,
    bottom-right, bottom-left. (Which order that is, the rig file says: see `orient`.)
    Resampled by `warp`, exactly. `img` is an image or the array of one (`orient`, which
    rectifies the same photograph eight times, passes the array it has already made)."""
    dst = [(0, 0), (size[0] - 1, 0), (size[0] - 1, size[1] - 1), (0, size[1] - 1)]
    coeffs = homography(quad, dst)
    a = np.asarray(img.convert("RGB")) if not isinstance(img, np.ndarray) else img
    out = warp(a.astype(float, copy=False), coeffs, size)
    return Image.fromarray(np.clip(np.rint(out), 0, 255).astype(np.uint8)), coeffs


def turned(quad, roll, mirror):
    """The quad's corners started `roll` further round, and reversed if mirrored: the eight
    ways a rectangle's four corners can be assigned to the framebuffer's four."""
    q = list(quad)
    q = q[roll:] + q[:roll]
    return list(reversed(q)) if mirror else q


def orient(img, quad, ref):
    """Which of the eight corner orders puts the panel upright, by agreement with the
    reference image on where the ink is: (score, roll, mirror, image)."""
    r = np.asarray(ref.convert("L")).astype(float)
    r = (r - r.mean()) / (r.std() + 1e-9)
    a = np.asarray(img.convert("RGB")).astype(float)
    best = None
    for mirror in (False, True):
        for roll in range(4):
            t, _ = rectify(a, turned(quad, roll, mirror))
            x = np.asarray(t.convert("L")).astype(float)
            x = (x - x.mean()) / (x.std() + 1e-9)
            score = float((x * r).mean())
            if best is None or score > best[0]:
                best = (score, roll, mirror, t)
    return best


def highpass(x, radius=5):
    """Only the edges: the image minus a box-blurred copy. A flat red screen has one peak
    everywhere until the edges are all that is left to correlate (2026-12-21: a true
    screen read as -46 px before this)."""
    h, w = x.shape
    k = 2 * radius + 1
    c = np.pad(x, ((radius + 1, radius), (radius + 1, radius)), mode="edge").cumsum(0).cumsum(1)
    box = c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]
    return x - box / (k * k)


def shift(a, b):
    """The (dx, dy) by which `b` must move to lie on `a`: phase correlation of the edges
    of two equally sized images. Integer pixels; positive is right and down."""
    x = highpass(np.asarray(a.convert("L")).astype(float))
    y = highpass(np.asarray(b.convert("L")).astype(float))
    fx, fy = np.fft.fft2(x), np.fft.fft2(y)
    r = fx * np.conj(fy)
    r /= np.abs(r) + 1e-9
    c = np.fft.ifft2(r).real
    dy, dx = np.unravel_index(c.argmax(), c.shape)
    if dy > a.height // 2:
        dy -= a.height
    if dx > a.width // 2:
        dx -= a.width
    peak = c.max() / (np.sort(c.ravel())[-40:-20].mean() + 1e-9)
    return int(dx), int(dy), float(peak)


def channel_order(photo, expected):
    """Which of the six orders of (R, G, B) the photo's channels are in, judged by
    rank: the expected image's reddest places should be the photo's first
    channel if the order is plain, and so on. Returns the order and how clearly
    it won (the runner-up's margin)."""
    p = np.asarray(photo).astype(float).reshape(-1, 3)
    e = np.asarray(expected).astype(float).reshape(-1, 3)
    if len(e) != len(p):
        e = np.asarray(expected.resize(photo.size, Image.BILINEAR)).astype(float).reshape(-1, 3)
    scores = {}
    for order in [(0, 1, 2), (0, 2, 1), (1, 0, 2), (1, 2, 0), (2, 0, 1), (2, 1, 0)]:
        total = 0.0
        for c in range(3):
            total += np.corrcoef(p[:, c], e[:, order[c]])[0, 1]
        scores[order] = total / 3
    ranked = sorted(scores.items(), key=lambda kv: -kv[1])
    names = {(0, 1, 2): "RGB", (0, 2, 1): "RBG", (1, 0, 2): "GRB", (1, 2, 0): "GBR", (2, 0, 1): "BRG", (2, 1, 0): "BGR"}
    return names[ranked[0][0]], ranked[0][1], ranked[0][1] - ranked[1][1]


def load_reference(path):
    return Image.open(path).convert("RGB")


def save_quad(quad, path, roll=None, mirror=None, note=""):
    with open(path, "w") as f:
        json.dump({"corners": [list(c) for c in quad], "roll": roll, "mirror": mirror, "note": note}, f)


def load_rig(path):
    """The rig file: the panel's corners in a photograph, and the corner order that puts it
    upright (`roll`, `mirror`) once a reference has said which."""
    with open(path) as f:
        d = json.load(f)
    return [tuple(c) for c in d["corners"]], d.get("roll"), d.get("mirror")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["find", "calibrate", "rectify", "compare"])
    ap.add_argument("photo")
    ap.add_argument("--threshold", type=float, help="on the brightest channel (default: 92%% of the frame's top brightness)")
    ap.add_argument("--quad", help="calibrate: the rig file to write; else: the rig file to read")
    ap.add_argument("--out", help="rectify: where the upright panel goes (PNG)")
    ap.add_argument("--reference", help="the image the host meant to draw (PPM/PNG): turns the panel upright, and compares")
    args = ap.parse_args(argv)
    img = Image.open(args.photo)
    found, frac = find_panel(img, args.threshold) if (args.what in ("find", "calibrate") or not args.quad) else (None, 0.0)
    roll, mirror = 0, False
    if args.quad and args.what != "calibrate":
        quad, roll, mirror = load_rig(args.quad)
    else:
        quad = found
    if quad is None:
        print(json.dumps({"panel": None, "note": "nothing saturated in the frame"}))
        return 2
    ref = load_reference(args.reference) if args.reference else None
    if args.what in ("find", "calibrate"):
        out = {"corners": quad, "fraction_of_frame": round(frac, 4), "photo": img.size}
        if args.what == "calibrate":
            if ref is not None:
                best = orient(img, quad, ref)
                roll, mirror, out = best[1], best[2], dict(out, roll=best[1], mirror=best[2], upright_score=round(best[0], 3))
            save_quad(quad, args.quad, roll, mirror, "the panel's corners in a %dx%d photograph of a saturated screen" % img.size)
        print(json.dumps(out))
        return 0
    rect, _ = rectify(img, turned(quad, roll, mirror))
    if args.what == "rectify":
        if ref is not None and not (roll or mirror):
            best = orient(rect if False else img, quad, ref)
            rect, roll, mirror = best[3], best[1], best[2]
        rect.save(args.out or "panel.png")
        print(json.dumps({"out": args.out or "panel.png", "size": rect.size, "roll": roll, "mirrored": mirror}))
        return 0
    if ref is None:
        print("compare needs --reference", file=sys.stderr)
        return 2
    if not (roll or mirror):
        best = orient(img, quad, ref)
        rect, roll, mirror = best[3], best[1], best[2]
    dx, dy, peak = shift(ref, rect)
    order, corr, margin = channel_order(rect, ref)
    out = {"photo": args.photo, "roll": roll, "mirrored": mirror, "shift_of_panel_px": [dx, dy], "shift_peak": round(peak, 1),
           "channel_order": order, "channel_corr": round(corr, 3), "channel_margin": round(margin, 3)}
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
