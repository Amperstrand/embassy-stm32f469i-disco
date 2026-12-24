//! The flash accelerator — which the HAL's `init` leaves off, and this turns on.
use stm32_metapac::FLASH;

/// The adaptive real-time memory accelerator of this chip: the prefetch, the instruction
/// cache and the data cache, three bits of `FLASH_ACR`.
///
/// `embassy_stm32::init` sets the flash latency for its clock with a *write* of the whole
/// of `FLASH_ACR`, which leaves every other bit of the register nought — those three among
/// them (embassy-stm32 0.6.0, `src/rcc/f247.rs`, for every F2, F4 and F7). So every program
/// on this package has run its code from flash with each fetch waiting the full latency: at
/// 180 MHz, five cycles. On the board (2026-12-24, `examples/mics`) `FLASH_ACR` read
/// `0x0000_0005` after `init`: five wait states, and nothing else.
///
/// With the three bits set the decimator of `pdm-cic` took a third fewer cycles on the same
/// board — its 41-tap FIR about 950 cycles an output without them, about 630 with — while
/// the core's cycle counter read 180 MHz either way. `examples/mics` says both readings of
/// the register over RTT.
///
/// This sets them, and returns what the register then holds. [`crate::init`] calls it after
/// [`embassy_stm32::init`], so every example but `mics` and every on-target test in this
/// package has the accelerator on; a program that calls `embassy_stm32::init` itself calls
/// this after it.
pub fn flash_accelerator_on() -> u32 {
    FLASH.acr().modify(|w| {
        w.set_prften(true);
        w.set_icen(true);
        w.set_dcen(true);
    });
    FLASH.acr().read().0
}
