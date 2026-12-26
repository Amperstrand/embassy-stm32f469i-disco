#!/usr/bin/env python3
"""panelrig — the rig, read from the calibration card: where the panel is in a photograph,
and whether that photograph is fit to measure from.

    python3 panelrig.py calibrate   PHOTO.jpg --run N --out RIG.json [--age SECONDS]
    python3 panelrig.py rectify     PHOTO.jpg --rig RIG.json [--out OUT.png]
    python3 panelrig.py ready      [--rig RIG.json] PHOTO.jpg [--age SECONDS] [--run N]
    python3 panelrig.py from-legacy OLD-RIG.json --out RIG.json

The firmware shows the calibration card (`hil-screens/src/calib.rs`): four ArUco
markers in the corners, one in the middle that names the run, and grey patches,
colour bars and gratings. OpenCV finds the markers (`cv2.aruco.ArucoDetector`)
and solves the photograph-to-panel homography from their corners
(`cv2.findHomography`); from then on every measure is taken in panel pixels, on
the photograph warped to the panel (`cv2.warpPerspective`).

The first rigs were read from the white and black cards and the edges card's
outer line, fitted on the host. They could not tell a photograph of another
run from this one's, or a camera that had been zoomed since: on 2026-12-25 the
bench's camera came back at zoom 2.5 for a rig made at zoom 1, and the panel
filled the frame with its edges cut off. The markers tell all of that. A
marker OpenCV has not found, a run marker of another id, corners that come
back to more than a pixel from where they were solved: each is said as itself.

`ready` is the gate before a run: fresh (the camera's own frame age), framed
(the panel whole in the photograph, with a margin), lit, exposed (the grey
patches' ends not clipped, the steps told apart) and focused (the 4-px grating
still modulated). Each is a reason when it fails; none is waved through.
"""

import datetime as dt
import json
import sys
from pathlib import Path

import cv2
import numpy as np

DICTIONARY = cv2.aruco.DICT_4X4_50
BITS_PER_CELL = 8  # how finely OpenCV samples each cell of a marker to read it
THRESHOLD_WINDOW = 75  # the largest window, photograph px, a marker is looked for in
CORNER_IDS = (0, 1, 2, 3)
RUN_ID = 16
RUN_IDS = 34
CELL = 14
MARGIN = 24
SIDE = 6 * CELL
BACKGROUND = 40

# The card's strips, as `along`, `across` rectangles (calib.rs's table).
GREYS = tuple(17 * i for i in range(16))
STRIP_AT, STRIP_LEN = 170, 320  # the strips start 48 px beyond the corner markers (calib.rs)
RAMP = (STRIP_AT, 20, STRIP_LEN, 80)
BARS = (STRIP_AT, 120, STRIP_LEN, 80)
GRATINGS = (STRIP_AT, 220, STRIP_LEN, 80)
PITCHES = (2, 4, 8, 16)
CHECKER = (STRIP_AT, 320, STRIP_LEN, 80)

ERROR_MAX = 1.0  # the marker centres, come back this far from where they were solved, panel px
CORNER_ERROR_MAX = 8.0  # the corners' spread about their squares (bloom, softness), panel px
FRAME_MARGIN = 4  # px of photograph beyond the panel's every corner
RING = 12  # panel px sampled either side of an edge
EDGE_MIN = 8.0  # a lit panel's edge: how much brighter than what is beyond it, in the camera's levels
SIDES = ("top", "right", "bottom", "left")
# Photograph pixels the panel's corners may move between two rigs. The markers
# place the panel to about a pixel: on the bench (2026-12-25) six photographs of
# a camera that was still to 0.15 px — whole-panel phase correlation — placed it
# 0.5 to 1.0 px apart, one marker beside a glare moving where the others held.
DRIFT_MAX = 2.0
METHOD = "the calibration card's markers"
FRESH = 3.0  # seconds between the camera taking a frame and the host asking for it
LIT = 20  # above this a panel pixel counts as lit
LIT_MIN = 0.85  # share of the panel that must be lit on the calibration card (its markers are black)
CLIPPED = 254  # at and above this a pixel is clipped
CLIP_MAX = 0.02  # share of the white patch that may be clipped without a warning
STEP_MIN = 4.0  # a grey step the camera tells apart, in its own levels
STEPS_MIN = 8  # fewer of the fifteen told apart than this is a warning
STEPS_BLOCK = 3  # fewer than this and there is nothing to measure
FOCUS_MIN = 0.3  # the modulation a grating must keep to count as resolved
FOCUS_FINE = 4  # the pitch, panel px, a photograph is warned for not resolving
FOCUS_LEAST = 16  # the pitch it is refused for not resolving

SHORTEST, LONGEST = 480, 800
PORTRAIT = (SHORTEST, LONGEST)
LANDSCAPE = (LONGEST, SHORTEST)


class RigError(Exception):
    """A photograph the rig cannot be read from; `reason` names what failed."""

    def __init__(self, reason, detail):
        super().__init__(detail)
        self.reason = reason
        self.detail = detail


class Rig:
    """A photograph-to-panel homography, and what it was read from."""

    def __init__(self, homography, panel, photo, error, run, method, at=None, note="", corner_error=0.0):
        self.homography = np.asarray(homography, dtype=np.float64).reshape(3, 3)
        self.panel = tuple(int(v) for v in panel)
        self.photo = tuple(int(v) for v in photo)
        self.error = float(error)
        self.run = run
        self.method = method
        self.at = at or dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        self.note = note
        # how far the corner markers' corners lie from their squares once the
        # centres are solved: 0 for a photograph without bloom or distortion
        self.corner_error = float(corner_error)

    # --- geometry
    def to_panel(self, points):
        """Photograph points (N x 2) to panel pixels."""
        back = cv2.perspectiveTransform(np.asarray(points, np.float64).reshape(-1, 1, 2), self.homography)
        return back.reshape(-1, 2)

    def to_photo(self, points):
        """Panel points (N x 2) to photograph pixels."""
        return cv2.perspectiveTransform(
            np.asarray(points, np.float64).reshape(-1, 1, 2), np.linalg.inv(self.homography)
        ).reshape(-1, 2)

    def quad(self):
        """The panel's four corners in the photograph: top-left, top-right, bottom-right, bottom-left."""
        w, h = self.panel
        return self.to_photo([[0, 0], [w, 0], [w, h], [0, h]])

    def rectify(self, photo, size=None):
        """The photograph as the panel: `size` (width, height) panel pixels, RGB.

        Returns the image and a mask of the pixels the photograph holds: where
        the panel lay outside the photograph, the image is black and the mask
        is false.
        """
        photo = np.asarray(photo)  # an image opened by PIL, or an array
        size = size or self.panel
        matrix = self.homography.copy()
        if tuple(size) != self.panel:
            matrix = np.diag([size[0] / self.panel[0], size[1] / self.panel[1], 1.0]) @ matrix
        panel = cv2.warpPerspective(photo, matrix, tuple(size), flags=cv2.INTER_LINEAR)
        held = cv2.warpPerspective(
            np.full(photo.shape[:2], 255, np.uint8), matrix, tuple(size), flags=cv2.INTER_NEAREST
        )
        return panel, held.astype(bool)

    def edges(self, lum):
        """What the photograph shows along the panel's four edges, as the rig
        places them: for the top, right, bottom and left, the median level
        `RING` panel pixels inside the edge and `RING` pixels beyond it."""
        w, h = self.panel
        into_ring = np.array([[1.0, 0, RING], [0, 1.0, RING], [0, 0, 1.0]]) @ self.homography
        around = cv2.warpPerspective(
            np.asarray(lum, np.float32), into_ring, (w + 2 * RING, h + 2 * RING), flags=cv2.INTER_LINEAR
        )
        along = slice(RING, -RING)
        med = np.median
        return (
            (float(med(around[RING : 2 * RING, along])), float(med(around[0:RING, along]))),
            (float(med(around[along, -2 * RING : -RING])), float(med(around[along, -RING:]))),
            (float(med(around[-2 * RING : -RING, along])), float(med(around[-RING:, along]))),
            (float(med(around[along, RING : 2 * RING])), float(med(around[along, 0:RING]))),
        )

    # --- files
    def to_dict(self):
        return {
            "method": self.method,
            "homography": self.homography.tolist(),
            "panel": list(self.panel),
            "photo": list(self.photo),
            "error": self.error,
            "corner_error": round(self.corner_error, 3),
            "run": self.run,
            "at": self.at,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, d):
        return cls(
            d["homography"],
            d["panel"],
            d["photo"],
            d["error"],
            d.get("run"),
            d["method"],
            d.get("at"),
            d.get("note", ""),
            d.get("corner_error", 0.0),
        )

    def save(self, path):
        json.dump(self.to_dict(), open(path, "w"), indent=1)

    @classmethod
    def load(cls, path):
        d = json.load(open(path))
        if "homography" not in d:
            return legacy(d)
        return cls.from_dict(d)


def gray(image):
    """A photograph (any layout PIL or OpenCV gives) as one float channel, 0 to 255."""
    a = np.asarray(image)
    if a.ndim == 3:
        a = a[..., :3].mean(axis=2)
    return a.astype(np.float32)


def find_markers(image):
    """Every marker in a photograph: id to its black square's four corners, as
    OpenCV orders them (the marker's own top-left first) — an ndarray 4 x 2."""
    parameters = cv2.aruco.DetectorParameters()
    # Three settings the defaults get wrong on the bench's panel, measured there
    # on 2026-12-25.
    #
    # Each marker's bits are read from a sampling of its cells: at OpenCV's four
    # pixels a cell two of the four corner markers read on a sharp, well-exposed
    # photograph, and which two changed from frame to frame; at eight all four
    # read. The marker is first found as a square in an adaptively thresholded
    # copy of the photograph, tried at window sizes up to 23 px: in two frames of
    # twelve one marker sat in a lighting gradient none of those windows cut it
    # from, and windows up to 75 px — about the marker's own size — read all
    # twelve. And the corners refined to a fraction of a pixel: OpenCV's
    # sub-pixel refinement before AprilTag's, which is the more self-consistent
    # but dropped a marker on the same photograph, and placed the panel half a
    # pixel off where the sub-pixel one placed it within 0.07 px.
    parameters.perspectiveRemovePixelPerCell = BITS_PER_CELL
    parameters.adaptiveThreshWinSizeMax = THRESHOLD_WINDOW
    parameters.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    detector = cv2.aruco.ArucoDetector(cv2.aruco.getPredefinedDictionary(DICTIONARY), parameters)
    uint8 = np.clip(np.asarray(image), 0, 255).astype(np.uint8)
    corners, ids, _ = detector.detectMarkers(uint8)
    if ids is None:
        return {}
    return {int(i): c.reshape(4, 2).astype(np.float64) for i, c in zip(ids.ravel(), corners, strict=True)}


def marker_positions(panel):
    """The corner markers' black squares on a panel of `panel` (width, height):
    four (x, y), in the order of CORNER_IDS."""
    w, h = panel
    side = SIDE
    return [(MARGIN, MARGIN), (w - MARGIN - side, MARGIN), (w - MARGIN - side, h - MARGIN - side), (MARGIN, h - MARGIN - side)]


def run_position(panel):
    """The run marker's black square on a panel of `panel` (width, height)."""
    w, h = panel
    return (198, 526) if w <= h else (526, 198)


def _framed(corners, photo, margin):
    """Whether every marker corner lies `margin` inside the photograph."""
    h, w = photo
    x, y = corners[..., 0], corners[..., 1]
    return bool((x >= margin).all() and (y >= margin).all() and (x < w - margin).all() and (y < h - margin).all())


def _signed_area(points):
    p = np.asarray(points, np.float64)
    x, y = p[:, 0], p[:, 1]
    return float((x * np.roll(y, -1) - np.roll(x, -1) * y).sum() / 2)


def solve(markers, photo_size, panel, run=None):
    """The rig from the markers of a photograph of the calibration card.

    `markers` as `find_markers` gives; `panel` the card's size in panel pixels —
    the caller says it, since a camera turned a quarter round shows a portrait
    card just as an upright landscape one. Raises RigError with the reason:
    `markers` (a corner marker not found), `run` (another run's marker),
    `mirror` (the markers in the reflected order), `fit` (corners that do not
    come back), `framed` (the panel not whole in the photograph), `distorted`
    (a panel of the wrong shape).
    """
    h, w = photo_size
    missing = [i for i in CORNER_IDS if i not in markers]
    if missing:
        raise RigError(
            "markers",
            f"corner marker(s) {missing} not found: is the calibration card up, "
            "and is the panel whole in the photograph?",
        )
    # the run marker, where the card is: what run the panel was asked for, so a
    # photograph is tied to the line the firmware printed for it
    run_marker = [i for i in markers if RUN_ID <= i < RUN_ID + RUN_IDS]
    shown = run_marker[0] - RUN_ID if run_marker else None
    if run is not None and shown != int(run) % RUN_IDS:
        have = "not found" if shown is None else f"{shown}"
        raise RigError("run", f"the run marker shows {have}, not run {run}: a photograph of another run")
    centres = np.array([markers[i].mean(axis=0) for i in CORNER_IDS])
    if _signed_area(centres) * _signed_area(marker_positions(panel)) < 0:
        raise RigError("mirror", "the corner markers run the reflected way round: the panel is seen mirrored")
    # The homography is solved on the markers' centres, not their corners. On the
    # bench (2026-12-25) two of the four squares came back 3 panel px smaller than
    # the others, every corner towards its own centre: the blown-out white ring
    # blooming into the black border, unevenly from marker to marker. A centre
    # does not move when its square shrinks about it.
    ids = list(CORNER_IDS) + run_marker[:1]
    src = np.array([markers[i].mean(axis=0) for i in ids])
    at = marker_positions(panel) + [run_position(panel)]
    dst = np.array([(x + SIDE / 2 - 0.5, y + SIDE / 2 - 0.5) for (x, y) in at[: len(ids)]])
    matrix, _ = cv2.findHomography(src, dst, 0)
    if matrix is None:
        raise RigError("fit", "no homography solves the marker centres")
    back = cv2.perspectiveTransform(src.reshape(-1, 1, 2), matrix).reshape(-1, 2)
    error = float(np.sqrt(((back - dst) ** 2).sum(axis=1).mean()))
    if error > ERROR_MAX:
        raise RigError("fit", f"the marker centres come back {error:.2f} panel px from where they were solved")
    corners = np.array([markers[i] for i in CORNER_IDS]).reshape(-1, 1, 2)
    placed = cv2.perspectiveTransform(corners, matrix).reshape(-1, 2)
    squares = np.array(
        [
            [[x, y], [x + SIDE - 1, y], [x + SIDE - 1, y + SIDE - 1], [x, y + SIDE - 1]]
            for (x, y) in marker_positions(panel)
        ]
    ).reshape(-1, 2)
    corner_error = float(np.sqrt(((placed - squares) ** 2).sum(axis=1).mean()))
    if corner_error > CORNER_ERROR_MAX:
        raise RigError(
            "fit",
            f"the marker corners lie {corner_error:.1f} panel px from their squares: glare on the markers, "
            "or a photograph too soft to read",
        )
    rig = Rig(matrix, panel, (w, h), error, shown, METHOD)
    rig.corner_error = corner_error
    quad = rig.quad()
    if not cv2.isContourConvex(quad.astype(np.float32)):
        raise RigError("distorted", "the panel's corners do not bound a convex quadrilateral")
    if not _framed(quad, photo_size, FRAME_MARGIN):
        raise RigError(
            "framed",
            f"the panel runs to within {FRAME_MARGIN} px of the photograph's edge, or off it: "
            "zoom out, or move the camera",
        )
    # photograph pixels to a panel pixel, each way
    scale = (
        float(np.sqrt(((quad[1] - quad[0]) ** 2).sum()) / panel[0]),
        float(np.sqrt(((quad[3] - quad[0]) ** 2).sum()) / panel[1]),
    )
    if not (0.3 <= scale[0] <= 8 and 0.3 <= scale[1] <= 8 and 0.5 <= scale[0] / scale[1] <= 2):
        raise RigError("distorted", f"a panel pixel is {scale[0]:.2f} x {scale[1]:.2f} photograph pixels: a stretch")
    return rig


def calibrate(photo, panel, run=None):
    """The rig from a photograph of the calibration card drawn on a panel of
    `panel` (width, height) panel pixels. Raises RigError."""
    lum = gray(photo)
    return solve(find_markers(lum), lum.shape, tuple(panel), run)


def _edge(inside, outside):
    """What one edge of the panel, as the rig places it, comes to: `step` (the
    panel ending: a drop of EDGE_MIN or more — what lies beyond need not be
    black, the bezel takes the panel's light), `zoomed` (brighter beyond than
    within: the panel is larger than the rig says), `no step` (lit on both
    sides alike: the rig's edge is not the panel's) or `dark` (nothing to see:
    a black card)."""
    if inside - outside >= EDGE_MIN:
        return "step"
    if outside - inside >= EDGE_MIN and outside >= LIT:
        return "zoomed"
    return "no step" if inside >= LIT else "dark"


def _finest(focus):
    """The narrowest grating still resolved (`focus`: pitch to modulation)."""
    resolved = [p for p, m in sorted(focus.items()) if m >= FOCUS_MIN]
    return resolved[0] if resolved else None


def _strip(panel, rect):
    """A card strip as (x, y, width, height) on the panel, from its `along`,
    `across` rectangle."""
    along, across, length, breadth = rect
    if panel[0] > panel[1]:
        return along, across, length, breadth
    return across, along, breadth, length


def _patch(rgb, panel, i, inset=5):
    """Grey patch `i` of the card as read, `inset` pixels in from its edges."""
    along, across, _, breadth = RAMP
    x, y, w, h = _strip(panel, (along + 20 * i, across, 20, breadth))
    return rgb[y + inset : y + h - inset, x + inset : x + w - inset]


def _patches(rgb, panel):
    """The sixteen grey patches as read: the median of each, in the camera's levels."""
    return [float(np.median(gray(_patch(rgb, panel, i)))) for i in range(16)]


def _modulation(rgb, panel, pitch):
    """The 4-px grating's modulation after rectifying: (light - dark) / light."""
    x, y, w, h = _strip(panel, GRATINGS)
    k = PITCHES.index(pitch)
    base = (x if panel[0] > panel[1] else y) + 80 * k
    block = rgb[y + 8 : y + h - 8, base + 8 : base + 72] if panel[0] > panel[1] else rgb[base + 8 : base + 72, x + 8 : x + w - 8]
    profile = block.mean(axis=0) if panel[0] > panel[1] else block.mean(axis=1)
    if len(profile) < pitch:
        return 0.0
    light = float(np.max(profile))
    dark = float(np.min(profile))
    return (light - dark) / light if light > 0 else 0.0


def readiness(photo, rig=None, age=None, run=None, panel=None):
    """Whether a photograph is fit to measure from.

    With `rig`, the panel is placed by it and the photograph is judged: fresh,
    whole in the frame, and — where the panel is lit — showing the step from
    panel to bezel along each of the rig's edges. Without, the calibration card
    of a `panel`-sized panel is expected and the rig is read too: lit, its edges
    found, something told apart of the grey steps, the 16-px grating resolved.
    What is kept but does not stop a run — a clipped white top of the ramp, fine
    detail unresolved — is in `numbers["warnings"]`. Answers `(ok, reasons,
    numbers, rig)`.
    """
    reasons, numbers = [], {}
    lum = gray(photo)
    numbers["photo"] = list(lum.shape)
    if age is None:
        reasons.append("no frame age: the camera did not say how old the photograph is")
    elif age > FRESH:
        reasons.append(f"the photograph is {age:.1f} s old")
    calibrating = rig is None
    try:
        if calibrating:
            if panel is None:
                raise RigError("panel", "the panel's size was not given: 480x800 or 800x480")
            rig = calibrate(photo, panel, run)
            numbers["error"] = round(rig.error, 3)
    except RigError as e:
        return False, reasons + [e.detail], numbers, None
    inside, mask = rig.rectify(lum)
    lit = float(((inside > LIT) & mask).sum() / max(1, mask.sum()))
    numbers["lit"] = round(lit, 3)
    if mask.mean() < 0.98:
        reasons.append(f"{100 * (1 - mask.mean()):.0f}% of the panel is outside the photograph")
    edges = rig.edges(lum)
    numbers["edges"] = [[round(i), round(o)] for i, o in edges]
    numbers["edge"] = [_edge(i, o) for i, o in edges]
    warnings = numbers["warnings"] = []
    if calibrating:
        if lit < LIT_MIN:
            reasons.append(f"{100 * (1 - lit):.0f}% of the panel is dark")
        # the calibration card is lit to its edges: each edge must be a step
        if "no step" in numbers["edge"] or "zoomed" in numbers["edge"]:
            where = " and ".join(name for name, v in zip(SIDES, numbers["edge"], strict=True) if v != "step")
            reasons.append(f"no step from panel to bezel along the {where} edge(s): the camera has moved or zoomed")
        rgb, _ = rig.rectify(np.asarray(photo))
        patches = _patches(rgb, rig.panel)
        numbers["grey"] = [round(p) for p in patches]
        clipped = float((gray(_patch(rgb, rig.panel, 15)) >= CLIPPED).mean())
        numbers["clipped"] = round(clipped, 4)
        differences = [b - a for a, b in zip(patches, patches[1:], strict=False)]
        numbers["steps"] = int(sum(d >= STEP_MIN for d in differences))
        if numbers["steps"] < STEPS_BLOCK:
            reasons.append(f"the camera tells apart {numbers['steps']} of the 15 grey steps: nothing to measure")
        elif numbers["steps"] < STEPS_MIN:
            warnings.append(f"the camera tells apart {numbers['steps']} of the 15 grey steps")
        if clipped > CLIP_MAX:
            lost = [GREYS[i] for i, p in enumerate(patches) if p >= CLIPPED]
            # a patch's mean can stay under the clip level while its brighter part
            # is clipped: glare, or an uneven backlight
            where = f"codes from {min(lost)} up read one level" if lost else "in its brighter part"
            warnings.append(f"{100 * clipped:.0f}% of the white patch is clipped: {where}")
        numbers["focus"] = {p: round(_modulation(rgb, rig.panel, p), 3) for p in PITCHES}
        numbers["finest"] = _finest(numbers["focus"])
        if numbers["focus"][FOCUS_LEAST] < FOCUS_MIN:
            reasons.append(
                f"the {FOCUS_LEAST}-px grating's modulation is {numbers['focus'][FOCUS_LEAST]:.2f}: "
                "the camera is out of focus"
            )
        elif numbers["focus"][FOCUS_FINE] < FOCUS_MIN:
            warnings.append(
                f"{FOCUS_FINE}-px detail is not resolved (modulation {numbers['focus'][FOCUS_FINE]:.2f}): "
                "the photograph is soft, or the camera too far"
            )
    else:
        # a card the panel is showing: where the rig says an edge is, the photograph must
        # show one — or a black card, which is dark on both sides and says nothing
        moved = [name for name, v in zip(SIDES, numbers["edge"], strict=True) if v == "no step"]
        zoomed = [name for name, v in zip(SIDES, numbers["edge"], strict=True) if v == "zoomed"]
        if moved:
            reasons.append(
                f"no step from panel to bezel along the {' and '.join(moved)} edge(s): the camera has moved or zoomed"
            )
        if zoomed:
            reasons.append(f"panel beyond the rig's {' and '.join(zoomed)} edge(s): the camera has zoomed in")
    numbers["sharpness"] = round(float(cv2.Laplacian(inside, cv2.CV_32F).var()), 1)
    return not reasons, reasons, numbers, rig


def legacy(old):
    """A rig of the first kind (the corners of the panel in the photograph and
    the quarter turns that make it upright) as a `Rig`."""
    corners = np.asarray(old["corners"], np.float64)
    roll = int(old.get("roll", 0))
    w, h = old["panel"]
    # `roll` turns bring the photograph's quad upright; undo it on the panel's corners
    panel_corners = np.array([[0, 0], [w, 0], [w, h], [0, h]], np.float64)
    if old.get("mirror"):
        panel_corners[:, 0] = w - panel_corners[:, 0]
    panel_corners = np.roll(panel_corners, roll, axis=0)
    matrix = cv2.getPerspectiveTransform(corners.astype(np.float32), panel_corners.astype(np.float32))
    return Rig(matrix, (w, h), tuple(old["photo"]), 0.0, None, "the corners of the first rigs", note=old.get("note", ""))


def main(argv=None):
    """The command line; every answer is one line of JSON. 0: yes; 1: no, said
    why; 2: the photograph or the rig could not be read."""
    import argparse

    from PIL import Image

    parser = argparse.ArgumentParser(prog="panelrig")
    sub = parser.add_subparsers(dest="what", required=True)
    p = sub.add_parser("calibrate", help="the rig from the calibration card")
    p.add_argument("photo")
    p.add_argument("--panel", required=True, help="480x800 or 800x480, as the card was drawn")
    p.add_argument("--run", type=int)
    p.add_argument("--age", type=float)
    p.add_argument("--out")
    p = sub.add_parser("rectify", help="a photograph as the panel")
    p.add_argument("photo")
    p.add_argument("--rig", required=True)
    p.add_argument("--out")
    p = sub.add_parser("ready", help="is this photograph fit to measure from")
    p.add_argument("photo")
    p.add_argument("--rig")
    p.add_argument("--panel", help="with no --rig: the card's panel, 480x800 or 800x480")
    p.add_argument("--age", type=float)
    p.add_argument("--run", type=int)
    p = sub.add_parser("drift", help="how far the camera moved between two rigs of one orientation")
    p.add_argument("first")
    p.add_argument("second")
    p = sub.add_parser("from-legacy", help="a rig of the first kind, as one of these")
    p.add_argument("old")
    p.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    said = dict(ok=False)

    def answer(code, **what):
        print(json.dumps({**said, **what}))
        return code

    try:
        if args.what == "from-legacy":
            rig = legacy(json.load(open(args.old)))
            rig.save(args.out)
            return answer(0, ok=True, rig=args.out, panel=list(rig.panel), method=rig.method)
        if args.what == "drift":
            a, b = Rig.load(args.first), Rig.load(args.second)
            # a rig maps the panel's physical rectangle whichever way the panel is
            # driven; two of different orientations name its corners in another order
            if tuple(a.panel) != tuple(b.panel):
                raise RigError("panel", f"the rigs are of a {a.panel[0]}x{a.panel[1]} and a {b.panel[0]}x{b.panel[1]} panel")
            moved = np.abs(a.quad() - b.quad()).max()
            return answer(0 if moved < DRIFT_MAX else 1, ok=bool(moved < DRIFT_MAX), moved_px=round(float(moved), 2))
        photo = Image.open(args.photo).convert("RGB")
        if args.what == "calibrate":
            rig = calibrate(photo, _size(args.panel), args.run)
            if args.out:
                rig.save(args.out)
            return answer(0, ok=True, **rig.to_dict())
        rig = Rig.load(args.rig) if args.rig else None
        if args.what == "rectify":
            panel, _ = rig.rectify(np.asarray(photo))
            Image.fromarray(panel).save(args.out or str(Path(args.photo).with_suffix("")) + "-panel.png")
            return 0
        panel = _size(args.panel) if args.panel else None
        ok, reasons, numbers, rig = readiness(photo, rig, args.age, args.run, panel)
        return answer(0 if ok else 1, ok=ok, reasons=reasons, numbers=numbers)
    except RigError as e:
        return answer(2, reason=e.reason, detail=e.detail)
    except OSError as e:
        # a file that is not a photograph, or is a broken one
        return answer(2, reason="photo", detail=str(e)[:200])
    except Exception as e:  # noqa: BLE001 — a gate reads one line; a traceback is none
        return answer(2, reason="internal", detail=f"{type(e).__name__}: {e}"[:200])


def _size(text):
    """'480x800' as a panel size."""
    try:
        w, h = (int(v) for v in text.lower().split("x"))
    except ValueError:
        raise RigError("panel", f"{text!r} is not a panel's size: 480x800 or 800x480") from None
    if (w, h) not in (PORTRAIT, LANDSCAPE):
        raise RigError("panel", f"{text!r} is not a panel's size: 480x800 or 800x480")
    return (w, h)


if __name__ == "__main__":
    sys.exit(main())
