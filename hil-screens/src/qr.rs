//! Blitting a QR code's modules onto the panel: whole pixels a module, no anti-aliasing,
//! the quiet zone white. The BSP encodes nothing — a QR encoder belongs where the payload
//! is known, and on the host it is `tools/panel-cam/qr-matrices.py`, whose output the
//! examples blit. What is tested here is the blit: a module lands where it is drawn, a
//! row's neighbouring dark modules are one rectangle, and nothing lands outside the code.

use embedded_graphics::{
    draw_target::DrawTarget,
    pixelcolor::Rgb888,
    prelude::*,
    primitives::{PrimitiveStyle, Rectangle},
    Drawable,
};

/// One code: its name, its side in modules, and its rows of module bits.
pub struct Code {
    /// Its name, as the host knows it.
    pub name: &'static str,
    /// Its side in modules, quiet zone not counted.
    pub modules: usize,
    /// Its rows of module bits: `modules` rows of `modules / 8` rounded up bytes, most
    /// significant bit first, dark is 1.
    pub rows: &'static [u8],
}

impl Code {
    fn dark(&self, x: usize, y: usize) -> bool {
        self.rows[y * self.modules.div_ceil(8) + x / 8] & (1 << (7 - x % 8)) != 0
    }
}

/// Draws `code` with `px` pixels a module and a four-module quiet zone, centred on a
/// 480x800 panel; returns the side of the whole square in pixels and where it starts.
/// A row's neighbouring dark modules are one rectangle: a v20 code is some 1,400 of them,
/// not 4,700.
pub fn draw<D: DrawTarget<Color = Rgb888>>(fb: &mut D, code: &Code, px: usize) -> Drawn {
    let side = (code.modules + 8) * px;
    // A code wider than the panel starts at its edge and is clipped by the target; nothing underflows.
    let x0 = ((crate::WIDTH as usize).saturating_sub(side) / 2) as i32;
    let y0 = ((crate::HEIGHT as usize).saturating_sub(side) / 2) as i32;
    Rectangle::new(Point::new(x0, y0), Size::new(side as u32, side as u32))
        .into_styled(PrimitiveStyle::with_fill(Rgb888::WHITE))
        .draw(fb)
        .ok();
    let black = PrimitiveStyle::with_fill(Rgb888::BLACK);
    for y in 0..code.modules {
        let mut x = 0;
        while x < code.modules {
            if code.dark(x, y) {
                let start = x;
                while x < code.modules && code.dark(x, y) {
                    x += 1;
                }
                Rectangle::new(
                    Point::new(x0 + ((start + 4) * px) as i32, y0 + ((y + 4) * px) as i32),
                    Size::new(((x - start) * px) as u32, px as u32),
                )
                .into_styled(black)
                .draw(fb)
                .ok();
            } else {
                x += 1;
            }
        }
    }
    Drawn { side, x0, y0 }
}

/// Where [`draw`] put the code: its side in pixels, quiet zone included, and its corner.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Drawn {
    /// The side of the whole square, the quiet zone included, in pixels.
    pub side: usize,
    /// The square's left column on the panel.
    pub x0: i32,
    /// The square's top row on the panel.
    pub y0: i32,
}

#[cfg(test)]
mod tests {
    use super::*;

    #[cfg(feature = "std")]
    fn sink() -> std::boxed::Box<crate::sink::PanelSink> {
        std::boxed::Box::new(crate::sink::PanelSink::new())
    }

    /// A 5x5 code: the top row dark, the middle column dark below it.
    const TINY: Code = Code {
        name: "tiny",
        modules: 5,
        rows: &[0xF8, 0x20, 0x20, 0x20, 0x20],
    };

    #[test]
    #[cfg(feature = "std")]
    fn a_code_is_centred_with_its_quiet_zone() {
        let mut panel = sink();
        let drawn = draw(&mut *panel, &TINY, 6);
        assert_eq!(drawn.side, 13 * 6);
        assert_eq!(drawn.x0, (480 - 78) / 2);
        assert_eq!(drawn.y0, (800 - 78) / 2);
        let (x, y) = (drawn.x0, drawn.y0);
        let at = |mx: i32, my: i32| panel.get(x + (4 + mx) * 6 + 2, y + (4 + my) * 6 + 2);
        // the quiet zone's corner is white; the top row is dark; the module under its corner is white
        assert_eq!(panel.get(x, y), Some(Rgb888::WHITE));
        assert_eq!(at(0, 0), Some(Rgb888::BLACK));
        assert_eq!(at(1, 0), Some(Rgb888::BLACK));
        assert_eq!(at(4, 0), Some(Rgb888::BLACK));
        assert_eq!(at(0, 1), Some(Rgb888::WHITE));
        // the middle column runs down from the second row, and the module beside it is white
        assert_eq!(at(2, 2), Some(Rgb888::BLACK));
        assert_eq!(at(3, 2), Some(Rgb888::WHITE));
        assert_eq!(at(2, 4), Some(Rgb888::BLACK));
        // the quiet zone ends the square
        assert_eq!(
            panel.get(x + drawn.side as i32 - 1, y + drawn.side as i32 - 1),
            Some(Rgb888::WHITE)
        );
    }

    #[test]
    fn a_module_is_read_from_its_row_and_bit() {
        assert!(TINY.dark(0, 0) && TINY.dark(4, 0) && TINY.dark(2, 1) && TINY.dark(2, 4));
        assert!(!TINY.dark(0, 1) && !TINY.dark(3, 2) && !TINY.dark(4, 4));
    }

    #[test]
    #[cfg(feature = "std")]
    fn the_biggest_code_at_four_pixels_fills_the_width() {
        // 112 modules with the quiet zone is 120 x 4 = 480 px: the panel's width exactly.
        let code = Code {
            name: "wide",
            modules: 112,
            rows: &[0; 14 * 112],
        };
        let mut panel = sink();
        let drawn = draw(&mut *panel, &code, 4);
        assert_eq!(drawn.side, 480);
        assert_eq!(drawn.x0, 0);
    }

    /// A target that clips, as a framebuffer does: the sink fails on a pixel outside the panel.
    #[cfg(feature = "std")]
    #[derive(Default)]
    struct Clipping(std::vec::Vec<Rgb888>);

    #[cfg(feature = "std")]
    impl DrawTarget for Clipping {
        type Color = Rgb888;
        type Error = core::convert::Infallible;
        fn draw_iter<I>(&mut self, pixels: I) -> Result<(), Self::Error>
        where
            I: IntoIterator<Item = embedded_graphics::Pixel<Self::Color>>,
        {
            self.0
                .resize((crate::WIDTH * crate::HEIGHT) as usize, Rgb888::BLACK);
            for embedded_graphics::Pixel(p, c) in pixels {
                if p.x >= 0 && p.y >= 0 && p.x < crate::WIDTH && p.y < crate::HEIGHT {
                    self.0[(p.y * crate::WIDTH + p.x) as usize] = c;
                }
            }
            Ok(())
        }
    }

    #[cfg(feature = "std")]
    impl OriginDimensions for Clipping {
        fn size(&self) -> Size {
            Size::new(crate::WIDTH as u32, crate::HEIGHT as u32)
        }
    }

    #[test]
    #[cfg(feature = "std")]
    fn a_code_too_wide_for_the_panel_starts_at_its_edge_and_is_clipped() {
        // v40 at 4 px is 740 px wide: it cannot be shown whole, nothing underflows, and the
        // target clips it: the panel's left column is drawn, the row the code starts on.
        let code = Code {
            name: "v40",
            modules: 177,
            rows: &[0; 23 * 177],
        };
        let mut target = Clipping::default();
        let drawn = draw(&mut target, &code, 4);
        assert_eq!(drawn.side, 740);
        assert_eq!((drawn.x0, drawn.y0), (0, 30));
        assert_eq!(target.0[30 * 480], Rgb888::WHITE);
    }
}
