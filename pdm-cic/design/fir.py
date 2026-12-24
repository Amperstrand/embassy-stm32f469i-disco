#!/usr/bin/env python3
"""The FIR in `pdm-cic`'s `Decimator`: designed again, and checked against the Rust.

    python3 pdm-cic/design/fir.py            # the design, and the Rust constant it gives
    python3 pdm-cic/design/fir.py --check    # exit 1 if the Rust's `HB` is not this design's

The chain around it: a second-order CIC by 32 brings the microphone's 1.25 Mbit/s to
39,062.5 Hz; the FIR works there; every second output is kept, to 19,531.25 Hz. So the
FIR has two jobs. In 0-8 kHz it is the inverse of the CIC's droop, and the cascade is
flat. From 11,531.25 Hz up to the 19,531.25 Hz Nyquist of its own rate it stops what it
can: the band that keeping every second output would fold onto 0-8 kHz, where no filter
at the lower rate could tell it from signal.

The design is weighted least squares on a dense grid, linear phase (odd length,
symmetric): the passband aimed at 1/CIC with one weight, the stopband aimed at zero with
another, the weights raised in turn until both meet their bounds. The taps are then
quantised to Q1.15 with the residue on the centre tap, so they sum to exactly 32768: unity
at DC.

What the design does not reach is said in the crate's tests: the second band that folds
in (31-47 kHz) lands inside the CIC's own stage, and is rejected by the CIC alone.

Only numpy. Deterministic: `np.linalg.lstsq` on a fixed grid. The taps are rounded to
sixteenths of a decibel's worth, and the script prints how far each sits from the middle
between two: a platform's last-bit differences in the solve cannot move a rounding whose
margin is above them.
"""
import re
import sys

import numpy as np

BIT_HZ = 1_250_000.0  # the microphone's clock, the rate of the kept bits
R = 32  # the CIC's decimation before the FIR
FS = BIT_HZ / R  # 39,062.5 Hz, the FIR's rate
NYQUIST = FS / 2
PB_EDGE = 8000.0  # the passband's edge
SB_LO = FS / 2 - PB_EDGE  # 11,531.25 Hz: the lowest frequency that folds onto 8 kHz
N = 41  # the taps
SB_TARGET_DB = -40.0  # the stopband's bound on the FIR alone


def cic_gain(f, r=R, order=2, fb=BIT_HZ):
    """A CIC's magnitude against frequency, DC gain 1: [(1 - z^-r) / (1 - z^-1)]^order."""
    f = np.asarray(f, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        num = np.sin(np.pi * f * r / fb)
        den = r * np.sin(np.pi * f / fb)
        g = (num / np.where(den == 0, 1e-30, den)) ** order
    return np.where(f == 0, 1.0, np.where(np.isfinite(g), g, 0.0))


def db(x):
    return 20.0 * np.log10(np.maximum(np.abs(np.asarray(x, dtype=float)), 1e-12))


def design(n=N, fs=FS, pb_edge=PB_EDGE, sb_lo=SB_LO, sb_target_db=SB_TARGET_DB, grid=8192, rounds=60):
    """The taps of the linear-phase FIR, `n` of them (odd), symmetric, unity at DC."""
    m = (n - 1) // 2
    f = np.linspace(0.0, fs / 2, grid)
    cosines = np.cos(2 * np.pi * np.outer(f, np.arange(m + 1)) / fs)
    in_pb, in_tr, in_sb = f <= pb_edge, (f > pb_edge) & (f < sb_lo), f >= sb_lo
    wanted = np.zeros_like(f)
    wanted[in_pb] = 1.0 / cic_gain(f[in_pb])
    cic = cic_gain(f[in_pb])
    w_pb, w_sb = 10.0, 10.0
    best = None
    for _ in range(rounds):
        weight = np.ones_like(f)
        weight[in_pb], weight[in_tr], weight[in_sb] = w_pb, 0.0, w_sb
        root = np.sqrt(weight)
        a = np.linalg.lstsq(cosines * root[:, None], wanted * root, rcond=None)[0]
        response = cosines @ a
        pb_dev = float(max(db(cic * response[in_pb]).max(), -db(cic * response[in_pb]).min()))
        sb_max = float(db(np.abs(response[in_sb]).max()))
        score = max(pb_dev / 0.45, 10.0 ** ((sb_max - sb_target_db) / 20.0))
        if best is None or score < best[0]:
            best = (score, a, pb_dev, sb_max)
        if score <= 1.0:
            break
        if pb_dev / 0.45 > 10.0 ** ((sb_max - sb_target_db) / 20.0):
            w_pb *= 1.5
        else:
            w_sb *= 1.5
    _, a, pb_dev, sb_max = best
    h = np.concatenate([a[1:][::-1] * 0.5, [a[0]], a[1:] * 0.5])  # the half-taps, each shared by two
    return h, {"passband_dev_db": pb_dev, "stopband_max_db": sb_max}


def quantise(h):
    """Q1.15, the rounding's residue on the centre tap: a sum of exactly 32768."""
    scaled = np.asarray(h, dtype=float) * 32768.0
    q = np.rint(scaled).astype(np.int64)
    margin = float(np.abs(scaled - np.floor(scaled) - 0.5).min())  # the nearest a tap comes to x.5
    q[(len(q) - 1) // 2] += 32768 - int(q.sum())
    return q, margin


def rust_hb(path):
    """The first 21 taps as `pdm-cic/src/lib.rs` holds them."""
    text = open(path).read()
    m = re.search(r"const HB: \[i16; 21\] = \[(.*?)\];", text, re.S)
    if not m:
        raise SystemExit("no `const HB: [i16; 21]` in %s" % path)
    return np.array([int(x) for x in re.findall(r"-?\d+", m.group(1))], dtype=np.int64)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    here = __file__.rpartition("/")[0]
    source = here + "/../src/lib.rs" if here else "../src/lib.rs"
    h, info = design()
    q, margin = quantise(h)
    half = q[:21]
    if "--check" in argv:
        held = rust_hb(source)
        if len(held) != 21 or not (held == half).all():
            differing = [(int(k), int(a), int(b)) for k, (a, b) in enumerate(zip(held, half, strict=True)) if a != b]
            print("HB in the Rust is not this design's: (index, Rust, designed) %s" % differing)
            return 1
        print("HB is this design's, all 21 taps; the closest rounding margin %.6f of a tap" % margin)
        return 0
    print("B/%d at %.1f Hz: passband within %.3f dB of flat with the CIC, stopband from %.2f kHz at %.1f dB" % (
        N, FS, info["passband_dev_db"], SB_LO / 1000, info["stopband_max_db"]))
    print("taps (Q1.15, sum %d); the first 21, as `HB`:" % q.sum())
    print("    " + ", ".join(str(int(v)) for v in half))
    print("closest a designed tap comes to the middle between two roundings: %.6f" % margin)
    return 0


if __name__ == "__main__":
    sys.exit(main())
