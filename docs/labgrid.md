# Labgrid and the bench

Status: **queried, not run on hardware** by the consolidation session of
2026-12-20. The BSP's own HIL runs through the bench wrapper
(`tools/hil/bench.py`); nothing else touches a board.

## The seats this project cares about

Read them with `scripts/labgrid-status.sh` (read-only: it does not
acquire, flash, power-cycle, or open a console):

| place | what it is | relation to this project |
|---|---|---|
| `f469-specter-film` | **the board's place**: the F469 on ai-legion-small; its resource is the ST-Link's console port (`066FFF505567494867224125`), so acquiring it holds the whole board, the debug port included | the place every project acquires to touch this board — this BSP's HIL included (`make test-hil`) |
| `stm32-ccid` | the F469 CCID/ST-Link seat on ai-legion-nfc | another F469; the board there runs the ccid reader role |

One board, one place (2026-12-20): the BSP creates no place of its own.
Its former `bsp-f469-hil` was a per-project place on the retired
coordinator `192.168.13.221` (which refuses connections), bound to a
microfips exporter token the canonical coordinator does not have; every
project that touches a board acquires the board's place instead.

The F469 on this host is a shared board: microfips `f469-mcu`, micronuts
and gm65 flash it too. Acquiring the board's place `f469-specter-film`
is what excludes them — when they, too, acquire the board's place on the
canonical coordinator, which is the rule; a session that reaches the
board by any other route is not excluded by anything.

## Rules

1. **Read-only by default.** An unattended session runs
   `scripts/labgrid-status.sh` and stops there. Acquire, flash,
   power-cycle and console need an owner-authorized window.
2. **HIL only through the wrapper.** `tools/hil/bench.py` takes
   BenchLock first (the cross-project kernel flock), then the board's
   place with an identity comment, runs, and releases with a closing
   comment. No backup by default: a labgrid development board is expected
   to carry nothing of value, and the last image stays (the owner's rule
   of 2026-12-20); `--backup` for a read-back-and-restore.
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
