#!/usr/bin/env python3
"""qr-crop — where the panel shows a code, in the video frame's pixels, for the page to decode.

    python3 qr-crop.py rig.json [side_px] [--video 1920x1440]

The code is a square of `side_px` panel pixels centred on the 480x800 panel. Its corners
go through the rig's quad (from the stills' pixels, 4000x3000) into the video frame's
pixels, with a module's margin; printed as x,y,w,h for `/control?crop=`. The rig file
must be the session's: a quad from another zoom puts the crop elsewhere (2026-12-21).
"""
import argparse
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import panelmeasure as pm  # noqa: E402

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("rig")
ap.add_argument("side", type=int, nargs="?", default=462, help="the code's side in panel pixels, quiet zone included")
ap.add_argument("--margin", type=int, default=6, help="panel pixels to add on each side")
ap.add_argument("--video", default="1920x1440")
ap.add_argument("--still", default="4000x3000")
a = ap.parse_args()
quad, roll, mirror = pm.load_rig(a.rig)
q = np.array(pm.turned(quad, roll, mirror), dtype=float)  # the rectified panel's corners: (0,0), (W,0), (W,H), (0,H)
vw, vh = (int(v) for v in a.video.split("x"))
sw, sh = (int(v) for v in a.still.split("x"))
s = a.side + 2 * a.margin
u0, u1 = (480 - s) / 2, (480 + s) / 2
v0, v1 = (800 - s) / 2, (800 + s) / 2


def at(u, v):  # panel pixel -> still pixel, through the quad (bilinear in the rectified frame)
    x, y = u / 480.0, v / 800.0
    top = q[0] * (1 - x) + q[1] * x
    bot = q[3] * (1 - x) + q[2] * x
    return top * (1 - y) + bot * y


pts = np.array([at(u, v) for u in (u0, u1) for v in (v0, v1)])
x0, y0 = pts.min(axis=0) * (vw / sw, vh / sh)
x1, y1 = pts.max(axis=0) * (vw / sw, vh / sh)
x0, y0 = max(0, int(x0)), max(0, int(y0))
x1, y1 = min(vw, int(np.ceil(x1))), min(vh, int(np.ceil(y1)))
print("%d,%d,%d,%d" % (x0, y0, x1 - x0, y1 - y0))
