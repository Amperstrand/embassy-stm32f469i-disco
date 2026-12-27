"""camcalib's lit outline on a region no camera drew: a panel's lit region with a bump on
one side — a reflection's bloom — still gives its four corners, and a surplus corner is
taken off as an array, not added to its neighbours.

    pytest tools/panel-cam/tests/test_camcalib.py
"""

import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import camcalib as cc  # noqa: E402

QUAD = np.array([[120.0, 60.0], [520.0, 40.0], [540.0, 640.0], [100.0, 680.0]])


def _key(points):
    p = np.asarray(points, dtype=float)
    return np.lexsort((p[:, 0], p[:, 1]))


def test_a_side_taken_off_an_outline_leaves_an_array_one_point_shorter():
    outline = np.array([[0, 0], [10, 0], [16, 6], [16, 14], [10, 20], [0, 20]], dtype=float)
    joined = cc._join(outline, 0)
    assert isinstance(joined, np.ndarray) and joined.shape == (5, 2)
    assert np.allclose(joined, [[0, -10], [16, 6], [16, 14], [10, 20], [0, 20]])


def test_a_bump_on_the_lit_outline_is_not_a_corner():
    region = np.zeros((760, 680), np.uint8)
    cv2.fillPoly(region, [QUAD.astype(np.int32)], 1)
    cv2.fillPoly(region, [np.array([[280, 56], [330, 52], [305, 4]])], 1)
    found, sides, _ = cc.quad_from_region(region)
    assert len(found) == 4
    assert np.abs(np.asarray(found)[_key(found)] - QUAD[_key(QUAD)]).max() < 0.5
    assert {side["how"] for side in sides.values()} == {"seen"}
