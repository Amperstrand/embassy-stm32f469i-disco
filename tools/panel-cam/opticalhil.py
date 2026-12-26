#!/usr/bin/env python3
"""opticalhil — the optical HIL bench from one command: is the camera fit, what does the panel
show, and is it what it should.

Built on the camera tools of this repository (`panelrig.py`, `panelaudit.py`,
`capcheck.py`, `benchrun.py`): nothing here schedules, locks or keeps evidence — labgrid
and amperstrand-ops do; a run is a directory of photographs with their sidecars.

    opticalhil.py doctor     [--port 8765] [--rig RIG.json] [--photo FIT.jpg] [--account FIT.json]
    opticalhil.py calibrate  --photo CAL.jpg --account CAL.json --panel 800x480 [--run N] --out RIG.json
    opticalhil.py check      --run DIR --rig RIG.json [--out DIR/validity.json]      every photograph's fitness
    opticalhil.py expose     --run DIR --tag TAG --rig RIG.json [--out JSON]        the panel at each exposure
    opticalhil.py repeat     --run DIR --tag TAG --rig RIG.json [--out JSON]         one screen, photographed again and again
    opticalhil.py compare    --rig RIG.json --golden G --photo P [--diff DIR]        two pictures of one panel
    opticalhil.py three      --rig RIG.json --render A --framebuffer B --photo C --out DIR
    opticalhil.py defects    --run DIR --rig RIG.json --out DIR [--renders DIR] [--noise REPEAT.json]
    opticalhil.py report     --run DIR [--out DIR]

Every answer is one JSON object on standard output (`report` writes Markdown beside it);
0 when what was asked holds, 1 when it does not, 2 when nothing could be said.
"""
import argparse
import glob
import hashlib
import json
import os
import re
import sys
import urllib.request

import cv2
import numpy as np
from PIL import Image
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import capcheck  # noqa: E402
import panelaudit as pa  # noqa: E402
import panelrig as pr  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))
RENDERS = os.path.join(ROOT, "hil-screens", "target", "screens")


def say(obj, code=0):
    print(json.dumps(obj, default=_plain))
    return code


def _plain(v):
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating,)):
        return float(v)
    if isinstance(v, np.ndarray):
        return v.tolist()
    if isinstance(v, Image.Image):
        return None
    raise TypeError(type(v).__name__)


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def sidecar(photo):
    """The account kept beside a photograph by `benchrun.py`, or None."""
    path = os.path.splitext(photo)[0] + ".json"
    if not os.path.exists(path):
        return None
    with open(path) as f:
        return json.load(f)


def account_of(sc):
    """The part of a sidecar that speaks for the frame: what `capcheck` reads."""
    if not sc:
        return None
    return {k: sc.get(k) for k in ("frame_age_ms", "same_frame_as_last", "host_wait_s", "settings", "sha256")}


def photos_in(d, pattern="*.jpg"):
    return sorted(glob.glob(os.path.join(d, pattern)))


def card_of(photo):
    """A photograph's card: `NN-<card>[-kM]` -> `<card>`."""
    name = os.path.splitext(os.path.basename(photo))[0]
    name = re.sub(r"^\d+-", "", name)
    return re.sub(r"-k\d+$", "", name)


def load_render(path):
    """The host's picture of the panel (a PPM of `hil-screens`' `render`, or a PNG): RGB, the panel's size."""
    with Image.open(path) as im:
        return np.asarray(im.convert("RGB"))


def save_rig(rig, path, camera=None):
    rig.save(path)
    if camera:
        with open(path) as f:
            d = json.load(f)
        d["camera"] = camera
        with open(path, "w") as f:
            json.dump(d, f, indent=1)
    return pr.Rig.load(path)


def rigs(path):
    """A rig file two ways: as `panelrig` has it (`r`: rectifying, readiness) and as
    `panelaudit` takes it (`a`: comparing) — the same thing when the rig is of the first kind."""
    a = pa.load(path)
    r = a.rig if hasattr(a, "rig") else a
    with open(path) as f:
        r.camera = json.load(f).get("camera")  # what the camera stood at, when `calibrate` wrote it
    return r, a


def settings_camera(settings):
    """What of the camera's settings a rig is tied to: its zoom and its exposure compensation."""
    s = settings or {}
    return {k: s.get(k) for k in ("zoom", "ec", "w", "h")}


# --- doctor


def doctor(args):
    out, ok = {"host": os.uname().nodename}, True
    account = None
    if args.port:
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/last.json" % args.port, timeout=5) as r:
                account = json.loads(r.read().decode())
            with urllib.request.urlopen("http://127.0.0.1:%d/cmd" % args.port, timeout=5) as r:
                cmd = json.loads(r.read().decode())
            out["camera"] = {"page": "answering", "frames_taken": account.get("want"), "set": {k: cmd.get(k) for k in ("zoom", "ev", "exp", "iso")}}
            if account.get("want"):
                reasons, warnings = capcheck.frame_verdict(account, args.limits)
                out["camera"].update(age_s=account.get("age_s"), frame_age_ms=account.get("frame_age_ms"), reasons=reasons, warnings=warnings)
                ok = ok and not reasons
            else:
                out["camera"]["why"] = "no frame taken yet"
        except OSError as e:
            out["camera"] = {"page": "not answering", "why": str(e)[:120]}
            ok = False
    rig = None
    if args.rig:
        try:
            rig, _ = rigs(args.rig)
            out["rig"] = {"panel": list(rig.panel), "error_px": round(rig.error, 3), "solved_at": rig.at}
            with open(args.rig) as f:
                out["rig"]["camera"] = json.load(f).get("camera")
        except Exception as e:  # noqa: BLE001
            out["rig"] = {"why": "%s: %s" % (type(e).__name__, str(e)[:120])}
            ok = False
    if args.photo:
        photo = Image.open(args.photo).convert("RGB")
        sc = sidecar(args.photo)
        if args.account:
            with open(args.account) as f:
                sc = json.load(f)
        if rig is None:
            out["photo"] = {"why": "no rig: --rig, to judge a photograph"}
            ok = False
        else:
            v = capcheck.check(photo, rig, account_of(sc))
            out["photo"] = {"file": os.path.basename(args.photo), "sha256": sha256(args.photo), "valid": v["valid"], "reasons": v["reasons"], "warnings": v["warnings"], "metrics": v["metrics"]}
            ok = ok and v["valid"]
    out["ok"] = ok
    return say(out, 0 if ok else 1)


# --- calibrate


def cmd_calibrate(args):
    photo = Image.open(args.photo).convert("RGB")
    w, h = (int(v) for v in args.panel.lower().split("x"))
    sc = sidecar(args.photo)
    if args.account:
        with open(args.account) as f:
            sc = json.load(f)
    account = account_of(sc)
    age = account["frame_age_ms"] / 1000.0 if account and account.get("frame_age_ms") is not None else args.age
    reasons, warnings = capcheck.frame_verdict(account, args.limits)
    ok, why, numbers, rig = pr.readiness(photo, rig=None, age=age, run=args.run, panel=(w, h))
    reasons += why
    warnings += numbers.get("warnings", [])
    out = {"photo": os.path.basename(args.photo), "ok": ok and not reasons, "reasons": reasons, "warnings": warnings,
           "numbers": {k: v for k, v in numbers.items() if k != "warnings"}}
    if rig is not None and args.out:
        camera = settings_camera((account or {}).get("settings"))
        rig.camera = camera
        saved = save_rig(rig, args.out, camera)
        out["rig"] = {"file": args.out, "panel": list(saved.panel), "error_px": round(saved.error, 3), "corner_error_px": round(saved.corner_error, 2), "camera": camera}
        out["ok"] = out["ok"]
    return say(out, 0 if out["ok"] else 1)


# --- check: every photograph of a run


def cmd_check(args):
    r, _ = rigs(args.rig)
    paths = photos_in(args.run, args.pattern)
    # the run's sharpest photograph sets the bar for softness, so every photograph is judged by it: two passes
    sharp = []
    for path in paths:
        v = capcheck.check(Image.open(path).convert("RGB"), r, account_of(sidecar(path)), args.limits)
        sharp.append(v["metrics"].get("sharpness") or 0.0)
    sharpest = max(sharp) if sharp else None
    rows = []
    for path in paths:
        photo = Image.open(path).convert("RGB")
        v = capcheck.check(photo, r, account_of(sidecar(path)), args.limits, sharpest)
        rows.append(dict(file=os.path.basename(path), card=card_of(path), valid=v["valid"], reasons=v["reasons"], warnings=v["warnings"],
                         sharpness=v["metrics"].get("sharpness"), hi=v["metrics"].get("hi"), lo=v["metrics"].get("lo"), frame_age_ms=(sidecar(path) or {}).get("frame_age_ms")))
    bad = [r["file"] for r in rows if not r["valid"]]
    out = {"run": args.run, "rig": os.path.basename(args.rig), "photographs": len(rows), "valid": len(rows) - len(bad), "refused": bad, "rows": rows if args.all else None}
    if args.out:
        with open(args.out, "w") as f:
            json.dump(out, f, indent=1)
    if not args.all:
        out["rows"] = None
    return say(out, 0 if not bad else 1)


# --- expose: the panel at each exposure compensation


def panel_stats(rig, path):
    photo = Image.open(path).convert("RGB")
    rgb, mask = rig.rectify(np.asarray(photo))
    lum = pr.gray(rgb)
    ex = capcheck.exposure(lum, mask)
    return {"mean": round(float(lum[mask].mean()), 2), "hi": ex["hi"], "lo": ex["lo"], "contrast": ex["contrast"], "sharpness": capcheck.sharpness(lum, mask)}


def cmd_expose(args):
    r, rig = rigs(args.rig)
    d = os.path.join(args.run, args.tag) if args.tag else args.run
    groups = {}
    for path in photos_in(d, "ev*.jpg"):
        m = re.match(r"ev([+-]\d+\.\d+)-", os.path.basename(path))
        if not m:
            continue
        sc = sidecar(path) or {}
        groups.setdefault(float(m.group(1)), []).append(dict(file=os.path.basename(path), said=(sc.get("settings") or {}).get("ec"), **panel_stats(r, path)))
    table = []
    for ev in sorted(groups, reverse=True):
        rows = groups[ev]
        table.append({"ev": ev, "camera_said": sorted({r["said"] for r in rows}), "n": len(rows), "mean": round(float(np.mean([r["mean"] for r in rows])), 2),
                      "mean_spread": round(float(np.std([r["mean"] for r in rows])), 2), "hi": round(float(np.mean([r["hi"] for r in rows])), 4),
                      "lo": round(float(np.mean([r["lo"] for r in rows])), 4), "contrast": round(float(np.mean([r["contrast"] for r in rows])), 1),
                      "sharpness": round(float(np.mean([r["sharpness"] for r in rows])), 1)})
    # Does the compensation do what it says? Between two settings a stop apart, the panel's mean
    # luminance halves; a half stop is the square root of two.
    steps = []
    for a, b in zip(table, table[1:], strict=False):
        stop = a["ev"] - b["ev"]
        if stop > 0 and b["mean"] > 0:
            steps.append({"from": a["ev"], "to": b["ev"], "stops": round(stop, 2), "ratio": round(a["mean"] / b["mean"], 3), "expected": round(2.0 ** stop, 3)})
    base = min(table, key=lambda t: t["ev"]) if table else None
    for t in table:
        t["verdict"] = "overexposed" if base and t["hi"] > base["hi"] + 0.005 else "unclipped"
    out = {"run": d, "rig": os.path.basename(args.rig), "table": table, "steps": steps,
           "takes_effect": bool(steps) and all(abs(s["ratio"] - s["expected"]) / s["expected"] < 0.35 for s in steps)}
    if args.out:
        with open(args.out, "w") as f:
            json.dump(out, f, indent=1)
    return say(out, 0)


# --- the measures a small defect is seen by, each on the panel as the rig rectifies it


def top_blue(rgb):
    """The panel's first three rows, columns 130 to 670: how much bluer than they are red or green."""
    m = rgb[0:3, 130:670].astype(np.float32).mean(axis=(0, 1))
    return float(m[2] - max(m[0], m[1]))


def _dip(lum, line, across, span, beside):
    """The least of three lines of the panel about `line` (a line the camera lays half a pixel over
    shows in either neighbour), as a share of the mean of the lines `beside` it either way."""
    def mean(y, x):
        return float(lum[y, span[0] : span[1]].mean()) if across == "row" else float(lum[span[0] : span[1], x].mean())

    at = min(mean(line + d, line + d) for d in (-1, 0, 1))
    around = np.mean([mean(line - beside, line - beside), mean(line + beside, line + beside)])
    return at / max(1.0, float(around))


def row_240(rgb):
    """The panel's middle row (240), columns 130 to 670, beside rows 237 and 243: 1 when it is drawn like them."""
    return _dip(pr.gray(rgb), 240, "row", (130, 670), 3)


def col_400(rgb):
    """The panel's middle column (400), rows 130 to 400, beside columns 397 and 403."""
    return _dip(pr.gray(rgb), 400, "col", (130, 400), 3)


def text_band(rgb, ref):
    """What differs from `ref` where the card's text is (x 150 to 650, y 428 to 442): the mean of the absolute differences, in levels."""
    return band_diff(rgb, ref, (150, 428, 650, 442))


MEASURES = {"top_blue": top_blue, "row_240": row_240, "col_400": col_400}


def measured(rgb, ref):
    out = {k: float(f(rgb)) for k, f in MEASURES.items()}
    out["text_band"] = float(text_band(rgb, ref))
    return out


# --- repeat: one unchanged screen, photographed again and again


def cmd_repeat(args):
    r, rig = rigs(args.rig)
    d = os.path.join(args.run, args.tag) if args.tag else args.run
    paths = [p for p in photos_in(d, args.pattern) if p.lower().endswith(".jpg")]
    if len(paths) < 2:
        return say({"error": "fewer than two photographs in %s" % d}, 2)
    first = Image.open(paths[0]).convert("RGB")
    verdicts, shifts, scales, drift, sharp, frames, rows = {}, [], [], [], [], [], []
    ref, _ = r.rectify(np.asarray(first))
    # The card changes its run marker with its run, and nothing else: the reference's marker is put
    # in every photograph's place, that another run is not "different".
    x0, y0 = (int(v) for v in pr.run_position(r.panel))
    half = pr.SIDE // 2 + pr.CELL
    box = (slice(max(0, y0 - half), min(ref.shape[0], y0 + half)), slice(max(0, x0 - half), min(ref.shape[1], x0 + half)))
    fit = 0
    for path in paths:
        photo = Image.open(path).convert("RGB")
        v = capcheck.check(photo, r, account_of(sidecar(path)), args.limits, max(sharp) if sharp else None)
        fit += v["valid"]
        sharp.append(v["metrics"].get("sharpness") or 0.0)
        panel, _ = r.rectify(np.asarray(photo))
        panel = panel.copy()
        panel[box] = ref[box]
        row = pa.compare(rig, ref, panel)
        verdicts[row["verdict"]] = verdicts.get(row["verdict"], 0) + 1
        if "shift" in row:
            shifts.append(row["shift"])
            scales.append(row["scale"])
        try:
            own = pr.calibrate(photo, tuple(r.panel))
            moved = round(float(np.abs(own.quad() - r.quad()).max()), 2)
        except pr.RigError:
            moved = None
        drift.append(moved)
        rows.append({"file": os.path.basename(path), "fit": v["valid"], "refused": v["reasons"], "verdict": row["verdict"], "why": row.get("why", ""), "shift": row.get("shift"), "camera_drift_px": moved, **measured(panel, ref)})
        frames.append(panel)
    lum = np.stack([pr.gray(f) for f in frames]).astype(np.float32)
    # What changes from photograph to photograph where nothing changed on the panel: the camera's
    # noise and its placement, panel pixel by panel pixel. Where what is drawn has an edge, a camera
    # a fraction of a pixel over puts the largest changes; `flat` leaves those out.
    noise = lum.std(axis=0)
    mask = np.ones(noise.shape, bool)
    mask[box] = False
    edge = ndimage.sobel(lum[0], axis=1) ** 2 + ndimage.sobel(lum[0], axis=0) ** 2 > 25.0
    flat = mask & ~ndimage.binary_dilation(edge, iterations=2)
    shifts = np.asarray(shifts, float).reshape(-1, 2)
    # each small-defect measure on every photograph against the first: its own noise
    floors = {}
    for k in rows[0]:
        if k in MEASURES or k == "text_band":
            v = np.array([x[k] for x in rows[1:] if x["fit"]], float)  # a refused photograph says nothing of the camera's noise
            floors[k] = {"mean": round(float(v.mean()), 4), "std": round(float(v.std()), 4), "max_abs_dev": round(float(np.abs(v - v.mean()).max()), 4)}
    floor = {k: round(3 * v["std"], 4) for k, v in floors.items()}
    kept = np.asarray([x["shift"] for x in rows[1:] if x["fit"] and x["shift"]], float).reshape(-1, 2)
    floor["shift_px"] = round(float(3 * kept.std(axis=0).max()), 3) if len(kept) > 1 else None
    out = {"run": d, "rig": os.path.basename(args.rig), "photographs": len(paths), "fit": fit,
           "verdicts_against_the_first": verdicts,
           "shift_px": {"std": [round(float(x), 3) for x in kept.std(axis=0)] if len(kept) > 1 else None, "max_abs": [round(float(x), 3) for x in np.abs(kept).max(axis=0)] if len(kept) else None},
           "scale_ppm": {"std": [round(float(x) * 1e6) for x in np.asarray(scales, float).std(axis=0)] if scales else None},
           "camera_drift_px": {"max": max((x for x in drift if x is not None), default=None), "unreadable": drift.count(None)},
           "sharpness": {"min": round(min(sharp), 1), "max": round(max(sharp), 1)},
           "pixel_noise_levels": {"all": [round(float(np.median(noise[mask])), 2), round(float(np.percentile(noise[mask], 95)), 2)],
                                  "flat": [round(float(np.median(noise[flat])), 2), round(float(np.percentile(noise[flat], 95)), 2)], "flat_share": round(float(flat.mean()), 3)},
           "measures_against_the_first": floors, "measure_floor_3sigma": floor}
    with open(os.path.join(d, "repeat%s.json" % (("-" + args.pattern.strip("*").replace("*", "")) if args.pattern != "*.jpg" else "")), "w") as f:
        json.dump(dict(out, rows=rows), f, indent=1, default=_plain)
    if args.out:
        with open(args.out, "w") as f:
            json.dump(out, f, indent=1)
    ok = fit == len(paths) and verdicts.get("different", 0) == 0 and verdicts.get("moved", 0) == 0
    return say(out, 0 if ok else 1)


# --- compare: two pictures of one panel (a photograph against a photograph or the host's render)


def cmd_compare(args):
    r, rig = rigs(args.rig)
    photo = Image.open(args.photo).convert("RGB")
    v = capcheck.check(photo, r, account_of(sidecar(args.photo)), args.limits)
    golden = load_render(args.golden) if not args.golden.lower().endswith(".jpg") else Image.open(args.golden).convert("RGB")
    row = pa.compare(rig, golden, photo, args.allow_shift, args.tolerance / 100.0, args.diff)
    out = dict(photo=os.path.basename(args.photo), golden=os.path.basename(args.golden), fit=v["valid"], reasons=v["reasons"], warnings=v["warnings"], row=row)
    return say(out, 0 if row["verdict"] in ("same", "undecided") else 1)


# --- three: the host's render, the firmware's framebuffer, and the photograph


def load_panel(path, turn=0, mirror=False):
    """A picture of the panel as the firmware lays it out: an image, or a raw dump
    (`--format rgb888|argb8888|rgb565 --size WxH`), turned to stand as the rig's panel does."""
    low = path.lower()
    if low.endswith((".png", ".ppm", ".jpg")):
        im = Image.open(path).convert("RGB")
    else:
        a = np.fromfile(path, dtype=np.uint8)
        if args_fmt[0] == "rgb888":
            a = a[: len(a) // 3 * 3].reshape(-1, 3)
        elif args_fmt[0] == "argb8888":
            a = a[: len(a) // 4 * 4].reshape(-1, 4)[:, 1:4]
        elif args_fmt[0] == "rgb565":
            a = a[: len(a) // 2 * 2].reshape(-1, 2).view("<u2")[:, 0]
            a = np.stack([(a >> 11) & 31, (a >> 5) & 63, a & 31], axis=1)
            a = (a.astype(np.float32) * np.array([255 / 31, 255 / 63, 255 / 31])).astype(np.uint8)
        else:
            raise SystemExit("no such framebuffer format: %s" % args_fmt[0])
        w, h = args_fmt[1]
        im = Image.fromarray(np.asarray(a).reshape(h, w, 3))
    if mirror:
        im = im.transpose(Image.FLIP_LEFT_RIGHT)
    for _ in range((turn // 90) % 4):
        im = im.transpose(Image.ROTATE_270)
    return np.asarray(im)


args_fmt = [None, None]


def cmd_three(args):
    r, rig = rigs(args.rig)
    panel = tuple(r.panel)
    args_fmt[0], args_fmt[1] = args.format, tuple(int(v) for v in args.size.lower().split("x")) if args.size else panel
    A = load_panel(args.render, args.turn_render, args.mirror_render)
    B = load_panel(args.framebuffer, args.turn_framebuffer, args.mirror_framebuffer)
    C = Image.open(args.photo).convert("RGB")
    os.makedirs(args.out, exist_ok=True)
    v = capcheck.check(C, r, account_of(sidecar(args.photo)), args.limits)
    # A against B: the framebuffer as the firmware laid it, against the render. Not aligned: what
    # the firmware draws either is the render, pixel for pixel, or is not.
    ab = None
    if A.shape == B.shape:
        d = np.abs(A.astype(np.int16) - B.astype(np.int16)).max(axis=2)
        ab = {"same_size": True, "mean_abs": round(float(np.abs(A.astype(np.int16) - B.astype(np.int16)).mean()), 3), "apart_over_8": round(float((d > 8).mean()), 5), "apart_over_32": round(float((d > 32).mean()), 5), "identical": bool((d == 0).all())}
    else:
        ab = {"same_size": False, "render": list(A.shape), "framebuffer": list(B.shape)}
    C_rect, mask = r.rectify(np.asarray(C))
    Image.fromarray(C_rect).save(os.path.join(args.out, "C-photograph.png"))
    Image.fromarray(A).save(os.path.join(args.out, "A-render.png"))
    Image.fromarray(B).save(os.path.join(args.out, "B-framebuffer.png"))
    ac = bc = None
    if A.shape == C_rect.shape:
        ac = pa.compare(rig, A, C)
        pa.compare(rig, A, C, diff=os.path.join(args.out, "AC-diff.png"))
    if B.shape == C_rect.shape:
        bc = pa.compare(rig, B, C)
        pa.compare(rig, B, C, diff=os.path.join(args.out, "BC-diff.png"))
    def agrees(r):
        return bool(r) and r["verdict"] in ("same", "undecided")
    ab_ok = ab.get("same_size") and (ab["identical"] or ab["apart_over_32"] <= args.framebuffer_apart / 100.0)
    if ab_ok and agrees(ac):
        cls, verdict = "none", "PASS"
    elif ab_ok and not agrees(ac):
        cls, verdict = "display_path", "FAIL" if v["valid"] else "INCONCLUSIVE"
    elif not ab_ok and agrees(bc):
        cls, verdict = "firmware_framebuffer", "FAIL"
    elif (not ab_ok) and agrees(ac) and not agrees(bc):
        cls, verdict = "framebuffer_readback", "FAIL"
    else:
        cls, verdict = "undetermined", "INCONCLUSIVE"
    out = {"render": os.path.basename(args.render), "framebuffer": os.path.basename(args.framebuffer), "photo": os.path.basename(args.photo),
           "photo_sha256": sha256(args.photo), "fit": v["valid"], "reasons": v["reasons"], "warnings": v["warnings"],
           "AB_framebuffer_vs_render": ab, "AC_render_vs_photo": ac, "BC_framebuffer_vs_photo": bc,
           "classification": cls, "verdict": verdict,
           "classes": {"none": "the three agree", "display_path": "the framebuffer is what was drawn and the photograph is not it: panel, its timing, or the camera",
                       "firmware_framebuffer": "the firmware's framebuffer differs from the expected render: a firmware rendering or layout fault, not a display fault",
                       "framebuffer_readback": "the photograph matches the render and not the framebuffer: the readback, not the panel",
                       "undetermined": "no two of the three agree"}}
    with open(os.path.join(args.out, "three.json"), "w") as f:
        json.dump(out, f, indent=1, default=_plain)
    with open(os.path.join(args.out, "report.md"), "w") as f:
        f.write("# Three-way comparison\n\n")
        f.write("| | picture | source |\n|---|---|---|\n| A | `A-render.png` | %s |\n| B | `B-framebuffer.png` | %s |\n| C | `C-photograph.png` | %s (rectified; fit: %s) |\n\n" % (out["render"], out["framebuffer"], out["photo"], v["valid"]))
        f.write("**Verdict: %s** — %s.\n\n" % (verdict, out["classes"][cls]))
        f.write("| pair | verdict | what was seen |\n|---|---|---|\n")
        for name, row in (("A–B framebuffer against render", ab), ("A–C photograph against render", ac), ("B–C photograph against framebuffer", bc)):
            f.write("| %s | %s | %s |\n" % (name, row.get("verdict", "n/a") if isinstance(row, dict) else "n/a", (row.get("why", "") if isinstance(row, dict) and "why" in row else json.dumps(row))[:200]))
        if v["reasons"]:
            f.write("\nThe photograph was refused: %s\n" % "; ".join(v["reasons"]))
    return say(out, 0 if verdict == "PASS" else 1)


# --- defects: what the camera bench saw of each defect, and what it did not


def band_diff(rgb, golden, rect):
    x0, y0, x1, y1 = rect
    return float(np.abs(rgb[y0:y1, x0:x1].astype(np.float32) - golden[y0:y1, x0:x1].astype(np.float32)).mean())


def line_measure(rgb, rect, channel=None):
    x0, y0, x1, y1 = rect
    block = rgb[y0:y1, x0:x1].astype(np.float32)
    return block.mean(axis=(0, 1))


def torn(rgb, guard=4):
    """How many rows of a photograph of two half-panels drawn over each other in place are split
    between dark and light. A whole frame has a straight line where the halves meet, one row or two;
    a torn one was caught part-way through the update and shows a staircase across the panel. The
    panel's edges are left out, and so are rows lit only in a corner (the bench's lamp, in the
    panel's black). The two levels are found from the picture itself, as in two_tone."""
    lum = pr.gray(rgb)[guard:-guard, 100:700].astype(np.float32)
    profile = lum.mean(axis=1)
    lo, hi = np.percentile(profile, [10, 90])
    for _ in range(12):
        dark, light = profile[profile < (lo + hi) / 2], profile[profile >= (lo + hi) / 2]
        if not len(dark) or not len(light):
            return 0
        lo, hi = dark.mean(), light.mean()
    share = (lum > (lo + hi) / 2).mean(axis=1)
    return int(((share > 0.1) & (share < 0.9)).sum())


TEAR_ROWS = 8  # rows split between dark and light that make a tear: a whole frame shows the line where the halves meet
CONTENT_REFUSALS = ("soft", "overexposed", "no step from panel to bezel", "the camera has zoomed in")  # what a card of little detail or a dark border explains


def two_tone(rgb):
    """Whether the panel's rows fall into two levels, dark and light, with few between: a picture of
    flat halves, soft by content and without a lit edge wherever the dark half meets the bezel. The
    two levels are found from the picture itself, for the bench's lamp lifts the panel's black."""
    profile = pr.gray(rgb)[:, 100:700].mean(axis=1)
    lo, hi = np.percentile(profile, [10, 90])
    for _ in range(12):
        dark, light = profile[profile < (lo + hi) / 2], profile[profile >= (lo + hi) / 2]
        if not len(dark) or not len(light):
            return False
        lo, hi = dark.mean(), light.mean()
    quarter = (hi - lo) / 4
    between = ((profile > lo + quarter) & (profile < hi - quarter)).mean()
    return bool(hi - lo > 60 and between <= 0.15 and min(len(dark), len(light)) >= 0.2 * len(profile))


def _coarse(lum, cells=6):
    """A picture of the panel as a camera could be held to it: cells of six panel pixels, softened,
    its slow changes of light taken out (the bench's lamp is not the host's), its levels set free."""
    small = cv2.resize(np.asarray(lum, np.float32), (lum.shape[1] // cells, lum.shape[0] // cells), interpolation=cv2.INTER_AREA)
    small = cv2.GaussianBlur(small, (0, 0), 0.8)
    small = small - cv2.blur(small, (9, 9))
    v = small - small.mean()
    return v / max(1e-6, float(np.sqrt((v ** 2).mean())))


AGREE = 0.8  # correlation of a photograph with its own render, coarse: sharp photographs come to 0.9, other pictures to 0.55 at most


def agrees(rgb, render, reach=1):
    """Whether a photograph shows the host's render: `agreement`, the correlation of the two coarse
    pictures over the panel's middle, the photograph allowed `reach` cells either way, and `same`.
    A flat render (a blank card) is shown when the photograph is as flat."""
    flat = capcheck.exposure(pr.gray(render))["contrast"]
    if flat < capcheck.LIMITS["contrast_min"]:
        return None, bool(capcheck.exposure(pr.gray(rgb))["contrast"] < capcheck.LIMITS["contrast_min"])
    a, b = _coarse(pr.gray(rgb)), _coarse(pr.gray(render))
    n = reach + 3
    core = b[n : b.shape[0] - n, n : b.shape[1] - n]
    vb = core - core.mean()
    vb /= max(1e-6, float(np.sqrt((vb ** 2).mean())))
    best = -2.0
    for dy in range(-reach, reach + 1):
        for dx in range(-reach, reach + 1):
            core = a[n + dy : a.shape[0] - n + dy, n + dx : a.shape[1] - n + dx]
            va = core - core.mean()
            va /= max(1e-6, float(np.sqrt((va ** 2).mean())))
            best = max(best, float((va * vb).mean()))
    return round(best, 3), bool(best >= AGREE)

# what refuses a photograph whatever it shows: the frame's age, the camera's settings, the panel's place
HARD_REFUSALS = ("frame age", "frame was", "the same frame twice", "track is", "readyState", "zoom is", "ev is", "asked", "no account", "outside the photograph", "took ")
QR_GOOD = "OPTICAL-HIL:defect-cards:qr-good:0123456789"
NOTHING_EXPECTED = ("good", "good2", "good3")  # the good card again: a finding here would be a false alarm


def cmd_defects(args):
    r, rig = rigs(args.rig)
    paths = photos_in(args.run)
    by_card, order = {}, []
    for p in paths:
        c = card_of(p)
        if c == "settle":  # taken before the firmware's first line, that the camera had settled
            continue
        if c not in by_card:
            order.append(c)
            by_card[c] = []
        by_card[c].append(p)
    if not order:
        return say({"error": "no photographs in %s" % args.run}, 2)

    def kind_of(card):
        return card.replace("defect-", "", 1)

    good = next((by_card[c][0] for c in order if kind_of(c) == "good"), paths[0])
    golden_img = Image.open(good).convert("RGB")
    golden, _ = r.rectify(np.asarray(golden_img))
    noise = {}
    if args.noise:
        with open(args.noise) as f:
            n = json.load(f)
        noise = n.get("measure_floor_3sigma") or {}
    rows, previous = [], None
    for card in order:
        kind = kind_of(card)
        want = None
        if args.renders:
            path = os.path.join(args.renders, "10-defect-%s.ppm" % kind)
            if os.path.exists(path):
                want = load_render(path)
        for p in by_card[card]:
            photo = Image.open(p).convert("RGB")
            v = capcheck.check(photo, r, account_of(sidecar(p)), args.limits, expected=want)
            rgb, _ = r.rectify(np.asarray(photo))
            row = pa.compare(rig, golden_img, photo)
            agreement, same = agrees(rgb, want) if want is not None and want.shape == rgb.shape else (None, None)
            drawn = {True: "same", False: "different", None: None}[same]
            # A photograph that is its own render's picture was taken well, whatever its edges or
            # its sharpness came to: those the card explains. What no card explains stays.
            hard = [x for x in v["reasons"] if any(k in x for k in HARD_REFUSALS)]
            content = [x for x in v["reasons"] if x not in hard]
            # The tearing card alone is judged without a render to match: its halves have no lit edge
            # to the bezel where the dark half meets it, and are soft by their own making.
            excused = all(any(k in x for k in CONTENT_REFUSALS) for x in content)
            fit = not hard and (v["valid"] or drawn == "same" or (excused and (kind == "tearing" or two_tone(rgb))))
            rec = {"card": card, "file": os.path.basename(p), "fit": fit, "refused": hard, "withdrawn": content if fit and not v["valid"] else [],
                   "audit": row["verdict"], "why": row.get("why", ""), "as_drawn": drawn, "agreement": agreement}
            m, g = measured(rgb, golden), measured(golden, golden)
            rec["measure"] = {k: round(x, 3) for k, x in m.items()}
            rec["measure"]["shift_px"] = row.get("shift")
            detected, finding = None, ""
            if kind.startswith("shift"):
                n = int(kind[5:])
                sx = (row.get("shift") or [None])[0]
                if sx is None or noise.get("shift_px") is None:
                    finding = "no shift measured" if sx is None else "no noise floor to judge it by"
                else:
                    fs = noise["shift_px"]
                    detected = bool(abs(sx) > fs and abs(abs(sx) - n) <= max(0.75, 0.5 * fs))
                    finding = "content %.2f px %s of the good card, drawn %d px; floor %.2f px" % (abs(sx), "right" if sx > 0 else "left", n, fs)
            elif kind == "blueline":
                d = m["top_blue"] - g["top_blue"]
                if "top_blue" in noise:
                    detected = bool(d > max(noise["top_blue"], 10.0))
                    finding = "the first three rows %.1f levels bluer than the good card's; floor %.1f" % (d, max(noise["top_blue"], 10.0))
                else:
                    finding = "no noise floor to judge it by"
            elif kind == "missingrc":
                drops = {"row 240": g["row_240"] - m["row_240"], "column 400": g["col_400"] - m["col_400"]}
                if "row_240" in noise and "col_400" in noise:
                    detected = bool(drops["row 240"] > max(noise["row_240"], 0.01) or drops["column 400"] > max(noise["col_400"], 0.01))
                    finding = "row 240 darker by %.1f%%, column 400 by %.1f%%; floors %.1f%% and %.1f%%" % (
                        100 * drops["row 240"], 100 * drops["column 400"], 100 * max(noise["row_240"], 0.01), 100 * max(noise["col_400"], 0.01))
                else:
                    finding = "no noise floor to judge it by"
            elif kind == "cliptext":
                if "text_band" in noise:
                    detected = bool(m["text_band"] > max(noise["text_band"], 3.0))
                    finding = "where the text is, %.1f levels from the good card; floor %.1f" % (m["text_band"], max(noise["text_band"], 3.0))
                else:
                    finding = "no noise floor to judge it by"
            elif kind == "stale":
                # announced as another card, and the panel is the one before, photograph to photograph:
                # a frame the firmware did not take
                before = previous and pa.compare(rig, Image.open(previous).convert("RGB"), photo)["verdict"] if previous else None
                detected = bool(before == "same")
                finding = "as the card before: %s" % before
            elif kind.startswith("qr"):
                import zxingcpp

                texts = [b.text for b in zxingcpp.read_barcodes(Image.fromarray(rgb))]
                detected = (texts == [QR_GOOD]) if kind == "qrgood" else (texts != [QR_GOOD])
                finding = "decodes %s" % (texts if texts else "nothing")
            elif kind == "tearing":
                rec["measure"]["rows_split"] = torn(rgb)
                detected = bool(rec["measure"]["rows_split"] >= TEAR_ROWS)
                finding = "%d rows split between dark and light" % rec["measure"]["rows_split"]
            else:
                detected = {"same": False, "undecided": None, "different": True}.get(row["verdict"], True)
                finding = "against the good card: %s%s" % (row["verdict"], "; " + row["why"] if row.get("why") else "")
            rec.update(detected=detected if fit else None, finding=finding if fit else finding + " (photograph refused)")
            rows.append(rec)
            previous = p
    # one line a card. Every photograph of a card must show a defect for it to be DETECTED, and
    # none for NOT DETECTED; photographs that disagree, or none that could be judged, leave it
    # INCONCLUSIVE. A card that tears is the exception: it tears some frames and spares others, so
    # one torn frame shows it.
    table = []
    for card in order:
        kind = kind_of(card)
        rs = [x for x in rows if x["card"] == card]
        found = [x["detected"] for x in rs if x["detected"] is not None]
        refused = [x["file"] for x in rs if not x["fit"]]
        should = kind not in NOTHING_EXPECTED
        if not found:
            verdict = "INCONCLUSIVE"
        elif kind == "tearing":
            verdict = "DETECTED" if True in found else "NOT DETECTED"
        elif all(found) == any(found):
            verdict = "DETECTED" if all(found) else "NOT DETECTED"
        else:
            verdict = "INCONCLUSIVE"
        finding = rs[0]["finding"]
        if kind == "tearing" and found:
            finding = "%d of %d photographs torn" % (found.count(True), len(found))
        if refused:
            finding += "; %d of %d photographs refused (%s)" % (len(refused), len(rs), rs[[x["file"] for x in rs].index(refused[0])]["finding"][-70:])
        table.append({"defect": kind, "n": len(rs), "fit": not refused, "refused": refused, "photographs_agree": len(set(found)) <= 1,
                      "audit": sorted({x["audit"] for x in rs}), "as_drawn": sorted({str(x["as_drawn"]) for x in rs}),
                      "agreement": sorted({x["agreement"] for x in rs if x["agreement"] is not None}),
                      "should_detect": should, "verdict": verdict, "as_expected": (None if verdict == "INCONCLUSIVE" else verdict == ("DETECTED" if should else "NOT DETECTED")),
                      "finding": finding, "measure": rs[0]["measure"]})
    out = {"run": args.run, "rig": os.path.basename(args.rig), "noise_floor": noise, "table": table, "rows": rows if args.all else None}
    if args.out:
        with open(args.out, "w") as f:
            json.dump(out, f, indent=1, default=_plain)
    out["rows"] = None
    return say(out, 0)


# --- report


def cmd_report(args):
    out = {"run": args.run, "parts": {}}
    for _name, pattern in (("validity", "validity.json"), ("expose", "expose*.json"), ("repeat", "repeat*.json"), ("defects", "defects*.json"), ("three", "three.json")):
        for path in sorted(glob.glob(os.path.join(args.run, "**", pattern), recursive=True)):
            with open(path) as f:
                out["parts"][os.path.relpath(path, args.run)] = json.load(f)
    lines = ["# Optical HIL run: `%s`" % os.path.basename(os.path.abspath(args.run)), ""]
    for rel, part in out["parts"].items():
        lines.append("## %s" % rel)
        lines.append("")
        if "table" in part and part["table"] and "defect" in part["table"][0]:
            lines.append("| defect | photographs | audit verdict | as drawn | fit | detected | measure |")
            lines.append("|---|---|---|---|---|---|---|")
            for t in part["table"]:
                lines.append("| %s | %d | %s | %s | %s | **%s** | %s |" % (t["defect"], t["n"], ", ".join(t["audit"]), ", ".join(t["as_drawn"]), t["fit"], t["verdict"], json.dumps(t["measure"])[:120] if t["measure"] else "—"))
        elif "table" in part:
            lines.append("| ev | camera says | mean | spread | clipped | contrast | sharpness | verdict |")
            lines.append("|---|---|---|---|---|---|---|---|")
            for t in part["table"]:
                lines.append("| %+.1f | %s | %.1f | %.2f | %.1f%% | %.0f | %.0f | %s |" % (t["ev"], t["camera_said"], t["mean"], t["mean_spread"], 100 * t["hi"], t["contrast"], t["sharpness"], t["verdict"]))
            if part.get("takes_effect") is not None:
                lines.append("")
                lines.append("Exposure compensation takes effect: **%s** (%s)" % ("yes" if part["takes_effect"] else "no", "; ".join("%+.1f→%+.1f: ×%.2f (expected ×%.2f)" % (s["from"], s["to"], s["ratio"], s["expected"]) for s in part["steps"])))
        elif "verdicts_against_the_first" in part:
            lines.append("%(photographs)d photographs, %(fit)d fit; against the first: %(verdicts_against_the_first)s; shift σ %(shift_px)s px; camera drift %(camera_drift_px)s px; pixel noise median %(pixel_noise_levels)s levels; a change of %(level_change_detected_3sigma)s levels is detected at 3σ." % part)
        elif "classification" in part:
            lines.append("**%s** (%s): %s" % (part["verdict"], part["classification"], part["classes"][part["classification"]]))
        elif "photographs" in part:
            lines.append("%d photographs, %d fit; refused: %s" % (part["photographs"], part["valid"], ", ".join(part["refused"]) or "none"))
        lines.append("")
    text = "\n".join(lines)
    if args.out:
        with open(args.out, "w") as f:
            f.write(text)
        with open(os.path.splitext(args.out)[0] + ".json", "w") as f:
            json.dump(out, f, indent=1)
    print(text)
    return 0


def limits_arg(ap):
    ap.add_argument("--limits", help="JSON: the limits of `capcheck.LIMITS`, those to change")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="what", required=True)

    def common(s, rig=False):
        limits_arg(s)
        if rig:
            s.add_argument("--rig", required=True)

    d = sub.add_parser("doctor", help="the camera, the rig, and a photograph")
    d.add_argument("--port", type=int, default=8765)
    d.add_argument("--rig")
    d.add_argument("--photo", help="a photograph to judge")
    d.add_argument("--account", help="its sidecar, when it is not beside it")
    common(d)
    c = sub.add_parser("calibrate", help="the rig from the calibration card, with the camera's settings")
    c.add_argument("--photo", required=True)
    c.add_argument("--account")
    c.add_argument("--panel", required=True)
    c.add_argument("--run", type=int)
    c.add_argument("--age", type=float)
    c.add_argument("--out", required=True)
    common(c)
    k = sub.add_parser("check", help="every photograph of a run: fit or refused")
    common(k, rig=True)
    k.add_argument("--run", required=True)
    k.add_argument("--pattern", default="*.jpg")
    k.add_argument("--out")
    k.add_argument("--all", action="store_true")
    e = sub.add_parser("expose", help="the panel at each exposure compensation")
    common(e, rig=True)
    e.add_argument("--run", required=True)
    e.add_argument("--tag")
    e.add_argument("--out")
    p = sub.add_parser("repeat", help="one unchanged screen, again and again")
    common(p, rig=True)
    p.add_argument("--run", required=True)
    p.add_argument("--tag")
    p.add_argument("--pattern", default="*.jpg", help="the photographs of one unchanged screen (a run's directory holds others)")
    p.add_argument("--out")
    m = sub.add_parser("compare", help="two pictures of one panel")
    common(m, rig=True)
    m.add_argument("--golden", required=True)
    m.add_argument("--photo", required=True)
    m.add_argument("--diff")
    m.add_argument("--allow-shift", type=float, default=pa.ALLOW)
    m.add_argument("--tolerance", type=float, default=100 * pa.TOLERANCE)
    t = sub.add_parser("three", help="render, framebuffer and photograph")
    common(t, rig=True)
    t.add_argument("--render", required=True)
    t.add_argument("--framebuffer", required=True)
    t.add_argument("--photo", required=True)
    t.add_argument("--out", required=True)
    t.add_argument("--format", choices=("rgb888", "argb8888", "rgb565"), default="rgb888")
    t.add_argument("--size", help="WxH of a raw framebuffer")
    t.add_argument("--turn-render", type=int, default=0)
    t.add_argument("--turn-framebuffer", type=int, default=0)
    t.add_argument("--mirror-render", action="store_true")
    t.add_argument("--mirror-framebuffer", action="store_true")
    t.add_argument("--framebuffer-apart", type=float, default=0.5, help="per cent of the framebuffer that may differ from the render (antialiasing, a font) and still be it")
    f = sub.add_parser("defects", help="what the camera saw of each defect")
    common(f, rig=True)
    f.add_argument("--run", required=True)
    f.add_argument("--out")
    f.add_argument("--renders", default=RENDERS)
    f.add_argument("--noise", help="repeat.json: the run's own noise, that a measure is judged by")
    f.add_argument("--all", action="store_true")
    r = sub.add_parser("report", help="one Markdown page of a run's answers")
    r.add_argument("--run", required=True)
    r.add_argument("--out")
    a = ap.parse_args(argv)
    if a.limits:
        with open(a.limits) as fh:
            a.limits = json.load(fh)
    else:
        a.limits = {}
    return {"doctor": doctor, "calibrate": cmd_calibrate, "check": cmd_check, "expose": cmd_expose, "repeat": cmd_repeat, "compare": cmd_compare,
            "three": cmd_three, "defects": cmd_defects, "report": cmd_report}[a.what](a)


if __name__ == "__main__":
    sys.exit(main())
