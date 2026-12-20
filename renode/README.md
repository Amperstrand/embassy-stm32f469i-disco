# Renode platforms for the STM32F469I-DISCO

The Renode platform description for this board, kept once here: the
firmware projects that run on the board point their lanes at these files
instead of each carrying a copy.

| file | what it adds over Renode's generic STM32F4 | for |
|---|---|---|
| `stm32f469i-disco.repl` | the upper 64 KiB of the chip's 320 KiB SRAM run (RM0386 §2.3.1) | console-and-logic lanes (the signer's `scripts/renode-*.sh`) |
| `stm32f469i-disco-usb.repl` | the same, plus the USB OTG FS controller | USB lanes (the ccid rig's shape) |

Renode's generic STM32F4 (`platforms/cpus/stm32f4.repl`, used by both
files) models the flash, 256 KiB of SRAM, the UARTs, the GPIO ports, the
clock controller, the random generator, the timers and the I2C ports.

## What is not modelled

The DSI/LTDC display, the FMC SDRAM controller behind it, the touch
controller. Nothing here says anything about the panel; a lane that
needs those needs a board. `Board::try_new` (SDRAM + display + touch)
does not come up under this platform — the BSP's examples, which go
through it, cannot run headless, which is why this repository has no
Renode job of its own: the consumers' lanes validate the files.

## Loading the base

```python
using sysbus
mach create
machine LoadPlatformDescription @renode/stm32f469i-disco.repl
```

## Loading the USB variant

The `USB.DWC2_OTG` type must be known before the platform loads, or the
load fails. The model sources are opendm40's
`emu/peripherals/DWC2_OTG*.cs` (MIT, pinned commit `97a5c6c5`), merged
into one compile unit — partial classes cannot span units — and included
first:

```python
include @<the merged dwc2-models.cs>
using sysbus
mach create
machine LoadPlatformDescription @renode/stm32f469i-disco-usb.repl
```

The merge, the pinned commit and the model facts (the hard-wired CID,
why the stock `USB.DesignWare_USB_OTG` is not used) are documented in
`Amperstrand/ccid-firmware-rs` `tests/hardware/renode/run_f469_usbip.py`,
which does all of it; its `stm32f469-ccid.repl.tmpl` is the rendered
form of the same idea. The model hard-wires CID (`0x5000003C`) to
`0x2300`; the chip answers `0x1200`, and a firmware that arms on it
needs the after-read hook:

```python
sysbus.usb1 AddAfterReadDoubleWordHook 0x3C "value = 0x1200"
```

The model sources need Renode 1.17.1 or newer: under 1.16.1 the
in-process compiler cannot resolve the model's USB types. The base
platform loads under 1.16.1 and 1.17.1.

## Validation (2026-12-20)

Both files were loaded with the portable Renode builds:

- base, Renode 1.16.1 (`linux-portable-dotnet.tar.gz`,
  `sha256:00e113cdbd0f5354cf2f64bbe3f5a070d8958409542fca66e45ac97d982938c0`):
  `LoadPlatformDescription`, then a roundtrip in the added block —
  write `0x12345678` at `0x2004FFF8`, read `0x12345678` back.
- USB variant, Renode 1.17.1 (`linux-portable.tar.gz`,
  `sha256:ac94177678f0ad8f76f0a95bb1b8ad666b448d9a71545b1a06c80b3a847f8d9c`,
  the digest the GitHub API publishes for the asset): the merged
  opendm40 model at `97a5c6c5` compiled in-process, the platform loaded,
  the SRAM roundtrip answered, and the USB core id at `0x5000003C` read
  `0x00002300`, the model's hard-wired value.

What this proves: the files parse, the blocks exist where they are
declared, and the USB model registers. It proves nothing about the board
(see "What is not modelled" above), and no firmware image was run.

## Provenance

The SRAM block and the header text were first written for the signer
(`tests/hardware/renode/stm32f469i-disco.repl`); the USB block and its
facts come from ccid-firmware-rs's template. Both landed here in the
2026-12-20 consolidation session so the board's platform exists once.
When a block changes, change it here and re-point the consumers — their
check that the copy matches is theirs to keep.
