#!/usr/bin/env python3
"""panelbench — the measuring cards, measured: each photograph of the panel against
the host's own render of the same card.

    python3 panelbench.py DIR [--quad rig.json] [--renders DIR] > report.md

DIR holds `NN-<format>_<card>.jpg` from cam-follow.sh; --renders the `bench-<card>.ppm`
of hil-screens' render example. DIR/measure.json keeps every number.

The camera is not calibrated and sets its own exposure for each card, so every number
is "as the camera sees it", and colours are matched by chromaticity — each channel's
share — which exposure cannot change. A patch the camera clipped is named as such and
its colour is not read: at the first run white clipped at 255 and every colour read
white (2026-12-21).
"""
import argparse
import glob
import json
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import panelmeasure as pm  # noqa: E402

GREYS = [i * 17 for i in range(16)]
BARS = {"white": (255, 255, 255), "yellow": (255, 208, 0), "aqua": (0, 255, 255), "green": (30, 224, 80),
        "magenta": (255, 0, 255), "red": (255, 0, 0), "blue": (0, 0, 255), "black": (0, 0, 0)}
CHROMA = {n: ([v / sum(c) for v in c] if sum(c) else [0, 0, 0]) for n, c in BARS.items()}


def lum(rgb):
    return rgb[..., 0] * 0.2126 + rgb[..., 1] * 0.7152 + rgb[..., 2] * 0.0722


def chroma(c):
    s = float(sum(c))
    return [round(float(v) / s, 3) for v in c] if s > 0 else [0.0, 0.0, 0.0]


def clipped(patch):
    """The share of a patch's pixels at 254 or more on some channel: the camera's ceiling."""
    return round(float((patch.reshape(-1, 3).max(axis=1) >= 254).mean()), 3)


class Rig:
    def __init__(self, path):
        self.quad, self.roll, self.mirror = pm.load_rig(path)

    def rect(self, photo):
        rect, _ = pm.rectify(Image.open(photo), pm.turned(self.quad, self.roll, self.mirror))
        return np.asarray(rect).astype(float)


def uniformity(rgb):
    """Cell luminance against the centre cells': a 3x4 grid, minimum and maximum. The rig's
    light reflects off the panel in one place; the minimum cell may be that, not the panel."""
    h, w = lum(rgb).shape
    cells = {}
    for gy in range(4):
        for gx in range(3):
            y0, y1 = gy * h // 4 + 20, (gy + 1) * h // 4 - 20
            x0, x1 = gx * w // 3 + 20, (gx + 1) * w // 3 - 20
            cells[(gy, gx)] = float(lum(rgb[y0:y1, x0:x1]).mean())
    centre = (cells[(1, 1)] + cells[(2, 1)]) / 2
    lo, hi = min(cells.values()), max(cells.values())
    dimmest = min(cells, key=cells.get)
    return {"centre": round(centre, 1), "min_over_centre": round(lo / max(centre, 1), 3),
            "max_over_centre": round(hi / max(centre, 1), 3), "dimmest_cell": list(dimmest)}


def flat(rgb):
    patch = rgb[200:600, 100:380]
    c = np.median(patch.reshape(-1, 3), axis=0)
    return {"median_rgb": [int(v) for v in c], "chroma": chroma(c), "clipped": clipped(patch), **uniformity(rgb)}


def grey_ramp(rgb):
    out, clipped_rows = [], []
    for i, _code in enumerate(GREYS):
        rows = rgb[i * 50 + 10:i * 50 + 40, 40:440]
        out.append(float(lum(rows).mean()))
        if clipped(rows) > 0.9:
            clipped_rows.append(i)
    diffs = np.diff(out)
    # Where the camera clips no step can be seen: not a fault of the panel.
    visible = [float(d) for i, d in enumerate(diffs) if i not in clipped_rows and (i + 1) not in clipped_rows]
    # The camera's luminance against the code value, on the steps it does not clip: a power law's exponent.
    xs, ys = [], []
    for i, (code, v) in enumerate(zip(GREYS, out, strict=False)):
        if code >= 68 and i not in clipped_rows:
            xs.append(np.log(code / 255.0)); ys.append(np.log(max(v, 1e-3) / out[-1]))
    gamma = float(np.polyfit(xs, ys, 1)[0]) if len(xs) > 2 else float("nan")
    return {"rows": [round(v, 1) for v in out], "clipped_rows": clipped_rows,
            "monotonic": bool((np.array(visible) > 0).all()),
            "smallest_step": round(min(visible), 2) if visible else None,
            "largest_step": round(max(visible), 2) if visible else None,
            "first_over_black": round(out[1] - out[0], 2), "gamma": round(gamma, 2)}


def ramps(rgb):
    out = {}
    for name, panel, main in (("red", 0, 0), ("green", 1, 1), ("blue", 2, 2)):
        steps, clip = [], 0
        for i in range(16):
            patch = rgb[panel * 267 + 40:panel * 267 + 220, i * 30 + 6:i * 30 + 24]
            steps.append([int(v) for v in np.median(patch.reshape(-1, 3), axis=0)])
            clip += clipped(patch) > 0.05
        full = steps[-1]
        others = [v for k, v in enumerate(full) if k != main]
        out[name] = {"full": full, "others_over_main": round(max(others) / max(full[main], 1), 3),
                     "step_is_monotonic": bool(all(steps[i][main] < steps[i + 1][main] for i in range(15))),
                     "steps_clipped": clip}
    return out


def peaks(profile):
    """Centres of the bright runs of a 1-D profile, at half its maximum."""
    on = profile > (profile.max() + profile.min()) / 2
    out, start = [], None
    for x, v in enumerate(on):
        if v and start is None:
            start = x
        if not v and start is not None:
            out.append((start + x - 1) / 2.0); start = None
    if start is not None:
        out.append((start + len(on) - 1) / 2.0)
    return out


def ruler(rgb, axis):
    """Every tick's place against where it was drawn (20 px apart), along the top edge
    (axis x) or the left edge (axis y)."""
    L = lum(rgb)
    if axis == "x":
        profile = L[4:20, :].mean(axis=0)
        where = np.arange(0, 480, 20)
    else:
        profile = L[:, 4:20].mean(axis=1)
        where = np.arange(0, 800, 20)
    found = peaks(profile)
    errors, matched = [], 0
    for w in where:
        near = [f for f in found if abs(f - (w + 0.5)) <= 6]
        if near:
            errors.append(near[0] - (w + 0.5)); matched += 1
    return {"ticks_drawn": int(len(where)), "ticks_found": matched, "ticks_seen": len(found),
            "mean_error_px": round(float(np.mean(errors)), 2) if errors else None,
            "max_error_px": round(float(np.max(np.abs(errors))), 2) if errors else None}


def period(profile):
    """The fundamental period of a periodic profile, in samples. The grating cards are
    one-pixel lines every N pixels, and a line train's spectrum is flat: every harmonic
    as strong as the first. So the tallest bin alone is not the period — on the render, with
    220 samples across a tile, the 8 and 16 tiles read 4.0 (2026-12-22). The period is the
    lowest strong peak of which the other strong peaks are harmonics."""
    x = np.asarray(profile, dtype=float)
    x = (x - x.mean()) * np.hanning(len(x))
    n = 4096
    spec = np.abs(np.fft.rfft(x, n))
    top = float(spec.max())
    strong = [i for i in range(1, len(spec)) if spec[i] > 0.5 * top and spec[i] >= spec[i - 1]
              and (i + 1 == len(spec) or spec[i] >= spec[i + 1])]
    for i in strong:
        f = i / n
        if all(abs((j / n) / f - round((j / n) / f)) < 0.07 for j in strong if j > i):
            if i + 1 < len(spec):  # between the bins: a parabola through the peak and its neighbours
                den = spec[i - 1] - 2 * spec[i] + spec[i + 1]
                f = (i + (0.5 * (spec[i - 1] - spec[i + 1]) / den if den else 0.0)) / n
            return 1.0 / f
    return n / float(spec.argmax())


def gratings(rgb):
    """Modulation of each tile: (max - min) / (max + min) of the luminance across the
    tile's middle, and the period the camera sees, by `period`."""
    L = lum(rgb)
    out = []
    for row, pitch in enumerate((2, 4, 8, 16)):
        y0 = row * 200 + 60
        for col, direction in ((0, "across"), (1, "down")):
            tile = L[y0:y0 + 80, 10:230] if col == 0 else L[y0:y0 + 80, 250:470]
            profile = tile.mean(axis=0 if col == 0 else 1)
            mx, mn = float(profile.max()), float(profile.min())
            out.append({"direction": direction, "pitch_px": pitch,
                        "modulation": round((mx - mn) / (mx + mn + 1e-9), 3),
                        "period_seen_px": round(period(profile), 2)})
    return out


def edges(rgb):
    """The luminance of the outermost rows and columns and of the lines drawn: a camera at
    1.3 px to the panel's one smears a one-pixel line over two of its own."""
    L = lum(rgb)
    bg = float(np.median(L[300:500, 100:380]))
    row = lambda y: round(float(L[y, 100:380].mean()), 1)  # noqa: E731
    col = lambda x: round(float(L[200:600, x].mean()), 1)  # noqa: E731
    return {"background": round(bg, 1),
            "top_rows_0_1_2": [row(0), row(1), row(2)], "bottom_rows_797_798_799": [row(797), row(798), row(799)],
            "left_cols_0_1_2": [col(0), col(1), col(2)], "right_cols_477_478_479": [col(477), col(478), col(479)],
            "line_10_in_top_9_10_11": [row(9), row(10), row(11)], "line_10_in_left_9_10_11": [col(9), col(10), col(11)]}


def checker(rgb):
    L = lum(rgb)
    cells = L[8:792, 8:472].reshape(98, 8, 58, 8).mean(axis=(1, 3))
    return {"cell_contrast": round(float((cells.max() - cells.min()) / (cells.max() + cells.min() + 1e-9)), 3),
            "mean_abs_neighbour_diff": round(float(np.abs(np.diff(cells, axis=1)).mean()), 1)}


def bars(rgb):
    """Each bar named by its chromaticity among the chromatic bars it could be; a bar with
    no colour cast is white or black by its luminance against the brightest bar."""
    patches = [rgb[200:600, i * 60 + 20:i * 60 + 40].reshape(-1, 3) for i in range(8)]
    med = [np.median(p, axis=0) for p in patches]
    lumas = [float(lum(m)) for m in med]
    seen = []
    for m in med:
        ch = [float(v) / max(float(sum(m)), 1.0) for v in m]
        if max(ch) - min(ch) < 0.08:
            seen.append("white" if lum(m) > 0.5 * max(lumas) else "black")
        else:
            seen.append(min(("yellow", "aqua", "green", "magenta", "red", "blue"),
                            key=lambda n: sum((a - b) ** 2 for a, b in zip(ch, CHROMA[n], strict=False))))
    return {"order": seen, "as_drawn": seen == list(BARS), "bars_clipped": sum(clipped(p) > 0.05 for p in patches),
            "chroma": [chroma(m) for m in med], "luma": [round(y, 1) for y in lumas]}


def corner(rgb):
    x = rgb.mean(axis=2)
    thr = (x.max() + np.median(x)) / 2
    ys, xs = np.nonzero(x > thr)
    if len(xs) == 0:
        return {"mark": None}
    return {"mark_centre": [round(float(xs.mean()), 1), round(float(ys.mean()), 1)], "drawn_centre": [70, 70],
            "area_px": int(len(xs)), "drawn_area": 3600}


def measure(photo, card, render):
    rgb = Rig.rect(RIG, photo)
    if card in ("white", "black", "red", "green", "blue"):
        return flat(rgb)
    if card == "grey16":
        return grey_ramp(rgb)
    if card == "ramps":
        return ramps(rgb)
    if card == "rulerx":
        return ruler(rgb, "x")
    if card == "rulery":
        return ruler(rgb, "y")
    if card == "gratings":
        return gratings(rgb)
    if card == "edges":
        return edges(rgb)
    if card == "checker8":
        return checker(rgb)
    if card == "bars":
        return bars(rgb)
    if card == "corner":
        return corner(rgb)
    if card == "text":
        return text(rgb, render)
    return {}


def text(rgb, render):
    """The text card against the host's render of it: by how many pixels the panel is
    shifted, how sharp that answer is, and how well the two agree where the text is."""
    ref = Image.open(render).convert("RGB")
    dx, dy, peak = pm.shift(ref, Image.fromarray(rgb.astype(np.uint8)))
    a = lum(rgb)[200:660, 20:460]
    b = lum(np.asarray(ref).astype(float))[200:660, 20:460]
    corr = float(np.corrcoef(a.ravel(), b.ravel())[0, 1])
    return {"shift_of_panel_px": [dx, dy], "peak": round(peak, 2), "correlation": round(corr, 3)}


RIG = None


def main():
    global RIG
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dir")
    ap.add_argument("--quad", default=os.path.join(os.environ.get("PANEL_CAM_OUT", "/tmp/panel-cam"), "rig.json"))
    ap.add_argument("--renders", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "hil-screens", "target", "screens"))
    a = ap.parse_args()
    RIG = Rig(a.quad)
    results = {"rig": {"roll": RIG.roll, "mirror": RIG.mirror, "corners": RIG.quad}}
    for fmt in ("rgb888", "rgb565"):
        # cam-follow names a photograph NN-<format>_<card>.jpg
        photos = sorted(glob.glob(os.path.join(a.dir, "*%s_*.jpg" % fmt)))
        if not photos:
            continue
        by_card = {os.path.basename(p).split("_", 1)[1][:-4]: p for p in photos}
        results[fmt] = {"photographs": len(photos), "cards": {}}
        for card, photo in by_card.items():
            results[fmt]["cards"][card] = measure(photo, card, os.path.join(a.renders, "bench-%s.ppm" % card))
    with open(os.path.join(a.dir, "measure.json"), "w") as f:
        json.dump(results, f, indent=1)
    print(markdown(results))


def markdown(r):
    fmts = [f for f in r if f != "rig"]
    out = ["| card | measure | " + " | ".join(fmts) + " |", "|---|---|---|" + "---|" * len(fmts)]

    def row(card, label, fn):
        cells = []
        for f in fmts:
            v = r[f]["cards"].get(card)
            try:
                cells.append(str(fn(v)) if v is not None else "—")
            except (KeyError, TypeError, ValueError):
                cells.append("—")
        out.append("| %s | %s | %s |" % (card, label, " | ".join(cells)))

    out.append("| — | photographs | " + " | ".join(str(r[f]["photographs"]) for f in fmts) + " |")
    for card in ("white", "red", "green", "blue", "black"):
        row(card, "as the camera sees it (RGB)", lambda v: v["median_rgb"])
        row(card, "chroma (R, G, B shares)", lambda v: v["chroma"])
        row(card, "share the camera clipped", lambda v: "**%s**" % v["clipped"] if v["clipped"] > 0.01 else v["clipped"])
        row(card, "cells: dimmest / brightest over centre", lambda v: "%.2f (%s) / %.2f" % (v["min_over_centre"], v["dimmest_cell"], v["max_over_centre"]))
    row("grey16", "monotonic", lambda v: "yes" if v["monotonic"] else "**NO**")
    row("grey16", "rows the camera clipped", lambda v: v["clipped_rows"] or "none")
    row("grey16", "gamma the camera sees", lambda v: v["gamma"])
    row("grey16", "steps: smallest / largest", lambda v: "%s / %s" % (v["smallest_step"], v["largest_step"]))
    row("grey16", "row 17 over black", lambda v: v["first_over_black"])
    for c in ("red", "green", "blue"):
        row("ramps", "%s ramp: other channels over it, at full" % c, lambda v, c=c: v[c]["others_over_main"])
        row("ramps", "%s ramp: monotonic" % c, lambda v, c=c: "yes" if v[c]["step_is_monotonic"] else "**NO**")
        row("ramps", "%s ramp: steps clipped" % c, lambda v, c=c: v[c]["steps_clipped"])
    for ax in ("x", "y"):
        row("ruler%s" % ax, "ticks found / drawn", lambda v: "%d / %d" % (v["ticks_found"], v["ticks_drawn"]))
        row("ruler%s" % ax, "error, mean / max (px)", lambda v: "%s / %s" % (v["mean_error_px"], v["max_error_px"]))

    def g(v, d, p):
        t = [x for x in v if x["direction"] == d and x["pitch_px"] == p]
        return "%.2f (period %.1f)" % (t[0]["modulation"], t[0]["period_seen_px"]) if t else "—"
    for d in ("across", "down"):
        for p in (2, 4, 8, 16):
            row("gratings", "modulation, %s, %d px" % (d, p), lambda v, d=d, p=p: g(v, d, p))
    row("edges", "background", lambda v: v["background"])
    row("edges", "outer line, top rows 0, 1, 2", lambda v: v["top_rows_0_1_2"])
    row("edges", "outer line, bottom rows 797, 798, 799", lambda v: v["bottom_rows_797_798_799"])
    row("edges", "outer line, left cols 0, 1, 2", lambda v: v["left_cols_0_1_2"])
    row("edges", "outer line, right cols 477, 478, 479", lambda v: v["right_cols_477_478_479"])
    row("edges", "line 10 in: top rows 9, 10, 11", lambda v: v["line_10_in_top_9_10_11"])
    row("edges", "line 10 in: left cols 9, 10, 11", lambda v: v["line_10_in_left_9_10_11"])
    row("checker8", "cell contrast", lambda v: v["cell_contrast"])
    row("checker8", "mean neighbour difference", lambda v: v["mean_abs_neighbour_diff"])
    row("bars", "in the drawn order", lambda v: "yes" if v["as_drawn"] else "**NO**: " + " ".join(v["order"]))
    row("bars", "bars clipped", lambda v: v["bars_clipped"])
    row("bars", "chroma of each bar", lambda v: v["chroma"])
    row("bars", "luma of each bar", lambda v: v["luma"])
    row("text", "shift against the render (px)", lambda v: v["shift_of_panel_px"])
    row("text", "correlation with the render", lambda v: v["correlation"])
    row("corner", "mark centre (drawn at 70, 70)", lambda v: v.get("mark_centre"))
    row("corner", "mark area over drawn", lambda v: round(v["area_px"] / 3600.0, 2) if v.get("area_px") else None)
    return "\n".join(out)


if __name__ == "__main__":
    main()
