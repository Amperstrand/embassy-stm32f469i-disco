MEMORY
{
  FLASH : ORIGIN = 0x08000000, LENGTH = 2048K
  /* One run of addresses on this chip: SRAM1 (160 KiB) and SRAM2 (32 KiB) at
   * 0x2000 0000, then SRAM3 (128 KiB) at 0x2003 0000, to 0x2004 FFFF. The
   * source is RM0386, the reference manual of the STM32F469, section 2.3.1
   * and the memory map of its first chapter. So the stack, at the end of this
   * region, is in SRAM; a length of 384K would put it above the chip's. */
  RAM : ORIGIN = 0x20000000, LENGTH = 320K
  /* The 64 KiB of core-coupled memory. The package does not use them. */
  CCMRAM : ORIGIN = 0x10000000, LENGTH = 64K
}
