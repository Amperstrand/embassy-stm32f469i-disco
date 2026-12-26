"""panelrig on photographs no camera took: the card OpenCV decodes, the rig solved from
it, a camera turned every way, and each way a photograph is not fit to measure from.

    cargo run -p hil-screens --features std --example render
    pytest tools/panel-cam/tests/test_panelrig.py

The photographs are made here (`shoot`): a card put through a known homography
with OpenCV, blurred, gained, noised. A test knows where the panel was put, so
it knows what the rig should come back with.
"""

import json
import re
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest
from PIL import Image

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent
ROOT = TOOLS.parent.parent
sys.path.insert(0, str(TOOLS))
import panelrig as pr  # noqa: E402

SCREENS = ROOT / "hil-screens" / "target" / "screens"
CARDS = {
    (480, 800): SCREENS / "00-calibration-portrait.ppm",
    (800, 480): SCREENS / "00-calibration-landscape.ppm",
}


def card(panel=(480, 800)):
    """The firmware's own drawing of the card, rendered on the host by hil-screens."""
    path = CARDS[tuple(panel)]
    if not path.exists():
        pytest.skip(f"{path.name} is not there: cargo run -p hil-screens --features std --example render")
    return np.asarray(Image.open(path).convert("RGB"))


def tilted(cx, cy, w, h, turn=1.0, taper=0.98):
    """A rectangle `w` by `h` about (cx, cy) as a tilted camera sees it: clockwise from
    the top left, its top edge `taper` times its bottom's."""
    local = np.array(
        [[-w / 2 * taper, -h / 2], [w / 2 * taper, -h / 2], [w / 2, h / 2], [-w / 2, h / 2]]
    )
    t = np.radians(turn)
    rot = np.array([[np.cos(t), -np.sin(t)], [np.sin(t), np.cos(t)]])
    return (local @ rot.T + np.array([cx, cy])).astype(np.float32)


def shoot(image, quad, canvas=None, blur=1.0, noise=3.0, gain=0.8, lift=0.0, seed=3):
    """A photograph of `image` with its corners at `quad` (clockwise from the top left):
    in a frame of the panel's own shape unless `canvas` (width, height) is given;
    resampled by OpenCV, blurred, gained, lifted, noised, clipped."""
    h, w = image.shape[:2]
    canvas = canvas or ((1800, 720) if w > h else (720, 1800))
    to_photo = cv2.getPerspectiveTransform(
        np.float32([[0, 0], [w, 0], [w, h], [0, h]]), np.asarray(quad, np.float32)
    )
    photo = cv2.warpPerspective(np.asarray(image), to_photo, canvas, borderValue=(0, 0, 0))
    photo = cv2.GaussianBlur(photo, (0, 0), blur) if blur else photo
    rng = np.random.default_rng(seed)
    out = photo.astype(np.float64) * gain + lift + rng.normal(0, noise, photo.shape)
    return Image.fromarray(np.clip(np.rint(out), 0, 255).astype(np.uint8))


# The bench's camera at zoom 1: about 1.3 photograph pixels to a panel pixel, the
# panel in a photograph of its own shape.
STAND = dict(cx=365, cy=1290, w=655, h=955, turn=0.6, taper=0.985)
STAND_SIDEWAYS = dict(cx=1290, cy=365, w=955, h=655, turn=0.6, taper=0.985)


def with_run(image, run, panel=(480, 800)):
    """The card with another run's marker where its run marker is."""
    x, y = pr.run_position(panel)
    image = image.copy()
    far = pr.SIDE + pr.CELL
    cv2.rectangle(image, (x - pr.CELL, y - pr.CELL), (x + far - 1, y + far - 1), (255, 255, 255), -1)
    bits = cv2.aruco.generateImageMarker(cv2.aruco.getPredefinedDictionary(pr.DICTIONARY), pr.RUN_ID + run, pr.SIDE)
    image[y : y + pr.SIDE, x : x + pr.SIDE] = cv2.cvtColor(bits, cv2.COLOR_GRAY2RGB)
    return image


def photograph(panel=(480, 800), **what):
    where = {**(STAND if panel[0] <= panel[1] else STAND_SIDEWAYS), **{k: what.pop(k) for k in list(what) if k in STAND}}
    canvas = (1800, 720) if panel[0] > panel[1] else (720, 1800)
    return shoot(card(panel), tilted(**where), canvas=canvas, **what)


def turned(quarter, canvas=(1500, 1500)):
    """The stand's panel turned `quarter` quarter rounds in the photograph, as a
    camera turned in the hand shows it: proportions kept."""
    quad = tilted(cx=750, cy=750, w=600, h=1000, turn=0.6, taper=0.985)
    for _ in range(quarter):
        quad = np.array([[750 + (y - 750), 750 - (x - 750)] for x, y in quad], np.float32)
    return quad, canvas


# --- the card
def test_the_rust_table_is_opencv_s():
    """hil-screens draws what OpenCV decodes: every marker's cells, as OpenCV lists them."""
    table = (ROOT / "hil-screens" / "src" / "aruco_bits.rs").read_text()
    rows = [m.group(0) for m in re.finditer(r"\[(?:true|false)(?:, (?:true|false)){3}\]", table)]
    flat = [v == "true" for row in rows for v in re.findall(r"true|false", row)]
    dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    drawn = [cv2.aruco.generateImageMarker(dictionary, i, 6, borderBits=1)[1:5, 1:5] == 255 for i in range(50)]
    assert np.array_equal(np.array(flat).reshape(50, 4, 4), np.array(drawn))


def test_every_marker_of_the_card_is_found_and_the_rest_is_not():
    """Five markers on the card, each its own id; a marker's quiet zone must lie
    inside the photograph, so the card is padded as a photograph pads it."""
    for panel, run in (((480, 800), 16), ((800, 480), 17)):
        padded = cv2.copyMakeBorder(card(panel), 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=(0, 0, 0))
        found = pr.find_markers(padded)
        assert sorted(found) == [0, 1, 2, 3, run]
        def centre(k, found=found):
            return found[k].mean(axis=0) - 20
        # the centre of the square's pixels 24..107 is 65.5: pixels are named by their centres
        near = pr.MARGIN + pr.SIDE / 2 - 0.5
        assert np.allclose(centre(0), (near, near), atol=0.05)
        far = panel[0] - near - 1, panel[1] - near - 1
        assert np.allclose(centre(2), far, atol=0.01)


def test_the_strips_are_where_the_module_says():
    """The grey patches read their codes, the last one white and the first black."""
    rgb = card()
    patches = pr._patches(rgb, (480, 800))
    assert patches == [float(v) for v in pr.GREYS]
    assert pr._modulation(rgb, (480, 800), 4) > 0.9
    assert pr._modulation(card((800, 480)), (800, 480), 4) > 0.9


# --- the rig
@pytest.mark.parametrize("panel", [(480, 800), (800, 480)])
def test_the_rig_is_solved_from_a_photograph(panel):
    """Where the panel was put is where the rig finds it: to well under a panel pixel."""
    where = STAND if panel[0] <= panel[1] else STAND_SIDEWAYS
    quad = tilted(**where)
    rig = pr.calibrate(photograph(panel, **where), panel, run=0 if panel[0] == 480 else 1)
    assert rig.panel == panel
    assert rig.error < pr.ERROR_MAX
    # the panel's corners put back in the photograph: half a pixel out, no more
    assert np.abs(rig.quad() - quad).max() < 1.0
    assert rig.run == (0 if panel[0] == 480 else 1)  # the run the card shows
    # ... and the photograph comes back as the panel
    back, mask = rig.rectify(np.asarray(photograph(panel, **where)))
    assert mask.all()
    patches = pr._patches(back, panel)
    assert all(b > a for a, b in zip(patches, patches[1:], strict=False))


@pytest.mark.parametrize("quarter", [1, 2, 3])
def test_the_camera_turned_with_the_panel(quarter):
    """The markers name their own corners, so a camera turned any way still gives
    the panel upright."""
    quad, canvas = turned(quarter)
    rig = pr.calibrate(shoot(card(), quad, canvas=canvas), (480, 800), run=0)
    assert rig.panel == (480, 800)
    assert np.abs(rig.quad() - quad).max() < 1.0


def test_a_rig_round_trips_through_its_file(tmp_path):
    rig = pr.calibrate(photograph(), (480, 800), run=0)
    rig.save(tmp_path / "rig.json")
    again = pr.Rig.load(tmp_path / "rig.json")
    assert again.panel == rig.panel and np.allclose(again.homography, rig.homography)


def test_the_cli_says_what_it_found(tmp_path, capsys):
    photo = tmp_path / "card.jpg"
    photograph().save(photo)
    out = tmp_path / "rig.json"
    code = pr.main(["calibrate", str(photo), "--panel", "480x800", "--run", "0", "--out", str(out)])
    said = json.loads(capsys.readouterr().out)
    assert code == 0 and said["ok"] and said["panel"] == [480, 800]
    assert json.load(open(out))["method"] == pr.METHOD
    code = pr.main(["rectify", str(photo), "--rig", str(out), "--out", str(tmp_path / "panel.png")])
    assert code == 0 and Image.open(tmp_path / "panel.png").size == (480, 800)


# --- photographs not fit to measure from
def test_the_rig_remembers_the_run_the_card_shows():
    """Asked for or not: what the run marker showed goes into the rig, so a
    photograph is tied to the firmware's line for it."""
    assert pr.calibrate(photograph(), (480, 800)).run == 0
    seventh = shoot(with_run(card(), 7), tilted(**STAND))
    assert pr.calibrate(seventh, (480, 800)).run == 7
    assert pr.calibrate(seventh, (480, 800), run=7).run == 7


def test_another_run_s_card_is_not_this_run_s():
    with pytest.raises(pr.RigError) as missed:
        pr.calibrate(photograph(), (480, 800), run=1)
    assert missed.value.reason == "run"


def test_a_card_that_is_not_the_calibration_card():
    """The bench's white card where the calibration card should be."""
    white = SCREENS / "bench-white.ppm"
    if not white.exists():
        pytest.skip("the bench cards are not rendered")
    with pytest.raises(pr.RigError) as missed:
        pr.calibrate(shoot(np.asarray(Image.open(white).convert("RGB")), tilted(**STAND)), (480, 800), run=0)
    assert missed.value.reason == "markers"


def test_black():
    with pytest.raises(pr.RigError) as missed:
        pr.calibrate(Image.new("RGB", (720, 1800)), (480, 800), run=0)
    assert missed.value.reason == "markers"


def test_a_camera_zoomed_in_cuts_the_markers_off():
    """The bench on 2026-12-25: a rig made at zoom 1, the camera back at zoom 2.5.
    A marker half out of the photograph is not a marker OpenCV reports."""
    with pytest.raises(pr.RigError) as missed:
        pr.calibrate(photograph(w=1650, h=2400), (480, 800), run=0)
    assert missed.value.reason == "markers"
    with pytest.raises(pr.RigError) as cut:
        pr.calibrate(photograph(w=720, h=1040, cx=300, cy=1240), (480, 800), run=0)
    assert cut.value.reason in ("markers", "framed")


def test_a_panel_at_the_photograph_s_edge_is_not_framed():
    """The markers whole, the panel's own first column about to leave: not framed."""
    with pytest.raises(pr.RigError) as edge:
        pr.calibrate(photograph(w=700, h=1040, cx=340, cy=1268), (480, 800), run=0)
    assert edge.value.reason == "framed"


def test_a_marker_at_the_photograph_s_edge_is_not_framed():
    """OpenCV still reads a marker whose quiet zone only just fits; the rig
    wants a margin, so the panel's own edge is in the photograph too."""
    markers = pr.find_markers(cv2.copyMakeBorder(card(), 40, 40, 40, 40, cv2.BORDER_CONSTANT, value=(0, 0, 0)))
    for k in markers:
        markers[k][:, 0] -= 64  # the panel's left edge 1 px from the photograph's
    with pytest.raises(pr.RigError) as edge:
        pr.solve(markers, (600, 880), (480, 800), run=0)
    assert edge.value.reason == "framed"


def test_the_panel_runs_off_the_photograph_under_an_old_rig():
    rig = pr.calibrate(photograph(), (480, 800), run=0)
    ok, reasons, _, _ = pr.readiness(photograph(w=1650, h=2400), rig, age=0.4)
    assert not ok and any("moved or zoomed" in r or "zoomed in" in r for r in reasons)


def test_a_camera_zoomed_since_the_rig_was_made():
    """The bench on 2026-12-25: the rig read at zoom 1, the camera back at 1.5.
    The panel is still whole in the photograph, so only its edges can tell: where
    the rig puts them, the photograph shows panel and not bezel."""
    rig = pr.calibrate(photograph(), (480, 800), run=0)
    ok, reasons, numbers, _ = pr.readiness(photograph(w=1000, h=1450), rig, age=0.4)
    assert not ok and any("moved or zoomed" in r for r in reasons)
    assert "no step" in numbers["edge"]


def test_a_camera_that_moved_a_little_is_still_ready():
    """A hand on the phone between photographs: a pixel or two is nothing."""
    rig = pr.calibrate(photograph(), (480, 800), run=0)
    ok, reasons, numbers, _ = pr.readiness(photograph(cx=366.5, cy=1288), rig, age=0.4)
    assert ok, reasons
    assert numbers["edge"] == ["step"] * 4


def test_a_black_card_under_an_old_rig_says_nothing_and_passes():
    """The bench's black card: dark on both sides of every edge. Not a failure —
    and not a check either; the calibration cards around a run are what tell a
    camera that moved."""
    rig = pr.calibrate(photograph(), (480, 800), run=0)
    ok, reasons, numbers, _ = pr.readiness(Image.new("RGB", (720, 1800)), rig, age=0.4)
    assert ok, reasons
    assert numbers["edge"] == ["dark"] * 4 and numbers["lit"] == 0.0


def test_a_reflected_panel():
    """The corner markers in the reflected order: the panel is seen mirrored."""
    markers = pr.find_markers(cv2.copyMakeBorder(card(), 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=(0, 0, 0)))
    for k in markers:
        markers[k][:, 0] = 520 - markers[k][:, 0]
    with pytest.raises(pr.RigError) as reflected:
        pr.solve(markers, (600, 880), (480, 800), run=0)
    assert reflected.value.reason == "mirror"


# --- readiness

def test_a_photograph_from_the_stand_is_ready():
    ok, reasons, numbers, _ = pr.readiness(photograph(), age=0.4, run=0, panel=(480, 800))
    assert ok, reasons
    # the stand's photograph is 1.2 camera pixels to the panel's one: the 2-px
    # grating is below what it can sample, the 4-px one is resolved
    assert numbers["lit"] > 0.9 and numbers["steps"] == 15 and numbers["finest"] == 4
    assert numbers["edge"] == ["step"] * 4
    assert numbers["clipped"] == 0.0 and numbers["warnings"] == []


def test_a_stale_photograph():
    ok, reasons, _, _ = pr.readiness(photograph(), age=9.0, run=0, panel=(480, 800))
    assert not ok and any("old" in r for r in reasons)
    ok, reasons, _, _ = pr.readiness(photograph(), run=0, panel=(480, 800))
    assert not ok and any("frame age" in r for r in reasons)


def test_out_of_focus():
    """A lens that blurs several panel pixels together: the fine detail goes
    first, and that is a warning carried in the record, not a refusal."""
    soft = shoot(card(), tilted(**STAND), blur=4.0)
    ok, reasons, numbers, _ = pr.readiness(soft, age=0.4, run=0, panel=(480, 800))
    assert ok, reasons
    assert any("not resolved" in w for w in numbers["warnings"]) and numbers["finest"] == pr.FOCUS_LEAST


def test_nothing_resolved_is_refused(monkeypatch):
    """A photograph that resolves none of the gratings has nothing to measure
    from, whatever its markers say."""
    assert pr._finest({2: 0.4, 4: 0.1, 8: 0.0, 16: 0.2}) == 2
    assert pr._finest({2: 0.0, 4: 0.1, 8: 0.0, 16: 0.2}) is None
    monkeypatch.setattr(pr, "_modulation", lambda rgb, panel, pitch: 0.0)
    ok, reasons, numbers, _ = pr.readiness(photograph(), age=0.4, run=0, panel=(480, 800))
    assert not ok and any("out of focus" in r for r in reasons) and numbers["finest"] is None


def test_a_white_patch_clipped_only_in_part():
    """Pixels of the white patch at the clip level while the patch's mean stays
    under it: said so, and the tool answers in its one line."""
    even = np.asarray(shoot(card(), tilted(**STAND), gain=0.98)).astype(np.float64)
    # a glare: the light 5% stronger over the ramp, falling off either side of it
    glare = 1.0 + 0.05 * np.exp(-((np.arange(even.shape[1]) - 76.0) / 40.0) ** 2)
    bright = Image.fromarray(np.clip(even * glare[None, :, None], 0, 255).astype(np.uint8))
    ok, reasons, numbers, _ = pr.readiness(bright, age=0.4, run=0, panel=(480, 800))
    assert ok, reasons
    assert numbers["clipped"] > pr.CLIP_MAX and all(p < pr.CLIPPED for p in numbers["grey"])
    assert any("brighter part" in w for w in numbers["warnings"])


def test_the_tool_never_answers_a_traceback(tmp_path, capsys, monkeypatch):
    """Whatever goes wrong inside, a gate gets its one line and the code for
    'cannot say' (2)."""

    def broken(*_, **__):
        raise RuntimeError("a bug in the tool")

    monkeypatch.setattr(pr, "readiness", broken)
    photo = tmp_path / "card.jpg"
    photograph().save(photo)
    assert pr.main(["ready", str(photo), "--panel", "480x800", "--age", "1"]) == 2
    said = json.loads(capsys.readouterr().out)
    assert said["ok"] is False and said["reason"] == "internal" and "RuntimeError" in said["detail"]


@pytest.mark.parametrize("gain, blocks", [(3.0, False), (12.0, True)])
def test_overexposed(gain, blocks):
    """The top of the ramp clipped is a warning — the steps below still measure.
    Everything clipped is refused."""
    blown = shoot(card(), tilted(**STAND), gain=gain)
    ok, reasons, numbers, _ = pr.readiness(blown, age=0.4, run=0, panel=(480, 800))
    assert numbers["clipped"] > pr.CLIP_MAX
    if blocks:
        assert not ok and any("nothing to measure" in r for r in reasons)
    else:
        assert ok and any("clipped" in w for w in numbers["warnings"])


def test_a_dark_panel():
    """The card up but the backlight off: the panel is there and shows nothing."""
    ok, reasons, numbers, _ = pr.readiness(shoot(card(), tilted(**STAND), gain=0.1), age=0.4, run=0, panel=(480, 800))
    assert not ok and any("dark" in r for r in reasons)


def test_under_an_old_rig_the_same_stand_is_ready():
    rig = pr.calibrate(photograph(), (480, 800), run=0)
    other = shoot(card(), tilted(**STAND), noise=5.0, seed=11)
    ok, reasons, numbers, _ = pr.readiness(other, rig, age=0.4)
    assert ok, reasons
    assert numbers["lit"] > 0.9


# --- corrupted and the command line
def test_a_corrupted_photograph_is_said_not_thrown(tmp_path, capsys):
    broken = tmp_path / "broken.jpg"
    photograph().save(broken, quality=90)
    data = broken.read_bytes()
    broken.write_bytes(data[: len(data) // 3])
    with pytest.raises(OSError):
        Image.open(broken).convert("RGB")
    code = pr.main(["calibrate", str(broken), "--panel", "480x800", "--run", "0"])
    said = json.loads(capsys.readouterr().out)
    assert code == 2 and said["ok"] is False and said["reason"] == "photo"


def test_not_ready_leaves_code_1_and_says_why(tmp_path, capsys):
    photo = tmp_path / "card.jpg"
    photograph().save(photo)
    code = pr.main(["ready", str(photo), "--panel", "480x800", "--age", "40"])
    said = json.loads(capsys.readouterr().out)
    assert code == 1 and not said["ok"] and any("old" in r for r in said["reasons"])


def test_a_panel_size_that_is_not_one(tmp_path, capsys):
    photo = tmp_path / "card.jpg"
    photograph().save(photo)
    code = pr.main(["calibrate", str(photo), "--panel", "600x900"])
    said = json.loads(capsys.readouterr().out)
    assert code == 2 and said["reason"] == "panel"


def test_the_drift_between_two_rigs(tmp_path, capsys):
    """Two rigs of one stand: the camera's movement, in photograph pixels."""
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    pr.calibrate(photograph(), (480, 800), run=0).save(a)
    pr.calibrate(photograph(cx=371, cy=1292), (480, 800), run=0).save(b)
    assert pr.main(["drift", str(a), str(a)]) == 0
    assert json.loads(capsys.readouterr().out)["moved_px"] == 0.0
    assert pr.main(["drift", str(a), str(b)]) == 1
    assert 4.5 < json.loads(capsys.readouterr().out)["moved_px"] < 6.5
    sideways = tmp_path / "side.json"
    pr.calibrate(photograph((800, 480)), (800, 480), run=1).save(sideways)
    assert pr.main(["drift", str(a), str(sideways)]) == 2
    assert json.loads(capsys.readouterr().out)["reason"] == "panel"


def test_the_audit_lays_a_photograph_through_a_rig_from_markers():
    """The audit gives the rig a photograph as PIL opened it (2026-12-26: the rig asked the
    image for its `.shape`, and the audit fell over on its first real run through a rig
    solved from markers)."""
    import panelaudit as pa

    photo = photograph()
    marked = pa.Marked(pr.calibrate(photo, (480, 800)))
    _, rgb, seen = pa.seen(marked, photo)
    assert rgb.shape == (800, 480, 3) and seen.shape == (800, 480) and seen.dtype == bool
    assert seen.mean() > 0.99
    # and the photograph comes back as the panel: the card's strips, brighter one by one
    patches = pr._patches(rgb.astype(np.uint8), (480, 800))
    assert all(b > a for a, b in zip(patches, patches[1:], strict=False))
