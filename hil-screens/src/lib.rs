//! The screens of the board's hardware tests, drawn once and checked on the host.
//!
//! Every function here takes anything that is a [`DrawTarget`] of [`Rgb888`]
//! and draws one whole screen in a single pass: nothing in this crate polls,
//! waits or clears twice. The firmware draws to the panel with exactly this
//! code, and the host tests draw the same calls into a [`sink::PanelSink`] of
//! the panel's size, which fails on the first pixel outside it — so a prompt
//! that does not fit fails on the host, instead of being cut off on the board.
//!
//! Two defects of the first board run of 2026-12-21 are what this crate is
//! about. A prompt that was cleared and redrawn inside a 50 ms polling loop
//! flickered at the loop's rate; and its instructions were set in
//! embedded-graphics' `FONT_6X9`, a 1.5 mm glyph on this panel. Prompts are now
//! drawn once and the loops only poll; text is set in the X11 `helvB` family
//! at 14, 18 and 24 pixels, and lists in its fixed `7x13`.
//!
//! # Why not `MockDisplay`
//!
//! embedded-graphics' own test display is fixed at 64×64 pixels; this panel is
//! 480×800. [`sink::PanelSink`] keeps the one rule that matters from
//! `MockDisplay` — a pixel outside the display is an error — at the panel's
//! size.
//!
//! # Looking at a screen without a board
//!
//! `cargo run -p hil-screens --features std --example render` writes every
//! screen the firmware shows as a PPM image under `hil-screens/target/screens/`.

// The panel is portrait: 480 wide, 800 tall.
#![no_std]
#![warn(missing_docs)]

use embedded_graphics::{
    draw_target::DrawTarget,
    pixelcolor::Rgb888,
    prelude::{Point, Primitive, Size},
    primitives::{Circle, PrimitiveStyle, PrimitiveStyleBuilder, Rectangle},
    Drawable,
};
use u8g2_fonts::{
    fonts::{u8g2_font_7x13_mf, u8g2_font_helvB14_tr, u8g2_font_helvB18_tr, u8g2_font_helvB24_tr},
    types::{FontColor, HorizontalAlignment, VerticalPosition},
    Content, FontRenderer,
};

#[cfg(feature = "std")]
extern crate std;

pub mod aruco_bits;
pub mod bench;
pub mod calib;
pub mod defects;
pub mod qr;
pub mod suite;

/// The panel's width in pixels, portrait.
pub const WIDTH: i32 = 480;
/// The panel's height in pixels, portrait.
pub const HEIGHT: i32 = 800;

/// The colours of the test screens, as bytes: one palette, in one place.
pub mod colors {
    use embedded_graphics::pixelcolor::Rgb888;

    /// The background of a screen.
    pub const BG: Rgb888 = Rgb888::new(0x0E, 0x12, 0x1A);
    /// A strip at the foot of a screen.
    pub const STRIP: Rgb888 = Rgb888::new(0x1B, 0x22, 0x30);
    /// Instructions and names.
    pub const TEXT: Rgb888 = Rgb888::new(0xFF, 0xFF, 0xFF);
    /// Rules and secondary text.
    pub const DIM: Rgb888 = Rgb888::new(0x8A, 0x93, 0xA6);
    /// A passed test, and the YES button.
    pub const OK: Rgb888 = Rgb888::new(0x30, 0xE0, 0x50);
    /// A failed test, and the NO button.
    pub const FAIL: Rgb888 = Rgb888::new(0xE0, 0x20, 0x20);
    /// A warning, and the title of a pattern.
    pub const WARN: Rgb888 = Rgb888::new(0xFF, 0xD0, 0x00);
    /// Where to tap: the ring.
    pub const TARGET: Rgb888 = Rgb888::new(0xFF, 0xD0, 0x00);
    /// Where a tap landed.
    pub const TAP: Rgb888 = Rgb888::new(0x30, 0xFF, 0x60);
    /// The patterns.
    pub const RED: Rgb888 = Rgb888::new(0xFF, 0x00, 0x00);
    /// The patterns.
    pub const GREEN: Rgb888 = Rgb888::new(0x00, 0xFF, 0x00);
    /// The patterns.
    pub const BLUE: Rgb888 = Rgb888::new(0x00, 0x00, 0xFF);
    /// The patterns.
    pub const BLACK: Rgb888 = Rgb888::new(0x00, 0x00, 0x00);
    /// The patterns.
    pub const WHITE: Rgb888 = Rgb888::new(0xFF, 0xFF, 0xFF);
    /// The inner border of the text-and-borders pattern.
    pub const AQUA: Rgb888 = Rgb888::new(0x00, 0xFF, 0xFF);
}

const TITLE: FontRenderer = FontRenderer::new::<u8g2_font_helvB24_tr>();
const BODY: FontRenderer = FontRenderer::new::<u8g2_font_helvB18_tr>();
const HEADING: FontRenderer = FontRenderer::new::<u8g2_font_helvB14_tr>();
const ROW: FontRenderer = FontRenderer::new::<u8g2_font_7x13_mf>();

/// The space between the screen's edge and anything drawn on it.
pub const MARGIN: i32 = 24;
/// The gap between the top of the title and the top of the first line.
const TITLE_PITCH: i32 = 52;
/// The gap between the tops of two lines of body text.
const BODY_PITCH: i32 = 26;
/// The width of a character of the row font.
const ROW_CHAR: i32 = 7;
/// The gap between the tops of two rows of a list.
const ROW_PITCH: i32 = 15;
/// The height of the strip at the foot of a screen.
const STRIP_H: i32 = 72;

// The list, from the top of the screen.
const LIST_TITLE_Y: i32 = MARGIN + 22;
const LIST_COUNTS_Y: i32 = MARGIN + 48;
const LIST_RUNNING_Y: i32 = MARGIN + 74;
const LIST_SUBTITLE_Y: i32 = MARGIN + 104;
const LIST_LABEL_Y: i32 = MARGIN + 126;
const ROW_X: i32 = 32;
const VERDICT_X: i32 = 404;
/// Characters of a row that fit between the marker and the verdict.
const ROW_CHARS: usize = ((VERDICT_X - 8 - ROW_X) / ROW_CHAR) as usize;

/// The YES button: tap it to confirm what the panel shows.
pub const YES: Rectangle = Rectangle::new(Point::new(MARGIN, HEIGHT - 112), Size::new(200, 88));
/// The NO button: tap it to report what the panel shows as wrong.
pub const NO: Rectangle = Rectangle::new(
    Point::new(WIDTH - MARGIN - 200, HEIGHT - 112),
    Size::new(200, 88),
);

/// The radius, in pixels, of the ring a finger is asked to tap.
pub const TARGET_RADIUS: i32 = 24;

/// The top of the first row of a list on a results screen.
pub const LIST_TOP: i32 = MARGIN + 146;
/// The rows a list holds before its last line says how many more are in the log.
pub const LIST_ROWS: usize = ((HEIGHT - MARGIN - LIST_TOP) / ROW_PITCH) as usize;

/// A line of body text, its top edge at `at`.
fn text<D: DrawTarget<Color = Rgb888>>(
    fb: &mut D,
    font: FontRenderer,
    content: impl Content,
    at: Point,
    color: Rgb888,
) {
    font.render(
        content,
        at,
        VerticalPosition::Top,
        FontColor::Transparent(color),
        fb,
    )
    .ok();
}

/// A line of text centred on `at`, in both axes.
fn text_centered<D: DrawTarget<Color = Rgb888>>(
    fb: &mut D,
    font: FontRenderer,
    content: impl Content,
    at: Point,
    color: Rgb888,
) {
    font.render_aligned(
        content,
        at,
        VerticalPosition::Center,
        HorizontalAlignment::Center,
        FontColor::Transparent(color),
        fb,
    )
    .ok();
}

/// Fills `r` with `color`.
fn fill<D: DrawTarget<Color = Rgb888>>(fb: &mut D, r: Rectangle, color: Rgb888) {
    r.into_styled(PrimitiveStyle::with_fill(color))
        .draw(fb)
        .ok();
}

/// A thin line across the screen, inside the margins.
fn rule<D: DrawTarget<Color = Rgb888>>(fb: &mut D, y: i32) {
    fill(
        fb,
        Rectangle::new(
            Point::new(MARGIN, y),
            Size::new((WIDTH - 2 * MARGIN) as u32, 1),
        ),
        colors::DIM,
    );
}

/// Cuts `s` to at most `chars` characters, on a character boundary.
fn cut(s: &str, chars: usize) -> &str {
    if s.len() <= chars {
        return s;
    }
    let mut end = chars;
    while !s.is_char_boundary(end) {
        end -= 1;
    }
    &s[..end]
}

/// The title and the lines of instruction at the top of the screen, in
/// `color`. Draws no background: over a test pattern the caller picks the
/// colour.
pub fn caption<D: DrawTarget<Color = Rgb888>>(
    fb: &mut D,
    title: impl Content,
    lines: &[&str],
    color: Rgb888,
) {
    text(fb, TITLE, title, Point::new(MARGIN, MARGIN), color);
    for (i, line) in lines.iter().enumerate() {
        text(
            fb,
            BODY,
            *line,
            Point::new(MARGIN, MARGIN + TITLE_PITCH + i as i32 * BODY_PITCH),
            color,
        );
    }
}

/// A prompt: a title, lines of instruction and, unless `footer` is empty, a
/// strip at the foot of the screen saying what to do next. Clears the screen
/// first, once.
pub fn prompt<D: DrawTarget<Color = Rgb888>>(
    fb: &mut D,
    title: impl Content,
    lines: &[&str],
    footer: &str,
) {
    fb.clear(colors::BG).ok();
    caption(fb, title, lines, colors::TEXT);
    rule(fb, MARGIN + 36);
    if !footer.is_empty() {
        let strip = Rectangle::new(
            Point::new(0, HEIGHT - STRIP_H),
            Size::new(WIDTH as u32, STRIP_H as u32),
        );
        fill(fb, strip, colors::STRIP);
        text_centered(fb, BODY, footer, strip.center(), colors::TEXT);
    }
}

/// A question over what the panel shows: a title, the lines of the question in
/// `color`, and the YES and NO buttons. Clears nothing — the pattern stays.
pub fn question<D: DrawTarget<Color = Rgb888>>(
    fb: &mut D,
    title: impl Content,
    lines: &[&str],
    color: Rgb888,
) {
    caption(fb, title, lines, color);
    yes_no(fb);
}

/// A question on an empty screen: a title, the lines of the question, and the
/// YES and NO buttons. Clears the screen first, once.
pub fn ask<D: DrawTarget<Color = Rgb888>>(fb: &mut D, title: impl Content, lines: &[&str]) {
    fb.clear(colors::BG).ok();
    caption(fb, title, lines, colors::TEXT);
    rule(fb, MARGIN + 36);
    yes_no(fb);
}

/// The YES and NO buttons along the foot of the screen.
pub fn yes_no<D: DrawTarget<Color = Rgb888>>(fb: &mut D) {
    fill(fb, YES, colors::OK);
    fill(fb, NO, colors::FAIL);
    text_centered(fb, TITLE, "YES", YES.center(), colors::BLACK);
    text_centered(fb, TITLE, "NO", NO.center(), colors::BLACK);
}

/// A prompt with a ring at `at` to tap.
pub fn tap_target<D: DrawTarget<Color = Rgb888>>(
    fb: &mut D,
    title: impl Content,
    lines: &[&str],
    footer: &str,
    at: Point,
) {
    prompt(fb, title, lines, footer);
    ring(fb, at);
}

/// A ring to tap, wherever it is wanted on the screen.
pub fn ring<D: DrawTarget<Color = Rgb888>>(fb: &mut D, at: Point) {
    Circle::with_center(at, (2 * TARGET_RADIUS + 1) as u32)
        .into_styled(PrimitiveStyle::with_stroke(colors::TARGET, 3))
        .draw(fb)
        .ok();
    Circle::with_center(at, 7)
        .into_styled(PrimitiveStyle::with_fill(colors::TARGET))
        .draw(fb)
        .ok();
}

/// A mark where a tap landed.
pub fn tap_mark<D: DrawTarget<Color = Rgb888>>(fb: &mut D, at: Point) {
    Circle::with_center(at, 17)
        .into_styled(
            PrimitiveStyleBuilder::new()
                .fill_color(colors::TAP)
                .stroke_color(colors::BG)
                .stroke_width(1)
                .build(),
        )
        .draw(fb)
        .ok();
}

/// A line of text centred on `at`, the biggest the screens have, in `color`.
pub fn headline<D: DrawTarget<Color = Rgb888>>(
    fb: &mut D,
    content: impl Content,
    at: Point,
    color: Rgb888,
) {
    text_centered(fb, TITLE, content, at, color);
}

/// A line of body text, its top edge at `at`, in `color`: a reading, a value.
pub fn line<D: DrawTarget<Color = Rgb888>>(
    fb: &mut D,
    content: impl Content,
    at: Point,
    color: Rgb888,
) {
    text(fb, BODY, content, at, color);
}

/// A line of body text centred on `at`, in `color`.
pub fn centred<D: DrawTarget<Color = Rgb888>>(
    fb: &mut D,
    content: impl Content,
    at: Point,
    color: Rgb888,
) {
    text_centered(fb, BODY, content, at, color);
}

/// A counter: `label: n`, its top edge at `at`, over the background — so it
/// can be drawn again when `n` changes and nothing else moves.
pub fn value<D: DrawTarget<Color = Rgb888>>(fb: &mut D, at: Point, label: &str, n: usize) {
    fill(
        fb,
        Rectangle::new(at - Point::new(4, 2), Size::new(300, 26)),
        colors::BG,
    );
    text(fb, BODY, format_args!("{}: {}", label, n), at, colors::TEXT);
}

/// One line of a list: a coloured square, the name, and the verdict.
fn row<D: DrawTarget<Color = Rgb888>>(fb: &mut D, y: i32, name: &str, passed: bool) {
    let verdict = if passed { colors::OK } else { colors::FAIL };
    fill(
        fb,
        Rectangle::new(Point::new(MARGIN, y + 2), Size::new(8, 8)),
        verdict,
    );
    text(
        fb,
        ROW,
        cut(name, ROW_CHARS),
        Point::new(ROW_X, y),
        colors::TEXT,
    );
    text(
        fb,
        ROW,
        if passed { "PASS" } else { "FAIL" },
        Point::new(VERDICT_X, y),
        verdict,
    );
}

/// How many of `n` rows a list of `capacity` lines shows: all of them if they
/// fit, one fewer otherwise, the last line saying how many are in the log.
pub fn list_shown(n: usize, capacity: usize) -> usize {
    if n <= capacity {
        n
    } else {
        capacity - 1
    }
}

/// The rows of a list from `y`: as many as fit, then a line saying how many
/// more are in the log. Returns the y under the last line.
fn rows<D: DrawTarget<Color = Rgb888>>(
    fb: &mut D,
    y: i32,
    rows: &[(&str, bool)],
    capacity: usize,
) -> i32 {
    let shown = list_shown(rows.len(), capacity);
    let mut y = y;
    for &(name, passed) in &rows[..shown] {
        row(fb, y, name, passed);
        y += ROW_PITCH;
    }
    if rows.len() > shown {
        text(
            fb,
            ROW,
            format_args!("... {} more in the log", rows.len() - shown),
            Point::new(MARGIN, y),
            colors::WARN,
        );
        y += ROW_PITCH;
    }
    y
}

/// What a results screen says.
#[derive(Debug, Clone, Copy)]
pub struct Results<'a> {
    /// The name of the suite, at the top.
    pub heading: &'a str,
    /// The phase, or the part of the run.
    pub title: &'a str,
    /// A line under the counts; empty for none.
    pub subtitle: &'a str,
    /// What is running now; empty for nothing.
    pub running: &'a str,
    /// Every test so far, in order, with its verdict.
    pub list: &'a [(&'a str, bool)],
    /// How many of them passed.
    pub passed: usize,
    /// How many of them failed.
    pub failed: usize,
}

/// The results screen: a heading, the counts and what is running, and one line
/// per test with its verdict. Clears the screen first, once. A list longer
/// than [`LIST_ROWS`] is cut, and its last line says how many more there are.
pub fn results<D: DrawTarget<Color = Rgb888>>(fb: &mut D, r: &Results<'_>) {
    fb.clear(colors::BG).ok();
    let Results {
        heading,
        title,
        subtitle,
        running,
        list,
        passed,
        failed,
    } = *r;
    text(
        fb,
        HEADING,
        heading,
        Point::new(MARGIN, MARGIN),
        colors::TEXT,
    );
    text(
        fb,
        ROW,
        title,
        Point::new(MARGIN, LIST_TITLE_Y),
        colors::DIM,
    );
    text(
        fb,
        BODY,
        format_args!("PASS {}    FAIL {}", passed, failed),
        Point::new(MARGIN, LIST_COUNTS_Y),
        colors::TEXT,
    );
    if !running.is_empty() {
        // A line of its own: with the counts it did not fit across the panel.
        text(
            fb,
            BODY,
            format_args!("RUNNING: {}", cut(running, 26)),
            Point::new(MARGIN, LIST_RUNNING_Y),
            colors::WARN,
        );
    }
    if !subtitle.is_empty() {
        text(
            fb,
            ROW,
            subtitle,
            Point::new(MARGIN, LIST_SUBTITLE_Y),
            colors::DIM,
        );
    }
    text(
        fb,
        ROW,
        "Recorded results",
        Point::new(MARGIN, LIST_LABEL_Y),
        colors::DIM,
    );
    rule(fb, LIST_LABEL_Y + 14);
    rows(fb, LIST_TOP, list, LIST_ROWS);
}

/// The last screen of a suite: a headline, a line under it, and the verdict of
/// every test. Clears the screen first, once.
pub fn summary<D: DrawTarget<Color = Rgb888>>(
    fb: &mut D,
    headline: impl Content,
    color: Rgb888,
    detail: impl Content,
    list: &[(&str, bool)],
) {
    fb.clear(colors::BG).ok();
    text(fb, TITLE, headline, Point::new(MARGIN, MARGIN + 8), color);
    text(
        fb,
        ROW,
        detail,
        Point::new(MARGIN, MARGIN + 48),
        colors::DIM,
    );

    rule(fb, MARGIN + 66);
    rows(
        fb,
        MARGIN + 82,
        list,
        ((HEIGHT - MARGIN - (MARGIN + 82)) / ROW_PITCH) as usize,
    );
}

/// A drawing target of the panel's size, for the host.
#[cfg(feature = "std")]
pub mod sink {
    use super::{colors, HEIGHT, WIDTH};
    use embedded_graphics::{
        draw_target::DrawTarget,
        geometry::{OriginDimensions, Size},
        pixelcolor::{Rgb888, RgbColor},
        prelude::Point,
        Pixel,
    };

    /// The panel on the host: every pixel drawn is kept, and the first pixel
    /// outside the panel panics with where it tried to go — the rule of
    /// embedded-graphics' `MockDisplay`, which is 64×64 and cannot hold a
    /// screen of this panel.
    #[derive(Debug, Clone)]
    pub struct PanelSink {
        pixels: std::vec::Vec<Rgb888>,
        width: u32,
    }

    impl PanelSink {
        /// The panel filled with black: 480 wide, 800 tall.
        pub fn new() -> Self {
            Self::sized(WIDTH as u32, HEIGHT as u32)
        }

        /// A drawing target of any size filled with black, for a screen drawn
        /// with the panel in its other orientation (800 wide, 480 tall).
        pub fn sized(width: u32, height: u32) -> Self {
            Self {
                width,
                pixels: std::vec![colors::BLACK; (width * height) as usize],
            }
        }

        fn height(&self) -> u32 {
            (self.pixels.len() / self.width as usize) as u32
        }

        /// The colour at a pixel, if it is on the panel.
        pub fn get(&self, x: i32, y: i32) -> Option<Rgb888> {
            if x < 0 || y < 0 || (x as u32) >= self.width || (y as u32) >= self.height() {
                return None;
            }
            self.pixels[(y * self.width as i32 + x) as usize].into()
        }

        /// Writes the panel as a binary PPM (P6), which every image viewer
        /// and ImageMagick read without any library here.
        pub fn to_ppm(&self, path: &std::path::Path) -> std::io::Result<()> {
            use std::io::Write;
            let mut f = std::io::BufWriter::new(std::fs::File::create(path)?);
            write!(f, "P6\n{} {}\n255\n", self.width, self.height())?;
            for c in &self.pixels {
                f.write_all(&[c.r(), c.g(), c.b()])?;
            }
            Ok(())
        }
    }

    impl Default for PanelSink {
        fn default() -> Self {
            Self::new()
        }
    }

    impl OriginDimensions for PanelSink {
        fn size(&self) -> Size {
            Size::new(self.width, self.height())
        }
    }

    impl DrawTarget for PanelSink {
        type Color = Rgb888;
        type Error = core::convert::Infallible;

        fn draw_iter<I>(&mut self, pixels: I) -> Result<(), Self::Error>
        where
            I: IntoIterator<Item = Pixel<Self::Color>>,
        {
            for Pixel(Point { x, y }, c) in pixels {
                assert!(
                    x >= 0 && y >= 0 && (x as u32) < self.width && (y as u32) < self.height(),
                    "a pixel at ({x}, {y}) is outside the {}x{} panel",
                    self.width,
                    self.height()
                );
                self.pixels[(y * self.width as i32 + x) as usize] = c;
            }
            Ok(())
        }
    }
}
