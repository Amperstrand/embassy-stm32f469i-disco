//! Every screen the two suites show, drawn into a panel on the host.
//!
//! [`PanelSink`] fails on the first pixel outside the 480×800 panel, so each
//! of these is a fit check for the screen it names; the others look at pixels,
//! which is what the person at the panel does.

use embedded_graphics::{pixelcolor::Rgb888, prelude::*, primitives::Rectangle};
use hil_screens::{colors, sink::PanelSink, suite, *};

/// The interactive run of `extensive_hw_test` on 2026-12-21 recorded 39
/// tests; the results screen holds the whole of such a run.
const EXTENSIVE_RUN_TESTS: usize = 39;

fn panel() -> Box<PanelSink> {
    Box::new(PanelSink::new())
}

fn list(n: usize) -> Vec<(&'static str, bool)> {
    (0..n)
        .map(|i| {
            let name = if i % 2 == 0 {
                "LED Green (PG6)"
            } else {
                "DMA Repeated 10x"
            };
            (name, i % 3 != 0)
        })
        .collect()
}

#[test]
fn every_screen_of_the_suites_fits_the_panel() {
    let mut p = panel();
    suite::visual_round_intro(&mut *p);
    suite::pattern(&mut *p, suite::Pattern::ColourBars);
    for i in 0..suite::QUESTIONS.len() {
        suite::pattern(&mut *p, suite::QUESTIONS[i].pattern);
        suite::ask_question(&mut *p, i);
    }
    suite::pattern_verdict(&mut *p, "Display Text Render");
    suite::touch_demo_intro(&mut *p);
    suite::touch_demo_screen(&mut *p, 12, 30);
    suite::tap_anywhere(&mut *p);
    for round in 0..suite::ACCURACY_TARGETS.len() {
        suite::tap_ring(&mut *p, round);
    }
    for corner in 0..suite::CORNERS.len() {
        suite::tap_corner(&mut *p, corner);
    }
    suite::suite_results(
        &mut *p,
        "Phase 2",
        "Display + SDRAM complete",
        "UART Init",
        &list(LIST_ROWS + 5),
        EXTENSIVE_RUN_TESTS,
        0,
    );
    suite::suite_results(
        &mut *p,
        "Phase 5",
        "",
        "",
        &list(EXTENSIVE_RUN_TESTS),
        39,
        0,
    );
    suite::outcome(&mut *p, 6, 8, &list(8));
    summary(
        &mut *p,
        "SOME TESTS FAILED",
        colors::FAIL,
        "39 passed, 1 failed, 40 in all",
        &list(100),
    );
}

#[test]
fn the_results_screen_holds_a_whole_extensive_run() {
    assert_eq!(
        list_shown(EXTENSIVE_RUN_TESTS, LIST_ROWS),
        EXTENSIVE_RUN_TESTS,
        "the list cuts a run of {} tests",
        EXTENSIVE_RUN_TESTS
    );
    // One line too many is cut by one and says so.
    assert_eq!(list_shown(LIST_ROWS, LIST_ROWS), LIST_ROWS);
    assert_eq!(list_shown(LIST_ROWS + 1, LIST_ROWS), LIST_ROWS - 1);
}

#[test]
fn a_name_too_long_for_the_list_is_cut_not_pushed_off() {
    let mut p = panel();
    let long = "A name far too long for the column of the list, on and on and on and on";
    results(
        &mut *p,
        &Results {
            heading: suite::HEADING,
            title: "title",
            subtitle: "",
            running: "a running test with a name that goes on",
            list: &[(long, true)],
            passed: 1,
            failed: 0,
        },
    );
    // The verdict column holds only its own word: nothing of the name reached it.
    // A name is cut at 52 characters of 7 pixels, which ends 8 pixels short of the verdict.
    let (name_end, verdict_x, y) = (32 + 52 * 7, 404, LIST_TOP);
    let gap_is_clear =
        (name_end..verdict_x).all(|x| (y..y + 13).all(|yy| p.get(x, yy) != Some(colors::TEXT)));
    assert!(gap_is_clear, "the name ran into the verdict column");
    // ...and the name is there, up to where it was cut.
    assert!((32..name_end).any(|x| (y..y + 13).any(|yy| p.get(x, yy) == Some(colors::TEXT))));
}

#[test]
fn a_question_goes_over_its_pattern_and_keeps_it() {
    let mut p = panel();
    suite::pattern(&mut *p, suite::Pattern::Red);
    suite::ask_question(&mut *p, 0);
    // The middle of the screen is still the pattern, not a prompt's background.
    assert_eq!(p.get(240, 420), Some(colors::RED));
    // And the buttons are there, in their colours, with a label over each.
    assert_eq!(p.get(60, 700), Some(colors::OK));
    assert_eq!(p.get(420, 700), Some(colors::FAIL));
    // ...a label, in black, somewhere over each (not necessarily at the centre,
    // which may fall between two letters).
    fn holds(p: &PanelSink, r: Rectangle, c: Rgb888) -> bool {
        let tl = r.top_left;
        let s = r.size;
        (tl.y..tl.y + s.height as i32)
            .any(|y| (tl.x..tl.x + s.width as i32).any(|x| p.get(x, y) == Some(c)))
    }
    assert!(holds(&p, YES, colors::BLACK), "YES has no label");
    assert!(holds(&p, NO, colors::BLACK), "NO has no label");
}

#[test]
fn a_prompt_clears_what_was_there_and_sets_a_strip_at_its_foot() {
    let mut p = panel();
    p.clear(colors::RED).unwrap();
    prompt(&mut *p, "Title", &["A line"], "What to do next");
    assert_eq!(p.get(240, 500), Some(colors::BG));
    assert_eq!(p.get(5, HEIGHT - 10), Some(colors::STRIP));
    // No strip when there is nothing to say.
    prompt(&mut *p, "Title", &["A line"], "");
    assert_eq!(p.get(5, HEIGHT - 10), Some(colors::BG));
}

#[test]
fn the_buttons_are_apart_and_wholly_on_the_panel() {
    for b in [YES, NO] {
        assert!(b.top_left.x >= 0 && b.top_left.y >= 0);
        let br = b.bottom_right().unwrap();
        assert!(br.x < WIDTH && br.y < HEIGHT, "{b:?} runs off the panel");
    }
    assert!(
        YES.bottom_right().unwrap().x < NO.top_left.x,
        "the buttons overlap"
    );
    assert!(
        NO.top_left.x - YES.bottom_right().unwrap().x >= 20,
        "less than a thumb's width apart"
    );
}

#[test]
fn every_ring_is_wholly_on_the_panel() {
    let r = TARGET_RADIUS + 2;
    for at in suite::ACCURACY_TARGETS {
        assert!(
            at.x - r >= 0 && at.y - r >= 0 && at.x + r < WIDTH && at.y + r < HEIGHT,
            "{at:?}"
        );
    }
    for (_, at) in suite::CORNERS {
        assert!(
            at.x - r >= 0 && at.y - r >= 0 && at.x + r < WIDTH && at.y + r < HEIGHT,
            "{at:?}"
        );
    }
}

#[test]
fn the_accuracy_rings_are_clear_of_the_words_and_the_strip() {
    // The instructions end at 130 (rule at 60, two lines from 76); the strip starts at 728.
    for at in suite::ACCURACY_TARGETS {
        assert!(
            at.y - TARGET_RADIUS > 130,
            "{at:?} is under the instructions"
        );
        assert!(
            at.y + TARGET_RADIUS < HEIGHT - 72,
            "{at:?} is under the strip"
        );
    }
}

#[test]
fn a_tap_mark_is_visible_wherever_it_lands_on_a_ring() {
    let mut p = panel();
    suite::tap_ring(&mut *p, 0);
    let at = suite::ACCURACY_TARGETS[0];
    tap_mark(&mut *p, at + Point::new(5, -7));
    assert!(p.get(at.x + 5, at.y - 7).is_some());
}

/// The rows of the panel that hold `color` between `y0` and `y1` in column `x`±0.
fn rows_of(p: &PanelSink, x: i32, y0: i32, y1: i32, c: Rgb888) -> usize {
    (y0..y1)
        .filter(|&y| (x - 6..=x + 6).any(|xx| p.get(xx, y) == Some(c)))
        .count()
}

#[test]
fn the_instructions_are_set_large() {
    let mut p = panel();
    p.clear(colors::BLACK).unwrap();
    caption(&mut *p, "H", &["H"], colors::TEXT);
    // Cap height: a 24-pixel font's is about 17 rows; a 9-pixel font's about 6.
    let title_rows = rows_of(&p, 26, 20, 56, colors::TEXT);
    let body_rows = rows_of(&p, 26, 60, 110, colors::TEXT);
    assert!(
        title_rows >= 16,
        "the title's H is {} rows tall",
        title_rows
    );
    assert!(body_rows >= 12, "the body's H is {} rows tall", body_rows);
}

#[test]
fn every_question_reads_on_its_pattern() {
    // White on green is the one the suite sets in black; the others in white or yellow.
    for q in &suite::QUESTIONS {
        match q.pattern {
            suite::Pattern::Green => assert_eq!(q.text, colors::BLACK),
            _ => assert_ne!(q.text, colors::BLACK, "{}", q.name),
        }
    }
}
