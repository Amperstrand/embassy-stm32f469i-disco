//! Landscape, one intervention at a time, each held for a photograph (nt35510#3: landscape
//! draws nothing, with the panel's registers reading as intended).
#![no_std]
#![no_main]

use defmt::info;
use embassy_executor::Spawner;
use embassy_stm32f469i_disco::{
    config_180, BoardHint, DisplayCtrl, DisplayOrientation, DsiHostAdapter,
};
use embassy_time::{Duration, Timer};
use embedded_display_controller::dsi::{DsiHostCtrlIo, DsiReadCommand, DsiWriteCommand};
use embedded_graphics::{pixelcolor::Rgb888, prelude::*};
use nt35510::Nt35510;
use {defmt_rtt as _, panic_probe as _};

macro_rules! reg {
    ($d:expr, $c:expr) => {{
        let mut host = DsiHostAdapter::new($d.dsi());
        let mut buf = [0u8; 1];
        match host.read(DsiReadCommand::DcsShort { arg: $c }, &mut buf) {
            Ok(()) => buf[0],
            Err(_) => 0xfe,
        }
    }};
}

macro_rules! wr {
    ($d:expr, $c:expr, $data:expr) => {{
        let mut host = DsiHostAdapter::new($d.dsi());
        let r = match $data {
            Some(v) => host.write(DsiWriteCommand::DcsShortP1 { arg: $c, data: v }),
            None => host.write(DsiWriteCommand::DcsShortP0 { arg: $c }),
        };
        info!(
            "LPROBE write {:02X} {:02X} ok={=bool}",
            $c,
            $data.unwrap_or(0),
            r.is_ok()
        );
    }};
}

macro_rules! hold {
    ($d:expr, $name:expr) => {{
        info!(
            "HOLD {} (52={:02x} 0A={:02x} 0F={:02x})",
            $name,
            reg!($d, 0x52),
            reg!($d, 0x0A),
            reg!($d, 0x0F)
        );
        Timer::after(Duration::from_secs(12)).await;
    }};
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
        BoardHint::ForceNt35510,
        DisplayOrientation::Landscape,
    )
    .expect("display init in landscape");
    {
        let mut fb = display.fb();
        let _ = fb.clear(Rgb888::WHITE);
    }
    hold!(display, "lp_init");
    let mut panel = Nt35510::new();
    {
        let mut host = DsiHostAdapter::new(display.dsi());
        info!(
            "LPROBE set_brightness ok={=bool}",
            panel.set_brightness(&mut host, 0x7f).is_ok()
        );
    }
    hold!(display, "lp_brightness_7f");
    {
        let mut host = DsiHostAdapter::new(display.dsi());
        info!(
            "LPROBE set_backlight ok={=bool}",
            panel.set_backlight(&mut host, true).is_ok()
        );
    }
    hold!(display, "lp_backlight_on");
    wr!(display, 0x28, None);
    Timer::after(Duration::from_millis(50)).await;
    wr!(display, 0x29, None);
    hold!(display, "lp_dispon");
    for (madctl, name) in [
        (0x60u8, "lp_madctl_60"),
        (0xa0, "lp_madctl_a0"),
        (0xe0, "lp_madctl_e0"),
        (0x80, "lp_madctl_80"),
    ] {
        wr!(display, 0x36, Some(madctl));
        {
            let mut host = DsiHostAdapter::new(display.dsi());
            let w = [0x00u8, 0x00, 0x03, 0x1f];
            let r1 = host
                .write(DsiWriteCommand::DcsLongWrite {
                    arg: 0x2a,
                    data: &w,
                })
                .is_ok();
            let h = [0x00u8, 0x00, 0x01, 0xdf];
            let r2 = host
                .write(DsiWriteCommand::DcsLongWrite {
                    arg: 0x2b,
                    data: &h,
                })
                .is_ok();
            info!("LPROBE window ok {} {}", r1, r2);
        }
        hold!(display, name);
    }
    loop {
        info!("HOLD lp_done");
        Timer::after(Duration::from_secs(30)).await;
    }
}
