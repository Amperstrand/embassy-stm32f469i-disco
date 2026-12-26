//! The cells of the calibration card's markers, as OpenCV draws them.
//!
//! Written by `tools/panel-cam/gen_aruco.py` from `cv2.aruco.DICT_4X4_50`; do not
//! edit. `BITS[id]` is the marker's 4x4 data cells, top row first and left to
//! right, `true` where the cell is white. Around them every marker has a black
//! border one cell wide, and needs a white quiet zone one cell wide beyond that.

/// Markers in the dictionary: ids 0 to 49.
pub const IDS: usize = 50;

/// Every marker's data cells.
pub const BITS: [[[bool; 4]; 4]; IDS] = [
    [
        [true, false, true, true],
        [false, true, false, true],
        [false, false, true, true],
        [false, false, true, false],
    ],
    [
        [false, false, false, false],
        [true, true, true, true],
        [true, false, false, true],
        [true, false, true, false],
    ],
    [
        [false, false, true, true],
        [false, false, true, true],
        [false, false, true, false],
        [true, true, false, true],
    ],
    [
        [true, false, false, true],
        [true, false, false, true],
        [false, true, false, false],
        [false, true, true, false],
    ],
    [
        [false, true, false, true],
        [false, true, false, false],
        [true, false, false, true],
        [true, true, true, false],
    ],
    [
        [false, true, true, true],
        [true, false, false, true],
        [true, true, false, false],
        [true, true, false, true],
    ],
    [
        [true, false, false, true],
        [true, true, true, false],
        [false, false, true, false],
        [true, true, true, false],
    ],
    [
        [true, true, false, false],
        [false, true, false, false],
        [true, true, true, true],
        [false, false, true, false],
    ],
    [
        [true, true, true, true],
        [true, true, true, false],
        [true, true, false, true],
        [true, false, true, false],
    ],
    [
        [true, true, false, false],
        [true, true, true, true],
        [false, true, false, true],
        [false, true, true, false],
    ],
    [
        [true, true, true, true],
        [true, false, false, true],
        [true, false, false, true],
        [false, false, false, true],
    ],
    [
        [false, false, false, true],
        [false, false, false, true],
        [true, false, true, false],
        [false, true, true, true],
    ],
    [
        [false, false, false, false],
        [true, true, true, false],
        [true, false, true, true],
        [false, true, true, true],
    ],
    [
        [false, false, true, false],
        [true, false, true, false],
        [false, false, false, false],
        [true, true, true, true],
    ],
    [
        [false, false, true, false],
        [false, true, false, false],
        [true, false, true, true],
        [false, false, false, true],
    ],
    [
        [false, false, true, false],
        [false, true, true, false],
        [false, false, true, true],
        [true, true, true, false],
    ],
    [
        [false, true, false, false],
        [false, true, true, false],
        [false, true, true, false],
        [false, true, false, true],
    ],
    [
        [false, true, true, false],
        [false, true, true, false],
        [false, false, false, false],
        [false, false, false, false],
    ],
    [
        [false, true, true, false],
        [true, true, false, false],
        [false, true, false, true],
        [true, true, true, false],
    ],
    [
        [false, true, true, true],
        [false, true, true, false],
        [true, false, true, false],
        [true, true, true, true],
    ],
    [
        [true, false, false, false],
        [false, true, true, false],
        [true, false, false, false],
        [true, false, true, true],
    ],
    [
        [true, false, true, true],
        [false, false, false, false],
        [false, false, true, false],
        [true, false, true, true],
    ],
    [
        [true, true, false, false],
        [true, true, false, false],
        [true, true, false, true],
        [false, true, false, true],
    ],
    [
        [true, true, false, true],
        [true, true, false, true],
        [true, false, false, false],
        [false, false, true, false],
    ],
    [
        [true, true, true, true],
        [true, true, true, false],
        [false, true, false, false],
        [false, true, true, true],
    ],
    [
        [true, false, false, true],
        [false, true, false, false],
        [false, true, true, true],
        [false, false, false, true],
    ],
    [
        [true, false, true, false],
        [true, true, false, false],
        [true, true, true, false],
        [false, true, false, false],
    ],
    [
        [true, false, true, false],
        [false, true, false, true],
        [false, true, false, true],
        [false, true, false, false],
    ],
    [
        [false, false, true, false],
        [false, false, false, true],
        [false, false, true, false],
        [false, false, true, true],
    ],
    [
        [false, false, true, true],
        [false, true, false, false],
        [false, true, true, false],
        [true, true, true, true],
    ],
    [
        [false, true, false, false],
        [false, true, false, false],
        [false, false, false, true],
        [false, true, false, true],
    ],
    [
        [false, true, false, true],
        [false, true, true, true],
        [true, false, true, true],
        [false, false, true, false],
    ],
    [
        [true, false, false, true],
        [true, true, true, false],
        [true, true, false, false],
        [true, true, true, true],
    ],
    [
        [true, true, true, true],
        [false, false, false, false],
        [true, true, false, false],
        [true, false, true, true],
    ],
    [
        [false, false, false, false],
        [true, false, false, false],
        [true, false, true, false],
        [true, true, true, false],
    ],
    [
        [false, false, false, false],
        [true, false, false, true],
        [false, false, true, false],
        [true, false, false, true],
    ],
    [
        [false, false, false, true],
        [true, false, false, false],
        [false, true, true, true],
        [false, true, false, true],
    ],
    [
        [false, false, false, false],
        [false, true, false, false],
        [true, true, true, true],
        [true, true, true, true],
    ],
    [
        [false, false, false, false],
        [true, true, false, true],
        [true, true, true, true],
        [false, true, true, false],
    ],
    [
        [false, false, false, true],
        [true, true, false, false],
        [false, true, false, true],
        [true, false, true, false],
    ],
    [
        [false, false, false, true],
        [false, true, true, true],
        [false, false, false, true],
        [true, false, false, false],
    ],
    [
        [false, false, true, false],
        [true, false, true, false],
        [false, false, true, false],
        [true, false, false, false],
    ],
    [
        [false, false, true, true],
        [false, false, true, false],
        [true, false, false, false],
        [true, true, false, false],
    ],
    [
        [false, false, true, true],
        [true, false, false, false],
        [true, false, true, true],
        [false, false, true, false],
    ],
    [
        [false, false, true, false],
        [false, true, false, false],
        [true, true, true, false],
        [true, false, false, false],
    ],
    [
        [false, false, true, false],
        [true, true, true, false],
        [true, true, true, false],
        [true, false, true, true],
    ],
    [
        [false, false, true, false],
        [true, true, false, true],
        [false, false, true, true],
        [true, true, true, true],
    ],
    [
        [false, true, false, false],
        [true, false, true, true],
        [false, true, true, false],
        [false, true, false, false],
    ],
    [
        [false, true, false, true],
        [false, false, false, false],
        [false, false, true, false],
        [true, true, true, false],
    ],
    [
        [false, true, false, true],
        [false, false, false, false],
        [false, false, false, true],
        [false, false, true, true],
    ],
];
