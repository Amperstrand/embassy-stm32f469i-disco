//! The measuring cards, shown one after another, each held and named over RTT
//! (`HOLD <prefix>-<card>`), for a camera on the panel. Shared by the two formats:
//! the caller draws each card into whatever framebuffer it has.

use defmt::info;
use embassy_time::{Duration, Timer};
use hil_screens::bench;

/// Seconds each card is held. The camera's page needs about a second and a half to
/// take a still, after the host has waited for the exposure to settle: at 4 s every
/// photograph showed the next card, and at 8 s the camera's exposure was still settling (2026-12-21).
pub const HOLD_SECS: u64 = 12;

/// Names every card in turn, forever; `draw` puts one on the panel.
pub async fn run(prefix: &str, mut draw: impl FnMut(&str)) {
    loop {
        for name in bench::CARDS {
            draw(name);
            info!("HOLD {}-{}", prefix, name);
            Timer::after(Duration::from_secs(HOLD_SECS)).await;
        }
    }
}
