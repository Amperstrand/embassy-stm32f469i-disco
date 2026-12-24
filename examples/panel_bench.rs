//! The measuring cards on the panel, in the default format (ARGB8888 layer,
//! RGB888 on the DSI link): `hil-screens::bench`. Each card is held and named
//! over RTT, for a camera on the panel (`tools/panel-cam`).
//!
//! ```text
//! cargo run --release --target thumbv7em-none-eabihf --example panel_bench
//! ```
#![no_std]
#![no_main]

mod common;

use embassy_executor::Spawner;
use embassy_stm32f469i_disco::{config_180, Board, BoardHint};
use {defmt_rtt as _, panic_probe as _};

#[embassy_executor::main]
async fn main(_spawner: Spawner) {
    let p = embassy_stm32f469i_disco::init(config_180());
    let mut board = Board::try_new(p, BoardHint::ForceNt35510).expect("board init");
    common::bench::run("rgb888", |name| {
        let mut fb = board.display.fb();
        hil_screens::bench::draw(&mut fb, name);
    })
    .await;
}
