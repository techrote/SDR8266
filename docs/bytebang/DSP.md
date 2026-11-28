# BYTEBANG television, Visions and DSP

This increment contains executable finite host models, an independent software
television decoder, original animated renderers, colour experiments and one-bit
audio. All signal results here are **MODELLED**. Executing the implementations
and tests establishes **NATIVE PASS** only. It does not establish GPIO timing,
analogue composite levels, RF output or real receiver behaviour.

## Contents

- [Interfaces](#interfaces) — Small APIs shared by the CLI, tests and experiments.
- [Timing and signal conventions](#timing-and-signal-conventions) — PAL625, PAL312 and configurable TAL definitions.
- [Independent decoder](#independent-decoder) — Observed sync acquisition, integrity checks and explicit custom-format hints.
- [One-bit encoders](#one-bit-encoders) — Stateful and dictionary methods, reconstruction assumptions and optimization.
- [Original Visions](#original-visions) — Deterministic scenes, compact feedback and source provenance.
- [Colour experiments](#colour-experiments) — Host palettes, PAL chroma primitives and nonstandard TAL colour.
- [Audio and measurements](#audio-and-measurements) — Finite synthesis, reconstruction and numerical fidelity metrics.
- [Qualification and adverse cases](#qualification-and-adverse-cases) — Reproduction commands, negative evidence and limits.

## Interfaces

Host code is under `python/bytebang`; `PYTHONPATH=python` permits direct imports.
Only NumPy is required by these DSP modules. The CLI adds image and serial
dependencies separately. Windows and Linux use the same Python functions.

| API | Result / role |
|---|---|
| `TvConfig(...).validate()` | Bounded timing/raster configuration; `.as_dict()` is JSON-compatible. |
| `generate_tv(config, scene, frame_index, encoder)` | `TvWaveform`: packed bytes, exact bit count/clock, source frame and model metadata. |
| `tv_levels(config, source)` | Ideal normalized sample levels before one-bit encoding. |
| `decode_tv(packed, sample_rate, bit_count, width, height, ...)` | `DecodedTV.frame` and independently derived synchronization diagnostics. |
| `render_scene(name, width, height, frame_index)` | Deterministic uint8 monochrome raster. |
| `encode_levels(levels, method, word_bits, state)` | MSB-first packed bits, zero trailing padding. |
| `reconstruct(packed, bit_count, window)` | Explicit centered rectangular digital low-pass model. |
| `generate_colour_line(...)` / `decode_colour_line(...)` | PAL or TAL phase-colour line and independent burst/colour coefficient fit. |
| `generate_audio(...)` / `encode_audio(...)` / `reconstruct_audio(...)` | Finite oscillator/source, one-bit stream and reconstructed audio. |
| `signal_metrics(...)` / `image_metrics(...)` | Aligned RMS/DC/SNR, optional gain/phase/THD and image error. |

The capture interchange format belongs to `artifacts.py`. DSP modules do not
open serial ports, flash devices, initialize a radio or intentionally emit RF.

## Timing and signal conventions

Packed bit one means digital high, not one volt. The monochrome model uses sync
0, blank/black 0.3 and white 1.0 as normalized duty fractions. Real reconstruction
requires a separately qualified electrical interface. No unconditioned GPIO is
to be connected to a 75-ohm television input.

The reference is [ITU-R BT.470-6, Annex 1, Tables 1, 1-1, 1-2 and Table 2](https://www.itu.int/dms_pubrec/itu-r/rec/bt/R-REC-BT.470-6-199811-S!!PDF-E.pdf).
This older, stable specification is pinned by edition. The implementation uses
the published nominal values as mathematical fixtures; no analogue tolerance,
edge-shape, filter, gamma or broadcast-compliance claim follows.

| Property | PAL625 monochrome | PAL-like progressive | TAL default |
|---|---|---|---|
| Total lines | 625 | 312 | `ceil((height + 32)/16)*16` |
| Line duration | 64 microseconds | 64 microseconds | 64 microseconds, configurable 16–256 |
| Frame rate | 25 Hz | 50.080128205 Hz | Bit clock / complete frame length |
| Fields / frame | 2 at 312.5 lines | 1 | 1 |
| Horizontal sync | 4.7 microseconds | 4.7 microseconds | Configurable |
| Vertical marker | 5 pre-equalizing, 5 broad, 5 post-equalizing pulses per field | Same marker once per frame | Three full-line broad pulses |
| Equalizing / broad width | 2.35 / 27.3 microseconds | 2.35 / 27.3 microseconds | Broad width = line duration minus horizontal sync |
| Horizontal active aperture | 10.5 through 62.5 microseconds | Same | Configurable |
| Active physical raster | 576 interlaced rows | 288 rows | Requested height times line repetition |

The model origin is the **first pre-equalizing pulse**. Field parity zero/one is
relative to that origin, not an assertion of the ITU colour-field-I epoch.
Normal horizontal sync retains a common global line grid through both fields.
Active zero-based lines are 22–309 and 335–622, corresponding to conventional
labels 23–310 and 336–623. Their logical raster rows are even and odd respectively.
The source raster is scaled into those rows. PAL312 is deliberately not described
as exactly 50 Hz or universally receiver-compatible.

TAL is an extensible nonstandard family. This initial model permits independent
total line count, active start/stop, line duration, scan reversal and 1–16 line
repetitions. Its full-line broad marker is deliberately distinct from PAL's
half-line marker. Sparse transmission is handled by the separate radio model;
arbitrary sparse scan ordering is not implemented in this raster encoder.

Bit clocks are 2–160 Mbit/s in the mathematical model. A line must contain an even
integer number of bit periods. Pulse edges round to the nearest bit; metadata
records the resulting pulse durations. Frame allocation is capped at 8,000,000
samples, source rasters at 320×240. The six requested resolutions (64×48 through
320×240) are tested. These limits say nothing about sustainable MCU performance.
At a hypothetical 80 Mbit/s, 64 microseconds contains 5,120 bits, or 640 packed
bytes. That is a calculation, not an observed output rate.

## Independent decoder

`decoder.py` never imports the producer's configuration, pulse schedule or active
raster function. It unpacks the wire, applies a declared rectangular averaging
window, detects low-level pulse edges, estimates the dominant line cadence and
fits the common horizontal phase. It then distinguishes five half-line broad
pulses from TAL's three full-line pulses, measures field separation, checks the
normal sync lattice and rejects incomplete frames or missing sync.

The decoder knows the declared input bit clock. It does not estimate a physical
sampling oscillator's calibration. PAL's published aperture and raster are
receiver conventions. TAL needs explicit aperture/active-line hints because a
black image cannot reveal arbitrary custom geometry. A profile hint cannot
override an inconsistent observed marker.

The current receiver selects ordinary sync pulses between 4.5% and 25% of a
coarsely recovered line period and rejects low pulses shorter than 0.8 µs as
pulse-density holes. Some deliberately unusual generator configurations fall
outside that receiver's acquisition envelope. Generator validation alone does
not promise decoder lock for every custom TAL timing. The global line-period
fit uses independently observed normal-sync edge ordinals; final lattice and
missing-sync checks remain strict even when quantized edge jitter is asymmetric.

Pixels are recovered by area averaging the reconstructed waveform. Wide pixels
omit the known filter's boundary transient; narrow pixels retain their complete
aperture and show the resulting bandwidth loss in metrics. The reconstruction
window and any pixel-edge trim are reported. Software lock is not physical
receiver lock. Sample-perfect, noiseless fixtures are not a noise-immunity claim.

## One-bit encoders

| Encoder | Algorithm and state | Important tradeoff |
|---|---|---|
| Host PWM | Independent 8/16/32-bit words with contiguous high interval | Strong word-frequency components and independent amplitude quantization. |
| Host PDM | Per-word Bresenham-distributed high bits | Same finite word-density precision; distributes edges within each word. |
| Sigma-delta | First-order cumulative-area quantization with a carried fractional residual | Conserves integrated area to less than one bit; transitions preserve state. |
| Experimental SD2 | Bounded second-order error-feedback model | Separate finite experiment; rejects overload and escaped state, may have idle tones. |

The embedded core's `PDM` uses a 256-phase bit-reversed threshold sequence. It
is intentionally **not identical** to the host's memoryless distributed-word
PDM. The host and embedded implementations are independent comparison subjects.
The embedded sigma-delta uses its documented integer denominator. Exact bitwise
parity is not claimed between implementations with different quantization.

`pattern_dictionary(..., optimize=True)` exhaustively tries cyclic phases for
every popcount and minimizes squared cumulative-area error. Popcount is preserved.
This finite optimization is not a universal spectral optimum for arbitrary loads.
The benchmark uses identical sources and an explicit digital filter for every
encoder, reporting in-band residual noise, harmonics, gain/phase, DC and memory.

SD2 accepts at most 262,144 levels in [0.05, 0.95]. It is not the default TV path.
High-frequency direct-carrier and phase modulation models remain offline. No
spectral mask, DAC quality or RF carrier fidelity is inferred from bit patterns.

## Original Visions

All renderer source in this increment is original. Diviner's scene names and
broad visual directions inspired the portfolio; its code, glyph tables, assets
and sound routines were not copied.

| Scene | Implemented behaviour |
|---|---|
| PLASMA | Three evolving integer triangle-wave luminance fields. |
| GATE | Moving nested perspective squares and angular periodic structure. |
| KALEIDO | Rotating/sheared mirrored geometric fields. |
| ASHFIRE | Deterministic integer-hash intensity and rising-wave texture. |
| RAIN | Independently paced character-like rain without external glyph assets. |
| TRAILS | Bounded 24-step orbit persistence. |
| PHOSPHOR | Compact intensity feedback/diffusion seeded by an orbit. |
| PHASESPACE | Oscillatory geometric interference. |
| TESTCARD | Static intensity bars and fine-detail checkerboard. |

PLASMA, GATE and KALEIDO also have independently implemented fixed-point embedded
versions. The host feedback window is intentionally finite and deterministic;
it is not an unbounded simulation state saved across every frame. ASHFIRE is a
procedural texture, not a claimed physical flame simulation. Ordered dithering
supports 2–16 intensity levels. Dynamic workload adaptation is not claimed by
these host renderers.

Provenance inspected on 2026-11-28:

| Source | Pinned revision / paths | Rights and use |
|---|---|---|
| [cyd-diviner](https://github.com/techrote/cyd-diviner/tree/7b1b37eec6ac126f334a0b008d91135071ea60fa) | `src/apps/visions.cpp`, `LICENSE` | MIT, copyright 2026 numbpill3d; concept inspection only, no source copied. Its separately licensed glyphs are not used. |
| [cyd-SYNTH-VIBEWARE](https://github.com/techrote/cyd-SYNTH-VIBEWARE/tree/bf08fb5a38a7fa692026af3bfb08943fb72506ef) | `README.md`, `docs/CATALOGUE.md`, `docs/ARCHITECTURE.md` | Snapshot asserts no repository-wide licence; PHOSPHOR/PHASESPACE directions independently reimplemented. |

## Colour experiments

Four distinct signal/visual categories are executable:

- **Host false colour:** grayscale, phosphor, ember and ice LUTs operate only on
  reconstructed images. They do not put chrominance into the waveform.
- **PAL chrominance line primitive:** nominal 4.43361875 MHz, continuous rational
  sample phase, U/V coefficients, line-alternating V and a 10-cycle swinging burst
  beginning 5.6 microseconds after horizontal sync. Digital levels are uniformly
  scaled to reserve chroma headroom while retaining sync/luma/burst ratios.
- **TAL colour:** 1 MHz quadrature line model, eight-phase palette symbols, and
  explicit R/G/B line-sequential plane encoding with triplet reconstruction.
- **Artifact prediction:** an analytic quadrature response to high-frequency
  monochrome structure. A nonzero prediction is not observed television colour.

The PAL phase accumulator uses `fsc = 17734475/4 Hz` and the rational relationship
`fsc/fH = 1135/4 + 1/625`. A frame advances the carrier phase by 270 degrees;
four frames/eight fields restore the carrier and line-alternation relationship.
Tests verify cross-line continuation and the four-frame repeat with an
independent rational arithmetic oracle.

**Full conventional PAL colour framing is not implemented.** The colour-line
specimen does not generate the complete eight-field burst-blanking sequence or
certify the absolute field-I phase origin. It also omits analogue reconstruction
filters, chroma bandwidth shaping, RF modulation and any physical colour decoder.
The independent line decoder fits the known nominal carrier and parity against
the burst and then solves per-pixel luminance/U/V coefficients. It is an analytic
oracle, not an acquisition PLL. These omissions are explicit successor work.

## Audio and measurements

Sine, triangle, saw, square, original bytebeat and FM sources are implemented.
Signals are normalized to [-1, 1] and finite (up to four seconds at 8–192 kHz,
subject to the one-bit sample cap). Encoding uses zero-order hold oversampling.
Reconstruction integrates each oversampling interval and converts its density
back to bipolar audio. WAV export writes little-endian PCM16 with the declared
sample rate. Up to four channels can be sample-interleaved and independently
reconstructed; this is software multiplexing, not broadcast television sound.

`signal_metrics` compares index-aligned samples without silently correcting
delay or gain. RMS, DC and SNR include actual residual error. Optional frequency
metrics fit DC/fundamental/harmonics simultaneously, so non-bin-centred leakage
is not mislabelled THD. In-band residual power uses Parseval scaling and includes
noise plus distortion while excluding DC. Harmonic fitting uses a bounded
contiguous aperture, never unfiltered decimation. Zero residual reports null
SNR with `exact_match=true`, keeping JSON finite.

The comparison runner exercises five audio frequencies, four one-bit methods,
and PAL/TAL colour at 20, 40 and 80 Mbit/s with all three baseline encoders:

```bash
python research/bytebang/dsp/qualify.py dist/dsp-qualification.json
```

It preserves colour acquisition failures and reports observed numerical errors.
Its elapsed times measure host execution only, not target CPU or sustained DMA.

Initial executed model comparisons found substantial colour limitations. At
20 Mbit/s, the PAL sigma-delta line had 79.73 LSB RGB RMSE; at 40 Mbit/s it had
17.71 LSB, and at 80 Mbit/s it had 7.83 LSB. The 40 Mbit/s distributed-PDM PAL
burst did not acquire. In contrast, the 1 MHz TAL sigma-delta model had 2.98,
2.78 and 0.87 LSB at 20, 40 and 80 Mbit/s respectively. `ACQUIRED` means the
decoder recovered coefficients; it is not a fidelity PASS. These values use the
runner's fixed eight 75%-amplitude colour bars and known-carrier/parity analytic
decoder. CI receipts provide source identity and the complete comparison.

At 1 kHz with 48 kHz audio and 32-times oversampling, measured SNR was 18.79 dB
for word-PWM and word-PDM, 26.98 dB for SD1 and 27.31 dB for experimental SD2.
SD2 was worse than SD1 at 100 Hz and 18 kHz in the same sweep. These finite model
results support keeping SD1 as the baseline; higher order does not automatically
improve this particular integrate-and-dump reconstruction.

## Qualification and adverse cases

```bash
PYTHONPATH=python python -m unittest discover -s tests/bytebang -p 'test_*.py' -v
```

On Windows PowerShell, set `$env:PYTHONPATH = "python"` before the same command.
The complete test directory includes the other workstreams. DSP tests cover
literal PAL timing, half-line interlace, all six raster sizes, independently
constructed TAL data, missing/shifted sync, corruption and truncation, state
continuity, bounded allocation, chroma burst loss, rational phase, audio/channel
fidelity, WAV headers and independent gain/phase/THD oracles.

Two defects found during implementation are retained here as adverse evidence:

1. A 64×48 PAL625 sigma-delta fixture initially failed horizontal lock because
   the median single-line edge interval was one bit high. Residual-dependent
   edge offsets accumulated into a false clock error. The decoder now averages
   the dense cadence cluster and independently checks the whole sync lattice.
   All six raster sizes in all three formats are regression cases.
2. An independent 16-pixel TAL ramp initially had 6.5 LSB maximum error against
   a 5 LSB criterion because the rectangular filter mixed the final pixel with
   blanking. Known boundary transients are now excluded for sufficiently wide
   pixels. The criterion was retained. Narrow-pixel bandwidth loss is still
   measured rather than hidden.

Another retained unsuccessful experiment concerns the lower model clock bound.
At 2 Mbit/s all three host encoders failed the default decoder's lock criteria:
the eight-bit reconstruction aperture smears the synchronization structure.
The encoder permits that mathematical clock, but it is not a qualified decoder
profile. The same 64×48 PAL625 fixture acquired at 4, 8, 10, 16, 20, 40 and
80 Mbit/s for all three methods. The 2 Mbit/s refusal is a negative regression
fixture, not a weakened lock criterion.

An actual C++ core PAL625/PLASMA/PDM export was decoded independently: 625 lines,
25 frames/s, 312.5-line field separation, five broad pulses per field, 610 normal
horizontal sync pulses and no missing sync. This is a **native producer plus
software decoder** result. Root integration supplies immutable source, CI and
artifact identities; no physical evidence is implied by that cross-check.
