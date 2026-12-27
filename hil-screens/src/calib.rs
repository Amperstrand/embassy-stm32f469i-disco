//! The calibration card: the one screen the camera bench reads its rig from.
//!
//! A rig says where the panel is in a photograph. The first ones were read from
//! the white and black cards and the edges card's outer line — three screens,
//! fitted line by line on the host, and blind to whether the camera had moved
//! since. This card carries its own reference points: four ArUco markers in the
//! corners, one more in the middle that names the run. `tools/panel-cam/
//! panelrig.py` finds them with OpenCV (`cv2.aruco.ArucoDetector`) and solves
//! the panel-to-photograph homography from their corners, so every measure is
//! taken in panel pixels, and a photograph from another run, a camera that has
//! drifted or zoomed, or a panel seen the wrong way round is told by the
//! markers instead of guessed at.
//!
//! # The layout
//!
//! Drawn in a frame that follows the panel: `along` is the long way (800 px),
//! `across` the short (480). In portrait `x` is `across` and `y` is `along`; in
//! landscape the other way round.
//!
//! | Where (`along`, `across`) | What | Read by the host as |
//! |---|---|---|
//! | markers 0, 1, 2, 3 in the corners, 24 px in | top-left, top-right, bottom-right, bottom-left | the homography; their order tells a turned or mirrored panel |
//! | marker `16 + run % 34`, at (526, 198) | the run's name | a photograph of another run does not show the id asked for |
//! | 170..490 × 20..100 | 16 grey patches, codes 0, 17, … 255 | exposure: the ends clipped, the steps told apart |
//! | 170..490 × 120..200 | white, red, green, blue, cyan, magenta, yellow, black | the channel order |
//! | 170..490 × 220..300 | gratings of 2, 4, 8 and 16 px | focus, at four pitches |
//! | 170..490 × 320..400 | a 2-px checkerboard | the finest pixels the camera tells apart |
//!
//! Each marker is a black square of 84 px (six cells of 14) inside a white
//! quiet zone one cell wide. The background is grey 40, so the whole panel is
//! lit and a photograph shows all of it.
//!
//! The strips start 48 px beyond the corner markers' quiet zones. The first card
//! had them 2 px beyond, and on the bench the camera's bloom from the marker's
//! white ring lit the grey ramp's black patch to 128 where the next patch, of
//! code 17, read 93: a patch is no reference with something bright beside it.

use embedded_graphics::{
    draw_target::DrawTarget,
    pixelcolor::{Rgb888, RgbColor},
    prelude::{Point, Primitive, Size},
    primitives::{PrimitiveStyle, Rectangle},
    Drawable,
};

use crate::aruco_bits;

/// A marker cell, in panel pixels; the quiet zone is one cell.
pub const CELL: i32 = 14;

/// From the panel's edge to the corner markers' black squares.
pub const MARGIN: i32 = 24;

/// The corner markers: top-left, top-right, bottom-right, bottom-left.
pub const CORNER_IDS: [u8; 4] = [0, 1, 2, 3];

/// The run marker's first id; a run of `n` shows `RUN_ID + n % RUN_IDS`.
pub const RUN_ID: u8 = 16;

/// How many runs the marker can tell apart (the dictionary has fifty ids).
pub const RUN_IDS: u8 = 34;

/// The card's background.
pub const BACKGROUND: Rgb888 = Rgb888::new(40, 40, 40);

/// The grey patches' codes.
pub const GREYS: [u8; 16] = [
    0, 17, 34, 51, 68, 85, 102, 119, 136, 153, 170, 187, 204, 221, 238, 255,
];

/// The colour bars, in the order drawn.
pub const BARS: [Rgb888; 8] = [
    Rgb888::WHITE,
    Rgb888::RED,
    Rgb888::GREEN,
    Rgb888::BLUE,
    Rgb888::CYAN,
    Rgb888::MAGENTA,
    Rgb888::YELLOW,
    Rgb888::BLACK,
];

/// The gratings' pitches, in the order drawn.
pub const PITCHES: [i32; 4] = [2, 4, 8, 16];

/// Where along the card the four strips start.
pub const STRIP_AT: i32 = 170;

/// How long each of the four strips is.
pub const STRIP_LEN: i32 = 320;

/// The run marker's id for a run.
pub const fn run_marker_id(run: u8) -> u8 {
    RUN_ID + run % RUN_IDS
}

fn fill<D: DrawTarget<Color = Rgb888>>(fb: &mut D, x: i32, y: i32, w: i32, h: i32, c: Rgb888) {
    Rectangle::new(Point::new(x, y), Size::new(w as u32, h as u32))
        .into_styled(PrimitiveStyle::with_fill(c))
        .draw(fb)
        .ok();
}

/// Draws marker `id` with the top-left corner of its black square at `(x, y)`:
/// six cells of [`CELL`] in the square, a white quiet zone one cell wide
/// around it. 112 px square in all.
pub fn stamp<D: DrawTarget<Color = Rgb888>>(fb: &mut D, id: u8, x: i32, y: i32) {
    let bits = aruco_bits::BITS[id as usize];
    for i in 0..8 {
        for j in 0..8 {
            // The quiet zone (the outer ring of cells) is white; the border black.
            let white = match (i, j) {
                (2..=5, 2..=5) => bits[(i - 2) as usize][(j - 2) as usize],
                (1..=6, 1..=6) => false,
                _ => true,
            };
            fill(
                fb,
                x + (j - 1) * CELL,
                y + (i - 1) * CELL,
                CELL,
                CELL,
                if white { Rgb888::WHITE } else { Rgb888::BLACK },
            );
        }
    }
}

/// The centre of a marker whose black square's corner is `(x, y)`.
pub fn marker_centre(x: i32, y: i32) -> Point {
    Point::new(x + 3 * CELL, y + 3 * CELL)
}

/// Where the corner markers' black squares go on a panel of `width` by
/// `height`, in the order of [`CORNER_IDS`].
pub fn corner_positions(width: i32, height: i32) -> [Point; 4] {
    let side = 6 * CELL;
    let (far_x, far_y) = (width - MARGIN - side, height - MARGIN - side);
    [
        Point::new(MARGIN, MARGIN),
        Point::new(far_x, MARGIN),
        Point::new(far_x, far_y),
        Point::new(MARGIN, far_y),
    ]
}

/// The run marker's black square, top-left corner, on a panel of `width` by
/// `height`.
pub fn run_position(width: i32, height: i32) -> Point {
    let (along, across) = (526, 198);
    if width <= height {
        Point::new(across, along)
    } else {
        Point::new(along, across)
    }
}

/// Draws the calibration card for run `run`: the layout of the module's table,
/// turned with the target, which the firmware draws to the panel and the host
/// draws into a [`PanelSink`](crate::sink::PanelSink) of either shape.
pub fn calibration_card<D: DrawTarget<Color = Rgb888>>(fb: &mut D, run: u8) {
    let size = fb.bounding_box().size;
    let (width, height) = (size.width as i32, size.height as i32);
    let landscape = width > height;

    fill(fb, 0, 0, width, height, BACKGROUND);

    for (id, p) in CORNER_IDS.iter().zip(corner_positions(width, height)) {
        stamp(fb, *id, p.x, p.y);
    }
    let run_at = run_position(width, height);
    stamp(fb, run_marker_id(run), run_at.x, run_at.y);

    // A rectangle of the layout: `along` first, then `across`.
    let mut rect = |along: i32, across: i32, len: i32, breadth: i32, c: Rgb888| {
        let (x, y, w, h) = if landscape {
            (along, across, len, breadth)
        } else {
            (across, along, breadth, len)
        };
        fill(fb, x, y, w, h, c);
    };

    for (i, code) in GREYS.iter().enumerate() {
        let c = Rgb888::new(*code, *code, *code);
        rect(STRIP_AT + 20 * i as i32, 20, 20, 80, c);
    }
    for (i, c) in BARS.iter().enumerate() {
        rect(STRIP_AT + 40 * i as i32, 120, 40, 80, *c);
    }
    for (k, pitch) in PITCHES.iter().enumerate() {
        let (base, half) = (STRIP_AT + 80 * k as i32, pitch / 2);
        for line in 0..(80 / half) {
            let c = if line % 2 == 0 {
                Rgb888::WHITE
            } else {
                Rgb888::BLACK
            };
            rect(base + line * half, 220, half, 80, c);
        }
    }
    for along in (STRIP_AT..STRIP_AT + STRIP_LEN).step_by(2) {
        for across in (320..400).step_by(2) {
            let c = if ((along / 2) + (across / 2)) % 2 == 0 {
                Rgb888::WHITE
            } else {
                Rgb888::BLACK
            };
            rect(along, across, 2, 2, c);
        }
    }
}
