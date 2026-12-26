//! Board support package for the STM32F469I-Discovery board with Embassy async framework.
//!
//! # Features
//!
//! - `display` (default) — DSI/LTDC display via NT35510, embedded-graphics support, SDRAM controller
//! - `touch` (default) — FT6X06 capacitive touch via I2C1
//! - [`mics`] — the IMP34DT05TR microphones over SPI3 in master receive (`docs/microphones.md`)
//!
//! # Quick start
//!
//! ```rust,ignore
//! let config = embassy_stm32f469i_disco::config_180();
//! let p = embassy_stm32::init(config);
//! ```
//!
//! # Clock presets
//!
//! Use [`config_180`], [`config_168`], or [`config_usb_only`] instead of manually
//! configuring PLL/PLLSAI. See [`clock`] module for details.

#![warn(missing_docs)]
#![deny(unsafe_op_in_unsafe_fn)]
#![no_std]

pub mod clock;
pub mod flash;
pub mod usb;

/// Starts the chip: [`embassy_stm32::init`] with the BSP's clock presets, and then the
/// chip's flash accelerator, which embassy's `init` leaves off ([`flash::flash_accelerator_on`]).
///
/// Every example but `mics` — whose subject is the register embassy's `init` leaves — and
/// every on-target test in this package start here. A program that calls
/// [`embassy_stm32::init`] itself runs from flash with each fetch waiting the full latency:
/// a quarter of the core more, on the board, for the microphone decimator and its reader
/// (2026-12-24). The presets are [`config_180`], [`config_168`], [`config_usb_only`] and
/// [`config_180_i2s`]; any `embassy_stm32::Config` will do.
pub fn init(config: embassy_stm32::Config) -> embassy_stm32::Peripherals {
    let peripherals = embassy_stm32::init(config);
    flash::flash_accelerator_on();
    peripherals
}

pub use clock::{
    config_168, config_180, config_180_i2s, config_usb_only, SYSCLK_HZ_168, SYSCLK_HZ_180,
};
pub use usb::{reset_usb_phy, send_with_zlp, CdcAcmWriter};

#[cfg(feature = "display")]
mod sdram;

#[cfg(feature = "display")]
mod dsi;

#[cfg(feature = "display")]
mod framebuffer;

#[cfg(feature = "display")]
mod ltdc;

#[cfg(feature = "display")]
mod panel;

/// Display subsystem: SDRAM controller, DSI/LTDC display, NT35510 panel driver.
#[cfg(feature = "display")]
pub mod display;

/// Touch controller: FT6X06 capacitive touch via I2C1.
#[cfg(feature = "touch")]
pub mod touch;

pub mod mics;

#[cfg(all(feature = "display", feature = "touch"))]
mod bist;

#[cfg(all(feature = "display", feature = "touch"))]
mod board;

#[cfg(feature = "display")]
pub use display::{
    Argb8888, DisplayCtrl, DisplayCtrlCtor, DisplayFormat, DisplayInitError, DisplayOrientation,
    Rgb565, FB_HEIGHT, FB_WIDTH,
};

#[cfg(feature = "display")]
pub use panel::{BoardHint, DsiPanel, LcdController, Nt35510Panel, Otm8009aPanel, PanelDetection};

#[cfg(feature = "display")]
pub use dsi::{DsiColor, DsiHostAdapter};

#[cfg(feature = "display")]
pub use framebuffer::{FramebufferView, Rgb888View};

#[cfg(feature = "display")]
pub use sdram::{SdramCtrl, SDRAM_SIZE_BYTES};

#[cfg(feature = "touch")]
pub use touch::{EdgeFilter, TouchCtrl, TouchError, TouchPoint};

#[cfg(all(feature = "display", feature = "touch"))]
pub use bist::{BootTestResults, TestResult};

#[cfg(all(feature = "display", feature = "touch"))]
pub use board::{Board, BoardInitError, Leds, SdramRemainders, UserButton};
