//! The decimator against the wire the IMP34DT05's datasheet describes.
//!
//! Table 6, "L/R channel selection" (DS12725 Rev 4, p. 12): for L/R tied to GND
//! — its 200 kΩ internal pull-down leaves it there on its own — CLK low is
//! "Data valid" and CLK high "High impedance"; for L/R at Vdd, the reverse.
//! That is how two microphones share one wire, and why a receiver sampling at
//! twice the clock sees, in every pair of samples, one bit of one microphone
//! and one bit of the line's other half: the other microphone, or a floating
//! line if only one is strapped. [`Cic`]'s `select` picks which half is decoded.
//!
//! These tests build that wire on the host — a sigma-delta modulator for each
//! microphone, a pattern with no relation to it for a floating line — and hold
//! the decimator to what it must do with what arrives. Only the published API
//! is used, `Cic::new` and `push`, so nothing here constrains the library's
//! internals. The spectrum is a real FFT, `microfft`, rather than anything
//! written for these tests; the expected numbers were measured first against
//! an independent implementation (numpy, a second CIC and modulator written
//! from the same source) and the bounds below sit well off those numbers.
//!
//! The board's numbers, where a test needs a frequency: the microphone clocked
//! at 1,250,000 Hz (inside the datasheet's "Clock frequency for normal mode:
//! 1.2 … 3.25 MHz", Table 4), 64 kept bits a sample, 19,531.25 samples a
//! second out (`src/mics.rs`). The microphone's own modulator order is
//! something the datasheet does not commit to — "PDM output" is all it says —
//! so the modulators here are models: a first order one, which is stable for
//! any input, and a second order one with its integrators clamped, which is
//! what a second order loop needs to stay bounded for a tone (the plain double
//! integrator was tried in the independent measurement and its states run
//! away to a thousand times the step within a second of bits).

use microfft::real::rfft_4096;
use pdm_cic::Cic;

/// Kept bits a second, the microphone's clock.
const KEPT_HZ: f32 = 1_250_000.0;
/// Kept bits a sample, as the board decimates.
const DEC: usize = 64;
/// Samples a second out.
const SAMPLE_HZ: f32 = KEPT_HZ / DEC as f32;
/// Samples a block: the FFT's size, `rfft_4096`.
const BLOCK: usize = 4096;

/// A first-order sigma-delta, the shape the library's own unit tests use: the
/// error accumulates the input less the output, ±16384, and the bit is on when
/// the error is not negative. Bounded for any input in ±16384.
struct Sd1 {
    err: i32,
}

impl Sd1 {
    fn new() -> Self {
        Self { err: 0 }
    }
    fn bit(&mut self, input: i32) -> bool {
        self.err += input;
        let on = self.err >= 0;
        self.err -= if on { 16384 } else { -16384 };
        on
    }
}

/// A second-order sigma-delta with both integrators clamped at three steps:
/// the standard practical stabiliser for a one-bit second-order loop. The
/// clamp holds the states bounded for any input by construction, and its
/// occasional engagement is part of the model's realism — a real loop is
/// stabilised by local feedback and behaves no better than this at the
/// frequencies that matter here.
struct Sd2 {
    i1: i32,
    i2: i32,
}

impl Sd2 {
    fn new() -> Self {
        Self { i1: 0, i2: 0 }
    }
    fn bit(&mut self, input: i32) -> bool {
        self.i2 = (self.i2 + self.i1).clamp(-49152, 49152);
        let on = self.i2 >= 0;
        self.i1 = (self.i1 + input - if on { 16384 } else { -16384 }).clamp(-49152, 49152);
        on
    }
}

/// A sine in the modulator's units: `amp` a fraction of full scale, `hz` a
/// frequency of the kept bits.
fn sine(amp: f32, hz: f32) -> impl Fn(usize) -> i32 {
    move |k| (amp * 16384.0 * (2.0 * core::f32::consts::PI * hz * k as f32 / KEPT_HZ).sin()) as i32
}

/// Packs the wire for `kept_bits` of `mic`: the modulator's bit on the
/// `select` half of every pair, a pattern with no relation to it on the other
/// (a floating line reads as that, the unit tests' model).
fn wire(mic: &mut dyn FnMut(usize) -> bool, kept_bits: usize, select: u8) -> Vec<u16> {
    let mut out = vec![0u16; (kept_bits * 2).div_ceil(16)];
    for k in 0..kept_bits * 2 {
        let on = if k % 2 == select as usize {
            mic(k / 2)
        } else {
            (k * 7 + k / 3) & 0x11 != 0
        };
        if on {
            out[k / 16] |= 1 << (15 - k % 16);
        }
    }
    out
}

/// Packs the wire two microphones share: `a` on the `select` half of every
/// pair, `b` on the other — one driving each half of the clock, as Table 6
/// arranges for a pair with opposite L/R straps.
fn wire_shared(
    a: &mut dyn FnMut(usize) -> bool,
    b: &mut dyn FnMut(usize) -> bool,
    kept_bits: usize,
    select: u8,
) -> Vec<u16> {
    let mut out = vec![0u16; (kept_bits * 2).div_ceil(16)];
    for k in 0..kept_bits * 2 {
        let on = if k % 2 == select as usize {
            a(k / 2)
        } else {
            b(k / 2)
        };
        if on {
            out[k / 16] |= 1 << (15 - k % 16);
        }
    }
    out
}

/// Decimates halfwords with the `select`-th half of every pair kept: one block
/// of samples, the priming two spent.
fn decimate(halfwords: &[u16], select: u8) -> Vec<i16> {
    let mut c = Cic::new(DEC, select);
    halfwords.iter().filter_map(|h| c.push(*h)).collect()
}

/// The FFT magnitudes of a block of samples, bins 0 to 2047. A sine of
/// amplitude `a` bin-centred at `k` shows as `a * BLOCK / 2` at bin `k`.
fn magnitudes(outs: &[i16]) -> [f32; BLOCK / 2] {
    let mut buf = [0f32; BLOCK];
    for (b, s) in buf.iter_mut().zip(outs.iter()) {
        *b = *s as f32;
    }
    let spectrum = rfft_4096(&mut buf);
    let mut mags = [0f32; BLOCK / 2];
    for (m, c) in mags.iter_mut().zip(spectrum.iter()) {
        *m = (c.re * c.re + c.im * c.im).sqrt();
    }
    mags
}

/// The amplitude of the sine at bin `k`.
fn amplitude_at(mags: &[f32; BLOCK / 2], k: usize) -> f32 {
    2.0 * mags[k] / BLOCK as f32
}

/// The root-mean-square of `samples`.
fn rms(samples: &[i16]) -> f32 {
    (samples
        .iter()
        .map(|&s| (s as f32) * (s as f32))
        .sum::<f32>()
        / samples.len() as f32)
        .sqrt()
}

#[test]
fn a_saturated_microphone_pins_the_output_through_the_wraps() {
    // A microphone that is dead, or has no clock, puts a constant on the wire:
    // all ones or all zeros (src/mics.rs, `Read::one_bits`). What comes out
    // must pin at full scale and stay there — the integrators of a CIC run
    // without bound on a constant input, the manual's own point about wrapping
    // arithmetic, and the combs' differences must keep recovering the right
    // sample as they wrap. The second integrator of this implementation wraps
    // its i32 every 65,536 bits of that; the first comb's state every 33.5
    // million. Forty million bits past the priming puts the second integrator
    // through six hundred wraps and the first comb's state through one.
    const BITS: usize = 40_000_000;
    for select in [0u8, 1] {
        let ones = vec![0xffffu16; BITS * 2 / 16];
        let outs = decimate(&ones, select);
        assert_eq!(outs.len(), BITS / DEC - 2);
        // i16 is asymmetric: +R² scaled is 32768, clamped to 32767.
        assert!(
            outs.iter().all(|&s| s == 32767),
            "select {select}: a wrap broke the ones"
        );

        let zeros = vec![0u16; BITS * 2 / 16];
        let outs = decimate(&zeros, select);
        assert!(
            outs.iter().all(|&s| s == -32768),
            "select {select}: a wrap broke the zeros"
        );
    }
}

#[test]
fn the_output_tracks_the_density_the_microphone_encodes() {
    // A PDM microphone's bits are a density: the fraction of ones follows the
    // pressure (a bit is +1, the unit tests' polarity). A constant the
    // modulator encodes — the first-order model, at densities a real part
    // covers — must come back as that fraction of full scale.
    for amp in [0.9f32, 0.5, 0.25, 0.0, -0.25, -0.5, -0.9] {
        let mut mic = Sd1::new();
        let input = (amp * 16384.0) as i32;
        let halfwords = wire(
            &mut |k| mic.bit(if k < 64 * 8 { 0 } else { input }),
            64 * 4096,
            0,
        );
        let outs = decimate(&halfwords, 0);
        // The first two are the combs filling; the next few still carry the
        // step from silence into the constant. The rest must hold the density.
        let steady = &outs[8..];
        let mean = steady.iter().map(|&s| s as i64).sum::<i64>() as f64 / steady.len() as f64;
        let want = amp as f64 * 32768.0;
        assert!(
            (mean - want).abs() <= 328.0,
            "density {amp}: mean {mean} where {want} was encoded"
        );
    }
}

#[test]
fn two_microphones_share_a_wire_and_select_picks_the_one_heard() {
    // Table 6: two microphones with opposite L/R straps drive opposite halves
    // of the same clock, both data, no floating line between them. Two tones,
    // each in its own microphone; whichever half `select` keeps is whichever
    // microphone is heard, and the other tone is not: its bits never enter the
    // decimator, so what stands at its frequency is the heard microphone's own
    // noise floor, which the independent measurement put a good hundred
    // decibels under the tone.
    const BIN_A: usize = 105; // 500.7 Hz, bin-centred
    const BIN_B: usize = 262; // 1.25 kHz, bin-centred
    let hz_a = BIN_A as f32 * SAMPLE_HZ / BLOCK as f32;
    let hz_b = BIN_B as f32 * SAMPLE_HZ / BLOCK as f32;
    let mut a = Sd1::new();
    let mut b = Sd1::new();
    let signal_a = sine(0.6, hz_a);
    let signal_b = sine(0.6, hz_b);
    let halfwords = wire_shared(
        &mut |k| a.bit(signal_a(k)),
        &mut |k| b.bit(signal_b(k)),
        64 * (BLOCK + 2),
        0,
    );
    for (select, heard, other) in [(0u8, BIN_A, BIN_B), (1, BIN_B, BIN_A)] {
        let outs = decimate(&halfwords, select);
        let mags = magnitudes(&outs);
        let heard_db = 20.0 * (amplitude_at(&mags, heard) / amplitude_at(&mags, other)).log10();
        assert!(
            heard_db > 20.0,
            "select {select}: the tone kept is only {heard_db} dB over the one on the other half"
        );
    }
}

#[test]
fn a_tone_at_the_sample_rate_is_the_combs_null_not_a_fold() {
    // A tone at a whole multiple of the sample rate is what would fold in
    // aliasing a lesser decimator; for a CIC it is the comb's null, the second
    // difference of a sequence that repeats every window. One period a sample
    // exactly — 64 kept bits — must come back far below the same amplitude
    // mid-band, tone against tone.
    let hz_mid = 105.0 * SAMPLE_HZ / BLOCK as f32; // bin-centred, mid-band
    let mut mid = Sd1::new();
    let signal_mid = sine(0.5, hz_mid);
    let mid_words = wire(&mut |k| mid.bit(signal_mid(k)), 64 * (BLOCK + 2), 0);
    let mid_outs = decimate(&mid_words, 0);

    // The null tone: sin(2πk/64), one cycle every 64 kept bits — the sample
    // rate itself, on the bit grid.
    let mut nulled = Sd1::new();
    let null_words = wire(
        &mut |k| {
            nulled
                .bit((0.5 * 16384.0 * (2.0 * core::f32::consts::PI * k as f32 / 64.0).sin()) as i32)
        },
        64 * (BLOCK + 2),
        0,
    );
    let null_outs = decimate(&null_words, 0);

    let ratio_db = 20.0 * (rms(&null_outs) / rms(&mid_outs)).log10();
    assert!(
        ratio_db < -20.0,
        "a tone at the sample rate came back only {ratio_db} dB under the mid-band one"
    );
}

#[test]
fn a_tones_amplitude_is_what_the_gain_comment_says() {
    // "The gain of a second-order CIC is (R M)² over an input of ±1; scaled
    // so that a full-scale input fills an i16" (pdm-cic/src/lib.rs). A tone at
    // a fraction of full scale must come back at that fraction, less the CIC's
    // own passband droop — 0.3 per cent at this frequency, [(π f R / f_kept) /
    // (R π f / f_kept)]² to second order. The independent measurement put the
    // error at 0.24 per cent; two per cent leaves the margin.
    const BIN: usize = 105; // 500.7 Hz, bin-centred
    let hz = BIN as f32 * SAMPLE_HZ / BLOCK as f32;
    for amp in [0.25f32, 0.5, 0.75] {
        let mut mic = Sd1::new();
        let signal = sine(amp, hz);
        let halfwords = wire(&mut |k| mic.bit(signal(k)), 64 * (BLOCK + 2), 0);
        let outs = decimate(&halfwords, 0);
        let mags = magnitudes(&outs);
        let measured = amplitude_at(&mags, BIN);
        let want = amp * 32768.0;
        assert!(
            (measured - want).abs() / want < 0.02,
            "amp {amp}: {measured} came back where {want} was sent"
        );
    }
}

#[test]
fn the_paths_own_noise_is_below_the_microphones() {
    // The microphone is a 64 dB SNR part (Table 2, "Signal-to-noise ratio …
    // 64 dB(A)"). The decimator must not be the louder of the two: a tone at
    // half of full scale, measured against everything else in the band — the
    // modulator's shaped noise, which the combs fold in at every multiple of
    // the sample rate. Both models: the first order one the unit tests use,
    // and the clamped second order one, which leaves more noise near the
    // sample rate and is the harder case. The independent measurement put the
    // first at 49.5 dB and the second at 43.1 dB; the floors here sit well
    // under them, and the part's 64 dB above.
    const BIN: usize = 105; // 500.7 Hz, bin-centred
    let hz = BIN as f32 * SAMPLE_HZ / BLOCK as f32;
    let tone_rms = |mags: &[f32; BLOCK / 2]| amplitude_at(mags, BIN) / core::f32::consts::SQRT_2;

    let mut first = Sd1::new();
    let signal = sine(0.5, hz);
    let halfwords = wire(&mut |k| first.bit(signal(k)), 64 * (BLOCK + 2), 0);
    let outs = decimate(&halfwords, 0);
    let mags = magnitudes(&outs);
    // In-band noise: every bin but DC and the tone's own two, which by
    // Parseval is the variance of everything else in the block.
    let noise = core::f32::consts::SQRT_2
        * (1..BLOCK / 2)
            .filter(|&k| k != BIN)
            .map(|k| mags[k] * mags[k])
            .sum::<f32>()
            .sqrt()
        / BLOCK as f32;
    let snr = 20.0 * (tone_rms(&mags) / noise).log10();
    assert!(
        snr > 45.0,
        "first order: the path's noise floor is only {snr} dB under its tone"
    );

    let mut second = Sd2::new();
    let halfwords = wire(&mut |k| second.bit(signal(k)), 64 * (BLOCK + 2), 0);
    let outs = decimate(&halfwords, 0);
    let mags = magnitudes(&outs);
    let noise = core::f32::consts::SQRT_2
        * (1..BLOCK / 2)
            .filter(|&k| k != BIN)
            .map(|k| mags[k] * mags[k])
            .sum::<f32>()
            .sqrt()
        / BLOCK as f32;
    let snr = 20.0 * (tone_rms(&mags) / noise).log10();
    assert!(
        snr > 35.0,
        "second order: the path's noise floor is only {snr} dB under its tone"
    );
    println!("path SNR, second order: {snr:.1} dB");
}
