//! DCS reads a second apart while the picture is up (embassy-stm32f469i-disco#15).
//! `read_with_picture` tore the picture for as long as its reads came back to back, and
//! `read_one` showed nothing of a single read. This asks one register ten times, a second
//! between asks, and holds across them.
#![no_std]
#![no_main]

use defmt::{info, Format};
use embassy_executor::Spawner;
use embassy_stm32f469i_disco::{config_180, Board, BoardHint, DsiHostAdapter};
use embassy_time::{Duration, Timer};
use embedded_display_controller::dsi::{DsiHostCtrlIo, DsiReadCommand};
use embedded_graphics::{
    mono_font::{ascii::FONT_10X20, MonoTextStyle},
    pixelcolor::Rgb888,
    prelude::*,
    primitives::{PrimitiveStyle, Rectangle},
    text::Text,
};
use {defmt_rtt as _, panic_probe as _};

struct Hex<'a>(&'a [u8]);
impl Format for Hex<'_> {
    fn format(&self, f: defmt::Formatter) {
        for b in self.0 {
            defmt::write!(f, "{:02x} ", b);
        }
    }
}

fn fill(d: &mut impl DrawTarget<Color = Rgb888>, x: i32, y: i32, w: u32, h: u32, c: Rgb888) {
    let _ = Rectangle::new(Point::new(x, y), Size::new(w, h))
        .into_styled(PrimitiveStyle::with_fill(c))
        .draw(d);
}

fn text(d: &mut impl DrawTarget<Color = Rgb888>, s: &str, x: i32, y: i32, c: Rgb888) {
    let _ = Text::new(s, Point::new(x, y), MonoTextStyle::new(&FONT_10X20, c)).draw(d);
}

fn picture(fb: &mut impl DrawTarget<Color = Rgb888>) {
    let _ = fb.clear(Rgb888::BLACK);
    for i in [2u32, 6] {
        fill(fb, i as i32, i as i32, 480 - 2 * i, 2, Rgb888::WHITE);
        fill(
            fb,
            i as i32,
            800 - 2 - i as i32,
            480 - 2 * i,
            2,
            Rgb888::WHITE,
        );
        fill(fb, i as i32, i as i32, 2, 800 - 2 * i, Rgb888::WHITE);
        fill(fb, 478 - i as i32, i as i32, 2, 800 - 2 * i, Rgb888::WHITE);
    }
    fill(fb, 24, 24, 48, 48, Rgb888::CSS_RED);
    fill(fb, 408, 24, 48, 48, Rgb888::CSS_LIME_GREEN);
    fill(fb, 24, 728, 48, 48, Rgb888::CSS_BLUE);
    fill(fb, 408, 728, 48, 48, Rgb888::WHITE);
    text(fb, "READS 1 S APART", 40, 120, Rgb888::WHITE);
    text(fb, "0x0A, ten asks", 40, 160, Rgb888::WHITE);
    text(fb, "picture untouched", 40, 200, Rgb888::WHITE);
    for x in 0..480 {
        let v = (x * 255 / 479) as u8;
        fill(fb, x, 600, 1, 60, Rgb888::new(v, v, v));
    }
    for i in 0..30 {
        let c = if i % 2 == 0 {
            Rgb888::WHITE
        } else {
            Rgb888::BLACK
        };
        fill(fb, i * 16, 680, 16, 32, c);
    }
}

#[embassy_executor::main]
async fn main(_spawner: Spawner) {
    let p = embassy_stm32::init(config_180());
    let mut board = Board::try_new(p, BoardHint::ForceNt35510).expect("board init");
    loop {
        {
            let mut fb = board.display.fb();
            picture(&mut fb);
        }
        info!("HOLD spaced_before");
        Timer::after(Duration::from_secs(8)).await;

        info!("HOLD spaced_during");
        let mut answered = 0u8;
        for round in 0..10u8 {
            let mut buf = [0u8; 4];
            let mut host = DsiHostAdapter::new(board.display.dsi());
            match host.read(DsiReadCommand::DcsShort { arg: 0x0A }, &mut buf) {
                Ok(()) => {
                    answered += 1;
                    info!("READSPACED round {=u8} 0A = {}", round, Hex(&buf));
                }
                Err(_) => info!("READSPACED round {=u8} 0A = unreadable", round),
            }
            Timer::after(Duration::from_millis(1000)).await;
        }
        info!("READSPACED answered {=u8} of 10", answered);

        info!("HOLD spaced_after");
        Timer::after(Duration::from_secs(20)).await;
    }
}
