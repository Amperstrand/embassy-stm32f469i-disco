#!/usr/bin/env python3
"""camcalib — the rig file, from two photographs: the panel's corners from a saturated
screen, and which way is upright from the card with one mark in one corner.

    python3 camcalib.py WHITE.jpg EDGES.jpg [CORNER.jpg] --quad rig.json [--roll N]

The white card gives the region to look in; the edges card's outer line, the
panel's own boundary, gives the corners; the corner card's mark, drawn at
(40..100, 40..100), gives which quarter-turn is upright. A camera cannot see the panel mirrored, so that
is not tried (2026-12-21: an orientation chosen by correlation chose a mirror).
The rig moves: calibrate at the start of every session.
"""
import argparse
import json
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import panelmeasure as pm  # noqa: E402

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("white")
ap.add_argument("edges")
ap.add_argument("corner", nargs="?")
ap.add_argument("--quad", required=True)
ap.add_argument("--roll", type=int, choices=range(4), help="the turn to use when no corner photograph is given")
a = ap.parse_args()
blob, frac = pm.find_panel(Image.open(a.white))
if blob is None:
    print("nothing saturated in", a.white); sys.exit(2)
xs = [c[0] for c in blob]; ys = [c[1] for c in blob]
m = int(0.08 * (max(xs) - min(xs)))
roi = (max(0, min(xs) - m), max(0, min(ys) - m), max(xs) + m, max(ys) + m)
quad = pm.frame_quad(Image.open(a.edges), roi)
if quad is None:
    print("no outer line found in", a.edges); sys.exit(2)
if a.corner is None:
    if a.roll is None:
        print("no corner photograph and no --roll: which way is upright is unknown"); sys.exit(2)
    pm.save_quad(quad, a.quad, a.roll, False, "corners: the outer line of the edges card in %s, looked for where %s was bright; the turn kept from before (%d): the corner card of the run that follows says whether it is right" % (os.path.basename(a.edges), os.path.basename(a.white), a.roll))
    print(json.dumps({"corners": quad, "roll": a.roll, "mirror": False}))
    sys.exit(0)
img = Image.open(a.corner)
best = None
for roll in range(4):
    rect, _ = pm.rectify(img, pm.turned(quad, roll, 0))
    x = np.asarray(rect).astype(float).mean(axis=2)
    # the mark is the brightest thing on the card
    thr = (x.max() + np.median(x)) / 2
    ys, xs = np.nonzero(x > thr)
    if len(xs) == 0:
        continue
    d = ((xs.mean() - 70) ** 2 + (ys.mean() - 70) ** 2) ** 0.5
    if best is None or d < best[0]:
        best = (d, roll, [round(float(xs.mean()), 1), round(float(ys.mean()), 1)])
if best is None:
    print("no mark found in", a.corner); sys.exit(2)
pm.save_quad(quad, a.quad, best[1], False, "corners: the outer line of the edges card in %s, looked for where %s was bright; upright from the corner mark in %s (%.1f px from where it was drawn)" % (os.path.basename(a.edges), os.path.basename(a.white), os.path.basename(a.corner), best[0]))
print(json.dumps({"corners": quad, "roll": best[1], "mirror": False, "mark_centre": best[2], "off_by_px": round(best[0], 1)}))
