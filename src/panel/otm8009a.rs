//! The OTM8009A panel: the B01 revision's alternate, with ST's own timing.

use embassy_stm32::ltdc::{PolarityActive, PolarityEdge};
use embassy_stm32::peripherals;
use embassy_time::{block_for, Duration};
use otm8009a::Otm8009A;

use crate::display::{DisplayInitError, DisplayOrientation};
use crate::dsi::{DsiColor, DsiHostAdapter};
use crate::panel::DsiPanel;
use embedded_hal::delay::DelayNs;

struct BusyDelay;

impl DelayNs for BusyDelay {
    fn delay_ns(&mut self, ns: u32) {
        block_for(Duration::from_nanos(ns as u64));
    }
}

/// Adapter for OTM8009A (requires embedded-hal 0.2 blocking delay traits).
struct DelayMsAdapter;

impl embedded_hal_02::blocking::delay::DelayMs<u32> for DelayMsAdapter {
    fn delay_ms(&mut self, ms: u32) {
        block_for(Duration::from_millis(ms as u64));
    }
}

/// The OTM8009A panel the B01 revision of this board carries: a type carrying
/// its timing for the [`DsiPanel`] trait, its vendor init from the `otm8009a`
/// crate.
///
/// The timing is ST's own for this panel — and it is **not** the NT35510's,
/// which is what this BSP fed it until 2026-12-23: ST's board file picks the
/// timing per detected driver ("if (Lcd_Driver_Type == LCD_CTRL_NT35510) ...
/// else ...", lcd.c L265-L282), and the OTM8009A's vertical timing is
/// VSYNC 1, VBP 15, VFP 16 ("stm32-otm8009a/otm8009a.h L147-L149), where the
/// NT35510's is 120/150/150. The two horizontal values agree (2/34/34). This
/// path has never run on a board (issue #51): it is compile-checked, as the
/// orientation fix of 2026-12-22 was.
pub struct Otm8009aPanel;

impl DsiPanel for Otm8009aPanel {
    // The whole block is ST's, for this panel: stm32-otm8009a/otm8009a.h,
    // "Timing parameters for OTM8009A 480X800 width LCD".
    const ACTIVE_WIDTH: u16 = 480;
    const ACTIVE_HEIGHT: u16 = 800;
    const HBP: u16 = 34;
    const HFP: u16 = 34;
    const VBP: u16 = 15;
    const VFP: u16 = 16;
    const HSYNC: u16 = 2;
    const VSYNC: u16 = 1;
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
        dsi: &mut embassy_stm32::dsihost::DsiHost<'_, peripherals::DSIHOST>,
        color: DsiColor,
        orientation: DisplayOrientation,
    ) -> Result<(), DisplayInitError> {
        use otm8009a::{ColorMap, FrameRate, Mode, Otm8009AConfig};

        // The panel is initialised in the LTDC orientation asked for: `Mode` picks
        // MADCTR (the crate: "if config.mode == Mode::Portrait { 0 } else {
        // OTM8009A_MADCTR_MODE_LANDSCAPE /* MX=1 MV=1 */ }") and CASET/PASET follow
        // cols/rows, which this BSP already passes as the oriented width/height
        // (portrait 480x800, landscape 800x480 — `orientation.width()`/`height()`
        // elsewhere; here the panel's own consts are the portrait 480/800, so
        // they must swap for landscape like the nt35510 branch's mode does).
        let mode = match orientation {
            DisplayOrientation::Portrait => Mode::Portrait,
            DisplayOrientation::Landscape => Mode::Landscape,
        };
        let (cols, rows) = match orientation {
            DisplayOrientation::Portrait => (Self::ACTIVE_WIDTH, Self::ACTIVE_HEIGHT),
            DisplayOrientation::Landscape => (Self::ACTIVE_HEIGHT, Self::ACTIVE_WIDTH),
        };

        BusyDelay.delay_ms(120);
        let mut panel = Otm8009A::new();
        let mut dsi_adapter = DsiHostAdapter::new(dsi);
        let mut delay = DelayMsAdapter;
        let config = Otm8009AConfig {
            frame_rate: FrameRate::_60Hz,
            mode,
            color_map: ColorMap::Rgb,
            cols,
            rows,
        };
        // The crate's only colour map is RGB (set above); of the trait's
        // colours, this BSP's formats are RGB888 and RGB565, both under it —
        // the rest have no place to go, same as the nt35510's crate.
        match color {
            DsiColor::Rgb888 | DsiColor::Rgb565Config1 => {}
            _ => {
                #[cfg(feature = "defmt")]
                defmt::warn!(
                    "Otm8009aPanel::init: color {=?} not supported by the crate",
                    color
                );
                return Err(DisplayInitError::PanelInit);
            }
        }
        panel
            .init(&mut dsi_adapter, config, &mut delay)
            .map_err(|_| DisplayInitError::PanelInit)?;

        #[cfg(feature = "defmt")]
        defmt::info!("DC::new: OTM8009A init done");
        Ok(())
    }
}
