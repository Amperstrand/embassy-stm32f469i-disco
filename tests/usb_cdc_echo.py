#!/usr/bin/env python3
"""USB CDC echo check for the BSP's `async_cdc_minimal` firmware.

That example is an echo and prints nothing by itself: every packet it
receives it answers with `ECHO:` followed by the bytes. The two other
scripts here wait for `TEST` lines, which a test firmware prints and an
echo never does — so this suite could not pass with them (found on the
board 2026-12-21: the stress suite passed on the same port in the same
phase, and this one "received no test output").

This sends packets of differing sizes and expects `ECHO:` plus the same
bytes back, and reports in the form the other scripts and run_hil.sh read.

    python3 tests/usb_cdc_echo.py [--port /dev/ttyACM0] [--timeout 30] [--rounds 20]

Exit 0 iff every round echoed; 2 if pyserial is missing.
"""

import argparse
import sys
import time

try:
    import serial
except ImportError:
    print("ERROR: pyserial required. Install with: pip install pyserial")
    sys.exit(2)

DEFAULT_PORT = "/dev/ttyACM0"
DEFAULT_TIMEOUT = 30
DEFAULT_ROUNDS = 20
PREFIX = b"ECHO:"
ROUND_TIMEOUT = 3.0


def parse_args():
    parser = argparse.ArgumentParser(description="USB CDC echo check")
    parser.add_argument("--port", default=DEFAULT_PORT, help="Serial port")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help="Total timeout (seconds)")
    parser.add_argument("--rounds", type=int, default=DEFAULT_ROUNDS, help="Packets to send")
    return parser.parse_args()


def payload_for(round_no: int) -> bytes:
    """A different packet each round: lengths from 1 to 64 bytes, with CR/LF and binaries."""
    sizes = [1, 2, 7, 8, 15, 16, 31, 32, 33, 63, 64, 64, 40, 13, 5, 9, 17, 25, 48, 3]
    n = sizes[round_no % len(sizes)]
    body = bytes((round_no * 37 + i * 11) % 256 for i in range(n - 2)) + b"\r\n"
    return body


def echo_once(ser, payload: bytes) -> tuple[bool, str]:
    expected = PREFIX + payload
    ser.reset_input_buffer()
    ser.write(payload)
    ser.flush()
    got = bytearray()
    deadline = time.time() + ROUND_TIMEOUT
    while len(got) < len(expected) and time.time() < deadline:
        chunk = ser.read(len(expected) - len(got))
        if chunk:
            got.extend(chunk)
    if bytes(got) == expected:
        return True, ""
    return False, "sent %d bytes, expected %d back, got %d: %r" % (
        len(payload),
        len(expected),
        len(got),
        bytes(got[:40]),
    )


def main():
    args = parse_args()
    print(f"Connecting to {args.port}...")
    try:
        ser = serial.Serial(args.port, baudrate=115200, timeout=0.5)
    except serial.SerialException as e:
        print(f"ERROR: Cannot open {args.port}: {e}")
        sys.exit(1)
    print(f"Connected. {args.rounds} echo rounds (timeout {args.timeout}s)...")

    start = time.time()
    passed = failed = 0
    for round_no in range(args.rounds):
        if time.time() - start > args.timeout:
            print(f"TEST echo_{round_no}: FAIL (timeout)")
            failed += 1
            break
        ok, why = echo_once(ser, payload_for(round_no))
        if ok:
            passed += 1
            print(f"TEST echo_{round_no}: PASS")
        else:
            failed += 1
            print(f"TEST echo_{round_no}: FAIL ({why})")
    ser.close()

    print()
    print(f"Results: {passed} passed, {failed} failed, {passed + failed} total")
    if failed == 0 and passed == args.rounds:
        print(f"SUMMARY: {passed}/{args.rounds} passed")
        print("ALL TESTS PASSED")
        sys.exit(0)
    sys.exit(1)


if __name__ == "__main__":
    main()
