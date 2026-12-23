# Known Issues

This document consolidates hardware-specific known issues for the STM32F469I-DISCO board. These issues affect both the sync BSP ([stm32f469i-disc](https://github.com/Amperstrand/stm32f469i-disc)) and this async BSP ([embassy-stm32f469i-disco](https://github.com/Amperstrand/embassy-stm32f469i-disco)).

## DCS reads in video mode moved the panel's picture (fixed 2026-12-21)

**What was seen.** With a camera on the panel: a program that reads the
panel over DSI while video is running comes back, now and then, with every
line displaced and its colours rotated — red as green, green as blue — and
stays so. The nt35510 crate's board sample, whose first step is five reads,
showed it; this package's own examples never read at runtime and never did.

**Numbers, from photographs of the same drawn screen** (`docs/evidence/`):

| What the program did | Picture |
| --- | --- |
| Nothing, for a minute | true at 7, 15, 25, 40, 60 s |
| One read | true, 1 of 1 |
| Five reads in a burst | **moved, 3 of 4 runs** (at the first burst, each time it did) |
| Two hundred reads | moved at +15 s, still at +40 s |
| Touch polling for 15 s; a redraw | true |

**What it is not.** The framebuffer read back over the probe was
byte-for-byte the drawn screen; every LTDC and DSI-host register the chip
reads back was the same in the wrong state as in the right one (the CPU's
read: VMCR `0xbf02`, VPCR `0x1e0`, VVACR `0x320` — a read through the
debug port returns only the low byte of these, so read them from the
firmware); and so were the panel's own registers read over DSI (MADCTL,
CASET `0000 01df`, RASET `0000 031f`, COLMOD `77`). The displacement grows
with the row and the colours are rotated by one byte: the panel has lost
the stream's byte alignment. A software reset of the panel and its
initialisation again do not undo it; stopping and starting the DSI host
does.

**The reference.** ST's board file for this board (`BSP_LCD_InitEx`,
[32f469idiscovery-bsp](https://github.com/STMicroelectronics/32f469idiscovery-bsp))
starts the host in command mode, **reads the panel's ID before any video
runs**, hardware-resets the panel, and only then starts video and
initialises the panel. It never reads in video mode.

**The fix.** This package does read in video mode (`detect_panel`), and so
may a program, so `DsiHostAdapter::read` stops and starts the DSI host
after every read, success or not. With it: eight bursts of five reads,
photographed after each, true every time; two hundred reads, true at +15,
+25 and +40 s; the sample's tour through its first four steps, true at each
of the eight holds photographed (the rest were lost to the camera that day).

**Not proven.** Why the turn-around misaligns the panel (a configuration
that makes reads safe in video mode without the restart was not found), and
that a read can never move the picture *between* the read and the restart.

## DSI Panel Auto-Detection

**Issue:** DSI reads may fail during panel auto-detection (3/3 retries).

**Workaround:** Skip the probe and name a known panel. Each BSP has a hint type
called `BoardHint`; they are not the same type and do not offer the same variants:

```rust
// Async BSP (this crate): BoardHint::Auto | ForceNt35510 | ForceOtm8009a
let mut board = Board::try_new(p, BoardHint::ForceNt35510).expect("board init");

// Sync BSP (stm32f469i-disc): lcd::BoardHint has ForceNt35510 and Auto, and no
// hint that forces the OTM8009A
let (mut display, _controller, _orientation) = lcd::init_display_full(
    dp.DSI,
    dp.LTDC,
    dp.DMA2D,
    &mut rcc,
    &mut delay,
    lcd::BoardHint::ForceNt35510,
    lcd::DisplayOrientation::Portrait,
);
```

The two `Auto`s do not mean the same thing. In this crate `Auto` is the DSI
probe itself, falling back to the NT35510 when it fails. On the sync BSP `Auto`
asks the FT6X06 touch controller over I2C before any DSI read is attempted, and
needs that BSP's `touch` feature.

## FT6X06 Phantom Touches

**Issue:** The FT6X06 touch controller reports phantom touches at screen edges.

**Workaround:** Filter edge touches with a margin:

```rust
const MARGIN: u16 = 3;
if point.x < MARGIN || point.x > (FB_WIDTH - MARGIN) || 
   point.y < MARGIN || point.y > (FB_HEIGHT - MARGIN) {
    // Ignore phantom touch
}
```

Consumers must apply this filter themselves.

## probe-rs USB Timing

**Issue:** probe-rs halts the CPU periodically for RTT reads, breaking USB timing and causing enumeration failures.

**Workaround:** Use `st-flash` instead of `probe-rs` for USB CDC testing:

```bash
# Build USB test
cargo build --release --example test_usb_cdc_stress --target thumbv7em-none-eabihf

# Flash with st-flash (NOT probe-rs)
st-flash write target/thumbv7em-none-eabihf/release/examples/test_usb_cdc_stress.bin 0x08000000

# Connect USB cable and test
python3 tests/usb_cdc_stress.py --port /dev/ttyACM0
```

See [USB-GUIDE.md](USB-GUIDE.md) for full USB CDC setup instructions.

## SDIO

**Status:** Not tested on this board.

The `sdio_raw_test` example that this section once named does not exist in this tree (an AGENTS.md architecture map listed it; it never landed). SDIO is out of scope for the primary wallet use case.

## DCS reads in video mode moved the panel's picture (fixed 2026-12-21)

**Issue:** a DCS read issued while the DSI host streamed video mode moved the panel's picture. Found and fixed on 2026-12-21 by the bench scripts that became `tools/panel-cam` ("The tooling moved here from the bench scripts that found the DCS read fault on 2026-12-21" — [docs/panel-cam.md](panel-cam.md)); the safe-read analysis is §2 of the display research ([docs/research/2026-12-21-display-testing-ecosystems.md](research/2026-12-21-display-testing-ecosystems.md)).

**Workaround:** reads belong at boot, before the video stream starts, or wrapped in stop-video → read → restart.

## Related Documentation

- [USB Guide](USB-GUIDE.md) - USB OTG FS setup and CDC-ACM
- [Hardware Test Plan](HARDWARE-TEST-PLAN.md) - Test procedures
- [Pin Consumption](PIN-CONSUMPTION.md) - Which pins SDRAM consumes
- [Clock Configurations](CLOCK-Configurations.md) - PLL settings for different use cases
