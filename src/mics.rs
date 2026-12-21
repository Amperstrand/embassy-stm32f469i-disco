//! The microphones, read as ST's board file reads them (mb1189 schematic; UM1932 §4.6;
//! `stm32469i_discovery_audio.c`).
//!
//! Three IMP34DT05TR PDM microphones are on the board, one of them on the data wire at a
//! time (the solder bridges SB17 and SB18 pick U2 and U6 as shipped). SPI3 in master
//! receive generates the bit clock on PB3 (`I2S3_CK`): 78,125 32-bit frames a second,
//! 2.5 MHz. Through SB6 and R87 it reaches PD12, where TIM4 counts its edges
//! and PD13 gives the microphone half of it — 1.25 MHz, `MIC_CK`, its clock. ST runs it
//! at 1.024 MHz, under the datasheet's 1.2 MHz; this bench's microphone sent nothing
//! usable there. The data comes back on PD6
//! (`I2S3_SD`, AF5 — the pad ST's header names "I2S3ext"), and DMA1 stream 2 carries it to
//! memory: one 16-bit halfword a slot, two slots a frame.
//!
//! The same microphone fills both slots, but each of its bits is on the wire for only half
//! of its clock period: an IMP34DT05 drives its data on one clock half and goes
//! high-impedance on the other, so that two can share a wire (its datasheet, Table 6; AN5027).
//! The link samples at twice the clock, so of every two samples one is data and the other
//! is a floating line. [`Cic`] keeps one of each pair — the half the board's L/R strap makes
//! valid, [`Cic::SELECT`] says which — and decimates 64 of those into one sample (19,531
//! a second): a cascade of integrators at the bit rate and combs at the sample rate,
//! second order, in wrapping arithmetic (Hogenauer). Its rejection of the bands that fold
//! in at multiples of the sample rate is that of a second-order filter, not ST's 64-tap
//! FIR: enough for tones in the first kilohertz or two, which is what an acoustic modem sends.
//!
//! The I2S clock is PLLI2S_R, and [`config_180_i2s`](crate::config_180_i2s) sets it to
//! 51.2 MHz so the division to the bit clock is whole (twenty-five periods of 2.048 MHz
//! a frame). A program that does not need the microphones keeps [`config_180`](crate::config_180).

use embassy_stm32::gpio::{AfType, OutputType, Pull, Speed};
use embassy_stm32::i2s::{self, Format, Mode, Standard};
use embassy_stm32::peripherals::{DMA1_CH2, PA4, PB3, PD12, PD13, PD6, SPI3};
use embassy_stm32::time::Hertz;
use embassy_stm32::{interrupt, Peri};
use stm32_metapac::{RCC, TIM4};

/// The I2S clock, PLLI2S_R as [`config_180_i2s`](crate::config_180_i2s) sets it.
pub const PLLI2S_HZ: u32 = 45_000_000;
/// What the I2S divides it by (I2SDIV 9, even): 2.5 MHz, the bit clock.
pub const I2S_DIVISION: u32 = 18;
/// What TIM4 counts: the 180-MHz clock tree gives the APB1 timers 90 MHz.
pub const TIM4_CLOCK_HZ: u32 = 90_000_000;
/// Frames a second on the link: the bit clock over thirty-two.
pub const FRAME_HZ: u32 = 78_125;
/// The bit clock on PB3: 45 MHz over 18, and 90 MHz over 36 — the same, from the same 1 MHz.
pub const BIT_CLOCK_HZ: u32 = PLLI2S_HZ / I2S_DIVISION;
/// The microphones' clock on PD13, half the bit clock: 1.25 MHz, inside the IMP34DT05's
/// 1.2 to 3.25 MHz. At ST's 1.024 MHz, below it, the microphone sent a stream of bits that
/// did not come in pairs and held no sound (2026-12-21).
pub const MIC_CLOCK_HZ: u32 = BIT_CLOCK_HZ / 2;
/// Bits of the microphone a sample: 128 samples on the wire, two clocks a bit, both slots.
pub const DECIMATION: usize = 64;
/// Samples a second out of [`Microphones::read`].
pub const SAMPLE_HZ: u32 = MIC_CLOCK_HZ / (DECIMATION / 2) as u32;

/// Where TIM4's counts come from.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum MicClock {
    /// ST's way: the bit clock comes back on PD12 through SB6 and R87, and TIM4 halves it.
    /// On a board whose SB6 is open, PD12 reads low pulled up or down, TIM4 never counts,
    /// and the microphone sends nothing — which is what this bench's board does (2026-12-21).
    FromPin,
    /// TIM4 counts its own clock, set to the bit clock's rate. The I2S clock (PLLI2S_R, a
    /// whole number of MHz over a whole number) and the timer clock (the main PLL's) both
    /// come from the same 1 MHz, so the two clocks hold step exactly; where the sampling
    /// edge falls within the microphone's bit is whatever it is, and `clock_polarity`
    /// moves it if the data reads wrong.
    Timer,
    /// As [`MicClock::Timer`], with the timer clocked every `n`-th instead: for the bench,
    /// to see the microphone's bits stretch with its clock. `n` is 36 for the bit clock.
    TimerDivide(u16),
    /// As [`MicClock::Timer`], with the clock on PD13 inverted: its edges a bit-clock
    /// later, which moves the microphone's data changes off the I2S sampling edge when
    /// the two coincide (2026-12-21: half ones, no pairs, no sound).
    TimerInverted,
}

/// The pins the microphones use, as the board wires them.
pub struct MicPins<'d> {
    /// The data from the microphone, `I2S3_SD` (AF5).
    pub sd: Peri<'d, PD6>,
    /// The word select the link generates, `I2S3_WS` (AF6); no microphone reads it.
    pub ws: Peri<'d, PA4>,
    /// The bit clock the link generates, `I2S3_CK` (AF6).
    pub ck: Peri<'d, PB3>,
    /// The bit clock as TIM4 reads it back, `TIM4_CH1` (AF2): SB6 and R87 from PB3.
    pub clock_in: Peri<'d, PD12>,
    /// The microphones' clock, `TIM4_CH2` (AF2): half the bit clock.
    pub clock_out: Peri<'d, PD13>,
}

/// The receiver: the microphone clock, the link and its decimator.
/// Created with [`Microphones::new`]; read with [`Microphones::read`].
pub struct Microphones<'d> {
    i2s: i2s::I2S<'d, u16>,
    cic: Cic,
    /// Held, not read: a `Flex` disconnects its pin when it drops, so these live as long as the receiver.
    _clock_in: embassy_stm32::gpio::Flex<'d>,
    _clock_out: embassy_stm32::gpio::Flex<'d>,
}

impl<'d> Microphones<'d> {
    /// Starts the microphone clock and the link. `dma_buf` is the receive ring: the larger,
    /// the longer a read may take before data is lost; thirty-two frames is plenty for a
    /// sample at a time. `irq` is a [`bind_interrupts`](embassy_stm32::bind_interrupts)
    /// struct binding `DMA1_CH2` to `dma::InterruptHandler<DMA1_CH2>`.
    pub fn new(
        spi: Peri<'d, SPI3>,
        rxdma: Peri<'d, DMA1_CH2>,
        pins: MicPins<'d>,
        clock: MicClock,
        dma_buf: &'d mut [u16],
        irq: impl interrupt::typelevel::Binding<
                <DMA1_CH2 as embassy_stm32::dma::ChannelInstance>::Interrupt,
                embassy_stm32::dma::InterruptHandler<DMA1_CH2>,
            > + 'd,
    ) -> Self {
        let MicPins {
            sd,
            ws,
            ck,
            clock_in,
            clock_out,
        } = pins;
        // The clock reaches TIM4 on PD12 and leaves for the microphone on PD13: both its channel pins.
        let mut clock_in = embassy_stm32::gpio::Flex::new(clock_in);
        clock_in.set_as_af_unchecked(2, AfType::input(Pull::None));
        let mut clock_out = embassy_stm32::gpio::Flex::new(clock_out);
        clock_out.set_as_af_unchecked(2, AfType::output(OutputType::PushPull, Speed::VeryHigh));
        clock_divider(clock);
        let mut config = i2s::Config::default();
        config.frequency = Hertz::hz(FRAME_HZ);
        config.mode = Mode::Master;
        config.standard = Standard::LsbFirst;
        config.format = Format::Data16Channel16;
        config.master_clock = false;
        let mut i2s = i2s::I2S::new_rxonly_nomck(spi, sd, ws, ck, rxdma, dma_buf, irq, config);
        // The constructor only configures: the clock, and with it the microphone, start here.
        i2s.start();
        Self {
            i2s,
            cic: Cic::new(),
            _clock_in: clock_in,
            _clock_out: clock_out,
        }
    }

    /// Keeps the other half of every pair of samples from now on: for the bench, to find
    /// [`Cic::SELECT`] on a board (a tone is a peak on one half and noise on the other).
    pub fn set_select(&mut self, select: u8) {
        self.cic = Cic::with_select(select);
    }

    /// Reads samples into `out`, waiting for the link, and says what it read.
    pub async fn read(&mut self, out: &mut [i16]) -> Read {
        let mut buf = [0u16; 16];
        let mut read = Read::default();
        while read.samples < out.len() {
            self.i2s.read(&mut buf).await.ok();
            if read.bits == 0 {
                read.first = buf;
            }
            for half in buf {
                read.bits += 16;
                read.one_bits += half.count_ones() as usize;
                if let Some(s) = self.cic.push(half) {
                    if read.samples < out.len() {
                        out[read.samples] = s;
                        read.samples += 1;
                    }
                }
            }
        }
        read
    }
}

/// What one [`Microphones::read`] saw of the wire: the samples written, and of the raw
/// PDM bits consumed, how many were ones — half of them for a microphone in silence, all
/// or none for one that is dead or has no clock.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub struct Read {
    /// Samples written.
    pub samples: usize,
    /// Raw bits consumed.
    pub bits: usize,
    /// Of those, the ones.
    pub one_bits: usize,
    /// The first sixteen halfwords as they came, for a look at the wire.
    pub first: [u16; 16],
}

/// TIM4: channel 2 gives half of what it counts on PD13, and what it counts is the
/// bit clock — either back from PD12, as ST's `TIMx_Init` has it, or its own clock at the
/// bit clock's rate ([`MicClock::Timer`]).
fn clock_divider(clock: MicClock) {
    use stm32_metapac::timer::vals::{CcmrInputCcs, FilterValue, Ocm, Sms, Ts};
    RCC.apb1enr().modify(|w| w.set_tim4en(true));
    RCC.apb1rstr().modify(|w| w.set_tim4rst(true));
    RCC.apb1rstr().modify(|w| w.set_tim4rst(false));
    let t = TIM4;
    // CCMR1: channel 1 as input capture from TI1, no prescaler, no filter; channel 2 as PWM,
    // one count high of two.
    t.ccmr_input(0).modify(|w| {
        // CC1S = 01, IC1 on TI1: the SVD names that value TI4 (its name for channel 4's bits).
        w.set_ccs(0, CcmrInputCcs::TI4);
        w.set_icpsc(0, 0);
        w.set_icf(0, FilterValue::NO_FILTER);
    });
    t.ccmr_output(0).modify(|w| {
        w.set_ocm(1, Ocm::PWM_MODE1);
        w.set_ocpe(1, true);
    });
    t.ccr(1).write(|w| w.set_ccr(1));
    t.ccer().modify(|w| {
        w.set_cce(0, true);
        w.set_cce(1, true);
    });
    t.psc().write_value(0);
    match clock {
        MicClock::FromPin => {
            // Count on TI1's rising edges: external clock mode 1.
            t.smcr().modify(|w| {
                w.set_ts(Ts::TI1FP1);
                w.set_sms(Sms::EXT_CLOCK_MODE);
            });
        }
        MicClock::Timer | MicClock::TimerDivide(_) | MicClock::TimerInverted => {
            // Count on its own clock, every 36th: 90 MHz over the bit clock, which is 45 MHz
            // over 18 — the same bit clock the I2S makes from its own, and exactly, as both
            // clocks are whole megahertz.
            let divide = match clock {
                MicClock::TimerDivide(n) => n as u32,
                MicClock::TimerInverted => TIM4_CLOCK_HZ * I2S_DIVISION / PLLI2S_HZ,
                _ => TIM4_CLOCK_HZ * I2S_DIVISION / PLLI2S_HZ,
            };
            assert_eq!(
                TIM4_CLOCK_HZ * I2S_DIVISION % PLLI2S_HZ,
                0,
                "the timer clock is not a whole multiple of the bit clock"
            );
            t.smcr().modify(|w| w.set_sms(Sms::DISABLED));
            t.psc().write_value((divide - 1) as u16);
        }
    }
    t.ccer()
        .modify(|w| w.set_ccp(1, matches!(clock, MicClock::TimerInverted)));
    t.arr().write(|w| w.set_arr(1));
    t.cr1().modify(|w| w.set_cen(true));
}

/// A second-order CIC decimator: 128 bits in (each halfword's sixteen, most significant
/// first), one sample out, filling an `i16`. In wrapping arithmetic, as a CIC is.
#[derive(Clone, Copy)]
pub struct Cic {
    i1: i32,
    i2: i32,
    c1: i32,
    c2: i32,
    n: usize,
    /// Outputs so far: the first two are the combs filling, not signal.
    primed: u8,
    /// Which of every two samples on the wire is data: 0 or 1 ([`Cic::SELECT`]).
    select: u8,
    /// Samples seen, for the pairing.
    seen: u8,
}

impl Cic {
    /// Which half of every pair of samples is the microphone's data: 0 or 1. The strap on
    /// the board's L/R pin and the clock's phase together decide. On this bench's board
    /// (SB17 open, SB18 closed) half 0 gave the microphone's noise floor, −80 dBFS a bin,
    /// and its answer to the phone's vibration motor; half 1 the same to within a decibel
    /// (2026-12-21) — a tone through the air would tell them apart, and this bench's rig
    /// delivered none.
    pub const SELECT: u8 = 0;

    /// A new decimator keeping [`Self::SELECT`].
    pub const fn new() -> Self {
        Self::with_select(Self::SELECT)
    }

    /// A new decimator keeping the `select`-th sample of every pair.
    pub const fn with_select(select: u8) -> Self {
        Self {
            i1: 0,
            i2: 0,
            c1: 0,
            c2: 0,
            n: 0,
            primed: 0,
            select,
            seen: 0,
        }
    }

    /// A halfword from the link; a sample when sixteen have made one.
    pub fn push(&mut self, half: u16) -> Option<i16> {
        let mut out = None;
        for bit in (0..16).rev() {
            // Every second sample on the wire is the microphone's; the other is a floating line.
            let take = self.seen == self.select;
            self.seen ^= 1;
            if !take {
                continue;
            }
            let x = if half & (1 << bit) != 0 { 1 } else { -1 };
            self.i1 = self.i1.wrapping_add(x);
            self.i2 = self.i2.wrapping_add(self.i1);
            self.n += 1;
            if self.n == DECIMATION {
                self.n = 0;
                let y = self.i2;
                let d1 = y.wrapping_sub(self.c1);
                let d2 = d1.wrapping_sub(self.c2);
                self.c1 = y;
                self.c2 = d1;
                // The gain of a second-order CIC is (R M)^2 = 64^2 over an input of ±1: times
                // eight, that fills an i16.
                if self.primed < 2 {
                    self.primed += 1;
                } else {
                    out = Some((d2 * 8).clamp(i16::MIN as i32, i16::MAX as i32) as i16);
                }
            }
        }
        out
    }
}

impl Default for Cic {
    fn default() -> Self {
        Self::new()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// A first-order sigma-delta over a signal, as a microphone's: the error accumulates
    /// the input less the output, ±16384, and the bit is on when it is not negative. Each
    /// bit goes on the wire once, on the selected half; the other half carries noise.
    fn pdm(signal: impl Fn(usize) -> i32, bits: usize) -> Vec<u16> {
        let mut err = 0i32;
        let mut out = Vec::new();
        for k in 0..bits * 2 {
            let is_data = k % 2 == Cic::SELECT as usize;
            let on = if is_data {
                err += signal(k / 2);
                let on = err >= 0;
                err -= if on { 16384 } else { -16384 };
                on
            } else {
                k & 0x55 != 0
            };
            if k.is_multiple_of(16) {
                out.push(0);
            }
            if on {
                *out.last_mut().unwrap() |= 1 << (15 - k % 16);
            }
        }
        out
    }

    #[test]
    fn silence_is_quiet_and_a_tone_is_loud() {
        // Silence: the error swings and the bits alternate; the output stays about zero.
        let mut c = Cic::new();
        let mut worst = 0i16;
        for h in pdm(|_| 0, 128 * 40) {
            if let Some(s) = c.push(h) {
                worst = worst.max(s.saturating_abs());
            }
        }
        assert!(worst <= 64, "silence {worst}");

        // A 500 Hz tone at ninety per cent of full scale, a bit clocked every 1.024 µs:
        // the output swings over most of the range.
        let mut c = Cic::new();
        let mut peak = 0i16;
        let half = pdm(
            |k| {
                (0.9 * 16384.0
                    * (2.0 * core::f32::consts::PI * 500.0 * k as f32 / 1_024_000.0).sin())
                    as i32
            },
            128 * 40,
        );
        for h in half {
            if let Some(s) = c.push(h) {
                peak = peak.max(s.saturating_abs());
            }
        }
        assert!(peak > 20000 && peak <= 32767, "peak {peak}");
    }

    #[test]
    fn sixteen_halfwords_make_two_samples_after_the_first_two() {
        let mut c = Cic::new();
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
}
