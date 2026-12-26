"""`benchrun.py` without a camera or a bench: what a photograph is asked by, and the wait for the
camera's colour to stand still after a change."""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import benchrun  # noqa: E402


def test_a_photograph_is_asked_for_with_what_the_host_wants_and_kept_with_its_account(tmp_path, monkeypatch):
    asked = []
    monkeypatch.setattr(benchrun, "ask", lambda port, path, query=None, *a, **k: asked.append(query) or (200, b"jpeg-bytes", {"settings": json.dumps({"zoom": 1.2, "mc": [1, 2, 3]})}))
    monkeypatch.setattr(benchrun, "get", lambda port, path, timeout=10: {"frame_age_ms": 12.5, "same_frame_as_last": False, "host_wait_s": 0.3})
    rec = benchrun.grab(8765, str(tmp_path), "01-card", "tag", zoom=1.2, ev=-1.5, fresh=0)
    assert asked == [{"kind": "video", "zoom": 1.2, "ev": -1.5, "fresh": 0}]
    assert rec["frame_age_ms"] == 12.5 and rec["settings"] == {"zoom": 1.2, "mc": [1, 2, 3]} and rec["asked_for"] == {"zoom": 1.2, "ev": -1.5}
    assert (tmp_path / "01-card.jpg").read_bytes() == b"jpeg-bytes"
    assert json.loads((tmp_path / "01-card.json").read_text())["card"] == "01-card"


def test_a_frame_the_camera_had_not_refreshed_is_asked_for_again_and_then_kept_with_its_account(tmp_path, monkeypatch):
    answers = [(204, b"", {}), (204, b"", {}), (200, b"jpeg-bytes", {"settings": "null"}), (204, b"", {})]
    monkeypatch.setattr(benchrun, "ask", lambda port, path, query=None, *a, **k: answers.pop(0) if len(answers) > 1 else (204, b"", {}))
    monkeypatch.setattr(benchrun, "get", lambda port, path, timeout=10: {"frame_age_ms": 900.0})
    monkeypatch.setattr(benchrun.time, "sleep", lambda s: None)
    rec = benchrun.grab(8765, str(tmp_path), "02-card", "tag", fresh=0)
    assert rec["frame_age_ms"] == 900.0 and (tmp_path / "02-card.jpg").exists()  # kept on the third ask
    assert benchrun.grab(8765, str(tmp_path), "03-card", "tag", retries=0)["error"]["attempts"] == 1


def test_settle_waits_until_the_cameras_colour_stands_still(tmp_path, monkeypatch):
    colours = iter([[24, 25, 25], [94, 100, 105], [95, 100, 105]])
    asked, slept, said = [], [], []
    monkeypatch.setattr(benchrun, "ask", lambda port, path, query=None, *a, **k: asked.append(query) or (200, b"", {}))
    monkeypatch.setattr(benchrun, "grab", lambda port, out, name, tag, *a, **k: {"settings": {"mc": next(colours)}})
    monkeypatch.setattr(benchrun.time, "sleep", slept.append)
    benchrun.settle(8765, str(tmp_path), "t", 1.2, -1.5, None, None, 6, said.append)
    assert asked == [{"zoom": 1.2, "ev": -1.5}]
    assert slept == [6, 2, 2]  # the settle, then two frames two seconds apart: the second had not moved
    assert "steady after 4 s more" in said[-1] and "mean colour [95, 100, 105]" in said[-1]


def test_settle_gives_up_waiting_after_steady_s(tmp_path, monkeypatch):
    colours = iter([[10 * (i % 2 + 1)] * 3 for i in range(100)])
    slept, said = [], []
    monkeypatch.setattr(benchrun, "ask", lambda *a, **k: (200, b"", {}))
    monkeypatch.setattr(benchrun, "grab", lambda *a, **k: {"settings": {"mc": next(colours)}})
    monkeypatch.setattr(benchrun.time, "sleep", slept.append)
    benchrun.settle(8765, str(tmp_path), "t", None, None, None, None, 1, said.append)
    assert len(slept) == 1 + benchrun.STEADY_S // 2 and "still moving after %d s" % benchrun.STEADY_S in said[-1]


def test_follow_keeps_when_each_hold_was_seen_and_spaces_a_runs_photographs(tmp_path, monkeypatch):
    class Firmware:
        """probe-rs as the bench sees it: a log that grows a hold at a time."""

        def __init__(self, *a, stdout=None, **k):
            r, w = os.pipe()
            self.stdout, self.pen, self.polls, self.returncode = os.fdopen(r, "rb"), os.fdopen(w, "wb"), 0, None

        def poll(self):
            self.polls += 1
            self.pen.write({1: b"[INFO ] HOLD before\n", 3: b"[INFO ] HOLD during\n[INFO ] HOLD after\n"}.get(self.polls, b""))
            self.pen.flush()
            return self.returncode

        def send_signal(self, sig):
            self.pen.close()  # the firmware's log ends

        def wait(self, *a):
            return 0

    elf = tmp_path / "app.elf"
    elf.write_bytes(b"\x7fELF")
    shots, slept, said = [], [], []
    monkeypatch.setattr(benchrun.subprocess, "Popen", Firmware)
    monkeypatch.setattr(benchrun, "settle", lambda *a, **k: None)

    def grab(port, out, shot, *a, **k):
        shots.append(shot)
        (tmp_path / "run" / (shot + ".jpg")).write_bytes(b"jpeg")
        return {"bytes": 4, "settings": {}}

    monkeypatch.setattr(benchrun, "grab", grab)
    monkeypatch.setattr(benchrun.time, "sleep", slept.append)
    monkeypatch.setattr(benchrun, "say", said.append)
    a = benchrun.argparse.Namespace(out=str(tmp_path), tag="run", elf=str(elf), firmware="", probe="p", chip="c", port=8765, zoom=1.0, ev=-1.5, exp=None, iso=None,
                                    settle_camera=6, max=60, settle=None, skip=None, many=["during=2"], shots=1, interval=0.25, fresh=0, until="after")
    assert benchrun.cmd_follow(a) == 0
    held = json.loads((tmp_path / "run" / "holds.json").read_text())
    assert [h["name"] for h in held] == ["before", "during", "after"] and [h["index"] for h in held] == [1, 2, 3]
    assert held[0]["seen_at"] <= held[1]["seen_at"] <= held[2]["seen_at"]
    assert shots == ["01-before", "02-during-k1", "02-during-k2", "03-after"] and 0.25 in slept  # a wait between a run's photographs, none after the last
    assert slept[0] == 0.1 and 6.0 not in slept and said[1].startswith("photographs of a series")  # into each hold a tenth of a second, not the six of a card, and said
    assert [s for s in said if "HOLD" in s][:1] == ["01 HOLD before seen"]
    lines = (tmp_path / "run" / "rtt.log").read_text().splitlines()
    assert [line.split(" ", 1)[1] for line in lines] == ["[INFO ] HOLD before", "[INFO ] HOLD during", "[INFO ] HOLD after"]  # each with the host's ms before it
    assert all(0 < int(line.split(" ", 1)[0]) <= held[2]["seen_at"] * 1000 for line in lines)
