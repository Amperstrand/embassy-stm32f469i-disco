//! Sleep and wake, with the picture coming back (nt35510#5): a picture is held, the panel is
//! put to sleep and held dark, woken and held as it comes without configuration, initialised
//! again as the BSP does it, and the same picture is drawn and held.
#![no_std]
#![no_main]

use defmt::info;
use embassy_executor::Spawner;
use embassy_stm32f469i_disco::{config_180, Board, BoardHint, DsiHostAdapter};
use embassy_time::{Delay, Duration, Timer};
use embedded_graphics::{
    mono_font::{ascii::FONT_10X20, MonoTextStyle},
    pixelcolor::Rgb888,
    prelude::*,
    primitives::{PrimitiveStyle, Rectangle},
    text::Text,
};
use nt35510::{ColorFormat, ColorMap, Mode, Nt35510, Nt35510Config};
use {defmt_rtt as _, panic_probe as _};

fn fill(d: &mut impl DrawTarget<Color = Rgb888>, x: i32, y: i32, w: u32, h: u32, c: Rgb888) {
    let _ = Rectangle::new(Point::new(x, y), Size::new(w, h))
        .into_styled(PrimitiveStyle::with_fill(c))
        .draw(d);
}

fn text(d: &mut impl DrawTarget<Color = Rgb888>, s: &str, x: i32, y: i32, c: Rgb888) {
    let _ = Text::new(s, Point::new(x, y), MonoTextStyle::new(&FONT_10X20, c)).draw(d);
}

fn picture(fb: &mut impl DrawTarget<Color = Rgb888>) {
    let _ = fb.clear(Rgb888::CSS_BLUE);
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
    fill(fb, 408, 728, 48, 48, Rgb888::WHITE);
    text(fb, "SLEEP AND WAKE", 40, 120, Rgb888::WHITE);
    text(fb, "nt35510 0.2.2 gate", 40, 160, Rgb888::WHITE);
    text(fb, "drawn again after init", 40, 200, Rgb888::WHITE);
    for x in 0..480 {
        let v = (x * 255 / 479) as u8;
        fill(fb, x, 600, 1, 60, Rgb888::new(v, v, v));
    }
}

fn config() -> Nt35510Config {
    Nt35510Config {
        mode: Mode::Portrait,
        color_map: ColorMap::Rgb,
        color_format: ColorFormat::Rgb888,
        cols: 480,
        rows: 800,
    }
}

#[embassy_executor::main]
async fn main(_spawner: Spawner) {
    let p = embassy_stm32::init(config_180());
    let mut board = Board::try_new(p, BoardHint::ForceNt35510).expect("board init");
    let mut panel = Nt35510::new();
    let mut delay = Delay;
    loop {
        {
            let mut fb = board.display.fb();
            picture(&mut fb);
        }
        info!("HOLD sw_before");
        Timer::after(Duration::from_secs(30)).await;

        let slept = {
            let mut dsi = DsiHostAdapter::new(board.display.dsi());
            panel.sleep_in(&mut dsi, &mut delay).is_ok()
        };
        info!("SLEEPWAKE sleep_in ok={=bool}", slept);
        info!("HOLD sw_asleep");
        Timer::after(Duration::from_secs(30)).await;

        let woke = {
            let mut dsi = DsiHostAdapter::new(board.display.dsi());
            panel.sleep_out(&mut dsi, &mut delay).is_ok()
        };
        info!("SLEEPWAKE sleep_out ok={=bool}", woke);
        info!("HOLD sw_awake_unconfigured");
        Timer::after(Duration::from_secs(30)).await;

        let inited = {
            let mut dsi = DsiHostAdapter::new(board.display.dsi());
            panel
                .init_with_config(&mut dsi, &mut delay, config())
                .is_ok()
        };
        info!("SLEEPWAKE init_again ok={=bool}", inited);
        {
            let mut fb = board.display.fb();
            picture(&mut fb);
        }
        info!("HOLD sw_after");
        Timer::after(Duration::from_secs(30)).await;
    }
}
