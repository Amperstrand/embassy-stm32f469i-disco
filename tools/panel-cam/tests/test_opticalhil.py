"""`opticalhil.py` on photographs made as the bench takes them: the rig from a calibration card,
a card against the host's render, a tear, the repeatability of one unchanged screen, and the
defect table of a pass."""

import json
import sys
from argparse import Namespace
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

HERE = Path(__file__).resolve().parent
for p in (HERE.parent, HERE):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import opticalhil as oh  # noqa: E402
import panelrig as pr  # noqa: E402
from test_capcheck import GOOD, SCREENS, card, shoot  # noqa: E402

CAMERA = {"zoom": 1, "ec": -1.5}


def render(kind):
    path = SCREENS / ("10-defect-%s.ppm" % kind)
    if not path.exists():
        pytest.skip("10-defect-%s.ppm is not there: cargo run -p hil-screens --features std --example render" % kind)
    return Image.open(path).convert("RGB")


@pytest.fixture(scope="module")
def rig(tmp_path_factory):
    photo = shoot(card())
    solved = pr.calibrate(photo, (800, 480), 1)  # the render carries run 1
    return oh.save_rig(solved, str(tmp_path_factory.mktemp("rig") / "rig.json"), CAMERA)


def laid(rig, image, seed=3, **where):
    """The panel's pixels as the rig lays them, from a photograph of `image`."""
    return rig.rectify(np.asarray(shoot(image, seed=seed, **where)))[0]


def keep(d, name, image, seed=3, **where):
    """A photograph as `benchrun.py` leaves it: the JPEG and the page's account beside it."""
    path = d / ("%s.jpg" % name)
    shoot(image, seed=seed, **where).save(path, quality=95)
    with open(d / ("%s.json" % name), "w") as f:
        json.dump(dict(GOOD, settings=dict(GOOD["settings"], **CAMERA)), f)
    return str(path)


# --- the rig and the host's picture
def test_a_card_photographed_again_lays_over_its_own_render_and_no_other(rig):
    good = laid(rig, render("good"), seed=5)
    agreement, same = oh.agrees(good, np.asarray(render("good")))
    assert same and agreement >= 0.85
    agreement, same = oh.agrees(good, np.asarray(render("colours")))
    assert not same and agreement <= 0.6


def test_a_rig_file_carries_what_the_camera_stood_at(rig, tmp_path):
    r, a = oh.rigs(rig_path(rig, tmp_path))
    assert r.camera == CAMERA and a is not None


# --- a tear
def two_tones(boundary):
    """Two flat halves, light over dark, dark from row `boundary(column)` down: a line where the
    halves meet, or the staircase of a frame caught part-way through the update."""
    pic = np.zeros((480, 800, 3), np.float32) + 60
    for x in range(800):
        pic[: max(0, min(480, int(boundary(x)))), x] = 200
    return np.clip(np.rint(pic + np.random.default_rng(1).normal(0, 2, pic.shape)), 0, 255).astype(np.uint8)


def test_a_whole_frame_of_two_halves_has_a_line_and_a_torn_one_a_staircase():
    whole = two_tones(lambda x: 240)
    assert oh.two_tone(whole) and oh.torn(whole) <= 2
    torn = two_tones(lambda x: 100 + 0.5 * x)
    assert oh.torn(torn) >= oh.TEAR_ROWS


def test_a_picture_that_is_not_two_flat_halves_is_not_two_tone(rig):
    assert not oh.two_tone(laid(rig, render("good"), seed=7))


# --- repeatability, and the defect table of a pass
def test_one_unchanged_screen_again_and_again_gives_the_noise_to_judge_by(rig, tmp_path):
    d = tmp_path / "rep"
    d.mkdir()
    for k in range(5):
        keep(d, "01-defect-good-k%d" % (k + 1), render("good"), seed=10 + k)
    out = d / "repeat.json"
    assert oh.cmd_repeat(Namespace(run=str(tmp_path), tag="rep", pattern="*-defect-good*", rig=rig_path(rig, tmp_path), limits=None, out=str(out))) == 0
    rep = json.load(open(out))
    assert rep["photographs"] == 5 and rep["fit"] == 5
    assert set(rep["verdicts_against_the_first"]) == {"same"}
    assert rep["shift_px"]["std"][0] < 0.1 and rep["measure_floor_3sigma"]["shift_px"] < 0.5


def rig_path(rig, tmp_path):
    return str(tmp_path / "rig.json") if write_rig(rig, tmp_path / "rig.json") else None


def write_rig(rig, path):
    rig.save(str(path))
    d = json.load(open(path))
    d["camera"] = CAMERA
    json.dump(d, open(path, "w"))
    return True


def test_the_defect_table_of_a_pass(rig, tmp_path):
    run = tmp_path / "pass"
    run.mkdir()
    good = render("good")
    noise = tmp_path / "repeat.json"
    rep = tmp_path / "rep"
    rep.mkdir()
    for k in range(4):
        keep(rep, "01-defect-good-k%d" % (k + 1), good, seed=20 + k)
    assert oh.cmd_repeat(Namespace(run=str(tmp_path), tag="rep", pattern="*.jpg", rig=rig_path(rig, tmp_path), limits=None, out=str(noise))) == 0
    keep(run, "settle", good, seed=1)
    keep(run, "01-defect-good", good, seed=2)
    keep(run, "02-defect-shift1", render("shift1"), seed=3)
    keep(run, "03-defect-blank", render("blank"), seed=4)
    keep(run, "04-defect-colours", render("colours"), seed=5)
    keep(run, "05-defect-good2", good, seed=6)
    keep(run, "06-defect-stale", good, seed=7)  # announced as another card, the one before still up
    for k in range(3):
        keep(run, "07-defect-tearing-k%d" % (k + 1), Image.fromarray(two_tones(lambda x: 40 + 0.45 * x)), seed=8 + k)
    out = tmp_path / "defects.json"
    code = oh.cmd_defects(Namespace(run=str(run), rig=rig_path(rig, tmp_path), noise=str(noise), renders=str(SCREENS), limits=None, all=False, out=str(out)))
    assert code == 0
    table = {t["defect"]: t for t in json.load(open(out))["table"]}
    for kind, verdict in (("good", "NOT DETECTED"), ("shift1", "DETECTED"), ("blank", "DETECTED"), ("colours", "DETECTED"), ("good2", "NOT DETECTED"), ("stale", "DETECTED"), ("tearing", "DETECTED")):
        assert table[kind]["verdict"] == verdict, (kind, table[kind]["finding"])
        assert table[kind]["as_expected"] is True and table[kind]["fit"]
    assert "3 of 3 photographs torn" in table["tearing"]["finding"]
    assert "content 1." in table["shift1"]["finding"] and "as the card before: same" in table["stale"]["finding"]
