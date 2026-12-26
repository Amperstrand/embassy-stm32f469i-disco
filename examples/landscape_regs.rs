//! Landscape, with the panel asked what it holds: status, window and memory-access registers
//! after init and again with the picture up (nt35510#3: landscape draws nothing).
#![no_std]
#![no_main]

use defmt::{info, Format};
use embassy_executor::Spawner;
use embassy_stm32f469i_disco::{
    config_180, BoardHint, DisplayCtrl, DisplayOrientation, DsiHostAdapter,
};
use embassy_time::{Duration, Timer};
use embedded_display_controller::dsi::{DsiHostCtrlIo, DsiReadCommand};
use embedded_graphics::{pixelcolor::Rgb888, prelude::*};
use stm32_metapac::DSIHOST;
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

fn read(display: &mut DisplayCtrl, tag: &str) -> usize {
    let mut host = DsiHostAdapter::new(display.dsi());
    let mut answered = 0;
    for &(cmd, n) in &REGISTERS {
        let mut buf = [0u8; 4];
        match host.read(DsiReadCommand::DcsShort { arg: cmd }, &mut buf[..n]) {
            Ok(()) => {
                answered += 1;
                info!("LANDREG {} {:02X} = {}", tag, cmd, Hex(&buf[..n]));
            }
            Err(_) => info!("LANDREG {} {:02X} = unreadable", tag, cmd),
        }
    }
    answered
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
    info!("LANDREG landscape 800 x 480");
    for (name, value) in [
        ("VMCR", DSIHOST.vmcr().read().0),
        ("VCCR", DSIHOST.vccr().read().0),
        ("VPC", DSIHOST.vpcr().read().0),
        ("VNPCR", DSIHOST.vnpcr().read().0),
        ("VVACR", DSIHOST.vvacr().read().0),
        ("VCC", DSIHOST.vlcr().read().0),
        ("CMCR", DSIHOST.cmcr().read().0),
    ] {
        info!("LANDREG DSI {} = {:08x}", name, value);
    }
    let n = read(&mut display, "after_init");
    info!("LANDREG after_init answered {=usize}", n);
    loop {
        {
            let mut fb = display.fb();
            let _ = fb.clear(Rgb888::WHITE);
        }
        info!("HOLD landscape_regs_white");
        Timer::after(Duration::from_secs(30)).await;
        let n = read(&mut display, "picture_up");
        info!("LANDREG picture_up answered {=usize}", n);
    }
}
