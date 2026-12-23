//! A CIC decimator for a PDM microphone as the IMP34DT05 drives one: its data on the wire
//! for half of each clock period, high-impedance for the other half (its datasheet, Table 6;
//! ST's AN5027 — two microphones share a wire that way). A receiver sampling at twice the
//! clock sees one sample of data and one of a floating line in every pair; [`Cic`] keeps
//! one of each pair and decimates.
//!
//! Pure logic, with no hardware in it, so that the host can test it:
//! `cargo test -p pdm-cic`.
#![no_std]
#![warn(missing_docs)]

#[cfg(test)]
extern crate std;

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
    /// Which of every two bits is data: 0 or 1.
    select: u8,
    /// Bits seen, for the pairing.
    seen: u8,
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
            select: select & 1,
            seen: 0,
        }
    }

    /// A halfword from the wire, most significant bit first; a sample when `decimation`
    /// kept bits have made one. The first two samples are never given out: the combs are
    /// still filling, and their output then is the integrators' state, not signal.
    pub fn push(&mut self, half: u16) -> Option<i16> {
        let mut out = None;
        for bit in (0..16).rev() {
            // Every second bit on the wire is the microphone's; the other is a floating line.
            let take = self.seen == self.select;
            self.seen ^= 1;
            if !take {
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
