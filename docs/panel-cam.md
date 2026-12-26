# The camera bench

A Samsung S20 phone on the `f469-specter-film` seat looks at the panel of an
STM32F469I-DISCO. A page in its Chrome (`tools/panel-cam/index.html`, served over
`adb reverse`) hands the host the camera's photographs, frames of its 60 fps preview,
recordings, and what it decodes of what it sees. The firmware holds screens and names
them over RTT (`HOLD <name>`); the host photographs each and measures the photograph
against its own render of the same screen.

It exists because there is nothing else to look with. There is no photometer, no colour
patches, no ruler at this bench: every reference is drawn by firmware and rendered by
the host from the same pixels, and the camera is not calibrated. So every number here
is **as the camera sees it** — an order, a ratio, a position — never an absolute
luminance or colour. What that can establish, and what it cannot, is in [what the
camera can and cannot say](#what-the-camera-can-and-cannot-say).

The tooling moved here from the bench scripts that found the [DCS read
fault](known-issues.md#dcs-reads-in-video-mode-moved-the-panels-picture-fixed-2026-12-21)
on 2026-12-21; the measures below are from that day's runs.

## What runs where

| Piece | Where | What it does |
| --- | --- | --- |
| `tools/panel-cam/server.py` + `index.html` + `jsQR.js` | host; the page in the phone's Chrome | `grab?kind=still` (the camera's own 4000×3000 photograph), `grab?kind=video` (a 1920×1440 frame of the preview), `control?zoom=&ev=&crop=&native=&decode=&record=&mark=`, `decodes.jsonl` (one line a decode: the page's clock, the text, the decode's time), `recording-*.webm`, `capabilities.json` |
| `tools/panel-cam/panelmeasure.py` | host | the rig file (the panel's corners in a photograph and its turn), the panel's frame read off a photograph (`frame_quad`), rectification of a photograph to the 480×800 panel (`rectify`, by `warp`), the shift of a photograph against a render |
| `tools/panel-cam/camcalib.py` | host | the rig file from three photographs: the white card (where to look), the `edges` card (the panel's own boundary), the `corner` card (which way is upright) |
| `tools/panel-cam/panelbench.py` | host | the fifteen measuring cards, measured: Markdown and `measure.json` |
| `tools/panel-cam/qr-check.py`, `qr-rate.py`, `qr-tearing.py`, `qr-crop.py` | host | QR codes: from photographs, from the page's decodes, from a recording frame by frame; and where to crop |
| `tools/panel-cam/qr-matrices.py` | host | the QR codes the examples show, as module bits |
| `tools/panel-cam/bench/` | the bench host | `env.sh` (where things are), `cam-session.sh` (one signed hold: the page up, the torch off, then a command), `cam-follow.sh` (flash a firmware that says `HOLD <name>` and photograph each hold), `bench-run.sh` (calibrate, the DSI patterns, the cards in both formats, the report), `phase2-run.sh` (LEDs, DSI patterns, static QR), `qr-session.sh` + `qr-stream-run.sh` (calibrate, the stream decoded and recorded, both reports), `qr-diag.sh` (what the video sees of a held code, the recorder), `latency-run.sh` (the latency firmware recorded at zoom 1) |
| `tools/panel-cam/panelrig.py`, `panelaudit.py` | host | the rig from the calibration card's markers (`calibrate`, `ready`, `drift`, `rectify`); the verdict, photograph against photograph (`same`, `audit`) — [the rig, and the verdict](#the-rig-and-the-verdict) |
| `tools/panel-cam/benchrun.py`, `capcheck.py`, `server.py` | host; the bench | one session from the host's side: `follow` (flash, photograph each `HOLD`, as many of one card as asked), `burst`, `expose`, `last`; and whether a photograph may be judged at all (`check`: the frame's account, the camera against the rig, the panel's edges, its sharpness and exposure) |
| `tools/panel-cam/opticalhil.py` | host | a run as data: `doctor`, `calibrate`, `check`, `expose`, `repeat`, `compare`, `three`, `defects`, `report` — [the defect cards](#the-defect-cards-and-what-the-camera-saw) |
| `tools/panel-cam/teartrace.py` | host | a recording against the firmware's log (`trace`): the card's arrival anchors the video to the first `HOLD` line; each burst of reads gets its frames — torn, touched, whole — and the intervals the picture was gone |
| `tools/panel-cam/tests/` | host; CI | the tools against their inputs' known truth: the renders, and photographs made from them ([below](#the-tools-without-a-camera)) |
| `hil-screens::bench` | firmware (host-testable) | the measuring cards |
| `hil-screens::defects`, `examples/defect_cards.rs` | firmware (host-testable) | the card with each defect drawn on purpose, and the example that holds them |
| `examples/sleep_wake.rs`, `landscape_cards.rs`, `read_one.rs`, `read_spaced.rs`, `read_with_picture.rs`, `panel_regs.rs` | firmware | the panel crate's qualification cards: sleep and wake, two cards in landscape, register reads alone, spaced, and back to back with a picture up |
| `examples/white_card.rs`, `panel_bench.rs`, `panel_bench_565.rs`, `dsi_pattern.rs`, `qr_static.rs`, `qr_stream.rs`, `led_probe.rs`, `latency.rs` | firmware | what the camera looks at |

A session runs under the bench lock and a signed hold, as `AGENTS.md` and
`docs/labgrid.md` say. The sequence is: start the server and the page
(`cam-session.sh`: it force-stops Chrome first — Chrome does not hand the camera from a
tab that holds it to a new one), calibrate the rig at the session's zoom, then flash
and follow. **Calibrate in every session, at the zoom the session uses:** the rig
moves between sessions, and a quad from another zoom reads every card off the panel.

The page sets `zoom`, `ev` (exposure compensation) and, on some phones, a fixed
exposure; `capabilities.json` says what the camera allows. On this S20: zoom 1–8,
exposure compensation −2 to +2, and a fixed exposure is refused (its settings never
change). The bench runs at **zoom 2.5 and −2 stops**; why is under
[exposure](#exposure).

## The tools, without a camera

The tools are checked against two kinds of image whose truth is known, neither needing a
camera (`tools/panel-cam/tests`, in CI's `hil-screens` job):

- **the renders.** Every measure on its own card as the host drew it — a flawless input,
  so whatever it gets wrong is its own fault, and no camera's.
- **photographs made from the renders.** A card standing where the test says in a dark
  frame, at the bench's zooms (1.3 and 3.4 camera pixels to the panel's one), tilted,
  blurred and noisy. The frame read off one (`frame_quad`) is checked against where the
  card was put, and the tilt is taken out again (`rectify`) and the rulers read.

    cargo run -p hil-screens --features std --example render
    python -m pytest tools/panel-cam/tests -q

`opticalhil.py` is checked the same way: a pass made of photographs of the renders — the good
card, a card one pixel to the right, a blank one, the good card announced as another, a
stale one, torn frames — goes through `repeat` and `defects` and comes out as the bench's did
(`tests/test_opticalhil.py`); `benchrun.py` runs against a page and a camera that are
functions of the test (`tests/test_benchrun.py`).

Run for the first time on 2026-12-22, they found three things, none of which a day of
photographs had shown:

- **`frame_quad` had never worked.** It read the panel's left and top edges at the line
  10 px in, and the right and bottom ones some 40 px outside the panel (31 px at the
  corners, on a photograph whose corners were known). The rig of 2026-12-21 was not made
  with it: that was the white card's corners, and the rectified panel was 12 px off and
  13 per cent small (the corner mark read `[58.1, 57.8]` for one drawn at (70, 70), its
  area 1.28 times the drawn one; the rulers found half their ticks, about a pixel out).
  It now reads each line by the centre of its light — which a symmetric blur does not
  move — fits the sides, and returns the corners unrounded: within 0.05 px of the truth at
  both zooms.
- **The grating period was a harmonic on a flawless card.** The gratings are one-pixel
  lines every N pixels, and a line train's spectrum is flat: every harmonic as tall as the
  fundamental. The tallest bin is not the period — `across` at 8 and 16 px read 4.0 on the
  render. On photographs the blur had hidden it (8.5 and 16.9 that day). The lowest strong
  peak of which the others are harmonics is taken now.
- **The rectification's sampler placed a line by the fraction of its position.** PIL's
  `Image.transform`, which `rectify` used, puts a magnified line 0.08–0.20 px out at 1.3
  times and more than a pixel at 3.4, by where it falls between pixels (Pillow 10.2,
  measured in the tests). `rectify` resamples exactly now (`warp`): each pixel by a cubic
  through the sixteen around the place the coefficients give it.

Not seen by any of this: a real lens, a real sensor, the panel's own scan. Those remain
the camera's, and the bench's day.

## The measuring cards

`hil-screens::bench` draws fifteen cards, each a reference the host also renders
(`cargo run -p hil-screens --features std --example render` writes `bench-<card>.ppm`).
`panel_bench` shows them in RGB888, `panel_bench_565` in RGB565, twelve seconds a card:

| Card | What it measures |
| --- | --- |
| `white`, `black` | the ends: uniformity over a 3×4 grid of cells |
| `red`, `green`, `blue` | the primaries as the camera sees them: chromaticity and clipping |
| `grey16` | sixteen rows of grey, 0 to 255: monotonic? which steps the camera tells apart? |
| `ramps` | red, green and blue each in sixteen steps: does one channel move the others? |
| `rulerx`, `rulery` | a tick every 20 px: where each lands in a photograph |
| `gratings` | line gratings at 2, 4, 8 and 16 px, across and down: the camera's modulation per pitch |
| `edges` | a one-pixel line on each of the panel's edges, and one 10 px in: the outermost pixels shown |
| `checker8` | an 8-px checkerboard |
| `bars`, `text` | the suite's colour bars and text card |
| `corner` | one mark in one corner: tells a photograph upright from upside down, and the rectification's error |

### What the run of 2026-12-21 measured

One board, one S20, zoom 2.5, −2 stops, each card held twelve seconds and photographed
after six (`bench-run.sh 6`; `measure.json` in the evidence). RGB888 and RGB565 read
the same to the camera's noise; the columns are the two formats.

| Measure | RGB888 | RGB565 |
| --- | --- | --- |
| white, as the camera sees it (RGB); share clipped | 143, 147, 152; 0.000 | 143, 147, 152; 0.000 |
| red; green | 198, 23, 1; 1, 178, 2 | 198, 24, 1; 1, 178, 2 |
| blue; share clipped | 1, 0, 254; **0.70** | 1, 0, 254; **0.70** |
| black | 22, 27, 37 | 23, 28, 39 |
| white: dimmest / brightest cell over the centre | 0.95 / 1.02 | 0.95 / 1.02 |
| black: dimmest / brightest cell over the centre | 0.88 / 1.82 | 0.85 / 1.82 |
| grey ramp monotonic; rows clipped | yes; none | yes; none |
| grey ramp: smallest / largest step (camera counts) | 0.97 / 25.2 | 0.76 / 23.6 |
| red, green, blue ramps monotonic | yes, yes, yes | yes, yes, yes |
| the corner mark, drawn at (70, 70) | (58, 58) | (58, 58) |
| the text card, shifted from its render | −3, 4 px | −3, 4 px |
| gratings, modulation at 2 / 4 / 8 / 16 px | 0.03 / 0.07 / 0.47 / 0.64 | 0.02 / 0.07 / 0.47 / 0.67 |
| the outer line, rows 0, 1, 2 | 102, 59, 48 | 104, 61, 50 |
| the bars, named by chromaticity | in the drawn order | in the drawn order |

Read as: at this exposure the panel's primaries are pure to the camera (one channel at
full, the others under 2 % of it); the grey axis rises monotonically with no step the
camera cannot see; the three colour ramps rise without moving the other channels (at
full red, the others are under a fifth of it — the camera's own crosstalk, since the
full-red card reads 198, 23, 1); the eight bars come out in the order they were drawn,
which is what a swapped red and blue would break; a line one panel pixel wide at the
panel's very edge is shown and is gone by two pixels in. The black card's brightest cell
is the bench light's reflection on the panel, 1.8× the centre: the camera's, not the
panel's.

What the camera cannot do at this distance is resolve the panel's pixels: the 2- and
4-px gratings are at its sampling limit (0.03 and 0.07), the 8-px one is seen (0.47).
Single-pixel defects, sub-pixel geometry and the pixel pitch are **not measured here**;
IDMS asks for 10 to 30 camera pixels per display pixel for those and this rig has 3.4.

## Exposure

The panel fills a quarter of the frame at zoom 1, and the camera meters the dark bench
around it: left to itself it overexposes the panel at every setting of zoom 1.5, held
for thirty seconds or three, with every white pixel at 255 and seven of the eight bars
clipped — no colour can be read from that. Zoom 2.5 makes the panel dominate the
metering and −2 stops brings white to 143–152. Blue still clips at 70 %: the camera
gains up on a card whose only light is blue, and that is the camera's limit. A fixed
exposure would be the right answer and this phone refuses it (`capabilities.json`:
`exposureTime` is offered, its setting never moves).

Each card is held twelve seconds and photographed after six: at four seconds every
photograph showed the *next* card (the still takes a second and a half after the host
has waited), and at eight the camera's exposure was still settling on a bright card
after a dark one.

## QR codes, from the panel to a phone

`qr_static` holds five codes; `qr_stream` streams forty. The BSP encodes nothing: the
codes are the host's (`tools/panel-cam/qr-matrices.py`, Python `qrcode`), as module
bits in `examples/common/qr_matrices.rs`, and the examples blit them — whole pixels a
module, no anti-aliasing, a four-module quiet zone. A device that must encode belongs
where the payload is known; `qrcode-generator` 6.1 and `fast_qr` 0.15 are both MIT and
`no_std` if it does.

From photographs at zoom 2.5 (`qr-check.py`, 2026-12-21):

| Code | px a module | the photograph, 4000×3000 | a 1920×1440 frame |
| --- | --- | --- | --- |
| v10, L, 271 characters | 7 | decoded, as sent | decoded, as sent |
| v13, L, 425 characters | 6 | decoded, as sent | decoded, as sent |
| v15, M, 412 characters | 5 | not decoded | not decoded |
| v20, L, 858 characters | 4 | not decoded | not decoded |
| v20, L | 3 | not decoded | not decoded |

The three that failed are the same size on the panel as the two that decoded (420–462 px
across), with more modules in it. The limit is the panel's pixel pitch against the
camera's sampling of its subpixels, not the camera's resolution: **on this panel a
module needs six panel pixels for this phone to read it.** The stream is therefore v13
in alphanumeric mode — 560 data characters where byte mode holds 425 — at 6 px a module.

## The stream, and the back buffer

`qr_stream` cycles forty v13 codes (ECC L, alphanumeric mode, 560 data characters each,
6 px a module) at two, four, six, eight, twelve and sixteen codes a second — first drawn
in place, then drawn into the back buffer and swapped at the vertical blank. One code
takes **54 ms to draw** (310k pixel writes into SDRAM the CPU reaches uncached: ~31 cycles
a store), in both modes; the swap itself is instant.

`DisplayCtrl::back_buffer` gives a second buffer of the panel's size from the SDRAM
behind the first when there is room for one, and `swap_buffers` points the LTDC layer at
it with a reload at the next vertical blank: the panel never shows half of each.

What a 30-frames-a-second recording holds (`qr-tearing.py`, zxing-cpp on every frame;
`docs/evidence/camera-bench-2026-12-21.md` has the whole tables):

| Codes a second | drawn in place: codes the camera saw, of those shown; torn frames of 300 | swapped: codes seen; torn frames |
| --- | --- | --- |
| 2 | 22 of 20; 30 | 21 of 20; 7 |
| 4 | 41 of 40; 53 | 40 of 40; 21 |
| 6 | 57 of 60; 51 | 61 of 60; 41 |
| 8 | **58 of 80**; 125 | **78 of 80**; 40 |
| 12 | **45 of 120**; 198 | **85 of 120**; 66 |
| 16 | **33 of 160**; 217 | **91 of 160**; 95 |

Drawn in place, the share of torn frames climbs from a tenth to three quarters as the
rate rises, because the 54-ms draw overlaps the panel's 24-ms scan. Swapped, it stays at
2–32 %: what remains is the camera catching the panel's own scan as one code gives way to
the next, which no buffer can prevent — a code shown for N camera frames costs one of
them. **Eight codes a second is this panel's practical ceiling for a 30-fps phone
camera**: every code arrives (78 of 80). Above that the camera's frame rate, not the
panel, loses codes.

What the *page* decoded is a different limit: jsQR takes about 65–70 ms a decode on this
phone — at 320 px as at 400 (`/control?px=`), so the cost is the canvas and `getImageData`,
not the decoder — and it reads at most five or six codes a second however many are shown:
**about 2.2 KB/s**, with all forty codes received in ten seconds at four a second. The
phone's native `BarcodeDetector` was no faster here (105 ms on the full crop) and read
fewer of the torn frames. The page crops to the code at full video resolution and scales
that to 400 px for jsQR because **jsQR finds no code in a crop of 500 or 861 px and finds
it at 400 and 320** — the same frame, which zxing-cpp reads at every scale.

The recorder delivers 16–29 frames a second, not the 60 the preview claims, and less
when the page's decoder is busy on the same thread. The tools read the rate from the
frames' timestamps, never from the header, which claims 1000.

## Draw-to-photon latency

`latency` changes all four user LEDs and draws an eighty-row band at the centre of the
panel in the same iteration, four times a second. The LEDs are **in the camera's view at
zoom 1 and not at 2.5** (`led_probe`); at zoom 1 a 27-fps recording of 173 flips gave,
from LED change to the band's half-luminance (`latency.py`): **mean 38 ms, median 43 ms,
range 5–77 ms**, 157 flips paired. A frame is 37 ms, so one flip says nothing and the mean
is good to a few ms; the band's own draw is 4.5 ms of it, the rest is the wait for the
panel's scan to reach the centre (0–24 ms) and the panel's response.

## The DSI host's own patterns

`dsi_pattern` sets `DSI_VMCR` bit 16 (PGE, the video-mode pattern generator) and bit 20
(PGM, BER over colour bars); the F469 SVD names them, embassy's metapac does not, so
the BSP writes the bits. The patterns are made in the host and need no SDRAM and no LTDC
layer: a camera that sees them right has shown the link and the panel good, and
whatever is then wrong with a picture is on the framebuffer's side. Upstream
stm32f4xx-hal's `f469disco-lcd-test` does the same.

Seen on 2026-12-21, rectified: the colour bars are eight bars of about 60 panel px
across the 480-px axis, **white, yellow, cyan, green, magenta, red, blue, black** —
the order the framebuffer's own bars card showed, so the link's colour mapping and the
panel's agree with the LTDC path. The BER pattern is eight bands of four levels — black,
white and the two greys of the alternating-bit words — twice. With the generator off,
the layer shows again.

## What the camera can and cannot say

- **Can:** order and ratio within one photograph — is the grey axis monotonic, are the
  bars in order, is a ramp pure, where a tick lands, how far a card is from its render;
  whether a code decodes; how much of a stream arrived and what a recording holds.
- **Cannot:** absolute luminance, colour, gamut, response time; anything at the panel's
  pixel pitch; anything through the bench light's reflection (the top edge of the panel
  in most photographs).
- **Not proven here:** that a card looks right to an eye. The camera measures.

## The rig, and the verdict

A rig says where the panel is in a photograph. There are two kinds. `camcalib.py` finds the
panel's lit rectangle — from the white card against the black one, so that a light's
reflection or a harness in front of the glass is left out — and writes which of the panel's
pixels the camera can see beside it, as a mask; good to half a pixel. `panelrig.py` reads the
calibration card's markers (`hil-screens/src/calib.rs`; `examples/calib_card` and
`examples/calib_card_landscape`) and solves the photograph-to-panel homography from them with
OpenCV's `ArucoDetector` and `findHomography`:

    python3 panelrig.py calibrate PHOTO.jpg --run N --out RIG.json
    python3 panelrig.py ready    PHOTO.jpg --rig RIG.json --run N
    python3 panelrig.py drift    RIG-A.json RIG-B.json      # two rigs of one orientation

On the bench (2026-12-25 and 26) twelve photographs of three runs solved in both
orientations, the corners a third of a pixel out at worst; from photograph to photograph of
one run the camera did not move (phase correlation, 0.02 to 0.15 of a pixel). So one rig
serves one orientation and one place of the camera: a gate names its rig. `drift` refuses two
rigs of different orientations. The camera has no focus or exposure control; its automatic
exposure clips the card's white from code 204, which `ready` says.

A rig is looked at before its verdicts are quoted: `rectify` lays a photograph on the panel,
and the card's markers at the corners and the fifteen cards whole in the frame say it is
right. A rig solved from a card photographed at another place of the camera still lays two
runs on each other, and they agree — through the one wrong mapping (2026-12-25: fifteen of
fifteen `same`, and the rectified cards the glow round the panel and four LEDs).

`panelaudit.py` is the verdict: `same` holds a photograph against a photograph that was right,
`audit` a run against a run. A photograph is never held against the host's render: a render
has no glare, no vignetting and none of the camera's tone. Before anything is judged the
second photograph is found on the first with OpenCV's ECC (`findTransformECC`, as a bare
shift and as an affine, up a pyramid and once at the panel's own size, from the starts that
phase correlation and template matching propose). Of the places, with the rig as it is among
them, the one is kept where the least differs, and `free` names the ways along which a card
cannot show a move: bars down their length, a staircase along its steps. What differs is
measured against a fifth of the picture's contrast, in true pixels: a piece over 0.6 per cent
of the panel is `different`, less is `undecided`, for a person with `--diff`.

On the bench's photographs of 2026-12-25 (two firmware versions' runs, 35 cards each), the
engine as it was against the engine now:

| photographs | as it was | now |
|---|---|---|
| the same firmware, one rig | 8 `different` | 33 `same`, 2 `undecided`, none `different` |
| the rig from the lit region alone | 17 `different` | 34 `same`, 1 `undecided` |
| other cards in place of the right ones | fails | fails: 6 `different`, 1 `moved` |
| black where a picture was drawn | fails | fails |
| a rig stale by 35 pixels, one rig | 30 `different` | 16 `different`, 12 `undecided`, 7 `same` |
| the camera 35 pixels away, each run through its own rig | 21 `different` | 9 `different`, 11 `undecided`, 15 `same` |

The last two rows are what a rig of the first kind cannot do, not what the panel did wrong:
two such rigs differ by 0.45 per cent in scale over the panel's height (which the alignment
corrects), and what is left are pieces along edges finer than half a pixel. A stale rig is
for `calibrate` again. A rig from markers is several times closer, and it is measured
([`evidence/calibration-2026-12-26.md`](evidence/calibration-2026-12-26.md)): at one place
of the camera a pass against the next reads 14 `same` and 1 `undecided`; across two places,
each run through its own rig solved from the card, 11 `same`, 2 `undecided`, 2 `different` —
a checker's block at the panel's edge and a flat blue card; and a rig from markers against
one from the lit region, 14 `different`, whatever the photographs are. Two kinds of rig do
not compare. And a card that cannot be lined up on its own and was
rescaled by the camera comes back `moved` or `different`: of ninety photographs made on the
host through a lens, every one moved but unscaled was judged right, and eighty-two of all
(`tests/test_panelaudit.py`).

## The defect cards, and what the camera saw

`hil-screens::defects` draws the calibration card with a line of text under it, and the
defects a firmware or a panel can put into it, each through the same drawing: shifted by one,
two and five pixels; a line of blue on the panel's first row; a row and a column that never
light; text cut off; foreground and background exchanged; mirrored; turned by half a circle;
squeezed into the left half; blank. Three are the example's to make, not a change of pixels: a
stale screen (the host is told the next card came, and nothing is drawn), a torn one (both
halves drawn over each other in place, without waiting for the scan), and a QR code made wrong.
`examples/defect_cards` holds each for twelve seconds and names it over RTT.

The host photographs each hold and `opticalhil.py` judges, in this order:

- **`check`**: may the photograph be judged? The page's account of the frame (its age, whether
  the camera delivered a new one), the camera's settings against the rig's, and the panel's
  four edges, sharpness and exposure (`capcheck.py`). A run's sharpest photograph raises the
  bar for the rest; a card that is its own render's picture, or two flat halves, is judged
  past the rules of sharpness and lit edges that its content explains.
- **`repeat`**: the noise. Twenty photographs of the unchanged card in each of its three
  holds, 0.2 s apart; every measure's floor is 3σ over them, and the card's place is known to
  a few hundredths of a pixel. A burst that straddles a change of cards is worth nothing —
  name the one card (`--pattern`).
- **`defects`**: one line a card. A shift is the audit's alignment of the card against the
  first good photograph; the blue line is the first three rows' blue over their red and green;
  the missing row and column are a line's dip among its neighbours; the stale card is the
  card before it, photograph against photograph; the QR codes are decoded; a tear is rows
  split between dark and light, where a whole frame has the one line where the halves meet.
  Every other card is the audit's verdict against the good card and whether the photograph
  is its own render's picture (a coarse agreement of 6×6 cells, 0.8 and over). All of a
  card's photographs must agree, or it is `INCONCLUSIVE`; a card that tears needs but one
  torn frame.
- **`compare`**, **`three`**, **`expose`**, **`report`**: two photographs; the three ways of
  a golden, a candidate and a render; exposure steps; and one Markdown page of a run's JSON.

On the board (2026-12-26, two places of the camera, fifty photographs), all thirty-six
verdicts are as the cards say, with a one-pixel shift at 1.01–1.04 px against a floor of
0.07–0.10: [`evidence/defect-cards-2026-12-26.md`](evidence/defect-cards-2026-12-26.md). The
panel crate's own cards — register reads alone, spaced and back to back with a picture up,
sleep and wake — ran the same way in
[`evidence/nt35510-qualification-2026-12-26.md`](evidence/nt35510-qualification-2026-12-26.md):
120 of 120 reads answered and the picture the same in the eleven photographs taken in the
hold of the reads and after them — after the reads had ended, as it turned out: the same
ELF recorded the same evening tears for exactly as long as each round's reads are in flight,
[`evidence/nt35510-tear-2026-12-26.md`](evidence/nt35510-tear-2026-12-26.md). Three rules
came with that evening: **a series is photographed from its hold's first moment** — `--many`
waits 0.1 s, not the six of a card, and the host says which it did; **the host keeps when
things happened** — `holds.json` for the `HOLD` lines, the host's clock in ms before every
line of the firmware's log; and **for *when*, record** — a photograph's moment is known to
about 0.15 s, the encoding and the transfer not being in its account, where a frame of
`control?record=on` is known to a frame. `teartrace.py trace` reads the one against the
other: the card's arrival in the video is anchored to the first `HOLD` line of the log, and
each burst of the firmware's lines gets its frames — torn, touched, whole — and for how long
the picture was gone.

What the camera sees of a defect is a statistic of a line or a block, not a resolved pixel:
at zoom 1.0 one of the panel's pixels is 0.86 of the camera's, and a one-pixel line is a
2 per cent dip in a row's mean. That is enough to say a line is there and where, and not what
it looks like.

## Not done

- The fork's own runner on the reviewed crate (`nt35510`'s sample under this BSP).
- What the two `different` cards differ by across two places of the camera (`checker8`,
  `blue`), and the rest of the calibration report:
  [`evidence/calibration-2026-12-26.md`](evidence/calibration-2026-12-26.md) says what is
  measured and what is not.
- Anything about the panel at its pixel pitch beyond *that a one-pixel defect is there* —
  no modulation transfer, no sub-pixel structure — and no absolute colour or luminance.
- Passes of the defect cards repeated at one place (the false-alarm rate is from six good
  photographs), and a defect on the panel's first row smaller than the lamp's glare.
- The landscape cards against a render of their own: there is none in the repository, and
  the gradient's unlit edges are refused as the edge rule means.
- A rig that does not need the calibration card first: the markers of the card in every
  photograph, solved afresh each time, instead of a rig per place of the camera.
- The moment of a photograph from the page itself — the frame's capture time as the
  browser knows it — until which *when* is read from a recording. And `teartrace.py` finds
  the card's arrival by a rise in brightness that stays: a recording that begins with its
  card already up, or a second firmware's pass in the same recording, needs `--up-frame`.

## When the camera returns

The owner's order of 2026-12-23: the regression re-run first, then the calibration
report. Software only, on the phone the bench has — no new hardware is assumed. The
photographs stm32-rs/stm32f4xx-hal#866 owes, and the OTM8009A's board run (which needs
the B01 board as well), come when they can.

### First: the regression re-run

The battery of 2026-12-21 — the fifteen cards in RGB888 and RGB565, the DSI host's
patterns, QR static and the stream, the latency — on `main`, every number laid beside
`docs/evidence/camera-bench-2026-12-21.md`. This is the proof that #52–#61 preserved
what was measured: the `DsiPanel` alignment above all, which moved every timing and
polarity register's source without changing a value. Acceptance is the same readings
within the recorded noise: white unclipped at 143–152, the grey axis and the three ramps
monotonic, the eight bars in order, the outer one-pixel line seen; v10 at 7 px and v13 at
6 px decoded and nothing at 5, 4 or 3; the stream's counts about 78 of 80 and 91 of 160
swapped; the latency mean within a few milliseconds of 38.

Status on 2026-12-26: not run as set here. The camera stands at 0.85 to 1.5 camera pixels
for one of the panel's and clips its white, where this asks for 3.4 and 143–152; the fifteen
cards of `panel_bench` were measured as far as that camera sees, on five runs
([`evidence/calibration-2026-12-26.md`](evidence/calibration-2026-12-26.md)).

Some readings will differ from that day for the tools' sake, and are not the panel's
([the tools, without a camera](#the-tools-without-a-camera)): the rig is to be the
`edges` card's own frame, read to a hundredth of a pixel, where that day's was the white
card's corners. Expect the corner mark at (70, 70) within a pixel and its area at 1.0,
where the day read `[58.1, 57.8]` and 1.28; and every ruler tick found within a few
tenths of a pixel, where the day found 12 of 24 and 20 of 40, about a pixel out. The
levels — white, the ramps, the bars, the gratings' modulation — are what the re-run
compares with the day.

### Then: the pipeline, on what the ecosystem has

The tools here are hand-rolled on numpy and PIL — `find_panel`, `frame_quad`'s
line-fitting, `homography`, `rectify`, `highpass`. Each has a maintained equivalent. (Done
since, on the ecosystem's side: the rig from the calibration card's ArUco markers with
OpenCV's `findHomography` — `panelrig.py` — and the alignment of two photographs with
`findTransformECC` — `panelaudit.py`. The camera's still refuses a fixed exposure, and after
a change of zoom its white balance moves for a minute: `benchrun.py` waits for the picture's
mean colour to stand still.) The rest:

- **scrcpy** (`--video-source=camera`, 30–120 frames a second over ADB) replaces the
  Chrome page for automated runs: no browser, no taps, a recording to a file for
  frame-accurate analysis, and the exposure locked by `adb shell` so frames compare.
  The page stays for a person at the panel.
- **OpenCV** (`opencv-python-headless`): a one-time lens calibration of the phone
  (`cv2.calibrateCamera` against a Charuco board in the panel's plane) — the tools
  assume a pinhole, and the panel's edges are where that is least true; **ArUco tags
  drawn by the firmware at the panel's corners** (one more `hil-screens` card) so
  `solvePnP` gives the pose and `warpPerspective` with the distortion model gives a
  rectification that is metric to the pixel; `cornerSubPix` for the one-pixel line.
- **scipy**: the spectrum of a frame series — the tear rate as a statistic rather than
  a count, and the backlight's PWM from a 240-frames-a-second slow-mo file read offline.
- **colour-science**: the grey ramp and the three colour ramps under locked exposure,
  fitted — gamma, linearity residuals, channel crosstalk. Relative, and said to be:
  the phone is not a colorimeter ("What the camera can and cannot say" above).

### The report

`tools/panel-cam/calibrate.py`, through the pipeline above, writes
`docs/evidence/calibration-<date>.md`: the rectification's residual in pixels, the
gamma fit, the ramps' monotonicity, the primaries as ratios, the tear and PWM numbers —
and keeps a golden set of rectified cards that later runs `absdiff` against. That is the
regression harness in CI-ready form: a camera lane can hang off a self-hosted runner the
day one exists, as embassy-rs does with boards. Until then
[`evidence/calibration-2026-12-26.md`](evidence/calibration-2026-12-26.md) is its first
half, made by hand: the rigs and the audit on the board, and what is not measured.

### What this does not buy

Absolute luminance and chromaticity — a colorimeter's job; a used USB one with
ArgyllCMS's `spotread` is the small next step, if the owner ever wants it. And nothing
at the panel's pixel pitch: the camera has 3.4 pixels to the panel's one.
