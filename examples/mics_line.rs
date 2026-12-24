//! The microphone's data line on its own, with no link: the clock on PD13 from TIM4, and
//! PD6 a plain input with each pull in turn. A driving microphone reads about half ones
//! whatever the pull; a line nothing drives follows the pull. Then the clock stops, and
//! the line is read again: ST's microphones drive low without a clock.
//!
//! ```text
//! cargo run --release --target thumbv7em-none-eabihf --example mics_line
//! ```
#![no_std]
#![no_main]

use defmt::info;
use embassy_executor::Spawner;
use embassy_stm32::gpio::{AfType, Flex, OutputType, Pull, Speed};
use embassy_time::{Duration, Timer};
use stm32_metapac::{timer, GPIOD, RCC, TIM4};
use {defmt_rtt as _, panic_probe as _};

#[embassy_executor::main]
async fn main(_spawner: Spawner) {
    let p = embassy_stm32f469i_disco::init(embassy_stm32f469i_disco::config_180_i2s());
    RCC.apb1enr().modify(|w| w.set_tim4en(true));
    RCC.apb1rstr().modify(|w| w.set_tim4rst(true));
    RCC.apb1rstr().modify(|w| w.set_tim4rst(false));
    let mut clock_out = Flex::new(p.PD13);
    clock_out.set_as_af_unchecked(2, AfType::output(OutputType::PushPull, Speed::VeryHigh));
    let t = TIM4;
    t.psc().write_value(35);
    t.arr().write(|w| w.set_arr(1));
    t.ccmr_output(0).modify(|w| {
        w.set_ocm(1, timer::vals::Ocm::PWM_MODE1);
        w.set_ocpe(1, true);
    });
    t.ccr(1).write(|w| w.set_ccr(1));
    t.ccer().modify(|w| w.set_cce(1, true));
    t.cr1().modify(|w| w.set_cen(true));
    let mut data = Flex::new(p.PD6);
    for (clock, label) in [
        (true, "the microphone clocked at 1.25 MHz"),
        (false, "the clock stopped"),
    ] {
        t.cr1().modify(|w| w.set_cen(clock));
        Timer::after(Duration::from_millis(20)).await;
        for (pull, name) in [(Pull::None, "none"), (Pull::Up, "up"), (Pull::Down, "down")] {
            data.set_as_input(pull);
            let mut high = 0u32;
            for _ in 0..20000 {
                high += (GPIOD.idr().read().0 >> 6) & 1;
            }
            info!(
                "PD6 as an input, pull {}: high in {} of 20000 reads ({})",
                name, high, label
            );
        }
    }
    loop {
        Timer::after(Duration::from_secs(10)).await;
    }
}
