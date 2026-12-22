//! LTDC timing and layer configuration helpers.

use embassy_stm32::ltdc::Ltdc;
use embassy_stm32::peripherals;
use stm32_metapac::LTDC;

use crate::display::{DisplayFormat, DisplayOrientation, FB_HEIGHT, FB_WIDTH};

// ST's timing for the NT35510 panel of the disco board (the nt35510 crate calls it the
// Frida 3K138), verbatim: NT35510_480X800_HSYNC 2, HBP 34, HFP 34, VSYNC 120, VBP 150,
// VFP 150 (stm32-nt35510, nt35510.h L145-L151; used by the disco board file,
// stm32469i_discovery_lcd.c L254-L259 at ec051de). Landscape is the same numbers with H and
// V swapped (nt35510.h L157-L162). Linux's panel-novatek-nt35510 has the same horizontal
// values for its video-mode panel, and smaller vertical ones. The nt35510 crate carries
// these numbers as `PanelTiming::PORTRAIT_DSI`. A frame is 550 px x 1220 lines: at the
// 27.429 MHz pixel clock, 27,429,000 / 671,000 = 40.9 Hz.
//
// Not `nt35510::PanelTiming::STANDARD_PORTRAIT` (V_SYNC 1, V_BP 15, V_FP 16), which the
// sync BSP uses: in DSI video mode that timing crops the top rows — "LTDC starts emitting
// active pixels before the panel's vertical active window opens" (the crate's own account).
// The pixel clock is no difference between them: ST's and the sync BSP's both are 27.429
// MHz; 54.857 MHz is PLLSAI's output before its division by 2.
pub(crate) const H_SYNC: u16 = 2;
pub(crate) const H_BACK_PORCH: u16 = 34;
pub(crate) const H_FRONT_PORCH: u16 = 34;
pub(crate) const V_SYNC: u16 = 120;
pub(crate) const V_BACK_PORCH: u16 = 150;
pub(crate) const V_FRONT_PORCH: u16 = 150;

pub(crate) const H_SYNC_LANDSCAPE: u16 = 120;
pub(crate) const H_BACK_PORCH_LANDSCAPE: u16 = 150;
pub(crate) const H_FRONT_PORCH_LANDSCAPE: u16 = 150;
pub(crate) const V_SYNC_LANDSCAPE: u16 = 2;
pub(crate) const V_BACK_PORCH_LANDSCAPE: u16 = 34;
pub(crate) const V_FRONT_PORCH_LANDSCAPE: u16 = 34;

pub(crate) fn configure_ltdc(
    ltdc: &mut Ltdc<'_, peripherals::LTDC>,
    orientation: DisplayOrientation,
) {
    use stm32_metapac::ltdc::vals::{Depol, Hspol, Pcpol, Vspol};

    let (
        h_sync,
        h_back_porch,
        h_front_porch,
        v_sync,
        v_back_porch,
        v_front_porch,
        fb_width,
        fb_height,
    ) = match orientation {
        DisplayOrientation::Portrait => (
            H_SYNC,
            H_BACK_PORCH,
            H_FRONT_PORCH,
            V_SYNC,
            V_BACK_PORCH,
            V_FRONT_PORCH,
            FB_WIDTH,
            FB_HEIGHT,
        ),
        DisplayOrientation::Landscape => (
            H_SYNC_LANDSCAPE,
            H_BACK_PORCH_LANDSCAPE,
            H_FRONT_PORCH_LANDSCAPE,
            V_SYNC_LANDSCAPE,
            V_BACK_PORCH_LANDSCAPE,
            V_FRONT_PORCH_LANDSCAPE,
            FB_HEIGHT,
            FB_WIDTH,
        ),
    };

    ltdc.disable();
    LTDC.gcr().modify(|w| {
        w.set_hspol(Hspol::ACTIVE_HIGH);
        w.set_vspol(Vspol::ACTIVE_HIGH);
        w.set_depol(Depol::ACTIVE_LOW);
        w.set_pcpol(Pcpol::RISING_EDGE);
    });
    LTDC.sscr().modify(|w| {
        w.set_hsw(h_sync - 1);
        w.set_vsh(v_sync - 1);
    });
    LTDC.bpcr().modify(|w| {
        w.set_ahbp(h_sync + h_back_porch - 1);
        w.set_avbp(v_sync + v_back_porch - 1);
    });
    LTDC.awcr().modify(|w| {
        w.set_aah(v_sync + v_back_porch + fb_height - 1);
        w.set_aaw(fb_width + h_sync + h_back_porch - 1);
    });
    LTDC.twcr().modify(|w| {
        w.set_totalh(v_sync + v_back_porch + fb_height + v_front_porch - 1);
        w.set_totalw(fb_width + h_sync + h_back_porch + h_front_porch - 1);
    });
    LTDC.bccr().modify(|w| {
        w.set_bcred(0);
        w.set_bcgreen(0);
        w.set_bcblue(0);
    });
    LTDC.ier().modify(|w| {
        w.set_terrie(true);
        w.set_fuie(true);
    });
    ltdc.enable();
}

pub(crate) fn configure_ltdc_layer<F: DisplayFormat>(
    _ltdc: &mut Ltdc<'_, peripherals::LTDC>,
    fb_addr: u32,
    orientation: DisplayOrientation,
) {
    use stm32_metapac::ltdc::vals::{Bf1, Bf2, Imr, Pf};

    let window_x1 = orientation.width();
    let window_y1 = orientation.height();
    const ALPHA: u8 = 255;
    const ALPHA0: u8 = 0;
    let pixel_format = match F::ltdc_pf() {
        0 => Pf::ARGB8888,
        1 => Pf::RGB888,
        2 => Pf::RGB565,
        3 => Pf::ARGB1555,
        4 => Pf::ARGB4444,
        _ => Pf::ARGB8888,
    };
    let pixel_size = F::bpp() as u16;

    LTDC.layer(0).whpcr().write(|w| {
        w.set_whstpos(LTDC.bpcr().read().ahbp() + 1);
        w.set_whsppos(LTDC.bpcr().read().ahbp() + window_x1);
    });
    LTDC.layer(0).wvpcr().write(|w| {
        w.set_wvstpos(LTDC.bpcr().read().avbp() + 1);
        w.set_wvsppos(LTDC.bpcr().read().avbp() + window_y1);
    });
    LTDC.layer(0).pfcr().write(|w| w.set_pf(pixel_format));
    LTDC.layer(0).dccr().modify(|w| {
        w.set_dcblue(0);
        w.set_dcgreen(0);
        w.set_dcred(0);
        w.set_dcalpha(ALPHA0);
    });
    LTDC.layer(0).cacr().write(|w| w.set_consta(ALPHA));
    LTDC.layer(0).bfcr().write(|w| {
        w.set_bf1(Bf1::CONSTANT);
        w.set_bf2(Bf2::CONSTANT);
    });
    LTDC.layer(0).cfbar().write(|w| w.set_cfbadd(fb_addr));
    LTDC.layer(0).cfblr().write(|w| {
        w.set_cfbp(window_x1 * pixel_size);
        w.set_cfbll((window_x1 * pixel_size) + 3);
    });
    LTDC.layer(0).cfblnr().write(|w| w.set_cfblnbr(window_y1));
    LTDC.layer(0).cr().modify(|w| w.set_len(true));
    LTDC.srcr().modify(|w| w.set_imr(Imr::RELOAD));
}
