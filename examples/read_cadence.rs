//! At what cadence a DCS read costs the picture (embassy-stm32f469i-disco#15).
//! `read_with_picture`'s rounds — fifteen reads back to back, one every 22 ms — tear the
//! picture for as long as they run; `read_one` and `read_spaced` leave no frame torn. This
//! holds one framebuffer and runs the round's fifteen registers once at each of seven waits
//! between a read and the next, so a recording of the panel, every read's line on the host's
//! clock, says where the tear begins.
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

/// The round of `read_with_picture`: fifteen registers, the same fifteen, in the same order.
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

/// A burst's name — the cadence it aims at, in milliseconds — and the milliseconds waited
/// between a read and the next. A read takes about 22: its own bus turn-around, and the
/// stream's stop of 20 and start that ends it.
const WAITS: [(&str, u64); 7] = [
    ("cad_22", 0),
    ("cad_30", 8),
    ("cad_42", 20),
    ("cad_62", 40),
    ("cad_82", 60),
    ("cad_122", 100),
    ("cad_222", 200),
];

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
    text(fb, "AT WHAT CADENCE", 40, 120, Rgb888::WHITE);
    text(fb, "a read costs the picture", 40, 160, Rgb888::CSS_AQUA);
    text(fb, "15 registers, 7 bursts", 40, 200, Rgb888::WHITE);
    text(fb, "22 to 222 ms a read", 40, 240, Rgb888::WHITE);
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
        info!("HOLD cadence_before");
        Timer::after(Duration::from_secs(8)).await;

        for &(name, wait) in &WAITS {
            info!("HOLD {}", name);
            let mut host = DsiHostAdapter::new(board.display.dsi());
            for &(cmd, n) in &REGISTERS {
                let mut buf = [0u8; 4];
                match host.read(DsiReadCommand::DcsShort { arg: cmd }, &mut buf[..n]) {
                    Ok(()) => info!("READCADENCE {} {:02X} = {}", name, cmd, Hex(&buf[..n])),
                    Err(_) => info!("READCADENCE {} {:02X} = unreadable", name, cmd),
                }
                if wait > 0 {
                    Timer::after(Duration::from_millis(wait)).await;
                }
            }
            Timer::after(Duration::from_millis(3000)).await;
        }

        info!("HOLD cadence_after");
        Timer::after(Duration::from_secs(10)).await;
    }
}
