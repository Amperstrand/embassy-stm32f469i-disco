# The camera's rig, measured on the board — 2026-12-26

The calibration report's first half, made by hand: where the panel is in a photograph,
how well that is solved, what it bears, and the fifteen cards measured on five runs of one
camera. The other half — gamma, linearity, the primaries as ratios, tear and PWM — is
[not measured](#not-measured). `tools/panel-cam/calibrate.py`, which
[`docs/panel-cam.md`](../panel-cam.md#the-report) names as the writer of a page like this
one, is not written.

Nobody at the panel. The F469 (NT35510) on ai-legion-small, with the camera the bench has:
an S20 on the `f469-specter-film` seat, a page in its Chrome, 1920×1440 photographs, its
own exposure and white balance for each. One hold on the place, signed
`specter-diy#240~est=8h~optical-hil-qualification`, from 2026-12-25 21:07 local. The
firmware is `panel_bench` as `main` at `4dbd7c8` built it (SHA-256 `f796a5314990e117`) and
the card `calib_card` (`cb419694c007f909`). The photographs, the rigs and the audit's
tables are on the bench under `f469-campaign/evidence/qual-2026-12-25/`, listed by the
`MANIFEST.md` there; they are not in the repository.

## Where the camera stood

A rig serves one place of the camera. The panel's lit rectangle in a photograph, its glow
included, tells the places apart:

| photographs | along the panel's 800 | along its 480 |
|---|---|---|
| 2026-12-21, 4000×3000 | — | 3.4 camera pixels for one of the panel's |
| 2026-12-25, three runs: `v0.2.2` of the panel's crate (the gate's branch), `v0.4.0`, `main` | 951 to 962 | 726 to 735 |
| 2026-12-25, 21:44–21:59 UTC, seventy-five photographs, portrait | 682 to 683 | 491 to 494 |
| 2026-12-26, 03:05 UTC, zoom 1.3 | 1113 | 638 |
| 2026-12-26, 03:16 UTC, zoom 1.0 | 866 | 541 |

## The rigs, solved from the calibration card's markers

| rig | solved from | error | the markers' corners from their squares | `drift` between two solves |
|---|---|---|---|---|
| `rig-z13-1`, `rig-z13-2` | the card at zoom 1.3, three photographs | 0.12, 0.06 px | 3.0 panel px | 0.45 px |
| `rig-z10-1`, `rig-z10-2` | the card at zoom 1.0, three photographs | 0.29, 0.09 px | 3.0, 3.2 panel px | 1.11 px |
| `rig-p2a` | the card on 2026-12-25 at 23:54 UTC | 0.36 px | 2.9 panel px | — |

A rig from the lit region alone (`camcalib.py`) is good to half a pixel by its own
account, and two of them differ by 0.45 per cent in scale over the panel's height
(2026-12-25). It is refused, as it should be, for the seventy-five photographs: a side
cut, a side hidden.

## What the audit says

`panelaudit.py audit`, the same firmware on both sides (`panel_bench`, `f796a5314990e117`),
fifteen cards:

| photographs | verdicts | exit |
|---|---|---|
| zoom 1.3, one rig, a pass against the next | 14 `same`, 1 `undecided` | 0 |
| zoom 1.0 against zoom 1.3, each through its own rig from markers, against its first pass | 11 `same`, 2 `undecided`, 2 `different` | 1 |
| the same, against its second pass | 11 `same`, 2 `undecided`, 2 `different` | 1 |
| zoom 1.3 against the gate corpus: a rig from markers against one from the lit region | 14 `different`, 1 `same` | 1 |
| zoom 1.0 against the gate corpus, the same two kinds | 14 `different`, 1 `same` | 1 |

The two `different` cards are the same in both comparisons: `checker8`, one block at the
panel's edge (6.5 and 7.6 per cent of the panel), and `blue`, flat (10.5 and 10.7 per
cent). What they differ by is not measured. Two kinds of rig do not compare: a rig from
markers against one from the lit region reads `different` on fourteen cards, whatever the
photographs are.

**A rig is looked at before its verdicts are quoted.** `panelrig.py rectify --rig RIG.json
PHOTO.jpg --out CARD.png` lays a photograph on the panel; the card's markers at the corners
and the fifteen cards whole in the frame say the rig is right. On 2026-12-25 a rig solved
from a card photographed two hours after a run of seventy-five — at another place of the
camera — served that whole run: its passes agreed through the one wrong mapping, fifteen
of fifteen `same`, and the rectified cards showed the glow round the panel and its four
LEDs.

## The fifteen cards, measured on five runs

`panelbench.py`, RGB888, one camera:

| measure | `v0.2.2`, 12-25 | `v0.4.0`, 12-25 | `main`, 12-25 | `main`, 12-26, zoom 1.3 | `main`, 12-26, zoom 1.0 |
|---|---|---|---|---|---|
| white, as the camera sees it | 175, 179, 181 | 173, 176, 180 | 173, 178, 181 | 187, 189, 191 | 204, 208, 211 |
| white, chroma | .327 .335 .338 | .327 .333 .340 | .325 .335 .340 | .330 .333 .337 | .327 .334 .339 |
| white, share clipped | 0 | 0 | 0 | 0 | 0.04 |
| red, chroma | .804 .188 .007 | .796 .197 .007 | .801 .192 .007 | .758 .229 .013 | .749 .233 .018 |
| red, share clipped | 0.06 | 0.03 | 0.07 | 0.20 | 0.43 |
| blue, share clipped | 0.08 | 0.06 | 0.06 | 0.25 | 0.51 |
| black, as the camera sees it | 16, 16, 20 | 16, 17, 25 | 15, 16, 21 | 23, 25, 34 | 25, 25, 34 |
| grey axis, monotonic | no: the last step | no: the last step | no: the last step | no: the first step | no: the first step |
| grey axis, gamma the camera sees | 0.37 | 0.38 | 0.36 | 0.52 | 0.52 |
| gratings across, 4 / 8 / 16 px | .157 / .336 / .587 | .110 / .234 / .555 | .127 / .272 / .581 | .161 / .392 / .592 | .168 / .411 / .567 |
| ruler ticks found, x / y | 18 / 20 | 4 / 19 | 12 / 14 | 24 / 40 | 24 / 40 |
| corner mark, drawn at 70, 70 | 72.5, 70.3 | 74.6, 71.3 | 70.9, 65.4 | 68.4, 69.8 | 69.1, 69.9 |
| text, correlation with the render | 0.51 | 0.44 | 0.29 | 0.53 | 0.54 |

What it says:

- **#52–#61 preserved what this camera can see.** `v0.2.2`, which predates them, `v0.4.0`
  and `main` read alike on 2026-12-25: white, black, the primaries' chroma within 0.01,
  the grey axis's gamma, the gratings' modulation.
- **The camera set the rest.** Its exposure rose from day to day — white at 143–152 on
  2026-12-21, 175–181 on the 25th, 187–211 on the 26th — and clipped more. Its white
  balance and exposure moved from photograph to photograph: a ramp's colour ratios differ
  between two runs of one firmware. The grey axis's last step falls by 3 to 6 in every run
  of the 25th, old firmware included: the camera's roll-off near its ceiling. Its first step
  on the 26th sits under a band of glare along the panel's top edge, where the edges card's
  rows 0, 1 and 2 read 213 to 227.
- **A rig from markers finds every tick; one from the lit region finds a half.** 24 of 24
  and 40 of 40 within 2.5 px, where the lit region's rigs, a few pixels out, find 4 to 20.
- **Neither passed nor failed:** the rows the run of 2026-12-21 has as passing — the grey
  axis and the ramps monotonic, the bars in order, the outer one-pixel line — read
  otherwise in all five runs, for the camera's sake. This camera, at these places, cannot
  settle them.

## Not measured

- **The regression re-run as
  [the camera note sets it](../panel-cam.md#first-the-regression-re-run).**
  `panel_bench_565`, `dsi_pattern`, `qr_static`, `qr_stream` and `latency` were not
  flashed. Its acceptance asks for the camera of 2026-12-21, white unclipped at 143–152 and
  3.4 camera pixels for one of the panel's; the bench's camera now stands at 0.85 to 1.5
  and clips.
- **Gamma of the panel, linearity residuals, the primaries as ratios, crosstalk.** The
  gamma above is the camera's tone: 1.01 on 2026-12-21 against 0.37 on the 25th, for one
  firmware.
- **Tear.** Back-to-back DCS reads tear the picture and a single read does not (#15;
  photographed on 2026-12-25); not measured again, and not as a number.
- **PWM, the backlight.** Nothing.
- **`tools/panel-cam/calibrate.py`**, and a golden set of rectified cards in the repository.

## To run it again

    python3 panelrig.py calibrate CARD_PHOTO.jpg --panel 480x800 --run N --out RIG.json
    python3 panelrig.py rectify  --rig RIG.json PHOTO.jpg --out CARD.png
    python3 panelrig.py drift    RIG-A.json RIG-B.json
    python3 panelaudit.py audit  RIG-A.json --run DIR-A --against DIR-B --rig-against RIG-B.json
    python3 panelbench.py DIR --quad RIG.json        # a rig from the lit region alone
