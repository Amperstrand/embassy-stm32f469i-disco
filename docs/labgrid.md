# Labgrid and the bench

Status: **queried, not run on hardware** by the consolidation session of
2026-12-20. The BSP's own HIL runs through the bench wrapper
(`tools/hil/bench.py`); nothing else touches a board.

## The seats this project cares about

Read them with `scripts/labgrid-status.sh` (read-only: it does not
acquire, flash, power-cycle, or open a console):

| place | what it is | relation to this project |
|---|---|---|
| `bsp-f469-hil` | the BSP's HIL place: the F469's ST-Link `BenchSerialToken` from the microfips bench exporter | the seat `make test-hil` acquires |
| `stm32-ccid` | the F469 CCID/ST-Link seat | the other F469 role; the board runs either this firmware or HIL firmware, never both |
| `f469-specter-film` | the F469 display/camera rig | the panel/film seat; held by the boltcard bench since 2026-12-13 (owner-assigned) |

The F469 is a shared board: microfips `f469-mcu`, micronuts and gm65
flash it too. Acquiring `bsp-f469-hil` excludes `micronuts-qr-rig`,
`gm65-qr-loopback` and `microfips-bench`.

## Rules

1. **Read-only by default.** An unattended session runs
   `scripts/labgrid-status.sh` and stops there. Acquire, flash,
   power-cycle and console need an owner-authorized window.
2. **HIL only through the wrapper.** `tools/hil/bench.py` takes
   BenchLock first (the cross-project kernel flock), then the labgrid
   place, backs up 2 MiB of flash before anything, and restores it in a
   `finally` — a failed restore is a distinct exit code, not a pass.
   Never skip the backup/restore on the shared board.
3. **The flash gate.** `fips-lab/fips_lab/boards.toml` (key
   `stm32f469i-disco`) must permit `flash`; an absent op is refused, no
   matter who asks.
4. **Cross-project rules live in the bench's canon**, not here:
   `Amperstrand/conwrt-bench` `docs/BENCH-CANON.md` is the one-line
   index ("Every repo's AGENTS.md should point here"), and the window
   protocol is its `docs/BENCH-VALIDATION-WINDOW-2026-11.md`.
5. **Record what ran.** A bench session's evidence names the place, the
   image (with its hash) and what the board printed; results land in
   `tools/hil/results/` (gitignored) and in the session's record.

## Onboarding

This repository was onboarded by the checklist
`Amperstrand/hackathon-tooling` `checklists/embedded-labgrid-onboarding.md`
(2026-12-20): the read-only status script and this page are steps 1 and
2 of it. The board-side contract (registry entry, exporter token, state
place, BenchLock, playbook pointer) is
`Amperstrand/hackathon-tooling` `checklists/bench-enrollment.md`.
