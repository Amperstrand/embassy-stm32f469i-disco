"""capcheck — whether a photograph may judge a panel, said before it does.

Three accounts go in, and each can refuse the photograph:

* the camera page's, kept beside the photograph by `benchrun.py`: how old the camera's
  delivered frame was when it was photographed, whether the camera had delivered a new
  frame since the photograph before, whether the track is live and unmuted, and the
  camera's settings as the browser reports them, beside what was asked of it;
* the rig's: where the panel is (`panelrig.py`), whether the whole of it is in the
  photograph, whether its edges are where the rig puts them (the camera has moved), and
  whether the camera stands as it did when the rig was solved -- the zoom above all
  (`opticalhil.py calibrate` keeps the camera's settings in the rig file, `camera`);
* the photograph's: whether the panel is overexposed, whether it is sharp, and whether
  something uniform stands in front of it.

`check` answers a dict: `valid`, `reasons` (each one refuses the photograph), `warnings`
(kept with the verdict, and do not refuse it), `metrics`. Nothing here says what the panel
shows: `panelaudit.py` does that, and only on a photograph that passed.

What is a warning and not a refusal, and why: a dark panel may be a black card; a large
flat mid-tone area may be the screen's own design. With the host's render of what the panel
should show (`expected=`), both become refusals.
"""

import cv2
import numpy as np
import panelrig as pr

LIMITS = {
    "frame_age_ms": 500.0,  # the camera's delivered frame, this old at the moment of the photograph
    "host_wait_s": 10.0,  # from the request to the photograph
    "zoom_apart": 0.02,  # the camera's zoom from the rig's, in the camera's units
    "ec_apart": 0.05,  # its exposure compensation from the rig's, in stops
    "hi_max": 0.35,  # of the panel at 250 or more: overexposed (raised by a light `expected`)
    "hi_over": 0.10,  # ... or this much more of the panel at 250 than the expected has
    "blown_max": 0.02,  # with the expected: of what was drawn in greys darker than white, this much reading 250 or more
    "contrast_min": 12.0,  # levels between the panel's 5th and 95th percentile
    "dark_max": 0.97,  # of the panel at 5 or less: dark
    "sharpness_min": 40.0,  # the variance of the panel's Laplacian
    "sharpness_share": 0.25,  # ... or under this share of the sharpest photograph of the run
    "sharp_share_min": 0.03,  # with the expected: the photograph's sharpness over the render's, seen through a soft lens (sharp photographs: 0.035 and up)
    "cover_max": 0.5,  # of the panel in flat, mid-tone blocks: something may stand in front of it
    "cover_cell": 32,  # the blocks, in panel pixels
    "cover_std": 3.0,  # how flat a block must be
}


def frame_verdict(account, limits=None):
    """What the page's account of the frame refuses: a frame the camera had not refreshed,
    a track that is not live. `(reasons, warnings)`; an account that says nothing refuses."""
    L = dict(LIMITS, **(limits or {}))
    reasons, warnings = [], []
    if not account:
        return ["no account of the frame: the camera's page did not say how old it was"], warnings
    age = account.get("frame_age_ms")
    if age is None:
        reasons.append("no frame age: the camera's page did not say how old the frame was")
    elif age > L["frame_age_ms"]:
        reasons.append("the camera's frame was %.0f ms old when photographed: the stream is stalled" % age)
    if account.get("same_frame_as_last"):
        reasons.append("the camera delivered no new frame since the photograph before: the same frame twice")
    wait = account.get("host_wait_s")
    if wait is not None and wait > L["host_wait_s"]:
        warnings.append("the photograph took %.1f s to come" % wait)
    s = account.get("settings") or {}
    if s:
        if s.get("muted") or (s.get("rs") and s["rs"] != "live"):
            reasons.append("the camera's track is %s%s" % (s.get("rs"), ", muted" if s.get("muted") else ""))
        if s.get("vrs") is not None and s["vrs"] < 2:
            reasons.append("the page has no frame of the camera (readyState %s)" % s["vrs"])
        if s.get("paused"):
            warnings.append("the page's video is paused")
        asked = s.get("asked") or {}
        for key, said, unit in (("ev", "ec", "stops"), ("zoom", "zoom", "")):
            if asked.get(key) is not None and s.get(said) is not None and abs(float(asked[key]) - float(s[said])) > 0.001:
                warnings.append("%s asked %s, the camera says %s%s" % (key, asked[key], s[said], " " + unit if unit else ""))
    return reasons, warnings


def camera_apart(rig, account, limits=None):
    """Whether the camera stands as it did when the rig was solved: its zoom and its
    exposure compensation, when the rig file says them (`opticalhil.py calibrate`)."""
    L = dict(LIMITS, **(limits or {}))
    mine, now = getattr(rig, "camera", None), (account or {}).get("settings") or {}
    if not mine or not now:
        return []
    apart = []
    for key, said, tol, unit in (("zoom", "zoom", L["zoom_apart"], ""), ("ev", "ec", L["ec_apart"], " stops")):
        if mine.get(key) is not None and now.get(said) is not None and abs(float(mine[key]) - float(now[said])) > tol:
            apart.append("the camera's %s is %s, and the rig was solved at %s%s: calibrate again" % (key, now[said], mine[key], unit))
    return apart


def exposure(lum, mask=None):
    """Of the panel in the photograph: the share at 250 or more, the share at 5 or less, and
    the levels between its 5th and 95th percentile."""
    v = lum[mask] if mask is not None else lum.ravel()
    if v.size == 0:
        return {"hi": 0.0, "lo": 1.0, "contrast": 0.0, "p5": 0.0, "p50": 0.0, "p95": 0.0}
    p5, p50, p95 = (float(x) for x in np.percentile(v, (5, 50, 95)))
    return {"hi": round(float((v >= 250).mean()), 4), "lo": round(float((v <= 5).mean()), 4),
            "contrast": round(p95 - p5, 1), "p5": round(p5, 1), "p50": round(p50, 1), "p95": round(p95, 1)}


def cover(rgb, mask=None, cell=None, flat=None):
    """The share of the panel taken by blocks that show one mid-tone level: nothing the
    panel draws is that flat over that much, and something in front of it is."""
    cell = cell or LIMITS["cover_cell"]
    flat = flat or LIMITS["cover_std"]
    h, w = rgb.shape[:2]
    if mask is None:
        mask = np.ones((h, w), bool)
    lum = pr.gray(rgb).astype(np.float32)
    n = whole = 0
    for y in range(0, h - cell + 1, cell):
        for x in range(0, w - cell + 1, cell):
            block, seen = lum[y : y + cell, x : x + cell], mask[y : y + cell, x : x + cell]
            if seen.mean() < 0.99:
                continue
            whole += 1
            mean = float(block.mean())
            if 30.0 <= mean <= 220.0 and float(block.std()) < flat:
                n += 1
    return round(n / whole, 4) if whole else 0.0


def sharpness(lum, mask=None):
    """The variance of the panel's Laplacian: falls with every kind of softness."""
    v = lum.astype(np.float32)
    if mask is not None:
        v = v * mask
    lap = pr.cv2.Laplacian(v, pr.cv2.CV_32F)
    return round(float(lap[mask].var()) if mask is not None else float(lap.var()), 1)


def check(photo, rig, account=None, limits=None, sharpest=None, expected=None):
    """Whether `photo` (a PIL image) may judge the panel, through `rig`: with the page's
    `account` of the frame (the photograph's sidecar), the run's `sharpest` photograph so
    far (`metrics["sharpness"]` of one known to be in focus), and the host's render of
    what the panel should show, `expected` (an array of the panel's size), when there is one."""
    L = dict(LIMITS, **(limits or {}))
    reasons, warnings, metrics = [], [], {}
    said, said_well = frame_verdict(account, L)
    reasons += said
    warnings += said_well
    reasons += camera_apart(rig, account, L)
    age = None
    if account and account.get("frame_age_ms") is not None:
        age = account["frame_age_ms"] / 1000.0
    ok, why, numbers, _ = pr.readiness(photo, rig=rig, age=age)
    reasons += why
    warnings += numbers.get("warnings", [])
    if expected is not None and exposure(pr.gray(np.asarray(expected)))["p95"] < pr.LIT:
        # A black card shows no step from panel to bezel, wherever the camera stands: the rig's
        # edges are not what refuses it.
        reasons = [r for r in reasons if "no step from panel to bezel" not in r]
    metrics.update({k: v for k, v in numbers.items() if k != "warnings"})
    rgb, mask = rig.rectify(np.asarray(photo))
    ex = exposure(pr.gray(rgb), mask)
    metrics.update(hi=ex["hi"], lo=ex["lo"], contrast=ex["contrast"])
    hi_max = L["hi_max"]
    if expected is not None:
        want = exposure(pr.gray(np.asarray(expected)))
        hi_max = max(hi_max, want["hi"] + L["hi_over"])
        metrics["expected_hi"] = want["hi"]
    if ex["hi"] > hi_max:
        reasons.append("overexposed: %.0f%% of the panel is at 250 or more" % (100 * ex["hi"]))
    if expected is not None:
        # The host's render says which of the panel's pixels were drawn in a grey darker than white:
        # read at 250 or more, the photograph has lost them to the light.
        want = pr.gray(np.asarray(expected))
        mid = (want >= 60) & (want < 200) & mask
        blown = float(((pr.gray(rgb) >= 250) & mid).sum() / max(1, mid.sum())) if mid.any() else 0.0
        metrics["blown"] = round(blown, 4)
        if blown > L["blown_max"]:
            reasons.append("overexposed: %.0f%% of what was drawn in greys darker than white reads 250 or more" % (100 * blown))
    if ex["lo"] > L["dark_max"]:
        dark = "the panel is dark: %.0f%% of it at 5 or less" % (100 * ex["lo"])
        if expected is not None and exposure(pr.gray(np.asarray(expected)))["lo"] < L["dark_max"]:
            reasons.append("underexposed, " + dark)
        else:
            warnings.append(dark)
    if ex["contrast"] >= L["contrast_min"] and metrics.get("sharpness") is not None:
        least = L["sharpness_min"]
        if sharpest:  # among photographs of one run: half of its sharpest, and a card of little detail is not held to forty
            least = max(min(least, 2 * L["sharpness_share"] * sharpest), L["sharpness_share"] * sharpest)
        # A card of large flat areas is soft by content, not by camera: with the host's render the
        # question is what share of its detail, seen through a soft lens, the photograph kept.
        share = None
        if expected is not None:
            seen = pr.gray(cv2.GaussianBlur(np.asarray(expected), (0, 0), 0.8))
            share = metrics["sharpness"] / max(1.0, sharpness(seen))
            metrics["sharpness_share"] = round(share, 4)
        if metrics["sharpness"] < least and (share is None or share < L["sharp_share_min"]):
            reasons.append("soft: the panel's sharpness is %s, and %s is the least this run judges by" % (metrics["sharpness"], round(least, 1)))
    else:
        warnings.append("the panel shows one level (contrast %s): sharpness says nothing of it" % ex["contrast"])
    metrics["cover"] = cover(rgb, mask, L["cover_cell"], L["cover_std"])
    if metrics["cover"] > L["cover_max"]:
        warnings.append("%.0f%% of the panel is one flat mid-tone: something may stand in front of it" % (100 * metrics["cover"]))
    return {"valid": not reasons, "reasons": reasons, "warnings": sorted(set(warnings)), "metrics": metrics}
