//! QR codes, streamed: forty v13 codes (ECC L, alphanumeric mode, 560 data characters
//! each) in a loop, at two, four, six, eight, twelve and sixteen codes a second, ten
//! seconds each — first drawn in place, then drawn into the back buffer and swapped at
//! the vertical blank (`DisplayCtrl::back_buffer`, `swap_buffers`). Each phase is named
//! over RTT (`HOLD qr_inplace_fps8`, `HOLD qr_swapped_fps8`) and every code is logged
//! (`QR s0012`) with the time its draw took. The camera's page decodes what it sees and
//! records it (`tools/panel-cam/qr-stream-run.sh`), and the host counts what arrived
//! (`qr-rate.py`) and what the recording holds, frame by frame (`qr-tearing.py`).
//!
//! The panel refreshes at about 41 Hz, so at sixteen a second each code is on for two or
//! three panel frames. Drawn in place, a scan can catch half of one code and half of the
//! next; drawn in the back buffer, it cannot.
//!
//! ```text
//! cargo run --release --target thumbv7em-none-eabihf --example qr_stream
//! ```
#![no_std]
#![no_main]

mod common;

use defmt::info;
use embassy_executor::Spawner;
use embassy_stm32f469i_disco::{config_180, Board, BoardHint};
use embassy_time::{Duration, Instant, Timer};
use hil_screens::qr;
use {defmt_rtt as _, panic_probe as _};

/// Codes a second, each phase's rate.
const RATES: [u32; 6] = [2, 4, 6, 8, 12, 16];
/// Pixels a module: a v13 code with its quiet zone is 77 modules, 462 px.
const PX: usize = 6;

#[embassy_executor::main]
async fn main(_spawner: Spawner) {
    let p = embassy_stm32f469i_disco::init(config_180());
    let mut board = Board::try_new(p, BoardHint::ForceNt35510).expect("board init");
    info!("back buffer: {}", board.display.has_back_buffer());
    let codes = &common::qr_matrices::STREAM;
    let mut i = 0;
    loop {
        for swapped in [false, true] {
            for rate in RATES {
                info!(
                    "HOLD qr_{}_fps{}",
                    if swapped { "swapped" } else { "inplace" },
                    rate
                );
                // Drawn to a schedule, not slept a fixed time after each draw: the draw's own
                // time would otherwise slow the rate below its name.
                let mut next = Instant::now();
                let until = next + Duration::from_secs(10);
                while next < until {
                    let t0 = Instant::now();
                    let drew = if swapped && board.display.has_back_buffer() {
                        {
                            let mut back = board.display.back_buffer().expect("has one");
                            qr::draw(&mut back, &codes[i], PX);
                        }
                        board.display.swap_buffers()
                    } else {
                        qr::draw(&mut board.display.fb(), &codes[i], PX);
                        true
                    };
                    let draw = t0.elapsed();
                    info!(
                        "QR {} draw_us={} {}",
                        codes[i].name,
                        draw.as_micros(),
                        if drew {
                            ""
                        } else {
                            "(no back buffer: in place)"
                        }
                    );
                    i = (i + 1) % codes.len();
                    next += Duration::from_micros(1_000_000 / rate as u64);
                    Timer::at(next).await;
                }
            }
        }
    }
}
