//! The DSI host's own test patterns on the panel. The colour bars and the bit-error-rate
//! pattern are generated in the host itself (`DSI_VMCR` bit 16 PGE enables the generator,
//! bit 20 PGM picks BER over bars: RM0386, and the F469 SVD) and need no SDRAM and no
//! LTDC layer content. A camera that sees the bars right has shown the link and the panel
//! to be good: whatever is then wrong with a picture is on the framebuffer's side. Each
//! state is held and named over RTT.
//!
//! Upstream stm32f4xx-hal's `f469disco-lcd-test` does the same on this board.
//!
//! ```text
//! cargo run --release --target thumbv7em-none-eabihf --example dsi_pattern
//! ```
#![no_std]
#![no_main]

use defmt::info;
use embassy_executor::Spawner;
use embassy_stm32f469i_disco::{config_180, Board, BoardHint};
use embassy_time::{Duration, Timer};
use stm32_metapac::dsihost::regs::Vmcr;
use stm32_metapac::DSIHOST;
use {defmt_rtt as _, panic_probe as _};

const PGE: u32 = 1 << 16;
const PGM: u32 = 1 << 20;

/// Shows the host's colour bars (`false`), its BER pattern (`true`), or the layer again (`None`).
fn pattern(ber: Option<bool>) {
    let v = DSIHOST.vmcr().read().0;
    let v = match ber {
        None => v & !PGE,
        Some(ber) => (v | PGE) & !PGM | (u32::from(ber) << 20),
    };
    DSIHOST.vmcr().write_value(Vmcr(v));
}

#[embassy_executor::main]
async fn main(_spawner: Spawner) {
    let p = embassy_stm32f469i_disco::init(config_180());
    let mut board = Board::try_new(p, BoardHint::ForceNt35510).expect("board init");
    {
        let mut fb = board.display.fb();
        fb.clear(hil_screens::colors::BG);
    }
    loop {
        for (name, ber) in [
            ("dsi_bars", Some(false)),
            ("dsi_ber", Some(true)),
            ("dsi_off", None),
        ] {
            pattern(ber);
            info!("HOLD {}", name);
            Timer::after(Duration::from_secs(20)).await;
        }
    }
}
