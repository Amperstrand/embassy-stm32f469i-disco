//! QR codes, held: v10 at 7 px a module, v13 at 6, v15 at 5, v20 at 4, then v20 at 3 —
//! the sampling floor for a camera at three pixels a module. Each is held and named over
//! RTT (`HOLD qr_v10_l_7px` ...) for a camera to photograph and the host to decode
//! (`tools/panel-cam/qr-check.py`). The codes are the host's (`common::qr_matrices`),
//! blitted by `hil_screens::qr`.
//!
//! ```text
//! cargo run --release --target thumbv7em-none-eabihf --example qr_static
//! ```
#![no_std]
#![no_main]

mod common;

use defmt::info;
use embassy_executor::Spawner;
use embassy_stm32f469i_disco::{config_180, Board, BoardHint};
use embassy_time::{Duration, Instant, Timer};
use hil_screens::qr::{self, Code};
use {defmt_rtt as _, panic_probe as _};

/// The static codes and their pixels a module.
const SHOWN: [(&str, usize); 5] = [
    ("static_v10_l_7px", 7),
    ("static_v13_l_6px", 6),
    ("static_v15_m_5px", 5),
    ("static_v20_l_4px", 4),
    ("static_v20_l_3px", 3),
];

#[embassy_executor::main]
async fn main(_spawner: Spawner) {
    let p = embassy_stm32f469i_disco::init(config_180());
    let mut board = Board::try_new(p, BoardHint::ForceNt35510).expect("board init");
    loop {
        for (name, px) in SHOWN {
            let code: &Code = common::qr_matrices::STATIC
                .iter()
                .find(|c| c.name == name)
                .expect("a code of that name");
            let t0 = Instant::now();
            qr::draw(&mut board.display.fb(), code, px);
            info!("HOLD qr_{} draw_us={}", name, t0.elapsed().as_micros());
            Timer::after(Duration::from_secs(20)).await;
        }
    }
}
