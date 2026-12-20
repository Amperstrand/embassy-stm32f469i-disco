# Bench/HIL entry points for the BSP (the Amperstrand bench contract, one
# board one place: BenchLock FIRST, then the board's place on the canonical
# coordinator with an identity comment; no backup by default — a labgrid
# development board carries nothing of value, and the last image stays).
.PHONY: hil-place test-hil test-hil-quick

# Check that the board's place exists on the canonical coordinator
# (read-only: the BSP creates no place of its own).
hil-place:
	bash tools/hil/labgrid-place.sh

# Bench-wrapped HIL battery (all run_hil.sh phases).
test-hil:
	python3 tools/hil/bench.py

# Phases 1-2 only (no USB serial dependency).
test-hil-quick:
	python3 tools/hil/bench.py -- --skip usb
