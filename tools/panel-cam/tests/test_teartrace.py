"""teartrace on a recording no camera took: frames made here, dark, then a card, torn where
a test says; a log made here with the host's clock on every line. The test knows where it put
the tears, so it knows what the trace must say.

    pytest tools/panel-cam/tests/test_teartrace.py
"""

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent
sys.path.insert(0, str(TOOLS))

import teartrace as tt  # noqa: E402

FPS = 30.0
UP = 10  # the frame the card comes up at (from 0): before it, the panel is dark
TORN_A = range(32, 38)  # burst a: six frames torn together
TORN_B = (53, 57, 58)  # burst b: one frame, then two
HOLD = 1000.0  # the host's clock, in s, on `HOLD cadence_before`
AFTER = {"a": 0.8, "b": 1.5}  # s after the HOLD that each burst's lines begin
RIG = {"method": "test", "homography": [[1, 0, 0], [0, 1, 0], [0, 0, 1]], "panel": [480, 800], "photo": [480, 800], "error": 0.0, "run": 0}


def blocks(seed):
    """A picture with something in every part of the panel: blocks of a fixed noise."""
    rng = np.random.default_rng(seed)
    return np.repeat(np.repeat(rng.integers(30, 226, (20, 12)).astype(np.uint8), 40, axis=0), 40, axis=1)[:, :480]


def frame(i, noise):
    if i < UP:
        return np.full((800, 480, 3), 5, np.uint8)
    pic = blocks(7)
    if i in TORN_A or i in TORN_B:
        pic = np.vstack([blocks(11)[:495], pic[495:]])  # another picture over the top 62 per cent, as the panel showed lines
    return np.clip(pic[:, :, None].astype(np.int16) + noise.integers(-3, 4, (800, 480, 3)), 0, 255).astype(np.uint8)


def shoot(tmp_path):
    d = tmp_path / "f"
    d.mkdir()
    noise = np.random.default_rng(3)
    n = 120
    for i in range(n):
        Image.fromarray(frame(i, noise)).save(d / ("%06d.jpg" % (i + 1)), quality=95)
    pts = tmp_path / "pts.txt"
    pts.write_text("".join("%.6f\n" % (i / FPS) for i in range(n)))
    return d, pts


def log(tmp_path):
    lines = ["%d      Finished in 2.5s" % round((HOLD - 3) * 1000), "%d [INFO ] HOLD cadence_before (x.rs:121)" % round(HOLD * 1000)]
    lines += ["%d [INFO ] READ a %02X = 9c 00 00 00" % (round((HOLD + AFTER["a"] + k * 0.02) * 1000), k) for k in range(15)]
    lines += ["%d [INFO ] READ b %02X = 00" % (round((HOLD + AFTER["b"] + k * 0.03) * 1000), k) for k in range(15)]
    lines.append("%d [INFO ] HOLD cadence_after (x.rs:140)" % round((HOLD + 2.5) * 1000))
    rtt = tmp_path / "rtt.log"
    rtt.write_text("\n".join(lines) + "\n")
    return rtt


def test_trace_says_which_frames_of_each_burst_were_torn_and_when(tmp_path, capsys):
    d, pts = shoot(tmp_path)
    rtt = log(tmp_path)
    rig = tmp_path / "rig.json"
    rig.write_text(json.dumps(RIG))
    out = tmp_path / "trace.json"
    tt.main(["trace", "--frames", str(d), "--pts", str(pts), "--rtt", str(rtt), "--rig", str(rig),
             "--hold", "cadence_before", "--bursts", r"READ (\w+)", "--out", str(out)])
    r = json.loads(out.read_text())
    # the anchor: the card up at frame 11 as the frames are numbered, the log's HOLD at 1000.0, the shift of 0.13 s
    assert (r["up_frame"], r["hold_seen_s"], r["shift_s"]) == (UP + 1, HOLD, 0.13)
    # the whole card: the median of the hold between the card up (three frames on) and two frames before burst a
    assert (r["card_frames"], r["card_of"]) == ([14, 29], 16)
    # burst a: the lines 0.80 .. 1.08 s after the HOLD are at 1.00 .. 1.28 s of the video; a frame is judged wider either way
    a, b = r["bursts"]["a"], r["bursts"]["b"]
    assert (a["reads"], a["as_the_clock_read_s"], a["frames"], a["torn"]) == (15, 0.28, 10, 6)
    assert a["pattern"] == "..TTTTTT.."
    assert (b["reads"], b["as_the_clock_read_s"], b["frames"], b["torn"]) == (15, 0.42, 14, 3)
    assert b["pattern"] == "..T...TT......"
    assert a["lowest"] < 0.9 and a["mean"] < 0.9  # torn is another picture, not the card moved
    assert [(i["from_frame"], i["to_frame"], i["frames"]) for i in r["intervals"]] == [(33, 38, 6), (54, 54, 1), (58, 59, 2)]
    # 109 frames judged from the card up; 28 of them at the two bursts and their edges: 81 outside, all whole
    assert r["outside_bursts"]["frames"] == 81
    assert r["outside_bursts"]["lowest"] > 0.97  # whole everywhere else
    said = capsys.readouterr().out
    assert "the card up at frame 11 (0.33 s); HOLD cadence_before read at 1000.000; whole card = the median of frames 14-29" in said
    assert "torn 1.07 .. 1.23 s, 6 frames, lowest" in said and "torn 1.90 .. 1.93 s, 2 frames, lowest" in said
    assert "outside every burst: 81 frames" in said
    # and by hand, the same: the frame the card comes up at, given
    out.unlink()
    tt.main(["trace", "--frames", str(d), "--pts", str(pts), "--rtt", str(rtt), "--rig", str(rig), "--hold", "cadence_before",
             "--bursts", r"READ (\w+)", "--up-frame", "11", "--out", str(out)])
    assert json.loads(out.read_text())["bursts"] == r["bursts"]


def test_comes_up_is_the_first_rise_that_stays_and_the_log_keeps_the_host_clock(tmp_path):
    step = [5.0] * 20 + [70.0] * 120
    ramp = [5.0] * 20 + [30.0, 44.0, 60.0] + [70.0] * 120
    # a panel that goes dark again for long, later: the first card is still the anchor
    again = [5.0] * 20 + [70.0] * 90 + [20.0] * 60 + [70.0] * 60
    assert (tt.comes_up(step, 1 / FPS), tt.comes_up(ramp, 1 / FPS), tt.comes_up(again, 1 / FPS)) == (20, 20, 20)
    # a recording that begins with its card up has no rise to anchor by: what is found is later, and is not the card's arrival
    assert tt.comes_up([70.0] * 60 + [20.0] * 60 + [70.0] * 60, 1 / FPS) == 120
    # and a panel that never changes has none: the trace refuses rather than anchor at its first frame
    assert tt.comes_up([70.0] * 200, 1 / FPS) is None
    rtt = tmp_path / "rtt.log"
    rtt.write_text("1798319311459 [INFO ] HOLD x\nnot a line of the log\n1798319311505 [INFO ] READ y\n")
    assert tt.log_lines(str(rtt)) == [(1798319311.459, "[INFO ] HOLD x"), (1798319311.505, "[INFO ] READ y")]


def test_a_burst_before_the_card_is_refused(tmp_path, capsys):
    d, pts = shoot(tmp_path)
    rtt = log(tmp_path)
    rig = tmp_path / "rig.json"
    rig.write_text(json.dumps(RIG))
    rtt.write_text("%d [INFO ] HOLD cadence_before\n%s\n" % (round(HOLD * 1000), "\n".join(
        "%d [INFO ] READ a = 00" % round((HOLD - 1.5 + k * 0.02) * 1000) for k in range(15))))
    try:
        tt.main(["trace", "--frames", str(d), "--pts", str(pts), "--rtt", str(rtt), "--rig", str(rig), "--hold", "cadence_before", "--bursts", r"READ (\w+)"])
    except SystemExit as e:
        assert "no whole card to judge by" in str(e)
    else:
        raise AssertionError("a burst that ends before the card is up was traced")
    # a panel that shows one card from the first frame: nothing to anchor by, and the trace says so
    for i in range(1, 121):
        Image.fromarray(frame(UP + 40, np.random.default_rng(3))).save(d / ("%06d.jpg" % i), quality=95)
    try:
        tt.main(["trace", "--frames", str(d), "--pts", str(pts), "--rtt", str(rtt), "--rig", str(rig), "--hold", "cadence_before", "--bursts", r"READ (\w+)"])
    except SystemExit as e:
        assert "give --up-frame" in str(e)
    else:
        raise AssertionError("a recording with no card's arrival was anchored")
