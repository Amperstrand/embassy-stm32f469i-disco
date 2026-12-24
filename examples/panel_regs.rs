//! What the panel says its registers hold, read back over DSI after the board is up.
//!
//! On 2026-12-21 a program's screens came up moved, and nothing it set could be
//! found at fault: its framebuffer was the drawn screen, and the chip's registers
//! were this package's own example's. This reads the one place left — the panel's
//! own registers — and found them the same too. The cause was the reads
//! themselves in video mode (#48 has the account); this stays as the first thing
//! to run beside a screen that comes up wrong.
//!
//! ```text
//! cargo run --release --target thumbv7em-none-eabihf --example panel_regs
//! ```
#![no_std]
#![no_main]

use defmt::{info, Format};
use embassy_executor::Spawner;
use embassy_stm32f469i_disco::{config_180, Board, BoardHint, DsiHostAdapter};
use embedded_display_controller::dsi::{DsiHostCtrlIo, DsiReadCommand};
use embedded_graphics::pixelcolor::Rgb888;
use embedded_graphics::prelude::*;
use stm32_metapac::DSIHOST;
use {defmt_rtt as _, panic_probe as _};

/// Bytes as hex, for the log.
struct Hex<'a>(&'a [u8]);
impl Format for Hex<'_> {
    fn format(&self, f: defmt::Formatter) {
        for b in self.0 {
            defmt::write!(f, "{:02x} ", b);
        }
    }
}

/// The panel's registers, by DCS command and how many bytes answer.
const REGISTERS: [(u8, usize); 15] = [
    (0x0A, 4), // RDDST: display status, 4 bytes
    (0x0B, 1), // RDDPM: power mode
    (0x0C, 1), // RDDMADCTL: the memory access control, as the panel has it
    (0x0D, 1), // RDDCOLMOD
    (0x0E, 1), // RDDIM: image mode
    (0x0F, 1), // RDDSM: signal mode
    (0x2A, 4), // CASET: the column window
    (0x2B, 4), // RASET: the row window
    (0x36, 1), // MADCTL
    (0x3A, 1), // COLMOD
    (0x52, 1), // brightness
    (0x54, 1), // CABC
    (0xDA, 1), // ID1
    (0xDB, 1), // ID2
    (0xDC, 1), // ID3
];

fn read_panel_registers(board: &mut Board) {
    let mut host = DsiHostAdapter::new(board.display.dsi());
    for &(cmd, n) in &REGISTERS {
        let mut buf = [0u8; 4];
        match host.read(DsiReadCommand::DcsShort { arg: cmd }, &mut buf[..n]) {
            Ok(()) => info!("PANELREG {:02X} = {}", cmd, Hex(&buf[..n])),
            Err(_) => info!("PANELREG {:02X} = unreadable", cmd),
        }
    }
}

#[embassy_executor::main]
async fn main(_spawner: Spawner) {
    let p = embassy_stm32f469i_disco::init(config_180());
    let mut board = Board::try_new(p, BoardHint::ForceNt35510).expect("board init");
    {
        let mut fb = board.display.fb();
        fb.clear(Rgb888::CSS_RED);
    }
    // What the DSI host says of itself: on 2026-12-21 a read through the debug port
    // returned only the low byte of each of its registers wider than a byte.
    for (name, value) in [
        ("VMCR", DSIHOST.vmcr().read().0),
        ("VPCR", DSIHOST.vpcr().read().0),
        ("VNPCR", DSIHOST.vnpcr().read().0),
        ("VVACR", DSIHOST.vvacr().read().0),
        ("VLCR", DSIHOST.vlcr().read().0),
        ("CMCR", DSIHOST.cmcr().read().0),
        ("PCR", DSIHOST.pcr().read().0),
    ] {
        info!("DSIREG {} = {:08x}", name, value);
    }
    let v = DSIHOST.vmcr().read();
    info!(
        "DSIREG VMCR fields: lpce {} lphfpe {} lphbpe {} lpvae {} lpvfpe {} lpvbpe {} lpvsae {} fbtaae {}",
        v.lpce(), v.lphfpe(), v.lphbpe(), v.lpvae(), v.lpvfpe(), v.lpvbpe(), v.lpvsae(), v.fbtaae()
    );
    read_panel_registers(&mut board);
    info!("HOLD bsp-panel-regs");
    loop {
        embassy_time::Timer::after(embassy_time::Duration::from_secs(3600)).await;
    }
}
