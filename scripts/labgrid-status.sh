#!/usr/bin/env bash
# Read-only labgrid status. Does not acquire, flash, power-cycle, or open a
# console. Use this before asking for a hardware window; the BSP's HIL runs
# only through tools/hil/bench.py (BenchLock first, then the bsp-f469-hil
# place, image backup and restore).
set -euo pipefail

labgrid-client who
for place in bsp-f469-hil stm32-ccid f469-specter-film; do
  echo
  echo "=== $place ==="
  labgrid-client -p "$place" show || true
done
