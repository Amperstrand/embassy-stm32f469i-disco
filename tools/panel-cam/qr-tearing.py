#!/usr/bin/env python3
"""qr-tearing — the recording of the stream, frame by frame: what the camera saw.

    python3 qr-tearing.py RECORDING.webm --crop x,y,w,h [--fps 60] [--block 10]

Every frame of the crop is decoded (zxing-cpp). A frame that decodes to nothing between a
decoded code and the next one is a torn frame (half of each, from the framebuffer being
drawn in place while the panel scans it); one between two decodes of the same code is a
dropout (blur, exposure, motion). Blocks of `--block` seconds follow the firmware's phases.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time

import numpy as np
import zxingcpp

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("recording")
ap.add_argument("--crop", required=True, help="x,y,w,h in video pixels")
ap.add_argument("--fps", type=float, default=None, help="the recording's rate if ffprobe cannot say")
ap.add_argument("--block", type=float, default=10.0)
a = ap.parse_args()
x, y, w, h = (int(v) for v in a.crop.split(","))
# A cropped yuv420p frame comes out with even dimensions whatever is asked: ask for even ones,
# or every frame is read with skewed rows (2026-12-21).
w, h = w - (w % 2), h - (h % 2)
probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate,avg_frame_rate,width,height,nb_frames,duration,codec_tag_string",
                        "-of", "json", a.recording], capture_output=True, text=True)
info = json.loads(probe.stdout or "{}").get("streams", [{}])[0]
num, den = info.get("avg_frame_rate", info.get("r_frame_rate", "0/1")).split("/")
fps = float(num) / float(den) if float(den) and float(num) else 0.0
duration = None
if fps < 1:
    # a MediaRecorder file carries no rate in its header: the duration from ffmpeg, the frames once extracted
    count = subprocess.run(["ffmpeg", "-i", a.recording, "-f", "null", "-"], capture_output=True, text=True)
    import re
    secs = re.findall(r"time=(\d+):(\d+):([\d.]+)", count.stderr)
    if secs:
        hh, mm, sec = secs[-1]
        duration = int(hh) * 3600 + int(mm) * 60 + float(sec)
print("recording: %sx%s, %s s, %s frames; %s" % (info.get("width"), info.get("height"), info.get("duration") or duration, info.get("nb_frames") or "-", info.get("codec_tag_string", "")))
out = tempfile.mkdtemp(prefix="qr-tearing-", dir=os.environ.get("PANEL_CAM_TMP", "/tmp/opencode"))
raw = os.path.join(out, "frames.gray")
try:
    # One frame per timestamp (the recorder's header lies about its rate), the crop at half size:
    # still five pixels a module for zxing-cpp, a quarter of the disk. A full disk on a shared
    # host stopped a run on 2026-12-21: whatever happens, the frames go.
    subprocess.run(["ffmpeg", "-v", "error", "-i", a.recording, "-fps_mode", "passthrough",
                    "-vf", "crop=%d:%d:%d:%d,scale=iw/2:ih/2" % (w, h, x, y), "-f", "rawvideo", "-pix_fmt", "gray", "-y", raw],
                   check=True, stderr=subprocess.DEVNULL)  # a frame whose timestamp repeats the last is dropped: the muxer says so, at length
    data = np.fromfile(raw, dtype=np.uint8)
finally:
    if os.path.exists(raw):
        os.unlink(raw)
    os.rmdir(out)
w, h = w // 2, h // 2
n = data.size // (w * h)
frames = data[: n * w * h].reshape(n, h, w)
if duration is not None and duration > 0:
    fps = n / duration
    print("%d frames in %.2f s: %.1f a second" % (n, duration, fps))
ids, ms = [], []
t0 = time.perf_counter()
for i in range(n):
    t = time.perf_counter()
    f = zxingcpp.read_barcodes(frames[i], formats=zxingcpp.BarcodeFormat.QRCode, try_rotate=True, try_downscale=True)
    ms.append((time.perf_counter() - t) * 1000)
    ids.append(f[0].text[5:9] if f and f[0].text.startswith("AMP1-") else None)
print("decoded %d frames in %.1f s (%.1f ms a frame on this host)" % (n, time.perf_counter() - t0, float(np.mean(ms))))
per = max(1, int(round(fps * a.block)))
print("| block | s | frames | decoded | codes seen | a code a second, seen | frames a code | torn frames | dropouts |")
print("|---|---|---|---|---|---|---|---|---|")
for b in range(0, n, per):
    seg = ids[b:b + per]
    dec = [i for i in seg if i]
    # a code is "seen" when it is the code of a frame after a frame of another code (or of none at the start)
    seen = sum(1 for k, i in enumerate(seg) if i and (k == 0 or seg[k - 1] != i))
    torn = drops = 0
    for k, i in enumerate(seg):
        if i is not None or k == 0 or k == len(seg) - 1:
            continue
        prev = next((seg[j] for j in range(k, -1, -1) if seg[j]), None)
        nxt = next((seg[j] for j in range(k, len(seg)) if seg[j]), None)
        if prev is None or nxt is None:
            continue
        if prev != nxt:
            torn += 1
        else:
            drops += 1
    print("| %d | %d | %d | %d | %d | %.1f | %.1f | %d | %d |" % (b // per, b // per * a.block, len(seg), len(dec), seen, seen / a.block, len(dec) / max(seen, 1), torn, drops))
