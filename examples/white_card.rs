//! The calibration cards, each held for half a minute, for the camera on the bench:
//! `white` to settle its exposure against, `edges` for the rig's geometry (the outer
//! line is the panel's boundary), `corner` for which way is upright, `black` to rest.
//!
//! ```text
//! cargo run --release --target thumbv7em-none-eabihf --example white_card
//! ```
#![no_std]
#![no_main]

use defmt::info;
use embassy_executor::Spawner;
use embassy_stm32f469i_disco::{config_180, Board, BoardHint};
use hil_screens::bench;
use {defmt_rtt as _, panic_probe as _};

#[embassy_executor::main]
async fn main(_spawner: Spawner) {
    let p = embassy_stm32f469i_disco::init(config_180());
    let mut board = Board::try_new(p, BoardHint::ForceNt35510).expect("board init");
    loop {
        for name in ["white", "edges", "corner", "black"] {
            let mut fb = board.display.fb();
            bench::draw(&mut fb, name);
            info!("HOLD still-{}", name);
            embassy_time::Timer::after(embassy_time::Duration::from_secs(30)).await;
        }
    }
}
