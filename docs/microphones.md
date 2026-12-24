# The microphones

Three IMP34DT05TR digital MEMS microphones are on the board (UM1932 §4.6; the mb1189
schematic), one of them on the data wire at a time — as shipped, U2 and U6 are the pair
and SB18 closes the wire to PD6. They are PDM: a clock in, a one-bit density out.
[`mics`](crate::mics) reads them: [`Microphones::new`] starts the clock and the link,
[`Microphones::read`] gives samples, through [`Decimator`] ([below](#the-decimator)).

## How the board wires them, and what ST's board file does with that

| Signal | Pin | What drives it |
| --- | --- | --- |
| the bit clock, `I2S3_CK` | PB3 (AF6) | SPI3 in master receive: 78,125 frames of 32 bits a second, 2.5 MHz |
| the word select, `I2S3_WS` | PA4 (AF6) | SPI3; nothing reads it |
| the data, `I2S3_SD` | PD6 (AF5) | the microphone. ST's header calls this pad "I2S3ext"; the chip's pin table has it as SPI3's own `I2S_SD`, so the main instance receives there and no `I2S3ext` is involved |
| the bit clock back | PD12 (AF2, `TIM4_CH1`) | through R87 from the `I2S3_CK` net — **but only if SB6, from PB3 to that net, is closed** |
| the microphone's clock, `MIC_CK` | PD13 (AF2, `TIM4_CH2`) | TIM4: half of what it counts |

ST's `stm32469i_discovery_audio.c` has SPI3 in master receive at four times 16 kHz, and
TIM4 counting the bit clock that comes back on PD12, giving the microphone half of it
(1.024 MHz). On this bench's board **SB6 is open**: PB3 carries the bit clock (read
high in 9660 of 20000 samples) and PD12 reads low pulled up or down, so TIM4 never counts
and the microphone gets no clock. ST's own code hedges this ("connected to PB3 via jamper
JP4") and the manual does not mention it. So [`MicClock::Timer`] has TIM4 count its own
clock instead, at the bit clock's rate: the I2S clock (PLLI2S_R, 45 MHz over 18) and the
timer clock (90 MHz over 36) are both whole divisions of the same 1 MHz, so the two clocks
hold step exactly. [`MicClock::FromPin`] is ST's way, for a board whose SB6 is closed.

The microphone's clock is **1.25 MHz**, inside the IMP34DT05's 1.2 to 3.25 MHz; ST's
1.024 MHz is under it, and ST's own forum says of that rate that behaviour "can not be
guaranteed".

## The data is on the wire half the time

An IMP34DT05 drives its data on one half of its clock period and goes high-impedance on
the other, so that two can share a wire (its datasheet, Table 6; AN5027). The link
samples at twice the clock: of every two samples, one is data and the other is a
floating line. [`Decimator`] keeps one of each pair, the half the board's L/R strap makes
valid, and makes 64 of those bits into one sample: **19,531 samples a second** (how, is
under [the decimator](#the-decimator)). Read without this, the stream is half ones, with no
structure and no sound — which is what the first hour of 2026-12-21 saw.

## What was seen (2026-12-21, one board, `mics` and `mics_line`)

- The link: 19,531 samples a second as designed (19,515–19,535 read); the raw wire 498–499
  ones per thousand.
- The noise floor: about **−80 dBFS a bin** (a 512-sample bin, 38 Hz wide), which is a 64-dB-SNR part's noise
  spread over its band — the IMP34DT05's figure. The lowest bins carry a slow wander
  (a DC offset that differs between boots, within ±160).
- **The microphone answers a mechanical input**: the phone's vibration motor against the
  board put the lowest bin at **−41 dBFS** against a −67 floor, decaying as the motor
  stopped. So the path is acoustic-mechanical and alive. (That bin was 125 Hz; the example
  then printed it as 250 Hz — see the next item.)
- **A tone from the phone's speaker was not heard — and that test proved less than it
  looked.** Its tone was a 1-kHz sine, and the example computed its bins for twice the
  sample rate: `SAMPLE_HZ` was 39,062 where the board read 19,531, so the bin it called
  1 kHz answered 500 Hz, and its sixteen bins covered 125 Hz to 2 kHz. All sixteen sat at
  the floor, −71 to −110 dBFS, with Android's audio HAL reporting the speaker active: no
  tone in that band reached the microphone. And the volume was never raised: the script
  set it with `media volume --set 14`, a command this phone does not have (Android 13:
  `media: inaccessible or not found`; the script discarded the answer), and the phone's
  media volume read 0 of 15 the next day. As far as Android's state shows, the tone was at
  the lowest step. The phone lay face-down on the board; its speakers fire away from it.
  Nothing here says whether the speaker reaches the microphone: that waits for a person at
  the bench, the volume set with `cmd media_session volume --stream 3 --set N` and read
  back with `--get`. Fixed 2026-12-22: `SAMPLE_HZ` is the kept bits a second over the
  decimation (19,531), from a function of the decimator's that a host test counts out.
### Through the chain, in silence (2026-12-24, sixty seconds, `mics`)

The decimator above, on the same seat, with the flash accelerator on, nothing near the
microphone: 437 reports over sixty seconds, no warning, one overrun (the first). From five
seconds in — the microphone's own start-up is the first two and a half, during which the
wire's density climbs from 465‰ to 498‰ — 399 reports, the two halves of the wire within a
decibel:

| | half 0 | half 1 |
|---|---|---|
| the noise floor, median of all 32 bins | **−93 dBFS a bin** | −93 |
| at 250 Hz | −92 | −91 |
| the quietest bins, 1–2 kHz | **−104 to −105** | −103 to −105 |
| at 8 kHz | **−80** | −80 |
| the samples' excursions, min / max | −110 to −59 / 58 to 112 | the same |
| their mean absolute value | 20 | 20 |
| the reader, busy, of 131 ms | 22 | 22 |

Against the bare CIC's "about −80 dBFS a bin" (above, 2026-12-21), the floor is 12–24 dB lower
from 250 Hz to 2 kHz — where the first band that folds in used to land. It rises from there
to −80 at 8 kHz: the chain's soft spot (the table under "The decimator") with the
microphone's own noise in it. A third CIC order is the fix if that band is ever wanted.

The wire: 499–500‰ after the start-up; 19,508–19,531 samples a second throughout.

- [`mics_line`]: with the clock running, PD6 reads 48 % high with no pull, a pull-up or a
  pull-down alike — a driving output; with the clock stopped it follows the pull — the
  output is high-impedance, so "all zeros without a clock" was a floating line, not a
  microphone's silence.

## The decimator

[`Decimator`], in the `pdm-cic` crate, makes the kept bits into samples in four stages:

| Stage | What | Why |
|---|---|---|
| a second-order CIC by 32 | 1.25 Mbit/s to 39,062.5 Hz | the cheap decimator: wrapping arithmetic, no coefficients |
| a 41-tap FIR at 39 kHz | Q1.15, the taps summing to 32768 | lifts the CIC's droop; and stops, from 11.5 kHz, the band that the next stage would fold onto 0–8 kHz, where no filter at the lower rate could tell it from signal |
| every second output kept | 19,531.25 Hz | |
| an 18-Hz high-pass | first-order, its state in 256ths of an LSB | the microphone's offset, which differs between boots, taken out |

The first 60 ms after the clock starts are made and not given out: ten are the microphone's
start-up (its datasheet), fifty the high-pass's settling. The high-pass is fed from its first
sample, so it settles while the start-up is kept back; it began from rest at the first sample
given out until 2026-12-24, and a tone switched on at the first bit came out with a step as
large as itself, fading over fifty milliseconds — on the board, the boot check read a tone at
nine tenths of full scale as the rail.

What that gives, measured through the code on the host (`cargo test -p pdm-cic`: a
first-order sigma-delta stands in for the microphone, and the bare CIC, [`Cic`], is measured
the same way beside it):

| | the chain | the CIC alone |
|---|---|---|
| 200 Hz to 8 kHz, against 1 kHz | within −0.07 dB | −0.33 dB at 2 kHz, −1.25 at 4 kHz, −5.16 at 8 |
| 11.5–27.5 kHz, the first band that folds in | −50.7 dB at the worst, −72 beyond | −11.4 dB at 11.5 kHz |
| an offset of 2500 LSB | under 1 LSB left; a step gone in 50 ms | passed as it is |
| 31–47 kHz, the second band that folds in | −23.5 dB | −28.6 dB |

The last row is the chain's one soft spot, said as it is: the second band folds in inside
the CIC's own stage, and the FIR's lift near 8 kHz works against the CIC's rejection there.
What would close it is a third CIC order, as ST's open filter has; whether the microphone
has enough noise at those frequencies for it to matter is the board's to say.

The FIR's taps come from `pdm-cic/design/fir.py` — weighted least squares on a dense grid,
then quantised with the residue on the centre tap — and CI runs that script's `--check`
against the constant in the Rust: the two cannot drift apart unseen. The high-pass's state
is kept in 256ths of an LSB because in whole LSBs the rounding leaves a dead band 86 LSB
wide, in which an offset stays.

**What it costs.** On the board (2026-12-24, a 180-MHz core by its own cycle counter), the
whole reader — the decimator and the loop that feeds it from the link — is busy a sixth of
the time: 22 ms of 131, over 73 reports of a twenty-second run. About a hundred cycles a halfword go to the CIC, and about six hundred
to each FIR output; the rest is the loop's own bookkeeping. Three things got it there, none of
them moving a sample:

- The eight rounds of the CIC are made in one function with the integrators in registers from
  their load to their store. They were eight calls a halfword, each reloading the chain's
  state: 1,193 cycles where the arithmetic is a few dozen, and the reader fell a fifth behind
  the wire — the first image of the chain read 15,353 samples a second where 19,531 were
  expected.
- The FIR's history is a line of 82 words in which each input stands twice, so that nothing is
  slid; it was a `memmove` of 80 bytes for every output.
- The FIR is evaluated only on the outputs that are kept, every second one.

**The flash accelerator.** The sixth above is *with* the chip's flash accelerator on — the
prefetch, the instruction cache and the data cache — which `embassy_stm32::init` leaves off
on every F4 and F7: it writes the whole of `FLASH_ACR` to set the latency, and zeroes the
rest. `FLASH_ACR` read `0x00000005` after `init` on this board. With it off — as every
program on this package has run until now — the same reader is busy a quarter of the time,
and each FIR output takes about 950 cycles. [`flash_accelerator_on`](crate::flash::flash_accelerator_on)
turns it on; `examples/mics` does, and says what the register read before and after.

**ST's own filter may not be lent.** ST's board file decimates with `PDM2PCM`, delivered as
a binary under SLA0044 ("Ultimate Liberty"), whose clause 5 forbids its use "in any manner
that would subject this software to any Open Source Terms"; its coefficients are not
published. ST's *open* filter, OpenPDM2PCM (Apache-2.0), is a sinc³ decimator with a
first-order high-pass after it — the shape of the chain above, with a third boxcar where
this one has the FIR.

## Not done

- An acoustic modem (the `ggwave` crate, MIT, `no_std`: 8–16 B/s) — the receiving code is
  ready for it, the bench's rig is not: it needs the phone's speaker to reach the board.
  Its tones (1.9–6.3 kHz) are inside the chain's flat band.
- Which half of the wire is the data ([`SELECT`]) settled by a tone: both halves
  gave the noise floor and the motor to within a decibel.

## The clock

[`config_180_i2s`] adds PLLI2S to [`config_180`]: 1 MHz into the PLL (the main PLL's ÷8,
shared on this chip), ×270, ÷6 on R — 45 MHz. A program that does not need the
microphones keeps [`config_180`]; with the display, the microphones take nothing the
display uses (the LTDC clock is PLLSAI).

```rust,ignore
let p = embassy_stm32f469i_disco::init(embassy_stm32f469i_disco::config_180_i2s());
static DMA_BUF: StaticCell<[u16; 64]> = StaticCell::new();
bind_interrupts!(struct Irqs {
    DMA1_STREAM2 => embassy_stm32::dma::InterruptHandler<embassy_stm32::peripherals::DMA1_CH2>;
});
let mut mics = Microphones::new(
    p.SPI3, p.DMA1_CH2,
    MicPins { sd: p.PD6, ws: p.PA4, ck: p.PB3, clock_in: p.PD12, clock_out: p.PD13 },
    MicClock::Timer, DMA_BUF.init([0; 64]), Irqs,
);
let mut block = [0i16; 512];
mics.read(&mut block).await;
```

[`Microphones::new`]: crate::mics::Microphones::new
[`Microphones::read`]: crate::mics::Microphones::read
[`SELECT`]: crate::mics::SELECT
[`Cic`]: crate::mics::Cic
[`Decimator`]: crate::mics::Decimator
[`config_180_i2s`]: crate::config_180_i2s
[`config_180`]: crate::config_180
