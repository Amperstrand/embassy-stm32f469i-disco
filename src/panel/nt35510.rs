use embassy_stm32::{dsihost, peripherals};
use embassy_time::{block_for, Duration};
use embedded_display_controller::dsi::DsiHostCtrlIo;
use embedded_hal::delay::DelayNs;
use nt35510::Nt35510;
#[cfg(feature = "display")]
use otm8009a::Otm8009A;

use embassy_stm32::ltdc::{PolarityActive, PolarityEdge};

use crate::display::{DisplayInitError, DisplayOrientation};
use crate::dsi::{DsiColor, DsiHostAdapter};
use crate::panel::DsiPanel;

/// The NT35510 panel this board carries: a type carrying its timing for the
/// [`DsiPanel`] trait, its vendor init from the `nt35510` crate.
///
/// The timing constants are ST's own for this panel on this board, each cited
/// where ST states it. `480X800` in the names is the panel's portrait active
/// area.
///
/// The timing's story, carried here from where it lived in ltdc.rs: ST's board
/// file's numbers verbatim (stm32-nt35510, nt35510.h L145-L151; used by the
/// disco board file, stm32469i_discovery_lcd.c L254-L259 at ec051de). Linux's
/// panel-novatek-nt35510 has the same horizontal values for its video-mode
/// panel, and smaller vertical ones. The nt35510 crate carries these numbers
/// as `PanelTiming::PORTRAIT_DSI`. A frame is 550 px x 1220 lines: at the
/// 27.429 MHz pixel clock, 27,429,000 / 671,000 = 40.9 Hz. Not
/// `nt35510::PanelTiming::STANDARD_PORTRAIT` (V_SYNC 1, V_BP 15, V_FP 16),
/// which the sync BSP uses: in DSI video mode that timing crops the top rows —
/// "LTDC starts emitting active pixels before the panel's vertical active
/// window opens" (the crate's own account) — those numbers are the OTM8009A's
/// (panel/otm8009a.rs), not this panel's.
pub struct Nt35510Panel;

struct BusyDelay;

impl DelayNs for BusyDelay {
    fn delay_ns(&mut self, ns: u32) {
        block_for(Duration::from_nanos(ns as u64));
    }
}

/// Supported LCD panel controllers.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum LcdController {
    /// NT35510 panel (default on STM32F469I-Discovery).
    Nt35510,
    /// OTM8009A panel (alternate).
    Otm8009a,
}

/// Hint for panel auto-detection during [`DisplayCtrl::new()`](crate::DisplayCtrl::new).
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum BoardHint {
    /// Probe the panel via DSI reads and fall back to NT35510 on failure.
    Auto,
    /// Skip probe, assume NT35510. Recommended while [`BoardHint::Auto`]'s
    /// outcome cannot be seen (#69): a detection and a fallback look alike.
    ForceNt35510,
    /// Skip probe, assume OTM8009A.
    ForceOtm8009a,
}

/// Detect the LCD panel controller via DSI command-mode reads.
///
/// When [`BoardHint::Auto`] is given, attempts up to 3 NT35510 probes via DSI.
/// Falls back to [`LcdController::Nt35510`] if all probes fail — silently, to
/// the caller: the outcome is logged only under the `defmt` feature, and is the
/// same `Nt35510` either way (#69). On the board the register reads answer
/// since `v0.3.1` (#67); whether a probe under `Auto` does is not yet shown.
/// Forced hints ([`BoardHint::ForceNt35510`], [`BoardHint::ForceOtm8009a`])
/// skip the probe entirely.
pub fn detect_panel(dsi: &mut impl DsiHostCtrlIo, hint: BoardHint) -> LcdController {
    if hint == BoardHint::ForceNt35510 {
        return LcdController::Nt35510;
    }
    if hint == BoardHint::ForceOtm8009a {
        return LcdController::Otm8009a;
    }

    let mut panel = Nt35510::new();
    let mut mismatch_count = 0u32;
    let mut first_mismatch_id: u8 = 0;

    for _attempt in 0..3 {
        match panel.probe(dsi) {
            Ok(()) => {
                #[cfg(feature = "defmt")]
                defmt::info!("detect_panel: NT35510 detected on attempt {}", _attempt + 1);
                return LcdController::Nt35510;
            }
            Err(nt35510::Error::ProbeMismatch(id)) => {
                #[cfg(feature = "defmt")]
                defmt::info!(
                    "detect_panel: attempt {} mismatch, RDID2=0x{:02x}",
                    _attempt + 1,
                    id
                );
                if mismatch_count == 0 {
                    first_mismatch_id = id;
                }
                mismatch_count += 1;
            }
            Err(nt35510::Error::DsiRead) => {
                #[cfg(feature = "defmt")]
                defmt::warn!("detect_panel: attempt {} DSI read error", _attempt + 1);
            }
            Err(_) => {
                #[cfg(feature = "defmt")]
                defmt::warn!("detect_panel: attempt {} unknown error", _attempt + 1);
            }
        }
        BusyDelay.delay_ms(5);
    }

    #[cfg(feature = "defmt")]
    defmt::info!(
        "detect_panel: {} mismatches, first_id=0x{:02x} — falling back to NT35510",
        mismatch_count,
        first_mismatch_id
    );

    #[cfg(feature = "display")]
    if mismatch_count >= 2 && first_mismatch_id != 0 {
        let mut otm = Otm8009A::new();
        if otm.id_matches(dsi).unwrap_or(false) {
            return LcdController::Otm8009a;
        }
    }

    LcdController::Nt35510
}

impl DsiPanel for Nt35510Panel {
    // The whole block is ST's, for this panel on this board: stm32-nt35510.h,
    // "Timing parameters for NT35510 480X800 width LCD".
    const ACTIVE_WIDTH: u16 = 480;
    const ACTIVE_HEIGHT: u16 = 800;
    const HBP: u16 = 34;
    const HFP: u16 = 34;
    const VBP: u16 = 150;
    const VFP: u16 = 150;
    const HSYNC: u16 = 2;
    const VSYNC: u16 = 120;
    // The DSI's sync and data-enable polarities, which the host's LPCR takes
    // (upstream's `set_mode` reads exactly these): "DSI_VSYNC_ACTIVE_HIGH",
    // "DSI_HSYNC_ACTIVE_HIGH", "DSI_DATA_ENABLE_ACTIVE_HIGH" (lcd.c:L272-L274) —
    // ST's one handle config for both panels the board file carries.
    const HSYNC_POLARITY: PolarityActive = PolarityActive::ActiveHigh;
    const VSYNC_POLARITY: PolarityActive = PolarityActive::ActiveHigh;
    const DATA_ENABLE_POLARITY: PolarityActive = PolarityActive::ActiveHigh;
    // The pixel clock is the LTDC's; this is what its GCR has always carried.
    const PIXEL_CLOCK_POLARITY: PolarityEdge = PolarityEdge::RisingEdge;
    // "hdsivideo_handle.NullPacketSize = 0xFFF" (lcd.c:L276): one value for
    // both panels the board file carries.
    const NULL_PACKET_SIZE: u16 = 0x0FFF;
    // Only RGB666 Config 2 is loosely packed (upstream's mode.rs); this board
    // runs RGB888 and RGB565.
    const LOOSELY_PACKED: bool = false;

    fn init(
        dsi: &mut dsihost::DsiHost<'_, peripherals::DSIHOST>,
        color: DsiColor,
        orientation: DisplayOrientation,
    ) -> Result<(), DisplayInitError> {
        BusyDelay.delay_ms(120);
        #[cfg(feature = "defmt")]
        defmt::info!("DC::new: starting NT35510 init via nt35510 crate");

        let mut panel = Nt35510::new();
        let mut dsi_adapter = DsiHostAdapter::new(dsi);
        let mut delay = BusyDelay;
        let config = nt35510::Nt35510Config {
            mode: orientation.nt35510_mode(),
            color_map: nt35510::ColorMap::Rgb,
            color_format: match color {
                DsiColor::Rgb888 => nt35510::ColorFormat::Rgb888,
                DsiColor::Rgb565Config1 => nt35510::ColorFormat::Rgb565,
                // The BSP's `DisplayFormat` only produces the two above; the
                // trait carries upstream's full set, and the crate has no
                // place for the rest.
                _ => {
                    #[cfg(feature = "defmt")]
                    defmt::warn!(
                        "NT35510Panel::init: color {=?} not supported by the crate",
                        color
                    );
                    return Err(DisplayInitError::PanelInit);
                }
            },
            cols: Self::ACTIVE_WIDTH,
            rows: Self::ACTIVE_HEIGHT,
        };
        panel
            .init_with_config(&mut dsi_adapter, &mut delay, config)
            .map_err(|_| DisplayInitError::PanelInit)?;

        #[cfg(feature = "defmt")]
        defmt::info!("DC::new: NT35510 init done");
        Ok(())
    }
}
