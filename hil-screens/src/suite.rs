//! The words and the patterns of the two interactive suites, beside their
//! drawing. The firmware calls these, and the host tests check these — so
//! what the host sees fit is exactly what the panel is asked to show.
//!
//! `test_visual_interactive`: [`QUESTIONS`], [`tap_anywhere`], [`tap_ring`],
//! [`tap_corner`], [`outcome`]. `extensive_hw_test`: [`visual_round_intro`],
//! [`pattern_verdict`], [`touch_demo_intro`], and [`results`] with
//! [`HEADING`].

use super::{
    ask, caption, centred, colors, fill, headline, prompt, question, results, ring, summary,
    tap_target, value, Results, HEIGHT, MARGIN, WIDTH,
};
use embedded_graphics::{
    draw_target::DrawTarget,
    pixelcolor::Rgb888,
    prelude::{Point, Primitive, Size},
    primitives::{Line, PrimitiveStyle, Rectangle},
    Drawable,
};

/// A pattern the person at the panel is asked to judge.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Pattern {
    /// The whole screen, one red.
    Red,
    /// The whole screen, one green.
    Green,
    /// The whole screen, one blue.
    Blue,
    /// Black at the top, white at the bottom, grey between.
    GreyRamp,
    /// Lines of text and two borders.
    TextAndBorders,
    /// Eight vertical bars: white, yellow, cyan, green, magenta, red, blue, black.
    ColourBars,
}

/// One question of `test_visual_interactive`: what is shown, what is asked, and
/// the name the verdict is logged under.
#[derive(Debug, Clone, Copy)]
pub struct Question {
    /// What the screen shows.
    pub pattern: Pattern,
    /// The title over the pattern.
    pub title: &'static str,
    /// The question over the pattern.
    pub lines: &'static [&'static str],
    /// The colour of the title and the question: what reads on the pattern.
    pub text: Rgb888,
    /// The name in the log: `TEST <name>: PASS`.
    pub name: &'static str,
}

/// The five questions, in the order the suite asks them.
pub const QUESTIONS: [Question; 5] = [
    Question {
        pattern: Pattern::Red,
        title: "1 of 5   Solid red",
        lines: &[
            "Is the whole screen one even",
            "red, with no streaks, bands or",
            "dark corners?",
        ],
        text: colors::TEXT,
        name: "display_red",
    },
    Question {
        pattern: Pattern::Green,
        title: "2 of 5   Solid green",
        lines: &[
            "Is the whole screen one even",
            "green, with no streaks, bands",
            "or dark corners?",
        ],
        text: colors::BLACK,
        name: "display_green",
    },
    Question {
        pattern: Pattern::Blue,
        title: "3 of 5   Solid blue",
        lines: &[
            "Is the whole screen one even",
            "blue, with no streaks, bands or",
            "dark corners?",
        ],
        text: colors::TEXT,
        name: "display_blue",
    },
    Question {
        pattern: Pattern::GreyRamp,
        title: "4 of 5   Grey ramp",
        lines: &[
            "From black at the top to white at",
            "the bottom: smooth, with no steps",
            "or bands?",
        ],
        text: colors::TEXT,
        name: "display_gradient",
    },
    Question {
        pattern: Pattern::TextAndBorders,
        title: "5 of 5   Text and borders",
        lines: &[
            "Is the text sharp, and the two",
            "borders straight and unbroken on",
            "every side?",
        ],
        text: colors::WARN,
        name: "display_text_borders",
    },
];

/// Draws a pattern.
pub fn pattern<D: DrawTarget<Color = Rgb888>>(fb: &mut D, p: Pattern) {
    match p {
        Pattern::Red => {
            fb.clear(colors::RED).ok();
        }
        Pattern::Green => {
            fb.clear(colors::GREEN).ok();
        }
        Pattern::Blue => {
            fb.clear(colors::BLUE).ok();
        }
        Pattern::GreyRamp => {
            for y in 0..HEIGHT {
                let v = (y * 255 / HEIGHT) as u8;
                Line::new(Point::new(0, y), Point::new(WIDTH - 1, y))
                    .into_styled(PrimitiveStyle::with_stroke(Rgb888::new(v, v, v), 1))
                    .draw(fb)
                    .ok();
            }
        }
        Pattern::TextAndBorders => {
            fb.clear(colors::BLACK).ok();
            let whole = Rectangle::new(Point::new(0, 0), Size::new(WIDTH as u32, HEIGHT as u32));
            let inset = Rectangle::new(
                Point::new(2, 2),
                Size::new(WIDTH as u32 - 4, HEIGHT as u32 - 4),
            );
            whole
                .into_styled(PrimitiveStyle::with_stroke(colors::TEXT, 1))
                .draw(fb)
                .ok();
            inset
                .into_styled(PrimitiveStyle::with_stroke(colors::AQUA, 1))
                .draw(fb)
                .ok();
            // Below the question (which ends at 156) and well clear of it, and above
            // the buttons (which start at 688).
            let c = WIDTH / 2;
            centred(fb, "TOP", Point::new(c, 200), colors::WARN);
            centred(fb, "STM32F469I-DISCO", Point::new(c, 300), colors::OK);
            centred(fb, "480 x 800, RGB888", Point::new(c, 336), colors::TEXT);
            centred(
                fb,
                "NT35510 over DSI and LTDC",
                Point::new(c, 372),
                colors::TEXT,
            );
            centred(fb, "LEFT", Point::new(48, 440), colors::WARN);
            centred(fb, "RIGHT", Point::new(WIDTH - 48, 440), colors::WARN);
            centred(fb, "BOTTOM", Point::new(c, 640), colors::WARN);
        }
        Pattern::ColourBars => {
            let [a, b, c, d, e, f, g, h] = [
                colors::WHITE,
                colors::WARN,
                colors::AQUA,
                colors::GREEN,
                Rgb888::new(0xFF, 0x00, 0xFF),
                colors::RED,
                colors::BLUE,
                colors::BLACK,
            ];
            for (i, color) in [a, b, c, d, e, f, g, h].into_iter().enumerate() {
                let x0 = i as i32 * WIDTH / 8;
                let x1 = (i as i32 + 1) * WIDTH / 8;
                fill(
                    fb,
                    Rectangle::new(
                        Point::new(x0, 0),
                        Size::new((x1 - x0) as u32, HEIGHT as u32),
                    ),
                    color,
                );
            }
        }
    }
}

/// The `index`-th question over its pattern: the pattern stays, the question
/// and the buttons go over it.
pub fn ask_question<D: DrawTarget<Color = Rgb888>>(fb: &mut D, index: usize) {
    let q = &QUESTIONS[index];
    question(fb, q.title, q.lines, q.text);
}

/// Before the visual round of `extensive_hw_test`.
pub fn visual_round_intro<D: DrawTarget<Color = Rgb888>>(fb: &mut D) {
    prompt(
        fb,
        "Visual round",
        &[
            "Seven patterns follow, one at",
            "a time. Look at each for as",
            "long as you like, then touch",
            "the screen or press the blue",
            "button. You will then be asked",
            "whether it was right.",
        ],
        "Tap the screen, or press USER",
    );
}

/// After a pattern of the visual round: the question, on an empty screen, with
/// YES and NO. `name` is the pattern's name, as the log has it.
pub fn pattern_verdict<D: DrawTarget<Color = Rgb888>>(fb: &mut D, name: &str) {
    ask(
        fb,
        name,
        &[
            "Did the screen show it right:",
            "even, sharp, and complete?",
        ],
    );
}

/// The 30-second touch demo's screen: its words and its two counters, over
/// whatever crosshairs were drawn before. Drawn again when a counter changes.
pub fn touch_demo_screen<D: DrawTarget<Color = Rgb888>>(
    fb: &mut D,
    touches: usize,
    seconds_left: usize,
) {
    fb.clear(colors::BG).ok();
    caption(
        fb,
        "Touch demo",
        &[
            "Touch and drag anywhere on the",
            "screen. Crosshairs mark where",
            "it reads your finger.",
        ],
        colors::TEXT,
    );
    value(fb, Point::new(MARGIN, 160), "Touches", touches);
    value(fb, Point::new(MARGIN, 190), "Seconds left", seconds_left);
}

/// Before the 30-second touch demo of `extensive_hw_test`.
pub fn touch_demo_intro<D: DrawTarget<Color = Rgb888>>(fb: &mut D) {
    prompt(
        fb,
        "Touch demo",
        &[
            "For 30 seconds, touch and drag",
            "anywhere on the screen.",
            "Crosshairs mark where it reads",
            "your finger.",
        ],
        "Tap the screen, or press USER",
    );
}

/// How long the wait for one tap lasts, in seconds.
pub const TAP_TIMEOUT_SECS: u64 = 30;

/// `touch_detect`: one tap anywhere.
pub fn tap_anywhere<D: DrawTarget<Color = Rgb888>>(fb: &mut D) {
    prompt(
        fb,
        "Touch",
        &[
            "Touch the screen anywhere:",
            "one tap shows that it reads",
            "a touch.",
        ],
        "Tap once, then lift your finger",
    );
}

/// Where `touch_accuracy` puts its rings: below the instructions, above the
/// strip, and spread over the screen.
pub const ACCURACY_TARGETS: [Point; 3] = [
    Point::new(120, 330),
    Point::new(360, 300),
    Point::new(240, 560),
];
/// How far, in pixels, a tap may land from a ring's centre and still count.
pub const ACCURACY_LIMIT_PX: i32 = 40;

/// `touch_accuracy`, round `round` of [`ACCURACY_TARGETS`]`::len()`.
pub fn tap_ring<D: DrawTarget<Color = Rgb888>>(fb: &mut D, round: usize) {
    tap_target(
        fb,
        format_args!("{} of {}: tap the ring", round + 1, ACCURACY_TARGETS.len()),
        &[
            "Tap the middle of the yellow",
            "ring, then lift your finger.",
        ],
        "Tap the ring, then lift",
        ACCURACY_TARGETS[round],
    );
}

/// `touch_corners`: each corner by name, and where its ring is — 40 pixels in
/// from both edges.
pub const CORNERS: [(&str, Point); 4] = [
    ("top left", Point::new(40, 40)),
    ("top right", Point::new(WIDTH - 40, 40)),
    ("bottom right", Point::new(WIDTH - 40, HEIGHT - 40)),
    ("bottom left", Point::new(40, HEIGHT - 40)),
];
/// How far, in pixels, a tap may land from a corner ring's centre: a finger
/// at an edge reads less truly than one in the middle.
pub const CORNER_LIMIT_PX: i32 = 60;

// The limits are wider than the rings they judge, and an edge is forgiven more
// than the middle: checked at compile time, so no build can break it.
const _: () = assert!(ACCURACY_LIMIT_PX > super::TARGET_RADIUS);
const _: () = assert!(CORNER_LIMIT_PX >= ACCURACY_LIMIT_PX);
// Every accuracy ring is below the instructions and above the strip.
const _: () = {
    let mut i = 0;
    while i < ACCURACY_TARGETS.len() {
        assert!(ACCURACY_TARGETS[i].y - super::TARGET_RADIUS >= 160);
        i += 1;
    }
};

/// `touch_corners`, the `index`-th of [`CORNERS`]. The words sit in the middle
/// of the screen, where no ring is.
pub fn tap_corner<D: DrawTarget<Color = Rgb888>>(fb: &mut D, index: usize) {
    fb.clear(colors::BG).ok();
    let (name, at) = CORNERS[index];
    headline(
        fb,
        format_args!("{} of {}: tap the ring", index + 1, CORNERS.len()),
        Point::new(WIDTH / 2, 376),
        colors::TEXT,
    );
    centred(
        fb,
        format_args!("in the {} corner, then lift", name),
        Point::new(WIDTH / 2, 414),
        colors::TEXT,
    );
    ring(fb, at);
}

/// The heading of every results screen.
pub const HEADING: &str = "STM32F469I-DISCO hardware test";

/// A results screen with [`HEADING`], for a suite that keeps its own list.
pub fn suite_results<'a>(
    fb: &mut impl DrawTarget<Color = Rgb888>,
    title: &'a str,
    subtitle: &'a str,
    running: &'a str,
    list: &'a [(&'a str, bool)],
    passed: usize,
    failed: usize,
) {
    results(
        fb,
        &Results {
            heading: HEADING,
            title,
            subtitle,
            running,
            list,
            passed,
            failed,
        },
    );
}

/// The last screen of `test_visual_interactive`.
pub fn outcome<D: DrawTarget<Color = Rgb888>>(
    fb: &mut D,
    passed: usize,
    total: usize,
    list: &[(&str, bool)],
) {
    summary(
        fb,
        format_args!("{}/{} passed", passed, total),
        if passed == total {
            colors::OK
        } else {
            colors::FAIL
        },
        "Interactive display + touch test",
        list,
    );
}
