#!/bin/bash
# Unified HIL Test Runner — STM32F469I-DISCO
#
# Runs all hardware-in-the-loop tests in sequence:
#   Phase 1: embedded-test HIL (cargo test, 26 tests via probe-rs)
#   Phase 2: RTT example tests (probe-rs flash + RTT capture, 4 suites)
#   Phase 3: USB CDC tests (st-flash + serial, 2 suites)
#
# Usage:
#   ./run_hil.sh                # run everything
#   ./run_hil.sh --phase hil    # only embedded-test HIL
#   ./run_hil.sh --phase rtt    # only probe-rs RTT examples
#   ./run_hil.sh --phase usb    # only USB CDC tests
#   ./run_hil.sh --skip usb     # run everything except USB
#   ./run_hil.sh --list         # list available phases and tests
#   ./run_hil.sh --json         # JSON results to stdout
#   ./run_hil.sh --find         # auto-detect USB serial port
#   ./run_hil.sh --help
#
# Exit codes: 0 = all pass, 1 = failures, 2 = prerequisites missing

set -euo pipefail

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

CHIP="STM32F469NIHx"
TARGET="thumbv7em-none-eabihf"
RESULTS_DIR="hil-results"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
LOG_DIR="${RESULTS_DIR}/logs_${TIMESTAMP}"
REPORT_FILE="${RESULTS_DIR}/report_${TIMESTAMP}.txt"

# ── Defaults ──────────────────────────────────────────────────────

RUN_HIL=true
RUN_RTT=true
RUN_USB=true
JSON_OUTPUT=false
INTERACTIVE=false
USB_PORT=""
FIND_PORT=false
TOTAL_PASSED=0
TOTAL_FAILED=0
TOTAL_SKIPPED=0
declare -a PHASE_RESULTS=()
JSON_HIL_TESTS="[]"
JSON_RTT_TESTS="[]"
JSON_USB_TESTS="[]"
JSON_HIL_PASSED=0
JSON_HIL_FAILED=0
JSON_RTT_PASSED=0
JSON_RTT_FAILED=0
JSON_USB_PASSED=0
JSON_USB_FAILED=0

# ── Functions (must be defined before arg parsing) ────────────────

log()  { echo -e "${CYAN}>>> $1${NC}" >&2; }
ok()   { echo -e "${GREEN}>>> $1${NC}" >&2; }
warn() { echo -e "${YELLOW}>>> $1${NC}" >&2; }
fail() { echo -e "${RED}>>> $1${NC}" >&2; }

do_help() {
    cat <<'EOF'
Usage: ./run_hil.sh [OPTIONS]

Unified HIL test runner for STM32F469I-DISCO BSP.

Phases:
  Phase 1 (hil): embedded-test HIL — cargo test, probe-rs, per-test reset (26 tests)
  Phase 2 (rtt): RTT example tests — probe-rs flash + RTT capture (4 suites)
  Phase 3 (usb): USB CDC tests — st-flash + serial communication (2 suites)

Options:
  --phase PHASE   Run only one phase (hil|rtt|usb)
  --skip PHASE    Skip a phase
  --interactive   Run the suites that need a person at the panel
  --json          Output JSON results to stdout (logs to stderr)
  --rtt LIST     Phase 2 over these examples instead of the battery's four:
                  name[=REGEX],... — REGEX, the RTT line that proves the example
                  ran (an example with no TEST lines owes one); default 60 s each
                  (a REGEX cannot contain a comma; the list is comma-separated)
  --find          Accepted; finding by VID:PID is what the runner does by default
  --port PORT     USB serial port (default: found by the example's own VID:PID)
  --list          List available phases and test names
  --help, -h      Show this help

Examples:
  ./run_hil.sh                  # run everything
  ./run_hil.sh --skip usb      # skip USB tests (no board USB needed)
  ./run_hil.sh --phase hil     # only embedded-test HIL
  ./run_hil.sh --phase usb --find  # only USB, auto-detect port

Requirements:
  probe-rs, st-flash, arm-none-eabi-objcopy, pyserial
EOF
}

do_list() {
    echo "HIL Test Phases:"
    echo ""
    echo "Phase 1: embedded-test HIL (26 tests)"
    echo "  sdram_write_read_pattern, sdram_checkerboard, sdram_march_c,"
    echo "  sdram_end_of_ram, sdram_byte_halfword,"
    echo "  display_init, display_color_fill,"
    echo "  touch_vendor_id, touch_chip_model,"
    echo "  led_toggle,"
    echo "  gpio_pa0_input, gpio_multi_port_output,"
    echo "  timer_1ms, timer_100ms_accuracy, timer_ticker,"
    echo "  rng_not_zero, rng_uniqueness, rng_consecutive_differ,"
    echo "  adc_temp_sensor, adc_vrefint,"
    echo "  uart_init, uart_tx_byte, uart_tx_multi_byte,"
    echo "  dma_64b, dma_4096b, dma_repeated"
    echo ""
    echo "Phase 2: RTT Example Tests (5 suites)"
    echo "  extensive_hw_test (~39 tests, comprehensive hardware test)"
    echo "  hw_diag (~38 tests, on-screen diagnostics)"
    echo "  board_blinky (smoke test, LED blink)"
    echo "  test_visual_interactive (8 tests, interactive display+touch, 10min timeout)"
    echo "  panel_regs (DCS reads, judged by their proof line: PANELREG .. = <hex>)"
    echo ""
    echo "Phase 3: USB CDC Tests (2 suites)"
    echo "  usb_cdc_echo (async_cdc_minimal, st-flash + serial)"
    echo "  usb_cdc_stress (test_usb_cdc_stress, 600 echo packets, st-flash + serial)"
}

# The port of the example just flashed, by the VID:PID its own descriptor names — for
# as long as it takes to enumerate, `wait_s` seconds. Never "ttyACM0 exists": on
# 2026-12-22 that was the bench phone's adb interface (the camera rig's phone, attached the
# night before), which answers ERROR to junk, and the echo check failed 13 of 13 against a
# working board. Another ACM device on the bench is the rule now, not the exception.
usb_port_for() {
    local want="$1"
    local wait_s="${2:-15}"
    local waited=0
    while [ "$waited" -le "$wait_s" ]; do
        local found rc=0
        found=$(python3 - "$want" <<'PYPORT'
import sys
try:
    import serial.tools.list_ports
except ImportError:
    sys.exit(2)
want = sys.argv[1].lower()
hits = [p.device for p in serial.tools.list_ports.comports()
        if p.vid is not None and p.pid is not None
        and f"{p.vid:04x}:{p.pid:04x}" == want]
if len(hits) == 1:
    print(hits[0])
    sys.exit(0)
if hits:
    # two of the same example on one host: which is the board's is not this script's to guess
    sys.exit(3)
sys.exit(1)
PYPORT
        ) || rc=$?
        if [ -n "$found" ]; then
            echo "$found"
            return 0
        fi
        if [ "$rc" = 2 ]; then
            fail "pyserial is not importable: cannot find the USB port by VID:PID (pip install pyserial), or pass --port" >&2
            return 2
        fi
        if [ "$rc" = 3 ]; then
            fail "two devices answer $want: which is the board's is not for this script to guess; pass --port" >&2
            return 3
        fi
        sleep 1
        waited=$((waited + 1))
    done
    return 1
}

# What ACM devices the host has, by the names their descriptors gave them, for a failure to say.
acm_devices() {
    python3 - <<'PYACM'
import os
by_id = "/dev/serial/by-id"
names = {}
if os.path.isdir(by_id):
    for n in os.listdir(by_id):
        names[os.path.realpath(os.path.join(by_id, n))] = n
for dev in sorted(d for d in os.listdir("/dev") if d.startswith("ttyACM")):
    print(f"  /dev/{dev}: {names.get(f'/dev/{dev}', '(no descriptor name)')}")
PYACM
}

# ── Prerequisites check ──────────────────────────────────────────

check_prereqs() {
    local missing=""

    if [ "$RUN_HIL" = true ] || [ "$RUN_RTT" = true ]; then
        if ! command -v probe-rs &>/dev/null; then
            missing="$missing probe-rs"
        fi
    fi

    if [ "$RUN_USB" = true ]; then
        if ! command -v st-flash &>/dev/null; then
            missing="$missing st-flash"
        fi
        if ! command -v arm-none-eabi-objcopy &>/dev/null; then
            missing="$missing arm-none-eabi-objcopy"
        fi
        if ! python3 -c "import serial" 2>/dev/null; then
            missing="$missing pyserial"
        fi
    fi

    if [ -n "$missing" ]; then
        fail "Missing prerequisites:$missing" >&2
        echo "  probe-rs:       cargo install probe-rs-tools" >&2
        echo "  st-flash:       apt install stlink-tools" >&2
        echo "  arm-none-eabi:  apt install gcc-arm-none-eabi" >&2
        echo "  pyserial:       pip install pyserial" >&2
        exit 2
    fi

    # Check probe connection for phases that need it
    if [ "$RUN_HIL" = true ] || [ "$RUN_RTT" = true ]; then
        if ! probe-rs list 2>/dev/null | grep -qi "stm32\|probe\|st-link"; then
            fail "No debug probe detected. Connect ST-LINK and retry." >&2
            exit 2
        fi
        # With more than one probe on the host, probe-rs asks which one and
        # reads the answer from stdin: in a script the answer is empty, and
        # every run then fails on "Failed to parse probe index" — which, on
        # 2026-12-20, this harness reported as PASS (0/0). Fail here instead.
        local probes
        probes=$(probe-rs list 2>/dev/null | grep -c '^\[' || true)
        if [ "$probes" -gt 1 ] && [ -z "${PROBE_RS_PROBE:-}" ]; then
            fail "$probes debug probes on this host and PROBE_RS_PROBE is not set: probe-rs" >&2
            fail "would ask which one and read an empty answer. Set PROBE_RS_PROBE=VID:PID:SERIAL" >&2
            fail "(the bench wrapper, tools/hil/bench.py, resolves it from the board's place)." >&2
            exit 2
        fi
    fi
}

# ── Phase 1: embedded-test HIL ───────────────────────────────────

run_phase_hil() {
    log "Phase 1: embedded-test HIL (cargo test)"
    local log_file="${LOG_DIR}/phase1_hil.log"
    local phase_passed=0
    local phase_failed=0

    if ! cargo test --target "$TARGET" --test on_target > "$log_file" 2>&1; then
        # Parse failures from cargo test output
        while IFS= read -r line; do
            if echo "$line" | grep -qP '^test \S+ \.\.\. FAILED'; then
                local tname
                tname=$(echo "$line" | grep -oP '^test \K\S+')
                echo -e "  ${RED}[FAIL]${NC} $tname" >&2
                phase_failed=$((phase_failed + 1))
                JSON_HIL_TESTS=$(echo "$JSON_HIL_TESTS" | python3 -c "
import json,sys
tests=json.load(sys.stdin)
tests.append({'name':'$tname','status':'FAIL'})
print(json.dumps(tests))" 2>/dev/null || echo "$JSON_HIL_TESTS")
            fi
        done < "$log_file"

        # Count passes
        while IFS= read -r line; do
            if echo "$line" | grep -qP '^test \S+ \.\.\. ok'; then
                local tname
                tname=$(echo "$line" | grep -oP '^test \K\S+')
                echo -e "  ${GREEN}[PASS]${NC} $tname" >&2
                phase_passed=$((phase_passed + 1))
                JSON_HIL_TESTS=$(echo "$JSON_HIL_TESTS" | python3 -c "
import json,sys
tests=json.load(sys.stdin)
tests.append({'name':'$tname','status':'PASS'})
print(json.dumps(tests))" 2>/dev/null || echo "$JSON_HIL_TESTS")
            fi
        done < "$log_file"

        # Check for summary line
        local summary
        summary=$(grep -oP 'test result: \K.*' "$log_file" 2>/dev/null | head -1 || true)
        if [ -n "$summary" ]; then
            log "Cargo test summary: $summary" >&2
        fi
    else
        # All passed — parse from log
        while IFS= read -r line; do
            if echo "$line" | grep -qP '^test \S+ \.\.\. ok'; then
                local tname
                tname=$(echo "$line" | grep -oP '^test \K\S+')
                echo -e "  ${GREEN}[PASS]${NC} $tname" >&2
                phase_passed=$((phase_passed + 1))
                JSON_HIL_TESTS=$(echo "$JSON_HIL_TESTS" | python3 -c "
import json,sys
tests=json.load(sys.stdin)
tests.append({'name':'$tname','status':'PASS'})
print(json.dumps(tests))" 2>/dev/null || echo "$JSON_HIL_TESTS")
            fi
        done < "$log_file"
    fi

    # cargo's own count is the truth: the embedded-test harness does not
    # print one `test ... ok` line per test, so the lines undercount (26
    # passed on 2026-12-20 read as 1).
    local cargo_passed
    cargo_passed=$(grep -oP 'test result: ok\. \K[0-9]+' "$log_file" 2>/dev/null | head -1 || true)
    if [ -n "$cargo_passed" ] && [ "$cargo_passed" -gt "$phase_passed" ]; then
        phase_passed=$cargo_passed
    fi

    JSON_HIL_PASSED=$phase_passed
    JSON_HIL_FAILED=$phase_failed

    TOTAL_PASSED=$((TOTAL_PASSED + phase_passed))
    TOTAL_FAILED=$((TOTAL_FAILED + phase_failed))

    # A phase passes only if its tests ran. No test seen is the run
    # failing, not a pass with nothing to fail: on 2026-12-20 a runner that
    # could not choose between two probes was reported as "Phase 1: 0
    # passed" and the whole battery as ALL TESTS PASSED.
    if [ "$phase_passed" -eq 0 ]; then
        fail "Phase 1: no test ran — the runner did not get as far as a test:" >&2
        grep -m3 "process didn't exit successfully\|^Error\|error:" "$log_file" >&2 || true
        TOTAL_FAILED=$((TOTAL_FAILED + 1))
        PHASE_RESULTS+=("FAIL:hil")
    elif [ $phase_failed -eq 0 ]; then
        ok "Phase 1: ${phase_passed} passed" >&2
        PHASE_RESULTS+=("PASS:hil")
    else
        fail "Phase 1: ${phase_passed} passed, ${phase_failed} failed" >&2
        PHASE_RESULTS+=("FAIL:hil")
    fi
    echo "" >&2
}

# ── Phase 2: RTT Example Tests ───────────────────────────────────

declare -A RTT_TIMEOUTS
# 300 s: on 2026-12-20 the suite was cut off at 180 s in its visual phase,
# every test so far passing — a budget that beheads a passing suite is a
# false FAIL.
RTT_TIMEOUTS[extensive_hw_test]=300
RTT_TIMEOUTS[hw_diag]=180
RTT_TIMEOUTS[board_blinky]=30
RTT_TIMEOUTS[test_visual_interactive]=600

RTT_TESTS=(extensive_hw_test hw_diag board_blinky test_visual_interactive)

# The file cargo built for an example of this crate, read from cargo's own message: a
# target-dir set in any config, or in the environment (CARGO_TARGET_DIR), hides it from a
# guess under ./target — on the bench host a target-dir is set in ~/.cargo/config.toml.
# Empty if cargo did not say.
artifact_path() {
    cargo build --release --example "$1" --target "$TARGET" --message-format=json-render-diagnostics 2>/dev/null |
        python3 -c '
import json, sys
for line in sys.stdin:
    m = json.loads(line)
    if m.get("reason") == "compiler-artifact" and m.get("target", {}).get("name") == sys.argv[1] and m.get("executable"):
        print(m["executable"])
        break' "$1"
}

run_rtt_test() {
    local example=$1
    local timeout=${RTT_TIMEOUTS[$example]:-60}
    local log_file="${LOG_DIR}/phase2_${example}.log"
    local build_log="${LOG_DIR}/phase2_${example}_build.log"
    local elf_path
    elf_path=$(artifact_path "$example")
    if [ -z "$elf_path" ] || [ ! -f "$elf_path" ]; then
        fail "$example: cargo did not say where it put the ELF (see $build_log)" >&2
        TOTAL_FAILED=$((TOTAL_FAILED + 1))
        # Recorded as a failed build is: the phase's count and its JSON say so too.
        JSON_RTT_TESTS=$(echo "$JSON_RTT_TESTS" | python3 -c "
import json,sys
tests=json.load(sys.stdin)
tests.append({'name':'$example','status':'BUILD_FAILED'})
print(json.dumps(tests))" 2>/dev/null || echo "$JSON_RTT_TESTS")
        PHASE_RESULTS+=("FAIL:$example")
        return 1
    fi

    # Build
    if ! cargo build --release --example "$example" --target "$TARGET" > "$build_log" 2>&1; then
        fail "$example: BUILD FAILED" >&2
        TOTAL_FAILED=$((TOTAL_FAILED + 1))
        JSON_RTT_TESTS=$(echo "$JSON_RTT_TESTS" | python3 -c "
import json,sys
tests=json.load(sys.stdin)
tests.append({'name':'$example','status':'BUILD_FAILED'})
print(json.dumps(tests))" 2>/dev/null || echo "$JSON_RTT_TESTS")
        PHASE_RESULTS+=("FAIL:$example")
        return 1
    fi

    # Flash + capture RTT
    timeout "$timeout" probe-rs run \
        --chip "$CHIP" \
        --protocol Swd \
        "$elf_path" \
        > "$log_file" 2>&1 &
    local pid=$!

    local waited=0
    while kill -0 "$pid" 2>/dev/null; do
        sleep 1
        waited=$((waited + 1))
        if [ "$waited" -ge "$timeout" ]; then
            break
        fi
        if grep -q "SUMMARY:\|ALL TESTS PASSED\|FAILED:" "$log_file" 2>/dev/null; then
            sleep 1
            kill "$pid" 2>/dev/null
            wait "$pid" 2>/dev/null
            break
        fi
        if [ -n "${RTT_PROOF[$example]:-}" ] \
            && grep -qE "${RTT_PROOF[$example]}" "$log_file" 2>/dev/null; then
            sleep 2
            kill "$pid" 2>/dev/null
            wait "$pid" 2>/dev/null
            break
        fi
        # The extensive suite's visual phase draws a pattern and then waits,
        # silently, for a person to confirm what the panel shows. Headless,
        # the automated phases are what can be judged: once the first draw
        # is logged, stop rather than spend the budget waiting for a hand.
        if [ "$example" = "extensive_hw_test" ] && [ "$INTERACTIVE" != true ] \
            && grep -q "=== Phase 3: Visual display tests ===" "$log_file" 2>/dev/null \
            && grep -q "TEST Display .*: PASS\|TEST Display .*: FAIL" "$log_file" 2>/dev/null; then
            sleep 3
            kill "$pid" 2>/dev/null
            wait "$pid" 2>/dev/null
            break
        fi
    done
    kill "$pid" 2>/dev/null
    wait "$pid" 2>/dev/null || true

    # Check probe errors
    if grep -qi "interface is busy\|Failed to open probe\|no probe found" "$log_file" 2>/dev/null; then
        fail "$example: PROBE ERROR (busy/missing)" >&2
        TOTAL_FAILED=$((TOTAL_FAILED + 1))
        JSON_RTT_TESTS=$(echo "$JSON_RTT_TESTS" | python3 -c "
import json,sys
tests=json.load(sys.stdin)
tests.append({'name':'$example','status':'PROBE_ERROR'})
print(json.dumps(tests))" 2>/dev/null || echo "$JSON_RTT_TESTS")
        PHASE_RESULTS+=("FAIL:$example")
        return 1
    fi

    local passed=0
    local failed=0
    local total=1
    if [ -n "${RTT_PROOF[$example]:-}" ]; then
        # Judged by its proof line (above) and nothing else that follows.
        if grep -qE "${RTT_PROOF[$example]}" "$log_file" 2>/dev/null; then
            passed=1
        else
            failed=1
            fail "$example: its proof line did not appear in ${timeout}s — /${RTT_PROOF[$example]}/" >&2
            grep -m3 "Error\|error\|Failed" "$log_file" >&2 || true
        fi
    else
        # Parse results
        local passed=0
        local failed=0
        local total=0

        while IFS= read -r line; do
            if echo "$line" | grep -qP 'TEST\s+\S+:\s+PASS'; then
                passed=$((passed + 1))
            elif echo "$line" | grep -qP 'TEST\s+\S+:\s+FAIL'; then
                failed=$((failed + 1))
            fi
        done < "$log_file"
        total=$((passed + failed))

        # Prefer SUMMARY line if present
        local summary_match
        summary_match=$(grep -oP 'SUMMARY:\s+\K(\d+)/(\d+)' "$log_file" 2>/dev/null | head -1 || true)
        if [ -n "$summary_match" ]; then
            passed=$(echo "$summary_match" | cut -d'/' -f1)
            total=$(echo "$summary_match" | cut -d'/' -f2)
            failed=$((total - passed))
        else
            # No summary line. What that means depends on what the suite owes:
            # a smoke example owes its heartbeat, a test suite owes its summary
            # (2026-12-20: a probe-rs that could not choose between two probes
            # was reported as PASS (0/0) for every suite).
            local said
            said=$(grep -c "TEST \|\[INFO" "$log_file" 2>/dev/null || true)
            if [ "$example" = "board_blinky" ]; then
                # The blink example never summarises: it owes its heartbeat.
                local blinks
                blinks=$(grep -c "blink " "$log_file" 2>/dev/null || true)
                passed=$blinks
                total=2
                if [ "$blinks" -ge 2 ]; then
                    failed=0
                else
                    failed=$((failed + 1))
                    fail "board_blinky: no heartbeat — the example did not run:" >&2
                    grep -m3 "Error\|error\|Failed" "$log_file" >&2 || true
                fi
            elif [ "$example" = "extensive_hw_test" ] && [ "$INTERACTIVE" != true ] \
                && grep -q "=== Phase 3: Visual display tests ===" "$log_file" 2>/dev/null; then
                # Judged on its automated phases: what ran, passed or failed;
                # the visual confirmations are named as the person's.
                passed=$(grep -c "TEST .*: PASS" "$log_file" 2>/dev/null || true)
                local failed_seen
                failed_seen=$(grep -c "TEST .*: FAIL" "$log_file" 2>/dev/null || true)
                total=$((passed + failed_seen))
                failed=$failed_seen
                warn "extensive_hw_test: ${passed} automated tests, ${failed_seen} failed; its visual phase needs a person (--interactive)" >&2
            elif [ "$said" -gt 0 ]; then
                failed=$((failed + 1))
                fail "$example: no SUMMARY line after ${timeout}s — it ran (${said} lines) and did not finish" >&2
            else
                failed=$((failed + 1))
                fail "$example: no SUMMARY line and nothing said — the suite did not run:" >&2
                grep -m3 "Error\|error\|Failed" "$log_file" >&2 || true
            fi
        fi

        if grep -q "ALL TESTS PASSED" "$log_file" 2>/dev/null; then
            failed=0
        fi
    fi

    # Check for crash
    if grep -qi "HardFault\|panicked\|panic\|exception" "$log_file" 2>/dev/null; then
        if [ $failed -eq 0 ]; then
            failed=1
        fi
    fi

    JSON_RTT_TESTS=$(echo "$JSON_RTT_TESTS" | python3 -c "
import json,sys
tests=json.load(sys.stdin)
tests.append({'name':'$example','status':'PASS' if $failed == 0 else 'FAIL','passed':$passed,'failed':$failed,'total':$total})
print(json.dumps(tests))" 2>/dev/null || echo "$JSON_RTT_TESTS")

    if [ $failed -eq 0 ]; then
        echo -e "  ${GREEN}[PASS]${NC} $example ($passed/$total)" >&2
        TOTAL_PASSED=$((TOTAL_PASSED + 1))
        PHASE_RESULTS+=("PASS:$example")
    else
        echo -e "  ${RED}[FAIL]${NC} $example ($passed/$total passed)" >&2
        TOTAL_FAILED=$((TOTAL_FAILED + 1))
        PHASE_RESULTS+=("FAIL:$example")
    fi
}

run_phase_rtt() {
    log "Phase 2: RTT Example Tests (${#RTT_TESTS[@]} suites)"
    local phase_passed=0
    local phase_failed=0

    for test in "${RTT_TESTS[@]}"; do
        # A suite that needs a person at the panel is not run, and not
        # passed, when nobody is there: it is skipped, by name.
        if [ "$test" = "test_visual_interactive" ] && [ "$INTERACTIVE" != true ]; then
            echo -e "  ${YELLOW}[SKIP]${NC} test_visual_interactive (interactive: a person at the panel; --interactive to run it)" >&2
            TOTAL_SKIPPED=$((TOTAL_SKIPPED + 1))
            JSON_RTT_TESTS=$(echo "$JSON_RTT_TESTS" | python3 -c "
import json,sys
tests=json.load(sys.stdin)
tests.append({'name':'test_visual_interactive','status':'SKIPPED','why':'interactive'})
print(json.dumps(tests))" 2>/dev/null || echo "$JSON_RTT_TESTS")
            PHASE_RESULTS+=("SKIP:test_visual_interactive")
            continue
        fi
        run_rtt_test "$test" || true
        sleep 3  # Release USB interface
    done

    # Count from PHASE_RESULTS
    for r in "${PHASE_RESULTS[@]}"; do
        local status="${r%%:*}"
        local name="${r#*:}"
        if [ "$status" = "PASS" ]; then
            phase_passed=$((phase_passed + 1))
        elif [ "$status" = "FAIL" ]; then
            phase_failed=$((phase_failed + 1))
        fi
    done

    JSON_RTT_PASSED=$phase_passed
    JSON_RTT_FAILED=$phase_failed

    if [ $phase_failed -eq 0 ]; then
        ok "Phase 2: ${phase_passed}/${#RTT_TESTS[@]} suites passed" >&2
    else
        fail "Phase 2: ${phase_passed} passed, ${phase_failed} failed (of ${#RTT_TESTS[@]})" >&2
    fi
    echo "" >&2
}

# ── Phase 3: USB CDC Tests ───────────────────────────────────────

run_usb_test() {
    local example=$1
    local python_script=$2
    local py_args=$3
    # The example's USB VID:PID, as its descriptor names it: what its port is found by.
    local usb_ids=$4
    local log_file="${LOG_DIR}/phase3_${example}.log"
    local build_log="${LOG_DIR}/phase3_${example}_build.log"
    local elf_path
    elf_path=$(artifact_path "$example")
    if [ -z "$elf_path" ] || [ ! -f "$elf_path" ]; then
        fail "$example: cargo did not say where it put the ELF (see $build_log)" >&2
        TOTAL_FAILED=$((TOTAL_FAILED + 1))
        # Recorded as a failed build is: the phase's count and its JSON say so too.
        JSON_USB_TESTS=$(echo "$JSON_USB_TESTS" | python3 -c "
import json,sys
tests=json.load(sys.stdin)
tests.append({'name':'$example','status':'BUILD_FAILED'})
print(json.dumps(tests))" 2>/dev/null || echo "$JSON_USB_TESTS")
        PHASE_RESULTS+=("FAIL:$example")
        return 1
    fi
    local bin_path
    bin_path=$(mktemp /tmp/hil_usb_XXXXXX.bin)

    # Build
    if ! cargo build --release --example "$example" --target "$TARGET" > "$build_log" 2>&1; then
        fail "$example: BUILD FAILED" >&2
        rm -f "$bin_path"
        TOTAL_FAILED=$((TOTAL_FAILED + 1))
        JSON_USB_TESTS=$(echo "$JSON_USB_TESTS" | python3 -c "
import json,sys
tests=json.load(sys.stdin)
tests.append({'name':'$example','status':'BUILD_FAILED'})
print(json.dumps(tests))" 2>/dev/null || echo "$JSON_USB_TESTS")
        PHASE_RESULTS+=("FAIL:$example")
        return 1
    fi

    # Convert to binary
    arm-none-eabi-objcopy -O binary "$elf_path" "$bin_path" 2>&1 | tee -a "$log_file" >&2

    # Flash
    if ! st-flash --connect-under-reset write "$bin_path" 0x08000000 >> "$log_file" 2>&1; then
        fail "$example: FLASH FAILED" >&2
        rm -f "$bin_path"
        TOTAL_FAILED=$((TOTAL_FAILED + 1))
        JSON_USB_TESTS=$(echo "$JSON_USB_TESTS" | python3 -c "
import json,sys
tests=json.load(sys.stdin)
tests.append({'name':'$example','status':'FLASH_FAILED'})
print(json.dumps(tests))" 2>/dev/null || echo "$JSON_USB_TESTS")
        PHASE_RESULTS+=("FAIL:$example")
        return 1
    fi
    rm -f "$bin_path"

    # Reset; the port is then found by what the example enumerates as, waiting for it.
    st-flash --connect-under-reset reset >> "$log_file" 2>&1 || true
    local test_port=""
    local rc=0
    if [ -n "$USB_PORT" ]; then
        test_port="$USB_PORT"
    else
        test_port=$(usb_port_for "$usb_ids" 15) || rc=$?
    fi

    if [ -z "$test_port" ]; then
        if [ "$rc" = 2 ] || [ "$rc" = 3 ]; then
            fail "$example: its port could not be chosen ($usb_ids)" >&2
        else
            fail "$example: no USB CDC port answers $usb_ids after 15 s" >&2
        fi
        acm_devices >&2
        fail "pass --port <device> if the board's is among them under another identity" >&2
        TOTAL_FAILED=$((TOTAL_FAILED + 1))
        JSON_USB_TESTS=$(echo "$JSON_USB_TESTS" | python3 -c "
import json,sys
tests=json.load(sys.stdin)
tests.append({'name':'$example','status':'NO_PORT'})
print(json.dumps(tests))" 2>/dev/null || echo "$JSON_USB_TESTS")
        PHASE_RESULTS+=("FAIL:$example")
        return 1
    fi

    # Run host-side test
    log "Running $python_script on $test_port..." >&2
    local full_py_args="--port $test_port $py_args"
    if python3 "$python_script" $full_py_args >> "$log_file" 2>&1; then
        echo -e "  ${GREEN}[PASS]${NC} $example" >&2
        TOTAL_PASSED=$((TOTAL_PASSED + 1))
        JSON_USB_TESTS=$(echo "$JSON_USB_TESTS" | python3 -c "
import json,sys
tests=json.load(sys.stdin)
tests.append({'name':'$example','status':'PASS'})
print(json.dumps(tests))" 2>/dev/null || echo "$JSON_USB_TESTS")
        PHASE_RESULTS+=("PASS:$example")
    else
        echo -e "  ${RED}[FAIL]${NC} $example" >&2
        TOTAL_FAILED=$((TOTAL_FAILED + 1))
        JSON_USB_TESTS=$(echo "$JSON_USB_TESTS" | python3 -c "
import json,sys
tests=json.load(sys.stdin)
tests.append({'name':'$example','status':'FAIL'})
print(json.dumps(tests))" 2>/dev/null || echo "$JSON_USB_TESTS")
        PHASE_RESULTS+=("FAIL:$example")
    fi
}

run_phase_usb() {
    log "Phase 3: USB CDC Tests"

    # 3a: USB CDC echo test
    # async_cdc_minimal is an echo: it answers `ECHO:` + the bytes and prints nothing by
    # itself, so it takes the echo check (usb_cdc_test.py waits for TEST lines a test
    # firmware prints — a pairing that could not pass; found on the board 2026-12-21).
    run_usb_test "async_cdc_minimal" "tests/usb_cdc_echo.py" "--timeout 30" "c0de:cafe" || true

    # 3b: USB CDC stress test
    run_usb_test "test_usb_cdc_stress" "tests/usb_cdc_stress.py" "--count 600" "16c0:27dd" || true

    local phase_passed=0
    local phase_failed=0
    for r in "${PHASE_RESULTS[@]}"; do
        local status="${r%%:*}"
        local name="${r#*:}"
        case "$name" in
            async_cdc_minimal|test_usb_cdc_stress)
                if [ "$status" = "PASS" ]; then
                    phase_passed=$((phase_passed + 1))
                else
                    phase_failed=$((phase_failed + 1))
                fi
                ;;
        esac
    done

    JSON_USB_PASSED=$phase_passed
    JSON_USB_FAILED=$phase_failed

    if [ $phase_failed -eq 0 ]; then
        ok "Phase 3: ${phase_passed}/2 passed" >&2
    else
        fail "Phase 3: ${phase_passed} passed, ${phase_failed} failed" >&2
    fi
    echo "" >&2
}

# ── Final report ──────────────────────────────────────────────────

print_report() {
    {
        echo ""
        echo "=========================================="
        echo "  HIL Test Results"
        echo "  $(date)"
        echo "  Commit: $(git rev-parse --short HEAD 2>/dev/null || echo 'unknown')"
        echo "=========================================="
        echo ""

        for r in "${PHASE_RESULTS[@]}"; do
            local status="${r%%:*}"
            local name="${r#*:}"
            if [ "$status" = "PASS" ]; then
                echo -e "  ${GREEN}[PASS]${NC} $name"
            elif [ "$status" = "SKIP" ]; then
                # A suite skipped by name (interactive, nobody at the panel) is
                # not a failure; before 2026-12-23 the table drew it red while
                # the totals and the report file said otherwise.
                echo -e "  ${YELLOW}[SKIP]${NC} $name"
            else
                echo -e "  ${RED}[FAIL]${NC} $name"
            fi
        done

        echo ""
        echo "  Total passed: $TOTAL_PASSED"
        echo "  Total failed: $TOTAL_FAILED"
        echo ""

        if [ $TOTAL_FAILED -eq 0 ]; then
            echo -e "  ${GREEN}ALL TESTS PASSED${NC}"
        else
            echo -e "  ${RED}${TOTAL_FAILED} TEST(S) FAILED${NC}"
        fi
        echo ""
        echo "  Report: $REPORT_FILE"
        echo "  Logs:   $LOG_DIR/"
        echo "=========================================="
    } | tee /dev/stderr >&2
}

write_report_file() {
    {
        echo "HIL Test Report"
        echo "Date: $(date)"
        echo "Commit: $(git rev-parse HEAD 2>/dev/null || echo 'unknown')"
        echo ""
        for r in "${PHASE_RESULTS[@]}"; do
            local status="${r%%:*}"
            local name="${r#*:}"
            echo "  [$status] $name"
        done
        echo ""
        echo "Total passed: $TOTAL_PASSED"
        echo "Total failed: $TOTAL_FAILED"
        if [ $TOTAL_FAILED -eq 0 ]; then
            echo "ALL TESTS PASSED"
        else
            echo "${TOTAL_FAILED} TEST(S) FAILED"
        fi
    } > "$REPORT_FILE"
}

print_json() {
    local commit
    commit=$(git rev-parse --short HEAD 2>/dev/null || echo "unknown")
    local ts
    ts=$(date -u +%Y-%m-%dT%H:%M:%SZ)

    python3 -c "
import json, sys
result = {
    'timestamp': '$ts',
    'git_commit': '$commit',
    'phases': {
        'hil': {'passed': $JSON_HIL_PASSED, 'failed': $JSON_HIL_FAILED, 'tests': $JSON_HIL_TESTS},
        'rtt': {'passed': $JSON_RTT_PASSED, 'failed': $JSON_RTT_FAILED, 'tests': $JSON_RTT_TESTS},
        'usb': {'passed': $JSON_USB_PASSED, 'failed': $JSON_USB_FAILED, 'tests': $JSON_USB_TESTS},
    },
    'total_passed': $TOTAL_PASSED,
    'total_failed': $TOTAL_FAILED,
    'success': $TOTAL_FAILED == 0,
}
print(json.dumps(result, indent=2))
"
}

# ── Argument parsing ──────────────────────────────────────────────

while [ $# -gt 0 ]; do
    case "$1" in
        --phase)
            RUN_HIL=false; RUN_RTT=false; RUN_USB=false
            case "${2:-}" in
                hil) RUN_HIL=true ;;
                rtt) RUN_RTT=true ;;
                usb) RUN_USB=true ;;
                *) echo "Unknown phase: ${2:-} (hil|rtt|usb)"; exit 1 ;;
            esac
            shift 2
            ;;
        --interactive) INTERACTIVE=true; shift ;;
        --skip)
            case "${2:-}" in
                hil) RUN_HIL=false ;;
                rtt) RUN_RTT=false ;;
                usb) RUN_USB=false ;;
                *) echo "Unknown phase: ${2:-} (hil|rtt|usb)"; exit 1 ;;
            esac
            shift 2
            ;;
        --rtt)     shift; RTT_LIST="${1:-}"; shift ;;
        --json)    JSON_OUTPUT=true; shift ;;
        --find)    FIND_PORT=true; shift ;;
        --port)    shift; USB_PORT="${1:-}"; shift ;;
        --list)    do_list; exit 0 ;;
        --help|-h) do_help; exit 0 ;;
        *) echo "Unknown option: $1"; do_help; exit 1 ;;
    esac
done

# --rtt: the phase-2 suites by name, each with the line that proves it ran. The battery's
# own four judge themselves (TEST lines, a SUMMARY, a heartbeat); an example that prints
# none of those — the display examples, the microphones, the register reads — is judged
# by its proof line: seen within the timeout, and no panic, is a pass. What the
# camera-only examples owe (a picture) is not a line, and they are not run this way.
declare -A RTT_PROOF=()
if [ -n "${RTT_LIST:-}" ]; then
    RUN_HIL=false; RUN_RTT=true; RUN_USB=false
    RTT_TESTS=()
    IFS=',' read -r -a _rtt_items <<< "$RTT_LIST"
    for item in "${_rtt_items[@]}"; do
        name="${item%%=*}"
        [ -z "$name" ] && continue
        RTT_TESTS+=("$name")
        if [[ "$item" == *=* ]]; then
            RTT_PROOF["$name"]="${item#*=}"
        fi
    done
fi
if [ -z "${RTT_LIST:-}" ]; then
    # The battery's fifth suite: the DCS reads. An example that prints no TEST line, judged
    # by the line that proves the panel answered — which is what the battery could not see
    # on 2026-12-22/23, when a change to the read loop made every DCS read on the board
    # unreadable and the battery stayed green: it forces the panel, and Auto-detect's failed
    # probes fall back silently.
    RTT_TESTS+=(panel_regs)
    RTT_PROOF[panel_regs]='PANELREG .. = [0-9A-Fa-f]'
fi

# ── Main ──────────────────────────────────────────────────────────

mkdir -p "$LOG_DIR"

check_prereqs

echo "=========================================="  >&2
echo "  HIL Test Runner — STM32F469I-DISCO"       >&2
echo "  $(date)"                                    >&2
echo "=========================================="  >&2
echo "" >&2

if [ "$RUN_HIL" = true ]; then
    run_phase_hil
fi

if [ "$RUN_RTT" = true ]; then
    run_phase_rtt
fi

if [ "$RUN_USB" = true ]; then
    run_phase_usb
fi

write_report_file
print_report

if [ "$JSON_OUTPUT" = true ]; then
    print_json
fi

if [ $TOTAL_FAILED -gt 0 ]; then
    exit 1
fi
exit 0
