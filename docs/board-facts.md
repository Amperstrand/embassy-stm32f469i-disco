# The board's facts live in the BSP, once

> **Provenance.** Lifted into this package on 2026-12-30 from the organisation's handbook,
> where the page was written on 2026-12-22 and 23 for the projects on the board; the handbook
> is private, so the page stands here, where a visitor can read it. The text is the handbook's,
> with its three links to other pages of the handbook replaced by what this package holds on
> the same subject (the Renode platform, the board's place on the bench, the rule of the pins),
> and the fleet table is as it stood on 2026-12-23. A fact learned about the board is filed
> here first (an issue or a pull request on this repository), never in a copy elsewhere.

## What

Every fact about the STM32F469I-DISCO board — its pins, its panels' timing,
its known issues, its clock pitfalls, its Renode platform, its HIL runner and
bench contract, its camera bench, the patterns that recur across projects —
lives in one repository, [`Amperstrand/embassy-stm32f469i-disco`](https://github.com/Amperstrand/embassy-stm32f469i-disco)
(this package, the BSP), and is **consumed and linked from the projects, never
restated**. A project's `AGENTS.md` carries a few lines that matter for that
project and a pointer; the truth stays in the BSP.

## Why

The failure it prevents is the one the BSP's audit of 2026-12-22 found across
the fleet: the board's lore, copied into each project, went stale five ways.
The register of recurring patterns in this package's `AGENTS.md` is the bill —
the 384K `memory.x` rediscovered in three projects, the probe-rs/USB
interference in four, the DSI read failure in two, the USB PHY reset in three —
each project paying the same discovery because the knowledge lived nowhere it
inherited from. And the copies drift: on 2026-12-22 the BSP's own `AGENTS.md`
listed eighteen example files that did not exist and omitted the eleven that
did, while its phase table said ten RTT suites where `RTT_TESTS` is four.

## Where each fact lives

| Fact | In the BSP |
|---|---|
| Pin truth (every pad, its consumer) | [`docs/PIN-CONSUMPTION.md`](PIN-CONSUMPTION.md) |
| The known issues (DSI reads, FT6X06 phantom touches, probe-rs vs USB, the USB PHY reset, the clock pitfalls) | [`docs/known-issues.md`](known-issues.md); [`AGENTS.md`](../AGENTS.md) → *Known Issues* and *Cross-Project Recurring Patterns* |
| The panels: NT35510 and OTM8009A, their timing and init, every constant cited to RM0386 or ST's board file | [`src/panel/`](../src/panel/) (`DsiPanel`, upstream's trait by shape); [`src/dsi.rs`](../src/dsi.rs), [`src/ltdc.rs`](../src/ltdc.rs) |
| The clock presets and the 48 MHz pitfall | [`src/clock.rs`](../src/clock.rs); [`AGENTS.md`](../AGENTS.md) → *Clock Configurations* |
| The Renode platform (SRAM run, USB) | [`renode/*.repl`](../renode/), [`renode/README.md`](../renode/README.md) |
| The HIL battery and the bench contract (one board, one place, a signed hold) — five suites, the DCS reads the fifth; `run_hil.sh --rtt` runs any example by the line that proves it ran; `hw_diag` asserts a **read-detected panel** since `v0.4.0` (`Board::panel_detection()`: a detection told from the fallback that looked like it) | [`AGENTS.md`](../AGENTS.md) → *HIL Test Runner*; [`tools/hil/bench.py`](../tools/hil/bench.py); the board's place and the rules of the bench: [`docs/labgrid.md`](labgrid.md) |
| The camera bench (what the panel *shows*) | [`docs/panel-cam.md`](panel-cam.md), [`tools/panel-cam/`](../tools/panel-cam/), [`docs/evidence/`](evidence/) |
| The microphones | [`docs/microphones.md`](microphones.md), [`src/mics.rs`](../src/mics.rs), [`pdm-cic/`](../pdm-cic/) |
| What was proven on the board, when, on which tree — and what merged without a board or a camera | [`AGENTS.md`](../AGENTS.md) → *Hardware Test Evidence*, *Merged without a board run*, *Merged without a camera* |
| Which release to pin | the tags; [`AGENTS.md`](../AGENTS.md) → *Known-Good Pins* |

## How a project consumes it

1. **Pin the tag as its rev**, the tag named beside it — `rev = "2ff1f2a"` with
   `# the tag v0.3.0`. A rev that is a tag alone is read as unpinned by the
   pin-surface check of the organisation's operations: the commit is the pin,
   the tag says which release it is.
2. **Take the board through the BSP's API**: `Board::try_new` /
   `DisplayCtrl::try_new` with a `BoardHint`; never the panel crates directly
   (a direct dependency on `nt35510` or `otm8009a` in a project is a leftover
   — the BSP absorbed it; `cargo-machete` finds them).
3. **Name the board's place** in the project's own bench wrapper —
   `f469-specter-film` on the canonical coordinator — never a place of its own
   ([`docs/labgrid.md`](labgrid.md)).
4. **Point, don't restate**: in the project's `AGENTS.md`, a *Board facts*
   section of a few lines (what this project uses, the one pitfall it met)
   and the links above. A fact learned about the board is filed on the BSP
   first — an issue or a PR — and linked from the project after: fix once,
   every project inherits.

## The two BSPs

`embassy-stm32f469i-disco` is the canonical one for the board's facts: its
audit of 2026-12-22 quoted every constant to its source, and its `AGENTS.md`
carries the evidence ledger. [`stm32f469i-disc`](https://github.com/Amperstrand/stm32f469i-disc)
(the stm32f4xx-hal BSP) serves the sync-HAL firmwares (`ccid-firmware-rs`,
`bolty-rs`'s STM32 build); its `AGENTS.md` points here for the board's known
issues and pins rather than keeping a second copy.

## Fleet status (2026-12-23)

| project | on the BSP's tag | what it still carries of its own |
|---|---|---|
| `micronuts` | `2ff1f2a` (#192, #194) | 25 unnamed dependencies for `cargo-machete` to triage (micronuts#193) |
| `gm65-scanner` (its board example) | `2ff1f2a` (#136, #138) | nothing — the gates landed with #137 |
| `microfips` | `2ff1f2a` (#296) | its sync-mode siblings stay on `stm32f469i-disc` |
| `signer` | `2ff1f2a` (#27) | — |
| `specte-rs` | `1c0dd34`; #544 waits on a second reader per its coordination runbook | — |

The BSP itself: the gates (`msrv`, `machete`, `deny`, the changelog check),
the datasheet audit, the camera bench, the board runs of 2026-12-23 (31/31
twice, then 32/32 with the reads in the battery), tags `v0.3.0`, `v0.3.1`
(the fix of `v0.3.0`'s one regression, every DCS read unreadable; consumers
that force the panel — all four — are unaffected and may stay on `v0.3.0`)
and `v0.4.0` (`PanelDetection`: what the board said when it was asked which
panel it carries. Under `BoardHint::Auto` the panel **is detected by a read**
on this board — shown 2026-12-23, the first run that could show it — and the
battery fails if it stops answering). What it is owed is in its issues: #64 the camera round,
#51 the board window's remainder.
