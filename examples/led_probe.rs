//! Are the board's user LEDs in the camera's view? The panel shows a still mid-grey card;
//! all four LEDs are off for five seconds and on for five seconds, and each state is named
//! over RTT so a camera photographs both. A difference between the two photographs, away
//! from the panel, is a LED the camera sees — and a LED in view is what the latency
//! example (`latency`) needs as its reference light.
//!
//! ```text
//! cargo run --release --target thumbv7em-none-eabihf --example led_probe
//! ```
#![no_std]
#![no_main]

use defmt::info;
use embassy_executor::Spawner;
use embassy_stm32f469i_disco::{config_180, Board, BoardHint};
use embassy_time::{Duration, Timer};
use {defmt_rtt as _, panic_probe as _};

#[embassy_executor::main]
async fn main(_spawner: Spawner) {
    let p = embassy_stm32f469i_disco::init(config_180());
    let mut board = Board::try_new(p, BoardHint::ForceNt35510).expect("board init");
    {
        let mut fb = board.display.fb();
        fb.clear(hil_screens::colors::BG);
    }
    loop {
        for on in [false, true] {
            // Active-low: low is lit.
            board.leds.green.set_level(on.into());
            board.leds.orange.set_level((!on).into());
            board.leds.red.set_level(on.into());
            board.leds.blue.set_level(on.into());
            info!("HOLD leds_{}", if on { "on" } else { "off" });
            Timer::after(Duration::from_secs(5)).await;
        }
    }
}
