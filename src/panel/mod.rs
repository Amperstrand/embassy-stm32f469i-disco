//! Panel abstraction, detection and controller-specific initialization.
//!
//! The [`DsiPanel`] trait is upstream's, by shape: embassy-stm32's `main` grew
//! `dsihost/panel.rs` (fetched 2026-12-23, kept under `refs/` for the audit)
//! with exactly this trait — the timing as associated constants, a
//! vendor-specific init, and a `LtdcConfiguration` derived from the constants.
//! This BSP vendors the shape against the release it is pinned to (the March
//! 2026 set, which has no such trait), so that when the wave lands and the
//! fleet moves to it, these impls become upstream's trait's impls and the
//! timing's one source of truth does not move again. The differences the pin
//! forces are documented on the trait, each with its reason.

mod nt35510;
mod otm8009a;

use embassy_stm32::ltdc::{LtdcConfiguration, PolarityActive, PolarityEdge};
use embassy_stm32::peripherals;

use crate::display::{DisplayInitError, DisplayOrientation};
use crate::dsi::DsiColor;

pub use nt35510::{detect_panel, BoardHint, LcdController, Nt35510Panel, PanelDetection};
pub use otm8009a::Otm8009aPanel;

/// DSI Panel trait.
///
/// Upstream's doc: "This trait must be implemented by supported panels to
/// provide timing information and perform a vendor specific init sequence."
/// (embassy-stm32 `main`, `dsihost/panel.rs`.) The constants carry the panel's
/// portrait timing; the BSP's orientation layer swaps them for landscape where
/// the panel's own header says it should (the NT35510's header swaps, the
/// OTM8009A's does not).
///
/// The polarity constants are the **DSI's**, as upstream reads them: its
/// `DsiHost::set_mode<Panel>` writes them into the host's `LPCR` with
/// `ActiveHigh => false` and `ActiveLow => true` — ST's own encoding, "DSI_VSYNC_ACTIVE_HIGH
/// == 0" (lcd.c:L206-L208). The polarities of the LTDC-to-DSI link are a different
/// thing and live in [`DsiPanel::ltdc_config`]'s default, hardcoded, as upstream's
/// default hardcodes its own.
///
/// Two divergences from upstream's shape, both forced by the pinned release
/// and both to be deleted on wave day:
///
/// - `init` is a plain `fn` taking the BSP's host type and the BSP's
///   [`DisplayOrientation`]. Upstream's is `async fn init<DSI: Instance>(dsi:
///   &mut DsiHost<'_, DSI>, color: DsiColor)`: this BSP's pinned release has
///   no async panel init (its bring-up is deliberately blocking, in board
///   order), and its panels are initialised per orientation, which upstream's
///   trait does not carry.
/// - `ltdc_config()`'s default hardcodes **this board's** LTDC-to-DSI link
///   polarities. Upstream's default hardcodes its own (`ActiveLow` for the
///   three, `FallingEdge` for the pixel clock) with the note that "the
///   polarities are set for communication between LTDC and DSIHOST and are not
///   the values specific to the panel" — the same design, different link
///   values: this BSP's are board-proven (the audit of 2026-12-22 verified
///   them against ST's board file). Whether upstream's work on this board too
///   is an A/B for a board run, not a guess.
pub trait DsiPanel {
    /// Active panel width in pixels.
    const ACTIVE_WIDTH: u16;
    /// Active panel height in pixels.
    const ACTIVE_HEIGHT: u16;
    /// Horizontal back porch.
    const HBP: u16;
    /// Horizontal front porch.
    const HFP: u16;
    /// Vertical back porch.
    const VBP: u16;
    /// Vertical front porch.
    const VFP: u16;
    /// Horizontal sync width.
    const HSYNC: u16;
    /// Vertical sync width.
    const VSYNC: u16;
    /// Horizontal sync polarity.
    const HSYNC_POLARITY: PolarityActive;
    /// Vertical sync polarity.
    const VSYNC_POLARITY: PolarityActive;
    /// Data enable polarity.
    const DATA_ENABLE_POLARITY: PolarityActive;
    /// Pixel clock edge polarity.
    const PIXEL_CLOCK_POLARITY: PolarityEdge;
    /// Size of a null packet in Sync Pulse or Event modes.
    const NULL_PACKET_SIZE: u16;
    /// Enable loose packed in RGB666 Video mode.
    const LOOSELY_PACKED: bool;
    /// Total horizontal line.
    const HLINE_TOTAL: u16 = Self::ACTIVE_WIDTH + Self::HSYNC + Self::HBP + Self::HFP;

    /// Run panel specific DSI command initialization. See the trait's doc for
    /// the divergences from upstream's signature.
    fn init(
        dsi: &mut embassy_stm32::dsihost::DsiHost<'_, peripherals::DSIHOST>,
        color: DsiColor,
        orientation: DisplayOrientation,
    ) -> Result<(), DisplayInitError>;

    /// Return an [`LtdcConfiguration`] for this panel: its timing from the
    /// constants, and the LTDC-to-DSI link's polarities — this board's, which
    /// are not the trait's (those are the DSI's). See the trait's doc.
    fn ltdc_config() -> LtdcConfiguration {
        LtdcConfiguration {
            active_width: Self::ACTIVE_WIDTH,
            active_height: Self::ACTIVE_HEIGHT,
            h_back_porch: Self::HBP,
            h_front_porch: Self::HFP,
            v_back_porch: Self::VBP,
            v_front_porch: Self::VFP,
            h_sync: Self::HSYNC,
            v_sync: Self::VSYNC,
            // The GCR this BSP has always written (board-proven; the audit of
            // 2026-12-22 verified it against ST's board file): HSYNC and VSYNC
            // active high, data enable active low, pixel clock on the rising edge.
            h_sync_polarity: PolarityActive::ActiveHigh,
            v_sync_polarity: PolarityActive::ActiveHigh,
            data_enable_polarity: PolarityActive::ActiveLow,
            pixel_clock_polarity: PolarityEdge::RisingEdge,
        }
    }
}

/// The DSI host's `LPCR` bits for a panel, from its polarity constants with
/// upstream's mapping (`DsiHost::set_mode`: `ActiveHigh => false`).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) struct DsiPolarities {
    /// `LPCR.DEP`: the data enable polarity bit.
    pub dep: bool,
    /// `LPCR.VSP`: the vertical sync polarity bit.
    pub vsp: bool,
    /// `LPCR.HSP`: the horizontal sync polarity bit.
    pub hsp: bool,
}

impl DsiPolarities {
    pub(crate) fn of<P: DsiPanel>() -> Self {
        fn bit(p: PolarityActive) -> bool {
            matches!(p, PolarityActive::ActiveLow)
        }
        Self {
            dep: bit(P::DATA_ENABLE_POLARITY),
            vsp: bit(P::VSYNC_POLARITY),
            hsp: bit(P::HSYNC_POLARITY),
        }
    }
}

/// A panel's timing as the bring-up consumes it: the configuration, plus the
/// null packet size the host's video mode wants (upstream carries it on the
/// trait; the configuration struct does not have a place for it).
pub(crate) struct PanelTiming {
    /// The LTDC- and DSI-side timing.
    pub ltdc: LtdcConfiguration,
    /// The null packet size the panel's video mode uses.
    pub null_packet_size: u16,
    /// The DSI host's sync and data-enable polarities for the panel.
    pub dsi_polarities: DsiPolarities,
}

/// The panel's timing in the orientation asked for.
///
/// Landscape is a panel's own affair, per its header: the NT35510's landscape
/// is its portrait with horizontal and vertical exchanged ("NT35510_800X480_HSYNC
/// = NT35510_480X800_VSYNC", stm32-nt35510.h L157-L162), while the OTM8009A's
/// is the same numbers both ways ("OTM8009A_800X480_HSYNC =
/// OTM8009A_480X800_HSYNC", stm32-otm8009a/otm8009a.h L155-L160). The active
/// area turns with the orientation for both.
pub(crate) fn panel_timing(
    controller: LcdController,
    orientation: DisplayOrientation,
) -> PanelTiming {
    let mut ltdc = match controller {
        LcdController::Nt35510 => Nt35510Panel::ltdc_config(),
        LcdController::Otm8009a => Otm8009aPanel::ltdc_config(),
    };
    let null_packet_size = match controller {
        LcdController::Nt35510 => Nt35510Panel::NULL_PACKET_SIZE,
        LcdController::Otm8009a => Otm8009aPanel::NULL_PACKET_SIZE,
    };
    let dsi_polarities = match controller {
        LcdController::Nt35510 => DsiPolarities::of::<Nt35510Panel>(),
        LcdController::Otm8009a => DsiPolarities::of::<Otm8009aPanel>(),
    };
    if orientation == DisplayOrientation::Landscape {
        let portrait = ltdc;
        let (active_width, active_height) = (portrait.active_height, portrait.active_width);
        let (h_sync, h_back_porch, h_front_porch, v_sync, v_back_porch, v_front_porch) =
            if controller == LcdController::Nt35510 {
                (
                    portrait.v_sync,
                    portrait.v_back_porch,
                    portrait.v_front_porch,
                    portrait.h_sync,
                    portrait.h_back_porch,
                    portrait.h_front_porch,
                )
            } else {
                (
                    portrait.h_sync,
                    portrait.h_back_porch,
                    portrait.h_front_porch,
                    portrait.v_sync,
                    portrait.v_back_porch,
                    portrait.v_front_porch,
                )
            };
        ltdc = LtdcConfiguration {
            active_width,
            active_height,
            h_sync,
            h_back_porch,
            h_front_porch,
            v_sync,
            v_back_porch,
            v_front_porch,
            ..portrait
        };
    }
    PanelTiming {
        ltdc,
        null_packet_size,
        dsi_polarities,
    }
}

/// Runs the detected panel's vendor init, through the [`DsiPanel`] trait.
pub(crate) fn init_panel(
    controller: LcdController,
    dsi: &mut embassy_stm32::dsihost::DsiHost<'_, peripherals::DSIHOST>,
    color: DsiColor,
    orientation: DisplayOrientation,
) -> Result<(), DisplayInitError> {
    match controller {
        LcdController::Nt35510 => Nt35510Panel::init(dsi, color, orientation),
        LcdController::Otm8009a => Otm8009aPanel::init(dsi, color, orientation),
    }
}
