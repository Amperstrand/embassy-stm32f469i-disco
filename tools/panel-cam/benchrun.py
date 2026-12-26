#!/usr/bin/env python3
"""benchrun — a firmware that holds cards, photographed at each hold; and the camera's account kept with every photograph.

Runs where the board and the phone are (the bench host), with Python's own modules only:
the analysis that needs OpenCV is `opticalhil.py`, on any host. Every photograph is
written with a sidecar of the same name (`.json`) saying what it is: the run, the firmware
image's hash, the card's name and its order, when the host asked, and what the camera's page
said of the frame — how old it was when photographed, whether the camera had delivered a
new frame since the photograph before, and the camera's settings as the browser reports
them. The same lines are appended to `manifest.jsonl` in the output directory.

    python3 benchrun.py follow  --out DIR --tag NAME --elf FILE [--until CARD] [--settle 6]
    python3 benchrun.py burst   --out DIR --tag NAME --n 30 [--interval 1]      # one screen, again and again
    python3 benchrun.py expose  --out DIR --tag NAME --ev 0,-0.5,-1 [--zoom 1]  # the same screen at each setting
    python3 benchrun.py last    [--port 8765]                                  # the camera's account of the last frame

`follow` flashes the ELF with probe-rs and reads its RTT: a line `HOLD <card>` names the
card the firmware holds, and `settle` seconds in (the firmware holds a card twelve) each of
`shots` photographs is taken `interval` seconds apart; a card named in `--many` gets its
series from 0.1 s in, an event being shorter than a card. Every line of the firmware is kept
with the host's clock before it, and `holds.json` says when each `HOLD` line was seen — seen
late by up to a series, as the host reads the log between series. The place must be held by the caller:
this flashes the board. `--firmware` is kept with every photograph as it is given, for
example `commit=0192…;elf=defect_cards;sha256=9aea…`.
"""
import argparse
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

PROBE = "0483:374b:066FFF505567494867224125"
CHIP = "STM32F469NIHx"
HOLD = re.compile(r"HOLD (\S+)")


def utc():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def ask(port, path, query=None, data=b"", timeout=20):
    """One request answered with its status, body and the server's `X-` headers (lower-cased, `_`)."""
    url = "http://127.0.0.1:%d/%s" % (port, path)
    if query:
        url += "?" + urllib.parse.urlencode(query)
    req = urllib.request.Request(url, data=data, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            status, body, head = r.status, r.read(), r.headers
    except urllib.error.HTTPError as e:
        status, body, head = e.code, e.read(), e.headers
    x = {k[2:].lower().replace("-", "_"): v for k, v in head.items() if k.lower().startswith("x-")}
    return status, body, x


def get(port, path, timeout=10):
    with urllib.request.urlopen("http://127.0.0.1:%d/%s" % (port, path), timeout=timeout) as r:
        return json.loads(r.read().decode())


def grab(port, out, name, tag, zoom=None, ev=None, exp=None, iso=None, fresh=None, retries=3, kind="video"):
    """One photograph into `out/name.jpg` with its account in `out/name.json`; the account
    is returned (with `error` instead when no photograph came). A frame the camera had
    not refreshed is asked for again, `retries` times, before it is kept with its account."""
    query = {"kind": kind}
    for k, v in (("zoom", zoom), ("ev", ev), ("exp", exp), ("iso", iso)):
        if v is not None:
            query[k] = v
    asked = utc()
    for _attempt in range(retries + 1):
        q = dict(query, fresh=fresh) if fresh is not None else query
        status, body, head = ask(port, "grab", q)
        try:
            account = get(port, "last.json")
        except (OSError, ValueError):
            account = {}
        if status == 200:
            break
        time.sleep(0.5)
    path = os.path.join(out, name + ".jpg")
    rec = {"file": os.path.basename(path), "tag": tag, "card": name, "asked_at": asked}
    rec.update({k: account.get(k) for k in ("want", "kind", "media_time", "presented_frames", "frame_age_ms", "same_frame_as_last", "received_at", "host_wait_s")})
    rec["asked_for"] = {k: v for k, v in (("zoom", zoom), ("ev", ev), ("exp", exp), ("iso", iso)) if v is not None}
    try:
        rec["settings"] = json.loads(head.get("settings", "null"))
    except ValueError:
        rec["settings"] = None
    if status != 200:
        rec["error"] = {"status": status, "body": body[:200].decode(errors="replace"), "attempts": _attempt + 1}
        return rec
    with open(path, "wb") as f:
        f.write(body)
    rec.update(bytes=len(body), sha256=hashlib.sha256(body).hexdigest())
    with open(os.path.join(out, name + ".json"), "w") as f:
        json.dump(rec, f, indent=1)
    with open(os.path.join(out, "manifest.jsonl"), "a") as f:
        f.write(json.dumps(rec) + "\n")
    return rec


STEADY_S = 40  # how long to wait for the camera's colour to stand still after a change


def settle(port, out, tag, zoom, ev, exp, iso, seconds, log):
    """Sets the camera and lets its exposure settle: photographs a moment after a change
    are still at the old one (2026-12-21). One photograph is taken and kept, `settle.jpg`:
    what the camera reported once it had."""
    query = {}
    for k, v in (("zoom", zoom), ("ev", ev), ("exp", exp), ("iso", iso)):
        if v is not None:
            query[k] = v
    if query:
        ask(port, "control", query)
    time.sleep(seconds)
    r = grab(port, out, "settle", tag, zoom, ev, exp, iso, None)
    # The camera's automatic white balance keeps moving for a minute and more after a change of
    # zoom, and its settings do not say so (2026-12-26): wait until the picture's mean colour
    # stands still, two frames two seconds apart, for at most STEADY_S.
    before, waited = (r.get("settings") or {}).get("mc"), 0.0
    while before and waited < STEADY_S:
        time.sleep(2)
        waited += 2
        r = grab(port, out, "settle", tag, zoom, ev, exp, iso, None)
        now = (r.get("settings") or {}).get("mc")
        if now and max(abs(a - b) for a, b in zip(before, now, strict=True)) <= 1:
            before = now  # the later of the two: the picture as it stands
            break
        before = now
    steady = "mean colour %s, steady" % before if before else "no mean colour from the page"
    if before and waited >= STEADY_S:
        steady = "mean colour still moving after %d s: %s" % (STEADY_S, before)
    log("camera %s: settings %s; %s%s" % (query or "as it was", json.dumps(r.get("settings")), steady, " after %d s more" % waited if waited else ""))


def say(msg):
    print("%s %s" % (time.strftime("%H:%M:%S"), msg), flush=True)


def cmd_follow(a):
    d = os.path.join(a.out, a.tag)
    os.makedirs(d, exist_ok=True)
    rtt = os.path.join(d, "rtt.log")
    image = hashlib.sha256(open(a.elf, "rb").read()).hexdigest()
    say("== %s at %s: %s sha256 %s %s" % (a.tag, utc(), os.path.basename(a.elf), image, a.firmware or ""))
    env = dict(os.environ, PATH=os.path.expanduser("~/.cargo/bin") + ":" + os.environ.get("PATH", ""))
    log = open(rtt, "wb")
    proc = subprocess.Popen(["probe-rs", "run", "--probe", a.probe, "--chip", a.chip, "--protocol", "Swd", a.elf], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)

    def keep():
        # Each line of the firmware as the host reads it, with the host's clock in ms before it:
        # a photograph is placed against what the firmware did to within the reader's latency
        # (2026-12-26: the reads of #15 take six seconds, and photographs eight seconds in
        # missed them).
        for line in proc.stdout:
            log.write(b"%d " % int(time.time() * 1000) + line)
            log.flush()

    reader = threading.Thread(target=keep, daemon=True)
    reader.start()
    settle(a.port, d, a.tag, a.zoom, a.ev, a.exp, a.iso, a.settle_camera, say)
    seen, end = 0, time.time() + a.max
    held = []  # each HOLD line as the host saw it: its name and the host's clock, that a photograph may be placed against what the firmware did
    # Six seconds into a hold is right for a card and wrong for an event: the reads of #15 take six
    # seconds, and photographs eight seconds in missed them (2026-12-26). A series photographs
    # its hold from its first moment unless told otherwise.
    into = a.settle if a.settle is not None else (0.1 if a.many else 6.0)
    if a.settle is None and a.many:
        say("photographs of a series are taken %.1f s into their hold" % into)
    try:
        while time.time() < end:
            with open(rtt, "rb") as f:
                holds = HOLD.findall(f.read().decode(errors="replace"))
            while seen < len(holds):
                name = holds[seen]
                seen += 1
                held.append(dict(index=seen, name=name, seen_at=time.time()))
                say("%02d HOLD %s seen" % (seen, name))
                time.sleep(into)
                if a.skip and name in a.skip:
                    say("%02d %s: skipped" % (seen, name))
                    continue
                many = dict((c.split("=")[0], int(c.split("=")[1])) for c in a.many)  # noqa: C420
                count = many.get(name, a.shots)
                for k in range(count):
                    shot = "%02d-%s" % (seen, name) + ("-k%d" % (k + 1) if count > 1 else "")
                    r = grab(a.port, d, shot, a.tag, a.zoom, a.ev, a.exp, a.iso, a.fresh)
                    if "error" in r:
                        say("%02d %s: no photograph: %s" % (seen, name, r["error"]))
                    else:
                        s = r.get("settings") or {}
                        say("%02d %s: %d bytes, frame %s ms old, same frame as last: %s, zoom %s ev %s exp %s iso %s" % (
                            seen, name, r["bytes"], r.get("frame_age_ms"), r.get("same_frame_as_last"), s.get("zoom"), s.get("ec"), s.get("et"), s.get("iso")))
                    if k + 1 < count:
                        time.sleep(a.interval)
                if a.until and name == a.until:
                    raise StopIteration
            if proc.poll() is not None:
                say("probe-rs left with %s" % proc.returncode)
                break
            time.sleep(0.1)
    except StopIteration:
        pass
    finally:
        if proc.poll() is None:
            proc.send_signal(signal.SIGINT)
            try:
                proc.wait(5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        reader.join(5)
        log.close()
        with open(os.path.join(d, "holds.json"), "w") as f:
            json.dump(held, f, indent=1)
    n = len([f for f in os.listdir(d) if f.endswith(".jpg")])
    say("== %s done at %s: %d photographs, %d HOLD lines in %s" % (a.tag, utc(), n, seen, rtt))
    return 0 if n else 1


def cmd_burst(a):
    d = os.path.join(a.out, a.tag)
    os.makedirs(d, exist_ok=True)
    settle(a.port, d, a.tag, a.zoom, a.ev, a.exp, a.iso, a.settle_camera, say)
    for i in range(a.n):
        shot = "%03d-%s" % (i + 1, a.tag)
        r = grab(a.port, d, shot, a.tag, a.zoom, a.ev, a.exp, a.iso, a.fresh, kind=a.kind)
        say(shot + (": " + r["error"]["body"] if "error" in r else ": %d bytes, frame %s ms old, same as last: %s" % (r["bytes"], r.get("frame_age_ms"), r.get("same_frame_as_last"))))
        if i + 1 < a.n:
            time.sleep(a.interval)
    return 0


def cmd_expose(a):
    d = os.path.join(a.out, a.tag)
    os.makedirs(d, exist_ok=True)
    for ev in a.ev:
        # The camera settles after a change before the first photograph: taken at once, it is
        # still at the old exposure (2026-12-26).
        ask(a.port, "control", dict({k: v for k, v in (("zoom", a.zoom), ("exp", a.exp), ("iso", a.iso)) if v is not None}, ev=ev))
        time.sleep(a.settle)
        for k in range(a.shots):
            r = grab(a.port, d, "ev%+03.1f-%d" % (ev, k + 1), a.tag, a.zoom, ev, a.exp, a.iso, a.fresh)
            s = r.get("settings") or {}
            say("ev %+.1f: " % (ev,) + ("no photograph: " + r["error"]["body"] if "error" in r else "%d bytes; the camera says ec %s, exposure time %s, iso %s" % (r["bytes"], s.get("ec"), s.get("et"), s.get("iso"))))
            time.sleep(0.5)
    return 0


def cmd_last(a):
    print(json.dumps(get(a.port, "last.json"), indent=1))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="what", required=True)

    def camera(s, settle_default=6.0, one_ev=True):
        s.add_argument("--port", type=int, default=8765)
        s.add_argument("--zoom", type=float, help="the camera's zoom, as its page sets it")
        if one_ev:
            s.add_argument("--ev", type=float, help="exposure compensation in stops")
        s.add_argument("--exp", help="a fixed exposure time in the camera's units, or auto")
        s.add_argument("--iso", help="a fixed ISO, or auto")
        s.add_argument("--fresh", type=float, default=500.0, help="refuse a frame older than this, ms, and ask again (0: keep whatever comes)")
        s.add_argument("--settle-camera", type=float, default=settle_default, help="seconds after the camera is set before the first photograph")
        s.add_argument("--kind", choices=("video", "still"), default="video", help="a frame of the preview, or the camera's own photograph")
        s.add_argument("--out", required=True)

    f = sub.add_parser("follow", help="flash an ELF and photograph each `HOLD <card>`")
    camera(f)
    f.add_argument("--tag", required=True)
    f.add_argument("--elf", required=True)
    f.add_argument("--probe", default=PROBE)
    f.add_argument("--chip", default=CHIP)
    f.add_argument("--firmware", help="kept with every photograph: the commit, the ELF's name, its hash")
    f.add_argument("--settle", type=float, default=None, help="seconds into a hold before the photograph: 6 unless given (the firmware holds twelve); 0.1 with --many, which photographs an event from its first moment")
    f.add_argument("--shots", type=int, default=1, help="photographs of each hold")
    f.add_argument("--interval", type=float, default=1.0, help="seconds between them")
    f.add_argument("--until", help="stop after this card")
    f.add_argument("--skip", nargs="*", help="cards not to photograph")
    f.add_argument("--many", nargs="*", default=[], metavar="CARD=N", help="N photographs of one card, `interval` apart (a card torn as it is drawn: one photograph may miss it)")
    f.add_argument("--max", type=float, default=900.0, help="seconds to follow for, at most")

    b = sub.add_parser("burst", help="photographs of one unchanged screen")
    camera(b, 3.0)
    b.add_argument("--tag", required=True)
    b.add_argument("--n", type=int, default=30)
    b.add_argument("--interval", type=float, default=1.0)

    e = sub.add_parser("expose", help="the same screen at each exposure compensation")
    camera(e, 2.0, one_ev=False)
    e.add_argument("--tag", required=True)
    e.add_argument("--ev", type=float, nargs="+", default=[0.0, -0.5, -1.0, -1.5, -2.0])
    e.add_argument("--shots", type=int, default=2)
    e.add_argument("--settle", type=float, default=2.5, help="seconds after a change before the photograph")

    last = sub.add_parser("last", help="the camera's account of the last frame")
    last.add_argument("--port", type=int, default=8765)
    a = ap.parse_args(argv)
    return {"follow": cmd_follow, "burst": cmd_burst, "expose": cmd_expose, "last": cmd_last}[a.what](a)


if __name__ == "__main__":
    sys.exit(main())
