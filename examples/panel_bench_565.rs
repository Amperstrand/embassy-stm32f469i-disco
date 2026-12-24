//! The measuring cards on the panel in RGB565: the layer and the DSI link both
//! carry 16 bits a pixel, and what is drawn in RGB888 is cut to that. The same
//! cards as `panel_bench`, named `rgb565-<card>` over RTT.
//!
//! ```text
//! cargo run --release --target thumbv7em-none-eabihf --example panel_bench_565
//! ```
#![no_std]
#![no_main]

mod common;

use embassy_executor::Spawner;
use embassy_stm32f469i_disco::{config_180, BoardHint, DisplayCtrl, DisplayCtrlCtor, Rgb565};
use {defmt_rtt as _, panic_probe as _};

#[embassy_executor::main]
async fn main(_spawner: Spawner) {
    let p = embassy_stm32f469i_disco::init(config_180());
    let sdram = embassy_stm32f469i_disco::sdram_init!(p);
    let framebuffer = sdram.into_bytes();
    let mut display = DisplayCtrl::<Rgb565>::try_new(
        framebuffer,
        p.LTDC,
        p.DSIHOST,
        p.PJ2,
        p.PH7,
        BoardHint::ForceNt35510,
    )
    .expect("display init in RGB565");
    common::bench::run("rgb565", |name| {
        let mut fb = display.fb();
        hil_screens::bench::draw(&mut fb.as_rgb888(), name);
    })
    .await;
}
