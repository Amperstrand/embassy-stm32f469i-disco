#!/usr/bin/env python3
"""panel-cam — the bench phone's camera, on the host's request.

The phone keeps this server's page open in its Chrome, reached through
`adb reverse`; the page polls `/cmd` and, when the host asks, takes a frame with
the rear camera and posts it. It can also record video of what it sees and
decode a QR code once per camera frame. Nothing is installed on the phone and
nothing on it is changed beyond one browser tab.

    python3 server.py --port 8765 --out DIR
    curl -s -X POST 'http://127.0.0.1:8765/grab?kind=video&torch=0' -o shot.jpg
    curl -s -X POST 'http://127.0.0.1:8765/grab?kind=still' -o shot.jpg
    curl -s -X POST 'http://127.0.0.1:8765/control?decode=on'      # one decode per camera frame -> DIR/decodes.jsonl
    curl -s -X POST 'http://127.0.0.1:8765/control?record=on'      # video -> DIR/recording.webm when turned off

`video` is a frame of the preview (fast); `still` is the camera's own photograph
when the browser has it, else a frame of the preview.

With every frame the page says when the camera delivered it and what the camera is set
to. `/grab` answers with that in headers (`X-Frame-Age`, `X-Media-Time`, `X-Settings`),
the last frame's account is at `GET /last.json`, and `fresh=MS` refuses a frame the camera
delivered more than `MS` ms before the photograph was taken: a frozen stream, a tab the
browser stopped. Two photographs of one delivered frame are flagged `same_frame_as_last`.
"""
import argparse
import hashlib
import http.server
import json
import os
import threading
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))


class Frames:
    """What the host has asked for (a number, so a late frame is recognised), what came,
    and what the page is doing besides: decoding, recording."""

    def __init__(self):
        self.want = 0
        self.kind = "video"
        self.torch = None  # None: leave it; True/False: set it
        self.decode = False
        self.record = False
        self.zoom = None  # None: leave it; a number: set it
        self.ev = None  # None: leave it; a number: exposure compensation in stops
        self.crop = None  # None: the whole frame; else [x, y, w, h] in video pixels
        self.native = False  # the phone's BarcodeDetector instead of jsQR
        self.mark = ''  # a name the page writes into its decode log when it changes
        self.px = 400  # the long side of the crop the page gives jsQR
        self.exp = None  # None: say nothing; a number or null: exposure time set or auto
        self.iso = None
        self.event = threading.Event()
        self.frame = None
        self.decodes = 0
        self.meta = {}  # what the page said of the last frame taken: see `describe`
        self.prev_media = None  # the media time of the frame before it

    def describe(self):
        """The last frame taken, with the page's account of it: its age now, how old the
        camera's delivered frame was when it was photographed, whether the camera had
        delivered a new frame since the photograph before, and the camera's settings."""
        m = self.meta
        media = m.get("mt") if isinstance(m.get("mt"), (int, float)) else None
        return {
            "want": self.want,
            "kind": self.kind,
            "bytes": len(self.frame) if self.frame else 0,
            "sha256": m.get("sha"),
            "received_at": m.get("at"),
            "age_s": round(time.time() - m["at"], 3) if "at" in m else None,
            "media_time": media,
            "presented_frames": m.get("pf") if isinstance(m.get("pf"), (int, float)) else None,
            "frame_age_ms": round(m["g"] - m["fe"], 1) if isinstance(m.get("fe"), (int, float)) and isinstance(m.get("g"), (int, float)) else None,
            "same_frame_as_last": (media == self.prev_media) if media is not None and self.prev_media is not None else None,
            "settings": m.get("st"),
        }

    def ask(self, kind, torch, wait):
        self.kind, self.torch = kind, torch
        self.want += 1
        self.frame = None
        self.event.clear()
        return self.event.wait(wait)

    def take(self, want, frame, meta=None):
        if int(want) != self.want or self.event.is_set():
            return False  # a frame of an earlier request, or a second one: dropped
        self.prev_media = self.meta.get("mt")
        self.frame = frame
        self.meta = meta or {}
        self.meta["at"] = time.time()
        self.meta["sha"] = hashlib.sha256(frame).hexdigest()
        self.event.set()
        return True

    def stale(self, fresh):
        """Whether the frame taken is a frame the camera delivered more than `fresh` ms
        before it was photographed — when the page could tell (it says so when it cannot)."""
        age = self.describe()["frame_age_ms"]
        return fresh is not None and age is not None and age > fresh


FRAMES = Frames()
OUT = "."


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, code, body=b"", ctype="application/json", extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def file(self, name, ctype):
        with open(os.path.join(HERE, name), "rb") as f:
            self._send(200, f.read(), ctype)

    def do_GET(self):
        path = urllib.parse.urlsplit(self.path).path
        if path == "/":
            self.file("index.html", "text/html; charset=utf-8")
        elif path == "/jsqr.js":
            self.file("jsQR.js", "text/javascript; charset=utf-8")
        elif path == "/cmd":
            self._send(200, json.dumps({"want": FRAMES.want, "kind": FRAMES.kind, "torch": FRAMES.torch,
                                        "decode": FRAMES.decode, "record": FRAMES.record, "zoom": FRAMES.zoom, "ev": FRAMES.ev, "exp": FRAMES.exp, "iso": FRAMES.iso,
                                        "crop": FRAMES.crop, "native": FRAMES.native, "mark": FRAMES.mark, "px": FRAMES.px}).encode())
        elif path == "/last.json":
            self._send(200, json.dumps(FRAMES.describe()).encode())
        else:
            self._send(404, b'{"error": "not here"}')

    def do_POST(self):
        url = urllib.parse.urlsplit(self.path)
        query = urllib.parse.parse_qs(url.query)
        length = int(self.headers.get("Content-Length", "0"))
        if url.path not in ("/frame", "/cmd", "/decodes", "/grab", "/capabilities", "/last.json") or "empty" in query:
            print("%s %s %s %d bytes" % (time.strftime("%H:%M:%S"), self.command, url.path, length), flush=True)
        if url.path == "/grab":
            wait = int(query.get("wait", ["15"])[0])
            # A flag as text is truthy in JavaScript: "0" lit the torch on 2026-12-21. A bool, or absent.
            torch = {"1": True, "true": True, "0": False, "false": False}.get(query.get("torch", [None])[0])
            # zoom and exposure are read here too: a session sets them on its first grab, and they
            # were silently ignored on this path until 2026-12-21 (every run at zoom 1.5, auto exposure).
            if "zoom" in query:
                FRAMES.zoom = float(query["zoom"][0])
            if "ev" in query:
                FRAMES.ev = float(query["ev"][0])
            if "exp" in query:
                FRAMES.exp = None if query["exp"][0] == "auto" else float(query["exp"][0])
            if "iso" in query:
                FRAMES.iso = None if query["iso"][0] == "auto" else float(query["iso"][0])
            asked = time.time()
            if not FRAMES.ask(query.get("kind", ["video"])[0], torch, wait):
                return self._send(504, b'{"error": "no frame came: is the page open in the phone\'s browser?"}')
            info = FRAMES.describe()
            info["host_wait_s"] = round(time.time() - asked, 3)
            fresh = float(query["fresh"][0]) if "fresh" in query and float(query["fresh"][0]) > 0 else None  # 0: whatever comes
            if FRAMES.stale(fresh):
                return self._send(409, json.dumps({"error": "a stale frame", "frame_age_ms": info["frame_age_ms"], "limit_ms": fresh}).encode())
            with open(os.path.join(OUT, "last.json"), "w") as f:
                f.write(json.dumps(info) + "\n")
            return self._send(200, FRAMES.frame, "image/jpeg", {
                "X-Frame-Received": str(info["received_at"]),
                "X-Frame-Age-Ms": str(info["frame_age_ms"]),
                "X-Media-Time": str(info["media_time"]),
                "X-Presented-Frames": str(info["presented_frames"]),
                "X-Frame-Same-As-Last": str(info["same_frame_as_last"]),
                "X-Host-Wait-S": str(info["host_wait_s"]),
                "X-Frame-Sha256": info["sha256"],
                "X-Settings": json.dumps(info["settings"]),
            })
        if url.path == "/frame":
            if "empty" in query:
                self.rfile.read(length)
                return self._send(409, b'{"taken": false, "why": "the page got no frame"}')
            body = self.rfile.read(length)
            if not body:
                return self._send(409, b'{"taken": false, "why": "empty"}')
            def num(name):
                # the page writes what it has; a value it lacks arrives as text and is kept as nothing
                try:
                    return float(query[name][0]) if name in query else None
                except ValueError:
                    return None

            try:
                settings = json.loads(query["st"][0]) if "st" in query else None
            except ValueError:
                settings = None
            ok = FRAMES.take(query.get("want", ["0"])[0], body,
                             {"fe": num("fe"), "mt": num("mt"), "pf": num("pf"), "g": num("g"), "st": settings})
            return self._send(200 if ok else 409, json.dumps({"taken": ok}).encode())
        if url.path == "/control":
            self.rfile.read(length)
            if "crop" in query:
                FRAMES.crop = [float(v) for v in query["crop"][0].split(",")] if query["crop"][0] else None
            if "native" in query:
                FRAMES.native = query["native"][0] == "on"
            if "px" in query:
                FRAMES.px = float(query["px"][0])
            if "mark" in query:
                FRAMES.mark = query["mark"][0]
            if "decode" in query:
                FRAMES.decode = query["decode"][0] == "on"
            if "record" in query:
                FRAMES.record = query["record"][0] == "on"
            if "zoom" in query:
                FRAMES.zoom = float(query["zoom"][0])
            if "ev" in query:
                FRAMES.ev = float(query["ev"][0])
            if "exp" in query:
                q = query["exp"][0]
                FRAMES.exp = None if q == "auto" else float(q)
            if "iso" in query:
                q = query["iso"][0]
                FRAMES.iso = None if q == "auto" else float(q)
            return self._send(200, json.dumps({"decode": FRAMES.decode, "record": FRAMES.record, "zoom": FRAMES.zoom, "ev": FRAMES.ev, "crop": FRAMES.crop, "native": FRAMES.native, "mark": FRAMES.mark, "px": FRAMES.px}).encode())
        if url.path == "/decodes":
            body = self.rfile.read(length)
            try:
                batch = json.loads(body)
            except ValueError:
                return self._send(400, b'{"error": "not JSON"}')
            with open(os.path.join(OUT, "decodes.jsonl"), "a") as f:
                # one line a decode: the page's clock in ms, the text, and how long the decode took
                for entry in batch:
                    f.write(json.dumps({"t_ms": entry[0], "text": entry[1], "decode_ms": entry[2] if len(entry) > 2 else 0}) + "\n")
            FRAMES.decodes += len(batch)
            return self._send(200, json.dumps({"so_far": FRAMES.decodes}).encode())
        if url.path == "/note":  # the page says what went wrong on its side
            print("%s page: %s" % (time.strftime("%H:%M:%S"), self.rfile.read(length).decode(errors="replace")[:300]), flush=True)
            return self._send(200)
        if url.path == "/capabilities":
            with open(os.path.join(OUT, "capabilities.json"), "a") as f:
                f.write(self.rfile.read(length).decode() + "\n")
            return self._send(200)
        if url.path == "/recording":
            body = self.rfile.read(length)
            name = time.strftime("recording-%H%M%S.webm", time.gmtime())
            with open(os.path.join(OUT, name), "wb") as f:
                f.write(body)
            return self._send(200, json.dumps({"saved": name, "bytes": len(body)}).encode())
        self.rfile.read(length)
        self._send(404, b'{"error": "not here"}')


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True


def main():
    global OUT
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--bind", default="127.0.0.1", help="the host's own address only: the phone reaches it through adb reverse")
    ap.add_argument("--out", default=".", help="where decodes and recordings go")
    args = ap.parse_args()
    OUT = args.out
    with Server((args.bind, args.port), Handler) as httpd:
        print("panel-cam on http://%s:%d/ — open it in the phone's browser through `adb reverse`" % (args.bind, args.port), flush=True)
        httpd.serve_forever()


if __name__ == "__main__":
    main()
