# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- `tools/panel-cam/opticalhil.py`: the optical HIL run as one set of commands — `doctor`,
  `calibrate`, `check` (may a photograph be judged; a run's sharpest raises the bar),
  `expose`, `repeat` (the unchanged card's noise, 3σ floors and the card's place to a
  hundredth of a pixel), `compare`, `three`, `defects` (one line a card, each defect by its
  own measure and the noise floor), `report`. With it the defect cards were run on the
  board at two places of the camera: 36 of 36 verdicts as the cards say, a one-pixel
  shift at 1.01–1.04 px against a 0.07–0.10 px floor, a tear as rows split between dark
  and light (`docs/evidence/defect-cards-2026-12-26.md`).
- `tools/panel-cam/benchrun.py`: `follow --many CARD=N` (many photographs of one hold),
  `fresh=0` asked for as long as the camera has not refreshed the frame, and after a
  change of zoom a wait until the picture's mean colour stands still — the camera's white
  balance moved for a minute and more after one (2026-12-26), and its settings do not say
  so. `index.html` reports that mean colour with every frame; `capcheck.py` judges
  sharpness against the card's own blur and takes a flat or two-tone picture past the
  rules its content explains. A `--many` series is taken from 0.1 s into its hold unless
  `--settle` is given, `interval` is kept between its photographs, and `follow` keeps when
  each `HOLD` line was seen (`holds.json`) and the host's clock before every line of the
  firmware's log: six seconds in, the 6.3 s of #15's reads were missed on 2026-12-26.
  `tests/test_benchrun.py`, `tests/test_opticalhil.py`.
- `init(config)`: `embassy_stm32::init` with the BSP's clock presets, then the chip's
  flash accelerator, which embassy's `init` leaves off.
- `pdm_cic::Decimator`: the microphone's path from the wire to samples, beside the bare
  `Cic`. A second-order CIC by 32, a 41-tap FIR at 39,062.5 Hz that lifts the CIC's droop
  and stops the band that would fold in, every second output kept, and an 18-Hz high-pass.
  Measured through the code on the host, with the CIC alone beside it: flat within
  −0.07 dB from 200 Hz to 8 kHz, where the CIC falls 5.16 dB by 8 kHz; the first band that
  folds in (11.5–27.5 kHz) −50.7 dB down at the worst, where the CIC gives −11.4 dB; an
  offset of 2500 LSB leaves under 1 LSB, where the CIC passes it. The second band that
  folds in (31–47 kHz) is the chain's one soft spot: −23.5 dB, against the CIC's −28.6.
  `mics::Microphones` reads through it.
- `flash::flash_accelerator_on`: the chip's flash accelerator — prefetch, instruction
  cache, data cache — which `embassy_stm32::init` leaves off on every F4 and F7 by writing
  the whole of `FLASH_ACR`. On the board the register read `0x00000005` after `init`.
  Measured on one and the same code (the microphone decimator and its reader): a quarter
  of the core with it off, a sixth with it on. `examples/mics` turns it on and says what
  the register read. The other examples do not yet: a run of the battery with it on comes
  first.
- `pdm-cic/design/fir.py`: the FIR's design, weighted least squares then Q1.15, and its
  `--check`, which CI runs against the constant in the Rust. The designed taps come no
  closer than 0.009 of a tap to a rounding's edge.
- Eight tests in `pdm-cic` for the chain, each holding a number measured through it.

- `tools/panel-cam/tests`: 26 tests of the camera tools without a camera — every measure
  on its own render, and the geometry on photographs made from the renders at known
  places. Run in CI by the `hil-screens` job after it writes the renders.
- `hil-screens::calib`, `examples/calib_card` and `examples/calib_card_landscape`: the
  calibration card, drawn by the panel and solved from a photograph. Four ArUco markers at
  the panel's corners and a fifth naming the run, grey patches, colour bars and gratings.
  `tools/panel-cam/panelrig.py` solves the rig from them with OpenCV's `ArucoDetector` and
  `findHomography`, and says whether a photograph is fit to measure from. On the bench,
  twelve photographs of three runs in both orientations solved, the corners a third of a
  pixel out at worst. The detector reads a marker's cells with `perspectiveRemovePixelPerCell`
  at the card's bits per cell and the adaptive threshold's window at 75; the defaults lost a
  corner marker on two photographs of twelve.
- `tools/panel-cam/gen_aruco.py`: the markers' bit patterns, printed for the card's Rust.
- `tools/panel-cam/panelaudit.py`: the verdict's engine rebuilt on OpenCV's ECC. A
  photograph is found on the one that was right (`findTransformECC`, a bare shift and an
  affine, up a pyramid and once at the panel's own size, from what phase correlation and
  template matching propose), and of the places — the rig as it is among them — the one is
  kept where the least differs; a way along which a card is one colour is left alone and
  named in `free`. On the bench's photographs of 2026-12-25, one rig and one firmware: 33 of
  35 `same` and none `different`, where the engine before found eight `different`. A rig of
  the first kind gains a mask of what the camera sees (`camcalib.py`, from the white card
  against the black). `--tolerance` now counts a piece's true area, so its default is 0.6
  per cent: the limit the old 0.3 named.
- 67 more tests without a camera: 37 of the rig from markers, 28 of the verdict on
  photographs made through a lens (`tests/fakerig.py`), and 2 of the calibration's lit
  outline. The `hil-screens` job of CI runs all ninety-three after it writes the renders, by
  pytest.  `docs/evidence/calibration-2026-12-26.md` has the rigs and the audit measured on the
  board, and what is not measured.

- `examples/read_with_picture`, `read_one` and `read_spaced`: DCS reads with the picture
  up — fifteen registers in eight rounds back to back, one register once, and one register
  ten times a second apart — each between two holds of one framebuffer that nothing
  redraws, so a read that disturbed the stream shows in the second photograph. On the
  board (2026-12-25): 120 of 120 reads answered; nothing of a single read, nor of ten a
  second apart, shows; the back-to-back rounds tear the picture for as long as they run,
  which is the panel's read's own limit (#15).
- `examples/read_cadence`: the round's fifteen registers once at each of seven waits between
  a read and the next — one burst to a `HOLD` line, 22 to 222 ms a read as designed — that
  a recording says where the tear begins (#15). On the board (2026-12-26, evening): torn
  through at 22, 30 and 42 ms a read, not from 62 ms on.
- `tools/panel-cam/teartrace.py`: a recording against the firmware's log. `trace` finds the
  card's arrival in the video, anchors it to the first `HOLD` line of the log, takes the
  whole card as the median of the hold before the first read, and says of each burst of
  the firmware's lines which frames were torn and touched, and for how long the picture was
  gone — as a table and as JSON. Run on the three recordings of the tear record it gives
  their tables again. Its test makes a recording no camera took.
- `examples/sleep_wake`: the panel put to sleep, held dark, woken and configured again,
  with the same picture drawn after. On the board (2026-12-25): the picture comes back
  whole.

### Changed

- Every example and every on-target test starts the chip through
  `embassy_stm32f469i_disco::init(config)`: `embassy_stm32::init`, then the flash accelerator
  on. The one exception is `examples/mics`, whose subject is the register embassy's `init`
  leaves. Until now all of them ran with the accelerator off, each fetch from flash waiting
  the full latency — on the board a quarter of the core more for the microphone decimator and
  its reader (2026-12-24).
- `examples/mics`'s boot self-check feeds the decimator its start-up and reads the chain;
  what it prints is the chain's ("silence 0 loud …").

### Fixed

- The camera tools (`tools/panel-cam`), found by tests on inputs whose truth is known:
  - `panelmeasure.frame_quad` had never read the panel's frame aright — left and top at
    the line 10 px in, right and bottom some 40 px outside it (31 px at the corners on a
    photograph whose corners were known). It reads each line by the centre of its light,
    fits the sides, and returns the corners unrounded: within 0.05 px of the truth at the
    bench's two zooms, blurred and noisy.
  - `panelmeasure.rectify` was rectified by PIL's `Image.transform`, which places a
    magnified line by the fraction of its position: 0.08–0.20 px out at 1.3 times, more
    than a pixel at 3.4 (Pillow 10.2). It resamples exactly now (`panelmeasure.warp`).
  - `panelbench.gratings` took the tallest spectral bin for the period, and a line
    train's harmonics are as tall as its fundamental: `across` at 8 and 16 px read 4.0 on
    the render. The lowest strong peak of which the others are harmonics is taken.

- `mics::SAMPLE_HZ` was twice the rate the board reads: 39,062 for 19,531. The
  decimator keeps one of every two bits on the wire and makes a sample of every
  64 kept bits, so the rate is the microphone's clock over the decimation. It
  is now `Cic::samples_per_second`, which names its unit, and a host test counts
  a second of the microphone's bits through the decimator to 19,531. The board
  had been saying it: on 2026-12-22 `mics` printed "39062 samples a second
  expected" over 19,501–19,531 read, in 1,668 lines. With the fix it prints
  "19531 samples a second expected", and the example warns when the rate it
  reads is more than a twentieth from the one it expects.
- `examples/mics` built its Goertzel bins from that constant, so the bins it
  printed as 250 Hz to 4 kHz answered 125 Hz to 2 kHz. They are 250 Hz to 8 kHz
  now, thirty-two on two lines.

- **Landscape on the NT35510 showed black: the panel answered its registers and drew
  nothing.** The stream was timed with the header's "landscape" macros — the portrait's
  porches exchanged, 420 pixel clocks of blanking to a line and 70 lines to a frame — and
  the panel lights nothing so timed. The porches are the portrait's in both orientations,
  for both panels, as the OTM8009A's header says of it; only the active area turns. And
  with the panel's MADCTL turned (MV), its long axis is its columns: landscape asks for
  CASET 0..799 and RASET 0..479, as ST's and Zephyr's drivers give it. On the board
  (2026-12-25): the landscape cards whole, at 46.5 Hz. `examples/landscape_probe` and
  `landscape_regs` are how it was found: eight interventions one register at a time.

### Documentation

- `docs/evidence/defect-cards-2026-12-26.md`: the camera bench's sensitivity test on the
  board, eighteen cards at two places of the camera, the tables and the noise they are
  judged by.
- `docs/evidence/nt35510-qualification-2026-12-26.md`: the panel crate's qualification
  cards reproduced with the camera — 1, 10 and 120 register reads answered, the address
  window the whole panel, the picture after the back-to-back reads and after wake the one
  from before.
- `docs/evidence/nt35510-tear-2026-12-26.md`: **the tear of #15 photographed on this
  build**, with a clock on it. The eleven photographs of the record above were taken after
  the reads had ended (6.3 s of reads, the first photograph 8 s in). A recording of the
  same ELF shows eight tears, one to a round, 0.29–0.34 s each, exactly the time of the
  round's fifteen reads; whole before, between the rounds and after. `aea97e4`'s porches
  neither made it nor took it away. The same evening's second recording: one read, and ten
  a second apart (`read_one`, `read_spaced`), tear no frame at all at 27 frames a second —
  the tear is a burst's, not a read's. And where it begins, from a third recording of a new
  example: torn through at 22, 30 and 42 ms a read, no burst torn through from 62 ms on —
  single frames touched now and then — and nothing at a second.
- The package job's comment, in ci.yml, names both of the blockers it waits on:
  `nt35510` 0.2.1 on crates.io, and `pdm-cic` 0.1.0 — a path dependency without a version
  since #77. It named one.
- `docs/microphones.md`: the microphone's noise floor through the chain, in silence,
  over fifty-five seconds after its start-up — −93 dBFS a bin, −104 at the quietest, rising
  to −80 at 8 kHz where the second band folds in; 12–24 dB under the bare CIC's from 250 Hz
  to 2 kHz.
- `docs/known-issues.md`: the flash accelerator's entry points at #78, the write-up for
  the upstream report.
- `docs/known-issues.md`: the DSI-reads account stood twice, the second copy
  still telling the reader to wrap each read in a stop and a restart that
  `DsiHostAdapter::read` has done by itself since #48. The second is gone; the
  first says what RM0386 §18.9.4 asks of a read in video mode, and what it does
  not say of a read with no time at all. Two entries that were only elsewhere
  or nowhere: the tearing-effect input, wired and not read (`TESRC` is never
  written); and the one board whose SB6 is open, which is why `MicClock::Timer`
  exists and `MicClock::FromPin` has never run.

## [0.4.0] - 2026-12-23

### Added

- **`PanelDetection`: what the board said when it was asked which panel it
  carries.** `DisplayCtrl::panel_detection()` and `Board::panel_detection()`
  answer `Probed(controller)`, `FellBack { attempts, first_mismatch }` or
  `Forced(controller)`. Until now a detection and a fallback both came back as
  `LcdController::Nt35510` — to the caller and to the battery alike — so the
  battery's suites built with `BoardHint::Auto` passed either way: the silence
  that let a day of unreadable reads go unseen (#67, #69). `detect_panel`
  returns it (it is not re-exported at the crate root; nothing outside the
  crate called it). `hw_diag`, which builds with `Auto`, now asserts a
  read-detected panel and prints how the probe went (`PANELDET …`), so the
  battery goes red on that path too. **On the board** (tree `fae7c5d`, and
  again on the rebased `93f87a3`; 2026-12-23): `hw_diag` 39/39, `PANELDET probed=true controller=NT35510` —
  under `Auto` the panel is detected by a read, the first run to show it since
  #67 fixed the read loop.

### Fixed

- The camera tools (`tools/panel-cam`), found by tests on inputs whose truth is known:
  - `panelmeasure.frame_quad` had never read the panel's frame aright — left and top at
    the line 10 px in, right and bottom some 40 px outside it (31 px at the corners on a
    photograph whose corners were known). It reads each line by the centre of its light,
    fits the sides, and returns the corners unrounded: within 0.05 px of the truth at the
    bench's two zooms, blurred and noisy.
  - `panelmeasure.rectify` was rectified by PIL's `Image.transform`, which places a
    magnified line by the fraction of its position: 0.08–0.20 px out at 1.3 times, more
    than a pixel at 3.4 (Pillow 10.2). It resamples exactly now (`panelmeasure.warp`).
  - `panelbench.gratings` took the tallest spectral bin for the period, and a line
    train's harmonics are as tall as its fundamental: `across` at 8 and 16 px read 4.0 on
    the render. The lowest strong peak of which the others are harmonics is taken.

- `mics::SAMPLE_HZ` was twice the rate the board reads: 39,062 for 19,531. The
  decimator keeps one of every two bits on the wire and makes a sample of every
  64 kept bits, so the rate is the microphone's clock over the decimation. It
  is now `Cic::samples_per_second`, which names its unit, and a host test counts
  a second of the microphone's bits through the decimator to 19,531. The board
  had been saying it: on 2026-12-22 `mics` printed "39062 samples a second
  expected" over 19,501–19,531 read, in 1,668 lines. With the fix it prints
  "19531 samples a second expected", and the example warns when the rate it
  reads is more than a twentieth from the one it expects.
- `examples/mics` built its Goertzel bins from that constant, so the bins it
  printed as 250 Hz to 4 kHz answered 125 Hz to 2 kHz. They are 250 Hz to 8 kHz
  now, thirty-two on two lines.

### Added

- `tools/panel-cam/tests`: 26 tests of the camera tools without a camera — every measure
  on its own render, and the geometry on photographs made from the renders at known
  places. Run in CI by the `hil-screens` job after it writes the renders.

### Documentation

- `docs/microphones.md` says what the speaker test of 2026-12-21 showed. Its
  sixteen bins sat at the floor — at 125 Hz to 2 kHz, not the 1 kHz it named —
  and the volume was never raised: the script set it with `media volume`, not a
  command on this phone (Android 13), and the phone's media volume read 0 of 15
  the next day. The levels it quotes stand; the frequencies are the true ones.
- `docs/PIN-CONSUMPTION.md`: its summary from the package's pins and the code's.
  It totalled 148 pins, 52 of them SDRAM, with no port J; the STM32F469NI has
  159 as embassy-stm32's chip definition lists them, `sdram_init!` names 56,
  27 more carry what the board routes (the microphone pins and PJ2 among them),
  and 76 are free. The document's own rows already summed to 56.

- **The record of DSI reads says what runs have shown, and what they have not.**
  Three places in `AGENTS.md`, the README's known issue and two doc comments
  still read "FAIL — BTA/PHY timing" beside the ledger that says the panel
  answers again (#67). They say now: the register reads answer on the board
  (`panel_regs`, `v0.3.1`); no run shows whether `BoardHint::Auto` detects by
  a read or falls back, because a detection and a fallback both yield NT35510
  and the battery builds without the lines that tell them apart (#69). Found
  in the review of nt35510#6, whose crate docs restate this record.

## [0.3.1] - 2026-12-23

### Added

- `run_hil.sh --rtt LIST`: phase 2 over any examples, each judged by the RTT line
  that proves it ran (`name=REGEX,…`; no commas in a REGEX) — for the examples that
  print no TEST lines: the display examples, the microphones, the register reads.
  With it the battery gains its fifth suite, `panel_regs` (the DCS reads, by their
  proof line), and the examples outside the battery ran on the board on 2026-12-23:
  `display_hybrid`, `display_touch`, `display_touch_rgb565`, `mics` (19,515–19,530
  samples a second), `mics_line` — all passed.
- The bench wrapper sanitises its hold identity (labgrid stores the holder as
  `host/user` and splits it on `/`: a proof line with a slash in it left the place
  acquired and broke the coordinator's `who`, 2026-12-23) and says "released" only
  when a read-back shows the place free.

### Fixed

- **Every DCS read on the board was unreadable — a regression of 2026-12-22, in
  the read loop's exit condition (a37c9a0, in #54), found and fixed on
  2026-12-23.** That change made the loop exit when `GPSR.RCB` was clear and
  the payload FIFO empty. RM0386 §18.15.25: RCB is *Read command busy* — "0:
  No read command on going … set when a read command is issued and cleared
  when the entire response is stored in the FIFO" — and the host issues a
  queued read at the next low-speed period, not when software writes it. So
  right after the write, RCB is clear and the FIFO is empty: the condition
  was already true, and the loop exited before the panel could answer. The
  old condition (a reserved bit) never fired, which was wrong in the other
  direction: it worked. The battery could not see any of it — it forces
  the panel, and Auto-detect's failed probes fall back silently — until
  `panel_regs` ran on the board through the new `--rtt` and every register
  came back `unreadable`. The loop now exits on RCB clearing only after RCB
  has been seen set; on the board the panel answers again — `0A = 9c`
  (manufacturer), `0C = 07`, CASET `0000–01df`, PASET `0000–031f` — and the
  battery is 32/32 with the reads in it. The lesson is the audit's own: a
  fix reasoned from the manual is a hypothesis until the board runs it.

## [0.3.0] - 2026-12-23

### Added

- `DsiPanel`, upstream's trait by shape (embassy-stm32 `main` grew
  `dsihost/panel.rs` with it; the BSP vendors the shape against the pinned
  release, its two divergences — sync init through the BSP's host, and a
  `ltdc_config()` that maps the polarity constants rather than hardcoding —
  documented on the trait for deletion on wave day). `Nt35510Panel` and
  `Otm8009aPanel` implement it; the LTDC and DSI video timing now come from
  the panel's constants alone, in the `LtdcConfiguration` the trait builds —
  one source of truth where there were two hardcoded sets. `DsiColor` joins
  the public API (upstream's enum verbatim) and `DisplayFormat` maps to it.

- The texts of the two licences the manifest names, `LICENSE-MIT` and
  `LICENSE-APACHE`: the package declared `MIT OR Apache-2.0` and shipped
  neither.

- A camera bench (`docs/panel-cam.md`, `tools/panel-cam/`): a page for a phone's
  Chrome that hands the host the camera's photographs, frames of its preview,
  recordings and what it decodes; the host tools that calibrate the rig from
  drawn screens, rectify, measure and report; the bench scripts, each run under a
  signed hold. It exists because there is no photometer at the bench. With it, on
  2026-12-21: the fifteen measuring cards measured in RGB888 and RGB565 (white
  unclipped at 143–152, the grey axis monotonic, the three ramps monotonic, the
  eight bars in their drawn order, the outer one-pixel line seen); the DSI host's
  own colour bars and BER pattern on the panel; QR codes decoded from photographs
  at 6 and 7 px a module and not at 5, 4 or 3; a stream of forty v13 codes at six
  rates, decoded by the page and held by a recording, frame by frame.
- `DisplayCtrl::back_buffer` and `swap_buffers`: a second buffer the size of the
  panel from the SDRAM behind the first, and a swap that points the LTDC layer at
  it with a reload at the next vertical blank. Drawn in place, a stream of QR codes
  at sixteen a second showed the camera a torn frame three times in four; swapped,
  at most one frame in three — the rest being the panel's own scan, which no buffer
  prevents. Eight codes a second is the practical ceiling for a 30-fps camera.
- `FramebufferView::as_rgb888` (`Rgb888View`): RGB888 drawing into an RGB565
  framebuffer, so the screens draw the same in either format.
- `hil-screens::bench`: the measuring cards (white, black, the primaries, a
  sixteen-step grey ramp, three colour ramps, rulers, gratings at 2/4/8/16 px,
  the outer and inset edge lines, an 8-px checkerboard, the bars and text, a
  corner mark), rendered by the host like the screens and tested to fit the panel.
- `hil-screens::qr`: the QR blit — whole pixels a module, a four-module quiet
  zone, a row's neighbouring dark modules as one rectangle — tested on the host.
  The BSP encodes nothing: the codes are the host's (`tools/panel-cam/qr-matrices.py`).
- Examples: `white_card`, `panel_bench`, `panel_bench_565`, `dsi_pattern` (the DSI
  host's own patterns: `DSI_VMCR` bits 16 and 20, which the metapac does not name),
  `qr_static`, `qr_stream`, `led_probe`, `latency`. `latency.rs` measured
  draw-to-photon at the panel's centre on 2026-12-21: LED change to half-luminance,
  mean 38 ms over 157 flips with a 27-fps camera.
- `docs/evidence/camera-bench-2026-12-21.md`: every table of the day's runs, from
  the tools' output, and five images.
- CI: the MSRV job (the library and the host crates built on 1.94.0 —
  `rust-version` was declared but never built on it; rp-hal's msrv job is the
  pattern); `cargo-machete` for unused dependencies (esp-hal runs the same
  action); `cargo-deny` with a `deny.toml` whose licence allow-list is the set
  the dependency graph actually carries and whose one ignored advisory
  (`bare-metal`, unmaintained through `cortex-m` — the pinned March-2026
  embassy set carries it; only the next wave move clears it) says its reason;
  ruff over the bench's Python with a `ruff.toml` (E501/E702 off: this
  repository's Python, like its prose, speaks in long lines) — 24 findings
  fixed with it (unused imports and variables, unsorted imports, trailing
  whitespace, `zip(..., strict=False)` made explicit); and a `changelog.yml`
  that enforces a CHANGELOG entry on every PR (dangoslen/changelog-enforcer,
  as stm32f4xx-hal, stm32-rs and esp-hal run it) — the two commits this
  changelog had missed are what it would have caught.

- `mics`: the three IMP34DT05TR microphones, read as ST's board file wires them — SPI3
  in master receive, TIM4 halving a clock onto PD13, a second-order CIC to 19,531
  samples a second — and `config_180_i2s` (PLLI2S at 45 MHz, a whole division to the
  bit clock). `MicClock::Timer` has TIM4 count its own clock at the bit clock's rate,
  synchronous with the I2S by construction: this bench's board has SB6 open, so the
  bit clock never comes back on PD12 and ST's path gives the microphone no clock. The
  decimator keeps one of every two samples on the wire, because the microphone drives
  its data for half of each clock period and floats for the rest. `docs/microphones.md`.
  Seen on 2026-12-21: 19,531 samples a second; a noise floor of −80 dBFS a bin, the
  64-dB-SNR part's; the phone's vibration motor against the board at −41 dBFS against
  a −67 floor. Not heard: the phone's speaker, which lies face-down and fires away
  from the board. Examples `mics` (the levels and a spectrum over RTT) and `mics_line`
  (the data line pulled, with and without the clock).
- `pdm-cic` gains a second suite, `tests/wire.rs`: the decimator held against
  the wire the IMP34DT05's datasheet describes — Table 6's two microphones
  sharing one, the floating line, densities, saturation, the comb's null at
  the sample rate, the gain — with the spectra measured by a real FFT
  (`microfft`, a dev-dependency of `pdm-cic` now, real-only, one size asked
  for) and every expected number first measured against an independent
  implementation. What it found: the CIC's wrapping arithmetic holds through
  real i32 wraps (the second integrator through six hundred of them, the
  first comb's state through one, the output pinned at full scale
  throughout); a tone at the sample rate is annihilated exactly, not folded;
  the amplitude is the gain comment's to 0.24 per cent; the other microphone
  on a shared wire is not attenuated but absent — its bits never enter the
  decimator, 117 dB down in the heard microphone's own floor; and the path's
  own noise ceiling is 49.5 dB under a first-order microphone model and 43 dB
  under a clamped second-order one, below the part's 64 dB — the "a better
  decimator" debt of `docs/microphones.md`, now with its number.

### Changed

- `DsiPanel`'s polarity constants are the DSI's, as upstream reads them: its
  `DsiHost::set_mode<Panel>` writes them into the host's `LPCR`
  (`ActiveHigh => false` — ST's "DSI_*_ACTIVE_HIGH == 0"), and the board's
  are all three active high (lcd.c L272-L274). #59 had given them the LTDC
  GCR's values (data enable active low), which on wave day would have
  flipped the DSI's data-enable polarity. The constants are now the DSI's
  and flow into `LPCR` through the timing the way upstream's `set_mode`
  does; the LTDC-to-DSI link's polarities — the board's proven GCR values,
  which are a different thing — are hardcoded in `ltdc_config()`'s default,
  as upstream's default hardcodes its own. Register for register the same
  writes as before; board-run the same day (31/31 on the tree before it,
  register-identical).

- The `heapless` dev-dependency moves 0.8 → 0.9 (0.9.4 in the lock — the only
  lock entry that moved). Nine RUSTSEC unsound advisories stand against 0.8.0
  (`cargo deny check advisories`); 0.9.4 clears them all. It is a
  dev-dependency only (the `mics` and `bringup/nt35510_register_probe`
  examples), both of which compile against 0.9; not run on a board — the next
  window owes it.
- The PDM decimator is its own workspace member, `pdm-cic`, and its unit tests run on
  the host in CI (`cargo test -p pdm-cic`): pure logic with no hardware in it — in the
  library, where `test = false`, the tests would never compile (`7d7b2f8`, `94f2587`).
- `cargo update` (66 version changes, 157 → 151 packages, no source change). Of the direct
  dependencies: `embassy-time` 0.5.1 → 0.5.2, `embedded-test` 0.7.1 →
  0.7.3, `defmt` 1.0.1 → 1.2.0, `defmt-rtt` 1.1.0 → 1.3.1, `cortex-m`
  0.7.7 → 0.7.10, `cortex-m-rt` 0.7.5 → 0.7.7, `heapless` 0.9.2 → 0.9.4;
  transitively `embassy-usb-driver` 0.2.1 → 0.2.2 and
  `embassy-time-driver` 0.2.2 → 0.2.3. Every changed package is under an
  MIT, Apache-2.0 or BSD licence (`cargo metadata --locked`, read for
  each). The embassy crates stay on the March 2026 release set — the
  policy and its reason are in `AGENTS.md`, "Key Dependencies". Verified
  as CI runs it (six feature combos, examples, tests linked, clippy, fmt,
  doc); **not run on a board** — the next window owes it.

### Fixed
- `DsiPanel`, upstream's trait by shape (embassy-stm32 `main` grew
  `dsihost/panel.rs` with it; the BSP vendors the shape against the pinned
  release, its two divergences — sync init through the BSP's host, and a
  `ltdc_config()` that maps the polarity constants rather than hardcoding —
  documented on the trait for deletion on wave day). `Nt35510Panel` and
  `Otm8009aPanel` implement it; the LTDC and DSI video timing now come from
  the panel's constants alone, in the `LtdcConfiguration` the trait builds —
  one source of truth where there were two hardcoded sets. `DsiColor` joins
  the public API (upstream's enum verbatim) and `DisplayFormat` maps to it.

- The texts of the two licences the manifest names, `LICENSE-MIT` and
  `LICENSE-APACHE`: the package declared `MIT OR Apache-2.0` and shipped
  neither.

- A camera bench (`docs/panel-cam.md`, `tools/panel-cam/`): a page for a phone's
  Chrome that hands the host the camera's photographs, frames of its preview,
  recordings and what it decodes; the host tools that calibrate the rig from
  drawn screens, rectify, measure and report; the bench scripts, each run under a
  signed hold. It exists because there is no photometer at the bench. With it, on
  2026-12-21: the fifteen measuring cards measured in RGB888 and RGB565 (white
  unclipped at 143–152, the grey axis monotonic, the three ramps monotonic, the
  eight bars in their drawn order, the outer one-pixel line seen); the DSI host's
  own colour bars and BER pattern on the panel; QR codes decoded from photographs
  at 6 and 7 px a module and not at 5, 4 or 3; a stream of forty v13 codes at six
  rates, decoded by the page and held by a recording, frame by frame.
- `DisplayCtrl::back_buffer` and `swap_buffers`: a second buffer the size of the
  panel from the SDRAM behind the first, and a swap that points the LTDC layer at
  it with a reload at the next vertical blank. Drawn in place, a stream of QR codes
  at sixteen a second showed the camera a torn frame three times in four; swapped,
  at most one frame in three — the rest being the panel's own scan, which no buffer
  prevents. Eight codes a second is the practical ceiling for a 30-fps camera.
- `FramebufferView::as_rgb888` (`Rgb888View`): RGB888 drawing into an RGB565
  framebuffer, so the screens draw the same in either format.
- `hil-screens::bench`: the measuring cards (white, black, the primaries, a
  sixteen-step grey ramp, three colour ramps, rulers, gratings at 2/4/8/16 px,
  the outer and inset edge lines, an 8-px checkerboard, the bars and text, a
  corner mark), rendered by the host like the screens and tested to fit the panel.
- `hil-screens::qr`: the QR blit — whole pixels a module, a four-module quiet
  zone, a row's neighbouring dark modules as one rectangle — tested on the host.
  The BSP encodes nothing: the codes are the host's (`tools/panel-cam/qr-matrices.py`).
- Examples: `white_card`, `panel_bench`, `panel_bench_565`, `dsi_pattern` (the DSI
  host's own patterns: `DSI_VMCR` bits 16 and 20, which the metapac does not name),
  `qr_static`, `qr_stream`, `led_probe`, `latency`. `latency.rs` measured
  draw-to-photon at the panel's centre on 2026-12-21: LED change to half-luminance,
  mean 38 ms over 157 flips with a 27-fps camera.
- `docs/evidence/camera-bench-2026-12-21.md`: every table of the day's runs, from
  the tools' output, and five images.
- CI: the MSRV job (the library and the host crates built on 1.94.0 —
  `rust-version` was declared but never built on it; rp-hal's msrv job is the
  pattern); `cargo-machete` for unused dependencies (esp-hal runs the same
  action); `cargo-deny` with a `deny.toml` whose licence allow-list is the set
  the dependency graph actually carries and whose one ignored advisory
  (`bare-metal`, unmaintained through `cortex-m` — the pinned March-2026
  embassy set carries it; only the next wave move clears it) says its reason;
  ruff over the bench's Python with a `ruff.toml` (E501/E702 off: this
  repository's Python, like its prose, speaks in long lines) — 24 findings
  fixed with it (unused imports and variables, unsorted imports, trailing
  whitespace, `zip(..., strict=False)` made explicit); and a `changelog.yml`
  that enforces a CHANGELOG entry on every PR (dangoslen/changelog-enforcer,
  as stm32f4xx-hal, stm32-rs and esp-hal run it) — the two commits this
  changelog had missed are what it would have caught.

- `mics`: the three IMP34DT05TR microphones, read as ST's board file wires them — SPI3
  in master receive, TIM4 halving a clock onto PD13, a second-order CIC to 19,531
  samples a second — and `config_180_i2s` (PLLI2S at 45 MHz, a whole division to the
  bit clock). `MicClock::Timer` has TIM4 count its own clock at the bit clock's rate,
  synchronous with the I2S by construction: this bench's board has SB6 open, so the
  bit clock never comes back on PD12 and ST's path gives the microphone no clock. The
  decimator keeps one of every two samples on the wire, because the microphone drives
  its data for half of each clock period and floats for the rest. `docs/microphones.md`.
  Seen on 2026-12-21: 19,531 samples a second; a noise floor of −80 dBFS a bin, the
  64-dB-SNR part's; the phone's vibration motor against the board at −41 dBFS against
  a −67 floor. Not heard: the phone's speaker, which lies face-down and fires away
  from the board. Examples `mics` (the levels and a spectrum over RTT) and `mics_line`
  (the data line pulled, with and without the clock).
- `pdm-cic` gains a second suite, `tests/wire.rs`: the decimator held against
  the wire the IMP34DT05's datasheet describes — Table 6's two microphones
  sharing one, the floating line, densities, saturation, the comb's null at
  the sample rate, the gain — with the spectra measured by a real FFT
  (`microfft`, a dev-dependency of `pdm-cic` now, real-only, one size asked
  for) and every expected number first measured against an independent
  implementation. What it found: the CIC's wrapping arithmetic holds through
  real i32 wraps (the second integrator through six hundred of them, the
  first comb's state through one, the output pinned at full scale
  throughout); a tone at the sample rate is annihilated exactly, not folded;
  the amplitude is the gain comment's to 0.24 per cent; the other microphone
  on a shared wire is not attenuated but absent — its bits never enter the
  decimator, 117 dB down in the heard microphone's own floor; and the path's
  own noise ceiling is 49.5 dB under a first-order microphone model and 43 dB
  under a clamped second-order one, below the part's 64 dB — the "a better
  decimator" debt of `docs/microphones.md`, now with its number.

### Changed

- `DsiPanel`'s polarity constants are the DSI's, as upstream reads them: its
  `DsiHost::set_mode<Panel>` writes them into the host's `LPCR`
  (`ActiveHigh => false` — ST's "DSI_*_ACTIVE_HIGH == 0"), and the board's
  are all three active high (lcd.c L272-L274). #59 had given them the LTDC
  GCR's values (data enable active low), which on wave day would have
  flipped the DSI's data-enable polarity. The constants are now the DSI's
  and flow into `LPCR` through the timing the way upstream's `set_mode`
  does; the LTDC-to-DSI link's polarities — the board's proven GCR values,
  which are a different thing — are hardcoded in `ltdc_config()`'s default,
  as upstream's default hardcodes its own. Register for register the same
  writes as before; board-run the same day (31/31 on the tree before it,
  register-identical).

- The `heapless` dev-dependency moves 0.8 → 0.9 (0.9.4 in the lock — the only
  lock entry that moved). Nine RUSTSEC unsound advisories stand against 0.8.0
  (`cargo deny check advisories`); 0.9.4 clears them all. It is a
  dev-dependency only (the `mics` and `bringup/nt35510_register_probe`
  examples), both of which compile against 0.9; not run on a board — the next
  window owes it.
- The PDM decimator is its own workspace member, `pdm-cic`, and its unit tests run on
  the host in CI (`cargo test -p pdm-cic`): pure logic with no hardware in it — in the
  library, where `test = false`, the tests would never compile (`7d7b2f8`, `94f2587`).
- `cargo update` (66 version changes, 157 → 151 packages, no source change). Of the direct
  dependencies: `embassy-time` 0.5.1 → 0.5.2, `embedded-test` 0.7.1 →
  0.7.3, `defmt` 1.0.1 → 1.2.0, `defmt-rtt` 1.1.0 → 1.3.1, `cortex-m`
  0.7.7 → 0.7.10, `cortex-m-rt` 0.7.5 → 0.7.7, `heapless` 0.9.2 → 0.9.4;
  transitively `embassy-usb-driver` 0.2.1 → 0.2.2 and
  `embassy-time-driver` 0.2.2 → 0.2.3. Every changed package is under an
  MIT, Apache-2.0 or BSD licence (`cargo metadata --locked`, read for
  each). The embassy crates stay on the March 2026 release set — the
  policy and its reason are in `AGENTS.md`, "Key Dependencies". Verified
  as CI runs it (six feature combos, examples, tests linked, clippy, fmt,
  doc); **not run on a board** — the next window owes it.

### Fixed

- The bench wrapper launched `run_hil.sh` two seconds after acquiring the
  board's place, and the acquire re-attaches the ST-Link — so `run_hil.sh`'s
  `probe-rs list` answered "No debug probe detected" while the probe listed
  a minute later (2026-12-23, the first launch of the day's battery). The
  wrapper now waits for the probe to be visible before it launches, as its
  backup path already did. And `run_hil.sh`'s summary table drew a suite
  skipped by name (`test_visual_interactive`, interactive) in the failure
  colour while the totals and the report file said skipped; it says SKIP.

- CI's `machete` job, red since the audit introduced it (#54, unnoticed
  through #55 — its output was cut off in a truncated watch): cargo-machete
  walks every Cargo.toml in the tree, including `usb-loadtest/`, which was
  neither a workspace member nor excluded. It was right that
  `embassy-sync` is unused there (removed) and wrong about `cortex-m` and
  `cortex-m-rt`: neither is named in the source, but one is the reset
  handler and vector table a no_std binary links and the other the
  critical section the executor runs on — both now in the manifest's
  `[package.metadata.cargo-machete] ignored`, which is what that section
  is for. `usb-loadtest/` is excluded from the workspace and is its own
  workspace root with its lock committed, as #33's comment asked; and the
  root's `.cargo/config.toml` link-arg flags moved from a
  cfg(all(target_arch = "arm")) section onto the eabihf target they were
  always for — cargo concatenates target rustflags from every config on
  the way up, and the cfg section had been riding `defmt.x` and
  `embedded-test.x` into the rig's soft-float builds since December, where
  the linker could not find them. The rig builds again.

- `docs/known-issues.md`'s panel auto-detection workaround still showed the
  pre-0.2.0 `DisplayCtrl::new(p.DSI, p.LTDC, &sdram, …)` — the deprecated
  panicking constructor with the wrong signature and the wrong peripheral
  names, exactly what a reader would paste and then fail to compile. It now
  shows `DisplayCtrl::try_new(framebuffer, p.LTDC, p.DSIHOST, p.PJ2, p.PH7, …)`
  with the SDRAM that owns the framebuffer, as the examples do. Closes #32.

- **The OTM8009A was fed the NT35510's timing.** ST's board file picks the
  timing per detected driver (lcd.c L265-L282), and the OTM8009A's vertical
  timing is VSYNC 1, VBP 15, VFP 16 (stm32-otm8009a/otm8009a.h L147-L149)
  where the NT35510's is 120/150/150 — and its landscape keeps the same
  numbers where the NT35510's swaps. Both panels now carry their own. The
  `ForceOtm8009a` path configures for it from the start; an `Auto` hint that
  detects the OTM8009A reconfigures the timing with the host stopped (the
  read-resync's proven stop/start) before the panel's init. Compile-checked
  only: no OTM8009A has reached this bench (issue #51, with the orientation
  fix of 2026-12-22).

- `run_hil.sh` finds each USB example's port by the VID:PID its own descriptor
  names (`c0de:cafe` for the echo, `16c0:27dd` for the stress), waits for it to
  enumerate, and when nothing answers lists the host's ACM devices by name. It
  took the stress example's VID:PID for every example and fell back to
  `/dev/ttyACM0` whenever that existed: on 2026-12-22 that was the camera
  rig's phone, and the echo check of a working board failed 13 of 13 while
  the stress test passed on the same board a minute later. With the fix, on
  the board: echo 20 of 20, stress 600 packets.

- `run_hil.sh` reads each example's ELF path from cargo's own message
  (`artifact_path`). It guessed `target/<target>/release/examples/…`, and a
  target-dir set anywhere else — `~/.cargo/config.toml` on the bench host
  sets one, as does `CARGO_TARGET_DIR` — failed the RTT and USB phases on
  every suite with "No such file" while cargo had built it elsewhere.
  Phase 1 was not affected: cargo's own runner knows its artifacts.
- Phase 3's `async_cdc_minimal` suite takes an echo check
  (`tests/usb_cdc_echo.py`). It ran `tests/usb_cdc_test.py`, which waits for
  the `TEST` lines a test firmware prints; the example is an echo and prints
  nothing by itself, so the suite could not pass. The echo check sends
  packets of differing sizes and expects `ECHO:` plus the bytes back.
- On the board (2026-12-21, headless, bench-wrapped): with a
  `CARGO_TARGET_DIR` set away from the tree, the full battery — phase 1
  26/26, phase 2 `extensive_hw_test` 22/22, `hw_diag` 38/38,
  `board_blinky` 13 heartbeats, the interactive suite skipped by name,
  phase 3 the echo check 20/20 and the stress suite 600 packets — on the
  lock #43 refreshed. The run before the fix, same hold, failed phases 2
  and 3 on the guess.

- The OTM8009A branch of panel init ignored the `orientation` it was given:
  it hardcoded `Mode::Landscape` with the portrait 480x800 `cols`/`rows`,
  where the crate's own comments say portrait CASET ends at 0x1DF (479) and
  landscape at 0x31F (799) — a landscape MADCTL with portrait GRAM bounds.
  Untestable on this bench (the panel here is the NT35510; the OTM8009A is
  the B01 case from stm32f4xx-hal#843), and compile-checked only. Found by
  the datasheet audit, Part C.4.
- `reset_usb_phy`'s register-block citation said "RM0090 §30" — the wrong
  manual: this chip's is RM0386, and its USB chapter is 35, "Universal
  serial bus (USB OTG_FS/OTG_HS)". The address (0x5000_0000, AHB2) was
  right. Part C.10.
- The `sdram_init!` macro's pin comments labelled PG0/PG1 "Bank address"
  and PG4/PG5 "Data" — the reverse of the board's pin truth (PG0/PG1 are
  A10/A11, PG4/PG5 are BA0/BA1). The wiring was unaffected (embassy's
  positional pin traits make the assignment compile-time correct); Part C.5.
- `run_hil.sh` finds each USB example's port by the VID:PID its own descriptor
  names (`c0de:cafe` for the echo, `16c0:27dd` for the stress), waits for it to
  enumerate, and when nothing answers lists the host's ACM devices by name. It
  took the stress example's VID:PID for every example and fell back to
  `/dev/ttyACM0` whenever that existed: on 2026-12-22 that was the camera
  rig's phone, and the echo check of a working board failed 13 of 13 while
  the stress test passed on the same board a minute later. With the fix, on
  the board: echo 20 of 20, stress 600 packets.

- `panelmeasure.py --help` crashed (`TypeError: %o format`) on a bare `%` in
  an argparse help string ("92% of the frame's top brightness") — argparse
  interpolates help strings, so a literal `%` must be `%%`. Found by running
  `--help` over every bench tool after the ruff pass; the other nine tools
  were clean, and this was the only bare `%` in any help string.
- `run_hil.sh` reads each example's ELF path from cargo's own message
  (`artifact_path`). It guessed `target/<target>/release/examples/…`, and a
  target-dir set anywhere else — `~/.cargo/config.toml` on the bench host
  sets one, as does `CARGO_TARGET_DIR` — failed the RTT and USB phases on
  every suite with "No such file" while cargo had built it elsewhere.
  Phase 1 was not affected: cargo's own runner knows its artifacts.
- Phase 3's `async_cdc_minimal` suite takes an echo check
  (`tests/usb_cdc_echo.py`). It ran `tests/usb_cdc_test.py`, which waits for
  the `TEST` lines a test firmware prints; the example is an echo and prints
  nothing by itself, so the suite could not pass. The echo check sends
  packets of differing sizes and expects `ECHO:` plus the bytes back.
- On the board (2026-12-21, headless, bench-wrapped): with a
  `CARGO_TARGET_DIR` set away from the tree, the full battery — phase 1
  26/26, phase 2 `extensive_hw_test` 22/22, `hw_diag` 38/38,
  `board_blinky` 13 heartbeats, the interactive suite skipped by name,
  phase 3 the echo check 20/20 and the stress suite 600 packets — on the
  lock #43 refreshed. The run before the fix, same hold, failed phases 2
  and 3 on the guess.

### Documentation

- The README's *Hardware* section says what this package is — where the board's
  facts live, once — and points at the handbook's page that maps them, so the
  single source is linked from both ends.

- `AGENTS.md` gains "Merged without a camera": what landed since the camera left
  the bench (2026-12-21) with the battery's proof but not the camera's — the
  camera bench's own tools, the `DsiPanel` refactor, the DSI read's break
  condition, the OTM8009A's three fixes — and #64, the round's runbook.

- `docs/panel-cam.md` gains "When the camera returns": the owner's order of
  2026-12-23 — the regression re-run of the 2026-12-21 battery first, as the
  proof that #52–#61 preserved what was measured; then the calibration report,
  software only — scrcpy for the frames, OpenCV for a lens calibration and
  ArUco tags drawn by the firmware as a self-calibrating target, scipy for
  the tear and PWM spectra, colour-science for the ramps — and what none of
  it buys (absolute luminance; the panel's pixel pitch).

- `docs/research/`: the two reports behind this branch, every claim quoted
  from its source (the org's greatspectations practice): the 2026-12-21
  display-testing survey whose plan the camera bench and the pattern examples
  answer, and the 2026-12-22 BSP audit (CI, workspace layout, examples,
  documentation accuracy, the `DsiPanel` question) whose corrections the doc
  and CI commits of 2026-12-22 apply.
- The accuracy sweep of 2026-12-22 (docs/research/2026-12-22-bsp-audit.md §d, each
  correction with its source there): AGENTS.md's build/run lines, CI prose, phase table
  and architecture map match the tree again (the map had listed 18 example files that
  do not exist and omitted the 11 that do; the phase table said 10 RTT suites where
  `RTT_TESTS` is 4); its pin table no longer double-books SDRAM pads as LTDC/DSI; the
  embassy-stm32 0.6.0 date follows its changelog (2026-03-10); README's example table
  gains the 11 examples it omitted, and both README and AGENTS say RGB888-by-default;
  the mics module doc's clock paragraph says what its constants say (45 MHz, ÷18);
  microphones.md's `Cic::SELECT` is `mics::SELECT`; PIN-CONSUMPTION's usage example
  uses `Board::try_new` (it quoted pre-0.2.0 APIs); known-issues gains the
  DCS-read-in-video-mode section panel-cam.md links to, and its async-BSP snippet
  uses the current API.
- Every example now opens with the same copy-pastable run line in a fenced
  block (`cargo run --release --target thumbv7em-none-eabihf --example NAME`,
  `--features bringup` on the bring-up ones, and the st-flash note on the
  two USB examples, whose deployment the probe breaks). The old headers
  carried more than an old convention: three named examples that do not
  exist (`display_minimal`, `embassy_display_bsp_minimal`,
  `test_clk48_hypothesis`), two baked a `--manifest-path` from another
  machine (`/home/ubuntu/src/embassy-stm32f469i-disco`), and two examples
  (`display_touch`, `display_touch_rgb565`) had no header at all.
- AGENTS.md gains "Merged without a board run (audit/2026-12-22)": the
  ledger of what the audit branch owes the next HIL window — a phase-2 RTT
  pass over the `try_new`-converted display examples, the `heapless` 0.9
  dev-dependency move heard once on the board, and the first GitHub run of
  the new CI jobs.
- `AGENTS.md` "Key Dependencies" is a reading of the lockfile again, and
  names the reader; it had said `embassy-stm32 @ 84444a19` and
  `nt35510 0.1.0`.

- `AGENTS.md` "Key Dependencies" is a reading of the lockfile again, and
  names the reader; it had said `embassy-stm32 @ 84444a19` and
  `nt35510 0.1.0`.

### Deprecated

- `DisplayCtrl::new` and `new_with_orientation`, inherent and on
  `DisplayCtrlCtor`: the panicking constructors, for removal in 0.3. Every
  example now uses `try_new(...).expect("display init")` — the form the
  `Board::try_new` examples already used, and the only form the ecosystem
  offers (embassy main's display entry, `DsiHost::start_panel`, returns
  `Result` and has no panicking variant).

### Removed

- `test-results/` (31 log files) and `tests/__pycache__/*.pyc` from git.
  The logs are the pre-0.2.0 `test_*` examples' output — examples that no
  longer exist — and nothing in the tree references the directory (grep
  finds no mention). The `.pyc` rode along in a commit before
  `__pycache__/` was ignored; a tracked file overrides the ignore. Both
  stay on disk, now ignored like `hil-results/` and `tests/results/`,
  where the current results live.

## [0.2.0] - 2026-05-08

### Added

- `Board::new(p, hint)` ergonomic API: initializes SDRAM, display, touch, LEDs, and user button in one call. Exports `Board`, `Leds`, `UserButton`, `SdramRemainders` (`4992bdf`)
- Board-based examples: `board_blinky`, `board_display`, `board_touch` (`9e56fb8`)
- Generic `TouchCtrl<I2C>` parameterized over any `embedded_hal::i2c::I2c` implementation (`9c6cb06`)
- `EdgeFilter` for FT6X06 phantom-touch rejection with `default_ft6x06()` preset (`6e7f62c`)
- `TouchPoint` derives: `Clone`, `Copy`, `PartialEq`, `Eq`, `Debug`, `Default`, and `Display` (`9c6cb06`)
- `extensive_hw_test` interactive on-device test combining all subsystem tests (39 tests, two-phase) (`5276dd8`)
- CCMRAM result buffer in `extensive_hw_test` for probe-rs readback without RTT (`4e1e4d4`)
- `read_test_results.py` host-side script for reading on-device test results via probe-rs (`4e1e4d4`)
- `embedded-test` on-target HIL test runner (`tests/on_target.rs`) (`aba85eb`)
- `bringup` feature flag for historical bring-up examples in `examples/bringup/` (`8d1adb6`)
- CI feature matrix, clippy gate, doc gate, and package dry-run (`3859374`)
- Clock presets: `config_180()`, `config_168()`, `config_usb_only()` with `SYSCLK_HZ_180`, `SYSCLK_HZ_168` constants (`4278bbd`)
- LTDC register dump and quarter-fill framebuffer diagnostics (`3ebea95`)
- nt35510 dependency updated to v0.2.1 (git rev 49a372c) with derives, docs, defmt feature, new public methods (`91f84ea`)

### Changed

- `SdramCtrl::into_framebuffer(self)` now consumes `self` instead of taking `&self` and returning `&mut`. Use `into_bytes()` on the consumed controller. (`e5d5e8b`)
- `TouchCtrl::get_touch()` returns `Result<Option<TouchPoint>>` (returns `None` when no touch or edge-filtered) instead of `Result<TouchPoint>` (`75e4119`)
- `TouchCtrl::new(i2c)` now takes and stores the I2C instance instead of requiring it per-call (`9c6cb06`)
- `display.rs` split into `sdram.rs`, `dsi.rs`, `ltdc.rs`, `framebuffer.rs`, `panel/`, `display.rs` (`7dfcadb`, `bf9f6fc`, `21e7c3e`, `e5d5e8b`, `a1f1a7b`)
- Build system uses standard `cargo:rustc-link-search` pattern instead of ancestors-walk in build.rs (`f0220b3`)
- Bring-up examples relocated from `examples/` to `examples/bringup/` behind `--features bringup` (`8d1adb6`)
- Migrated all examples from inline PLL config to clock presets (`4278bbd`)

### Removed

- Broad clippy allows (`#![allow(...)]`) from lib.rs; individual warnings fixed instead (`5b3b042`)
- Stub IRQ handlers from examples (`238eec0`)
- Brittle ancestors-walk in build.rs replaced with `cargo:rustc-link-search` (`f0220b3`)

### Fixed

- hw_diag RNG init, timer measurement, DMA stream race (`07e09cd`)
- USB PHY reset added to `async_cdc_minimal` for st-flash re-enumeration (`f856b6e`)
- Clippy warnings in `extensive_hw_test` (`60b2a6f`)

## [0.1.0] - 2026-04-12

### Added

- `TouchError` enum for structured touch controller error handling
- `DisplayInitError` type for display initialization error reporting
- Display orientation support with landscape timing parameters and backward-compatible API (`c3b5f13`)
- `display_test_rgb565` example for RGB565 pixel format verification (`9e1883b`)
- `async_cdc_minimal` example ported from gm65-scanner (`df993e9`)
- `nt35510_hwtest` example for panel hardware verification (`a08abe1`)
- `embassy_display_bsp_minimal` example for minimal BSP display test (`17b2a16`)
- `async_display_test` example (`a260d72`)
- `display_hybrid` example using BSP `DisplayCtrl::new()` in embassy context (`c545d81`)
- `display_minimal` example with standalone DSI/LTDC (`f4c510f`)
- ITM/SWO example and full rustdoc (`a64458f`)
- `read_chip_model()` tests for FT6X06 (`80e287e`)
- Comprehensive docs, known-issues, and cross-references to sync BSP (`b5156e6`)
- 3-way display init comparison (sync vs async vs embassy) (`9aa6c5e`)

### Changed

- Consolidated examples from 29 to 8 dual-purpose examples (`5496d4b`)
- Migrated display examples from Rgb565 to Rgb888 pixel format (`eb2fda3`)
- Updated nt35510 dependency to git rev ea1ac3a (`24c2a9f`)
- Replaced hardcoded panel init commands with nt35510 crate calls (`2eba34b`)
- Replaced raw DSI/LTDC init with embassy DsiHost + Ltdc drivers (`8170db3`)
- Decoupled `defmt` feature from production builds (opt-in only) (`c136f11`)

### Fixed

- Corrected FLASH LENGTH from 1024K to 2048K for STM32F469NIHx (`5d8abb1`)
- Resolved build errors and warnings across diagnostic examples (`e4131af`)
- DSI config alignment with sync HAL and DsiHostAdapter raw read (`72f2357`)
- Rgb888 migration with typed register accessors and DSI timing alignment (`c95444e`)
- CFBLL+7 off-by-one, GCR reserved bit, DCCR black pixel issues (`f54c992`)
- PLLSAI pixel clock derivation and APB2RSTR/AHB1RSTR address corrections (`8ea44b5`, `70d047e`)
- DSI init bugs: VMCR bit positions, DSI timing, LTDC DEN, CMCR LP/HS mode switching (`972998f`)
- USB CDC stability: RTT non-blocking mode, echo cleanup, stress test fixes (`373a9ae`)
- LTDC timing H/V field swap (root cause of fractal noise) (`330d0e5`)
- L1BFCR BF2 constant blending and init reorder to match sync HAL (`0b85a0f`)
- 48 MHz clock enable at 180 MHz via PLLSAI_Q with build.rs for Rust 1.92 (`c136f11`)

## [0.0.1] - 2026-03-01

Initial fork from Amperstrand/embassy-stm32f469i-disco.

### Added

- Display support via DSI/LTDC with NT35510 panel
- SDRAM controller (16 MB via FMC)
- FT6X06 capacitive touch via I2C1
- Basic examples: blink, display_blinky, test_usb_cdc, test_usb_cdc_stress
- Board auto-detection with `BoardHint::Auto` and `BoardHint::ForceNt35510`
