#!/usr/bin/env python3
"""qr-rate — what the phone's page decoded of the stream, against what was sent.

    python3 qr-rate.py DIR [--payloads qr-payloads.json]

DIR holds `decodes.jsonl` from the page (batches of [t, text, decode ms], with
`#mark <phase>` lines where the host marked) and `rtt.log` of `qr_stream` (one `QR s####`
a code, in order, with the time its draw took). Per phase: the codes the panel showed,
the codes the page decoded (unique), the decode rate, the goodput, the decode time.
"""
import argparse
import json
import os
import re
import sys

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("dir")
ap.add_argument("--payloads", default=os.path.join(os.environ.get("PANEL_CAM_OUT", "/tmp/panel-cam"), "qr-payloads.json"))
a = ap.parse_args()
payloads = {("AMP1-%04d-" % i): p for i, p in enumerate(json.load(open(a.payloads))["stream"])}
data_chars = len(next(iter(payloads.values()))) 

rows = []
for line in open(os.path.join(a.dir, "decodes.jsonl")):
    line = line.strip()
    if line:
        d = json.loads(line)
        rows.append((d["t_ms"], d["text"], d.get("decode_ms", 0)))
marks = [(t, m) for t, m, _ in rows if m.startswith("#mark ")]
decodes = [(t, m, ms) for t, m, ms in rows if not m.startswith("#mark ")]
rtt = open(os.path.join(a.dir, "rtt.log"), errors="replace").read()
shown = re.findall(r"QR (s\d{4}) draw_us=(\d+)", rtt)
draws = [int(d) for _, d in shown]
print("| phase | seconds | codes shown | decoded (all) | unique | unique / shown | decodes a second | data a second | a decode took (ms, median / max) |")
print("|---|---|---|---|---|---|---|---|---|")
for i, (t0, m) in enumerate(marks):
    t1 = marks[i + 1][0] if i + 1 < len(marks) else (decodes[-1][0] if decodes else t0)
    phase = m.split(" ", 1)[1]
    rate = int(phase.rsplit("fps", 1)[1])  # qr_inplace_fps8, qr_swapped_fps8
    secs = (t1 - t0) / 1000.0
    got = [(t, text, ms) for t, text, ms in decodes if t0 <= t < t1]
    ids = set()
    wrong = 0
    for _, text, _ in got:
        if text in payloads.values():
            ids.add(next(k for k, v in payloads.items() if v == text))
        else:
            wrong += 1
    shown_n = int(round(secs * rate))
    ms = sorted(m for _, _, m in got if m)
    print("| %s | %.1f | %d | %d | %d | %.2f | %.1f | %.0f B | %s / %s |" % (
        phase, secs, shown_n, len(got), len(ids), len(ids) / max(shown_n, 1), len(got) / max(secs, 0.1),
        len(ids) * data_chars / max(secs, 0.1),
        ms[len(ms) // 2] if ms else "-", ms[-1] if ms else "-"))
if wrong:
    print("\n%d decodes were not one of the stream's codes" % wrong)
if draws:
    draws.sort()
    print("\nthe firmware's draw of one code: median %d us, max %d us over %d codes" % (draws[len(draws) // 2], draws[-1], len(draws)))
