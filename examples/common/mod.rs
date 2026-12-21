//! The touch helpers the interactive examples share.
//!
//! None of them draws. A screen is drawn once, by `hil-screens`, before one
//! of these is awaited: the first board run of 2026-12-21 flickered because a
//! prompt was cleared and redrawn inside a polling loop.

// Compiled once per example, and each example uses a different subset.
#![allow(dead_code)]

use defmt::info;
use embassy_stm32f469i_disco::Board;
use embassy_time::{Duration, Instant, Timer};
use embedded_graphics::prelude::*;

/// How often the loops read the touch controller.
const POLL: Duration = Duration::from_millis(20);
/// Polls in a row with no touch before a finger counts as lifted.
const QUIET_POLLS: u32 = 3;

/// Where the panel reads a touch, if it reads one. A read error counts as none.
fn touching(board: &mut Board) -> Option<(i32, i32)> {
    match board.touch.get_touch() {
        Ok(Some(pt)) => Some((pt.x as i32, pt.y as i32)),
        _ => None,
    }
}

/// Waits until the panel has read no touch for a few polls in a row: a finger
/// still down from the last screen is not this screen's tap.
pub async fn wait_finger_off(board: &mut Board) {
    let mut quiet = 0;
    loop {
        quiet = if touching(board).is_some() {
            0
        } else {
            quiet + 1
        };
        if quiet >= QUIET_POLLS {
            return;
        }
        Timer::after(POLL).await;
    }
}

/// One tap: the mean of every place the panel read the finger while it was
/// down, or `None` if none came within `timeout`. Waits first for any finger
/// from before to lift.
pub async fn wait_tap(board: &mut Board, timeout: Duration) -> Option<(i32, i32)> {
    let deadline = Instant::now() + timeout;
    wait_finger_off(board).await;
    loop {
        if Instant::now() >= deadline {
            return None;
        }
        if let Some((x, y)) = touching(board) {
            let (mut sx, mut sy, mut n) = (x as i64, y as i64, 1i64);
            loop {
                Timer::after(POLL).await;
                match touching(board) {
                    Some((x, y)) => {
                        sx += x as i64;
                        sy += y as i64;
                        n += 1;
                    }
                    None => break,
                }
            }
            info!("tap: {} samples", n);
            return Some(((sx / n) as i32, (sy / n) as i32));
        }
        Timer::after(POLL).await;
    }
}

/// YES or NO: waits for a touch inside a button, then for the finger to lift.
/// `true` for YES.
pub async fn wait_yes_no(board: &mut Board) -> bool {
    loop {
        if let Some((x, y)) = touching(board) {
            let p = Point::new(x, y);
            let yes = hil_screens::YES.contains(p);
            if yes || hil_screens::NO.contains(p) {
                wait_finger_off(board).await;
                return yes;
            }
        }
        Timer::after(POLL).await;
    }
}

/// A touch anywhere or the USER button, and then its release.
pub async fn wait_touch_or_button(board: &mut Board) {
    loop {
        if board.user_button.0.is_high() || touching(board).is_some() {
            break;
        }
        Timer::after(POLL).await;
    }
    loop {
        if !board.user_button.0.is_high() && touching(board).is_none() {
            return;
        }
        Timer::after(POLL).await;
    }
}

/// The distance in pixels between two points of the panel.
pub fn distance(a: (i32, i32), b: (i32, i32)) -> i32 {
    let dx = a.0 - b.0;
    let dy = a.1 - b.1;
    let n = dx * dx + dy * dy;
    let mut x = n;
    let mut y = (x + 1) / 2;
    while y < x {
        x = y;
        y = (x + n / x) / 2;
    }
    x
}

pub mod bench;

pub mod qr_matrices;
