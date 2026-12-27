"""panelaudit on photographs no camera took: the verdict on a photograph of the panel against a
photograph that was right, for every way a photograph can differ from the truth — moved, turned
darker, drawn wrong, another card — and for the cards that cannot say where they lie.

    cargo run -p hil-screens --features std --example render
    pytest tools/panel-cam/tests/test_panelaudit.py

The photographs are made by `fakerig.photo_of`: a card at its place in the frame, through a lens
and a sensor. A test moves the card a few photograph pixels and reads the photograph through the
rig that has it at the old place, which is what a rig that has shifted is. The golden is a
photograph too: the tool holds a photograph against a photograph, never against the render.
"""

import sys
from pathlib import Path

import cv2
import numpy as np
import pytest
from PIL import Image

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent
for where in (TOOLS, HERE):
    if str(where) not in sys.path:
        sys.path.insert(0, str(where))
import fakerig as fr  # noqa: E402
import panelaudit as pa  # noqa: E402
import panelmeasure as pm  # noqa: E402

pytestmark = pytest.mark.skipif(
    not Path(fr.render_path("text")).exists(),
    reason="cargo run -p hil-screens --features std --example render",
)

PHOTO = (720, 1800)  # the photograph, as the bench's camera takes it
STAND = np.asarray(fr.tilted_quad(360, 900, 560, 933, 1.5, 0.97))  # the panel, 560 photograph pixels wide
PER_PIXEL = 480 / 560  # panel pixels in a photograph pixel
CARDS = ("text", "rulerx", "rulery", "corner", "ramps", "bars", "checker8", "gratings", "grey16", "edges")


class Laid:
    """A rig for a picture that is already the panel's own: it shows `mask` of it."""

    def __init__(self, mask):
        self.mask = mask


def photograph(card, move=(0.0, 0.0), seed=7, **how):
    """A photograph of `card` taken with the panel `move` photograph pixels from where the rig
    has it, read through that rig: the panel's own picture, moved, and where it is seen — the
    strip at an edge, where the panel has moved, is what stands behind it."""
    quad = STAND + np.float32(move)
    lit = np.zeros((PHOTO[1], PHOTO[0], 3), np.uint8)
    cv2.fillConvexPoly(lit, np.rint(quad).astype(np.int32), (255, 255, 255))
    picture = np.array(pm.rectify(fr.photo_of(card, quad, PHOTO, seed=seed, **how), STAND)[0])
    return picture, np.asarray(pm.rectify(lit, STAND)[0])[..., 0] > 127


def held(against, card, move=(0.0, 0.0), seed=19, **ask):
    """The verdict on a photograph of `card`, moved by `move`, against a photograph of `against`
    at its place."""
    golden, seen = photograph(against, seed=3)
    photo, there = photograph(card, move, seed=seed, **ask.pop("how", {}))
    return pa.compare(Laid(there), golden, photo, rig_golden=Laid(seen), **ask)


@pytest.mark.parametrize("card", CARDS)
def test_the_same_card_unmoved_is_the_same(card):
    assert held(card, card)["verdict"] == "same"


def test_a_panel_moved_under_a_still_camera_is_found_and_laid():
    row = held("text", "text", (14, -11))
    assert row["verdict"] == "same"
    assert row["shift"] == pytest.approx([14 * PER_PIXEL, -11 * PER_PIXEL], abs=1.5)
    assert row["scale"] == pytest.approx([1, 1], abs=0.002)


def test_what_moved_more_than_is_allowed_is_shifted():
    assert held("text", "text", (14, -11), allow_shift=2.0)["verdict"] == "shifted"


def test_what_moved_beyond_the_rig_that_was_calibrated_is_moved():
    row = held("text", "text", (120, 0))
    assert row["verdict"] == "moved"
    assert row["shift"][0] == pytest.approx(120 * PER_PIXEL, abs=2)


@pytest.mark.parametrize(
    ("card", "why"), [("rulerx", "another picture"), ("white", "one shows one colour and nothing else")]
)
def test_another_card_is_different(card, why):
    row = held("text", card)
    assert row["verdict"] == "different"
    assert why in row["why"]


def test_a_block_drawn_wrong_is_found_where_it_is():
    golden, seen = photograph("text", seed=3)
    photo, there = photograph("text", seed=19)
    photo[300:360, 200:260] = 255  # sixty pixels square of white the card never drew
    row = pa.compare(Laid(there), golden, photo, rig_golden=Laid(seen))
    assert row["verdict"] == "different"
    x, y, w, h = row["blobs"][0][:4]
    assert x <= 200 and y <= 300 and x + w >= 260 and y + h >= 360  # the piece holds the block
    assert (x + w / 2, y + h / 2) == pytest.approx((230, 330), abs=15)  # and is about where it is
    assert row["changed"] >= 3600 / (480 * 800)


def test_a_speck_is_left_to_a_person_with_the_diff_picture(tmp_path):
    golden, seen = photograph("text", seed=3)
    photo, there = photograph("text", seed=19)
    photo[300:316, 200:216] = 255  # sixteen pixels square: a piece, not a block
    row = pa.compare(Laid(there), golden, photo, rig_golden=Laid(seen), diff=str(tmp_path / "diff.png"))
    assert row["verdict"] == "undecided"
    assert "--diff shows them" in row["why"]
    with Image.open(tmp_path / "diff.png") as sheet:
        assert sheet.width == 3 * 480 // pa.HALF  # the golden, the photograph as laid, where they differ


def test_the_exposure_is_the_cameras():
    row = held("rulerx", "rulerx", how={"exposure": 0.8})  # a card bright enough to tell it by
    assert row["verdict"] == "same"
    assert row["brightness"] == pytest.approx(0.8, abs=0.03)


def test_a_colour_cast_is_not_a_picture_drawn_wrong():
    assert held("text", "text", how={"gains": (1.0, 1.0, 1.05)})["verdict"] == "same"


def test_black_where_a_picture_was_drawn_is_different():
    assert "nothing else" in held("text", "black")["why"]


def test_flat_cards_are_held_by_brightness():
    assert held("white", "white", how={"exposure": 0.5})["why"].startswith("one colour, at")
    assert held("white", "white", how={"exposure": 0.95})["verdict"] == "same"


@pytest.mark.parametrize("card", ["gratings", "checker8"])
def test_a_card_that_recurss_is_laid_where_the_least_differs(card):
    row = held(card, card, (9, 5))
    assert row["verdict"] == "same"
    assert row["shift"] == pytest.approx([9 * PER_PIXEL, 5 * PER_PIXEL], abs=1.5)


def test_a_card_one_colour_along_a_way_says_so():
    row = held("bars", "bars", (6, 0))
    assert row["free"] == ["down"]
    assert row["shift"][0] == pytest.approx(6 * PER_PIXEL, abs=1.5)
    assert row["shift"][1] == 0


def test_a_staircase_is_not_judged_along_its_steps():
    row = held("grey16", "grey16", (0, 12))
    assert row["verdict"] == "same"
    assert row["free"] == ["across", "down"]


def test_what_is_not_seen_is_not_judged():
    golden, seen = photograph("text", seed=3)
    photo, there = photograph("text", seed=19)
    there[:400] = False  # half the panel out of the frame
    assert pa.compare(Laid(there), golden, photo, rig_golden=Laid(seen))["verdict"] == "unseen"


def test_a_geometry_found_for_the_whole_run_is_used_as_it_is():
    row = held("text", "text", (9, 5), forced=(1.0, 1.0, 9 * PER_PIXEL, 5 * PER_PIXEL))
    assert row["verdict"] == "same"
    assert row["shift"] == pytest.approx([9 * PER_PIXEL, 5 * PER_PIXEL], abs=0.01)


def test_a_place_is_found_by_the_photographs_own_agreement():
    golden, seen = photograph("text", seed=3)
    photo, there = photograph("text", (14, -11), seed=19)
    la, _, here = pa.seen(Laid(seen), golden)
    lb, _, mask = pa.seen(Laid(there), photo)
    shift, _ = pa._moved_by(pa.align(la, lb, here & mask)[0], la.shape)
    assert shift == pytest.approx([14 * PER_PIXEL, -11 * PER_PIXEL], abs=1.5)
