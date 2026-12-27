# The defect cards, through the camera — 2026-12-26

The camera bench's sensitivity test, run as
[`docs/panel-cam.md`](../panel-cam.md#the-defect-cards-and-what-the-camera-saw) sets it: eighteen
cards, fifteen of them with a defect drawn on purpose, each held twelve seconds, photographed,
and judged against the good card and — where the host has one — against the host's own
render of it. **Every card came out as its kind says, at two places of the camera: 36 of 36.**
The three good cards were not found defective, fifteen defects were, and no photograph was
refused.

The board is the F469 (NT35510) on ai-legion-small, flashed with `defect_cards` built from
`panel-cam/optical-hil` at `ae2a3d0` with the gate's branch merged (SHA-256
`a17e5dafdfe3a862cc0b33da554bd6f168c460616dba5d8003e3dc71fb869371`). The camera is the bench's
phone, 1920×1440 frames of its preview, its own exposure and white balance. Two settings,
each with a rig solved from the good card's markers (0.16 px and 0.22 px):

| | A | B |
|---|---|---|
| zoom, exposure compensation | 1.0, −1.5 | 1.2, −1.5 |
| camera pixels for one of the panel's, along its 800 / its 480 | 0.86 / 0.87 | 1.04 / 1.05 |
| pass, UTC | 18:38–18:42 | 18:42–18:46 |
| photographs judged | 25 (one a card, the tearing card 8) | 25 |

The photographs are on the bench under `optical-hil/run2/passA` and `passB`, not in the
repository. The tables without them are
[`defect-cards-A-2026-12-26.json`](defect-cards-A-2026-12-26.json) and
[`defect-cards-B-2026-12-26.json`](defect-cards-B-2026-12-26.json); pass A is in one picture,
[`defect-cards-passA-2026-12-26.jpg`](defect-cards-passA-2026-12-26.jpg), each card laid on
the panel by the rig.

## What pass A saw

| card | to be detected | audit, against the good card | its render's picture | agreement | verdict | what the camera saw |
|---|---|---|---|---|---|---|
| `good` | no | same | same | 0.94 | **NOT DETECTED** | same |
| `shift1` | yes | same | same | 0.94 | **DETECTED** | content 1.04 px right of the good card, drawn 1 px; floor 0.10 px |
| `shift2` | yes | same | same | 0.94 | **DETECTED** | content 1.98 px right of the good card, drawn 2 px; floor 0.10 px |
| `shift5` | yes | same | same | 0.94 | **DETECTED** | content 4.97 px right of the good card, drawn 5 px; floor 0.10 px |
| `blueline` | yes | same | same | 0.94 | **DETECTED** | the first three rows 15.3 levels bluer than the good card's; floor 10.0 |
| `missingrc` | yes | same | same | 0.94 | **DETECTED** | row 240 darker by 2.3%, column 400 by 0.9%; floors 1.0% and 1.0% |
| `cliptext` | yes | different | same | 0.94 | **DETECTED** | where the text is, 55.4 levels from the good card; floor 3.0 |
| `colours` | yes | different | same | 0.97 | **DETECTED** | different; nothing lines up with the golden, however it is moved (agreement -0.17): another picture |
| `mirror` | yes | different | same | 0.93 | **DETECTED** | different; 10 blocks differ, 41.5% of the panel; the largest 324 by 322 at x 80, y 188 |
| `rot180` | yes | different | same | 0.94 | **DETECTED** | different; 2 blocks differ, 63.1% of the panel; the largest 476 by 782 at x 2, y 12 |
| `aspect` | yes | different | same | 0.94 | **DETECTED** | different; 2 blocks differ, 70.0% of the panel; the largest 468 by 788 at x 10, y 6 |
| `blank` | yes | different | different | — | **DETECTED** | different; 3 blocks differ, 49.0% of the panel; the largest 450 by 764 at x 28, y 4 |
| `good2` | no | same | no render | — | **NOT DETECTED** | same |
| `stale` | yes | same | no render | — | **DETECTED** | as the card before: same |
| `qrgood` | yes | different | same | 0.95 | **DETECTED** | decodes the card's text |
| `qrcorrupt` | yes | different | same | 0.95 | **DETECTED** | decodes nothing |
| `tearing` | yes | different | no render | — | **DETECTED** | 8 of 8 photographs torn |
| `good3` | no | same | no render | — | **NOT DETECTED** | same |

## What pass B saw

| card | to be detected | audit, against the good card | its render's picture | agreement | verdict | what the camera saw |
|---|---|---|---|---|---|---|
| `good` | no | same | same | 0.94 | **NOT DETECTED** | same |
| `shift1` | yes | same | same | 0.94 | **DETECTED** | content 1.01 px right of the good card, drawn 1 px; floor 0.07 px |
| `shift2` | yes | same | same | 0.94 | **DETECTED** | content 1.96 px right of the good card, drawn 2 px; floor 0.07 px |
| `shift5` | yes | same | same | 0.94 | **DETECTED** | content 4.96 px right of the good card, drawn 5 px; floor 0.07 px |
| `blueline` | yes | same | same | 0.94 | **DETECTED** | the first three rows 11.2 levels bluer than the good card's; floor 10.0 |
| `missingrc` | yes | same | same | 0.94 | **DETECTED** | row 240 darker by 2.6%, column 400 by 0.7%; floors 1.0% and 1.0% |
| `cliptext` | yes | different | same | 0.93 | **DETECTED** | where the text is, 54.5 levels from the good card; floor 3.0 |
| `colours` | yes | different | same | 0.97 | **DETECTED** | different; nothing lines up with the golden, however it is moved (agreement -0.22): another picture |
| `mirror` | yes | different | same | 0.93 | **DETECTED** | different; 10 blocks differ, 40.8% of the panel; the largest 326 by 332 at x 80, y 178 |
| `rot180` | yes | different | same | 0.93 | **DETECTED** | different; 2 blocks differ, 63.5% of the panel; the largest 476 by 788 at x 2, y 6 |
| `aspect` | yes | different | same | 0.94 | **DETECTED** | different; 2 blocks differ, 67.7% of the panel; the largest 462 by 788 at x 16, y 6 |
| `blank` | yes | different | different | — | **DETECTED** | different; 3 blocks differ, 48.6% of the panel; the largest 446 by 760 at x 32, y 4 |
| `good2` | no | same | no render | — | **NOT DETECTED** | same |
| `stale` | yes | same | no render | — | **DETECTED** | as the card before: same |
| `qrgood` | yes | different | same | 0.95 | **DETECTED** | decodes the card's text |
| `qrcorrupt` | yes | different | same | 0.95 | **DETECTED** | decodes nothing |
| `tearing` | yes | different | no render | — | **DETECTED** | 8 of 8 photographs torn |
| `good3` | no | same | no render | — | **NOT DETECTED** | same |

## The noise it is judged by

A measure means nothing without what the unchanged card does. Three holds of the good card,
twenty photographs each, 0.2 s apart (run 4, 19:06–19:13 UTC):

| | A: 60 photographs over 3.6 minutes | B: 20 photographs of one hold |
|---|---|---|
| the audit, against the first | 60 `same` | 20 `same` |
| where the card sits, σ, x / y | 0.034 / 0.035 px (at most 0.16) | 0.022 / 0.017 px (at most 0.06) |
| the markers' place, at most | 1.17 px | 1.92 px |
| the panel's pixels, noise, median / 95th percentile | 1.3 / 3.9 levels | 1.5 / 4.0 levels |
| sharpness | 60–76 | 78–90 |
| floors, 3σ: `top_blue`, `row_240`, `col_400`, `text_band` | 5.6 levels, 0.15 %, 0.84 %, 2.1 levels | 2.8 levels, 0.21 %, 0.63 %, 1.4 levels |

The floors are 3σ over the photographs that fit, in
[`repeatability-A-2026-12-26.json`](repeatability-A-2026-12-26.json) and
[`repeatability-B-2026-12-26.json`](repeatability-B-2026-12-26.json); a measure is a finding
above its floor. Four have an absolute least as well, for a defect of one pixel is faint on
this camera: a shift above 3σ, the top rows more than 10 levels bluer, a row or a column more
than 1 % darker, the text band more than 3 levels away.

**At zoom 1.2 the camera's white balance moved between the holds.** In run 4 B the first
hold's photographs and the next two differ by 11 levels of red and 3 of blue in the mean
(RGB 105, 99, 102 against 94, 100, 105), each hold steady in itself, and nothing in the
track's settings says so (`et`, `iso` unchanged). That is why B's floors are of one hold,
and why `benchrun.py` now waits after a change of zoom until the picture's mean colour
stands still: two frames two seconds apart, at most 40 s.

## What it means

- **A one-pixel defect is seen.** The card one pixel to the right reads 1.04 and 1.01 px
  right, against a floor of 0.10 and 0.07 px; the top row's blue line reads 15.3 and 11.2
  levels bluer than the good card's top rows; a row and a column that never light read 2.3 %
  and 0.9 % darker (2.6 %, 0.7 %).
- **A picture that is not the card is seen twice over.** The audit finds the photograph
  `different` from the good card however it is moved, and the photograph does not agree with
  the host's render of its own kind where the card is not what the host draws. A card that is
  what it draws — the mirrored, the QR codes — is its render's picture (0.93–0.95) and
  `different` from the good card.
- **A stale screen is caught by its neighbour.** Announced as the card after the QR codes,
  the panel still showed the one before: `same`, photograph to photograph.
- **A tear is caught as a staircase.** Both halves drawn over each other in place, without
  waiting for the scan: all eight photographs at each setting show 38–382 rows split between
  dark and light, where a whole frame has the one line where the halves meet.
- **The three good cards made no false alarm.** Six photographs of the unchanged card over
  3.6 minutes at each place, none found defective.

## What it does not mean

- **It is a comparison against the first good card, not against the truth.** A defect that
  the first photograph already had — one the firmware draws always — is invisible here: the
  card as its render's picture is known only coarse (6×6 cells, agreement 0.94), where a
  line of one pixel is nothing. The absolute check is the calibration card's markers and the
  rig's error, in [`calibration-2026-12-26.md`](calibration-2026-12-26.md).
- **One photograph a card.** The passes were not repeated at one place: the false-alarm rate
  is known from six good photographs, not from sixty. The two places agree card for card.
- **Four cards are judged past the photograph's rules.** `mirror`, `qrgood` and `qrcorrupt`
  are flat pictures, refused as soft or without a lit edge; they are judged because they are
  their own render's picture. The tearing card's halves have no lit edge to the bezel where
  the dark half meets it, and are soft by their own making; it is judged on the photograph's
  frame account alone.
- **The top rows sit under the lamp's glare.** The panel's first three rows read warm in
  every photograph, at both places: 30 levels more red or green than blue, where the card
  draws white. The blue line makes them 11–15 levels bluer than that, not blue. A defect
  smaller than that, on the panel's first row, is not separated from the bench's light by
  this camera.

## To run it again

    python3 benchrun.py follow --elf elhs/defect_cards --tag passA --zoom 1.0 --ev -1.5 --until defect-good3
    python3 benchrun.py follow --elf elhs/defect_cards --tag repA --zoom 1.0 --ev -1.5 --until defect-good3 --many defect-good=20 defect-good2=20 defect-good3=20 --interval 0.2 --settle 1.5
    python3 opticalhil.py repeat --run RUN --tag repA --pattern "*-defect-good*" --rig RIG.json --out RUN/repeat-A.json
    python3 opticalhil.py defects --run RUN/passA --rig RIG.json --noise RUN/repeat-A.json --out RUN/defects-A.json --all
