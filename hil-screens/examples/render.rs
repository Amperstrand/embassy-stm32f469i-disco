//! Draws the screens the firmware shows and writes each as a PPM image under
//! `hil-screens/target/screens/` — a look at a screen without a board.
//!
//! `cargo run -p hil-screens --features std --example render`

use embedded_graphics::prelude::*;
use hil_screens::{calib, defects, sink::PanelSink, suite, tap_mark};

fn main() {
    let dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("target/screens");
    std::fs::create_dir_all(&dir).expect("the screens directory");
    let mut shown = 0;

    let mut show = |name: &str, p: &PanelSink| {
        let path = dir.join(format!("{name}.ppm"));
        p.to_ppm(&path).expect("a PPM");
        println!("{}", path.display());
        shown += 1;
    };

    let list: Vec<(&str, bool)> = (0..39)
        .map(|i| {
            let names = [
                "GPIO Input PA0",
                "LED Green (PG6)",
                "SDRAM Data Bus",
                "LTDC Lane Order",
                "Display Solid Red",
                "DMA Repeated 10x",
                "UART fmt::Write",
                "Touch Demo 30s",
            ];
            (names[i % names.len()], i != 7)
        })
        .collect();

    let mut p = PanelSink::new();
    calib::calibration_card(&mut p, 0);
    show("00-calibration-portrait", &p);

    let mut p = PanelSink::sized(800, 480);
    calib::calibration_card(&mut p, 1);
    show("00-calibration-landscape", &p);

    // The defect cards the camera bench judges (`tools/panel-cam/opticalhil.py`):
    // what the firmware shows and what the same drawing gives on the host.
    for (name, kind) in defects::SEQUENCE {
        let mut p = PanelSink::sized(800, 480);
        defects::draw(&mut p, kind, 0);
        show(&format!("10-defect-{name}"), &p);
    }
    let mut p = PanelSink::sized(800, 480);
    defects::qr_card(&mut p, &defects::QR_GOOD, 8);
    show("10-defect-qrgood", &p);
    let mut p = PanelSink::sized(800, 480);
    defects::qr_card(&mut p, &defects::QR_CORRUPT, 8);
    show("10-defect-qrcorrupt", &p);

    let mut p = PanelSink::new();
    suite::visual_round_intro(&mut p);
    show("01-visual-round-intro", &p);

    for (i, q) in suite::QUESTIONS.iter().enumerate() {
        let mut p = PanelSink::new();
        suite::pattern(&mut p, q.pattern);
        suite::ask_question(&mut p, i);
        show(&format!("02-question-{}-{}", i + 1, q.name), &p);
    }

    let mut p = PanelSink::new();
    suite::pattern(&mut p, suite::Pattern::ColourBars);
    show("02b-colour-bars", &p);

    let mut p = PanelSink::new();
    suite::pattern_verdict(&mut p, "Display Solid Red");
    show("03-pattern-verdict", &p);

    let mut p = PanelSink::new();
    suite::touch_demo_intro(&mut p);
    show("04-touch-demo-intro", &p);

    let mut p = PanelSink::new();
    suite::touch_demo_screen(&mut p, 12, 30);
    show("05-touch-demo-screen", &p);

    let mut p = PanelSink::new();
    suite::tap_anywhere(&mut p);
    show("06-tap-anywhere", &p);

    let mut p = PanelSink::new();
    suite::tap_ring(&mut p, 1);
    tap_mark(&mut p, suite::ACCURACY_TARGETS[1] + Point::new(6, -9));
    show("07-tap-ring-with-a-mark", &p);

    let mut p = PanelSink::new();
    suite::tap_corner(&mut p, 0);
    show("08-tap-corner", &p);

    let mut p = PanelSink::new();
    suite::suite_results(
        &mut p,
        "Phase 2",
        "Display + SDRAM complete",
        "UART Init",
        &list,
        12,
        0,
    );
    show("09-results", &p);

    let mut p = PanelSink::new();
    suite::outcome(&mut p, 6, 8, &list[..8]);
    show("10-outcome", &p);

    let mut panel = hil_screens::sink::PanelSink::new();
    for name in hil_screens::bench::CARDS {
        hil_screens::bench::draw(&mut panel, name);
        show(&format!("bench-{name}"), &panel);
    }

    println!("{shown} screens");
}
