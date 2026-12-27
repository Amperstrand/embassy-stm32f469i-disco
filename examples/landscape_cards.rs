//! The orientation the camera bench has never photographed: the panel held
//! sideways, 800 wide × 480 tall, through the crate's landscape mode. Two
//! screens, each held for half a minute and named over RTT for
//! `tools/panel-cam/bench/cam-follow.sh`:
//!
//! - `landscape_frame` — a one-pixel frame on the panel's very edge, a second
//!   one eight pixels in, a filled square in the top-left corner with its name
//!   beside it, a name in the bottom-right corner, the title in the middle and
//!   `LEFT` / `RIGHT` on their own sides. A photograph shows whether every
//!   edge is reached, which way is up, and whether anything is mirrored.
//! - `landscape_gradient` — dark at the left, bright at the right, between two
//!   black strips. A photograph shows whether the image's x is the panel's
//!   long axis.
//!
//! ```text
//! cargo build --release --target thumbv7em-none-eabihf --example landscape_cards
//! ```
//!
//! Built with [`BoardHint::Auto`], so it also says whether the panel was
//! detected by a read (`PANELDET …`), as `hw_diag` does.

#![no_std]
#![no_main]

use defmt::info;
use embassy_executor::Spawner;
use embassy_stm32f469i_disco::{
    config_180, BoardHint, DisplayCtrl, DisplayOrientation, LcdController, PanelDetection,
};
use embassy_time::Timer;
use embedded_graphics::{
    mono_font::{ascii::FONT_10X20, MonoTextStyle},
    pixelcolor::Rgb888,
    prelude::*,
    primitives::{PrimitiveStyle, Rectangle},
    text::Text,
};
use {defmt_rtt as _, panic_probe as _};

const W: i32 = 800;
const H: i32 = 480;
/// `FONT_10X20`: ten pixels a character, twenty a line.
const CW: i32 = 10;
const LH: i32 = 20;

fn fill(d: &mut impl DrawTarget<Color = Rgb888>, x: i32, y: i32, w: u32, h: u32, c: Rgb888) {
    let _ = Rectangle::new(Point::new(x, y), Size::new(w, h))
        .into_styled(PrimitiveStyle::with_fill(c))
        .draw(d);
}

fn text(d: &mut impl DrawTarget<Color = Rgb888>, s: &str, x: i32, y: i32, c: Rgb888) {
    let _ = Text::new(s, Point::new(x, y), MonoTextStyle::new(&FONT_10X20, c)).draw(d);
}

fn frame(d: &mut impl DrawTarget<Color = Rgb888>, inset: i32, c: Rgb888) {
    let i = inset;
    let w = (W - 2 * i) as u32;
    let h = (H - 2 * i) as u32;
    fill(d, i, i, w, 1, c);
    fill(d, i, H - 1 - i, w, 1, c);
    fill(d, i, i, 1, h, c);
    fill(d, W - 1 - i, i, 1, h, c);
}

/// Centred on the panel's long axis.
fn centre(s: &str) -> i32 {
    (W - CW * s.chars().count() as i32) / 2
}

/// Ending `margin` pixels short of the right edge.
fn right(s: &str, margin: i32) -> i32 {
    W - margin - CW * s.chars().count() as i32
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
    .expect("display init in landscape");

    // In primitives, as hw_diag prints it: the battery builds the library
    // without its `defmt` feature.
    match display.panel_detection() {
        PanelDetection::Probed(LcdController::Nt35510) => {
            info!("PANELDET probed=true controller=NT35510")
        }
        PanelDetection::Probed(LcdController::Otm8009a) => {
            info!("PANELDET probed=true controller=OTM8009A")
        }
        PanelDetection::FellBack {
            attempts,
            first_mismatch,
        } => info!(
            "PANELDET probed=false fell back after {=u8} attempts, first other id {=?}",
            attempts, first_mismatch
        ),
        PanelDetection::Forced(_) => info!("PANELDET probed=false forced"),
    }
    info!(
        "landscape_cards: {} x {} (DisplayOrientation::Landscape)",
        W, H
    );

    loop {
        {
            let mut fb = display.fb();
            fb.clear(Rgb888::BLACK);
            frame(&mut fb, 0, Rgb888::WHITE);
            frame(&mut fb, 8, Rgb888::CSS_LIME_GREEN);
            fill(&mut fb, 0, 0, 60, 60, Rgb888::CSS_YELLOW);
            text(&mut fb, "TOP-LEFT", 72, 20, Rgb888::WHITE);
            text(
                &mut fb,
                "BOTTOM-RIGHT",
                right("BOTTOM-RIGHT", 12),
                H - 12 - LH,
                Rgb888::WHITE,
            );
            text(
                &mut fb,
                "LANDSCAPE 800x480",
                centre("LANDSCAPE 800x480"),
                180,
                Rgb888::WHITE,
            );
            text(
                &mut fb,
                "nt35510 gate",
                centre("nt35510 gate"),
                214,
                Rgb888::CSS_AQUA,
            );
            text(
                &mut fb,
                "<< LEFT",
                12,
                H / 2 - LH / 2,
                Rgb888::CSS_ORANGE_RED,
            );
            text(
                &mut fb,
                "RIGHT >>",
                right("RIGHT >>", 12),
                H / 2 - LH / 2,
                Rgb888::CSS_ORANGE_RED,
            );
        }
        info!("HOLD landscape_frame");
        Timer::after(embassy_time::Duration::from_secs(30)).await;

        {
            let mut fb = display.fb();
            for x in 0..W {
                let v = (x * 255 / (W - 1)) as u8;
                fill(&mut fb, x, 48, 1, (H - 96) as u32, Rgb888::new(v, v, v));
            }
            fill(&mut fb, 0, 0, W as u32, 48, Rgb888::BLACK);
            fill(&mut fb, 0, H - 48, W as u32, 48, Rgb888::BLACK);
            text(&mut fb, "LEFT: DARK", 12, 12, Rgb888::WHITE);
            text(
                &mut fb,
                "RIGHT: BRIGHT",
                right("RIGHT: BRIGHT", 12),
                12,
                Rgb888::WHITE,
            );
            text(
                &mut fb,
                "the image's x is the panel's long axis",
                centre("the image's x is the panel's long axis"),
                H - 36,
                Rgb888::WHITE,
            );
        }
        info!("HOLD landscape_gradient");
        Timer::after(embassy_time::Duration::from_secs(30)).await;
    }
}
