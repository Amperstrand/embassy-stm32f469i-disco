//! Defects, drawn on purpose: what a camera on the panel has to see, and what it may not.
//!
//! The camera bench's sensitivity test (`examples/defect_cards`, judged by
//! `tools/panel-cam/opticalhil.py defects`): one known-good card — the calibration card
//! with a line of text under it — and the defects a firmware or a panel can put into it,
//! each drawn through the same card. A defect here is a change of where or of what each
//! pixel lands as: a [`Kind`], applied by [`Warped`] to what is drawn through it. Nothing
//! in this module knows a panel: the firmware draws into its framebuffer, the host into a
//! [`PanelSink`](crate::sink::PanelSink), and both get the same pixels.
//!
//! Three of the defects are not a change of pixels and are the example's to make: a
//! stale screen is a frame that never came (the panel keeps the last one), a torn one is
//! drawn while the panel scans, and a wrong QR code is [`QR_CORRUPT`].

use embedded_graphics::{
    draw_target::DrawTarget,
    geometry::{OriginDimensions, Size},
    pixelcolor::Rgb888,
    prelude::*,
    primitives::{PrimitiveStyle, Rectangle},
    Drawable,
};

use crate::{calib, colors};

/// The defects, each as it is named over RTT and on a photograph.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Kind {
    /// The card as drawn: what every other kind is held against.
    Good,
    /// The whole card `n` pixels to the right; the strip left at the edge is the card's background.
    Shift(u32),
    /// One line of blue, one pixel high, across the top row of the panel.
    BlueLineTop,
    /// One row and one column of the panel that never light, in the middle of each axis.
    MissingRowCol,
    /// The headline's lower third, and nothing else: text whose glyphs are cut off.
    ClippedText,
    /// Foreground and background exchanged: the card light where it was dark, its white —
    /// the text, the markers' quiet zones — dark. Black and the greys stay.
    ColoursSwapped,
    /// The card as in a mirror.
    Mirror,
    /// The card turned by half a circle.
    Rot180,
    /// The card squeezed into the left half, twice too narrow, keeping its even columns.
    Aspect,
    /// Nothing: the panel black.
    Blank,
}

/// The order the example shows them in: the card, then a defect, then the card again.
pub const SEQUENCE: [(&str, Kind); 12] = [
    ("good", Kind::Good),
    ("shift1", Kind::Shift(1)),
    ("shift2", Kind::Shift(2)),
    ("shift5", Kind::Shift(5)),
    ("blueline", Kind::BlueLineTop),
    ("missingrc", Kind::MissingRowCol),
    ("cliptext", Kind::ClippedText),
    ("colours", Kind::ColoursSwapped),
    ("mirror", Kind::Mirror),
    ("rot180", Kind::Rot180),
    ("aspect", Kind::Aspect),
    ("blank", Kind::Blank),
];

/// Seconds each card is held: as the measuring cards are (`examples/common/bench.rs`).
pub const HOLD_SECS: u64 = 12;

/// Where the headline goes, on the landscape card: its centre.
pub const HEADLINE_AT: Point = Point::new(400, 430);
/// The headline as drawn.
pub const HEADLINE: &str = "OPTICAL HIL DEFECT CARD";
/// The line of text under the headline: its top-left corner, and what it says. It fits
/// between the two markers of the band: with the ten digits it did not.
pub const TEXT_AT: Point = Point::new(168, 448);
/// The line of text as drawn.
pub const TEXT: &str = "The quick brown fox 0123456789";
/// What [`Kind::ClippedText`] takes away: this band of the card's text. The headline
/// (414 to 438 on the card) loses its lower third; the line under it stays whole.
pub const CLIPPED_BAND: (i32, i32, i32, i32) = (150, 430, 650, 440);

/// The background once exchanged with the foreground, and the text then.
const LIGHT: Rgb888 = Rgb888::new(0xD8, 0xD8, 0xD8);
const DARK: Rgb888 = Rgb888::new(0x18, 0x18, 0x18);
const DIM_DARK: Rgb888 = Rgb888::new(0x30, 0x30, 0x30);

/// The card every defect is a change of: the calibration card, and on a landscape
/// panel a headline and a line of text in the band under its strips. The corner markers
/// of the calibration card stay where they are in every defect but the mirrored, the
/// turned and the squeezed ones: a rig is read from the card as drawn and held against
/// the rest.
pub fn base_card<D: DrawTarget<Color = Rgb888>>(fb: &mut D, run: u8) {
    calib::calibration_card(fb, run);
    let size = fb.bounding_box().size;
    if size.width <= size.height {
        return; // portrait: the strips fill the card, and there is no band for text
    }
    crate::headline(fb, HEADLINE, HEADLINE_AT, colors::TEXT);
    crate::line(fb, TEXT, TEXT_AT, colors::DIM);
}

/// Draws the card with `kind` done to it, every pixel of the target written: what the
/// shift leaves at the edge and the blank card are the card's background and black.
pub fn draw<D: DrawTarget<Color = Rgb888> + OriginDimensions>(fb: &mut D, kind: Kind, run: u8) {
    if kind == Kind::Blank {
        fb.clear(colors::BLACK).ok();
        return;
    }
    fb.clear(calib::BACKGROUND).ok();
    let mut warped = Warped::new(fb, kind);
    base_card(&mut warped, run);
}

/// A drawing target that does [`kind`] to every pixel drawn through it.
pub struct Warped<'a, D: DrawTarget<Color = Rgb888>> {
    inner: &'a mut D,
    size: Size,
    kind: Kind,
}

impl<'a, D: DrawTarget<Color = Rgb888> + OriginDimensions> Warped<'a, D> {
    /// What is drawn through the result lands in `inner`, changed as `kind` says.
    pub fn new(inner: &'a mut D, kind: Kind) -> Self {
        let size = inner.size();
        Self { inner, size, kind }
    }
}

impl<D: DrawTarget<Color = Rgb888>> OriginDimensions for Warped<'_, D> {
    fn size(&self) -> Size {
        self.size
    }
}

impl<D: DrawTarget<Color = Rgb888>> DrawTarget for Warped<'_, D> {
    type Color = Rgb888;
    type Error = D::Error;

    fn draw_iter<I>(&mut self, pixels: I) -> Result<(), Self::Error>
    where
        I: IntoIterator<Item = Pixel<Self::Color>>,
    {
        let (w, h) = (self.size.width as i32, self.size.height as i32);
        let (x0, y0, x1, y1) = CLIPPED_BAND;
        for Pixel(p, c) in pixels {
            let (x, y) = (p.x, p.y);
            let (q, c) = match self.kind {
                Kind::Good => (p, c),
                Kind::Shift(n) => {
                    if x + n as i32 >= w {
                        continue;
                    }
                    (Point::new(x + n as i32, y), c)
                }
                Kind::Mirror => (Point::new(w - 1 - x, y), c),
                Kind::Rot180 => (Point::new(w - 1 - x, h - 1 - y), c),
                Kind::Aspect => {
                    if x % 2 == 1 {
                        continue;
                    }
                    (Point::new(x / 2, y), c)
                }
                Kind::ClippedText => {
                    if x0 <= x && x < x1 && y0 <= y && y < y1 {
                        continue;
                    }
                    (p, c)
                }
                Kind::ColoursSwapped => (p, exchanged(c)),
                Kind::BlueLineTop => (p, if y == 0 { colors::BLUE } else { c }),
                Kind::MissingRowCol => (
                    p,
                    if y == h / 2 || x == w / 2 {
                        colors::BLACK
                    } else {
                        c
                    },
                ),
                Kind::Blank => continue,
            };
            self.inner.draw_iter(core::iter::once(Pixel(q, c)))?;
        }
        Ok(())
    }
}

/// The foreground and the background of the card, exchanged.
fn exchanged(c: Rgb888) -> Rgb888 {
    if c == calib::BACKGROUND {
        LIGHT
    } else if c == colors::TEXT {
        DARK
    } else if c == colors::DIM {
        DIM_DARK
    } else {
        c
    }
}

/// One QR code: its side in modules and its rows of module bits, the most significant
/// bit first, dark is 1.
pub struct Qr {
    /// The side in modules.
    pub modules: usize,
    /// The rows of module bits: `modules` rows of `modules / 8` rounded up bytes.
    pub rows: &'static [u8],
}

/// A code of version 3, level L, that reads `OPTICAL-HIL:defect-cards:qr-good:0123456789`
/// (`tools/panel-cam/qr_defect.py` draws it).
pub const QR_GOOD: Qr = Qr {
    modules: 29,
    rows: &[
        0xFE, 0xF4, 0xE3, 0xF8, 0x82, 0x1A, 0x1A, 0x08, 0xBA, 0x56, 0xA2, 0xE8, 0xBA, 0x36, 0x42,
        0xE8, 0xBA, 0x38, 0x52, 0xE8, 0x82, 0x52, 0x2A, 0x08, 0xFE, 0xAA, 0xAB, 0xF8, 0x00, 0xCE,
        0x18, 0x00, 0xDA, 0x49, 0x72, 0x08, 0x70, 0x21, 0xD1, 0x88, 0x5E, 0x49, 0x21, 0x60, 0xF4,
        0x82, 0xF3, 0x48, 0x02, 0x63, 0x1A, 0x68, 0x91, 0xED, 0x02, 0xF0, 0xFB, 0x63, 0xBA, 0xA8,
        0xED, 0xCB, 0x87, 0x68, 0xF7, 0x7E, 0x99, 0xB0, 0xA5, 0x73, 0xD0, 0x98, 0xEA, 0x09, 0xBA,
        0xA8, 0xF4, 0x14, 0xB2, 0x38, 0xEA, 0x91, 0xFF, 0xC0, 0x00, 0x8D, 0x78, 0xC8, 0xFE, 0x13,
        0xDA, 0xA0, 0x82, 0x19, 0x58, 0x90, 0xBA, 0x9A, 0x9F, 0xD0, 0xBA, 0xA1, 0xA4, 0x88, 0xBA,
        0x3D, 0x55, 0x98, 0x82, 0xB1, 0x06, 0xE8, 0xFE, 0xAA, 0x19, 0x20,
    ],
};

/// The same code with a block of forty-nine modules turned over at its foot, where its
/// data is: zxing-cpp reads nothing in it (`tools/panel-cam/qr_defect.py`).
pub const QR_CORRUPT: Qr = Qr {
    modules: 29,
    rows: &[
        0xFE, 0xF4, 0xE3, 0xF8, 0x82, 0x1A, 0x1A, 0x08, 0xBA, 0x56, 0xA2, 0xE8, 0xBA, 0x36, 0x42,
        0xE8, 0xBA, 0x38, 0x52, 0xE8, 0x82, 0x52, 0x2A, 0x08, 0xFE, 0xAA, 0xAB, 0xF8, 0x00, 0xCE,
        0x18, 0x00, 0xDA, 0x49, 0x72, 0x08, 0x70, 0x21, 0xD1, 0x88, 0x5E, 0x49, 0x21, 0x60, 0xF4,
        0x82, 0xF3, 0x48, 0x02, 0x63, 0x1A, 0x68, 0x91, 0xED, 0x02, 0xF0, 0xFB, 0x63, 0xBA, 0xA8,
        0xED, 0xCB, 0x87, 0x68, 0xF7, 0x7E, 0x99, 0xB0, 0xA5, 0x73, 0xD0, 0x98, 0xEA, 0x09, 0xBA,
        0xA8, 0xF4, 0x14, 0xB2, 0x38, 0xEA, 0x91, 0xFF, 0xC0, 0x00, 0x73, 0x78, 0xC8, 0xFE, 0xED,
        0xDA, 0xA0, 0x82, 0xE7, 0x58, 0x90, 0xBA, 0x64, 0x9F, 0xD0, 0xBA, 0x5F, 0xA4, 0x88, 0xBA,
        0xC3, 0x55, 0x98, 0x82, 0x4F, 0x06, 0xE8, 0xFE, 0xAA, 0x19, 0x20,
    ],
};

impl Qr {
    /// Whether the module at `(x, y)` is dark.
    pub fn dark(&self, x: usize, y: usize) -> bool {
        self.rows[y * self.modules.div_ceil(8) + x / 8] & (1 << (7 - x % 8)) != 0
    }
}

/// Draws `code` with `px` pixels a module and a four-module white quiet zone, centred on
/// the target, on a black panel; as `crate::qr::draw` does, which centres on the portrait
/// panel whatever the target.
pub fn qr_card<D: DrawTarget<Color = Rgb888>>(fb: &mut D, code: &Qr, px: usize) {
    let size = fb.bounding_box().size;
    let side = (code.modules + 8) * px;
    let x0 = ((size.width as usize).saturating_sub(side) / 2) as i32;
    let y0 = ((size.height as usize).saturating_sub(side) / 2) as i32;
    fb.clear(colors::BLACK).ok();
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
}

/// Half the panel white and half black, the white half on top or below: drawn in place
/// over the other half, as fast as the firmware can, it is torn where the panel's scan
/// meets the drawing.
pub fn tear_half<D: DrawTarget<Color = Rgb888> + OriginDimensions>(fb: &mut D, white_on_top: bool) {
    let size = fb.bounding_box().size;
    let half = size.height / 2;
    let (top, bottom) = if white_on_top {
        (colors::WHITE, colors::BLACK)
    } else {
        (colors::BLACK, colors::WHITE)
    };
    for (y, h, c) in [(0, half, top), (half, size.height - half, bottom)] {
        Rectangle::new(Point::new(0, y as i32), Size::new(size.width, h))
            .into_styled(PrimitiveStyle::with_fill(c))
            .draw(fb)
            .ok();
    }
}

#[cfg(all(test, feature = "std"))]
mod tests {
    use super::*;
    use crate::sink::PanelSink;

    fn card(kind: Kind) -> PanelSink {
        let mut p = PanelSink::sized(800, 480);
        draw(&mut p, kind, 0);
        p
    }

    fn text_pixels(p: &PanelSink) -> usize {
        (400..480)
            .flat_map(|y| (140..660).map(move |x| (x, y)))
            .filter(|&(x, y)| p.get(x, y) == Some(colors::TEXT) || p.get(x, y) == Some(colors::DIM))
            .count()
    }

    #[test]
    fn the_card_has_its_text_and_its_markers() {
        let p = card(Kind::Good);
        assert!(text_pixels(&p) > 300, "the text is drawn");
        // the run marker's white cell, as the calibration card draws it
        assert_eq!(
            p.get(146, 240),
            Some(calib::BACKGROUND),
            "between a marker and the strips"
        );
        assert_eq!(
            p.get(0, 0),
            Some(calib::BACKGROUND),
            "the card's own margin"
        );
    }

    #[test]
    fn a_shift_moves_every_pixel_and_leaves_the_background_at_the_edge() {
        let good = card(Kind::Good);
        for n in [1u32, 2, 5] {
            let p = card(Kind::Shift(n));
            for y in [3, 200, 477] {
                for x in [0, 7, 300, 700] {
                    let expected = if x < n as i32 {
                        calib::BACKGROUND
                    } else {
                        good.get(x - n as i32, y).unwrap()
                    };
                    assert_eq!(p.get(x, y), Some(expected), "shift {n}: ({x}, {y})");
                }
            }
            assert_eq!(
                p.get(799, 200),
                good.get(799 - n as i32, 200),
                "the right edge shows the card's"
            );
        }
    }

    #[test]
    fn the_blue_line_is_one_row_at_the_top_and_nothing_else() {
        let good = card(Kind::Good);
        let p = card(Kind::BlueLineTop);
        for x in [0, 1, 400, 799] {
            assert_eq!(p.get(x, 0), Some(colors::BLUE));
        }
        assert_eq!(p.get(400, 1), good.get(400, 1));
        assert_eq!(p.get(400, 479), good.get(400, 479));
    }

    #[test]
    fn the_missing_row_and_column_are_black_one_pixel_wide() {
        let good = card(Kind::Good);
        let p = card(Kind::MissingRowCol);
        for x in [10, 100, 400, 700] {
            assert_eq!(p.get(x, 240), Some(colors::BLACK), "row 240");
        }
        for y in [10, 100, 300, 400] {
            assert_eq!(p.get(400, y), Some(colors::BLACK), "column 400");
        }
        assert_eq!(p.get(401, 240), Some(colors::BLACK));
        assert_eq!(p.get(401, 241), good.get(401, 241));
        assert_eq!(p.get(399, 239), good.get(399, 239));
    }

    #[test]
    fn clipped_text_loses_the_lower_third_of_the_headline_and_keeps_the_line() {
        let good = card(Kind::Good);
        let p = card(Kind::ClippedText);
        let (x0, y0, x1, y1) = CLIPPED_BAND;
        let mut lost = 0;
        for y in y0..y1 {
            for x in x0..x1 {
                if good.get(x, y) != p.get(x, y) {
                    lost += 1;
                    assert_eq!(
                        p.get(x, y),
                        Some(calib::BACKGROUND),
                        "({x}, {y}) is background now"
                    );
                }
            }
        }
        assert!(lost > 20, "the band held text: {lost}");
        for y in [446, 450, 460] {
            for x in (168..640).step_by(7) {
                assert_eq!(
                    p.get(x, y),
                    good.get(x, y),
                    "the line under the headline is whole at ({x}, {y})"
                );
            }
        }
        assert_eq!(p.get(400, 240), good.get(400, 240), "nothing else changed");
    }

    #[test]
    fn exchanged_colours_touch_the_background_and_the_text_only() {
        let good = card(Kind::Good);
        let p = card(Kind::ColoursSwapped);
        assert_eq!(p.get(0, 0), Some(LIGHT));
        assert_eq!(p.get(146, 240), Some(LIGHT));
        for y in 420..480 {
            for x in 150..650 {
                match good.get(x, y) {
                    Some(calib::BACKGROUND) => assert_eq!(p.get(x, y), Some(LIGHT)),
                    Some(colors::TEXT) => assert_eq!(p.get(x, y), Some(DARK)),
                    Some(colors::DIM) => assert_eq!(p.get(x, y), Some(DIM_DARK)),
                    Some(c) => assert_eq!(p.get(x, y), Some(c), "({x}, {y})"),
                    None => {}
                }
            }
        }
        assert_eq!(
            p.get(30, 30),
            good.get(30, 30),
            "a marker's black stays black"
        );
        assert_eq!(
            p.get(20, 20),
            Some(DARK),
            "and its white goes with the text"
        );
    }

    #[test]
    fn mirror_and_turn_put_each_pixel_where_it_says() {
        let good = card(Kind::Good);
        let mirror = card(Kind::Mirror);
        let turn = card(Kind::Rot180);
        for y in [5, 60, 240, 470] {
            for x in [5, 60, 400, 790] {
                assert_eq!(mirror.get(x, y), good.get(799 - x, y), "mirror ({x}, {y})");
                assert_eq!(
                    turn.get(x, y),
                    good.get(799 - x, 479 - y),
                    "turn ({x}, {y})"
                );
            }
        }
    }

    #[test]
    fn the_squeezed_card_is_half_as_wide_and_the_rest_is_background() {
        let good = card(Kind::Good);
        let p = card(Kind::Aspect);
        for y in [5, 60, 240, 470] {
            for x in [0, 1, 100, 199, 399] {
                assert_eq!(p.get(x, y), good.get(x * 2, y), "({x}, {y})");
            }
            for x in [400, 401, 600, 799] {
                assert_eq!(p.get(x, y), Some(calib::BACKGROUND), "({x}, {y})");
            }
        }
    }

    #[test]
    fn blank_is_black() {
        let p = card(Kind::Blank);
        assert_eq!(p.get(0, 0), Some(colors::BLACK));
        assert_eq!(p.get(400, 240), Some(colors::BLACK));
        assert_eq!(p.get(799, 479), Some(colors::BLACK));
    }

    #[test]
    fn the_codes_are_the_same_size_and_differ_where_it_was_corrupted() {
        assert_eq!(QR_GOOD.modules, QR_CORRUPT.modules);
        let mut differ = 0;
        for y in 0..29 {
            for x in 0..29 {
                if QR_GOOD.dark(x, y) != QR_CORRUPT.dark(x, y) {
                    assert!(
                        (8..15).contains(&x) && (21..28).contains(&y),
                        "({x}, {y}) is outside the block"
                    );
                    differ += 1;
                }
            }
        }
        assert_eq!(differ, 49);
    }

    #[test]
    fn a_code_is_centred_with_its_quiet_zone_whole_on_either_orientation() {
        let mut wide = PanelSink::sized(800, 480);
        qr_card(&mut wide, &QR_GOOD, 8);
        let side = 37 * 8;
        assert_eq!((800 - side) / 2, 252);
        assert_eq!(
            wide.get(252, 216),
            Some(Rgb888::WHITE),
            "the quiet zone's corner is white"
        );
        assert_eq!(
            wide.get(251, 215),
            Some(colors::BLACK),
            "and the panel black around it"
        );
        assert_eq!(
            wide.get(252 + 32, 92 + 32),
            Some(Rgb888::BLACK),
            "the finder pattern's corner module"
        );
        let mut tall = PanelSink::new();
        qr_card(&mut tall, &QR_GOOD, 8);
        assert_eq!(
            tall.get((480 - side) / 2, (800 - side) / 2),
            Some(Rgb888::WHITE)
        );
    }

    #[test]
    fn the_tear_frames_are_two_halves() {
        let mut p = PanelSink::sized(800, 480);
        tear_half(&mut p, true);
        assert_eq!(p.get(400, 0), Some(colors::WHITE));
        assert_eq!(p.get(400, 239), Some(colors::WHITE));
        assert_eq!(p.get(400, 240), Some(colors::BLACK));
        assert_eq!(p.get(400, 479), Some(colors::BLACK));
        tear_half(&mut p, false);
        assert_eq!(p.get(400, 0), Some(colors::BLACK));
        assert_eq!(p.get(400, 479), Some(colors::WHITE));
    }

    #[test]
    fn the_portrait_card_is_the_calibration_card_alone() {
        let mut p = PanelSink::new();
        draw(&mut p, Kind::Good, 3);
        let mut q = PanelSink::new();
        calib::calibration_card(&mut q, 3);
        for y in [0, 100, 400, 799] {
            for x in [0, 100, 240, 479] {
                assert_eq!(p.get(x, y), q.get(x, y));
            }
        }
    }
}
