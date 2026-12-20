#!/usr/bin/env bash
# Check that the board's place exists on the canonical coordinator, and
# show it. Read-only: the BSP creates no place of its own.
#
# One board, one place (2026-12-20): the F469 on ai-legion-small is
# `f469-specter-film` on the canonical coordinator, where its ST-Link's
# console port is the resource — so acquiring the place holds the whole
# board, the debug port this BSP flashes through included. Every project
# that touches a board acquires the board's place. The BSP's former place
# of its own (`bsp-f469-hil`, on the retired coordinator 192.168.13.221,
# bound to a microfips exporter token) is retired with this rule.
#
# A place that is missing is the bench's to create, from its single source
# of truth (Amperstrand/conwrt-bench labgrid/seed.yaml, converged with its
# tools/labgrid-sync.py) — see hackathon-tooling checklists/bench-enrollment.md.
set -euo pipefail

COORDINATOR="${LABGRID_COORDINATOR:-192.168.13.208:20408}"
PLACE="${LABGRID_PLACE:-f469-specter-film}"
LG="${LABGRID_CLIENT:-labgrid-client}"

if "$LG" -x "$COORDINATOR" -p "$PLACE" show >/dev/null 2>&1; then
  echo "the board's place $PLACE exists on $COORDINATOR:"
  "$LG" -x "$COORDINATOR" -p "$PLACE" show | sed -n '1,8p'
else
  echo "place $PLACE is not on $COORDINATOR" >&2
  echo "the bench creates it from conwrt-bench labgrid/seed.yaml; the BSP does not" >&2
  exit 1
fi
