#!/usr/bin/env python3
"""latency — draw-to-photon, from a recording of `latency.rs`: every LED change paired with
the band's next crossing of half its luminance.

    python3 latency.py RECORDING.webm [--led x,y] [--band x,y,w,h]

The firmware changes all four LEDs and draws an eighty-row band at the centre of the
panel in the same iteration, the LEDs first. The LED and the band are found in the
recording when not given: the LED as the brightest small region that changes, away from
the panel's centre; the band as the rows about the centre where the change is widest.
One frame of a 27-30 fps recording is 35 ms and the panel's own frame is 24 ms, so one
flip says little; the mean over a hundred does (IDMS 10.3, measured at the centre).
The recorder's header can lie about its rate; the frames' own timestamps are what count.
"""
import argparse
import json
import os
import subprocess

import numpy as np

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("recording")
ap.add_argument("--led", help="x,y of the LED in video pixels")
ap.add_argument("--band", help="x,y,w,h of the band in video pixels")
a = ap.parse_args()


def ffprobe(args):
    return subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0"] + args + [a.recording], capture_output=True, text=True).stdout


pts = np.array([float(x) for x in ffprobe(["-show_entries", "frame=pts_time", "-of", "csv=p=0"]).split() if x])
info = json.loads(ffprobe(["-show_entries", "stream=width,height", "-of", "json"]))["streams"][0]
W, H = int(info["width"]), int(info["height"])
w, h = W // 4, H // 4
raw = os.environ.get("PANEL_CAM_TMP", "/tmp/opencode") + "/latency.gray"
subprocess.run(["ffmpeg", "-v", "error", "-i", a.recording, "-fps_mode", "passthrough", "-vf", "scale=%d:%d" % (w, h),
                "-f", "rawvideo", "-pix_fmt", "gray", "-y", raw], check=True)
data = np.fromfile(raw, dtype=np.uint8)
os.unlink(raw)
n = min(data.size // (w * h), len(pts))
f = data[: n * w * h].reshape(n, h, w).astype(np.float32)
pts = pts[:n]
steps = np.diff(pts)
dur = float(pts[-1] - pts[0]) if n > 1 else 0.0
print("%d frames of %dx%d over %.1f s: %.1f a second; a frame every %.0f ms (median), %.0f to %.0f; read at %dx%d" % (
    n, W, H, dur, (n - 1) / dur if dur else 0, 1000 * np.median(steps), 1000 * steps.min(), 1000 * steps.max(), w, h))

std = f.std(axis=0)
if not (a.led and a.band):
    k = 3
    sm = np.add.reduceat(np.add.reduceat(std, np.arange(0, h, k), axis=0), np.arange(0, w, k), axis=1)
    cy, cx = h // 2, w // 2
    sm[max(0, cy - 30):cy + 30, max(0, cx - 40):cx + 40] = 0  # the band is about the centre
    ly, lx = np.unravel_index(np.argmax(sm), sm.shape)
    led = (lx * k, ly * k, k, k)
    rows = std[cy - 40:cy + 40, :].mean(axis=1)
    by = cy - 40 + int(np.argmax(np.convolve(rows, np.ones(20) / 20, mode="same")))
    across = std[by - 3:by + 3, :].mean(axis=0)
    cols = np.nonzero(across > 0.4 * across.max())[0]
    band = (int(cols.min()), by - 4, int(cols.max() - cols.min()), 8)
else:
    led = tuple(int(v) // 4 for v in a.led.split(",")) + (4, 4)
    band = tuple(int(v) // 4 for v in a.band.split(","))
print("the LED at %s, the band at %s (video pixels)" % (tuple(4 * v for v in led), tuple(4 * v for v in band)))


def box(b):
    x, y, bw, bh = b
    return f[:, y:y + bh, x:x + bw].mean(axis=(1, 2))


L, B = box(led), box(band)


def crossings(sig):
    """When the signal crossed the middle of its range, between the frame before and after."""
    mid = (np.percentile(sig, 5) + np.percentile(sig, 95)) / 2
    up = (sig[:-1] < mid) & (sig[1:] >= mid)
    down = (sig[:-1] >= mid) & (sig[1:] < mid)
    out = []
    for i in np.nonzero(up | down)[0]:
        s0, s1 = sig[i] - mid, sig[i + 1] - mid
        frac = (0 - s0) / (s1 - s0) if s1 != s0 else 0.0
        out.append((pts[i] + frac * (pts[i + 1] - pts[i]), "up" if up[i] else "down"))
    return out


lc, bc = crossings(L), crossings(B)
deltas, unmatched = [], 0
for t, _d in lc:
    # The LEDs are active-low (lit when the firmware's flag is false) and the band is white
    # when it is true: the two move opposite ways, so the way is not matched, only the order.
    nxt = [tb for tb, db in bc if tb > t - 0.02]
    if nxt and min(nxt) - t < 0.2:
        deltas.append((min(nxt) - t) * 1000)
    else:
        unmatched += 1
deltas = np.array(deltas)
print("%d LED changes, %d paired with the band's next crossing, %d unpaired" % (len(lc), len(deltas), unmatched))
if len(deltas):
    print("LED change to the band at half its luminance: mean %.1f ms, median %.1f, min %.1f, max %.1f, sd %.1f (a frame is %.0f ms)" % (
        deltas.mean(), np.median(deltas), deltas.min(), deltas.max(), deltas.std(), 1000 * np.median(steps)))
    hist, edges = np.histogram(deltas, bins=np.arange(np.floor(deltas.min() / 17) * 17, deltas.max() + 34, 17))
    print("histogram (from ms: count):", ", ".join("%.0f: %d" % (e, c) for e, c in zip(edges, hist, strict=False) if c))
    print("the LEDs change before the band is drawn, so this is LED change to photon, the band's own draw included (its time is on the firmware's RTT log).")
