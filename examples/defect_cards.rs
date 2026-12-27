//! The defect cards on the panel: the camera bench's sensitivity test, in landscape
//! as the bench's camera sees the board.
//!
//! The card is `hil-screens::defects`': a known-good calibration card with a line of
//! text, and the defects drawn through the same code — shifted by one, two and five
//! pixels, a blue line at the top, a row and a column missing, text cut off, foreground
//! and background exchanged, mirrored, turned, squeezed, blank. Then the three that are
//! not a change of pixels: a stale screen (the panel keeps the last card while the host
//! is told the next came), a QR code a block of whose data is turned over, and a
//! picture drawn in place as fast as the firmware can. The card comes back between.
//!
//! Each is held twelve seconds and named over RTT (`HOLD defect-<name>`); the host
//! photographs it into the hold (`tools/panel-cam/opticalhil.py defects`).
//!
//! ```text
//! cargo run --release --target thumbv7em-none-eabihf --example defect_cards
//! ```
#![no_std]
#![no_main]

use defmt::info;
use embassy_executor::Spawner;
use embassy_stm32f469i_disco::{config_180, BoardHint, DisplayCtrl, DisplayOrientation};
use embassy_time::{Duration, Instant, Timer};
use hil_screens::defects::{self, Kind};
use {defmt_rtt as _, panic_probe as _};

/// Names the card and holds it.
async fn hold(name: &str) {
    info!("HOLD defect-{}", name);
    Timer::after(Duration::from_secs(defects::HOLD_SECS)).await;
}

#[embassy_executor::main]
async fn main(_spawner: Spawner) {
    let p = embassy_stm32::init(config_180());
    let sdram = embassy_stm32f469i_disco::sdram_init!(p);
    let framebuffer = sdram.into_bytes();

    let mut display = DisplayCtrl::try_new_with_orientation(
        framebuffer,
        p.LTDC,
        p.DSIHOST,
        p.PJ2,
        p.PH7,
        BoardHint::Auto,
        DisplayOrientation::Landscape,
    )
    .expect("display init");

    let mut run: u8 = 0;
    loop {
        for (name, kind) in defects::SEQUENCE {
            {
                let mut fb = display.fb();
                defects::draw(&mut fb, kind, run);
            }
            hold(name).await;
        }

        {
            let mut fb = display.fb();
            defects::draw(&mut fb, Kind::Good, run);
        }
        hold("good2").await;

        // The stale screen: the host is told the next card came, and the panel still
        // shows the one before. Nothing is drawn.
        hold("stale").await;

        {
            let mut fb = display.fb();
            defects::qr_card(&mut fb, &defects::QR_GOOD, 8);
        }
        hold("qrgood").await;

        {
            let mut fb = display.fb();
            defects::qr_card(&mut fb, &defects::QR_CORRUPT, 8);
        }
        hold("qrcorrupt").await;

        // Tearing: two pictures drawn over each other in place, with no vsync between
        // them, for as long as the hold lasts.
        info!("HOLD defect-tearing");
        let end = Instant::now() + Duration::from_secs(defects::HOLD_SECS);
        let mut white_on_top = true;
        while Instant::now() < end {
            {
                let mut fb = display.fb();
                defects::tear_half(&mut fb, white_on_top);
            }
            white_on_top = !white_on_top;
        }

        {
            let mut fb = display.fb();
            defects::draw(&mut fb, Kind::Good, run);
        }
        hold("good3").await;

        run = run.wrapping_add(1);
    }
}
