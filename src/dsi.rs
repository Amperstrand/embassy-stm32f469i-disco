//! DSI host register access and configuration helpers.
//!
//! Every value here is ST's, from the board file for this board (`32f469idiscovery-bsp`,
//! `stm32469i_discovery_lcd.c`). The `lcd.c` line numbers are at commit `ec051de`, the
//! revision embassy's own `dsi_bsp.rs` example cites; each value was checked against that
//! example too on 2026-12-22.
//!
//! Reads answer on this board: `examples/panel_regs.rs` reads the panel's registers back.
//! A read made
//! with the picture up moved the picture on 2026-12-21, three bursts of five in four: PR #48
//! (`fix/dsi-read-resync`) has the account, the evidence and the fix, which stops and starts
//! the host around every read. [`crate::BoardHint::ForceNt35510`] skips the probe.

use embassy_stm32::ltdc::LtdcConfiguration;
use embassy_stm32::{dsihost, peripherals};
use embassy_time::{block_for, Duration};
use embedded_display_controller::dsi::{DsiHostCtrlIo, DsiReadCommand, DsiWriteCommand};
use stm32_metapac::dsihost::regs::{Ier0, Ier1};
use stm32_metapac::DSIHOST;

use crate::display::DisplayInitError;
use crate::panel::DsiPolarities;

// "500 MHz / 8 = 62.5 MHz = 62500 kHz": the DSI PLL below, from the 8 MHz HSE (lcd.c:L224).
const DSI_LANE_BYTE_CLK_KHZ: u32 = 62_500;
// "LcdClk = 27429 kHz" (lcd.c:L183): PLLSAI's 384 MHz / 7 = 54.857 MHz, / 2 = 27.429 MHz
// (lcd.c:L337-L344). The / 2 is embassy's `Ltdc::setup_clocks`, which sets `RCC_PLLSAIDIVR_2`
// "as in ST's BSP example for the STM32F469I-DISCO".
const LTDC_PIXEL_CLK_KHZ: u32 = 27_429;
// "TXEscapeCkdiv = f(LaneByteClk)/15.62 = 4" (lcd.c:L229-L230).
const TX_ESCAPE_CKDIV: u8 = (DSI_LANE_BYTE_CLK_KHZ / 15_620) as u8;

// Pixels to lane-byte-clock cycles, as ST scales its video timings (lcd.c:L279-L281).
fn scaled_dsi_cycles(pixels: u16) -> u16 {
    ((pixels as u32 * DSI_LANE_BYTE_CLK_KHZ) / LTDC_PIXEL_CLK_KHZ) as u16
}

/// DSI color mode.
///
/// The DSI wrapper LTDC interface supports different
/// color encodings for RGB565 and RGB666.
///
/// This is upstream's `DsiColor` verbatim (embassy-stm32 `main`,
/// `dsihost/mode.rs`, fetched 2026-12-23), so that when the BSP moves to the
/// release that carries it, this becomes a re-export. The discriminants are
/// the DSI color-coding values the host's `LCOLCR` and the wrapper's `COLMUX`
/// take ("See RM0339 Table 281" — the same table RM0386 carries as the color
/// coding table; on this chip the two registers are the same encoding, one
/// bit-shifted, as the audit of 2026-12-22 verified).
#[derive(Copy, Clone, Debug, PartialEq, Eq)]
#[cfg_attr(feature = "defmt", derive(defmt::Format))]
#[repr(u8)]
pub enum DsiColor {
    /// RGB565 Config 1
    ///
    /// D[0..5] = B[0..5]
    /// D[5..11] = G[0..6]
    /// D[11..16] = B[0..5]
    Rgb565Config1 = 0,
    /// RGB565 Config 2
    ///
    /// D[0..5] = B[0..5]
    /// D[8..14] = G[0..6]
    /// D[16..21] = B[0..5]
    Rgb565Config2 = 1,
    /// RGB565 Config 2
    ///
    /// D[1..6] = B[0..5]
    /// D[8..14] = G[0..6]
    /// D[17..22] = B[0..5]
    Rgb565Config3 = 2,
    /// RGB666 Config 1
    ///
    /// D[0..6] = B[0..6]
    /// D[6..12] = G[0..6]
    /// D[12..18] = B[0..6]
    Rgb666Config1 = 3,
    /// RGB666 Config 2
    ///
    /// D[0..6] = B[0..6]
    /// D[8..14] = G[0..6]
    /// D[16..22] = B[0..6]
    Rgb666Config2 = 4,
    /// RGB888
    ///
    /// D[0..9] = B[0..8]
    /// D[9..16] = G[0..8]
    /// D[16..24] = B[0..8]
    Rgb888 = 5,
}

impl DsiColor {
    /// The value the host's `LCOLCR.COLC` and the wrapper's `WCFGR.COLMUX` take.
    pub fn bits(self) -> u8 {
        self as u8
    }
}

pub(crate) fn configure_dsi_host(
    dsi: &mut dsihost::DsiHost<'_, peripherals::DSIHOST>,
) -> Result<(), DisplayInitError> {
    dsi.disable_wrapper_dsi();
    dsi.disable();

    DSIHOST.pctlr().modify(|w| {
        w.set_cke(false);
        w.set_den(false)
    });

    DSIHOST.wrpcr().modify(|w| w.set_pllen(false));
    DSIHOST.wrpcr().write(|w| w.set_regen(false));

    #[cfg(feature = "defmt")]
    defmt::info!("DSIHOST: enabling regulator");

    DSIHOST.wrpcr().write(|w| w.set_regen(true));
    for _ in 0..1000 {
        if DSIHOST.wisr().read().rrs() {
            #[cfg(feature = "defmt")]
            defmt::info!("DSIHOST Regulator ready");
            break;
        }
        block_for(Duration::from_millis(1));
    }
    if !DSIHOST.wisr().read().rrs() {
        return Err(DisplayInitError::DsiRegulatorTimeout);
    }

    // PLLNDIV 125, PLLIDF DSI_PLL_IN_DIV2 (2), PLLODF DSI_PLL_OUT_DIV1 (0): the `!REVA`
    // path (lcd.c:L215-L218), for 500 MHz on the line.
    DSIHOST.wrpcr().modify(|w| {
        w.set_pllen(true);
        w.set_ndiv(125);
        w.set_idf(2);
        w.set_odf(0);
    });

    for _ in 0..1000 {
        block_for(Duration::from_millis(1));
        if DSIHOST.wisr().read().pllls() {
            #[cfg(feature = "defmt")]
            defmt::info!("DSIHOST PLL locked");
            break;
        }
    }
    if !DSIHOST.wisr().read().pllls() {
        return Err(DisplayInitError::DsiPllTimeout);
    }

    // "DSI_VID_MODE_BURST; /* Mode Video burst ie : one LgP per line */" (lcd.c:L275).
    const MODE: u8 = 2;
    // "NumberOfChunks = 0" (lcd.c:L277).
    const NUMBER_OF_CHUNKS: u16 = 0;
    // "Enable sending commands in mode LP (Low Power)" (lcd.c:L288).
    const LP_COMMAND_ENABLE: bool = true;
    // "LPLargestPacketSize = 16", "LPVACTLargestPacketSize = 0" (lcd.c:L292, L296).
    const LP_LARGEST_PACKET_SIZE: u8 = 16;
    const LPVACT_LARGEST_PACKET_SIZE: u8 = 0;
    // "Allow sending LP commands during <period>": all six (lcd.c:L301-L306).
    const LPHORIZONTAL_FRONT_PORCH_ENABLE: bool = true;
    const LPHORIZONTAL_BACK_PORCH_ENABLE: bool = true;
    const LPVERTICAL_ACTIVE_ENABLE: bool = true;
    const LPVERTICAL_FRONT_PORCH_ENABLE: bool = true;
    const LPVERTICAL_BACK_PORCH_ENABLE: bool = true;
    const LPVERTICAL_SYNC_ACTIVE_ENABLE: bool = true;
    // Never set by ST's board file, so 0; embassy's example: "=> false according to debugger".
    const FRAME_BTAACKNOWLEDGE_ENABLE: bool = false;
    // "Configure DSI PHY HS2LP and LP2HS timings" (lcd.c:L311-L317): 35 and 35 on each lane.
    const CLOCK_LANE_HS2_LPTIME: u16 = 35;
    const CLOCK_LANE_LP2_HSTIME: u16 = 35;
    const DATA_LANE_HS2_LPTIME: u8 = 35;
    const DATA_LANE_LP2_HSTIME: u8 = 35;
    // "DataLaneMaxReadTime = 0" (lcd.c:L316). MRD_TIME is what a read may take, in lane byte
    // clock cycles. RM0386 §18.9.4: a read that does not fit "in a BLLP period" is
    // "dispatched on the last line of a frame", and then "the video transmission must be
    // stopped during this period". What the host does with no time at all for a read, the
    // manual does not say.
    const DATA_LANE_MAX_READ_TIME: u16 = 0;
    // "StopWaitTime = 10" (lcd.c:L317).
    const STOP_WAIT_TIME: u8 = 10;
    // ES0321 2.8.2 (STM32F469xx/479xx errata, Rev 14): "The DSI Host does not calculate the
    // value configured in LP2HS_TIME plus HS2LP_TIME but twice the value configured in HS2LP_TIME
    // instead." Workaround: "Configure HS2LP_TIME and LP2HS_TIME with the same value as the
    // maximum of either HS2LP_TIME and LP2HS_TIME." ST's HAL does it in
    // HAL_DSI_ConfigPhyTimer; embassy's example carries the same comment. Moot here in any case:
    // CLCR.ACR is 0 below, so the host does not turn the clock lane off between transmissions.
    const MAX_TIME: u16 = if CLOCK_LANE_HS2_LPTIME > CLOCK_LANE_LP2_HSTIME {
        CLOCK_LANE_HS2_LPTIME
    } else {
        CLOCK_LANE_LP2_HSTIME
    };

    DSIHOST.pctlr().write(|w| {
        w.set_cke(true);
        w.set_den(true);
    });

    DSIHOST.clcr().modify(|w| {
        w.set_dpcc(true);
        w.set_acr(false);
    });

    // DSI_TWO_DATA_LANES (lcd.c:L227): NL = 01, "Two data lanes (lanes 0 and 1)" (RM0386,
    // DSI_PCONFR).
    DSIHOST.pconfr().modify(|w| w.set_nl(1));
    DSIHOST.ccr().modify(|w| w.set_txeckdiv(TX_ESCAPE_CKDIV));
    // UIX4 = IntegerPart((1000 / f_PHY_MHz) * 4) = 8 at 500 MHz: ST's HAL derives it
    // (stm32f4xx_hal_dsi.c, DSI_PLLInit); the example confirms "8 is set in the BSP example
    // (confirmed with Debugger)".
    DSIHOST.wpcr0().modify(|w| w.set_uix4(8));
    DSIHOST.ier0().write_value(Ier0(0));
    DSIHOST.ier1().write_value(Ier1(0));
    DSIHOST.pcr().modify(|w| w.set_btae(true));

    DSIHOST.mcr().modify(|w| w.set_cmdm(false));
    DSIHOST.wcfgr().modify(|w| w.set_dsim(false));

    DSIHOST.vmcr().modify(|w| w.set_vmt(MODE));
    DSIHOST.vccr().modify(|w| w.set_numc(NUMBER_OF_CHUNKS));
    DSIHOST.lvcidr().modify(|w| w.set_vcid(0));

    DSIHOST.vmcr().modify(|w| w.set_lpce(LP_COMMAND_ENABLE));
    DSIHOST
        .lpmcr()
        .modify(|w| w.set_lpsize(LP_LARGEST_PACKET_SIZE));
    DSIHOST
        .lpmcr()
        .modify(|w| w.set_vlpsize(LPVACT_LARGEST_PACKET_SIZE));

    DSIHOST
        .vmcr()
        .modify(|w| w.set_lphfpe(LPHORIZONTAL_FRONT_PORCH_ENABLE));
    DSIHOST
        .vmcr()
        .modify(|w| w.set_lphbpe(LPHORIZONTAL_BACK_PORCH_ENABLE));
    DSIHOST
        .vmcr()
        .modify(|w| w.set_lpvae(LPVERTICAL_ACTIVE_ENABLE));
    DSIHOST
        .vmcr()
        .modify(|w| w.set_lpvfpe(LPVERTICAL_FRONT_PORCH_ENABLE));
    DSIHOST
        .vmcr()
        .modify(|w| w.set_lpvbpe(LPVERTICAL_BACK_PORCH_ENABLE));
    DSIHOST
        .vmcr()
        .modify(|w| w.set_lpvsae(LPVERTICAL_SYNC_ACTIVE_ENABLE));
    DSIHOST
        .vmcr()
        .modify(|w| w.set_fbtaae(FRAME_BTAACKNOWLEDGE_ENABLE));

    DSIHOST.cltcr().modify(|w| {
        w.set_hs2lp_time(MAX_TIME);
        w.set_lp2hs_time(MAX_TIME)
    });

    DSIHOST.dltcr().modify(|w| {
        w.set_hs2lp_time(DATA_LANE_HS2_LPTIME);
        w.set_lp2hs_time(DATA_LANE_LP2_HSTIME);
        w.set_mrd_time(DATA_LANE_MAX_READ_TIME);
    });

    DSIHOST.pconfr().modify(|w| w.set_sw_time(STOP_WAIT_TIME));
    Ok(())
}

/// The panel-dependent half of the host's video mode: the timing registers, the
/// null packet size, the color coding, and the sync and data-enable polarities. Run once with the host still
/// disabled (the bring-up above leaves it that way), and run again — with the
/// host stopped — when the panel that was provisionally configured for turns
/// out not to be the one on the board.
///
/// The timing comes as the [`DsiPanel`](crate::DsiPanel) trait's consts, in the
/// `LtdcConfiguration` its `ltdc_config()` builds — the same numbers the LTDC
/// side takes, from the one place the panel states them.
pub(crate) fn configure_dsi_video_timing(
    config: &LtdcConfiguration,
    color: DsiColor,
    null_packet_size: u16,
    polarities: DsiPolarities,
) {
    // ST sets VSYNC, HSYNC and data enable active high (lcd.c:L272-L274), which
    // in the DSI host's LPCR is polarity false (embassy's example:
    // "DSI_VSYNC_ACTIVE_HIGH == 0") — the `DsiPanel` impls' polarity constants,
    // mapped as upstream's `set_mode` maps them.
    DSIHOST.lpcr().modify(|w| {
        w.set_dep(polarities.dep);
        w.set_hsp(polarities.hsp);
        w.set_vsp(polarities.vsp);
    });

    // "NullPacketSize = 0xFFF", "NumberOfChunks = 0" (lcd.c:L276-L277): the null
    // packet pads the remaining line time in burst mode. Both panels of this
    // board take 0xFFF — ST's one handle config — which is why the `DsiPanel`
    // impls agree on it.
    DSIHOST.vpcr().modify(|w| w.set_vpsize(config.active_width));
    DSIHOST.vnpcr().modify(|w| w.set_npsize(null_packet_size));

    DSIHOST.lcolcr().modify(|w| w.set_colc(color.bits()));
    DSIHOST.wcfgr().modify(|w| w.set_colmux(color.bits()));

    DSIHOST
        .vhsacr()
        .modify(|w| w.set_hsa(scaled_dsi_cycles(config.h_sync)));
    DSIHOST
        .vhbpcr()
        .modify(|w| w.set_hbp(scaled_dsi_cycles(config.h_back_porch)));
    DSIHOST.vlcr().modify(|w| {
        // "HLINE total (number of byte clock cycles + 1)":
        // hsync + hbp + active + hfp, the whole of a horizontal line (the
        // `DsiPanel` trait's `HLINE_TOTAL`, upstream's own sum).
        w.set_hline(scaled_dsi_cycles(
            config.active_width + config.h_sync + config.h_back_porch + config.h_front_porch,
        ))
    });
    DSIHOST.vvsacr().modify(|w| w.set_vsa(config.v_sync));
    DSIHOST.vvbpcr().modify(|w| w.set_vbp(config.v_back_porch));
    DSIHOST.vvfpcr().modify(|w| w.set_vfp(config.v_front_porch));
    DSIHOST.vvacr().modify(|w| w.set_va(config.active_height));
}

/// The board's DSI host as a panel driver sees it: `DsiHostCtrlIo`, as
/// `embedded_display_controller` names it, over this chip's `DsiHost`.
///
/// With [`DisplayCtrl::dsi`](crate::DisplayCtrl::dsi) this is how a program drives
/// the panel through a driver crate's own calls, beside what this package sets up:
/// the `nt35510` crate's STM32F469I-DISCO sample does exactly that.
pub struct DsiHostAdapter<'a, 'd> {
    dsi: &'a mut dsihost::DsiHost<'d, peripherals::DSIHOST>,
}

impl<'a, 'd> DsiHostAdapter<'a, 'd> {
    /// Wraps the DSI host that `DisplayCtrl::dsi` hands out.
    pub fn new(dsi: &'a mut dsihost::DsiHost<'d, peripherals::DSIHOST>) -> Self {
        Self { dsi }
    }

    fn wait_command_fifo_empty(&self) -> Result<(), dsihost::Error> {
        for _ in 0..1000 {
            if DSIHOST.gpsr().read().cmdfe() {
                return Ok(());
            }
            block_for(Duration::from_millis(1));
        }
        Err(dsihost::Error::FifoTimeout)
    }

    fn raw_ghcr_write(&self, dt: u8, wclsb: u8, wcmsb: u8) {
        DSIHOST.ghcr().write(|w| {
            w.set_dt(dt);
            w.set_vcid(0);
            w.set_wclsb(wclsb);
            w.set_wcmsb(wcmsb);
        });
    }

    /// Puts the panel back in step with the video stream, for after a read.
    ///
    /// A DCS read is a bus turn-around, and in video mode the turn happens in the middle
    /// of a stream. Now and then the panel comes out of it reading the stream a byte or
    /// two off: every line after that is displaced and its colours rotated, and a software
    /// reset of the panel does not undo it. Stopping and starting the host does: the panel
    /// takes the stream again from its first packet. Seen with a camera on the panel on
    /// 2026-12-21 — three of four bursts of five reads did it, a single read did not
    /// three times out of three, and no picture that came up true moved while nothing
    /// read. ST's board file never reads in video mode at all: it reads the panel's ID
    /// before the stream starts and hardware-resets the panel after. This package reads
    /// in video mode (its panel detection), and so may a program, so every read ends
    /// here. The panel blanks for a frame or two.
    fn resync_after_read(&mut self) {
        self.dsi.disable();
        // Longer than a frame at 60 Hz, so the panel sees the stream stop before it starts.
        block_for(Duration::from_millis(20));
        self.dsi.enable();
    }

    fn raw_dcs_short_read(&mut self, arg: u8, buf: &mut [u8]) -> Result<(), dsihost::Error> {
        if buf.len() > u16::MAX as usize {
            return Err(dsihost::Error::InvalidReadSize);
        }

        self.wait_command_fifo_empty()?;

        if buf.len() > 2 {
            self.raw_ghcr_write(
                0x37,
                (buf.len() & 0xff) as u8,
                ((buf.len() >> 8) & 0xff) as u8,
            );
            self.wait_command_fifo_empty()?;
        }

        self.raw_ghcr_write(0x06, arg, 0);

        let mut idx = 0usize;
        let mut bytes_left = buf.len();
        // Whether the host has taken the read onto the bus yet. RM0386 §18.15.25, GPSR:
        // "Bit 6 RCB: Read command busy — This bit is set when a read command is issued
        // and cleared when the entire response is stored in the FIFO: 0: No read command
        // on going, 1: Read command on going." The host issues the read at the next
        // low-speed period, not when software queues it; until then RCB is 0 and the FIFO
        // is empty — the state a bare "RCB clear and FIFO empty" exits on, before the
        // panel could answer. On 2026-12-23 that made every DCS read on the board
        // unreadable (examples/panel_regs.rs: PANELREG 0A…DC all of them), a regression
        // of 2026-12-22 that the battery could not see: it forces the panel, and the
        // Auto-detect's failed probes fall back silently. Only once RCB has been seen
        // set does its clearing mean the response has ended.
        let mut read_on_going = false;
        for _ in 0..1000 {
            if bytes_left > 0 {
                let gpsr = DSIHOST.gpsr().read();
                if gpsr.rcb() {
                    read_on_going = true;
                }
                if !gpsr.prdfe() {
                    let gpdr = DSIHOST.gpdr().read();
                    for b in [gpdr.data1(), gpdr.data2(), gpdr.data3(), gpdr.data4()]
                        .iter()
                        .take(bytes_left.min(4))
                    {
                        buf[idx] = *b;
                        bytes_left -= 1;
                        idx += 1;
                    }
                }
                if read_on_going && !gpsr.rcb() && gpsr.prdfe() {
                    // The response was issued and has ended: a short one errors here
                    // in a frame's time rather than spinning the second below.
                    break;
                }
                block_for(Duration::from_millis(1));
            } else {
                break;
            }
        }

        if bytes_left > 0 {
            return Err(dsihost::Error::ReadError);
        }
        Ok(())
    }
}

impl DsiHostCtrlIo for DsiHostAdapter<'_, '_> {
    type Error = dsihost::Error;

    fn write(&mut self, cmd: DsiWriteCommand) -> Result<(), Self::Error> {
        match cmd {
            DsiWriteCommand::DcsShortP0 { arg } => self.dsi.write_cmd(0, arg, &[]),
            DsiWriteCommand::DcsShortP1 { arg, data } => self.dsi.write_cmd(0, arg, &[data]),
            DsiWriteCommand::DcsLongWrite { arg, data } => self.dsi.write_cmd(0, arg, data),
            DsiWriteCommand::SetMaximumReturnPacketSize(_) => Ok(()),
            DsiWriteCommand::GenericShortP0
            | DsiWriteCommand::GenericShortP1
            | DsiWriteCommand::GenericShortP2
            | DsiWriteCommand::GenericLongWrite { .. } => Ok(()),
        }
    }

    fn read(&mut self, cmd: DsiReadCommand, buf: &mut [u8]) -> Result<(), Self::Error> {
        match cmd {
            DsiReadCommand::DcsShort { arg } => {
                #[cfg(feature = "defmt")]
                defmt::info!("DsiHostAdapter::read DcsShort arg=0x{:02x}", arg);
                let result = self.raw_dcs_short_read(arg, buf);
                #[cfg(feature = "defmt")]
                if let Err(e) = &result {
                    defmt::warn!("DsiHostAdapter::read err={:#?}", defmt::Debug2Format(&e));
                }
                // Whether or not it answered: the read was a bus turn-around in the
                // middle of the video stream, and that leaves the panel misaligned.
                self.resync_after_read();
                result
            }
            DsiReadCommand::GenericShortP0
            | DsiReadCommand::GenericShortP1 { .. }
            | DsiReadCommand::GenericShortP2 { .. } => Ok(()),
        }
    }
}
