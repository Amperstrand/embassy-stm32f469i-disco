#!/usr/bin/env python3
"""qr-check — the static codes, decoded from the camera's photographs of them.

    python3 qr-check.py DIR [--payloads qr-payloads.json]

DIR holds `NN-qr_<code>.jpg` from cam-follow.sh of `qr_static`. Each photograph is
decoded whole with zxing-cpp at its full resolution, then as the phone's page would see
it: the video frame's 1920 px on the long side (what a 60 fps stream carries), and the
640-px downscale the page used before it cropped to the panel.
"""
import argparse
import glob
import json
import os
import sys
import time

import numpy as np
import zxingcpp
from PIL import Image

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("dir")
ap.add_argument("--payloads", default=os.path.join(os.environ.get("PANEL_CAM_OUT", "/tmp/panel-cam"), "qr-payloads.json"))
a = ap.parse_args()
payloads = json.load(open(a.payloads))["static"]

print("| code | modules, px a module | the photograph | at 1920 px (the video) | at 640 px (the old page) |")
print("|---|---|---|---|---|")
for photo in sorted(glob.glob(os.path.join(a.dir, "*qr_*.jpg"))):
    name = os.path.basename(photo).split("qr_", 1)[1][:-4]
    im = Image.open(photo).convert("RGB")
    expected = [p for p in payloads if p.startswith("AMP-STATIC-" + name.upper().replace("STATIC_", ""))]
    cells = []
    for label, size in (("the photograph", None), ("1920", 1920), ("640", 640)):
        if size:
            k = size / max(im.size)
            frame = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
        else:
            frame = im
        t = time.perf_counter()
        found = zxingcpp.read_barcodes(np.asarray(frame), formats=zxingcpp.BarcodeFormat.QRCode)
        ms = (time.perf_counter() - t) * 1000
        text = found[0].text if found else None
        ok = text is not None and any(text == p for p in expected)
        cells.append("%s (%.0f ms)" % ("decoded, as sent" if ok else ("**WRONG** " + (text or "")[:20] if text else "**not decoded**"), ms))
    px = name.rsplit("_", 1)[1]
    print("| %s | %s | %s |" % (name, px, " | ".join(cells)))
