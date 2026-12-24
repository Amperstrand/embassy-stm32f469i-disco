//! The microphones, heard over RTT. At boot the decimator checks itself and the clock tree
//! and the link say what they hold; then, every eighth of a second, the log gives the
//! sample rate, how many of the raw samples were ones (half, for a microphone in silence;
//! all or none for one with no clock), the quietest and loudest sample, a spectrum of
//! thirty-two bins from 250 Hz to 8 kHz on two lines, in decibels under full scale (a tone
//! lights its bin: the phone's vibration motor against the board lit the lowest at −41 dBFS
//! against a −67 floor, 2026-12-21), a warning when the rate read differs from the rate
//! expected by more than a twentieth, and a window of the raw bits.
//!
//! ```text
//! cargo run --release --target thumbv7em-none-eabihf --example mics
//! ```
#![no_std]
#![no_main]

use core::fmt::Write as _;

use cortex_m::peripheral::DWT;
use defmt::{info, warn};
use embassy_executor::Spawner;
use embassy_stm32::bind_interrupts;
use embassy_stm32f469i_disco::mics::{
    Decimator, MicClock, MicPins, Microphones, Read, SAMPLE_HZ, SELECT,
};
use micromath::F32Ext;
use static_cell::StaticCell;
use stm32_metapac::{GPIOB, GPIOD, RCC, SPI3, TIM4};
use {defmt_rtt as _, panic_probe as _};

bind_interrupts!(struct Irqs {
    DMA1_STREAM2 => embassy_stm32::dma::InterruptHandler<embassy_stm32::peripherals::DMA1_CH2>;
});

static DMA_BUF: StaticCell<[u16; 64]> = StaticCell::new();

/// Samples a block for the spectrum: 512 is 26 ms.
const BLOCK: usize = 512;
/// The bins a line of the spectrum has: (k + 1) × 250 Hz, sixteen to a line, two lines.
const BINS: usize = 16;

#[embassy_executor::main]
async fn main(_spawner: Spawner) {
    // embassy's own init, not the BSP's: this example's subject is the register it leaves.
    let p = embassy_stm32::init(embassy_stm32f469i_disco::config_180_i2s());
    let acr_as_init_left_it = stm32_metapac::FLASH.acr().read().0;
    let acr_with_the_accelerator = embassy_stm32f469i_disco::flash::flash_accelerator_on();
    info!(
        "FLASH_ACR {:08x} as embassy_stm32::init left it, {:08x} with the accelerator on (bit 8 prefetch, 9 instruction cache, 10 data cache, 3:0 latency)",
        acr_as_init_left_it,
        acr_with_the_accelerator
    );
    // SAFETY: the core's own registers, for the cycle counter only; nothing else takes them.
    let mut core = unsafe { cortex_m::Peripherals::steal() };
    core.DCB.enable_trace(); // TRCENA: the cycle counter is counted only with it
    core.DWT.enable_cycle_counter();
    let dwt = core.DWT;
    info!("mics: {} samples a second expected", SAMPLE_HZ);
    self_check();
    let buf = DMA_BUF.init([0; 64]);
    let mut mics = Microphones::new(
        p.SPI3,
        p.DMA1_CH2,
        MicPins {
            sd: p.PD6,
            ws: p.PA4,
            ck: p.PB3,
            clock_in: p.PD12,
            clock_out: p.PD13,
        },
        MicClock::Timer,
        buf,
        Irqs,
    );
    clock_report(&dwt).await;
    let mut block = [0i16; BLOCK];
    let mut seen = Read::default();
    let (mut cycles, mut cycles_per_sample) = (0u64, 0u64); // the core's around each block: waiting included
    let mut t0 = embassy_time::Instant::now();
    let mut blocks = 0usize;
    loop {
        let c0 = dwt.cyccnt.read();
        let r = mics.read(&mut block).await;
        cycles += dwt.cyccnt.read().wrapping_sub(c0) as u64;
        seen.samples += r.samples;
        if blocks == 1 {
            // The first block took the decimator's start-up as well as its own time: the
            // clock of the rates runs from here, with the first sample in.
            t0 = embassy_time::Instant::now();
            seen = Read::default();
            cycles = 0;
            blocks += 1;
            continue;
        }
        seen.bits += r.bits;
        seen.one_bits += r.one_bits;
        seen.overruns += r.overruns;
        seen.busy += r.busy;
        blocks += 1;
        let micros = (embassy_time::Instant::now() - t0).as_micros();
        if micros >= 125_000 {
            let (lo, hi) = block
                .iter()
                .fold((i16::MAX, i16::MIN), |(a, b), &s| (a.min(s), b.max(s)));
            let mean = block.iter().map(|s| s.unsigned_abs() as u32).sum::<u32>() / BLOCK as u32;
            info!(
                "{} samples/s; raw PDM bits one: {}/{} = {}‰; level min {} max {} mean-abs {}; overruns {}; busy {}/{} ms; core cycles a sample {}",
                seen.samples as u64 * 1_000_000 / micros,
                seen.one_bits,
                seen.bits,
                seen.one_bits * 1000 / seen.bits,
                lo,
                hi,
                mean,
                seen.overruns,
                seen.busy.as_millis(),
                micros / 1000,
                cycles_per_sample
            );
            let rate = seen.samples as u64 * 1_000_000 / micros;
            cycles_per_sample = cycles / seen.samples.max(1) as u64;
            if rate.abs_diff(SAMPLE_HZ as u64) * 20 > SAMPLE_HZ as u64 {
                warn!(
                    "{} samples/s read where {} were expected: the bins are not at their frequencies",
                    rate, SAMPLE_HZ
                );
            }
            let half = (blocks / 20) % 2;
            info!(
                "  half {}: 250 Hz to 4 kHz:   {}",
                half,
                spectrum(&block, 0).as_str()
            );
            info!(
                "  half {}: 4.25 kHz to 8 kHz: {}",
                half,
                spectrum(&block, BINS).as_str()
            );
            if blocks.is_multiple_of(2) {
                // the wire behind a sample: its ones (about half), and six halfwords as hex
                let raw = r.first;
                let ones: u32 = raw.iter().map(|h| h.count_ones()).sum();
                let mut hex = heapless::String::<48>::new();
                for h in raw.iter().take(6) {
                    let _ = write!(hex, "{:04x} ", h);
                }
                info!("  wire: {} ones of 256; first six: {}", ones, hex.as_str());
            }
            seen = Read::default();
            cycles = 0;
            t0 = embassy_time::Instant::now();
        }
    }
}

/// Sixteen bins by Goertzel from bin `first`, each the amplitude of a sine at (k + 1) × 250 Hz
/// at [`SAMPLE_HZ`], in decibels under full scale.
fn spectrum(block: &[i16; BLOCK], first: usize) -> heapless::String<96> {
    let w = 2.0 * core::f32::consts::PI / SAMPLE_HZ as f32;
    let mut out = heapless::String::new();
    for k in first..first + BINS {
        let f = (k as f32 + 1.0) * 250.0;
        let coeff = 2.0 * (f * w).cos();
        let (mut s1, mut s2) = (0f32, 0f32);
        for &x in block.iter() {
            let s0 = x as f32 + coeff * s1 - s2;
            s2 = s1;
            s1 = s0;
        }
        let amplitude = 2.0 * (s1 * s1 + s2 * s2 - coeff * s1 * s2).sqrt() / BLOCK as f32;
        let db = 20.0 * (amplitude / 32768.0 + 1e-9).log10();
        let _ = write!(out, "{} ", db.round() as i32);
    }
    out
}

/// What the clock tree, the core and the link say of themselves: read back, over RTT.
async fn clock_report(dwt: &DWT) {
    info!(
        "RCC PLLI2SCFGR {:08x} (N bits 14:6, P 17:16, Q 27:24, R 30:28); DCKCFGR {:08x}; RCC_CR {:08x}",
        RCC.plli2scfgr().read().0,
        RCC.dckcfgr().read().0,
        RCC.cr().read().0
    );
    let pr = SPI3.i2spr().read();
    info!(
        "SPI3 I2SPR: I2SDIV {} ODD {} (a division of {}); I2SCFGR {:08x}; CR2 {:08x}",
        pr.i2sdiv(),
        pr.odd().to_bits(),
        2 * pr.i2sdiv() as u32 + pr.odd().to_bits() as u32,
        SPI3.i2scfgr().read().0,
        SPI3.cr2().read().0
    );
    let mut nonzero = 0;
    let mut high13 = 0;
    let mut high12 = 0;
    let mut high3 = 0;
    for _ in 0..20000 {
        if TIM4.cnt().read().cnt() != 0 {
            nonzero += 1;
        }
        let d = GPIOD.idr().read().0;
        if d & (1 << 13) != 0 {
            high13 += 1;
        }
        if d & (1 << 12) != 0 {
            high12 += 1;
        }
        if GPIOB.idr().read().0 & (1 << 3) != 0 {
            high3 += 1;
        }
    }
    info!(
        "TIM4: CNT non-zero in {} of 20000 reads (CR1 {:x} SMCR {:x} CCMR1 {:x} PSC {} ARR {} CCR2 {} CCER {:x}); \
         PD13 the microphone's clock high in {}; PD12 high in {}; PB3 the bit clock high in {}",
        nonzero,
        TIM4.cr1().read().0,
        TIM4.smcr().read().0,
        TIM4.ccmr_input(0).read().0,
        TIM4.psc().read(),
        TIM4.arr().read().arr(),
        TIM4.ccr(1).read().ccr(),
        TIM4.ccer().read().0,
        high13,
        high12,
        high3
    );
    // PD12 with a pull, then with the other: a floating pin follows the pull; a driven one does not.
    GPIOD
        .pupdr()
        .modify(|w| w.set_pupdr(12, stm32_metapac::gpio::vals::Pupdr::PULL_UP));
    let up = GPIOD.idr().read().0 & (1 << 12) != 0;
    GPIOD
        .pupdr()
        .modify(|w| w.set_pupdr(12, stm32_metapac::gpio::vals::Pupdr::PULL_DOWN));
    let down = GPIOD.idr().read().0 & (1 << 12) != 0;
    GPIOD
        .pupdr()
        .modify(|w| w.set_pupdr(12, stm32_metapac::gpio::vals::Pupdr::FLOATING));
    info!(
        "PD12 pulled up reads {}, pulled down reads {}: {} the pin floats; PD6: AF {:x} for {} (I2S3_SD is 5), MODER {:x}",
        up,
        down,
        if up && !down { "" } else { "does NOT" },
        (GPIOD.afr(0).read().0 >> 24) & 0xf,
        "PD6",
        (GPIOD.moder().read().0 >> 12) & 3
    );
    // the core's clock, by its own counter over a delay the timer keeps
    let c0 = dwt.cyccnt.read();
    embassy_time::Timer::after_millis(20).await;
    let c1 = dwt.cyccnt.read();
    let hz = c1.wrapping_sub(c0) as u64 * 50;
    info!(
        "the core counted {} cycles in 20 ms: {} Hz by its cycle counter — a sample of the microphones has {} of them",
        c1.wrapping_sub(c0),
        hz,
        hz / SAMPLE_HZ as u64
    );
}

/// The decimator on a known stream, as the crate's host tests do, so that the board says of
/// the compiled code what the host says of the source: silence quiet, a loud tone loud.
/// A first-order sigma-delta over a signal, as a microphone's, each bit on the wire once,
/// on the selected half; a pattern with no relation to it on the other half.
fn self_check() {
    /// The microphone as the decimator's host tests make one — a first-order sigma-delta, its
    /// bit on the wire beside a pattern with no relation to it — pushed as it is made.
    fn hear(signal: impl Fn(usize) -> i32, samples: usize, mut each: impl FnMut(i16)) {
        // the decimator's start-up first: the 1,172 samples it does not give out
        const START_UP: usize = 1172;
        let mut d = Decimator::new(SELECT);
        let mut err = 0i32;
        let mut half = 0u16;
        for k in 0..((samples + START_UP) * 128) {
            let on = if k % 2 == SELECT as usize {
                err += signal(k / 2);
                let on = err >= 0;
                err -= if on { 16384 } else { -16384 };
                on
            } else {
                (k * 7 + k / 3) & 0x11 != 0
            };
            if on {
                half |= 1 << (15 - k % 16);
            }
            if k % 16 == 15 {
                if let Some(s) = d.push(half) {
                    each(s);
                }
                half = 0;
            }
        }
    }
    let mut worst = 0i16;
    hear(|_| 0, 100, |s| worst = worst.max(s.saturating_abs()));
    let mut peak = 0i16;
    hear(
        |k| {
            (0.9 * 16384.0 * (2.0 * core::f32::consts::PI * 500.0 * k as f32 / 1_250_000.0).sin())
                as i32
        },
        100,
        |s| peak = peak.max(s.saturating_abs()),
    );
    if worst <= 64 && peak > 20000 {
        info!(
            "decimator: silence {} loud {} — as it should be",
            worst, peak
        );
    } else {
        warn!(
            "decimator: silence {} loud {} — NOT as it should be",
            worst, peak
        );
    }
}
