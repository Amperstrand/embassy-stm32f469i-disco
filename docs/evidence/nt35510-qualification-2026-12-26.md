# The NT35510's qualification cards, on the camera bench — 2026-12-26

The panel crate's hardware evidence, reproduced on the F469 on ai-legion-small with the
bench's phone: what the panel answers over its register reads, what it shows after them,
and what it shows after sleep and wake. **Every read was answered — 1 of 1, 10 of 10, 120
of 120 — and after wake the picture is the one from before, photograph against
photograph.** The picture is `same` in the eleven photographs of the back-to-back reads,
which were taken after the reads had ended: **the tear that #15 photographed on 2026-12-25
is on this build too, and was photographed the same evening** —
[the tear record](nt35510-tear-2026-12-26.md). An earlier version of this page read the
eleven as the tear's absence.

The firmware is this branch, `panel-cam/optical-hil` with the gate's branch
(`gate/nt35510-v0.2.2`) merged: the examples rebuilt at 18:26:56 UTC and flashed one after
the other from 18:48:56 UTC, the camera at zoom 1.0, exposure compensation −1.5. The rig is
solved from the calibration card's markers in the portrait place (`calib_card`, 0.23 px).
The photographs are on the bench under `optical-hil/run3/`, not in the repository; the
RTT logs' read lines are in
[`nt35510-reads-2026-12-26.json`](nt35510-reads-2026-12-26.json) and the photographs of
the dark cards and the picture in one picture,
[`nt35510-cards-2026-12-26.jpg`](nt35510-cards-2026-12-26.jpg).

| example | SHA-256 | run, UTC | RTT | photographs |
|---|---|---|---|---|
| `panel_regs` | `f4f13b64d312e488…` | 18:53:11–18:53:43 | 15 registers read | 1 |
| `read_one` | `f3cfc07438d7d814…` | 18:51:37–18:51:53 | `READONE 0A = 9c 00 00 00` | 2 |
| `read_spaced` | `cf1edbbdaef77c65…` | 18:51:53–18:52:17 | `answered 10 of 10` | 10 |
| `read_with_picture` | `7dae0185338bd365…` | 18:52:17–18:53:11 | 8 rounds × 15 registers, 120 answered, 0 unreadable | 12 |
| `sleep_wake` | `2596ceab17e35533…` | 18:49:08–18:50:53 | 4 holds | 4 |
| `landscape_cards` | `42ae76e743c76d7f…` | 18:50:53–18:51:37 | 2 holds | 2 |

## What the panel answered

Fifteen registers, after `panel_regs`' own initialisation and in every one of the eight
rounds with the picture up:

| register | answer | register | answer |
|---|---|---|---|
| `0x0A` | `9c 00 00 00` | `0x2B` | `00 00 03 1f` |
| `0x0B` | `00` | `0x36` | `00` |
| `0x0C` | `07` | `0x3A` | `77` |
| `0x0D` | `00` | `0x52` | `23` — `7f` with the picture up |
| `0x0E` | `80` | `0x54` | `2c` |
| `0x0F` | `f0` | `0xDA` | `00` |
| `0x2A` | `00 00 01 df` | `0xDB` | `80` |
| | | `0xDC` | `00` |

- **The address window is the whole panel.** `0x2A` ends at `0x1df` (480 columns, 0 to 479)
  and `0x2B` at `0x31f` (800 rows, 0 to 799), from the first read to the last.
- **`0x0A` is `9c` every time:** once on its own, ten times with a pause between the reads,
  and 120 times back to back with the picture up. The spaced reads answered all ten.
- **`0x52` is the one answer that differs between two examples:** `23` as `panel_regs`
  leaves it, `7f` while `read_with_picture` has the picture up, the same in all eight
  rounds. What each writes there was not compared here.

## What the panel showed

The audit compares each photograph with the one before the reads, through the one rig:

| card | photograph | the audit |
|---|---|---|
| `read_one` | after the read | `same` |
| `read_spaced` | 8 during, 1 after | 9 `same` |
| `read_with_picture` | 10 in the hold of the reads, from 8 s in (the eight rounds were over at 6.3 s), 1 after | 11 `same` |
| `sleep_wake` | asleep | `different`: the panel dark, the bench's lamp in it |
| `sleep_wake` | awake, unconfigured | `different`: the panel dark |
| `sleep_wake` | after | `same` as before |

- **The picture after the back-to-back DCS reads is the one from before**, blocks against
  blocks. The eleven photographs say that and no more: the rounds take 6.3 s and the first
  of them was taken 8 s in. Photographed from the first moment, the picture tears for as
  long as each round's reads are in flight and is whole between rounds and after them — on
  this build, which carries `aea97e4`'s portrait porches
  ([the tear record](nt35510-tear-2026-12-26.md), a recording and 48 photographs). What
  the two days differed by was the sampling, not the panel.
- **Wake restores the picture.** Asleep and awake-unconfigured the panel shows nothing but
  the lamp's reflection; configured again, it is the picture from before sleep.

## The photographs' fitness

`opticalhil.py check`, the rules of `capcheck.py` and the edge rule of #83:

| run | fit | refused |
|---|---|---|
| `read-one` | 2 of 2 | — |
| `read-spaced` | 10 of 10 | — |
| `read-with-picture` | 12 of 12 | — |
| `sleep-wake` | 2 of 4 | `asleep` and `awake_unconfigured`: soft (sharpness 3.7 and 3.8, the least this run judges by 4.9), the second without a step to the bezel on one edge |
| `landscape-cards` | 1 of 2 | `gradient`: no step from panel to bezel along two edges |

The two dark cards are refused rightly: a panel that shows nothing has no photograph to
judge by the rules of a lit one. Their verdict is the audit's `different`, not a fitness.
The gradient is refused as the edge rule means it: its edges are unlit where the gradient
ends in black, and an unlit edge cannot bind the camera's place. **The landscape cards have
no render of their own in the repository** — the calibration card's landscape render is
another picture (agreement −0.004) — so `landscape_frame` is known fit and nothing more.

## To run it again

    python3 benchrun.py follow --tag read-with-picture --elf elhs/read_with_picture --zoom 1.0 --ev -1.5 --settle-camera 6 --many read_during=10 --until read_after --max 240   # from 0.1 s in: the reads last 6.3 s
    python3 benchrun.py follow --tag read-spaced --elf elhs/read_spaced --zoom 1.0 --ev -1.5 --settle-camera 6 --settle 2 --many spaced_during=8 --until spaced_after --max 120
    python3 benchrun.py follow --tag sleep-wake --elf elhs/sleep_wake --zoom 1.0 --ev -1.5 --settle-camera 6 --settle 10 --until sw_after --max 200
    python3 benchrun.py follow --tag calib-portrait --elf elhs/calib_card --zoom 1.0 --ev -1.5 --settle-camera 6 --settle 6 --until calib_0 --max 60
    python3 opticalhil.py calibrate --photo RUN/calib-portrait/01-calib_0.jpg --account RUN/calib-portrait/01-calib_0.json --panel 480x800 --run 0 --out RUN/rig-portrait.json
    python3 opticalhil.py check --run RUN/read-with-picture --rig RUN/rig-portrait.json --all --out RUN/read-with-picture/validity.json
    python3 opticalhil.py compare --rig RUN/rig-portrait.json --golden RUN/read-with-picture/01-read_before.jpg --photo RUN/read-with-picture/02-read_during-k1.jpg
