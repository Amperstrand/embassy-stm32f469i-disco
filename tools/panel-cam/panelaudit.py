#!/usr/bin/env python3
"""panelaudit — the camera bench's verdict: does the panel show what it showed?

    python3 panelaudit.py same  RIG.json GOLDEN.jpg PHOTO.jpg [--allow-shift 2] [--tolerance 0.3] [--diff OUT.png]
    python3 panelaudit.py audit RIG.json --run DIR --against DIR [--rig-against RIG.json] [--all] [--diffs DIR]
    python3 panelaudit.py leds  RIG.json PHOTO.jpg [PHOTO.jpg ...]

`same` holds a photograph of the panel against one that was right and answers in one line of
JSON: `same`, `shifted`, `different`, `undecided`, `moved` or `unseen`, with the numbers it
answered on, the shift and the scale the rig needed among them. `audit` does it for a run: every
photograph in a directory (named as `cam-follow.sh` names them, `NN-<format>_<card>.jpg`)
against the photograph of the same card in a run that was right, and it prints what was not
`same`. `leds` reads the rig's LEDs off any number of photographs.

A rig gives, and it is one of two kinds. `panelrig.py` solves one from the calibration card's
markers, good to a quarter of a pixel; one serves one orientation of the panel and the place the
camera stood, so a gate names its rig. `camcalib.py` finds the panel's lit rectangle, coarser.
Either goes stale: on the bench of 2026-12-25 the camera stood 35 photograph pixels elsewhere for
a whole run, while from photograph to photograph of one run it did not move at all.

So before anything is judged the second photograph is found on the first, by OpenCV's ECC
(`cv2.findTransformECC`) as a bare shift and as an affine, each way scaled on its own — up a
Gaussian pyramid and once more at the panel's own size, from the starts that phase correlation
and template matching propose — and `shift` and `scale` say what that took. The places are
ranked by their agreement; of the first few, the best bare shift and the rig as it is — the rig
was calibrated to be right — the one is kept where the least differs. A card that recurs (bars,
a checkerboard, gratings, a staircase) agrees as well a whole period off as on the truth. A way
along which a card is one colour is left where the rig has it, since nothing shows a move there,
and along a staircase a move is not judged; `free` names them. In a run the rig is one thing:
where it moved to is the median of the photographs that lined up well on their own, and a card
that cannot be lined up on its own is laid at that place.

For a rig on a stand that does not move there is the stricter question, `--allow-shift 2`: any
shift over two pixels is `shifted`, which is how a stream displaced on the panel (#48) is told
from the camera (2026-12-25: thirty-five pairs, none over half a pixel). Beyond sixty pixels or
two and a half per cent is `moved`: the rig, to be calibrated again, and nothing is said of the
picture. Runs photographed through two rigs are compared with `--rig-against`, each photograph
through the rig of its own run.

The exposure is the camera's: the photographs are matched in gain and the ratio reported as
`brightness`. The white balance is the camera's too, and it is not
matched: between photographs taken a quarter of an hour apart a red card's channels came 0.44 to
1.43 apart from themselves (2026-12-26, five passes of one run laid on each other: a pass against
the next but one, fifteen of fifteen `same`; the first against the last, eleven, two `undecided`
and two `different` that name the camera). A card's two versions are photographed one after the
other. The lens's shading and the bench light's glare move with the rig and are taken out
of both photographs first, over the footprint the two share. What is judged is what the panel
drew, at half the panel's size, blurred by three pixels and high-passed: coarser than the wander
of a rig, finer than anything a screen puts on it. What is left is compared against a threshold
that is a fifth of the picture's contrast. What differs over `tolerance` of the panel (0.6 per
cent: a block forty-eight pixels square — a block reads some thirty-five pixels larger every
way, by its high-pass halo) makes `different`; less makes `undecided`, for a person with the
`--diff` image; nothing makes `same`. A photograph that is one colour and nothing else once the
glare is off it is held against the other's brightness and colour, so the landscape screen of
2026-12-25 — black where a picture was drawn — is `different` as well. And a photograph whose
edges agree with the golden's less than one half, however it is moved, is another picture:
`different` too.

What it cannot do: a card that cannot be lined up on its own and was rescaled by the camera —
a checkerboard two per cent larger is a checkerboard — comes back `moved` or `different`, and
is for the run to place. Of ninety photographs made on the host, every one moved but unscaled
was judged right, and eighty-two of all (2026-12-26; `tests/test_panelaudit.py`). Two runs at
two places of the camera compare through two rigs of a kind and no other way: each through
its own rig solved from the card, 11 `same`, 2 `undecided`, 2 `different` on the same two
cards; a rig solved from the card against one from the lit region, 14 `different` (2026-12-26;
`docs/evidence/calibration-2026-12-26.md`). And a rig is looked at — its rectified cards
beside the photograph — before its verdicts are quoted: one solved from a card photographed
at another place of the camera still lays two runs on each other, and they agree.

A photograph is held against a photograph. Not against the host's render of a card: a render has
no glare, no vignetting and none of the camera's tone, and on a periodic card the two cannot be
told apart by a whole period; `panelbench.py` measures each card against its render, knowing the
card.

Needs OpenCV (`pip install opencv-python-headless`), as `camcalib` does.
"""
import argparse
import glob
import json
import os
import sys

import cv2
import numpy as np
from PIL import Image
from skimage.metrics import structural_similarity

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import panelbench as pb  # noqa: E402
import panelmeasure as pm  # noqa: E402
import panelrig as pr  # noqa: E402

STEP = 0.0025
BLUR = 3.0
HALF = 2
GLARE = 12.0
FLAT = 12.0
ALLOW = 40.0
FAR = 60.0
INSET = 12  # the whole picture, this far in from its edge, is one more part to match
CHOICES = 3  # of the places found, the best three by agreement are judged by what differs there
MATCH = 0.5
SCALE = 0.0025
BLOB = 0.0005
# A piece that differs is a block drawn wrong from TOLERANCE of the panel, many small pieces from
# SPREAD. Twice the numbers of 2026-12-21, which counted a piece's area by two on the way from the
# half-size picture to the panel's pixels: the same limits, in true pixels (2026-12-26).
TOLERANCE = 0.006
SPREAD = 0.02
CHROMA = 0.1
SURE = 0.8
OFF = 6.0
SIDES = ("across", "down")
STOP = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 100, 1e-6)  # ECC's stopping rule
LEVELS = ((4, 8.0), (2, 4.0), (1, 0.0))  # the pyramid: each picture cut down by, and blurred by, panel px


class Marked:
    """A rig solved from the calibration card's markers (`panelrig.Rig`)."""

    def __init__(self, rig):
        self.rig, self.file = rig, {}


class Rig(pb.Rig):
    """A rig of the first kind, the panel's lit rectangle (`camcalib.py` writes it), with its
    mask: which of the panel's pixels the camera sees. Without a mask, all of them."""

    def __init__(self, path):
        super().__init__(path)
        with open(path) as f:
            self.file = json.load(f)
        beside = os.path.join(os.path.dirname(os.path.abspath(path)), self.file.get("mask") or os.path.splitext(os.path.basename(path))[0] + "-mask.png")
        self.mask = np.asarray(Image.open(beside).convert("L").resize((pm.PANEL_W, pm.PANEL_H), Image.NEAREST)) > 127 if os.path.exists(beside) else np.ones((pm.PANEL_H, pm.PANEL_W), bool)

def seen(rig, img):
    """A photograph of the panel as the framebuffer has it, through `rig`: (its luminance, its
    colour, which of the panel's pixels the camera saw), the first two float. An array is already
    the panel's own picture and is taken as it is."""
    if isinstance(img, np.ndarray):
        # the panel's own picture, at the rig's size: seen whole, whoever solved the rig
        rgb = img
        mask = np.ones(img.shape[:2], bool)
    elif isinstance(rig, Marked):
        rgb, mask = rig.rig.rectify(img)
    else:
        rgb = pm.rectify(img, pm.turned(rig.quad, rig.roll, rig.mirror))[0]
    if not isinstance(rig, Marked):
        mask = rig.mask  # what the camera sees of the panel; a picture already the panel's own: what it says
    rgb = np.asarray(rgb, dtype=np.float32)
    return pb.lum(rgb), rgb, np.asarray(mask, bool)


def load(path):
    """The rig a file names: solved from the calibration card's markers (`panelrig.py`) or of the
    first kind, the panel's lit rectangle (`camcalib.py`)."""
    with open(path) as f:
        said = json.load(f)
    return Marked(pr.Rig.from_dict(said)) if "homography" in said else Rig(path)


def _found(a, b, mask):
    """Where the most marked parts of `a` are in `b`, by OpenCV's template matching: the best
    two places of each, as the shift that brings `b` onto `a`. The parts are the two most marked
    quarters of the picture and the picture itself less `INSET`. A quarter of a card that recurs
    holds one period, and every place a whole period off matches it as well; the whole picture
    has its bounds, and lies in one place (2026-12-26: the gratings card, a whole patch off)."""
    h, w = a.shape
    ph, pw = h // 2, w // 2
    quarters = [(a[y : y + ph, x : x + pw], x, y) for x, y in ((0, 0), (w - pw, 0), (0, h - ph), (w - pw, h - ph))]
    parts = sorted(quarters, key=lambda q: -float(q[0].std()))[:2] + [(a[INSET:-INSET, INSET:-INSET], INSET, INSET)]
    out = []
    for part, px, py in parts:
        if float(part.std()) < FLAT:
            continue
        where = cv2.matchTemplate(b, part, cv2.TM_CCOEFF_NORMED)
        tops = np.argwhere((where == cv2.dilate(where, np.ones((9, 9), np.float32))) & (where >= MATCH))
        for y, x in sorted(tops.tolist(), key=lambda p: -where[p[0], p[1]])[:2]:
            out.append((float(x - px), float(y - py)))
    return out


def _start(a, b, mask):
    """Where `b` may lie on `a`, for the alignment to start from: where it is, where OpenCV's
    phase correlation of the two puts it, and where template matching puts the picture's most
    marked quarters. Zero is always among them: a picture of lines that recur — text, bars —
    has its tallest peak a whole period off (2026-12-25). `cv2.phaseCorrelate` says how `b` is
    moved back onto `a`: the other way to where it lies."""
    a, b = (np.where(mask, cv2.GaussianBlur(x.astype(np.float32), (0, 0), 1), 0) for x in (a, b))
    found = [(0.0, 0.0)]
    (back, up), response = cv2.phaseCorrelate(pm.highpass(a), pm.highpass(b))
    if response > 0 and max(abs(back), abs(up)) < max(a.shape):
        found.append((-float(back), -float(up)))
    found += _found(a, b, mask)
    out = []
    for x, y in found:  # once each, to the pixel
        if all(abs(x - i) > 1 or abs(y - j) > 1 for i, j in out):
            out.append((x, y))
    return [np.float32([[1, 0, x], [0, 1, y]]) for x, y in out]


def _ecc(a, b, mask, warp, motion):
    """OpenCV's ECC: `warp`, a map from `a`'s pixels to `b`'s, refined so that `b` sampled
    through it is most like `a` where `mask`; and how well they then agree, its correlation
    coefficient, -1 to 1 — None where OpenCV gives up, a picture too flat to align, and the
    warp is given back as it came."""
    try:
        cc, warp = cv2.findTransformECC(a, b, warp.astype(np.float32), motion, STOP, _inside(mask), 5)
    except cv2.error:
        return warp, None
    return np.asarray(warp, np.float64), float(cc)


def _a_camera_s(warp):
    """Whether an affine warp is a camera's move and not the alignment's wander: within ten per
    cent of the picture's size either way, its axes near square and near at right angles."""
    across, down = np.hypot(*warp[:, 0]), np.hypot(*warp[:, 1])
    square = float(np.dot(warp[:, 0], warp[:, 1]) / (across * down))
    return 0.9 <= across <= 1.1 and 0.9 <= down <= 1.1 and abs(across / down - 1) < 0.05 and abs(square) < 0.1


def _stairs(m):
    """Whether the means `m` climb in equal steps with plateaus between: a staircase, as the grey
    card's sixteen bands are. Told by its plateaus — runs of rows as level as noise — and by the
    steps between them; not by the jumps from row to row, which a lens splits into three small
    ones (2026-12-26). A corner mark, a ruler and a continuous ramp have no plateaus."""
    still = np.abs(np.diff(m)) <= 0.2  # noise moves a mean by a tenth of a level
    edges = np.diff(np.concatenate(([False], still, [False])).astype(np.int8))
    levels = [float(m[a:b].mean()) for a, b in zip(np.where(edges == 1)[0], np.where(edges == -1)[0], strict=True) if b - a >= 10]
    steps = np.diff(levels)
    steps = steps[np.abs(steps) > 1.0]
    if len(steps) < 4 or (np.sign(steps[1:]) != np.sign(steps[:-1])).any():
        return False
    return bool(np.std(steps) < 0.3 * float(np.mean(np.abs(steps))))


def _free(la, mask):
    """The ways along which a photograph cannot say where a picture lies, from the picture's own
    content seen whole — the means of its columns tell of one way, of its rows of the other, so
    that sensor noise, which is not whole, counts for nothing. `flat` is the ways along which it
    is one colour, as bars are down their length: nothing shows a move there, and the place is
    left as it was. `loose` is the ways whose shift is not judged: the flat ones, and the
    staircases — a step off is the same staircase but for its end bands, and a correlation lines
    it up there all the same (2026-12-26)."""
    sums, count = [np.where(mask, la, 0.0).sum(axis=axis) for axis in (0, 1)], [mask.sum(axis=axis) for axis in (0, 1)]
    means = [t / np.maximum(c, 1) for t, c in zip(sums, count, strict=True)]
    spread = [float(m[c > 0].std()) for m, c in zip(means, count, strict=True)]
    # A fifth of the other way's, at most: the bars are one colour down their length to within
    # two levels in ninety — a title line at their top — and by an absolute floor they were not
    # (2026-12-26).
    flat = [name for name, way in zip(SIDES, spread, strict=True) if way < FLAT and way * 20 < max(spread)]
    loose = list(flat)
    loose += [name for name, m in zip(SIDES, means, strict=True) if name not in loose and _stairs(m)]
    return flat, loose


def _leaving(warp, free):
    """`warp` made to leave the ways in `free` where they were, place and all. A picture that is
    one colour along a way looks the same wherever it lands there, and a way nothing holds, the
    alignment wanders in: on the bench's bars the warp's scale down the picture ran to sixty
    (2026-12-25), and its shift to three hundred (2026-12-26) — which laid the photograph from
    rows that are not there, and left three fifths of the panel to be judged."""
    warp = warp.copy()
    if "across" in free:
        warp[0] = (1.0, 0.0, 0.0)
    if "down" in free:
        warp[1] = (0.0, 1.0, 0.0)
    return warp


def _inside(mask):
    """`mask` a pixel in from its edge: the last row of what a filter can see whole. By no more
    than that — nine pixels in, it took the edges card's line, which is the panel's first and
    last row, out of the picture (2026-12-26)."""
    return cv2.erode(mask.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0


def _places_to_judge(found):
    """The places `compare` judges, best agreement first: the first few, and always the best bare
    shift and the rig as it is. On a card that recurs, a shift and a scale trade places — a
    staircase lined up a band off, a little rescaled, correlates as well as on the truth — and
    the affine that agrees best moves its edges by two pixels (2026-12-26: the grey card on the
    bench, read through a rig that was right, a fortieth of it called different). The rig was
    calibrated to be right: it is a candidate itself, and the place where the least differs wins."""
    picks = found[:CHOICES]
    for extra in (next((f for f in found if np.array_equal(f[0][:, :2], np.eye(2))), None), (np.eye(2, 3), 1.0)):
        if extra is not None and all(np.abs(extra[0] - p[0]).max() > 1e-6 for p in picks):
            picks.append(extra)
    return picks


def _shown(mask):
    """`mask`, what a photograph shows of the panel, less the two pixels next to what it does not
    show: there the lens has mixed the panel with the bezel behind it, and no golden has that
    mixture. The panel's own outer frame is not next to anything unseen — the photograph ends
    there — and keeps its first and last rows, which the edges card is (2026-12-26)."""
    frame = np.zeros_like(mask)
    frame[:2, :], frame[-2:, :], frame[:, :2], frame[:, -2:] = True, True, True, True
    return mask & (cv2.erode(mask.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0 | frame)


def _soft(x, m):
    """A picture blurred by `BLUR` where it is seen, and nowhere else: what the photograph does
    not see counts for nothing, where blurred plainly it counts as black, and bleeds six pixels
    into what is seen — every edge of the seen region then differed (2026-12-26). The blur of the
    picture times the mask over the blur of the mask: a normalised convolution."""
    m = m.astype(np.float32)
    return cv2.GaussianBlur(x * m, (0, 0), BLUR) / np.maximum(cv2.GaussianBlur(m, (0, 0), BLUR), 1e-6)


def _laid(lb, warp, shape, nearest=False):
    """`lb` moved by `warp`, a 2 by 3 affine that says where in `lb` each place of the golden is."""
    w, h = shape
    flags = cv2.INTER_NEAREST if nearest else cv2.INTER_LINEAR
    return cv2.warpAffine(lb, warp.astype(np.float32), (w, h), flags=flags | cv2.WARP_INVERSE_MAP)


def _agreement(a, laid, mask):
    """OpenCV's ECC coefficient between two pictures of one size where `mask`: 1 for the same
    picture, 0 for none of it, -1 for its negative."""
    try:
        return float(cv2.computeECC(a, laid, _inside(mask)))
    except cv2.error:
        return -1.0


def places(la, lb, mask):
    """Where `lb` may lie on `la`: the places found, each an affine warp that moves it there and
    how well they then agree (OpenCV's ECC correlation coefficient, -1 to 1), the best first.

    OpenCV's ECC up a Gaussian pyramid, coarse and blurred to fine: a large shift is found where
    the picture is a few blobs, the last fifth of a pixel where it is lines. A picture too fine
    for a level is flat there and passes through it as it is. Each start — where the two already
    lie, the phase correlation's one guess, and template matching's — goes up the pyramid as an
    affine and as a bare shift, and the ways the golden is one colour along are left where they
    were. What ranks the places is how well the pictures agree at the last level, every candidate
    judged alike there: never a peak's height, never a warp's report of itself at a coarser
    scale. A card that recurs — a checkerboard, gratings — agrees as well a whole period off as
    on the truth, so `compare` judges the first few places by what differs there. A level that
    the blur has emptied of the picture is not climbed: on a flat picture ECC reports an
    agreement of one and moves the warp by what is no more than noise (2026-12-26: the gratings,
    a whole period off from an exact start). A warp that is not a camera's move is not kept."""
    la, lb = la.astype(np.float32), lb.astype(np.float32)
    flat, _ = _free(la, mask)
    whole = _contrast(la, mask)
    pyramid = []
    for k, blur in LEVELS:
        a, b = ((cv2.GaussianBlur(x, (0, 0), blur) if blur else x)[::k, ::k] for x in (la, lb))
        m = cv2.erode(mask[::k, ::k].astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
        if _contrast(a, m) < 0.2 * whole:
            continue  # the blur has left a fifth or less of the picture: agreement there is noise's
        pyramid.append((a, b, m, k))
    found = []
    for start in _start(la, lb, mask):
        for motion in (cv2.MOTION_AFFINE, cv2.MOTION_TRANSLATION):
            warp, cc = start, None
            for a, b, m, k in pyramid:
                down = warp.copy()
                down[:, 2] /= k  # the warp, in this level's pixels
                warp, cc = _ecc(a, b, m, _leaving(down, flat), motion)
                warp = _leaving(warp, flat)
                warp[:, 2] *= k
            if not _a_camera_s(warp):
                continue
            if cc is None:  # flat to the last level, so not aligned there: judged there all the same
                a, b, m, _ = pyramid[-1]
                cc = _agreement(cv2.GaussianBlur(a, (0, 0), 2.5), cv2.GaussianBlur(_laid(b, warp, a.shape[::-1]), (0, 0), 2.5), m)
            found.append((warp, float(cc)))
        # And from the start itself, at the panel's own size, as a bare shift. A coarse level of a
        # card that recurs has one attractor a whole period from the truth, and draws every start
        # into it: the gratings, sixteen pixels off from an exact start, agreement 0.994 against
        # 0.999 on the truth (2026-12-26).
        warp, cc = _ecc(la, lb, mask, _leaving(start, flat), cv2.MOTION_TRANSLATION)
        if cc is not None and _a_camera_s(warp):
            found.append((_leaving(warp, flat), float(cc)))
    found.sort(key=lambda f: -f[1])
    return found or [(np.float32([[1, 0, 0], [0, 1, 0]]), -1.0)]


def align(la, lb, mask):
    """Where `lb` lies on `la`: the best of `places` — an affine warp that moves it there, and how
    well they then agree."""
    return places(la, lb, mask)[0]


def _moved_by(warp, shape):
    """An affine warp told as the picture's move: where it shifts the centre of a picture of
    `shape`, in its pixels, and its scale each way."""
    h, w = shape
    centre = np.array([w / 2, h / 2, 1.0])
    shift = warp @ centre - centre[:2]
    return (float(shift[0]), float(shift[1])), (float(np.hypot(*warp[:, 0])), float(np.hypot(*warp[:, 1])))


def _forcing(scale_x, scale_y, dx, dy, shape):
    """The warp that scales a picture of `shape` about its centre and moves it: a geometry found
    for a whole run, used as it is."""
    h, w = shape
    return np.array([[scale_x, 0, w / 2 + dx - scale_x * w / 2], [0, scale_y, h / 2 + dy - scale_y * h / 2]])


def fit(x, y):
    """The gain and the offset that make `x` look like `y`, fitted twice: the second time without
    what lies far from the first, so that what really differs does not pull the match its way."""
    keep = np.ones(len(x), dtype=bool)
    for _ in range(2):
        gain, offset = np.polyfit(x[keep], y[keep], 1)
        off = np.abs(y - (gain * x + offset))
        keep = off <= max(6.0, 3.0 * float(np.median(off[keep])))
    return float(gain), float(offset)


def _contrast(x, m):
    """How far a picture varies where it is seen: its 99.9th percentile less its fifth, so that a
    card of thin lines on black — the rulers, the edges — is not one colour."""
    v = x[m]
    return float(np.percentile(v, 99.9) - np.percentile(v, 5)) if len(v) else 0.0


def _colour(rgb, m):
    """The colour of what is seen: each channel's share of the three."""
    s = rgb[m].mean(axis=0)
    return s / s.sum() if s.sum() > 0 else s


def _half(x):
    return cv2.resize(x, (pm.PANEL_W // HALF, pm.PANEL_H // HALF), interpolation=cv2.INTER_AREA)


def _band(x, m):
    """A picture without what changes slowly in it — the lens's shading and the bench light's glare, which move with the rig and are not the panel's doing — each pixel against the mean of what is seen about it, so that the dark bezel beyond the mask counts for nothing. What a screen draws is left."""
    near = cv2.GaussianBlur(x * m, (0, 0), GLARE)
    seen = cv2.GaussianBlur(m, (0, 0), GLARE)
    return x - near / np.maximum(seen, 1e-6)


def _unlike(ga, gb, m):
    """How unlike two pictures of one size are, where `m`: for the record, their structural
    similarity (the mean of scikit-image's); the picture of their difference; and the pieces that
    differ, each as x, y, width, height and area in panel pixels, the largest first. A pixel
    differs where the pictures are more than a fifth of the golden's contrast, or six levels,
    apart: what a lens's blur, a sensor's noise and the light's bleed into a dark card do not
    reach, and a block drawn wrong does. Structural similarity is not the judge: in a flat dark
    region it calls four levels of bleed unalike (2026-12-26). The pieces are OpenCV's connected
    components, the picture first closed by a disc of five so that an edge broken by noise is
    one piece."""
    ssim = float(structural_similarity(ga, gb, data_range=255.0, full=True)[1][m].mean())
    d = ga - gb
    t = max(6.0, 0.2 * _contrast(ga, m))
    closed = cv2.dilate(((np.abs(d) > t) & m).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))) > 0
    _, _, stats, _ = cv2.connectedComponentsWithStats((closed & m).astype(np.uint8), 8)
    panel = float(pm.PANEL_W * pm.PANEL_H)
    pieces = [list(map(int, np.rint(stat[:4] * HALF))) + [float(stat[4]) * HALF * HALF] for stat in stats[1:]]
    return ssim, d, sorted((p for p in pieces if p[4] >= BLOB * panel), key=lambda p: -p[4])


def _sheet(ga, gb, unlike, blobs, path):
    """Three pictures side by side, at the size the difference was made at: the golden, the
    photograph as it was laid on it, and where they are unlike, a box round each piece."""
    def show(x):
        return np.clip(np.rint(x * 2 + 128), 0, 255).astype(np.uint8)

    last = show(2.0 * unlike)
    for x, y, w, h, _ in blobs:
        cv2.rectangle(last, (x // HALF, y // HALF), ((x + w) // HALF, (h + y) // HALF), 255, 1)
    Image.fromarray(np.concatenate([show(ga)[..., None].repeat(3, 2), show(gb)[..., None].repeat(3, 2), last[..., None].repeat(3, 2)], 1)).save(path)


def compare(rig, golden, photo, allow_shift=ALLOW, tolerance=TOLERANCE, diff=None, rig_golden=None, forced=None):
    """Whether a photograph of the panel shows what the golden one did, and on what numbers.
    The photograph is read through `rig` and the golden through `rig_golden` when the camera
    stood elsewhere for it; `forced` is a geometry found for the whole run, used as it is. With
    `diff`, three pictures are written there (`_sheet`)."""
    la, ca, here = seen(rig_golden or rig, golden)
    lb, cb, there = seen(rig, photo)
    there = _shown(there)
    ha, hb0 = _half(_soft(la, here)), _half(_soft(lb, there))
    mh_a, mh_b = _half(here.astype(np.float32)) > 0.5, _half(there.astype(np.float32)) > 0.5
    ga, gb0 = _band(ha, mh_a.astype(np.float32)), _band(hb0, mh_b.astype(np.float32))
    ka, kb = _contrast(ga, mh_a), _contrast(gb0, mh_b)
    ma, mb = float(la[here].mean()), float(lb[there].mean())
    colour = float(np.abs(_colour(ca, here) - _colour(cb, there)).max())
    out = {"seen": [round(float(here.mean()), 4), round(float(there.mean()), 4)], "contrast": [round(ka, 1), round(kb, 1)],
           "brightness": round(mb / ma, 3) if ma >= 1.0 else None, "colour": round(colour, 3)}
    if ka < FLAT and kb < FLAT:
        if abs(ma - mb) > max(6.0, 0.1 * max(ma, mb)):
            return dict(out, verdict="different", why="one colour, at %.0f and %.0f of 255" % (ma, mb))
        if min(ma, mb) >= 20 and colour > CHROMA:
            return dict(out, verdict="different", why="one colour, its shares %.2f apart" % colour)
        return dict(out, verdict="same", why="")
    if min(ka, kb) < FLAT and max(ka, kb) >= 2 * FLAT:
        # One colour but for the edge of what the photograph shows: the bezel has come into the
        # picture, the rig being stale. It is the rig, and not the picture, that is wrong
        # (2026-12-26: the camera 35 pixels away for a run, read through one rig, every flat card).
        inner = np.ones((2 * int(ALLOW) + 1,) * 2, np.uint8)
        inner = _half(cv2.erode((here & there).astype(np.uint8), inner).astype(np.float32)) > 0.5
        if _contrast(ga, mh_a & inner) < FLAT and _contrast(gb0, mh_b & inner) < FLAT:
            return dict(out, verdict="moved", why="one colour but for the edge of what the photograph shows, contrast %.1f and %.1f: the rig, to be calibrated again" % (ka, kb))
        return dict(out, verdict="different", why="one shows one colour and nothing else: contrast %.1f and %.1f" % (ka, kb))
    # else a picture near the limit of one colour — the sixteen highest greys are — is compared as
    # a picture: on either side of the limit is not "one colour and nothing else" (2026-12-26)
    if here.mean() < 0.6 or there.mean() < 0.6:
        return dict(out, verdict="unseen", why="%s of the panel is seen" % " and ".join("%.0f%%" % (100 * x) for x in out["seen"]))
    found = [(_forcing(*forced, la.shape), 1.0)] if forced is not None else _places_to_judge(places(la, lb, here))
    flat, loose = _free(la, here)
    if loose:
        out["free"] = loose  # the picture's own content does not say where it lies along these ways
    panel = float(pm.PANEL_W * pm.PANEL_H)
    best = None
    for warp, match in found[:CHOICES]:
        if match < MATCH:
            break  # the places after agree less still
        # Both pictures are cut to the footprint they share before anything else is done to them,
        # and blurred and high-passed over that same footprint. Done over each one's own, one
        # window is reflected where the other is cut, and the last rows of a bright card differ
        # by nine levels (2026-12-26: the grey staircase, laid exactly).
        seen_b = _laid(there.astype(np.float32), warp, lb.shape[::-1], nearest=True) > 0.5
        whole = _shown(here & seen_b)
        hb = _half(_soft(_laid(lb, warp, lb.shape[::-1]), whole))
        mh = _half(whole.astype(np.float32)) > 0.5
        if not mh.any():
            continue
        ha = _half(_soft(la, whole))
        # The exposure is the camera's: the golden is matched to the photograph where both are seen,
        # on the blurred pictures, and the ratio is said of in `brightness`. Not at the panel's own
        # size, where the lens's blur of a thin line reads as exposure: 0.56 on the ruler card,
        # where the truth was 1.0 (2026-12-26).
        gain, offset = fit(ha[mh], hb[mh])
        matched, gb = gain * _band(ha, mh.astype(np.float32)), _band(hb, mh.astype(np.float32))
        ssim, unlike, blobs = _unlike(matched, gb, mh)
        share = sum(b[4] for b in blobs) / panel
        shift, scale = _moved_by(warp, la.shape)
        far = any(abs(shift[i]) > FAR for i in (0, 1) if SIDES[i] not in loose) or any(abs(v - 1) > 0.025 for v in scale)
        cost = (far, sum(b[4] >= tolerance * panel for b in blobs), share)  # a place the rig could have gone to first
        if best is None or cost < best[0]:
            numbers = dict(scale=[round(scale[0], 4), round(scale[1], 4)], shift=[round(shift[0], 2), round(shift[1], 2)], match=round(match, 3),
                           ssim=round(ssim, 4), changed=round(share, 4), blobs=[[round(v) for v in b] for b in blobs[:8]])
            best = (cost, match, numbers, matched, gb, unlike, blobs)
        if not blobs:
            break  # nothing differs at this place: no place is better than it
    if best is None:
        return dict(out, verdict="different", why="nothing lines up with the golden, however it is moved (agreement %.2f): another picture" % found[0][1])
    (far, _, _), match, numbers, matched, gb, unlike, blobs = best
    out.update(numbers)
    shift, scale, share = numbers["shift"], numbers["scale"], numbers["changed"]
    moved = "the picture lies %s pixels from where it was, scaled %s" % (shift, scale)
    if far:
        if match < SURE:
            return dict(out, verdict="different", why="nothing lines up with the golden, however it is moved (agreement %.2f): another picture" % match)
        return dict(out, verdict="moved", why="the rig, further than a picture is lined up for: " + moved)
    if diff:
        _sheet(matched, gb, unlike, blobs, diff)
    big = [b for b in blobs if b[4] >= tolerance * panel]
    if big:
        x, y, w_, h_, _ = big[0]
        return dict(out, verdict="different", why="%d block%s differ, %.1f%% of the panel; the largest %d by %d at x %d, y %d" % (len(big), "s" if len(big) > 1 else "", 100 * share, w_, h_, x, y))
    if share >= SPREAD:
        return dict(out, verdict="different", why="%.1f%% of the panel differs, in %d small pieces" % (100 * share, len(blobs)))
    off = any(abs(shift[i]) > allow_shift for i in (0, 1) if SIDES[i] not in loose)
    off = off or any(abs(scale[i] - 1) > max(SCALE + STEP, allow_shift / 400) for i in (0, 1) if SIDES[i] not in loose)
    if off:
        return dict(out, verdict="shifted", why=moved + ", and nothing else")
    if blobs:
        return dict(out, verdict="undecided", why="%d piece%s smaller than %.1f%% of the panel, %.2f%% altogether; --diff shows them" % (len(blobs), "s" if len(blobs) > 1 else "", 100 * tolerance, 100 * share))
    if min(ma, mb) >= 20 and colour > CHROMA:
        return dict(out, verdict="different", why="the colour shares are %.2f apart" % colour)
    return dict(out, verdict="same", why="")


def leds(rig, paths):
    """Each LED the rig names, in each photograph: `on` where it shines with half its calibrated
    light or more, `off` where with a quarter or less, else `?`; and how many times a second it
    changed over the photographs, from the files' times."""
    out = {}
    for name, led in (rig.file.get("leds") or {}).items():
        if not led:
            continue
        x, y = led["xy"]
        reach = max(2.0, 0.7 * led["radius"])
        lit = float(pb.lum(np.array(led["rgb"], dtype=float)))
        states, over = [], []
        for path in paths:
            with Image.open(path) as img:
                a = np.asarray(img.convert("RGB")).astype(float)
            x0, y0 = int(x - reach), int(y - reach)
            patch = a[max(0, y0):int(y + reach) + 1, max(0, x0):int(x + reach) + 1]
            yy, xx = np.mgrid[max(0, y0):int(y + reach) + 1, max(0, x0):int(x + reach) + 1]
            inside = (xx - x) ** 2 + (yy - y) ** 2 <= reach ** 2
            share = float(pb.lum(patch[inside]).mean()) / lit if inside.any() and lit > 0 else 0.0
            over.append(round(share, 2))
            states.append("on" if share >= 0.5 else "off" if share <= 0.25 else "?")
        times = [os.path.getmtime(p) for p in paths]
        flips = sum(u != v for u, v in zip(states, states[1:], strict=False))
        out[name] = {"states": states, "over_its_light": over, "flips": flips,
                     "changes_a_second": round(flips / (times[-1] - times[0]), 2) if flips and times[-1] > times[0] else None}
    return out



def _one(rig, rig_golden, allow_shift, tolerance, photo, golden, diff, forced=None):
    """One photograph against its golden, or `no golden`."""
    if golden is None:
        return {"photo": os.path.basename(photo), "verdict": "no golden"}
    with Image.open(golden) as b, Image.open(photo) as a:
        row = compare(rig, b.convert("RGB"), a.convert("RGB"), allow_shift, tolerance, diff, rig_golden, forced)
    return dict(row, photo=os.path.basename(photo))


def audit(rig, run, against, allow_shift=ALLOW, tolerance=TOLERANCE, diffs=None, rig_golden=None):
    """Every photograph in `run` against the last photograph of its own `<format>_<card>` in
    `against`: what was asked and answered for each. The photographs in `against` are read
    through `rig_golden` when the camera stood elsewhere when they were taken. Where the rig
    moved to is the median of the photographs whose edges agreed well (`SURE`). One that lined
    up on its own keeps what it found; one that could not — lying beyond where a rig goes, or
    with edges that agreed poorly — is judged again, laid at the run's place, and what it found
    on its own is kept beside the verdict. (Until 2026-12-26 every photograph more than `OFF`
    from the median was laid there, and with a rig stale by thirty-five pixels the per-card scales
    scattered further than that: twenty-six of thirty-five came out different, against eight.)"""
    golden = {}
    for p in sorted(glob.glob(os.path.join(against, "*.jpg"))):
        golden[os.path.basename(p).split("-", 1)[-1][:-4]] = p
    jobs = []
    for p in sorted(glob.glob(os.path.join(run, "*.jpg"))):
        name = os.path.basename(p).split("-", 1)[-1][:-4]
        jobs.append((p, golden.get(name), os.path.join(diffs, name + ".png") if diffs and name in golden else None))
    rows = [_one(rig, rig_golden, allow_shift, tolerance, p, g, d) for p, g, d in jobs]
    sure = [r for r in rows if (r.get("match") or 0) >= SURE and r["verdict"] != "moved"]
    if len(sure) >= 3:
        where = [float(np.median([r[k][i] for r in sure])) for k in ("shift", "scale") for i in (0, 1)]
        for i, (p, g, d) in enumerate(jobs):
            r = rows[i]
            found = g and "shift" in r and r not in sure and (abs(r["shift"][0] - where[0]) > OFF or abs(r["shift"][1] - where[1]) > OFF or abs(r["scale"][0] - where[2]) > 2 * STEP or abs(r["scale"][1] - where[3]) > 2 * STEP)
            if found:
                rows[i] = dict(_one(rig, rig_golden, allow_shift, tolerance, p, g, d, forced=(where[2], where[3], where[0], where[1])), photo=r["photo"],
                               found_on_its_own={k: r[k] for k in ("shift", "scale", "match", "verdict")})
    moved = [r for r in rows if r["verdict"] == "moved"]
    lined = [r for r in rows if "shift" in r]
    if moved and len(moved) > 0.5 * len(lined):
        for r in rows:
            if r["verdict"] in ("shifted", "undecided") or (r["verdict"] == "different" and r.get("match", 0) >= MATCH):
                r["verdict"], r["why"] = "undecided", "judged on a wrong alignment, the rig having moved: " + r["why"]
    return rows


def brief(rows, every=False):
    """The count of each verdict, and a table of every photograph that was not `same`."""
    count = {}
    for r in rows:
        count[r["verdict"]] = count.get(r["verdict"], 0) + 1
    out = ["; ".join("%d %s" % (n, v) for v, n in sorted(count.items())) or "no photographs"]
    if rows and sum(r["verdict"] == "moved" for r in rows) > 0.5 * len([r for r in rows if "shift" in r]):
        out.append("The rig moved between the two runs, past what a picture is lined up for: calibrate each run from its own cards and give the one's rig to --rig-against.")
    if every or any(r["verdict"] != "same" for r in rows):
        out += ["| photograph | verdict | what was seen | shift | scale | brightness | match |", "|---|---|---|---|---|---|---|"]
        for r in rows:
            if every or r["verdict"] != "same":
                out.append("| %s | %s | %s | %s | %s | %s | %s |" % (r["photo"], r["verdict"], r.get("why", ""), r.get("shift", "—"), r.get("scale", "—"), r.get("brightness", "—"), r.get("match", "—")))
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="what", required=True)
    s = sub.add_parser("same", help="a photograph of the panel against one that was right")
    s.add_argument("rig")
    s.add_argument("golden", help="what was right")
    s.add_argument("photo", help="what is asked of it")
    s.add_argument("--allow-shift", type=float, default=ALLOW, help="strict: `shifted` when the picture lies further than this from the golden, in panel pixels. Off by default (40): a rig that gives a little is no fault of the panel. On a stand that does not move, 2 tells a displaced stream from the camera")
    s.add_argument("--tolerance", type=float, default=100 * TOLERANCE, help="the smallest difference that is `different`, in per cent of the panel (default 0.6)")
    s.add_argument("--diff", help="write three pictures here: the golden, the photograph laid on it, and what differs")
    r = sub.add_parser("audit", help="a run against a run that was right")
    r.add_argument("rig")
    r.add_argument("--run", required=True, help="the photographs of the run (NN-<format>_<card>.jpg)")
    r.add_argument("--against", required=True, help="a run that was right: each card's photograph there is the golden")
    r.add_argument("--rig-against", help="the rig of the photographs in --against, when the camera stood elsewhere for them")
    r.add_argument("--allow-shift", type=float, default=ALLOW, help="as for `same`")
    r.add_argument("--tolerance", type=float, default=100 * TOLERANCE, help="as for `same`")
    r.add_argument("--all", action="store_true", help="a row for every photograph, not only those not `same`")
    r.add_argument("--diffs", help="write the three pictures of every photograph not `same` here")
    led = sub.add_parser("leds", help="the rig's LEDs, read off photographs")
    led.add_argument("rig")
    led.add_argument("photos", nargs="+")
    a = ap.parse_args(argv)
    rig = load(a.rig)
    if a.what == "leds":
        found = leds(rig, a.photos)
        if not found:
            print("no rig: %s names no LED: calibrate with --led NAME ON.jpg OFF.jpg" % a.rig, file=sys.stderr)
            return 2
        print(json.dumps(found))
        return 0
    if a.what == "same":
        row = _one(rig, None, a.allow_shift, a.tolerance / 100, a.photo, a.golden, a.diff)
        print(json.dumps(row))
        return 1 if row["verdict"] in ("different", "shifted", "moved", "unseen") else 0
    rows = audit(rig, a.run, a.against, a.allow_shift, a.tolerance / 100, a.diffs, load(a.rig_against) if a.rig_against else None)
    with open(os.path.join(a.run, "audit.json"), "w") as f:
        json.dump(rows, f, indent=1)
    print(brief(rows, a.all))
    return 1 if any(r["verdict"] in ("different", "shifted", "moved") for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
