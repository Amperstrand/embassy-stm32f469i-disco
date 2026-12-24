//! Interactive display + touch verification test.
//!
//! Shows patterns on the panel, asks the person at it to answer YES or NO over
//! each, then asks for taps on rings and measures how far each landed from
//! its ring. Results go out over RTT (defmt) in the TEST/SUMMARY form
//! `run_hil.sh` reads.
//!
//! ```text
//! cargo run --release --target thumbv7em-none-eabihf --example test_visual_interactive
//! ```
//!
//! Every screen is drawn by `hil-screens`, once, before the loop that waits
//! for the person: nothing here redraws while it polls.
//!
//! Test patterns adapted from Zephyr display harness (color rectangles),
//! IGT GPU Tools (checkerboard edges), and SMPTE color bars.
//!
//! Build:
//!   cargo build --release --target thumbv7em-none-eabihf --example test_visual_interactive
//!
//! Run:
//!   probe-rs run --chip STM32F469NIHx --example test_visual_interactive

#![no_std]
#![no_main]

mod common;

use defmt::{error, info};
use embassy_executor::Spawner;
use embassy_stm32f469i_disco::{config_180, Board, BoardHint};
use embassy_time::{Duration, Timer};
use embedded_graphics::prelude::*;
use hil_screens::{suite, tap_mark};
use {defmt_rtt as _, panic_probe as _};

const MAX_TESTS: usize = 16;
const TAP_TIMEOUT: Duration = Duration::from_secs(suite::TAP_TIMEOUT_SECS);

#[derive(Clone, Copy)]
struct Verdict {
    name: &'static str,
    passed: bool,
}

fn record(results: &mut [Verdict; MAX_TESTS], n: &mut usize, name: &'static str, passed: bool) {
    if passed {
        info!("TEST {}: PASS", name);
    } else {
        error!("TEST {}: FAIL", name);
    }
    results[*n] = Verdict { name, passed };
    *n += 1;
}

#[embassy_executor::main]
async fn main(_spawner: Spawner) {
    let p = embassy_stm32f469i_disco::init(config_180());
    let mut board = Board::try_new(p, BoardHint::ForceNt35510).expect("board init");

    let mut results: [Verdict; MAX_TESTS] = [Verdict {
        name: "",
        passed: false,
    }; MAX_TESTS];
    let mut n = 0;

    info!("test_visual_interactive: starting");

    // ── Phase 1: the patterns, judged by the person at the panel ─────

    info!("Phase 1: Display verification");
    for (i, q) in suite::QUESTIONS.iter().enumerate() {
        {
            let mut fb = board.display.fb();
            suite::pattern(&mut fb, q.pattern);
            suite::ask_question(&mut fb, i);
        }
        info!("TEST {}: RUNNING", q.name);
        let passed = common::wait_yes_no(&mut board).await;
        record(&mut results, &mut n, q.name, passed);
    }

    // ── Phase 2: the touch ─────────────────────────────────────────

    info!("Phase 2: Touch verification");

    // touch_detect: one tap anywhere.
    {
        {
            let mut fb = board.display.fb();
            suite::tap_anywhere(&mut fb);
        }
        info!("TEST touch_detect: RUNNING");
        let detected = common::wait_tap(&mut board, TAP_TIMEOUT).await.is_some();
        record(&mut results, &mut n, "touch_detect", detected);
    }

    // touch_accuracy: a tap on each ring, and how far it landed from the middle.
    {
        let rounds = suite::ACCURACY_TARGETS.len();
        let mut within = 0;
        for round in 0..rounds {
            let target = suite::ACCURACY_TARGETS[round];
            info!("TEST touch_accuracy: RUNNING round {}", round + 1);
            {
                let mut fb = board.display.fb();
                suite::tap_ring(&mut fb, round);
            }
            match common::wait_tap(&mut board, TAP_TIMEOUT).await {
                Some(tap) => {
                    let off = common::distance((target.x, target.y), tap);
                    info!(
                        "TEST touch_accuracy: round {} target=({},{}) tap=({},{}) off={} px",
                        round + 1,
                        target.x,
                        target.y,
                        tap.0,
                        tap.1,
                        off
                    );
                    {
                        let mut fb = board.display.fb();
                        tap_mark(&mut fb, Point::new(tap.0, tap.1));
                    }
                    Timer::after(Duration::from_millis(700)).await;
                    if off <= suite::ACCURACY_LIMIT_PX {
                        within += 1;
                    }
                }
                None => error!(
                    "TEST touch_accuracy: round {} no tap within {} s",
                    round + 1,
                    suite::TAP_TIMEOUT_SECS
                ),
            }
        }
        record(&mut results, &mut n, "touch_accuracy", within == rounds);
    }

    // touch_corners: a tap on each corner's ring.
    {
        let corners = suite::CORNERS.len();
        let mut within = 0;
        for index in 0..corners {
            let (name, target) = suite::CORNERS[index];
            info!("TEST touch_corners: RUNNING {} {}", index + 1, name);
            {
                let mut fb = board.display.fb();
                suite::tap_corner(&mut fb, index);
            }
            match common::wait_tap(&mut board, TAP_TIMEOUT).await {
                Some(tap) => {
                    let off = common::distance((target.x, target.y), tap);
                    info!(
                        "TEST touch_corners: {} target=({},{}) tap=({},{}) off={} px",
                        name, target.x, target.y, tap.0, tap.1, off
                    );
                    {
                        let mut fb = board.display.fb();
                        tap_mark(&mut fb, Point::new(tap.0, tap.1));
                    }
                    Timer::after(Duration::from_millis(700)).await;
                    if off <= suite::CORNER_LIMIT_PX {
                        within += 1;
                    }
                }
                None => error!(
                    "TEST touch_corners: {} no tap within {} s",
                    name,
                    suite::TAP_TIMEOUT_SECS
                ),
            }
        }
        record(&mut results, &mut n, "touch_corners", within == corners);
    }

    // ── Summary ─────────────────────────────────────────────────────

    let rows: [(&str, bool); MAX_TESTS] =
        core::array::from_fn(|i| (results[i].name, results[i].passed));
    let passed = results[..n].iter().filter(|v| v.passed).count();
    {
        let mut fb = board.display.fb();
        suite::outcome(&mut fb, passed, n, &rows[..n]);
    }

    info!("SUMMARY: {}/{} passed", passed, n);
    if passed == n {
        info!("ALL TESTS PASSED");
    }
}
