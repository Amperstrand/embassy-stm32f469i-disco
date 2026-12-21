# Camera bench, 2026-12-21 — the runs the numbers come from

One STM32F469I-DISCO (MB1189, NT35510 panel) on the `f469-specter-film` seat, one
Samsung S20 (Chrome, page over `adb reverse`), under signed holds. Zoom 2.5 and −2
stops unless a run says otherwise. Every table below is a tool's output from a run;
nothing is typed from memory. The images beside this file are from the same runs.

## The measuring cards (`bench-run.sh 6`, 21:07–21:16Z)

Firmware `panel_bench` (sha256 `6a2d1315…`) and `panel_bench_565` (`fae47a90…`), twelve
seconds a card, photographed six seconds in. The rig from `white_card` in the same
session: corners `[[811, 484], [3438, −44], [3677, 1576], [1048, 1962]]` of the
4000×3000 photograph, roll 3, the corner mark 17 px from where it was drawn.
`panelbench.py`:

| card | measure | rgb888 | rgb565 |
|---|---|---|---|---|
| — | photographs | 15 | 15 |
| white | as the camera sees it (RGB) | [143, 147, 152] | [143, 147, 152] |
| white | chroma (R, G, B shares) | [0.324, 0.333, 0.344] | [0.324, 0.333, 0.344] |
| white | share the camera clipped | 0.0 | 0.0 |
| white | cells: dimmest / brightest over centre | 0.91 ([0, 2]) / 1.02 | 0.91 ([0, 2]) / 1.03 |
| red | as the camera sees it (RGB) | [198, 24, 1] | [198, 25, 1] |
| red | chroma (R, G, B shares) | [0.888, 0.108, 0.004] | [0.884, 0.112, 0.004] |
| red | share the camera clipped | 0.0 | 0.0 |
| red | cells: dimmest / brightest over centre | 0.87 ([3, 2]) / 1.05 | 0.87 ([3, 2]) / 1.04 |
| green | as the camera sees it (RGB) | [1, 178, 2] | [1, 178, 2] |
| green | chroma (R, G, B shares) | [0.006, 0.983, 0.011] | [0.006, 0.983, 0.011] |
| green | share the camera clipped | 0.0 | 0.0 |
| green | cells: dimmest / brightest over centre | 0.92 ([0, 2]) / 1.02 | 0.92 ([0, 2]) / 1.02 |
| blue | as the camera sees it (RGB) | [1, 0, 254] | [1, 0, 254] |
| blue | chroma (R, G, B shares) | [0.004, 0.0, 0.996] | [0.004, 0.0, 0.996] |
| blue | share the camera clipped | **0.699** | **0.703** |
| blue | cells: dimmest / brightest over centre | 1.00 ([1, 1]) / 1.01 | 1.00 ([2, 1]) / 1.01 |
| black | as the camera sees it (RGB) | [23, 28, 38] | [25, 28, 39] |
| black | chroma (R, G, B shares) | [0.258, 0.315, 0.427] | [0.272, 0.304, 0.424] |
| black | share the camera clipped | 0.0 | 0.0 |
| black | cells: dimmest / brightest over centre | 0.88 ([2, 0]) / 1.82 | 0.85 ([2, 0]) / 1.82 |
| grey16 | monotonic | yes | yes |
| grey16 | rows the camera clipped | none | none |
| grey16 | gamma the camera sees | 1.01 | 1.03 |
| grey16 | steps: smallest / largest | 0.97 / 25.16 | 0.76 / 23.59 |
| grey16 | row 17 over black | 0.97 | 0.76 |
| ramps | red ramp: other channels over it, at full | 0.183 | 0.179 |
| ramps | red ramp: monotonic | yes | yes |
| ramps | red ramp: steps clipped | 0 | 0 |
| ramps | green ramp: other channels over it, at full | 0.292 | 0.288 |
| ramps | green ramp: monotonic | yes | yes |
| ramps | green ramp: steps clipped | 0 | 0 |
| ramps | blue ramp: other channels over it, at full | 0.004 | 0.004 |
| ramps | blue ramp: monotonic | **NO** | **NO** |
| ramps | blue ramp: steps clipped | 6 | 6 |
| rulerx | ticks found / drawn | 12 / 24 | 11 / 24 |
| rulerx | error, mean / max (px) | 1.04 / 6.0 | 0.68 / 6.0 |
| rulery | ticks found / drawn | 20 / 40 | 15 / 40 |
| rulery | error, mean / max (px) | 0.23 / 6.0 | 0.5 / 6.0 |
| gratings | modulation, across, 2 px | 0.03 (period 220.0) | 0.02 (period 220.0) |
| gratings | modulation, across, 4 px | 0.07 (period 4.2) | 0.07 (period 4.2) |
| gratings | modulation, across, 8 px | 0.47 (period 8.5) | 0.47 (period 8.5) |
| gratings | modulation, across, 16 px | 0.83 (period 16.9) | 0.84 (period 16.9) |
| gratings | modulation, down, 2 px | 0.03 (period 80.0) | 0.03 (period 80.0) |
| gratings | modulation, down, 4 px | 0.10 (period 4.2) | 0.11 (period 4.2) |
| gratings | modulation, down, 8 px | 0.39 (period 8.0) | 0.40 (period 8.0) |
| gratings | modulation, down, 16 px | 0.82 (period 16.0) | 0.82 (period 16.0) |
| edges | background | 10.1 | 9.9 |
| edges | outer line, top rows 0, 1, 2 | [101.8, 58.7, 48.4] | [104.0, 60.7, 50.2] |
| edges | outer line, bottom rows 797, 798, 799 | [58.4, 76.7, 119.0] | [59.2, 76.0, 117.1] |
| edges | outer line, left cols 0, 1, 2 | [93.5, 65.6, 54.9] | [93.0, 66.4, 56.8] |
| edges | outer line, right cols 477, 478, 479 | [62.2, 100.1, 160.8] | [60.2, 99.6, 164.5] |
| edges | line 10 in: top rows 9, 10, 11 | [25.9, 25.0, 23.3] | [26.5, 25.0, 23.0] |
| edges | line 10 in: left cols 9, 10, 11 | [28.7, 27.7, 25.7] | [28.0, 26.6, 25.6] |
| checker8 | cell contrast | 0.425 | 0.415 |
| checker8 | mean neighbour difference | 19.7 | 19.7 |
| bars | in the drawn order | **NO**: aqua yellow aqua green magenta red blue blue | **NO**: aqua yellow aqua green magenta red blue blue |
| bars | bars clipped | 0 | 0 |
| bars | chroma of each bar | [[0.292, 0.327, 0.381], [0.493, 0.386, 0.121], [0.003, 0.458, 0.539], [0.005, 0.953, 0.042], [0.438, 0.008, 0.554], [0.862, 0.04, 0.098], [0.004, 0.0, 0.996], [0.032, 0.032, 0.935]] | [[0.293, 0.329, 
| bars | luma of each bar | [163.1, 132.2, 135.4, 131.7, 53.5, 49.1, 16.6, 3.0] | [164.0, 134.2, 135.4, 131.7, 53.7, 50.6, 16.6, 3.2] |
| text | shift against the render (px) | [-3, 4] | [-3, 4] |
| text | correlation with the render | 0.457 | 0.457 |
| corner | mark centre (drawn at 70, 70) | [58.1, 57.8] | [58.3, 57.7] |
| corner | mark area over drawn | 1.28 | 1.32 |

## The DSI host's own patterns (`dsi_pattern`, sha256 `1a105401…`)

Rectified under the same quad: the colour bars are eight bars of about 60 panel px across
the 480-px axis, white, yellow, cyan, green, magenta, red, blue, black; the BER pattern is
eight bands of four levels — black, white and the two greys of the alternating-bit words —
twice; with the generator off the layer shows again. (`dsi-pattern-2026-12-21.jpg`.)

## QR codes from photographs (`qr_static`, sha256 `a1911178…`, 21:01Z, zoom 2.5)

`qr-check.py` on `qr-static-1/`:

| Code | px a module | the photograph, 4000×3000 | a 1920×1440 frame | the page's old 640-px downscale |
| --- | --- | --- | --- | --- |
| v10, L, 271 characters | 7 | decoded, as sent | decoded, as sent | decoded, as sent |
| v13, L, 425 characters | 6 | decoded, as sent | decoded, as sent | decoded, as sent |
| v15, M, 412 characters | 5 | not decoded | not decoded | not decoded |
| v20, L, 858 characters | 4 | not decoded | not decoded | not decoded |
| v20, L | 3 | not decoded | not decoded | not decoded |

(`qr-static-2026-12-21.jpg`.)

## The stream, decoded by the page and held by the recording (`qr-session.sh 3`, 21:41–21:45Z)

`qr_stream` (sha256 `3171f771…`): forty v13 codes, ECC L, alphanumeric mode, 560 data
characters each, at 6 px a module; six rates, drawn in place, then the six again drawn in
the back buffer and swapped at the vertical blank. The firmware's draw of one code:
median 54,339 µs, max 54,794 µs over 972 codes — the same in both modes.

What the page decoded (jsQR at 400 px, `qr-rate.py`; a decode took about 70 ms):

| phase | seconds | codes shown | decoded (all) | unique | unique / shown | decodes a second | data a second | a decode took (ms, median / max) |
|---|---|---|---|---|---|---|---|---|
| qr_inplace_fps2 | 10.5 | 21 | 45 | 22 | 1.05 | 4.3 | 1192 B | 69 / 145 |
| qr_inplace_fps4 | 9.8 | 39 | 41 | 37 | 0.95 | 4.2 | 2159 B | 68 / 85 |
| qr_inplace_fps6 | 10.0 | 60 | 34 | 27 | 0.45 | 3.4 | 1533 B | 68 / 86 |
| qr_inplace_fps8 | 10.4 | 83 | 26 | 19 | 0.23 | 2.5 | 1045 B | 67 / 78 |
| qr_inplace_fps12 | 10.1 | 121 | 14 | 12 | 0.10 | 1.4 | 676 B | 68 / 122 |
| qr_inplace_fps16 | 9.7 | 154 | 13 | 10 | 0.06 | 1.3 | 590 B | 70 / 80 |
| qr_swapped_fps2 | 10.0 | 20 | 50 | 21 | 1.05 | 5.0 | 1193 B | 70 / 126 |
| qr_swapped_fps4 | 10.2 | 41 | 42 | 32 | 0.78 | 4.1 | 1795 B | 70 / 89 |
| qr_swapped_fps6 | 9.7 | 58 | 41 | 33 | 0.57 | 4.2 | 1933 B | 71 / 80 |
| qr_swapped_fps8 | 10.3 | 83 | 42 | 36 | 0.43 | 4.1 | 1987 B | 71 / 83 |
| qr_swapped_fps12 | 9.7 | 116 | 32 | 29 | 0.25 | 3.3 | 1707 B | 71 / 79 |
| qr_swapped_fps16 | 9.3 | 149 | 27 | 22 | 0.15 | 2.9 | 1348 B | 70 / 112 |

the firmware's draw of one code: median 54339 us, max 54794 us over 972 codes

What the recording holds, every frame decoded with zxing-cpp (`qr-tearing.py`; the
recording kept 1980 distinct-time frames in 120 s, 16.5 a second — the page's jsQR was
on the same thread). Blocks 0–5 are the six rates drawn in place, 6–11 the six swapped:

| block | s | frames | decoded | codes seen | a code a second, seen | frames a code | torn frames | dropouts |
|---|---|---|---|---|---|---|---|---|
| 0 | 0 | 165 | 140 | 24 | 2.4 | 5.8 | 19 | 5 |
| 1 | 10 | 165 | 127 | 40 | 4.0 | 3.2 | 36 | 1 |
| 2 | 20 | 165 | 135 | 56 | 5.6 | 2.4 | 29 | 0 |
| 3 | 30 | 165 | 86 | 57 | 5.7 | 1.5 | 78 | 0 |
| 4 | 40 | 165 | 53 | 43 | 4.3 | 1.2 | 106 | 0 |
| 5 | 50 | 165 | 39 | 26 | 2.6 | 1.5 | 123 | 0 |
| 6 | 60 | 165 | 159 | 23 | 2.3 | 6.9 | 5 | 1 |
| 7 | 70 | 165 | 152 | 41 | 4.1 | 3.7 | 12 | 0 |
| 8 | 80 | 165 | 145 | 60 | 6.0 | 2.4 | 19 | 0 |
| 9 | 90 | 165 | 144 | 78 | 7.8 | 1.8 | 21 | 0 |
| 10 | 100 | 165 | 129 | 83 | 8.3 | 1.6 | 33 | 0 |
| 11 | 110 | 160 | 111 | 92 | 9.2 | 1.2 | 49 | 0 |

The same with the phone's native `BarcodeDetector` instead of jsQR (`qr-session.sh 4`, 21:58–22:06Z;
the recording kept 3430 frames, 28.6 a second): the detector took 105 ms a decode and
read fewer of the torn frames; the recording's account agrees —

| block | s | frames | decoded | codes seen | a code a second, seen | frames a code | torn frames | dropouts |
|---|---|---|---|---|---|---|---|---|
| 0 | 0 | 286 | 234 | 29 | 2.9 | 8.1 | 36 | 14 |
| 1 | 10 | 286 | 215 | 41 | 4.1 | 5.2 | 70 | 1 |
| 2 | 20 | 286 | 193 | 61 | 6.1 | 3.2 | 89 | 2 |
| 3 | 30 | 286 | 155 | 79 | 7.9 | 2.0 | 131 | 0 |
| 4 | 40 | 286 | 95 | 84 | 8.4 | 1.1 | 189 | 0 |
| 5 | 50 | 286 | 41 | 41 | 4.1 | 1.0 | 243 | 0 |
| 6 | 60 | 286 | 256 | 22 | 2.2 | 11.6 | 16 | 0 |
| 7 | 70 | 286 | 267 | 41 | 4.1 | 6.5 | 19 | 0 |
| 8 | 80 | 286 | 260 | 62 | 6.2 | 4.2 | 26 | 0 |
| 9 | 90 | 286 | 246 | 82 | 8.2 | 3.0 | 39 | 1 |
| 10 | 100 | 286 | 227 | 119 | 11.9 | 1.9 | 59 | 0 |
| 11 | 110 | 284 | 197 | 147 | 14.7 | 1.3 | 86 | 0 |

In order, five seconds of the recording at 8 codes a second, swapped (frames 95–100 s):
`02 02 02 02 03 03 03 04 04 04 05 05 05 05 05 06 06 06 07 07 07 07 08 08 08 08 09 09 09 10
10 10 10 … 39 39 39 39 00 00 00 00 01 01 01` — every code, three or four frames each, at
most one torn frame between two codes. (`qr-stream-2026-12-21.jpg`: six frames in place at
16 a second, all torn; six swapped at 8 a second, all whole.)

## Draw-to-photon latency (`latency`, sha256 `f1773232…`, 21:50Z, zoom 1)

The board's four user LEDs are in the camera's view at zoom 1 and not at 2.5
(`led_probe`, `leds-in-view-2026-12-21.jpg`). The firmware changes all four LEDs and draws
an eighty-row band at the centre of the panel in the same iteration, four times a second;
the band's draw took 4,505 µs (median), 4,610 µs (max), over 173 flips. `latency.py --led
640,700 --band 940,440,80,320`:

the LED at (640, 700, 16, 16), the band at (940, 440, 80, 320) (video pixels)
157 LED changes, 157 paired with the band's next crossing, 0 unpaired
LED change to the band at half its luminance: mean 38.1 ms, median 42.9, min 4.8, max 76.7, sd 24.0 (a frame is 37 ms)
histogram (from ms: count): 0: 54, 17: 17, 34: 12, 51: 59, 68: 15
the LEDs change before the band is drawn, so this is LED change to photon, the band's own draw included (its time is on the firmware's RTT log).

## What the rig cost to get right, on the day

- A still takes about a second and a half after the host has waited: at four seconds a
  card, every photograph showed the next card.
- The page's `/grab` ignored `zoom` and `ev` until the afternoon: every run before was at
  zoom 1.5 with auto exposure, and white clipped at 255 however long it was held.
- A quad from another zoom read every card off the panel; the mean of the extreme bright
  pixels sat on the line 10 px in; a region from the white card cut off a corner.
- jsQR finds no code in a crop of 500 or 861 px and finds it at 400 and 320: the same
  frame, decoded by zxing-cpp at every scale.
- The page waited for `record === 'on'` where the server sent a boolean, and the recorder
  captured the `<video>` element, which gave it no frames. The recorder's header claims
  1000 frames a second; the frames' timestamps say 16 to 29.
- A cropped yuv420p frame comes out with even dimensions: odd ones read with skewed rows.
- A background chain whose timeout was shorter than its build left the place held; it was
  released under the same name.
