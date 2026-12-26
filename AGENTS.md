# embassy-stm32f469i-disco

Board support package for the STM32F469I-Discovery development board, built on the Embassy async framework.

## Build

```bash
cargo build --target thumbv7em-none-eabihf
cargo build --target thumbv7em-none-eabihf --example board_blinky
cargo build --target thumbv7em-none-eabihf --examples
```

## Run Examples

Most examples require 180MHz PLL (for SDRAM/display). Use probe-rs:

```bash
probe-rs run --chip STM32F469NIHx --example board_display
probe-rs run --chip STM32F469NIHx --example hw_diag
```

USB CDC tests can run at 168 MHz with PLLSAI for display coexistence, or standalone at lower clock. Use `st-flash` — **do NOT use probe-rs during USB testing**:

```bash
./run_usb_tests.sh
```

## HIL Test Runner

`run_hil.sh` is a unified hardware-in-the-loop test runner that executes all three test phases in sequence:

**On the shared bench, always go through the bench wrapper** (`tools/hil/bench.py` — one board, one place: BenchLock FIRST, then the board's place `f469-specter-film` on the canonical coordinator `192.168.13.208:20408`, the hold signed with `LG_USERNAME='<project>#<issue>~est=…'` so `who` names it, and a comment on the place; no backup by default, since a labgrid development board carries nothing of value and the last image stays — `--backup` for the old read-back-and-restore behaviour). The BSP creates no place of its own: the former `bsp-f469-hil` was a per-project place on the retired coordinator `192.168.13.221`, bound to a microfips exporter token the canonical coordinator does not have (found 2026-12-20). Taps and screens are proven here, once, for every project on this BSP's primitives:

```bash
make hil-place        # the board's place exists on the canonical coordinator (read-only)
make test-hil         # bench-wrapped full battery
make test-hil-quick   # phases 1-2 (skips the USB serial phase)
```

Bare `./run_hil.sh` is for when you physically hold the board outside the bench contract. See `tools/hil/README.md`.

| Phase | Method | Tests | Notes |
|-------|--------|-------|-------|
| 1 (hil) | `cargo test --test on_target` | 26 embedded-test | probe-rs, per-test device reset |
| 2 (rtt) | probe-rs flash + RTT capture | 5 suites | `extensive_hw_test`, `hw_diag`, `board_blinky`, `test_visual_interactive`, `panel_regs` (the DCS reads, by their proof line) — `RTT_TESTS` in run_hil.sh; `--rtt LIST` runs any examples instead, each by the line that proves it ran |
| 3 (usb) | st-flash + serial | 2 USB CDC suites | st-flash required, NOT probe-rs |

```bash
./run_hil.sh              # run all phases
./run_hil.sh --skip usb   # skip USB (no board USB needed)
./run_hil.sh --phase hil  # only embedded-test HIL
./run_hil.sh --json       # machine-readable JSON output
./run_hil.sh --list       # list phases and test names
./run_hil.sh --phase rtt --rtt 'display_hybrid=framebuffer color bands drawn,mics=samples/s; raw PDM bits one'   # any examples, each by its proof line (no commas in a REGEX)
```

Exit codes: 0 = all pass, 1 = failures, 2 = prerequisites missing.
Results saved to `hil-results/`. Logs per test in `hil-results/logs_<timestamp>/`.

For CI: use `--json` to get machine-readable output. `--skip usb` avoids the USB serial dependency.

## CI

GitHub Actions runs on push/PR: the library in 6 feature combos (`--lib`; the examples are compiled by the clippy job, at `--all-features`), `cargo fmt`, `cargo clippy -D warnings` (library and every example, twice: all-features, then again with `bringup`), `cargo doc` with `-D warnings`, the host tests of `hil-screens` and `pdm-cic`, the camera tools against the renders and against photographs made from them (`tools/panel-cam/tests`, once `hil-screens`' render example has written the cards), the FIR's design checked against its constant in the Rust (`pdm-cic/design/fir.py --check`), the library and the host crates built on the MSRV (1.94.0), `cargo-machete`, ruff over the bench's Python, and `cargo-deny` (advisories informational, bans/licenses/sources blocking). A second workflow, `changelog.yml`, enforces a CHANGELOG entry on every PR. `cargo package` is gated off (`if: false`) pending the publishes its comment in ci.yml names. Zero warnings required.

## Screens the tests show

`hil-screens/` draws every screen the interactive suites show — `test_visual_interactive`, and the prompts and lists of `extensive_hw_test` — words included. Each function draws one whole screen in one pass and never polls; an example draws once, then only waits (`examples/common/mod.rs`). It exists because a prompt cleared and redrawn inside a 50 ms polling loop flickered on the board on 2026-12-21, in text 1.5 mm tall.

- Checked on the host, in CI: `cargo test -p hil-screens --features std` draws every screen into a target the size of the panel that fails on a pixel outside it (embedded-graphics' `MockDisplay` is 64×64). The X11 `helvB` fonts, through `u8g2-fonts`, are 12 px a character at 18 px: a body line is 36 characters.
- Seen without a board: `cargo run -p hil-screens --features std --example render` writes each screen as a PPM under `hil-screens/target/screens/`.
- Checked on the board, which is where it belongs: whether the panel shows them and the touch reads a finger, with `./run_hil.sh --phase rtt --interactive` (issue #40).

A touch test says what it measured — the target, the tap and the distance, in the RTT log — and waits for the finger to lift before the next round. A person at the panel judges the visual round of `extensive_hw_test` (YES/NO over each pattern); before 2026-12-21 it passed those on a two-second timer.

## Architecture

```
src/
├── lib.rs        — Exports: config_180/168/180_i2s/usb_only, reset_usb_phy, send_with_zlp,
│                   DisplayCtrl, DisplayCtrlCtor, DisplayFormat, DisplayOrientation,
│                   Argb8888, Rgb565, FramebufferView, Rgb888View, DsiHostAdapter, DsiColor,
│                   DsiPanel, Nt35510Panel, Otm8009aPanel, SdramCtrl,
│                   SDRAM_SIZE_BYTES, BoardHint, LcdController, PanelDetection, TouchCtrl, TouchPoint,
│                   TouchError, EdgeFilter, Board, Leds, UserButton, SdramRemainders,
│                   BootTestResults, TestResult, mics
├── board.rs      — Board::try_new: SDRAM, display, touch, LEDs, button, boot BIST
├── bist.rs       — BootTestResults
├── clock.rs      — the clock presets
├── display.rs    — DisplayCtrl, DisplayFormat, back_buffer and swap_buffers
├── dsi.rs        — DsiHostAdapter, configure_dsi_host (the DSI_VMCR pattern bits)
├── framebuffer.rs — FramebufferView, Rgb888View, framebuffer_from_bytes
├── ltdc.rs       — configure_ltdc, configure_ltdc_layer
├── panel/        — DsiPanel (upstream's trait, by shape), Nt35510Panel, Otm8009aPanel,
│                   detect_panel, init_panel, LcdController, BoardHint, PanelDetection
├── mics.rs       — the IMP34DT05 microphones (SPI3 master receive, TIM4 the clock)
├── sdram.rs      — SdramCtrl, sdram_init!
├── touch.rs      — TouchCtrl, EdgeFilter
└── usb.rs        — reset_usb_phy, send_with_zlp, CdcAcmWriter

examples/         — 23 at the top level, 5 more behind --features bringup
├── board_blinky.rs, board_display.rs, board_touch.rs            — the Board API
├── display_hybrid.rs, display_touch.rs, display_touch_rgb565.rs — the DisplayCtrl API
├── extensive_hw_test.rs (~39 tests, two-phase), hw_diag.rs (~39 tests) — the HIL suites
├── test_display_interactive.rs, test_visual_interactive.rs      — interactive diagnostics
├── async_cdc_minimal.rs, test_usb_cdc_stress.rs                 — USB CDC
├── white_card.rs, panel_bench.rs, panel_bench_565.rs, dsi_pattern.rs,
│   qr_static.rs, qr_stream.rs, latency.rs, led_probe.rs        — the camera bench's firmware
├── panel_regs.rs                                                — panel registers read back over DSI
├── mics.rs, mics_line.rs                                        — the microphones
└── bringup/ (raw_dsi_bringup, raw_display_minimal, clk48_hypothesis,
    nt35510_register_probe, sdram_raw) — historical bring-up, unsafe, behind a feature

tests/
├── on_target.rs            — 26 embedded-test cases (probe-rs, per-test device reset)
├── usb_cdc_stress.py       — Host-side USB stress test (pyserial, 600 packets)
├── usb_cdc_test.py         — Host-side USB CDC test monitor (pyserial, parses PASS/FAIL)
├── usb_cdc_echo.py         — Echo check for async_cdc_minimal (sends, expects ECHO: + the bytes)
└── read_test_results.py    — reads on-device results back over probe-rs

Makefile, run_hil.sh   — the bench-wrapped HIL battery (make test-hil, test-hil-quick)
run_tests.sh           — probe-rs based runner (all non-USB tests)
run_usb_tests.sh       — st-flash based runner (USB CDC stress test)
run_usb_cdc_test.sh    — st-flash based runner (USB CDC connectivity test)
```

## Hardware

- MCU: STM32F469NIH6 (ARM Cortex-M4F, 180MHz)
- Display: 480x800 LCD via DSI/LTDC, RGB888 by default (RGB565 optional), NT35510 (or OTM8009A) controller
- SDRAM: 16MB via FMC (IS42S32400F-6BL)
- Touch: FT6X06 capacitive touch via I2C1 (PB8=SCL, PB9=SDA)
- USB: OTG FS (PA11=DM, PA12=DP) — CDC-ACM

## Key Dependencies

What `Cargo.lock` resolves at `main`, read by a tool and never typed from
memory — this section once said `embassy-stm32 @ 84444a19` (upstream
embassy-rs) and `nt35510 0.1.0`, and the manifest said neither. The reader
is `scripts/stack-pins.py` in `Amperstrand/hackathon-tooling` (`--check`
fails when a crate resolves twice or the fleet's locks disagree); the pin
policy, and why the fleet holds the March 2026 embassy release set and not
December's, is that repository's `docs/handbook/stack-pins.md`.

| crate | resolved | why that one |
|---|---|---|
| `embassy-stm32` | 0.6.0 | the newest release (2026-03-10, its changelog); it asks for `embassy-usb-synopsys-otg` 0.3.x and `embassy-usb-driver` 0.2.x |
| `embassy-usb` | 0.6.0 | the newest on that driver line. 0.7.0 (2026-12-07) needs a driver line the released HAL cannot build |
| `embassy-usb-synopsys-otg` | 0.3.3 | |
| `embassy-time` | 0.5.2 | |
| `embassy-executor` | 0.10.0 | dev; the newest |
| `embassy-sync` | 0.8.0 | dev; 0.9.0 belongs to the 0.7 wave |
| `embedded-test` | 0.7.3 | dev; the on-target HIL runner |
| `nt35510` | 0.2.1 | git `Amperstrand/nt35510`, rev `49a372c` = tag `v0.2.1`; crates.io has 0.1.0 only |
| `otm8009a` | 0.1.0 | |
| `stm32-fmc` | 0.4.0 | SDRAM controller |
| `embedded-display-controller` | 0.2.0 | |
| `stm32-metapac` | 21.0.0 | raw peripheral access (ADC, DMA, RNG) |

A refresh inside the release set is a pull request of its own: the
lockfile, CI as below, and a changelog line saying what moved. The move to
the next wave (`embassy-usb` 0.7, with its CCID class) is one move for the
whole fleet, this BSP first and on the board. `usb-loadtest/` is its rig: a
standalone CDC firmware that builds against upstream `main` through
`[patch.crates-io]` and lists the API deltas met on the way
(`usb-loadtest/README.md`; last verified on the board 2026-08-30 — 64 MiB
of CDC round-trips, with the note that the IN-endpoint hang fix of the
archived `Amperstrand/embassy` fork is obsolete on the rewritten driver).
Re-run it when the wave moves.

## Clock Configurations

Use [`config_180()`], [`config_168()`], [`config_usb_only()`] or [`config_180_i2s()`] from `src/clock.rs` — do not manually configure PLL/PLLSAI — and start the chip through `embassy_stm32f469i_disco::init(config)`, which is `embassy_stm32::init` followed by the flash accelerator that embassy's `init` leaves off (`docs/known-issues.md`).

| Config | Sysclk | 48MHz source | USB | RNG | Display | Used by |
|--------|--------|-------------|-----|-----|---------|---------|
| 180MHz | HSE/8 * 360 / 2 | PLLSAI_Q (384/8=48MHz) | YES | YES | PLLSAI_R=54.86MHz | micronuts, gm65-scanner |
| 168MHz | HSE/4 * 168 / 2 | PLL1_Q (168/7=48MHz) | YES | YES | PLLSAI_R=54.86MHz | microfips |
| USB-only | 168MHz | PLL1_Q | YES | YES | NO | USB CDC without display |

**Hardware-verified** (2026-05-07, issue #27): At 180MHz, PLLSAI_Q provides 48MHz via `divq: DIV8`.
`clk48sel = PLLSAI1_Q` routes this to USB/RNG. Embassy writes CK48MSEL to DCKCFGR (correct register).
DCKCFGR2 does not exist on STM32F469 — the "DCKCFGR2 workaround" was a harmless no-op.

## Test Output Format

All test examples output RTT-compatible lines (except `test_usb_cdc` which uses USB CDC serial):
```
TEST <name>: PASS
TEST <name>: FAIL <reason>
SUMMARY: N/M passed
ALL TESTS PASSED
```

`run_tests.sh` parses these for automated pass/fail reporting.
`tests/usb_cdc_test.py` does the same for USB CDC serial output.

## USB CDC Stress Test

The stress test validates USB reliability without debugger interference:

```bash
# Full pipeline: build → flash → reset → stress test
./run_usb_tests.sh

# Individual steps
./run_usb_tests.sh --build-only    # build firmware
./run_usb_tests.sh --flash-only    # flash via st-flash
./run_usb_tests.sh --test-only     # run host-side test (already flashed)
./run_usb_tests.sh --count 1000    # send 1000 packets
./run_usb_tests.sh --find          # auto-detect port by VID:PID

# Standalone host-side script
python3 tests/usb_cdc_stress.py --port /dev/ttyACM0 --count 600
```

Requirements: `st-flash` (stlink-tools), `arm-none-eabi-objcopy`, `pyserial`.

## USB CDC Test

The USB CDC test validates USB init, CDC class creation, and echo functionality. Results are output over USB serial (no probe-rs needed):

```bash
# Build and flash (st-flash, NOT probe-rs)
cargo build --release --target thumbv7em-none-eabihf --example test_usb_cdc
arm-none-eabi-objcopy -O binary target/thumbv7em-none-eabihf/release/examples/test_usb_cdc test.bin
st-flash --connect-under-reset write test.bin 0x08000000
st-flash --connect-under-reset reset
sleep 15

# Run host-side monitor (sends echo data, parses results)
python3 tests/usb_cdc_test.py --port /dev/ttyACM0
```

Tests: `usb_init`, `usb_cdc_init`, `usb_cdc_echo`. The echo test requires the host script to send data — without it, echo times out after 5s (expected FAIL).

## Known-Good Pins

| Commit | Branch | Notes |
|--------|--------|-------|
| `v0.4.0` | `main` | `PanelDetection`: what the board said when it was asked which panel it carries — `Board::panel_detection()` and `DisplayCtrl::panel_detection()`, a detection told from the fallback that looked like it (#72) — and `hw_diag` asserts a read-detected panel (#69). Board-run on `93f87a3`: `hw_diag` 39/39, `PANELDET probed=true controller=NT35510` (Test Date: 2026-12-23, the night). Pin it: `tag = "v0.4.0"`. For any caller on `BoardHint::Auto`, and for the battery: a probe that stops answering fails it now. |
| `v0.3.1` | `main` | The fix of `v0.3.0`'s one regression — every DCS read was unreadable (#67) — with `panel_regs` the battery's fifth suite; board-run 32/32 on `d774058` (Test Date: 2026-12-23, the evening). Pin it: `tag = "v0.3.1"`. Consumers that force the panel are unaffected by the regression and may stay on `v0.3.0`; any that read, or use `BoardHint::Auto`, take `v0.3.1`. |
| `v0.3.0` | `main` | The 2026-12-23 release, and the first tag: the camera bench, the microphones, the datasheet audit, `DsiPanel` (upstream's trait by shape). Board-run the same day, 31/31 through the wrapper, on the candidate tree (Test Date: 2026-12-23). Pin it: `tag = "v0.3.0"`. |
| `40f17e5` | `main` | BSP production pass complete: Board::try_new, EdgeFilter::default, DsiTimeout split, SDRAM soundness, example hygiene. All code changes done; HIL pending. |
| `4278bbd` | `main` | All examples migrated to clock presets, DsiHostCtrlIo casing fix |
| `57c20e3` | `main` | docs: known-good pins, clock config adoption status |
| `a4e58a2` | `main` | bsp-final-quality-pass: fallible framebuffer, BoardHint::Auto wiring, defmt derives, USB MPS assert, doc fixes. **Current HEAD** |
| `07e09cd` | `main` | hw_diag RNG/Timer/DMA fixes (pending HW verification, issue #29) |
| `f856b6e` | `main` | USB PHY reset, clock docs corrected. **Used by micronuts + microfips** |
| `d28c859` | `main` | docs: correct 48MHz clock mechanism (PLLSAI_Q not PLLSAI_P) |
| `cdd9e91` | `main` | Clock presets module, CK48MSEL hypothesis test |
| `151b5ba` | `main` | Embassy deps migrated from git rev to crates.io |
| `e202e9a` | `main` | docs: update AGENTS.md with ITM example, re-exports, known-good pins |
| `a64458f` | `main` | ITM/SWO example, full rustdoc, SdramCtrl/SDRAM_SIZE_BYTES re-export |
| `a50f241` | `main` | Stress firmware stale buffer fix, read_vendor_id/read_chip_model, run_usb_cdc_test.sh |
| `25d5ecb` | `main` | USB CDC test serial output, host-side monitor, clippy fixes |
| `3646aa8` | `main` | Fixed RawDsi::read() register and FIFO flow control |
| `a407fcd` | `feat/hil-tests` | HIL test suite + USART6 UART module. **Used by micronuts firmware** |
| `31b81d4` | `main` | Full test suite, CI, USB stress test, zero warnings |

Pin a release, the newest tag (`v0.4.0`); `main` is where the next one is cut from. The `feat/hil-tests` branch adds HIL test infrastructure but is functionally equivalent for library use.

## Hardware Test Evidence

All testing performed on STM32F469I-Discovery board (B08 revision, NT35510 panel).

### Test Date: 2026-12-20

The BSP's own battery run bench-wrapped, headless, through
`make test-hil-quick` (phases 1-2) on the F469 on ai-legion-small — the
board whose place on the canonical coordinator is `f469-specter-film`,
acquired with an identity comment; nobody at the panel. Report
`hil-results/report_20261220_153507.txt` at commit `2707321`.

| Suite | Result | Tests | Notes |
|-------------|--------|-------|-------|
| **Phase 1: embedded-test (`on_target`, probe-rs)** | PASS | 26/26 | cargo: `test result: ok. 26 passed; 0 failed` in 9.65 s |
| **hw_diag** (RTT) | PASS | 38/38 | `SUMMARY: 38/38 passed`, `ALL TESTS PASSED` — LEDs, GPIO, timers, RNG, ADC, UART, DMA, SDRAM, display, touch |
| **extensive_hw_test** (RTT) | PASS (automated) | 22/22 | Its visual phase draws a pattern and waits for a person to confirm the panel; headless, the run stops there (`--interactive` to run it with a person) |
| **board_blinky** (RTT) | PASS | 13 heartbeats | `blink 0..12`: the example never summarises, it owes its heartbeat |
| **test_visual_interactive** | SKIP | — | Interactive display+touch; needs a person at the panel (`--interactive`) |

Not run: Phase 3 (USB CDC; the wrapper was asked to skip it), anything a
person must confirm with their eyes, and the BSP's evidence below from
2026-03 remains the last record of the interactive suites.

What the run found in the harness itself, fixed in the same change: with
two debug probes on the host, probe-rs could not choose one and the
battery reported `[PASS] (0/0)` and `ALL TESTS PASSED` with nothing run;
the wrapper now resolves the probe from the board's place, and a suite
passes only if it ran.

### Test Date: 2026-12-21

The run that PR #43's lock owed, and the full battery with the USB phase
— the first time phase 3 ran on this board under the wrapper. Nobody at
the panel; three holds on `f469-specter-film`, signed
`embassy-stm32f469i-disco#43~est=…`, each released by the wrapper on
exit. Tree `41d1026`–`e9bd116` (the lock of #43 with the runner fixes of
#44). Report `hil-results/report_20261221_001201.txt` (with the board run
of the fixed runner), logs `logs_20261221_001201`, `…_001835`.

| Phase | Result | Tests | Notes |
|-------------|--------|-------|-------|
| **Phase 1: embedded-test (`on_target`, probe-rs)** | PASS | 26/26 | on the refreshed lock (#43) |
| **Phase 2 (RTT)** `extensive_hw_test` | PASS | 22/22 | |
| **Phase 2 (RTT)** `hw_diag` | PASS | 38/38 | LEDs, GPIO, timers, RNG, ADC, UART, DMA, SDRAM, display, touch |
| **Phase 2 (RTT)** `board_blinky` | PASS | 13 heartbeats | |
| **Phase 2 (RTT)** `test_visual_interactive` | SKIP | — | needs a person at the panel (#40) |
| **Phase 3 (USB)** `async_cdc_minimal`, the echo check | PASS | 20/20 | st-flash, then the CDC cable |
| **Phase 3 (USB)** `test_usb_cdc_stress` | PASS | 600 packets in 1.5 s | |

What the run found in the harness itself, fixed in #44: the runner
guessed each ELF under `./target/` and, under a `CARGO_TARGET_DIR` set
elsewhere (as `~/.cargo/config.toml` sets one on the bench host), phases
2 and 3 failed every suite with "No such file" after a good build — the
first run of the night, on the unfixed runner, is that failure; and the
echo example was paired with a script that waits for a test firmware's
`TEST` lines.

Not run: anything a person must judge with eyes or a finger (#40).

### Test Date: 2026-12-21 (the unattended evening) — the camera bench

Nobody at the panel; an S20 on the `f469-specter-film` seat with a page in its
Chrome, every session under a signed hold (`panel-bench~est=…`, released by the
wrapper). What the camera can and cannot say is in [`docs/panel-cam.md`](docs/panel-cam.md);
every table of these runs is in
[`docs/evidence/camera-bench-2026-12-21.md`](docs/evidence/camera-bench-2026-12-21.md).

| What | Seen | firmware |
|-------------|------|---------|
| The fifteen measuring cards, RGB888 and RGB565 | white 143–152 as the camera sees it, nothing clipped; the grey axis and the three colour ramps monotonic; the eight bars in their drawn order; the outer one-pixel line on row 0 | `panel_bench`, `panel_bench_565` |
| The DSI host's own patterns | eight bars in the standard order; the BER pattern's four levels; the layer again when off | `dsi_pattern` |
| QR from photographs | v10 at 7 px and v13 at 6 px a module decoded as sent; v15 at 5, v20 at 4 and 3 not | `qr_static` |
| A stream of forty v13 codes | swapped at the vertical blank, 78 of 80 codes seen at 8 a second and 91 of 160 at 16; drawn in place, 58 of 80 and 33 of 160 | `qr_stream` |
| Draw-to-photon at the centre | LED change to half-luminance, mean 38 ms over 157 flips (a 27-fps camera) | `latency` |
| The microphones | 19,531 samples a second; noise floor −80 dBFS a bin; the phone's vibration motor against the board at −41 dBFS against a −67 floor. Not heard: the phone's speaker (face-down on the board). SB6 is open on this board: ST's clock path is dead, TIM4 clocks the microphone itself ([`docs/microphones.md`](docs/microphones.md)) | `mics`, `mics_line` |

Not measured: the panel at its pixel pitch (the camera has 3.4 pixels to the panel's one);
an absolute colour or luminance; the fork's runner on the reviewed crate.

### Test Date: 2026-12-22 — the full battery on the stack of #50

Nobody at the panel; one hold on `f469-specter-film` through `tools/hil/bench.py`,
signed `embassy-stm32f469i-disco#50~est=45m~run_hil (all phases)`, released by the
wrapper. Tree `94f2587` (#46 → #49 → #50). Reports
`hil-results/report_20261222_091653.txt` (the battery) and
`hil-results/report_20261222_164100.txt` (the USB phase, again).

| Phase | Result | Tests | Notes |
|-------------|--------|-------|-------|
| **Phase 1: embedded-test (`on_target`, probe-rs)** | PASS | 26/26 | |
| **Phase 2 (RTT)** `extensive_hw_test` | PASS | 22/22 | |
| **Phase 2 (RTT)** `hw_diag` | PASS | 38/38 | |
| **Phase 2 (RTT)** `board_blinky` | PASS | | |
| **Phase 2 (RTT)** `test_visual_interactive` | SKIP | — | needs a person at the panel |
| **Phase 3 (USB)** `async_cdc_minimal`, the echo check | PASS **on the second run** | 20/20 | the first run talked to the phone — see below |
| **Phase 3 (USB)** `test_usb_cdc_stress` | PASS | 600 packets | |

What the first run found in the harness: the USB phase chose `/dev/ttyACM0`
because it existed, and on this bench that is the camera rig's phone (its adb
interface, which answers `ERROR` to junk). The echo check failed 13 of 13
against a working board while the stress test, whose VID:PID the search did
match, passed on the same board. The runner now finds each example's port by
the VID:PID its own descriptor names and names the host's ACM devices when
nothing answers; the numbers quoted above are the second run's.

Not run: anything a person must judge with eyes or a finger.

### Test Date: 2026-12-23 — the battery on the DsiPanel tree, through the wrapper

Nobody at the panel; one hold on `f469-specter-film` through `tools/hil/bench.py`,
signed `embassy-stm32f469i-disco#51~est=45m~run_hil (all phases)`, released by the
wrapper. Tree `68dd040` (= `main` at `62019c0`: the stack of #52–#59, the datasheet
audit's fixes and the `DsiPanel` alignment). Report `hil-results/report_20261223_113955.txt`.

| Phase | Result | Tests | Notes |
|-------------|--------|-------|-------|
| **Phase 1: embedded-test (`on_target`, probe-rs)** | PASS | 26/26 | |
| **Phase 2 (RTT)** `extensive_hw_test` | PASS | 21/21 automated | its visual phase needs a person (`--interactive`) |
| **Phase 2 (RTT)** `hw_diag` | PASS | 38/38 | LEDs, GPIO, timers, RNG, ADC, UART, DMA, SDRAM, display, touch — the display brought up through the `DsiPanel` path |
| **Phase 2 (RTT)** `board_blinky` | PASS | | |
| **Phase 2 (RTT)** `test_visual_interactive` | SKIP | — | needs a person at the panel (#40) |
| **Phase 3 (USB)** `async_cdc_minimal`, the echo check | PASS | 20/20 | on `/dev/ttyACM3`, by the example's own VID:PID |
| **Phase 3 (USB)** `test_usb_cdc_stress` | PASS | 599 packets | 150+150+150+149, every one OK |

**Run again at 11:51 on `0454399` — the 0.3.0 candidate, which adds #60–#62 (the harness
fixes, the polarity-constants correction, the camera plan): 31/31 again, the same phases
and counts, the skipped suite now drawn SKIP.** Report `hil-results/report_20261223_115152.txt`.
The release commit changes only the version, the changelog's header and this record.

**The evening — the examples outside the battery, and a regression found.** Through
the wrapper again, with `run_hil.sh --rtt` (new): `display_hybrid`
("framebuffer color bands drawn"), `display_touch` and `display_touch_rgb565`
("init touch"), `mics` (19,515–19,530 samples a second; the wire 455–472 ones a
thousand), `mics_line` (PD6's counts) — all passed on `b3c6ef6`. `panel_regs`
failed: **every DCS register unreadable** — the read loop's exit condition of
2026-12-22 (a37c9a0) fired before the panel could answer. Fixed forward (the loop
exits on RCB clearing only after RCB was seen set), and the battery re-run on the
fixed tree `d774058`: **32/32, with `panel_regs` its fifth suite** — the panel answering
`0A = 9c`, `0C = 07` (the NT35510's IDs), CASET `0000–01df`, PASET `0000–031f`.
The same evening's second harness lesson: a hold identity with a slash in it
labgrid cannot split back, so a release crashed, the wrapper said "released", and
the place stayed taken — the wrapper sanitises the identity now and says
"released" only on a read-back that shows the place free.

The whole battery ran in two minutes and fourteen seconds. What the run found in the
harness, fixed in the same change: the wrapper resolved the board's ST-Link from the
place and launched `run_hil.sh` two seconds after the acquire, and the acquire
re-attaches the ST-Link (it leaves the local bus and comes back through the place), so
`run_hil.sh`'s first act — `probe-rs list` — answered "No debug probe detected" while
the probe listed a minute later; the wrapper now waits for the probe to be visible
before it launches, as its backup path already did. And the summary table drew a suite
skipped by name in the failure colour while its totals and the report file said
skipped; it now says SKIP.

What this pays of the "Merged without a board run" ledger: the RTT phases ran over
`hw_diag` on the converted tree and the USB phase over `async_cdc_minimal`; the `CI`
jobs' first runs are green since #56. Still owed a board: the `display_hybrid`,
`display_touch`, `display_touch_rgb565` and `test_display_interactive` examples (none
is in the battery), the `bringup/nt35510_register_probe`, the mics examples' spectrum
on `heapless` 0.9, and everything that reaches the OTM8009A (which needs the B01
board as well) — issue #51.

Not run: anything a person must judge with eyes or a finger (#40); the camera was not
on the bench.

### Test Date: 2026-12-23 (the night) — the probe under `Auto`, seen

Nobody at the panel; one hold on `f469-specter-film` through `tools/hil/bench.py`,
signed `embassy-stm32f469i-disco#69~est=45m~run_hil --skip usb`, released by the
wrapper. Tree `fae7c5d` (`v0.3.1` + #69); report `hil-results/report_20261223_223101.txt`. **Run
again on the rebased tree `93f87a3`** (`main` at `1a95954`, with #71's microphone fix,
plus this change): the same — `hw_diag` 39/39, `PANELDET probed=true controller=NT35510`;
report `hil-results/report_20261223_223835.txt`.

| Phase | Result | Tests | Notes |
|-------------|--------|-------|-------|
| **Phase 1: embedded-test (`on_target`)** | PASS | 26/26 | |
| **Phase 2 (RTT)** `extensive_hw_test` | PASS | 21/21 automated | its visual phase needs a person |
| **Phase 2 (RTT)** `hw_diag` | PASS | **39/39** | the new `Panel Detected By Read`: `PANELDET probed=true controller=NT35510` — under `BoardHint::Auto` the panel is detected **by a read** |
| **Phase 2 (RTT)** `board_blinky` | PASS | | built with `Auto` too |
| **Phase 2 (RTT)** `panel_regs` | PASS | 1/1 | |

Phase 3 (USB) was skipped: nothing in the change touches it.

This answers the question #69 was filed for, and it could not be answered
before because nothing could see it: a detection and a fallback both came back
as `LcdController::Nt35510`, and the lines that told them apart were compiled
out of the battery. The crate's `probe()` is another call from `panel_regs`'
register reads — the same host, the same read loop — and this is the first run
to show it answering since the loop was fixed in #67.

### Test Date: 2026-12-24 — the battery on `main`, and once more with the flash accelerator on

Nobody at the panel; two holds on `f469-specter-film`, each through `tools/hil/bench.py`,
signed `#77~…` and `#78~…`, each released by the wrapper. First `main` at `091b951` (after
#71, #75, #77 and #79), then the tree that starts every example and on-target test through
`embassy_stm32f469i_disco::init` — embassy's `init`, then the flash accelerator that embassy's
leaves off (#78). Reports `hil-results/report_20261224_052935.txt` and
`hil-results/report_20261224_053410.txt`, the second taken from a worktree.

| Phase | `main`, `091b951` | the accelerator on, `e9c2b22` |
|---|---|---|
| **Phase 1: embedded-test (`on_target`, probe-rs)** | PASS, 26/26 | PASS, 26/26 |
| **Phase 2 (RTT)** `extensive_hw_test` | PASS | PASS |
| **Phase 2 (RTT)** `hw_diag` | PASS, 39/39 | PASS, 39/39 |
| **Phase 2 (RTT)** `board_blinky` | PASS | PASS |
| **Phase 2 (RTT)** `test_visual_interactive` | SKIP — needs a person | SKIP — needs a person |
| **Phase 2 (RTT)** `panel_regs` | PASS | PASS |
| **Phase 3 (USB)** `async_cdc_minimal`, the echo check | PASS, 20/20 | PASS, 20/20 |
| **Phase 3 (USB)** `test_usb_cdc_stress` | PASS, 600/600 | PASS, 600/600 |

What the second run shows: with the accelerator on, the display, the touch, the panel's
registers over DSI, the USB in both its examples and every embedded test read as they read
without it. What it does not: how the panel *looks* with it (no camera, no person), and any
timing read to the millisecond — the two runs' durations are the runner's, not a measure.

The same day, on the microphone example, the accelerator was measured rather than only run:
`FLASH_ACR` `0x00000005` after embassy's `init`; the decimator's reader busy 32 ms of 131
without it and 20–22 with ([`docs/microphones.md`](docs/microphones.md), "What it costs").

### Test Date: 2026-12-26 — the camera's rig, from markers, and the audit

Nobody at the panel; one hold on `f469-specter-film`, signed
`specter-diy#240~est=8h~optical-hil-qualification`, taken 2026-12-25 21:07 local and released
at the end of the session. Firmware `panel_bench` as `main` at `4dbd7c8` built it, and the
card `calib_card`. The whole record is
[`docs/evidence/calibration-2026-12-26.md`](docs/evidence/calibration-2026-12-26.md).

| What | Seen |
|---|---|
| A rig solved from the card's markers | two places of the camera (zoom 1.0 and 1.3), 0.06 to 0.29 px out; every ruler tick found |
| The audit at one place | a pass against the next: 14 `same`, 1 `undecided` |
| The audit across two places, each run through its own rig | 11 `same`, 2 `undecided`, 2 `different` |
| The audit, a rig from markers against one from the lit region | 14 `different`: two kinds of rig do not compare |
| The fifteen cards on five runs, three firmware versions | no difference between the firmware that this camera can see; the grey axis, the ramps and the bars read otherwise than on 2026-12-21, for the camera's sake |

Not run: the regression re-run as the camera note sets it (`panel_bench_565`, `dsi_pattern`,
`qr_static`, `qr_stream`, `latency`) — the camera stands at 0.85 to 1.5 camera pixels for
one of the panel's; gamma, the primaries as ratios, tear as a number, PWM.

### Test Date: 2026-12-26, later — the defect cards, and the panel's qualification cards

Nobody at the panel; the same seat under the session that followed. Firmware from this
branch with the gate's branch merged: `defect_cards` (SHA-256 `a17e5daf…`), and the
examples `panel_regs`, `read_one`, `read_spaced`, `read_with_picture`, `sleep_wake` and
`landscape_cards`, rebuilt and flashed one after the other. The camera at zoom 1.0 and
1.2, exposure compensation −1.5, a rig from the good card's markers at each. The records
are [`docs/evidence/defect-cards-2026-12-26.md`](docs/evidence/defect-cards-2026-12-26.md)
and [`docs/evidence/nt35510-qualification-2026-12-26.md`](docs/evidence/nt35510-qualification-2026-12-26.md).

| What | Seen |
|---|---|
| The defect cards, eighteen, at two places of the camera | 36 of 36 verdicts as the cards say |
| A card one, two, five pixels to the right | 1.01–1.04, 1.96–1.98, 4.96–4.97 px; the floor 0.07–0.10 px |
| A line of blue on the first row; a row and a column that never light | 11–15 levels bluer; 0.7–2.6 % darker |
| A stale screen; a torn one | the card before it; 8 of 8 photographs torn at each place, 38–382 rows split |
| The good card, three holds | never found defective; its place σ 0.02–0.035 px over twenty photographs a hold |
| Register reads, alone, spaced, back to back with a picture up | 1 of 1, 10 of 10, 120 of 120 answered; `0x0A` = `9c` every time; the window `0..479`, `0..799` |
| The picture after the back-to-back reads | 11 photographs `same` as before — taken after the reads had ended (6.3 s of reads, the first photograph 8 s in) |
| The picture while the back-to-back reads run | **torn, on this build**: a recording and 48 photographs from the hold's first moment (2026-12-26, evening) — eight tears, one to a round, 0.29–0.34 s each, the time of the round's fifteen reads; whole before, between rounds and after. `docs/evidence/nt35510-tear-2026-12-26.md`. The morning's "not seen again" was a sampling fault: `follow` waited 8 s into a hold whose event lasts 6.3 s; `--many` now photographs from 0.1 s in |
| One read, and ten a second apart, with the picture up | no frame torn in a 27-frames-a-second recording (0 of 121, 0 of 351; every read's line on the host's clock): the tear is a burst's |
| Where the tear begins (`read_cadence`, 2026-12-26, evening) | fifteen reads at 22, 30, 42, 62, 82, 122, 222 ms a read as designed, one recording at 30 frames a second: torn through at 22, 30 and 42 ms (10 of 10, 14 of 16, 8 of 17); no burst torn through from 62 ms on (single frames touched); whole in every pause. The line is between 42 and 62 ms for this camera; the host's clock on that run moved in 104 ms steps |
| Sleep and wake | asleep and awake-unconfigured the panel dark; after, `same` as before |

Not run: the defect cards repeated at one place (the false-alarm rate is from six good
photographs); the landscape cards against a render of their own (there is none); anything
at the panel's pixel pitch beyond *that a one-pixel defect is there*.

### Test Date: 2026-03-26

Testing performed by the **micronuts** firmware (Amperstrand/micronuts), which depends on this BSP for display, SDRAM, and touch initialization. The BSP's own test suite is built but not yet run independently on hardware.

| Subsystem | Status | Evidence | Notes |
|-----------|--------|----------|-------|
| **SDRAM** | PASS | Write/read 4096 u16 pattern verified | 16MB FMC, IS42S32400F-6BL. micronuts uses 768KB for framebuffer + 128KB heap |
| **Display (DSI/LTDC)** | PASS | Green fill + readback verified (384000 pixels) | NT35510 via DSI burst video mode, 480x800 RGB565. Boot splash animation, QR code rendering all verified |
| **Touch (FT6X06)** | PASS | Touch detected at x=258,y=382 and x=313,y=277 | I2C1 at PB8/PB9. Phantom touches at screen edges filtered with 3px margin |
| **USB CDC** | PASS | 600/600 stress test at 504 cmds/sec | embassy-usb @ 84444a19. probe-rs breaks USB enumeration — do NOT attach probe-rs during USB testing |
| **RNG** | PASS | 166 unique values in 256 bytes | SHA-256 conditioned before use |
| **Heap** | PASS | 1024 byte alloc + pattern verified | 128KB heap in SDRAM at offset 768KB |

### Test Date: 2026-03-29

BSP's own test suite run independently on hardware via probe-rs.

| Test Example | Result | Tests | Notes |
|-------------|--------|-------|-------|
| **test_led** | PASS | 16/16 | All 4 LEDs, patterns, toggle stress |
| **test_gpio** | PASS | 5/5 | PA0 input, stability, multi-port, async toggle |
| **test_async_timer** | PASS | 10/10 | Timer, Ticker, select, Signal, PWM, DWT. Runs at 16MHz HSI (Config::default) |
| **test_rng** | PASS | 3/3 | Requires 84MHz PLL (48MHz on PLL1_Q). 64/64 unique values |
| **test_adc** | PASS | 2/2 | Temp sensor (936 raw), VREFINT (1501 raw). Fixed SMPR2 register index |
| **test_uart** | PASS | 4/4 | USART1 init, TX byte, multi-byte, fmt::Write adapter |
| **test_dma** | PASS | 5/5 | DMA2 M2M: 64B, 4096B, 1024B, repeated, timing (147us for 64B) |
| **test_sdram** | PASS | 14/14 | Full 16MB SDRAM: checkerboard, march-C, boundary, byte/halfword |
| **test_sdram_full** | PASS | 13/13 | Exhaustive 16MB: walking bits, random xorshift, solid fills, multi-pass |
| **test_display** | PASS | 14/14 | SDRAM init, DSI/LTDC, NT35510 detect, color fills, gradient, text, rapid refresh |
| **test_touch** | PASS | 5/5 | Requires SDRAM+display init (FT6X06 powered from display module). Vendor ID=0x11 at reg 0xA8 |
| **hw_diag** | 33/38 | Phase 1: 12/15, Phase 2: 21/23 | RNG x3 FAIL (no 48MHz clock at 180MHz PLL). All other subsystems pass |
| **test_usb_cdc** | PENDING | 3/3 | Rewritten for USB serial output (25d5ecb). Requires 84MHz PLL, st-flash deploy, host-side monitor. Not yet tested on hardware with new serial output approach |
| **USB CDC stress** | 591/600 | 98.5% | Phase 3 first packet timeout, Phase 4 stale buffer (test firmware issue, not USB stack) |

### Bugs Found and Fixed During Hardware Testing

| Issue | Root Cause | Fix |
|-------|-----------|-----|
| `test_async_timer` timing failures (5/10) | `cycles_to_us()` divided by 180 but `Config::default()` runs at 16MHz HSI | Changed divisor to 16 |
| `test_adc` HardFault | `Smpr2::set_smp(channel)` — channel 17/18 out of 0-9 range (SMPR2 covers channels 10-18, 0-indexed) | Use `channel - 10` as index |
| `test_rng` hang | RNG requires 48MHz clock; `Config::default()` (16MHz HSI) provides none | Added 84MHz PLL config, init timeout |
| `test_touch` I2C failures (3/5) | FT6X06 is powered from display module; no SDRAM/display init = no power to touch | Init SDRAM+display before I2C |
| `hw_diag` RNG hang | Same 48MHz clock issue as test_rng at 180MHz PLL | Added timeout counters to RNG busy-wait loops |
| `hw_diag` ADC crash | Same SMPR2 register index bug as test_adc | Fixed SMPR2 indices |
| `run_usb_tests.sh` arg parsing | `for arg in "$@"` + `shift` doesn't work in bash | Changed to `while [ $# -gt 0 ]` loop |
| FT6X06 chip ID mismatch | BSP `read_chip_id()` reads reg 0xA8 (vendor ID=0x11), not reg 0xA3 (chip model). Test expected wrong values 0xCC/0xA3 | Renamed to `read_vendor_id()`, added `read_chip_model()`. See #9 (closed) |

### What's NOT Tested (on this BSP directly)

| Subsystem | Status | Notes |
|-----------|--------|-------|
| **DSI reads** | ANSWER — the registers, and `Auto`'s probe | Register reads answer on the board since #67 (`v0.3.1`): `panel_regs`, the battery's fifth suite — `0A = 9c`, `0C = 07`, CASET `0000–01df`, PASET `0000–031f`. **And the probe under `BoardHint::Auto` detects by a read:** `hw_diag` asserts it since #69 — `PANELDET probed=true controller=NT35510`, 39/39 on `fae7c5d` (2026-12-23). What failed before was not BTA/PHY timing alone: until #48 a read in video mode left the stream displaced, and from a37c9a0 (2026-12-22) to #67 the read loop exited before the panel could answer. A fallback is no longer silent: `Board::panel_detection()` answers `FellBack` and the battery fails. The sync package's record is its own. Writes were never affected. |
| **RNG at 180MHz PLL** | PASS | 180MHz config: PLL1_Q=51.4MHz (wrong for USB/RNG). Fix: PLLSAI_Q=48MHz via `divq: Some(PllQDiv::DIV8)`, CK48MSEL routed via DCKCFGR (not DCKCFGR2 — that register does not exist on F469). See #27 (hardware-verified) |
| **SDIO** | NOT TESTED | No microSD card testing. Out of scope for Cashu wallet use case. |

## Known Issues

### STM32F469 Clock Configuration Pitfall (recurring across Amperstrand projects)

The STM32F469 clock tree has a non-obvious constraint: **no single PLL config produces both 180 MHz SYSCLK and 48 MHz USB from PLL1 alone**. PLL1_Q at 180 MHz = 51.4 MHz (7.1% off, USB requires ±0.25%).

**This issue has been rediscovered independently in at least 4 projects** (gm65-scanner, micronuts, microfips, this BSP). The BSP's own README previously stated "USB requires a separate config (incompatible with display)" — this is **incorrect**.

**Two working solutions** (both available as presets in `src/clock.rs`):

| Config | SYSCLK | USB Clock | LTDC Pixel Clock | Used By |
|--------|--------|-----------|-----------------|---------|
| 168 MHz + PLLSAI | 168 MHz | PLL_Q = 48 MHz | PLLSAI_R = 54.86 MHz | microfips (#113) |
| 180 MHz + PLLSAI | 180 MHz | PLLSAI_Q = 48 MHz | PLLSAI_R = 54.86 MHz | micronuts |

**~~embassy-stm32 register bug~~ (CORRECTED — see #27):** We previously claimed embassy writes `clk48sel` to the wrong register (`RCC.DCKCFGR` instead of `RCC.DCKCFGR2`). This is **incorrect**. DCKCFGR2 does not exist on STM32F469 — the register at offset 0x94 reads back 0 after write. CK48MSEL is correctly in DCKCFGR bit 27, and embassy writes to the right register. Hardware testing (test_clk48_hypothesis, conditions A-D, 2026-05-07) confirmed: RNG passes in all conditions, DCKCFGR2 writes never stick. The "DCKCFGR2 workaround" was always a no-op.

**sync HAL bug (still valid):** `stm32f4xx-hal`'s `DisplayController::new()` uses `.write()` on PLLSAICFGR, destroying PLLSAI_P and PLLSAI_Q. The embassy BSP avoids this by configuring PLLSAI through `config.rcc.pllsai`. See gm65-scanner#47.

**Issue chain:**
- embassy-stm32f469i-disco#1, #25 — PLLSAI not configured (display crashes)
- embassy-stm32f469i-disco#13, #14 — 48MHz clock at 180MHz (definitive workaround)
- embassy-stm32f469i-disco#27 — DCKCFGR2 claim disproven by hardware test (48MHz comes from PLLSAI_Q)
- gm65-scanner#23 — DCKCFGR2 workaround was a no-op (corrected in comment)
- gm65-scanner#47, #50 — sync HAL PLLSAI destruction + ARGB8888 column shift

### FT6X06 Phantom Touch Events (#17 on stm32f469i-disc, fixed in firmware)

The FT6X06 reports phantom touches at screen edges (x=0, y=445, x=479, y=767). This is electrical noise picked up by the capacitive sensor.

**Workaround** (applied in micronuts firmware `hardware_impl.rs::touch_get()`):
```rust
if x < 3 || x > 476 || y < 3 || y > 796 {
    return None; // reject edge touches
}
```

The BSP itself does NOT apply this filter — consumers must implement their own edge rejection.

### DSI Probe Reads (#12 on stm32f469i-disc, closed there; #15 and #69 here)

DSI command-mode reads — used for panel auto-detection — failed with
"DSI read error". DSI writes were never affected.

**Shown on this board by runs (2026-12-23):** the register reads answer —
`panel_regs`, the battery's fifth suite, reads `0A = 9c`, `0C = 07`, CASET
`0000–01df`, PASET `0000–031f` — **and the probe under `BoardHint::Auto`
detects by them.** `hw_diag`, built with `Auto`, asserts it (#69):
`PANELDET probed=true controller=NT35510`, `Panel Detected By Read: PASS`,
39/39 on `fae7c5d`.

**How it is seen:** `Board::panel_detection()` (and `DisplayCtrl`'s) answers
`Probed(controller)`, `FellBack { attempts, first_mismatch }` or
`Forced(controller)`. Until #69 a detection and a fallback both came back as
`LcdController::Nt35510`, to the caller and to the battery alike. If the probe
stops answering again, `hw_diag` fails and says what the panel answered.

`BoardHint::ForceNt35510` still skips the probe — for a board whose panel is
known, or a host that must not read in video mode (`docs/known-issues.md`).

### probe-rs Breaks USB Enumeration

When `probe-rs run` is attached for RTT defmt logging, RTT may be left in blocking mode on disconnect (probe-rs#2425). Any subsequent `defmt::info!()` call acquires a critical section and spin-loops waiting for the probe to drain the buffer. This blocks the USB ISR, causing host-side disconnects.

**Correct USB test methodology** (used by `run_usb_tests.sh`):
```bash
# Flash with st-flash (not probe-rs)
arm-none-eabi-objcopy -O binary firmware firmware.bin
st-flash --connect-under-reset write firmware.bin 0x08000000
st-flash --connect-under-reset reset
sleep 15  # wait for USB enumeration
python3 tests/usb_cdc_stress.py --port /dev/ttyACM0
```

### ST-LINK Recovery After USB Active

When USB CDC is active, the STM32F469 can lock out SWD. Recovery:
```bash
st-flash --connect-under-reset reset
# Immediately run probe-rs if needed
probe-rs run --chip STM32F469NIHx firmware
# If that fails, full power cycle
```

### USB PHY Reset After st-flash Soft Reset

When `st-flash --connect-under-reset reset` performs a soft reset (SYSRESETREQ), the USB OTG FS peripheral can be left in an inconsistent state where the PHY doesn't re-enumerate on subsequent boots. This affects all USB CDC firmware.

**Fix**: Call `embassy_stm32f469i_disco::reset_usb_phy()` **before** creating the USB driver. The BSP provides this function that performs a complete reset sequence:
1. Disable USB OTG FS clock
2. Assert USB OTG FS peripheral reset
3. Perform core soft reset (GRSTCTL.CSRST)
4. Power-cycle the PHY (GCCFG.PWRDWN)

```rust
let p = embassy_stm32::init(config_168());

// Reset USB PHY for clean re-enumeration
embassy_stm32f469i_disco::reset_usb_phy();

// Now create USB driver
let driver = embassy_stm32::usb::Driver::new_fs(
    p.USB_OTG_FS,
    Irqs,
    p.PA12,
    p.PA11,
    ep_out_buffer,
    usb_config,
);
```

**Affected:** micronuts#34, microfips#105, gm65-scanner#56 — all three projects independently discovered this issue.
**Reference:** `src/usb.rs` module in this BSP

### Deferred Work (Post-Production-Pass)

The following items were identified during the production pass but deferred to keep scope manageable:

1. **nt35510 crates.io publish** — postponed pending hardware re-test. BSP currently pins `nt35510` via git rev. Publish after HIL confirms display still works.
2. **Display flickering investigation** — intermittent flicker reported on some NT35510 panels. Root cause unknown; may be LTDC pixel clock tolerance or DSI lane timing. Needs oscilloscope capture.
3. **`clone_unchecked` typed helper macro** — resolved: SDRAM now uses embassy type-safe FMC API (`365bdff`), eliminating `clone_unchecked` entirely.
4. **`Board::try_new` HSE-bypass detection** — if HSE is absent (e.g. crystal not populated), `config_180()` will hang. A future `BoardInitError::HseTimeout` variant could surface this. Deferred pending hardware evidence.
5. **HIL test suite CI integration** — `run_hil.sh` provides a unified runner with JSON output. A self-hosted GitHub Actions runner (Linux box + ST-LINK + board) can gate PRs with `runs-on: self-hosted`. Embassy-rs uses this pattern for MCXA/RP23 HIL tests.
6. **Board resource split** — `Board::try_new` is intentionally monolithic. Fine-grained `DisplayCtrl::try_new()` / `TouchCtrl::new()` already available for users who don't want full init. A `BoardParts` API is low priority.
7. **Reset pin ownership** — `DisplayCtrl` intentionally leaks the LCD reset pin via `mem::forget` with SAFETY comment. Storing it would require awkward generic parameter. Low priority.

## Embassy USB Investigation (embassy-rs/embassy#5738)

PR #5738 claimed `configure_endpoints()` setting SNAK on IN endpoints causes USB hangs. Our testing on STM32F469I-DISCO showed:
- **Upstream `84444a19`**: 600/600 stress test passes, 504 cmds/sec, no EPENA hangs observed
- **PR's test branches**: All 5 variants tested, EPENA stuck detection never fired
- **PR was closed without merging** (2026-03-26)

We concluded the claimed EPENA hang may be timing-dependent or caused by probe-rs artifacts. Our hardware does not reproduce it.

## Merged without a board run (audit/2026-12-22)

The `audit/2026-12-22` branch applies the BSP audit
(`docs/research/2026-12-22-bsp-audit.md`, §"What to fix first"): text, CI
and example hygiene. The camera is off the bench and no board was attached,
so nothing in it was hardware-verified; everything below compiles, is
lint-clean and host-tested, and is owed a board run at the next HIL window:

- **Phase 2 (RTT) over the display examples**, after the `try_new`
  conversion (`async_cdc_minimal`, `display_hybrid`, `display_touch`,
  `display_touch_rgb565`, `hw_diag`, `test_display_interactive`,
  `bringup/nt35510_register_probe`). Behavior is unchanged on the success
  path; the constructors now take the fallible route and `expect` on error.
  **Update (2026-12-23): `hw_diag` and `async_cdc_minimal` ran in the
  battery; `display_hybrid`, `display_touch` and `display_touch_rgb565` ran
  in the evening through `--rtt`, each by its proof line — all passed.
  `test_display_interactive` prints nothing a capture can judge and
  `nt35510_register_probe` prints nothing at all: they are a camera's
  (issue #64), not a battery's.**
- **The `heapless` dev-dependency move 0.8 → 0.9.4** (the only lock entry
  that moved; nine RUSTSEC unsound advisories cleared). **Paid 2026-12-23:
  `mics` ran on the board at 19,515–19,530 samples a second, its spectrum
  lines and the wire's ones-per-thousand printed, and `mics_line` its PD6
  counts — both through `--rtt`.**
- **The first GitHub Actions run of the new jobs** — `msrv`, `machete`,
  `python` (ruff), `deny` and the `changelog.yml` workflow. Each was
  validated locally on this host (cargo +1.94.0 check; cargo-deny 0.20.2,
  all four checks ok; ruff 0.16.5 clean; the YAML parses), but the Actions
  runners are their own environment. **Update (2026-12-23): `machete`'s
  first run was red and stayed red unnoticed through #54 and #55 — it walks
  every Cargo.toml in the tree and tripped on `usb-loadtest/`, which was
  neither a workspace member nor excluded. Fixed: the rig is standalone and
  machete-clean, and `cargo-machete` is installed on this host now, so the
  local battery includes what CI runs. The other jobs' first runs were
  green.**
- **ruff's format check is deliberately not in CI yet**: 15 files would be
  reformatted, which is a pass of its own and belongs to whoever next edits
  those tools.

## Merged without a camera (the camera round is #64)

The camera left the bench after 2026-12-21. Since then these landed with the
battery's proof — the display comes up, 31/31 on 2026-12-23 — but not the
camera's, which is what the panel *shows*:

- **#52, the camera bench's own firmware and tools**: not run since the camera
  left; their last results are `docs/evidence/camera-bench-2026-12-21.md`.
- **#59 `DsiPanel`, and #61 its polarity constants**: every timing and polarity
  register's *source* moved, no value; the measuring cards should read exactly as
  on 2026-12-21.
- **a37c9a0 (in #54), the DSI read's break condition — corrected on
  2026-12-23, on the board**: that change made every DCS read unreadable (it
  exited before the panel could answer; RM0386's RCB is *read command busy*).
  Fixed forward the same evening; the panel answers again (`panel_regs` is the
  battery's fifth suite now). What the camera still owes is the photograph: a
  read with the picture up leaving it unmoved, as the read-resync's of
  2026-12-21 showed.
- **The OTM8009A's orientation (7a8ae4a), timing (#59) and Auto-detect
  reconfiguration**: the B01 board's — that board as well as the camera.

The owner's decision of 2026-12-23: merge anyway, say the camera verification is
pending, run it when the camera is back. #64 is the runbook: the regression
re-run first, then the calibration report, then stm32-rs/stm32f4xx-hal#866's
photographs. A reading outside the recorded noise is a regression in #52–#63,
filed with both reports and fixed forward.

## Cross-Project Recurring Patterns

Patterns that have recurred across Amperstrand STM32F469 projects. Each was independently rediscovered at least twice.

### USB CDC + probe-rs Interference (4+ projects)

When `probe-rs run` is attached for RTT logging, RTT may be left in blocking mode on disconnect. Any `defmt::info!()` call acquires a critical section and blocks the USB ISR, causing disconnects.

**Affected:** gm65-scanner#39, micronuts#18/#19, microfips#2/#3, embassy BSP (probe-rs breaks USB)
**Fix:** Use `st-flash` for USB firmware deployment. Never `probe-rs run` during USB testing.
**Reference:** embassy BSP Known Issues, gm65-scanner#19

### USB OTG FS Re-enumeration After Soft Reset (3 projects)

`st-flash` soft reset doesn't properly reset USB PHY. Device doesn't re-enumerate after SYSRESETREQ.

**Affected:** micronuts#34, microfips#105, gm65-scanner#56
**Fix:** Full power cycle, or explicit USB PHY reset sequence in firmware.
**Reference:** embassy BSP `src/usb.rs::reset_usb_phy()`

### FT6X06 Phantom Touch Events (3 projects)

FT6X06 reports phantom touches at screen edges (x=0, y=445, x=479, y=767). Electrical noise on capacitive sensor.

**Affected:** embassy BSP#16, stm32f469i-disc#17, gm65-scanner (touch integration)
**Fix:** Filter with 3px margin: `if x < 3 || x > 476 || y < 3 || y > 796 { return None; }`
**Reference:** stm32f469i-disc#17

### DSI Command-Mode Reads (2 BSPs)

DSI reads (for panel auto-detection) failed on both packages. On this one the
causes were found one at a time: a read in video mode left the stream displaced
until the host re-synced after each read (#48), and a read loop's exit could
fire before the panel answered (#67). Writes were never affected.

**Affected:** embassy BSP#15, stm32f469i-disc#12
**State (2026-12-23):** on this package's board the register reads answer
(`panel_regs`, `v0.3.1`), and `Auto` detects by them — asserted by `hw_diag`
since #69. The sync package's record is its own.
**If a probe fails on this package:** `Board::panel_detection()` says so
(`FellBack`) and the battery fails; force the panel while it is looked into.
**Reference:** stm32f469i-disc#12

### memory.x Wrong Flash/RAM Sizes (3 projects)

STM32F469NIHx has 2048K flash and 320K SRAM (not 384K, not 1024K). Wrong values cause crashes.

**Affected:** embassy BSP#2 (384K→320K), embassy BSP#19 (1024K→2048K), micronuts#5 (heap overlap)
**Fix:** Use BSP-provided memory.x. Verify against datasheet.

### defmt Feature Leak in Embassy Deps (2 projects)

`defmt` compiled unconditionally into embassy deps breaks USB CDC. Must be feature-gated.

**Affected:** stm32f469i-disc#23, microfips#36
**Fix:** Ensure `defmt` is behind a feature flag in all embassy dependency declarations.

### ST-LINK / SWD Lockout Recovery (3 projects)

USB or SDRAM active can lock out SWD. Universal fix: `st-flash --connect-under-reset reset`.

**Affected:** embassy BSP, gm65-scanner, micronuts
**Fix:** `st-flash --connect-under-reset reset`, then immediately run probe-rs. Full power cycle if needed.

### Scanner UART Pitfalls (gm65-scanner, micronuts)

- `drain_uart()` inside `send_command()` destroys queued scan data (gm65-scanner#12)
- `AsyncUart::read` silently retries on framing/overrun errors (gm65-scanner#54)
- Baud-upgrade path leaves scanner unusable (micronuts#8)

**Fix:** Don't drain UART before reading scan data. Handle framing errors explicitly. Re-init scanner after baud change.

### Simulator SIGSEGV on NVIDIA + SDL2 (2 projects)

Desktop simulator crashes on NVIDIA GPU setups with SDL2.

**Affected:** micronuts#4, specter-diy#16
**Fix:** Use software renderer or run on non-NVIDIA hardware for simulator testing.

### USB OTG FS Re-enumeration After Soft Reset (2 projects)

`st-flash` soft reset doesn't properly reset USB PHY. Device doesn't re-enumerate.

**Affected:** micronuts#34, microfips#105
**Fix:** Full power cycle, or explicit USB PHY reset sequence in firmware.

## Pin Consumption

| Peripheral | Pins | Notes |
|------------|------|-------|
| FMC/SDRAM | PD0,1,8,9,10,14,15, PE0,1,7,8,9,10,11,12,13,14,15, PF0,1,2,3,4,5,11,12,13,14,15, PG0,1,2,3,4,5, PH5,6,7,8,9,10,11,12,13,14,15, PI0,1,2,3,4,5,6,7 | Full 16MB SDRAM bus |
| DSI | dedicated DSI pads (no GPIO) + PJ2 (TE) | 2-lane DSI. The LTDC RGB pins are unused on this board — the display is DSI-only; the two rows that stood here double-booked SDRAM pads (PH8-15, PI9-10, PC0-3). [PIN-CONSUMPTION.md](docs/PIN-CONSUMPTION.md) is the pin truth |
| I2C1 (touch) | PB8 (SCL), PB9 (SDA) | FT6X06 touch controller |
| LCD reset | PH7 | NT35510 panel reset |
| USART1 (test) | PA9 (TX), PA10 (RX) | Test UART |
| USART6 (scanner) | PG14 (TX), PG9 (RX) | NOT consumed by SDRAM — available for QR scanner |
| USB OTG FS | PA11 (DM), PA12 (DP) | CDC-ACM |
| LEDs | PG6 (green), PD4 (orange), PD5 (red), PK3 (blue) | Active low |

USART6 PG14/PG9 are exposed via `SdramRemainders` but not documented in PIN-CONSUMPTION.md on the old sync BSP (#16).

## Upstream Interaction Policy

**NEVER file PRs or issues on upstream projects (embassy-rs, stm32-rs, DougAnderson444, etc.) without human review and approval.** AI-generated bug diagnoses can be confidently wrong. If you find a potential upstream bug:
1. Document your findings in an Amperstrand repo issue first
2. Include all evidence (register dumps, test results, methodology)
3. Let a human decide whether to escalate

See [Amperstrand/micronuts#19](https://github.com/Amperstrand/micronuts/issues/19) for a retrospective on how a confident misdiagnosis wasted upstream maintainer time.

## External posting (owner directive 2026-09-06 — CHANNEL rule)

Agents never post on non-member repos — no `gh` writes (issues, PRs,
comments, reviews, gists), not even with per-text owner sign-off; the
owner does the copy-paste into GitHub themselves. Member orgs (verify:
`gh api user/orgs`; 2026-09-06: Amperstrand, OpenTollGate, net4sats,
FreedomTechFeed) keep the existing owner-gate flow. Read the target
repo CONTRIBUTING/AI policy before drafting anything upstream.
Canonical text: lightning-playground AGENTS.md (standing rule UPDATE
2026-09-06).
