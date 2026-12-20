#!/usr/bin/env bash
# Read-only labgrid status. Does not acquire, flash, power-cycle, or open a
# console. Use this before asking for a hardware window; the BSP's HIL runs
# only through tools/hil/bench.py (BenchLock first, then the board's place
# f469-specter-film on the canonical coordinator, with an identity comment).
set -euo pipefail

labgrid-client who
for place in f469-specter-film stm32-ccid; do
  echo
  echo "=== $place ==="
  labgrid-client -p "$place" show || true
done
