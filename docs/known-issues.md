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

**What the reference manual says, and what it does not** (RM0386 §18.9.4).
MRD_TIME is the time a read may take, in lane byte clock cycles, and is used
"to determine if there is time to complete a read command in a BLLP period"; a
read that does not fit is "dispatched on the last line of a frame", and then
"the video transmission must be stopped during this period". This package, like
ST's board file, leaves MRD_TIME at 0. What the host does with no time at all
for a read, the manual does not say: the restart after each read is what the
camera showed to work, not a consequence the manual states.

**Where it was found and analysed:** the bench scripts that became
[`tools/panel-cam`](../tools/panel-cam), on 2026-12-21; the ways other
ecosystems check a DSI link are §2 of
[the display research](research/2026-12-21-display-testing-ecosystems.md).

## DSI Panel Auto-Detection

**Issue:** DSI reads failed during panel auto-detection (3/3 retries) until
2026-12-23. The causes and the fixes are in `AGENTS.md`, "DSI Probe Reads".

**State:** on the board the probe under `BoardHint::Auto` detects the panel by a
read — `hw_diag` asserts it (`PANELDET probed=true controller=NT35510`). What the
probe answered is `Board::panel_detection()`: `Probed(..)`, `FellBack { .. }` or
`Forced(..)`. A fallback is no longer silent.

**To skip the probe anyway** — a board whose panel is known, or a host that must
not read in video mode: use `BoardHint::ForceNt35510` or `BoardHint::ForceOtm8009a`.

```rust
// The Board facade: display, touch, LEDs, button and the boot BIST in one call
let mut board = Board::try_new(p, BoardHint::ForceNt35510).expect("board init");

// DisplayCtrl directly, with the SDRAM as the framebuffer
let mut sdram = embassy_stm32f469i_disco::sdram_init!(p);
let framebuffer = sdram.into_bytes();
let mut display = embassy_stm32f469i_disco::DisplayCtrl::try_new(
    framebuffer,
    p.LTDC,
    p.DSIHOST,
    p.PJ2, // the panel's tear-effect line
    p.PH7, // the panel's reset
    BoardHint::ForceNt35510,
)
.expect("display init");
```

## The Tearing-Effect Input Is Wired and Not Read

**State:** `DisplayCtrl::try_new` — and so `Board::try_new` — takes PJ2, the DSI
host's tearing-effect input (AF13), and the panel is told to send a pulse at
each vertical blank (`TEEON`, in the `nt35510` crate). The host is never told to
listen to the pin: `DSI_WCFGR.TESRC` is written nowhere in this package, and its
reset value is the DSI link (RM0386, DSI_WCFGR: "0: DSI Link, 1: External pin").

**What it means:** nothing here waits for the panel's blank by that line. The
back buffer's swap waits by the LTDC's own reload at vertical blanking
(`DisplayCtrl::swap_buffers`), which needs no tearing-effect line.

**If a redraw is ever synchronised to the panel:** set `TESRC` to the pin — only
while the host is stopped; the manual says the bit "must only be changed when
DSI Host is stopped (DSI_CR.EN = 0)" — and read the wrapper's tearing-effect
flag. Not done, not run. (ES0321 Rev 14, §2.8.1, asks for the pin and not the
link; its failure needs the Adapted Command mode and the tearing-effect
interrupt, neither of which this package uses.)

## The Flash Accelerator Is Off After `init`

**State:** `embassy_stm32::init` sets the flash latency for its clock with a write of the
whole of `FLASH_ACR`, which zeroes the rest of the register: the prefetch, the instruction
cache and the data cache (embassy-stm32 0.6.0, `src/rcc/f247.rs`, every F2, F4 and F7; its
`main` the same, 2026-12-24). On the board the register read `0x00000005` after `init`: five
wait states at 180 MHz, and nothing else. ST's own HAL turns the three on in `HAL_Init`, each
behind a constant whose template value is `1U`, and sets the latency through a write of the
register's first byte, which leaves them alone — so on this chip the accelerator is the
maker's default.

**What it means:** every fetch from flash waits the full latency. Measured on the same
code, the microphone decimator of `pdm-cic` with its reader: busy a quarter of the core with
the accelerator off, a sixth with it on; each FIR output 950 cycles, then 630. The core's
cycle counter read 180 MHz either way.

**Workaround — now the package's way:** [`init`](../src/lib.rs), which is
`embassy_stm32::init` and then [`flash_accelerator_on`](../src/flash.rs). Every example and
every on-target test starts through it, save `examples/mics`, whose subject is the register
embassy's `init` leaves. A program that calls `embassy_stm32::init` itself calls
`flash_accelerator_on` after it. **Run with it on:** the whole battery, 2026-12-24 — the same
readings as without it (AGENTS.md, "Test Date: 2026-12-24"). Not seen with it on: how the
panel looks.

**Not reported upstream.** By this package's rule, that waits for the owner; the write-up
for that decision, with the evidence, is [#78](https://github.com/Amperstrand/embassy-stm32f469i-disco/issues/78).

## One Board's Microphone Clock Path Is Open

**State:** on the board at the `f469-specter-film` seat, SB6 is open: the I2S bit
clock never comes back on PD12, and ST's way of clocking the microphones — TIM4
counting that return — gives them none. `MicClock::Timer` has TIM4 count its own
clock instead, synchronous with the I2S by construction; the microphones read at
19,531 samples a second.

**What it means:** `MicClock::FromPin`, ST's path, is for a board whose SB6 is
closed and has not run on one. Where the strap is, what was measured and what
was not: [`docs/microphones.md`](microphones.md).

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

## The Camera's White Balance Moves After a Change of Zoom

The bench's phone sets its own exposure and white balance, and after a change of zoom the
white balance keeps moving for a minute and more while the track's settings read the same
(`et`, `iso` unchanged). On 2026-12-26, at zoom 1.2: the mean colour of the good card
RGB 105, 99, 102 for the first hold and 94, 100, 105 for the next two, each steady in
itself; a comparison across the two finds the unchanged card `different`. `benchrun.py`
now waits after a change until the picture's mean colour stands still (two frames two
seconds apart, at most 40 s) and says how long it waited; `opticalhil.py repeat` should
still be given one card (`--pattern`) and floors taken from one hold when a run changed
the camera's settings. The still camera's own photograph remains unusable (it waits for
ever on a dark scene). See [`panel-cam.md`](panel-cam.md#the-defect-cards-and-what-the-camera-saw).

## Related Documentation

- [USB Guide](USB-GUIDE.md) - USB OTG FS setup and CDC-ACM
- [Hardware Test Plan](HARDWARE-TEST-PLAN.md) - Test procedures
- [Pin Consumption](PIN-CONSUMPTION.md) - Which pins SDRAM consumes
- [Clock Configurations](CLOCK-Configurations.md) - PLL settings for different use cases
