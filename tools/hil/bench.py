"""Bench-wrapped HIL for the STM32F469I-DISCO BSP (Amperstrand bench pattern).

The BSP's own ./run_hil.sh runs the three on-target phases; this wrapper
adds the bench contract around them — one board, one place, one wrapper
(2026-12-20):

    BenchLock FIRST -> the board's place on the canonical coordinator
    (identity comment) -> ./run_hil.sh <args> -> closing comment -> release.

The place is the board's, not the BSP's: the F469 on ai-legion-small is
`f469-specter-film` (its ST-Link's console port is the resource, so the
place holds the whole board, the debug port included). Every project that
touches a board acquires the board's place; none creates a place of its
own. The old `bsp-f469-hil` place was a per-project place on a retired
coordinator, bound to a microfips exporter token that the canonical
coordinator does not have.

The board is a labgrid development board: nothing of value is expected on
it, so the wrapper does not back up or restore by default (owner's rule,
2026-12-20) — the last image run_hil.sh left stays. `--backup` reads the
2 MiB back first and restores it after. Safety gate: fips-lab boards.toml
(key "stm32f469i-disco" must permit "flash").

Usage:
    python3 tools/hil/bench.py -- --list        # passthrough info args only
    python3 tools/hil/bench.py -- --skip usb    # phases 1-2 (no USB serial)
    python3 tools/hil/bench.py -- --phase hil   # embedded-test phase only
    python3 tools/hil/bench.py --backup -- --phase rtt   # with backup/restore

Environment: LABGRID_COORDINATOR, LABGRID_PLACE, BSP_HIL_ISSUE (the
tracking issue for the identity), BSP_BOARDS_TOML (the fips-lab registry).
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import time
import tomllib
from pathlib import Path

from tollgate_lab import acquire_bench_lock, ensure_run_headroom

REPO_ROOT = Path(__file__).resolve().parents[2]
BOARDS_TOML = Path(os.environ.get(
    "BSP_BOARDS_TOML",
    REPO_ROOT.parent / "fips-lab" / "fips_lab" / "boards.toml",
))

# One board, one place, one coordinator (2026-12-20). The coordinator is
# the canonical one (conwrt-bench docs/labgrid-coordination.md: "One
# coordinator now rules them all"); the old default, 192.168.13.221, is a
# retired coordinator that refuses connections. The place is the board's:
# the F469 on ai-legion-small is `f469-specter-film` there, whose resource
# is the ST-Link's own console port — the same ST-Link this wrapper flashes
# through — so acquiring it holds the whole board. The BSP no longer
# creates a place of its own (`bsp-f469-hil`, a per-project place on the
# retired coordinator, bound to a microfips exporter token): every project
# that touches a board acquires the board's place, and nothing else.
COORDINATOR = os.environ.get("LABGRID_COORDINATOR", "192.168.13.208:20408")
PLACE = os.environ.get("LABGRID_PLACE", "f469-specter-film")
# The identity the coordinator shows while the place is held:
# `<project>#<issue>~est=<duration>~<purpose>` (conwrt-bench
# tools/bench_take.py). The issue is the tracking issue of the run, if any.
ISSUE = os.environ.get("BSP_HIL_ISSUE", "")
BACKUP_DIR = Path(__file__).parent / "results"

STM32_REGISTRY_KEY = "stm32f469i-disco"  # gitleaks:allow board alias, not a credential
STM32_FLASH_BASE = 0x08000000
STM32_FLASH_SIZE = 0x200000  # 2 MiB (STM32F469NI)

# Args that only print information — no hardware is touched, so the
# backup/restore dance is skipped for them.
INFO_ONLY_ARGS = {"--list", "--help", "-h"}


class BenchError(RuntimeError):
    pass


def require_board(key: str, op: str) -> None:
    with open(BOARDS_TOML, "rb") as f:
        data = tomllib.load(f)
    spec = data.get("boards", {}).get(key)
    if spec is None:
        raise BenchError(f"board {key!r} is not in {BOARDS_TOML} — refusing {op}")
    if op not in spec.get("ops", []):
        raise BenchError(
            f"board {key!r} does not permit {op!r} (allowed: {spec.get('ops')})"
        )


# The identity every call is signed with (set in main): the bench's convention
# (conwrt-bench docs/labgrid-coordination.md, "Identify and release your holds")
# is LG_USERNAME='<project>#<issue>~est=<duration>~<purpose>', so that `who`
# shows who holds a place, why, and for how long. An unsigned hold (bare
# user@host) answers none of the three.
IDENTITY = os.environ.get("LG_USERNAME", "")


def lg(args: list[str], timeout_s: int = 15) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    if IDENTITY:
        env["LG_USERNAME"] = IDENTITY
    return subprocess.run(
        ["labgrid-client", "-x", COORDINATOR, "-p", PLACE, *args],
        capture_output=True, text=True, timeout=timeout_s, env=env,
    )


def note(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


STLINK_VIDPID = "0483:374b"  # ST-LINK/V2-1, the Discovery board's on-board debugger
STLINK_SERIAL_IN_PATH = re.compile(r"STLink_([0-9A-Za-z]+)-if")


def resolve_probe() -> str | None:
    """probe-rs's selector for the board's ST-Link, read from the board's place.

    The place's console resource is the ST-Link's own serial port, so the
    port path carries the ST-Link's serial; nothing is hardcoded here — the
    serial lives in the bench's exporter config, the bench's single source
    of truth. With more than one probe on a host, probe-rs must be told
    which one (PROBE_RS_PROBE), or it asks and reads an empty answer.
    """
    shown = lg(["show"], timeout_s=30).stdout
    found = STLINK_SERIAL_IN_PATH.search(shown)
    if not found:
        return None
    return f"{STLINK_VIDPID}:{found.group(1)}"


def bench_lock():
    """BenchLock first: the stock one. A lock file this user cannot write is
    an error, and the run stops: a bench lock that is not taken is no lock,
    which is the collision it exists to prevent. The stock makes its file
    0o666 (tollgate-lab #37); a file that is not was made before that, or
    by an older copy: `chmod 666` it, or pull tollgate-lab."""
    try:
        return acquire_bench_lock("amperstrand-bench")
    except PermissionError as error:
        raise BenchError(
            f"the bench lock file is not writable by this user ({error}): it is meant to "
            "be 0o666 (tollgate-lab #37 makes it so) — chmod 666 it, or pull tollgate-lab; "
            "not running without the lock"
        ) from error


def _st_flash(*args: str, timeout: int = 300) -> subprocess.CompletedProcess:
    result = subprocess.run(
        ["st-flash", "--connect-under-reset", *args],
        capture_output=True, text=True, timeout=timeout,
    )
    if result.returncode != 0:
        raise BenchError(f"st-flash {' '.join(args)} failed: {result.stderr[-500:]}")
    return result


def backup_stm32(dest: Path) -> Path:
    require_board(STM32_REGISTRY_KEY, "flash")
    _st_flash("read", str(dest), hex(STM32_FLASH_BASE), hex(STM32_FLASH_SIZE), timeout=600)
    return dest


def flash_stm32(bin_path: Path) -> None:
    require_board(STM32_REGISTRY_KEY, "flash")
    subprocess.run(["pkill", "-9", "st-flash"], capture_output=True)
    time.sleep(1)
    _st_flash("write", str(bin_path), hex(STM32_FLASH_BASE))
    # st-flash write alone leaves the target wedged on this board (USB dead
    # until an explicit reset — gm65 bench lesson 2026-09-08/09)
    _st_flash("reset", timeout=60)


def restore_stm32(backup: Path) -> None:
    flash_stm32(backup)


def wait_for_probe(timeout_s: float = 20.0) -> None:
    """st-flash and probe-rs race on this stlink: right after an st-flash
    op, probe-rs can briefly see no probe (bench-verified 2026-09-12).
    Block until probe-rs lists the ST-Link again."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        r = subprocess.run(["probe-rs", "list"], capture_output=True, text=True)
        if "0483:374b" in r.stdout:
            return
        time.sleep(2)
    raise BenchError(f"ST-Link not visible to probe-rs within {timeout_s}s")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument(
        "--backup", action="store_true",
        help="read the board's 2 MiB of flash first and restore it after (off by "
             "default: a labgrid development board is expected to carry nothing "
             "of value — owner's rule, 2026-12-20)",
    )
    ap.add_argument("--keep", action="store_true", help="with --backup: skip the restore")
    ap.add_argument("run_hil_args", nargs=argparse.REMAINDER,
                    help="args after '--' pass through to ./run_hil.sh")
    args = ap.parse_args()

    hil_args = [a for a in args.run_hil_args if a != "--"]
    info_only = hil_args and set(hil_args) <= INFO_ONLY_ARGS

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    require_board(STM32_REGISTRY_KEY, "flash")
    purpose = " ".join(["run_hil", *hil_args]) or "run_hil (all phases)"
    # A slash in the identity breaks labgrid: it stores the holder as "host/user" and
    # splits it back on "/", so a release, an acquire and `who` all crash on it — the
    # place stays acquired and nobody can list the coordinator. On 2026-12-23 an --rtt
    # proof line ("samples/s") did it: the release crashed after the run, the wrapper
    # printed "released", and the place was freed by calling the coordinator's
    # ReleasePlace directly. The purpose is only what `who` shows, so its slashes
    # become the one labgrid does not split on.
    purpose = purpose.replace("/", "\u2215")
    identity = f"embassy-stm32f469i-disco#{ISSUE or 'hil'}~est=45m~{purpose}"
    global IDENTITY
    if "/" in identity:
        raise BenchError(f"LG_USERNAME must not contain '/': {identity!r} — sign it as "
                         "'<project>#<issue>~est=<duration>~<purpose>'")
    IDENTITY = identity

    with bench_lock():
        hygiene = ensure_run_headroom()
        if hygiene.acted:
            note(f"disk hygiene: {hygiene.actions}")

        acquired = lg(["acquire"])
        note(f"place {PLACE} acquire rc={acquired.returncode}")
        if acquired.returncode != 0:
            raise BenchError(f"could not acquire {PLACE} on {COORDINATOR}: "
                             f"{acquired.stderr.strip()[-300:]}")
        # The hold is signed (LG_USERNAME above, what `who` shows); the comment
        # is what stays on the place after the release.
        lg(["set-comment", f"{identity} (window per the owner's rule for labgrid "
                           "development boards: no backup, the last image stays)"])

        # The board's ST-Link, from the board's place, so that probe-rs does
        # not have to ask which probe (PROBE_RS_PROBE is read by every
        # probe-rs command, cargo's runner included).
        probe = resolve_probe()
        if probe:
            os.environ["PROBE_RS_PROBE"] = probe
            note(f"probe-rs probe: {probe} (the board's ST-Link, from the place)")
        else:
            note("no ST-Link serial in the place's resources; PROBE_RS_PROBE left unset "
                 "(run_hil.sh fails fast if the host has more than one probe)")

        backup = None
        try:
            if args.backup and not info_only:
                backup = BACKUP_DIR / f"f469-backup-{time.strftime('%Y%m%d-%H%M%S')}.bin"
                note(f"backing up F469 -> {backup}")
                backup_stm32(backup)
                wait_for_probe()
                note("backup done, probe visible")

            if not info_only:
                # The acquire re-attaches the ST-Link (it leaves the local bus and
                # comes back through the place), and run_hil.sh's first act is
                # `probe-rs list`: on 2026-12-23 that check ran inside the
                # re-enumeration and answered "No debug probe detected" two
                # seconds after the acquire, with the probe listed a minute
                # later. The same race the backup path already waits out.
                wait_for_probe()
                note("probe visible to probe-rs")

            note(f"run_hil.sh {' '.join(hil_args) or '(all phases)'}")
            rc = subprocess.call(["./run_hil.sh", *hil_args], cwd=REPO_ROOT)
            note(f"run_hil.sh rc={rc}")
            return rc
        finally:
            if backup is not None and not args.keep:
                note("restoring pre-session F469 image")
                restore_stm32(backup)
                note("restore done")
            closing = ("info only: nothing was run, the board carries what it did"
                       if info_only else "the board carries the last image run_hil.sh left")
            lg(["set-comment", f"window closed {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} UTC: {closing}"])
            released = lg(["release"])
            shown = lg(["show"], timeout_s=30).stdout
            if released.returncode == 0 and re.search(r"^\s*acquired:\s*None", shown, re.M):
                note(f"place {PLACE} released")
            else:
                # Never say "released" for a place still held: the next lane finds it taken,
                # and the coordinator's `who` may be broken for everybody (2026-12-23).
                note(f"PLACE {PLACE} NOT RELEASED — rc={released.returncode}; "
                     f"{released.stderr.strip()[-200:] or shown.strip()[-200:]}")
                rc = 2 if rc == 0 else rc


if __name__ == "__main__":
    sys.exit(main())
