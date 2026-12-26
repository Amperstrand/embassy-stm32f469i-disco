//! The calibration card on the panel, sideways (800 x 480), for `tools/panel-cam/panelrig.py`:
//! the camera bench's rig, read from markers instead of fitted from edges.
//!
//! The card is `hil-screens::calib`'s: four ArUco markers in the corners, one in
//! the middle that names the run, and grey patches, colour bars and gratings.
//! Each run holds it for half a minute and says its number and a `HOLD` line over
//! RTT; a photograph is read with
//! `panelrig.py calibrate PHOTO --panel 800x480 --run N`.
//!
//! ```text
//! cargo run --release --target thumbv7em-none-eabihf --example calib_card_landscape
//! ```
#![no_std]
#![no_main]

use defmt::info;
use embassy_executor::Spawner;
use embassy_stm32f469i_disco::{config_180, BoardHint, DisplayCtrl, DisplayOrientation};
use embassy_time::{Duration, Timer};
use {defmt_rtt as _, panic_probe as _};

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

    // The card changes with the run: a photograph of an earlier run shows
    // another number in the middle marker.
    let mut run: u8 = 0;
    loop {
        {
            let mut fb = display.fb();
            hil_screens::calib::calibration_card(&mut fb, run);
        }
        info!("CALIBRUN {=u8}", run);
        info!("HOLD calib_{=u8}", run);
        Timer::after(Duration::from_secs(30)).await;
        run = run.wrapping_add(1);
    }
}
