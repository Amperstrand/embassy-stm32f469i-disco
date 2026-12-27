"""capcheck: what refuses a photograph, said before the panel is judged — from the page's
account of the frame, from the camera's settings against the rig's, and from the photograph
itself; and the server's account of a frame, which is where the page's word is kept.

The photographs are made by `fakerig.photo_of` (the landscape calibration card at a camera
pixel to a panel pixel, as the bench's phone stands at zoom 1).
"""

import json
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest
from PIL import Image

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent
sys.path.insert(0, str(TOOLS))
import capcheck  # noqa: E402
import panelrig as pr  # noqa: E402

SCREENS = TOOLS.parent.parent / "hil-screens" / "target" / "screens"
CANVAS = (1920, 1440)
STAND = dict(cx=1235, cy=545, w=800, h=480, turn=2.0, taper=0.99)  # the bench's phone: the panel's long axis across the frame
GOOD = {"frame_age_ms": 40.0, "same_frame_as_last": False, "host_wait_s": 0.2,
        "settings": {"zoom": 1, "ec": -1.5, "w": 1920, "h": 1440, "rs": "live", "muted": False, "vrs": 4, "asked": {"zoom": 1, "ev": -1.5}}}


def card():
    path = SCREENS / "00-calibration-landscape.ppm"
    if not path.exists():
        pytest.skip("00-calibration-landscape.ppm is not there: cargo run -p hil-screens --features std --example render")
    return Image.open(path).convert("RGB")


def tilted(cx, cy, w, h, turn=2.0, taper=0.99):
    local = np.array([[-w / 2 * taper, -h / 2], [w / 2 * taper, -h / 2], [w / 2, h / 2], [-w / 2, h / 2]])
    t = np.radians(turn)
    rot = np.array([[np.cos(t), -np.sin(t)], [np.sin(t), np.cos(t)]])
    return (local @ rot.T + np.array([cx, cy])).astype(np.float32)


def shoot(image, blur=1.0, noise=3.0, exposure=1.0, seed=3, **where):
    """A photograph of the card as the bench takes it: laid on a black sheet four pixels
    larger every way (the panel's first row has dark on both sides), through the homography
    of a camera a little turned, blurred, gained, noised, clipped."""
    image = np.asarray(image.convert("RGB") if isinstance(image, Image.Image) else image, np.float64)
    h, w = image.shape[:2]
    sheet = np.zeros((h + 8, w + 8, 3), np.float64) + 12  # the bezel
    sheet[4:-4, 4:-4] = image * exposure * 0.95 + 6
    quad = tilted(**{**STAND, **where})  # the panel's corners in the photograph
    to_photo = cv2.getPerspectiveTransform(np.float32([[0, 0], [w + 8, 0], [w + 8, h + 8], [0, h + 8]]),
                                           np.float32([[quad[0][0] - 4, quad[0][1] - 4], [quad[1][0] + 4, quad[1][1] - 4],
                                                       [quad[2][0] + 4, quad[2][1] + 4], [quad[3][0] - 4, quad[3][1] + 4]]))
    photo = cv2.warpPerspective(sheet, to_photo, CANVAS, borderValue=(8, 8, 8))
    if blur:
        photo = cv2.GaussianBlur(photo, (0, 0), blur)
    out = photo + np.random.default_rng(seed).normal(0, noise, photo.shape)
    return Image.fromarray(np.clip(np.rint(out), 0, 255).astype(np.uint8))


@pytest.fixture(scope="module")
def solved():
    photo = shoot(card())
    rig = pr.calibrate(photo, (800, 480), 1)  # the render carries run 1
    rig.camera = {"zoom": 1, "ec": -1.5}
    return rig, photo


def joined(reasons):
    return " ".join(reasons)


# --- the page's account of the frame
def test_a_fresh_frame_delivered_once_is_not_refused():
    assert capcheck.frame_verdict(GOOD) == ([], [])


def test_a_frame_the_camera_had_not_refreshed_is_refused():
    reasons, _ = capcheck.frame_verdict(dict(GOOD, frame_age_ms=900.0))
    assert len(reasons) == 1 and "900 ms old" in reasons[0]
    reasons, _ = capcheck.frame_verdict(dict(GOOD, same_frame_as_last=True))
    assert reasons == ["the camera delivered no new frame since the photograph before: the same frame twice"]


def test_an_account_that_says_nothing_is_refused():
    for account in (None, {}, {k: v for k, v in GOOD.items() if k != "frame_age_ms"}):
        reasons, _ = capcheck.frame_verdict(account)
        assert reasons and "old" in joined(reasons)


def test_a_track_that_is_not_live_is_refused_and_a_setting_not_yet_applied_is_warned():
    s = dict(GOOD["settings"], rs="ended", asked={"ev": 0})
    reasons, warnings = capcheck.frame_verdict(dict(GOOD, settings=s, host_wait_s=14.0))
    assert any("track is ended" in r for r in reasons)
    assert any("took 14.0 s" in w for w in warnings)
    assert any("ev asked 0, the camera says -1.5" in w for w in warnings)


# --- the camera against the rig
def test_the_camera_moved_off_the_rig_settings_is_refused(solved):
    rig, _ = solved
    assert capcheck.camera_apart(rig, GOOD) == []
    apart = capcheck.camera_apart(rig, dict(GOOD, settings=dict(GOOD["settings"], zoom=1.3)))
    assert len(apart) == 1 and "zoom is 1.3" in apart[0]
    assert capcheck.camera_apart(rig, None) == []  # a rig that does not say what the camera stood at binds nothing


# --- the photograph
def test_the_card_photographed_as_the_rig_was_solved_is_fit(solved):
    rig, photo = solved
    v = capcheck.check(photo, rig, GOOD)
    assert v["valid"], v["reasons"]
    assert v["metrics"]["sharpness"] > capcheck.LIMITS["sharpness_min"] and v["metrics"]["edge"] == ["step"] * 4


def test_without_the_pages_word_the_photograph_is_refused(solved):
    rig, photo = solved
    v = capcheck.check(photo, rig, None)
    assert not v["valid"] and any("no account" in r for r in v["reasons"])


def test_an_overexposed_photograph_is_refused(solved):
    rig, _ = solved
    blown = shoot(card(), exposure=4.0)
    v = capcheck.check(blown, rig, GOOD, expected=np.asarray(card()))
    assert not v["valid"] and any("greys darker than white reads 250" in r for r in v["reasons"]), v
    assert v["metrics"]["blown"] > capcheck.LIMITS["blown_max"]


def test_a_light_screen_is_overexposed_only_when_white_is_not_what_was_drawn(solved):
    rig, _ = solved
    white = Image.new("RGB", (800, 480), (255, 255, 255))
    too_bright = shoot(white, exposure=1.1)
    assert any("overexposed" in r for r in capcheck.check(too_bright, rig, GOOD)["reasons"])
    v = capcheck.check(too_bright, rig, GOOD, expected=np.asarray(white))
    assert not any("overexposed" in r for r in v["reasons"]), v["reasons"]


def test_a_soft_photograph_is_refused_and_a_sharper_run_raises_the_bar(solved):
    rig, _ = solved
    v = capcheck.check(shoot(card(), blur=4.0), rig, GOOD)
    assert any("soft" in r for r in v["reasons"]), v["reasons"]
    assert any("soft" in r for r in capcheck.check(shoot(card(), blur=2.0), rig, GOOD, sharpest=4000.0)["reasons"])


def test_a_camera_that_moved_is_refused(solved):
    rig, _ = solved
    v = capcheck.check(shoot(card(), cx=STAND["cx"] + 40), rig, GOOD)
    assert not v["valid"] and any("camera has moved" in r for r in v["reasons"]), v["reasons"]


def test_a_black_card_is_fit_and_said_dark(solved):
    rig, _ = solved
    black = Image.new("RGB", (800, 480), (0, 0, 0))
    v = capcheck.check(shoot(black), rig, GOOD, expected=np.asarray(black))
    assert v["valid"] and v["metrics"]["edge"] == ["dark"] * 4, v
    assert any("one level" in w for w in v["warnings"])


def test_one_flat_mid_tone_over_the_panel_is_a_warning():
    grey = np.full((100, 100, 3), 128, np.uint8)
    assert capcheck.cover(grey) == 1.0
    assert capcheck.cover(np.zeros((100, 100, 3), np.uint8)) == 0.0  # black: a card, or a panel that is off


def test_the_measures_on_known_pictures():
    half = np.zeros((10, 10), np.float32)
    half[:5] = 255
    ex = capcheck.exposure(half)
    assert ex["hi"] == 0.5 and ex["lo"] == 0.5
    assert capcheck.sharpness(np.zeros((20, 20), np.float32)) == 0.0


# --- the server keeps the page's word
def test_the_servers_account_of_a_frame(server_module):
    f = server_module.Frames()
    f.ask("video", None, 0.01)
    assert f.want == 1
    assert f.take("0", b"x") is False  # a frame of an earlier request
    assert f.take("1", b"jpeg", {"fe": 1000.0, "mt": 12.5, "pf": 7, "g": 1040.0, "st": {"zoom": 1}}) is True
    assert f.take("1", b"again") is False  # a second frame of one request: dropped
    d = f.describe()
    assert d["frame_age_ms"] == 40.0 and d["same_frame_as_last"] is None and d["settings"] == {"zoom": 1} and d["media_time"] == 12.5
    assert f.stale(500) is False and f.stale(20) is True and f.stale(None) is False
    f.ask("video", None, 0.01)
    assert f.take("2", b"jpeg", {"fe": 2000.0, "mt": 12.5, "pf": 8, "g": 2040.0}) and f.describe()["same_frame_as_last"] is True
    f.ask("video", None, 0.01)
    assert f.take(str(f.want), b"jpeg", {"fe": None, "mt": None, "pf": None, "g": None})  # what the page cannot say
    d = f.describe()
    assert d["frame_age_ms"] is None and d["same_frame_as_last"] is None and f.stale(500) is False


@pytest.fixture(scope="module")
def server_module():
    import importlib.util

    spec = importlib.util.spec_from_file_location("panel_cam_server", TOOLS / "server.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_server_answers_the_account_over_http_and_refuses_a_stale_frame(server_module, tmp_path):
    import threading
    import time
    import urllib.error
    import urllib.request

    srv = server_module.Server(("127.0.0.1", 0), server_module.Handler)
    server_module.OUT = str(tmp_path)
    frames = server_module.FRAMES
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]

    def post(path, body=b"", timeout=5):
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), data=body, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read()

    def get(path):
        with urllib.request.urlopen("http://127.0.0.1:%d%s" % (port, path), timeout=5) as r:
            return json.loads(r.read().decode())

    def the_page_answers_the_next_request(after, what_the_frame_was):
        """What the page does when asked for a photograph: a moment later, the frame and its account."""
        before = frames.want

        def page():
            while frames.want == before:
                time.sleep(0.02)
            time.sleep(after)
            post("/frame?want=%d%s" % (frames.want, what_the_frame_was), b"jpeg")
        threading.Thread(target=page, daemon=True).start()

    frames.want = 1
    assert post("/frame?want=1&fe=1000&mt=9&pf=3&g=1030&st=%7B%22zoom%22%3A%201%7D", b"jpeg")[0] == 200
    d = get("/last.json")
    assert d["frame_age_ms"] == 30.0 and d["settings"] == {"zoom": 1} and d["sha256"] is not None
    assert not (tmp_path / "last.json").exists()  # written with a photograph, not with a frame

    # the camera delivered this frame two seconds before the photograph was taken: refused, 409
    the_page_answers_the_next_request(0.2, "&fe=1000&mt=10&pf=4&g=3000")
    status, head, body = post("/grab?kind=video&fresh=500&wait=4")
    assert status == 409 and json.loads(body)["frame_age_ms"] == 2000.0

    the_page_answers_the_next_request(0.2, "&fe=1000&mt=11&pf=5&g=1060&st=%7B%22zoom%22%3A%201%7D")
    status, head, body = post("/grab?kind=video&fresh=500&wait=4")
    assert status == 200 and body == b"jpeg" and (tmp_path / "last.json").exists()
    assert head["X-Frame-Age-Ms"] == "60.0" and head["X-Media-Time"] == "11.0" and json.loads(head["X-Settings"]) == {"zoom": 1}
    assert get("/last.json")["same_frame_as_last"] is False
    the_page_answers_the_next_request(0.2, "&fe=1000&mt=11&pf=5&g=1060")  # the camera delivered no new frame
    assert post("/grab?kind=video&fresh=0&wait=4")[0] == 200
    assert get("/last.json")["same_frame_as_last"] is True
    the_page_answers_the_next_request(0.2, "")  # a page that says nothing of the frame, and `fresh` asked
    assert post("/grab?kind=video&fresh=500&wait=4")[0] == 200  # cannot be judged stale: kept, and its account says so
    assert get("/last.json")["frame_age_ms"] is None
    srv.shutdown()
