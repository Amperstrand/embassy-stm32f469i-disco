"""teartrace — when the panel was torn: the page's recording against the firmware's log.

The bench has two instruments, and they answer different questions. A photograph says
*what* the panel shows, and places it in time to about 0.15 s. A recording says *when*, to
a frame, if it is placed against the firmware. `benchrun.py follow` writes the firmware's
log with the host's clock in milliseconds before every line; the page's recorder
(`control?record=on`) writes the video. Both see one event: the card coming up. This finds
that frame, puts the two clocks together, and says of each burst of the firmware's lines
which frames of the recording were torn, and for how long the picture was gone.

    python3 teartrace.py trace --recording R.webm --rtt RUN/rtt.log --rig RIG.json \\
        --hold read_before --bursts 'READWHILEUP round (\\d+)' [--out trace.json]

`--frames DIR --pts FILE` takes frames already extracted (`ffmpeg -vsync 0`, and `ffprobe
-show_entries frame=pts_time`, one time a line) in place of the recording.

A frame is *torn* when its agreement with the whole card is under `--torn` (0.90), and
*touched* under `--touched` (0.97). The whole card is the median of the hold between the
anchor's line and the first burst, where nothing reads. The card is taken to be on the panel
`--shift` seconds (0.13) before the line that follows its drawing was read: the firmware draws,
then says `HOLD`, and the host reads the line some milliseconds later. A burst is every line
that matches `--bursts`, named by its first group (by the whole match without a group); its
frames are those between its first and its last line as the host read them, a frame wider
either way. The host's clock on a line is an upper bound of when the firmware wrote it.

One pass of one firmware to a run: the anchor is the first time the card comes up — a rise in
the picture's brightness that stays, after half a second of a darker panel (the flash). A
recording that begins with its card already up, or a second pass of another firmware in the
same recording, has no such rise where it is wanted: give `--up-frame`.
"""

import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import opticalhil as oh  # noqa: E402
import panelrig as pr  # noqa: E402

TORN, TOUCHED = 0.90, 0.97  # agreement with the whole card under which a frame is torn, and touched
SHIFT = 0.13  # s: the card is on the panel before the line that follows its drawing was read
CARD_FRAMES = 60  # at most, that the whole card is the median of


def extract(recording, work):
    """The recording's frames (`ffmpeg -vsync 0`, into `work`) and each one's time, from `ffprobe`."""
    ff = subprocess.run(["ffmpeg", "-v", "error", "-i", recording, "-vsync", "0", "-q:v", "3", os.path.join(work, "%06d.jpg")], capture_output=True, text=True)
    if ff.returncode:
        raise SystemExit("ffmpeg could not read %s: %s" % (recording, ff.stderr.strip()[-400:]))
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "frame=pts_time", "-of", "csv=p=0", recording],
        check=True, capture_output=True, text=True,
    ).stdout
    pts = [float(x) for x in out.split()]
    paths = sorted(glob.glob(os.path.join(work, "*.jpg")))
    if len(paths) != len(pts):
        raise SystemExit("%d frames and %d times: the recording does not account for its frames" % (len(paths), len(pts)))
    return paths, pts


def log_lines(path):
    """The lines `benchrun.py follow` kept: the host's clock in seconds, and the line."""
    out = []
    for line in open(path, errors="replace").read().splitlines():
        m = re.match(r"^(\d+) (.*)$", line)
        if m:
            out.append((int(m.group(1)) / 1000.0, m.group(2)))
    return out


def comes_up(lum, frame_s):
    """The frame the card comes up at (0-based): the first frame of the first rise that stays —
    the panel dark, or held on what the last firmware left, for half a second, and then the card.
    A tear and the picture's return after it are later and smaller, or not sustained from a low
    level; a burst torn through for long would not be told from a card, so the anchor is the first.
    None when there is no such rise."""
    lum = np.asarray(lum, np.float64)
    half, stay = max(3, round(0.5 / frame_s)), max(3, round(1.0 / frame_s))
    if len(lum) < 2 * half + stay:
        return None
    low, high = np.percentile(lum, [5, 95])
    least = max(12.0, 0.3 * (high - low))  # a rise worth a card
    mean = np.convolve(lum, np.ones(3) / 3, mode="valid")  # mean[i]: frames i .. i + 2
    for i in range(5, len(lum) - stay - 3):
        before, after = np.median(lum[max(0, i - half) : i - 2]), np.median(lum[i + 3 : i + 3 + half])
        rise = after - before
        quarter = before + 0.25 * rise
        if rise >= least and lum[i] >= quarter and mean[i : i + stay].min() >= before + 0.6 * rise:
            return i
    return None


def whole_card(paths, first, last, rig):
    """The median, as the panel, of frames `first` .. `last` (0-based, `last` not included), `CARD_FRAMES` of them
    at most: the picture the panel held where nothing read. A tear that came between would be fewer than half."""
    span = list(range(first, last))
    step = max(1, round(len(span) / CARD_FRAMES))
    stack = np.stack([rig.rectify(np.asarray(Image.open(paths[i]).convert("RGB")))[0] for i in span[::step]])
    card = np.empty(stack.shape[1:], np.uint8)
    for y in range(0, stack.shape[1], 80):  # a row at a time would be slow; eighty rows keep the median small
        card[y : y + 80] = np.median(stack[:, y : y + 80], axis=0).astype(np.uint8)
    return card, (span[0] + 1, span[-step] + 1), len(span[::step])


def trace(paths, pts, rig, lines, hold, bursts, shift=SHIFT, torn=TORN, touched=TOUCHED, up=None, after=4.0):
    """The recording (`paths`, each frame's time `pts`) against the log (`lines`), by one anchor:
    the card coming up in the video, and the first `HOLD <hold>` line in the log."""
    pts = np.asarray(pts, np.float64)
    hold_t = next((t for t, line in lines if re.search(r"\bHOLD %s\b" % re.escape(hold), line)), None)
    if hold_t is None:
        raise SystemExit("no HOLD %s in the log" % hold)

    def panel(i):
        return rig.rectify(np.asarray(Image.open(paths[i]).convert("RGB")))[0]

    lum = [float(pr.gray(panel(i)).mean()) for i in range(len(paths))]
    frame = float(np.median(np.diff(pts)))
    if up is None:
        up = comes_up(lum, frame)
        if up is None:
            raise SystemExit("the card's arrival was not found in the recording: no rise in brightness that stays; give --up-frame")
    else:
        up = up - 1

    def to_video(t):
        return float(pts[up] + (t - hold_t) - shift)

    named = {}
    for t, line in lines:
        m = re.search(bursts, line)
        if m:
            named.setdefault(m.group(1) if m.groups() else m.group(0), []).append(t)
    if not named:
        raise SystemExit("no line of the log matches %s" % bursts)
    order = sorted(named, key=lambda k: named[k][0])
    first, last = to_video(named[order[0]][0]), to_video(named[order[-1]][-1])
    # the whole card: the hold between the card coming up and the first burst, two frames short of it
    whole = [i for i in range(up + 3, len(pts)) if pts[i] <= first - 2 * frame]
    if len(whole) < 5:
        raise SystemExit("the first burst begins within a few frames of the card coming up: no whole card to judge by (is --up-frame right?)")
    card, card_frames, card_of = whole_card(paths, whole[0], whole[-1] + 1, rig)
    # the card is up from the first frame that shows it: the rise may begin a frame or two early, half-lit
    for i in range(max(0, up - 6), up):
        if oh.agrees(panel(i), card)[0] >= torn:
            up = i
            break
    first, last = to_video(named[order[0]][0]), to_video(named[order[-1]][-1])
    lo, hi = up + 1, min(len(pts) - 1, int(np.searchsorted(pts, last + after)))
    agree = {i: oh.agrees(panel(i), card)[0] for i in range(lo, hi + 1)}

    def inside(a, b):
        return [i for i in range(lo, hi + 1) if a - frame <= pts[i] <= b + frame]

    out = {name: named[name] for name in order}
    result = dict(frames=len(paths), frame_s=round(frame, 4), up_frame=up + 1, up_s=round(float(pts[up]), 3), hold=hold,
                  hold_seen_s=round(hold_t, 3), shift_s=shift, card_frames=list(card_frames), card_of=card_of,
                  torn_at=torn, touched_at=touched, bursts={})
    windows = {}
    for name in order:
        a, b = to_video(out[name][0]), to_video(out[name][-1])
        win = inside(a, b)
        windows[name] = (a, b, win)
        ag = np.array([agree[i] for i in win], np.float64)
        result["bursts"][name] = dict(
            reads=len(out[name]), as_the_clock_read_s=round(out[name][-1] - out[name][0], 3), first_s=round(a, 3), last_s=round(b, 3),
            frames=len(win), torn=int((ag < torn).sum()), touched=int((ag < touched).sum()),
            lowest=round(float(ag.min()), 3) if len(ag) else None, mean=round(float(ag.mean()), 3) if len(ag) else None,
            pattern="".join("T" if x < torn else ("t" if x < touched else ".") for x in ag))
    intervals = []
    for i in range(lo, hi + 1):
        if agree[i] < torn:
            if intervals and intervals[-1]["to_frame"] == i - 1:  # the frame before it was torn too: the same interval goes on
                it = intervals[-1]
                it.update(to_frame=i, to_s=round(float(pts[i]), 3), lowest=min(it["lowest"], agree[i]))
            else:
                intervals.append(dict(from_frame=i, to_frame=i, from_s=round(float(pts[i]), 3), to_s=round(float(pts[i]), 3), lowest=agree[i]))
    # said as the frames are numbered, from 1
    result["intervals"] = [dict(from_frame=it["from_frame"] + 1, to_frame=it["to_frame"] + 1, frames=it["to_frame"] - it["from_frame"] + 1,
                                from_s=it["from_s"], to_s=it["to_s"], lowest=it["lowest"]) for it in intervals]
    # outside every burst: a frame's width clear of its lines on either side, for a frame that straddles a burst's edge is neither
    edge = set(i for _, _, win in windows.values() if win for i in range(win[0] - 1, win[-1] + 2))
    outside = np.array([agree[i] for i in range(lo, hi + 1) if i not in edge], np.float64)
    result["outside_bursts"] = dict(frames=int(len(outside)), lowest=round(float(outside.min()), 3) if len(outside) else None,
                                    mean=round(float(outside.mean()), 4) if len(outside) else None)
    result["lum"] = [round(x, 2) for x in lum]
    return result


def report(result):
    """The table, as the evidence records have it."""
    print("%d frames, %.2f frames a second; the card up at frame %d (%.2f s); HOLD %s read at %.3f; whole card = the median of frames %d-%d" % (
        result["frames"], 1 / result["frame_s"], result["up_frame"], result["up_s"], result["hold"], result["hold_seen_s"], result["card_frames"][0], result["card_frames"][1]))
    print("%-12s %5s %7s %6s %5s %7s %-16s" % ("burst", "reads", "as read", "frames", "torn", "touched", "agreement"))
    for name, b in result["bursts"].items():
        print("%-12s %5d %6.2fs %6d %5d %7d %.2f .. %.2f" % (name, b["reads"], b["as_the_clock_read_s"], b["frames"], b["torn"], b["touched"], b["lowest"], b["mean"]))
        print("             %s" % b["pattern"])
    for it in result["intervals"]:
        print("torn %.2f .. %.2f s, %d frame%s, lowest %.2f" % (it["from_s"], it["to_s"], it["frames"], "" if it["frames"] == 1 else "s", it["lowest"]))
    o = result["outside_bursts"]
    print("outside every burst: %d frames, lowest %s, mean %s" % (o["frames"], o["lowest"], o["mean"]))


def cmd_trace(args):
    work = None
    try:
        if args.frames:
            paths = sorted(glob.glob(os.path.join(args.frames, "*.jpg")))
            pts = [float(x) for x in open(args.pts).read().split()]
            if not paths:
                raise SystemExit("no frames in %s" % args.frames)
            if len(paths) != len(pts):
                raise SystemExit("%d frames and %d times" % (len(paths), len(pts)))
        else:
            work = tempfile.mkdtemp(prefix="teartrace-")
            paths, pts = extract(args.recording, work)
        result = trace(paths, pts, pr.Rig.load(args.rig), log_lines(args.rtt), args.hold, args.bursts, args.shift, args.torn, args.touched, args.up_frame, args.after)
    finally:
        if work:
            shutil.rmtree(work, ignore_errors=True)
    report(result)
    if args.out:
        with open(args.out, "w") as f:
            json.dump(result, f, indent=1)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="what", required=True)
    t = sub.add_parser("trace", help="the recording against the log: which frames were torn, and when")
    t.add_argument("--recording", help="the page's .webm")
    t.add_argument("--frames", help="a directory of frames already extracted, instead of the recording")
    t.add_argument("--pts", help="each frame's time, one a line (with --frames)")
    t.add_argument("--rtt", required=True, help="follow's rtt.log: the host's clock before every line of the firmware")
    t.add_argument("--rig", required=True, help="the rig of the recording's place")
    t.add_argument("--hold", required=True, help="the HOLD line whose card coming up is the anchor")
    t.add_argument("--bursts", required=True, help="a regular expression over the log's lines; its first group names a burst")
    t.add_argument("--shift", type=float, default=SHIFT, help="seconds the card is up before its HOLD line was read (default %(default)s)")
    t.add_argument("--torn", type=float, default=TORN, help="agreement under which a frame is torn (default %(default)s)")
    t.add_argument("--touched", type=float, default=TOUCHED, help="agreement under which a frame is touched (default %(default)s)")
    t.add_argument("--up-frame", type=int, help="the frame the card comes up at, from 1, if not to be found")
    t.add_argument("--after", type=float, default=4.0, help="seconds after the last burst's line to judge to (default %(default)s)")
    t.add_argument("--out", help="write the whole of it here, as JSON")
    t.set_defaults(fn=cmd_trace)
    args = ap.parse_args(argv)
    if not args.fn:
        ap.error("say what to do")
    args.fn(args)


if __name__ == "__main__":
    main()
