//! Draw-to-photon latency, for a camera at 60 fps that sees the panel and one of the LEDs.
//! Every 250 ms all four LEDs change and, in the same iteration, a band at the centre of
//! the panel changes between black and white; the time the band took to draw goes to RTT
//! with every flip. The camera's recording holds the rest: the frames between a LED's
//! change and the band's crossing of half its luminance (IDMS 10.3, measured at the
//! centre), over many flips whose phase against the camera drifts.
//!
//! ```text
//! cargo run --release --target thumbv7em-none-eabihf --example latency
//! ```
#![no_std]
#![no_main]

use defmt::info;
use embassy_executor::Spawner;
use embassy_stm32f469i_disco::{config_180, Board, BoardHint};
use embassy_time::{Duration, Instant, Timer};
use embedded_graphics::{
    pixelcolor::Rgb888,
    prelude::*,
    primitives::{PrimitiveStyle, Rectangle},
    Drawable,
};
use {defmt_rtt as _, panic_probe as _};

/// The band: eighty rows about the centre of the 480x800 panel, full width.
const BAND: Rectangle = Rectangle::new(Point::new(0, 360), Size::new(480, 80));
/// Four flips a second: well under half the panel's ~41 Hz refresh.
const PERIOD: Duration = Duration::from_millis(250);

#[embassy_executor::main]
async fn main(_spawner: Spawner) {
    let p = embassy_stm32f469i_disco::init(config_180());
    let mut board = Board::try_new(p, BoardHint::ForceNt35510).expect("board init");
    let mut on = false;
    loop {
        let t0 = Instant::now();
        // Active-low: low is lit. The LEDs change first, then the band is drawn.
        board.leds.green.set_level(on.into());
        board.leds.orange.set_level(on.into());
        board.leds.red.set_level(on.into());
        board.leds.blue.set_level(on.into());
        {
            let mut fb = board.display.fb();
            let fill = if on { Rgb888::WHITE } else { Rgb888::BLACK };
            BAND.into_styled(PrimitiveStyle::with_fill(fill))
                .draw(&mut fb)
                .ok();
        }
        info!("FLIP on={} draw_us={}", on, t0.elapsed().as_micros());
        on = !on;
        Timer::after(PERIOD).await;
    }
}
