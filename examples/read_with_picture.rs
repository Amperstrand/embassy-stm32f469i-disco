//! DCS reads while the picture is up (embassy-stm32f469i-disco#15, nt35510#5): fifteen
//! registers, eight rounds, asked of a panel that is showing a picture — between two holds of
//! one and the same framebuffer, which nothing redraws in between. A read that disturbed the
//! stream would show in the second hold's photograph.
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

const REGISTERS: [(u8, usize); 15] = [
    (0x0A, 4),
    (0x0B, 1),
    (0x0C, 1),
    (0x0D, 1),
    (0x0E, 1),
    (0x0F, 1),
    (0x2A, 4),
    (0x2B, 4),
    (0x36, 1),
    (0x3A, 1),
    (0x52, 1),
    (0x54, 1),
    (0xDA, 1),
    (0xDB, 1),
    (0xDC, 1),
];

const ROUNDS: u8 = 8;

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
    text(fb, "READ WITH THE PICTURE UP", 40, 120, Rgb888::WHITE);
    text(fb, "nt35510 0.2.2 gate", 40, 160, Rgb888::CSS_AQUA);
    text(fb, "15 registers, 8 rounds", 40, 200, Rgb888::WHITE);
    text(fb, "same framebuffer", 40, 240, Rgb888::WHITE);
    text(fb, "before and after", 40, 280, Rgb888::WHITE);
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
        info!("HOLD read_before");
        Timer::after(Duration::from_secs(30)).await;

        info!("HOLD read_during");
        let (mut answered, mut failed) = (0u8, 0u8);
        for round in 0..ROUNDS {
            let mut host = DsiHostAdapter::new(board.display.dsi());
            for &(cmd, n) in &REGISTERS {
                let mut buf = [0u8; 4];
                match host.read(DsiReadCommand::DcsShort { arg: cmd }, &mut buf[..n]) {
                    Ok(()) => {
                        answered += 1;
                        info!(
                            "READWHILEUP round {=u8} {:02X} = {}",
                            round,
                            cmd,
                            Hex(&buf[..n])
                        );
                    }
                    Err(_) => {
                        failed += 1;
                        info!("READWHILEUP round {=u8} {:02X} = unreadable", round, cmd);
                    }
                }
            }
            Timer::after(Duration::from_millis(400)).await;
        }
        info!(
            "READWHILEUP total answered {=u8} unreadable {=u8}",
            answered, failed
        );

        info!("HOLD read_after");
        Timer::after(Duration::from_secs(30)).await;
    }
}
