# tools/hil — bench-wrapped HIL for the F469

The BSP's HIL tests (`./run_hil.sh`: embedded-test phase, RTT example
suites, USB CDC suites) run on the F469 on ai-legion-small — the board
whose place on the canonical coordinator is `f469-specter-film`. Taps and
screens are proven here, once, for every project that uses this BSP's
touch and display primitives (the owner's rule of 2026-12-20): a project
on those primitives does not re-test taps on its own board run.

This directory adds the bench contract around the runner — **one board,
one place, one wrapper**:

1. **BenchLock first** — `acquire_bench_lock("amperstrand-bench")`, the
   cross-project kernel flock (holder info in `/tmp/amperstrand-bench.lock`).
2. **The board's place** — `f469-specter-film` on the canonical
   coordinator (`192.168.13.208:20408`): its resource is the ST-Link's
   console port, so acquiring it holds the whole board, the debug port
   this BSP flashes through included. The wrapper signs every call with
   `LG_USERNAME='<project>#<issue>~est=<duration>~<purpose>'` — the bench's
   convention (conwrt-bench `docs/labgrid-coordination.md`, "Identify and
   release your holds"), so that `who` shows who, why and how long — and
   sets a comment on the place on acquire and a closing one on release
   (the comment is what stays after the release). A signed hold is
   released only under the same signed name: the identity is the
   coordinator's user. The
   BSP creates no place of its own: `bsp-f469-hil` was a per-project
   place on the retired coordinator `192.168.13.221`, bound to a microfips
   exporter token the canonical coordinator does not have.
3. **No backup by default** — a labgrid development board is expected to
   carry nothing of value (owner's rule, 2026-12-20); the last image
   `run_hil.sh` left stays. `--backup` reads the 2 MiB back first and
   restores it after.
4. **Flash gate** — `fips-lab/fips_lab/boards.toml` key `stm32f469i-disco`
   must permit `flash`; absent op = refused.

```bash
make hil-place                 # the board's place exists (read-only check)
make test-hil                  # bench-wrapped full battery
make test-hil-quick            # phases 1-2 (skips the USB serial phase)
python3 tools/hil/bench.py -- --phase hil    # arbitrary run_hil.sh passthrough
python3 tools/hil/bench.py --backup -- --phase rtt   # with backup/restore
```

Backups (with `--backup`) land in `tools/hil/results/` (gitignored).
Environment: `LABGRID_COORDINATOR`, `LABGRID_PLACE`, `BSP_HIL_ISSUE`,
`BSP_BOARDS_TOML`. The shared wrapper for "hold a place for exactly one
command" is conwrt-bench `tools/bench_take.py`; this wrapper is the
longer-lived form a multi-phase run needs.
