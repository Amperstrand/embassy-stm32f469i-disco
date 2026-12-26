//! The cost of one DCS read while the picture is up (embassy-stm32f469i-disco#15).
//! `read_with_picture` showed the picture torn for as long as its rounds of fifteen reads
//! came back to back. This asks one register once and holds at once, so the photographs
//! after the read show how long the panel stays out of step.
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
    text(fb, "ONE READ", 40, 120, Rgb888::WHITE);
    text(fb, "0x0A, asked once", 40, 160, Rgb888::WHITE);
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
        info!("HOLD one_before");
        Timer::after(Duration::from_secs(8)).await;

        let mut buf = [0u8; 4];
        let mut host = DsiHostAdapter::new(board.display.dsi());
        match host.read(DsiReadCommand::DcsShort { arg: 0x0A }, &mut buf) {
            Ok(()) => info!("READONE 0A = {}", Hex(&buf)),
            Err(_) => info!("READONE 0A = unreadable"),
        }
        info!("HOLD one_after");
        Timer::after(Duration::from_secs(25)).await;
    }
}
