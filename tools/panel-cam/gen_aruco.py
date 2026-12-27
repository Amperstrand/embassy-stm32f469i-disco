#!/usr/bin/env python3
"""gen_aruco — the calibration card's markers as a Rust table.

    python3 gen_aruco.py > ../../hil-screens/src/aruco_bits.rs

The bits are OpenCV's own (`cv2.aruco.DICT_4X4_50`), read back from the image
`cv2.aruco.generateImageMarker` draws, so the panel draws what
`cv2.aruco.ArucoDetector` decodes and no bit-order convention is copied by hand.
"""

import sys

import cv2
import numpy as np

DICTIONARY = cv2.aruco.DICT_4X4_50


def bits():
    """Every marker of the dictionary: `bits[id]` is four rows of four, True where white."""
    d = cv2.aruco.getPredefinedDictionary(DICTIONARY)
    out = []
    for id_ in range(50):
        image = cv2.aruco.generateImageMarker(d, id_, 6, borderBits=1)
        inner = image[1:5, 1:5]
        if not set(np.unique(inner)) <= {0, 255}:
            raise SystemExit(f"marker {id_} is not two-valued")
        out.append([[bool(v) for v in row] for row in inner == 255])
    return out


def rust(table):
    rows = ",\n".join(
        "    [" + ", ".join("[" + ", ".join("true" if c else "false" for c in row) + "]" for row in m) + "]"
        for m in table
    )
    return f"""//! The cells of the calibration card's markers, as OpenCV draws them.
//!
//! Written by `tools/panel-cam/gen_aruco.py` from `cv2.aruco.DICT_4X4_50`; do not
//! edit. `BITS[id]` is the marker's 4x4 data cells, top row first and left to
//! right, `true` where the cell is white. Around them every marker has a black
//! border one cell wide, and needs a white quiet zone one cell wide beyond that.

/// Markers in the dictionary: ids 0 to 49.
pub const IDS: usize = 50;

/// Every marker's data cells.
pub const BITS: [[[bool; 4]; 4]; IDS] = [
{rows},
];
"""


def main(argv=None):
    table = bits()
    decoded = cv2.aruco.ArucoDetector(
        cv2.aruco.getPredefinedDictionary(DICTIONARY), cv2.aruco.DetectorParameters()
    )
    bad = []
    for id_, marker in enumerate(table):
        # what the panel will draw: the cells at 8 px, a white quiet zone of two cells
        cells = [[False] * 6 for _ in range(6)]
        for i in range(4):
            for j in range(4):
                cells[i + 1][j + 1] = marker[i][j]
        image = np.repeat(np.repeat(np.array(cells, dtype=np.uint8) * 255, 8, 0), 8, 1)
        image = cv2.copyMakeBorder(image, 16, 16, 16, 16, cv2.BORDER_CONSTANT, value=255)
        _, ids, _ = decoded.detectMarkers(image)
        if ids is None or int(ids.ravel()[0]) != id_:
            bad.append(id_)
    if bad:
        raise SystemExit(f"markers {bad} do not decode to their own id")
    text = rust(table)
    args = sys.argv[1:] if argv is None else argv
    if args:
        open(args[0], "w").write(text)
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
