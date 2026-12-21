//! Measuring cards for the panel: each one a reference the host can also render, to be
//! compared with a photograph of the panel showing it.
//!
//! There is no physical reference at this bench — no ruler, no colour patches — so the
//! references are drawn: a photograph of a card is compared with the host's own render
//! of the same pixels (`cargo run -p hil-screens --features std --example render`
//! writes each as a PPM). The camera is not calibrated, so every measure is relative:
//! order, ratio, position — never an absolute luminance or colour.
//!
//! | Card | What it measures |
//! |---|---|
//! | `white`, `black` | the panel's ends: uniformity (corner-to-centre ratio of the camera's reading) |
//! | `grey16` | 16 rows of grey, 0 to 255: monotonic? which steps the camera tells apart |
//! | `ramps` | red, green and blue each in 16 steps: does one channel move the others |
//! | `rulerx`, `rulery` | a tick every 20 px, a long one with its number every 100: where each lands in a photograph |
//! | `gratings` | line gratings at 2, 4, 8, 16 px, across and down: modulation per pitch |
//! | `edges` | a one-pixel line on each of the four edges, and one 10 px in: the outermost pixels shown |
//! | `checker8` | an 8-px checkerboard: every pixel's neighbours differ |
//! | `bars`, `text` | the suite's colour bars and text card |
//! | `corner` | one mark in one corner: tells a photograph upright from upside down |

use embedded_graphics::{
    draw_target::DrawTarget,
    pixelcolor::Rgb888,
    prelude::{Point, Primitive, Size},
    primitives::{Line, PrimitiveStyle, Rectangle},
    Drawable,
};
use u8g2_fonts::{types::VerticalPosition, FontRenderer};

use crate::colors;
use crate::suite::{self, Pattern};

const ROW: FontRenderer = FontRenderer::new::<u8g2_fonts::fonts::u8g2_font_7x13_mf>();

/// The cards, by the names the firmware says over RTT and the host's renders carry.
pub const CARDS: [&str; 15] = [
    "white", "black", "grey16", "ramps", "rulerx", "rulery", "gratings", "edges", "checker8",
    "bars", "text", "red", "green", "blue", "corner",
];

/// A mark in one corner only, so a photograph can be told upright from upside down
/// before anything is measured: a filled square, top-left.
pub fn corner_mark<D: DrawTarget<Color = Rgb888>>(fb: &mut D) {
    Rectangle::new(Point::new(40, 40), Size::new(60, 60))
        .into_styled(PrimitiveStyle::with_fill(colors::WARN))
        .draw(fb)
        .ok();
}

/// Draws the card `name`; `false` if there is no such card.
pub fn draw<D: DrawTarget<Color = Rgb888>>(fb: &mut D, name: &str) -> bool {
    let full = Rectangle::new(
        Point::new(0, 0),
        Size::new(crate::WIDTH as u32, crate::HEIGHT as u32),
    );
    match name {
        "white" => {
            fb.clear(colors::WHITE).ok();
        }
        "black" => {
            fb.clear(colors::BLACK).ok();
        }
        "red" => {
            fb.clear(colors::RED).ok();
        }
        "green" => {
            fb.clear(colors::GREEN).ok();
        }
        "blue" => {
            fb.clear(colors::BLUE).ok();
        }
        "corner" => {
            fb.clear(colors::BG).ok();
            corner_mark(fb);
        }
        "grey16" => {
            for i in 0..16u8 {
                let v = i * 17;
                Rectangle::new(Point::new(0, i as i32 * 50), Size::new(480, 50))
                    .into_styled(PrimitiveStyle::with_fill(Rgb888::new(v, v, v)))
                    .draw(fb)
                    .ok();
            }
        }
        "ramps" => {
            for (panel, shift) in [(0i32, 16u32), (1, 8), (2, 0)] {
                for i in 0..16u8 {
                    let v = i * 17;
                    let c = (v as u32) << shift;
                    Rectangle::new(
                        Point::new(i as i32 * 30, panel * 267),
                        Size::new(30, if panel == 2 { 266 } else { 267 }),
                    )
                    .into_styled(PrimitiveStyle::with_fill(Rgb888::new(
                        (c >> 16) as u8,
                        (c >> 8) as u8,
                        c as u8,
                    )))
                    .draw(fb)
                    .ok();
                }
            }
        }
        "rulerx" => {
            fb.clear(colors::BLACK).ok();
            for (x, long) in (0..480).step_by(20).map(|x| (x, x % 100 == 0)) {
                let h = if long { 60 } else { 24 };
                for (y0, label_y) in [(0, 64), (800 - h, 800 - 64 - 14)] {
                    Rectangle::new(Point::new(x, y0), Size::new(2, h as u32))
                        .into_styled(PrimitiveStyle::with_fill(colors::WHITE))
                        .draw(fb)
                        .ok();
                    if long {
                        ROW.render(
                            format_args!("{}", x),
                            Point::new(x + 4, label_y),
                            VerticalPosition::Top,
                            u8g2_fonts::types::FontColor::Transparent(colors::WARN),
                            fb,
                        )
                        .ok();
                    }
                }
            }
        }
        "rulery" => {
            fb.clear(colors::BLACK).ok();
            for (y, long) in (0..800).step_by(20).map(|y| (y, y % 100 == 0)) {
                let w = if long { 60 } else { 24 };
                for (x0, label_x) in [(0, 64), (480 - w, 480 - 64 - 28)] {
                    Rectangle::new(Point::new(x0, y), Size::new(w as u32, 2))
                        .into_styled(PrimitiveStyle::with_fill(colors::WHITE))
                        .draw(fb)
                        .ok();
                    if long {
                        ROW.render(
                            format_args!("{}", y),
                            Point::new(label_x, y + 4),
                            VerticalPosition::Top,
                            u8g2_fonts::types::FontColor::Transparent(colors::WARN),
                            fb,
                        )
                        .ok();
                    }
                }
            }
        }
        "gratings" => {
            fb.clear(colors::BLACK).ok();
            // Left column: lines across (varying x); right: lines down (varying y).
            // Two pitches per row of tiles would not fit: a pitch a side, four pitches down the card.
            for (row, pitch) in [2usize, 4, 8, 16].into_iter().enumerate() {
                let y0 = row as i32 * 200;
                for x in (0..240).step_by(pitch) {
                    Line::new(Point::new(x, y0), Point::new(x, y0 + 199))
                        .into_styled(PrimitiveStyle::with_stroke(colors::WHITE, 1))
                        .draw(fb)
                        .ok();
                }
                for y in (0..200).step_by(pitch) {
                    Line::new(Point::new(240, y0 + y), Point::new(479, y0 + y))
                        .into_styled(PrimitiveStyle::with_stroke(colors::WHITE, 1))
                        .draw(fb)
                        .ok();
                }
            }
        }
        "edges" => {
            fb.clear(colors::BLACK).ok();
            for inset in [0i32, 10] {
                let r = Rectangle::with_corners(
                    Point::new(inset, inset),
                    Point::new(479 - inset, 799 - inset),
                );
                r.into_styled(PrimitiveStyle::with_stroke(colors::WHITE, 1))
                    .draw(fb)
                    .ok();
            }
        }
        "checker8" => {
            fb.clear(colors::BLACK).ok();
            for y in (0..800).step_by(8) {
                for x in (0..480).step_by(8) {
                    if ((x + y) / 8) % 2 == 0 {
                        Rectangle::new(Point::new(x, y), Size::new(8, 8))
                            .into_styled(PrimitiveStyle::with_fill(colors::WHITE))
                            .draw(fb)
                            .ok();
                    }
                }
            }
        }
        "bars" => suite::pattern(fb, Pattern::ColourBars),
        "text" => suite::pattern(fb, Pattern::TextAndBorders),
        _ => return false,
    }
    let _ = full;
    true
}

#[cfg(test)]
mod tests {
    use super::*;

    #[cfg(feature = "std")]
    use std::boxed::Box;
    fn sink() -> Box<crate::sink::PanelSink> {
        Box::new(crate::sink::PanelSink::new())
    }

    #[test]
    #[cfg(feature = "std")]
    fn every_card_fits_the_panel() {
        for name in CARDS {
            let mut panel = sink();
            assert!(draw(&mut *panel, name), "{}", name);
        }
    }

    #[test]
    #[cfg(feature = "std")]
    fn an_unknown_card_is_refused() {
        let mut panel = sink();
        assert!(!draw(&mut *panel, "no-such-card"));
    }

    #[test]
    #[cfg(feature = "std")]
    fn the_ramps_are_pure() {
        // The red ramp's last band is full red and nothing else.
        let mut panel = sink();
        draw(&mut *panel, "ramps");
        assert_eq!(panel.get(465, 200), Some(colors::RED));
        assert_eq!(panel.get(465, 467), Some(colors::GREEN));
        assert_eq!(panel.get(465, 734), Some(colors::BLUE));
    }
}
