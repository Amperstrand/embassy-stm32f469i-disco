//! Decimators for a PDM microphone as the IMP34DT05 drives one: its data on the wire
//! for half of each clock period, high-impedance for the other half (its datasheet, Table 6;
//! ST's AN5027 — two microphones share a wire that way). A receiver sampling at twice the
//! clock sees one sample of data and one of a floating line in every pair; both decimators
//! here keep one of each pair.
//!
//! [`Cic`] is the second-order CIC alone. [`Decimator`] is the chain the microphone path
//! uses: the CIC by 32, a 41-tap FIR at 39 kHz that lifts the CIC's droop and stops the band
//! that would fold in, every second output kept, and an 18-Hz high-pass that takes the
//! offset with it. Why each stage, and what ST's own filter may and may not lend, is in the
//! BSP's `docs/microphones.md`.
//!
//! Pure logic, with no hardware in it, so that the host can test it:
//! `cargo test -p pdm-cic`.
#![no_std]
#![warn(missing_docs)]

#[cfg(test)]
extern crate std;

/// Which of every two bits on the wire is the microphone's data, as [`Cic`] and
/// [`Decimator`] both pair them: the `select`-th of each pair.
#[derive(Clone, Copy)]
struct Pair {
    select: u8,
    seen: u8,
}

impl Pair {
    const fn new(select: u8) -> Self {
        Pair {
            select: select & 1,
            seen: 0,
        }
    }

    #[inline]
    fn take(&mut self) -> bool {
        let take = self.seen == self.select;
        self.seen ^= 1;
        take
    }
}

/// A second-order CIC decimator: `decimation` kept bits in, one sample out, filling an `i16`.
/// In wrapping arithmetic, as a CIC is (Hogenauer).
#[derive(Clone, Copy)]
pub struct Cic {
    decimation: usize,
    i1: i32,
    i2: i32,
    c1: i32,
    c2: i32,
    n: usize,
    /// Outputs so far: the first two are the combs filling, not signal.
    primed: u8,
    pair: Pair,
}

impl Cic {
    /// A decimator keeping the `select`-th bit of every pair (0 or 1 — which one is the
    /// microphone's data is the board's L/R strap and the clock's phase to say) and making
    /// a sample of every `decimation` kept bits. Panics if `decimation` is not at least two.
    pub const fn new(decimation: usize, select: u8) -> Self {
        assert!(decimation > 1, "no decimation");
        Self {
            decimation,
            i1: 0,
            i2: 0,
            c1: 0,
            c2: 0,
            n: 0,
            primed: 0,
            pair: Pair::new(select),
        }
    }

    /// A halfword from the wire, most significant bit first; a sample when `decimation`
    /// kept bits have made one. The first two samples are never given out: the combs are
    /// still filling, and their output then is the integrators' state, not signal.
    pub fn push(&mut self, half: u16) -> Option<i16> {
        let mut out = None;
        for bit in (0..16).rev() {
            // Every second bit on the wire is the microphone's; the other is a floating line.
            if !self.pair.take() {
                continue;
            }
            let x = if half & (1 << bit) != 0 { 1 } else { -1 };
            self.i1 = self.i1.wrapping_add(x);
            self.i2 = self.i2.wrapping_add(self.i1);
            self.n += 1;
            if self.n == self.decimation {
                self.n = 0;
                let y = self.i2;
                let d1 = y.wrapping_sub(self.c1);
                let d2 = d1.wrapping_sub(self.c2);
                self.c1 = y;
                self.c2 = d1;
                // The gain of a second-order CIC is (R M)^2 over an input of ±1; scaled so
                // that a full-scale input fills an i16.
                let full = 32768 / (self.decimation * self.decimation) as i32;
                if self.primed < 2 {
                    self.primed += 1;
                } else {
                    out = Some((d2 * full).clamp(i16::MIN as i32, i16::MAX as i32) as i16);
                }
            }
        }
        out
    }

    /// The samples a second a decimator gives for `kept_bits_a_second` kept bits. With a
    /// source that drives its data for half of each clock, as the IMP34DT05 does, the kept
    /// bits come at the source's clock — not at the link's, which sees twice as many.
    /// Panics (at compile time, for constants) if `decimation` is zero.
    pub const fn samples_per_second(kept_bits_a_second: u32, decimation: usize) -> u32 {
        assert!(decimation > 0, "no decimation");
        kept_bits_a_second / decimation as u32
    }
}

/// The CIC's decimation in [`Decimator`]: 32 kept bits to a sample at 39,062.5 Hz.
const R: usize = 32;

/// A second-order CIC by 32: [`Cic`]'s arithmetic at one decimation. Its integrators are
/// two fields that whoever pushes bits adds to — eight rounds for a halfword of the wire,
/// kept in that function's registers between the loads and the stores — and its combs are
/// [`Self::comb`], run when 32 bits have made a sample.
#[derive(Clone, Copy)]
struct Cic32 {
    i1: i32,
    i2: i32,
    c1: i32,
    c2: i32,
    n: u8,
    primed: u8,
}

impl Cic32 {
    const fn new() -> Self {
        Cic32 {
            i1: 0,
            i2: 0,
            c1: 0,
            c2: 0,
            n: 0,
            primed: 0,
        }
    }

    /// One kept bit, ±1. A sample every 32; the first two are the combs filling.
    /// The tests' way in: the wire's halfwords go through [`Chain::push_halfword`].
    #[cfg(test)]
    #[inline]
    fn push_bit(&mut self, x: i32) -> Option<i16> {
        self.i1 = self.i1.wrapping_add(x);
        self.i2 = self.i2.wrapping_add(self.i1);
        self.n += 1;
        if self.n != R as u8 {
            return None;
        }
        self.n = 0;
        self.comb()
    }

    /// The combs on the integrator's last value: a sample of the CIC, the first two left
    /// out while they fill.
    #[inline]
    fn comb(&mut self) -> Option<i16> {
        let y = self.i2;
        let d1 = y.wrapping_sub(self.c1);
        let d2 = d1.wrapping_sub(self.c2);
        self.c1 = y;
        self.c2 = d1;
        if self.primed < 2 {
            self.primed += 1;
            return None;
        }
        // The gain on ±1 bits is R², and |d2| is at most that: 32768 / R² fills an i16.
        Some(d2.wrapping_mul(32768 / (R * R) as i32).clamp(-32768, 32767) as i16)
    }
}

/// The FIR's first 21 taps, Q1.15: a 41-tap linear-phase kernel at 39,062.5 Hz that is
/// the inverse of the CIC's droop to 8 kHz and a stopband from 11.5 kHz, and sums to
/// exactly 32768. Designed by weighted least squares on the host (the BSP's
/// `docs/microphones.md` says where the design and its script are).
const HB: [i16; 21] = [
    0, -23, -1, 66, 2, -146, -4, 279, 8, -487, -17, 806, 34, -1303, -74, 2147, 187, -3923, -730,
    10773, 17580,
];

/// The 41-tap FIR: symmetric, `HB[20]` at its centre.
///
/// Its history is a line of 82 places in which every input is written twice, 41 apart, and
/// the place moves down by one each time: the 41 inputs an output needs are then always
/// contiguous behind it, with nothing to slide. (It was a sliding 41: a `memmove` of 80
/// bytes for every output, 39,062 times a second.) Each input is kept as a word, so that a
/// load brings it whole: as a halfword, each of the 41 loads had to be widened, and paid
/// the memory twice.
#[derive(Clone, Copy)]
struct Fir41 {
    z: [i32; 82],
    /// Where the last input was written, and 41 places below it.
    pos: usize,
}

impl Fir41 {
    const fn new() -> Self {
        Fir41 {
            z: [0; 82],
            pos: 40,
        }
    }

    /// Takes an input, and evaluates the FIR on it only when `evaluate` is set, giving the
    /// output then, rounded and clamped to i16. [`Decimator`] keeps every second output, and
    /// asks for only those.
    #[inline]
    fn push(&mut self, x: i16, evaluate: bool) -> Option<i16> {
        self.pos = if self.pos == 0 { 40 } else { self.pos - 1 };
        let p = self.pos;
        self.z[p] = x as i32;
        self.z[p + 41] = x as i32;
        if !evaluate {
            return None;
        }
        // The centre tap alone; each other tap with the two inputs it shares it with. Every
        // product is 32-bit — a tap is at most 17,580, a pair of inputs at most 65,535 — and
        // only the sum needs more: on a Cortex-M4 a 64-bit product is four instructions
        // where this is one.
        let z = &self.z[p..p + 41];
        let mut acc: i64 = i64::from(HB[20] as i32 * z[20]);
        for k in 0..20 {
            acc += i64::from(HB[k] as i32 * (z[k] + z[40 - k]));
        }
        Some((((acc + 16384) >> 15) as i32).clamp(-32768, 32767) as i16)
    }
}

/// The high-pass's pole, 0.9942017 in Q23: an 18 Hz corner at 19,531.25 Hz.
const R_Q23: i64 = 8_340_033;

/// A first-order high-pass, `y = x − x⁻¹ + R·y⁻¹`, with its state in 256ths of an LSB. In
/// whole LSBs the rounding leaves a dead band as wide as 86 LSB, in which an offset stays:
/// in 256ths it is under one (the design's bit-exact run measured both).
#[derive(Clone, Copy)]
struct HighPass {
    ys: i64,
    x_prev: Option<i16>,
}

impl HighPass {
    const fn new() -> Self {
        HighPass {
            ys: 0,
            x_prev: None,
        }
    }

    #[inline]
    fn push(&mut self, x: i16) -> i16 {
        let x_prev = self.x_prev.replace(x).unwrap_or(x);
        let d = ((x as i64) - (x_prev as i64)) << 8;
        self.ys = d + ((R_Q23 * self.ys + (1 << 22)) >> 23);
        ((self.ys >> 8) as i32).clamp(-32768, 32767) as i16
    }
}

/// What [`Decimator`] keeps back when its clock starts: 60 ms.
///
/// Ten milliseconds are the microphone's: from its first clock to valid data, by its
/// datasheet. The fifty after them are the high-pass's: an 18 Hz corner is a time constant
/// of 8.8 ms, and five of those leave a thousandth of whatever the microphone's start-up
/// left in it. (It was ten milliseconds in all, and the high-pass began from rest at the
/// first sample given out, with the signal already mid-swing: its answer then carried a
/// step as large as that first sample, fading over the next fifty. On the board the boot
/// check read a tone at nine tenths of full scale as the rail, 32767.)
const START_UP_SAMPLES: u32 = 1172;

/// From a microphone's kept bits to samples at 19,531.25 Hz: [`Cic32`], [`Fir41`], every
/// second output, [`HighPass`]. The first [`START_UP_SAMPLES`] are not given out.
#[derive(Clone, Copy)]
struct Chain {
    cic: Cic32,
    fir: Fir41,
    dc: HighPass,
    k: u32,
    dropped: u32,
}

impl Chain {
    const fn new() -> Self {
        Chain {
            cic: Cic32::new(),
            fir: Fir41::new(),
            dc: HighPass::new(),
            k: 0,
            dropped: 0,
        }
    }

    /// One kept bit, ±1. The tests' way in: the wire's halfwords go by `push_halfword`.
    #[cfg(test)]
    #[inline]
    fn push_bit(&mut self, x: i32) -> Option<i16> {
        let s = self.cic.push_bit(x)?;
        self.after_cic(s)
    }

    /// Eight kept bits of one halfword of the wire, each beside a bit that is not read:
    /// `select` says which of every pair they are on the wire (0: bit 15 down by 2; 1:
    /// bit 14), most significant first. A sample when one is due.
    ///
    /// This runs for every halfword the link brings, 156,250 times a second, so the eight
    /// rounds of the CIC are made here, with the integrators in registers from their load to
    /// their store, and nothing is called between: what follows a sample of its own — the
    /// FIR, the keeping of every second output, the start-up's discard, the high-pass — is
    /// another function, reached once in four halfwords. On the board on 2026-12-24 this
    /// was eight calls a halfword, each reloading the chain's state: 1,193 cycles where the
    /// arithmetic is a few dozen, and the reader fell a fifth behind the wire.
    #[inline]
    fn push_halfword(&mut self, data: u16, select: u32) -> Option<i16> {
        // the first bit in time to bit 15, wherever on the wire the halfword keeps them
        let data = (data & (0xAAAA >> select)) << select;
        let cic = &mut self.cic;
        let (mut i1, mut i2) = (cic.i1, cic.i2);
        for k in 0..8 {
            i1 = i1.wrapping_add(if data & (1 << (15 - 2 * k)) != 0 {
                1
            } else {
                -1
            });
            i2 = i2.wrapping_add(i1);
        }
        cic.i1 = i1;
        cic.i2 = i2;
        cic.n += 8;
        if cic.n != 32 {
            return None;
        }
        cic.n = 0;
        let s = cic.comb()?;
        self.after_cic(s)
    }

    /// What comes after the CIC, once its 32 bits make a sample. Once in 32 kept bits.
    #[inline(never)]
    fn after_cic(&mut self, s: i16) -> Option<i16> {
        self.k += 1;
        // The FIR is linear phase: keeping every second output is the decimation by 2, so
        // only every second one is evaluated at all.
        let y = self.fir.push(s, self.k % 2 == 1)?;
        // The high-pass runs from the first sample it is given, start-up or not: it settles
        // while the start-up is kept back.
        let y = self.dc.push(y);
        if self.dropped < START_UP_SAMPLES {
            self.dropped += 1;
            return None;
        }
        Some(y)
    }
}

/// The microphone's path, from the wire to samples: a second-order CIC by 32, a 41-tap
/// FIR at 39,062.5 Hz that lifts the CIC's droop and stops the band that would fold in,
/// every second output kept, and an 18-Hz high-pass.
///
/// For an IMP34DT05 clocked at 1.25 MHz: a sample every 64 kept bits, 19,531.25 a second.
/// What that buys over [`Cic`], as the host tests measure it through this code: the
/// passband flat within a tenth of a decibel from 200 Hz to 8 kHz, where the CIC alone
/// falls 5 dB by 8 kHz; the first band that folds in on decimating, 11.5–27.5 kHz, more
/// than 50 dB down, where the CIC alone gives 11; and the microphone's offset taken out,
/// where the CIC passes it. On a 180-MHz Cortex-M4, on the board, the whole of it is about
/// a sixth of the core: a hundred cycles a halfword for the CIC, six hundred for each FIR
/// output — with the flash accelerator on, which the HAL's `init` leaves off.
///
/// The first 60 ms after [`Decimator::new`] are made and not given out: the microphone's
/// start-up, ten milliseconds by its datasheet, and the high-pass's settling after it.
#[derive(Clone, Copy)]
pub struct Decimator {
    /// Which of every two bits on the wire is the microphone's: 0 or 1.
    select: u8,
    chain: Chain,
}

impl Decimator {
    /// A decimator keeping the `select`-th bit of every pair on the wire (0 or 1 — which
    /// one is the microphone's data is the board's L/R strap and the clock's phase to say),
    /// its clock starting now.
    pub const fn new(select: u8) -> Self {
        Decimator {
            select: select & 1,
            chain: Chain::new(),
        }
    }

    /// A halfword from the wire, most significant bit first; a sample when one is due
    /// (every 64 kept bits, after the first 10 ms).
    pub fn push(&mut self, half: u16) -> Option<i16> {
        let select = self.select as u32;
        self.chain.push_halfword(half, select)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::vec::Vec;

    /// A first-order sigma-delta over a signal, as a microphone's: the error accumulates
    /// the input less the output, ±16384, and the bit is on when it is not negative. Each
    /// bit goes on the wire once, on the selected half; the other half carries a pattern.
    fn pdm(signal: impl Fn(usize) -> i32, bits: usize, select: u8) -> Vec<u16> {
        let mut err = 0i32;
        let mut out = Vec::new();
        for k in 0..bits * 2 {
            let is_data = k % 2 == select as usize;
            let on = if is_data {
                err += signal(k / 2);
                let on = err >= 0;
                err -= if on { 16384 } else { -16384 };
                on
            } else {
                // what a floating line next to a clock reads: a pattern with no relation to the signal
                (k * 7 + k / 3) & 0x11 != 0
            };
            if k % 16 == 0 {
                out.push(0);
            }
            if on {
                *out.last_mut().unwrap() |= 1 << (15 - k % 16);
            }
        }
        out
    }

    const DEC: usize = 64;

    #[test]
    fn silence_is_quiet_and_a_tone_is_loud() {
        for select in [0u8, 1] {
            // Silence: the error swings and the bits alternate; the output stays about zero.
            let mut c = Cic::new(DEC, select);
            let mut worst = 0i16;
            for h in pdm(|_| 0, DEC * 40, select) {
                if let Some(s) = c.push(h) {
                    worst = worst.max(s.saturating_abs());
                }
            }
            assert!(worst <= 64, "select {select}: silence {worst}");

            // A 500 Hz tone at ninety per cent of full scale, a bit clocked every 0.8 µs.
            let mut c = Cic::new(DEC, select);
            let mut peak = 0i16;
            let half = pdm(
                |k| {
                    (0.9 * 16384.0
                        * (2.0 * core::f32::consts::PI * 500.0 * k as f32 / 1_250_000.0).sin())
                        as i32
                },
                DEC * 40,
                select,
            );
            for h in half {
                if let Some(s) = c.push(h) {
                    peak = peak.max(s.saturating_abs());
                }
            }
            assert!(peak > 20000, "select {select}: peak {peak}");
        }
    }

    #[test]
    fn the_other_half_of_the_wire_is_not_read() {
        // The same data on the selected half, anything on the other: the output is the same.
        let mut a = Cic::new(DEC, 0);
        let mut b = Cic::new(DEC, 0);
        let data = pdm(|k| (k as i32 % 7 - 3) * 2000, DEC * 8, 0);
        let mut with_noise = data.clone();
        for h in with_noise.iter_mut() {
            *h ^= 0x5555; // flips the odd bits only
        }
        let oa: Vec<i16> = data.iter().filter_map(|h| a.push(*h)).collect();
        let ob: Vec<i16> = with_noise.iter().filter_map(|h| b.push(*h)).collect();
        assert_eq!(oa, ob);
        assert_eq!(oa.len(), 8 - 2);
    }

    #[test]
    fn sixteen_halfwords_make_two_samples_after_the_first_two() {
        let mut c = Cic::new(DEC, 0);
        let mut outs = 0;
        for h in [0u16; 16] {
            if c.push(h).is_some() {
                outs += 1;
            }
        }
        assert_eq!(outs, 0, "the first two outputs are the combs filling");
        for h in [0u16; 16].iter().chain([0xffffu16; 16].iter()) {
            if c.push(*h).is_some() {
                outs += 1;
            }
        }
        assert_eq!(outs, 4);
    }

    #[test]
    fn a_second_of_the_microphone_s_bits_makes_19531_samples() {
        // One second as the board sees it: the microphone clocked at 1.25 MHz, each bit on
        // the wire once with a floating line beside it — 2.5 million bits, 156,250 halfwords.
        const MIC_CLOCK_HZ: u32 = 1_250_000;
        assert_eq!(Cic::samples_per_second(MIC_CLOCK_HZ, DEC), 19_531);
        let mut c = Cic::new(DEC, 0);
        let mut outs = 0usize;
        for _ in 0..(MIC_CLOCK_HZ * 2 / 16) {
            if c.push(0).is_some() {
                outs += 1;
            }
        }
        // The first two outputs are the combs filling, and are not given out.
        assert_eq!(
            outs + 2,
            Cic::samples_per_second(MIC_CLOCK_HZ, DEC) as usize
        );
    }

    #[test]
    #[should_panic(expected = "no decimation")]
    fn a_decimation_of_one_is_refused() {
        let _ = Cic::new(1, 0);
    }
}

/// [`Decimator`] against a microphone made on the host: a first-order sigma-delta over a
/// signal, one bit per clock at 1.25 MHz, fed through the chain as it is. Every number the
/// type's documentation quotes is measured here, and the bare [`Cic`] is measured the same
/// way beside it.
#[cfg(test)]
mod chain {
    use super::*;
    use std::f64::consts::PI;
    use std::vec::Vec;

    /// The microphone's clock: the rate of the kept bits.
    const BIT_HZ: f64 = 1_250_000.0;
    /// The rate of the samples out.
    const OUT_HZ: f64 = 19_531.25;
    /// Seconds of signal per run: the last three quarters are measured, the first settling.
    const SECS: f64 = 1.2;

    fn tone(f: f64, a: f64) -> impl Fn(usize) -> f64 {
        move |k| a * (2.0 * PI * f * k as f64 / BIT_HZ).sin()
    }

    fn each_bit(signal: impl Fn(usize) -> f64, mut each: impl FnMut(i32)) {
        // a first-order sigma-delta: the error accumulates the signal less than the output
        let mut err = 0.0f64;
        for k in 0..(SECS * BIT_HZ) as usize {
            let on = err >= 0.0;
            err += signal(k) - if on { 1.0 } else { -1.0 };
            each(if on { 1 } else { -1 });
        }
    }

    /// The chain on kept bits.
    fn heard(signal: impl Fn(usize) -> f64) -> Vec<f64> {
        let mut c = Chain::new();
        let mut v = Vec::new();
        each_bit(signal, |b| {
            if let Some(s) = c.push_bit(b) {
                v.push(s as f64);
            }
        });
        v
    }

    /// The bare CIC through its own `push`, as `Microphones` fed it before: eight kept bits
    /// to a halfword, each beside a zero where the wire has its other half.
    fn heard_by_the_cic(signal: impl Fn(usize) -> f64) -> Vec<f64> {
        let mut c = Cic::new(64, 0);
        let mut v = Vec::new();
        let (mut half, mut k) = (0u16, 0usize);
        each_bit(signal, |b| {
            if b == 1 {
                half |= 1 << (15 - 2 * k);
            }
            k += 1;
            if k == 8 {
                k = 0;
                if let Some(s) = c.push(half) {
                    v.push(s as f64);
                }
                half = 0;
            }
        });
        v
    }

    /// The amplitude of the sine at `f` in the last three quarters of `v`, in LSB.
    fn amplitude(v: &[f64], f: f64) -> f64 {
        let v = &v[v.len() / 4..];
        let (mut re, mut im) = (0.0, 0.0);
        for (i, &s) in v.iter().enumerate() {
            let a = 2.0 * PI * f * i as f64 / OUT_HZ;
            re += s * a.cos();
            im -= s * a.sin();
        }
        2.0 * (re * re + im * im).sqrt() / v.len() as f64
    }

    fn decibels(over: f64, under: f64) -> f64 {
        20.0 * (over / under).log10()
    }

    /// Where a sine at `f` lands once decimated to `OUT_HZ`.
    fn folded_to(f: f64) -> f64 {
        ((f + OUT_HZ / 2.0) % OUT_HZ - OUT_HZ / 2.0).abs()
    }

    #[test]
    fn a_second_of_bits_is_19531_samples_sixty_milliseconds_late() {
        // One second of bits is 19,531 samples; the chain keeps back the 1,172 of the
        // microphone's start-up and the high-pass's settling, 60 ms, and the CIC alone two,
        // its combs filling.
        assert_eq!(heard(|_| 0.0).len(), (SECS * OUT_HZ) as usize - 1172);
        assert_eq!(
            heard_by_the_cic(|_| 0.0).len(),
            (SECS * OUT_HZ) as usize - 2
        );
    }

    #[test]
    fn the_first_sample_given_out_carries_no_start_of_the_high_pass() {
        // A tone switched on at the first bit: by the first sample given out the high-pass
        // has run for the whole of the start-up, and what it gives is the tone. It used to
        // begin from rest at that first sample, and its answer carried a step as large as
        // the signal there, fading over fifty milliseconds — a 0.9 tone read as the rail.
        for phase in [0.0, 0.7, 1.9, 3.0, 4.4] {
            let out = heard(move |k| 0.9 * (2.0 * PI * 500.0 * k as f64 / BIT_HZ + phase).sin());
            let loudest = out[..19_531]
                .iter()
                .fold(0i32, |m, &x| m.max(x as i32).max(-(x as i32)));
            assert!(
                loudest < 30_000,
                "phase {phase}: the first second peaks at {loudest}"
            );
            let late = amplitude(&out[10_000..], 500.0);
            assert!(
                (29_000.0..30_000.0).contains(&late),
                "phase {phase}: {late}"
            );
        }
    }

    #[test]
    fn the_passband_is_flat_to_eight_kilohertz_where_the_cic_alone_falls_five_decibels() {
        let reference = amplitude(&heard(tone(1000.0, 0.5)), 1000.0);
        let cic_reference = amplitude(&heard_by_the_cic(tone(1000.0, 0.5)), 1000.0);
        for f in [
            200.0, 300.0, 500.0, 1000.0, 2000.0, 3000.0, 4000.0, 5000.0, 6000.0, 7000.0, 8000.0,
        ] {
            let flat = decibels(amplitude(&heard(tone(f, 0.5)), f), reference);
            // Seen: -0.065 dB at 8 kHz, -0.035 at 200 Hz, within 0.025 of nothing between.
            assert!(flat.abs() < 0.1, "{f} Hz: {flat:+.3} dB");
        }
        // The CIC's droop is sinc², a bin at a time: -0.30, -1.22 and -5.09 dB by the
        // formula. A first-order modulator's idle tones move its measurement by a tenth.
        for (f, droop) in [(2000.0, -0.301), (4000.0, -1.215), (8000.0, -5.089)] {
            let seen = decibels(amplitude(&heard_by_the_cic(tone(f, 0.5)), f), cic_reference);
            assert!(
                (seen - droop).abs() < 0.15,
                "the CIC alone at {f} Hz: {seen:+.3} dB"
            );
        }
        // the top of the band is 8 kHz: the FIR's own edge is just above it
        let edge = decibels(amplitude(&heard(tone(9000.0, 0.5)), 9000.0), reference);
        assert!((-2.0..-1.0).contains(&edge), "9 kHz: {edge:+.3} dB");
    }

    #[test]
    fn the_first_band_that_folds_in_is_fifty_decibels_down_where_the_cic_alone_gives_eleven() {
        let reference = amplitude(&heard(tone(1000.0, 0.5)), 1000.0);
        let cic_reference = amplitude(&heard_by_the_cic(tone(1000.0, 0.5)), 1000.0);
        for f in [
            11_500.0, 12_000.0, 15_000.0, 17_500.0, 22_000.0, 25_000.0, 27_000.0,
        ] {
            let down = decibels(amplitude(&heard(tone(f, 0.5)), folded_to(f)), reference);
            // Seen: -50.7 dB at 11.5 kHz, the edge of the band; -72 to -106 within it.
            assert!(down < -45.0, "{f} Hz folded: {down:+.1} dB");
        }
        for (f, bare) in [(11_500.0, -11.4), (15_000.0, -22.4)] {
            let seen = decibels(
                amplitude(&heard_by_the_cic(tone(f, 0.5)), folded_to(f)),
                cic_reference,
            );
            assert!(
                (seen - bare).abs() < 1.0,
                "the CIC alone, {f} Hz folded: {seen:+.1} dB"
            );
        }
    }

    #[test]
    fn the_second_band_that_folds_in_is_the_chain_s_one_soft_spot() {
        // 31-47 kHz folds onto 0-8 kHz too, and no filter at 39 kHz can tell it from signal
        // there: the CIC's own rejection is what is left of it, less the FIR's lift near
        // 8 kHz. Said as it is: at 31 kHz the chain is 5 dB worse than the CIC alone.
        let reference = amplitude(&heard(tone(1000.0, 0.5)), 1000.0);
        let cic_reference = amplitude(&heard_by_the_cic(tone(1000.0, 0.5)), 1000.0);
        let at = |f: f64| folded_to(f);
        let chain = decibels(
            amplitude(&heard(tone(31_000.0, 0.5)), at(31_000.0)),
            reference,
        );
        let bare = decibels(
            amplitude(&heard_by_the_cic(tone(31_000.0, 0.5)), at(31_000.0)),
            cic_reference,
        );
        // Seen: -23.5 dB through the chain, -28.6 through the CIC alone.
        assert!(
            (-26.0..-21.0).contains(&chain),
            "31 kHz through the chain: {chain:+.1} dB"
        );
        assert!(
            (-31.0..-26.0).contains(&bare),
            "31 kHz through the CIC: {bare:+.1} dB"
        );
        let far = decibels(
            amplitude(&heard(tone(35_000.0, 0.5)), at(35_000.0)),
            reference,
        );
        assert!(
            (-40.0..-35.0).contains(&far),
            "35 kHz through the chain: {far:+.1} dB"
        );
    }

    #[test]
    fn the_corner_is_at_eighteen_hertz() {
        let reference = amplitude(&heard(tone(1000.0, 0.5)), 1000.0);
        for (f, seen, within) in [
            (18.0, -3.01, 0.3),
            (30.0, -1.37, 0.15),
            (50.0, -0.55, 0.1),
            (100.0, -0.14, 0.05),
        ] {
            let got = decibels(amplitude(&heard(tone(f, 0.5)), f), reference);
            assert!((got - seen).abs() < within, "{f} Hz: {got:+.2} dB");
        }
    }

    #[test]
    fn the_offset_is_taken_out_and_a_step_settles_in_a_tenth_of_a_second() {
        const STEP: usize = 1_000_000; // the bit, 0.8 s in, at which the offset changes
        const HALF: f64 = 2500.0 / 32768.0;
        let out = heard(|k| if k < STEP { HALF } else { -HALF });
        let n = out.len();
        let after_step = n - ((SECS * BIT_HZ) as usize - STEP) / 64;
        let mean = |a: usize, b: usize| out[a..b].iter().sum::<f64>() / (b - a) as f64;
        // a constant offset leaves under an LSB: no dead band to rest in
        assert!(
            mean(after_step - 4000, after_step).abs() < 1.0,
            "before the step: {:+.2}",
            mean(after_step - 4000, after_step)
        );
        // the step: 10 ms of it passes, then it is gone within 50 ms (seen: -11.5 LSB over
        // samples 800-1600 after it), and stays gone
        assert!(
            mean(after_step + 1950, after_step + 4000).abs() < 2.0,
            "50 ms after the step: {:+.2}",
            mean(after_step + 1950, after_step + 4000)
        );
        assert!(
            mean(n - 4000, n).abs() < 1.0,
            "at the end: {:+.2}",
            mean(n - 4000, n)
        );
        // the CIC alone passes it: a tone-less offset reads as the offset
        let bare = heard_by_the_cic(|_| -HALF);
        let tail = &bare[bare.len() - 4000..];
        let mean = tail.iter().sum::<f64>() / 4000.0;
        assert!(
            (-2600.0..-2400.0).contains(&mean),
            "the CIC alone on -2500 LSB: {mean:+.0}"
        );
    }

    #[test]
    fn full_scale_fills_an_i16_and_more_does_not_wrap() {
        let full = heard(tone(1000.0, 0.999));
        let (lo, hi) = (
            full.iter().cloned().fold(1e9, f64::min),
            full.iter().cloned().fold(-1e9, f64::max),
        );
        assert!((lo, hi) == (-32768.0, 32767.0), "full scale: {lo} to {hi}");
        // half again over full scale: the modulator saturates, the output is a clipped sine,
        // whose fundamental is 4/pi of the rail — and nothing wraps to the other side
        let over = heard(tone(1000.0, 1.5));
        let (lo, hi) = (
            over.iter().cloned().fold(1e9, f64::min),
            over.iter().cloned().fold(-1e9, f64::max),
        );
        assert!((lo, hi) == (-32768.0, 32767.0), "over-driven: {lo} to {hi}");
        let fundamental = decibels(amplitude(&over, 1000.0), 4.0 / PI * 32767.0);
        assert!(
            fundamental.abs() < 1.0,
            "the clipped sine's fundamental: {fundamental:+.2} dB from 4/pi"
        );
    }

    #[test]
    fn a_halfword_at_a_time_is_a_bit_at_a_time_bit_for_bit() {
        // `Decimator::push` takes the wire's eight kept bits as three sums and evaluates the
        // FIR only on the outputs it keeps. The chain's own bit-at-a-time way — `push_bit`,
        // every FIR output made, every second kept — is the reference: the two must give the
        // same samples, not nearly the same ones. Two tones, an offset, a little noise, and
        // both halves of the wire.
        let signal = |k: usize| {
            let t = k as f64 / BIT_HZ;
            0.4 * (2.0 * PI * 700.0 * t).sin()
                + 0.3 * (2.0 * PI * 3100.0 * t).sin()
                + 0.1 * (2.0 * PI * 7900.0 * t).sin()
                - 1500.0 / 32768.0
                + 0.02 * ((k * 2654435761usize) % 1009) as f64 / 1009.0
        };
        for select in [0u8, 1u8] {
            let mut by_halfword = Decimator::new(select);
            let mut by_bit = Chain::new();
            let (mut half, mut wire) = (0u16, 0usize);
            let (mut from_halfwords, mut from_bits) = (Vec::new(), Vec::new());
            each_bit(signal, |b| {
                // the bit the microphone gives is twice on the wire: itself on its half, a
                // pattern with no relation to it on the other
                for place in 0..2 {
                    let on = if place == select as usize {
                        b == 1
                    } else {
                        (wire * 7 + wire / 3) & 0x11 != 0
                    };
                    if on {
                        half |= 1 << (15 - wire % 16);
                    }
                    wire += 1;
                    if wire % 16 == 0 {
                        if let Some(s) = by_halfword.push(half) {
                            from_halfwords.push(s);
                        }
                        half = 0;
                    }
                }
                if let Some(s) = by_bit.push_bit(if b == 1 { 1 } else { -1 }) {
                    from_bits.push(s);
                }
            });
            assert!(!from_bits.is_empty());
            assert_eq!(from_halfwords, from_bits, "select {select}");
        }
    }

    #[test]
    fn the_fir_is_its_definition_whatever_its_history_line() {
        // The line in which the FIR keeps its inputs is double long and every input is in
        // it twice; only the kept outputs are evaluated. None of that may show: against a
        // thousand and a half inputs, each kept output is the sum of each tap by the input
        // it belongs to, written out here from the kernel — rounded and clamped as the FIR
        // rounds and clamps.
        let mut fir = Fir41::new();
        let mut newest_first: Vec<i16> = Vec::new();
        let mut state = 1u32;
        for n in 0..3000 {
            state = state.wrapping_mul(1_103_515_245).wrapping_add(12_345);
            let x = (state >> 16) as i16;
            newest_first.insert(0, x);
            newest_first.truncate(41);
            let kept = n % 2 == 1;
            let got = fir.push(x, kept);
            if !kept {
                assert_eq!(got, None, "output {n} was not kept");
                continue;
            }
            let mut acc: i64 = 0;
            for k in 0..41usize {
                let tap = if k <= 20 { HB[k] } else { HB[40 - k] } as i64;
                acc += tap * newest_first.get(k).copied().unwrap_or(0) as i64; // a zero line to start
            }
            let want = (((acc + 16384) >> 15) as i32).clamp(-32768, 32767) as i16;
            assert_eq!(got, Some(want), "output {n}");
        }
    }

    #[test]
    fn the_wire_s_pairs_are_kept_as_the_cic_keeps_them() {
        // Through `push`: the signal's bits on one half of every pair, a pattern with no
        // relation to it on the other, as the wire carries them.
        let halves = |signal: &dyn Fn(usize) -> f64, select: u8| {
            let mut d = Decimator::new(select);
            let mut v = Vec::new();
            let (mut half, mut k) = (0u16, 0usize);
            each_bit(signal, |b| {
                // Each bit the microphone gives is two on the wire: itself on its half and
                // the pattern on the other, most significant bit first, sixteen to a halfword.
                for (place, on) in [(0usize, b == 1), (1usize, (k * 7 + k / 3) & 0x11 != 0)] {
                    if place == select as usize && on {
                        half |= 1 << (15 - k % 16);
                    }
                    k += 1;
                    if k % 16 == 0 {
                        if let Some(s) = d.push(half) {
                            v.push(s as f64);
                        }
                        half = 0;
                    }
                }
            });
            v
        };
        let signal = tone(2000.0, 0.5);
        let direct = amplitude(&heard(tone(2000.0, 0.5)), 2000.0);
        let same = decibels(amplitude(&halves(&signal, 0), 2000.0), direct);
        assert!(
            same.abs() < 0.1,
            "through push: {same:+.3} dB from kept bits fed directly"
        );
        // on the other half there is the pattern, not the signal
        assert_eq!(halves(&signal, 0).len(), (SECS * OUT_HZ) as usize - 1172);
        let other = amplitude(&halves(&signal, 1), 2000.0);
        assert!(
            decibels(other, direct) < -30.0,
            "the other half at 2 kHz: {:+.1} dB",
            decibels(other, direct)
        );
    }
}
