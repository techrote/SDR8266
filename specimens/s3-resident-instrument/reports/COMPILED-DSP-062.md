# Final DSP build qualification — 062123a9

**TARGET BUILD / COMPILED CODE INSPECTION. Experimental / Draft / HOLD.**
This exact-source supplement records final firmware construction and compiled
DSP evidence. No target was executed, flashed or physically qualified by
this work. Throughput, runtime acceleration, physical memory peaks and
sustained receiver service remain local measurements.

## Final source and completed gates

Source [`062123a97105ba2ab1595f95bd68c6a6e115a0b9`](https://github.com/techrote/SDR8266/commit/062123a97105ba2ab1595f95bd68c6a6e115a0b9),
tree `3ef5ab0e647795ab92b6659d0c4d61e219a48ff7`, completed
[workflow 48709853096](https://github.com/techrote/SDR8266/actions/runs/48709853096)
with **12/12 jobs successful**. These include sixteen ordinary ESP32-S3 builds,
four separately gated receiver builds, native Linux and Windows, the native
concurrency sanitizer, browser integration, the portable Windows evaluator
and the firmware-delivery job.

The preceding fabc Windows thread-harness failure is preserved in
[COMPILED-DSP-FABC.md](COMPILED-DSP-FABC.md). The corrected final source passes
that native gate. Git comparison confirms no changes in production `common/`,
`idf/` or `main/` sources between fabc and this final source; the correction is
in host tests/decoding and documentation. This final inspection independently
checks the new artifacts rather than relabeling the earlier ones.

| Target archive | Artifact ID | Verified SHA-256 |
|---|---:|---|
| Baseline | 16486265340 | `51cfb7c6348d03161e0161c1fa56d6dc04b13cb029b8cccab38e3ae92e025776` |
| Memory/backend/source/compressor alternatives | 16485502035 | `af9eff15c8e3b0c03ed5bb7dc10f17558497bb1ba4f7fdc3fbbe8904c3fe9a6b` |

Independent verification found:

- **415/415 declared artifact files** match their byte lengths and SHA-256 hashes
  across all sixteen ordinary target receipts.
- **141/141 declared source files** match exact Git objects at the final commit.
- All sixteen compiled-type records agree with source, tree and ELF identity,
  with no conflicting type declarations.
- All sixteen application compile commands contain the exact final source
  marker and clean-source macro; that full source marker is present in each ELF.
- All **95 retained object-disassembly files** are byte-identical to the
  corresponding fabc objects. The sixteen application BIN sizes and compiled
  type layouts are also unchanged. The new BIN/ELF hashes remain distinct
  because source and build identities are embedded in each image.

The machine-readable [COMPILED-DSP-062.json](COMPILED-DSP-062.json) contains
per-image receipts, source hashes, flags, types, wrapper calls and job IDs.
The primary image is `diagnostic-sram-esp-dsp-lookup-log10`:

| Item | SHA-256 |
|---|---|
| ELF | `b7153da9d855002653c5cc9b27eb2f95deff1f4844f76cd3cc9d41487a484292` |
| Application BIN | `ba7f73b433674e87613bd4fb210452dfd0ee9e3f25001957e6d0fa71cf152d81` |
| SDK configuration | `a4c90e78e77e5b1a8726527d02bcda3ec110c6e9bba21a6f31f22ebacf7cf895` |
| Compile commands | `3b521bb144b812df73aa27f584e0fd206af7997571f91cf578fcb4d205a3e897` |
| C response flags | `21b4c8d43b0d85f90f37512b6a9b85a4cc7e93f93133886dba9593e2eee10a70` |
| ESP-DSP wrapper disassembly | `7ecb74843b5806215a25802089bdda793996aa3c15f8d7afafedd7a141f0e3cb` |
| DSP disassembly | `39375fb4db096a44bb742f5222bd6bd4e19c4a4510806aafad42cf7230f9e647` |
| Compiled types | `8888dd8171ac0be0f348dbccffbf7e7e06e31907271882fec3ef59fa586b1246` |

ESP-IDF remains 5.5.5 at `b774170ff46c393eeb5e495ea37936038d3f4f4f`;
ESP-DSP remains `a53a0756833c045311ea1d79a2badf495cdfde4c`. The actual
compiler is Xtensa GCC 14.2.0, crosstool-NG esp-14.2.0_20260121, with `-O2`.

## Verified acceleration path and bounded compressor

All sixteen target receipts now retain the effective response files. C flags
include `-mlongcalls`, `-fno-builtin-memcpy`, `-fno-builtin-memset` and
`-fno-builtin-bzero`; C++ adds `-fno-rtti`. These files explain the earlier
four-byte copy call and make the recorded compile commands reproducible.

Nine images link the ESP-DSP wrapper. Their actual `sri_fft_esp` relocation
sequence calls the size validator, **`dsps_fft2r_fc32_aes3_`**, and
**`dsps_bit_rev2r_fc32`**. Seven select this path for the graph; the two portable
DIAGNOSTIC images link it only for finite comparisons. Seven other images
contain no wrapper. Actual `SRI_USE_ESP_DSP` macros, receipt selection flags,
linked symbols and wrapper-object presence agree. A backend label alone is
not used to charge FFT allocations to a nonspectral profile.

The optional threshold encoder now has **68 linked text bytes** and a **48-byte
individual entry frame**, compared with 84/64 bytes in 8216. It has no external
call relocation. The earlier per-positive-bin `memcpy` call is gone. Its
initial float comparison still handles NaN/nonpositive input; the threshold
search is integer loads, comparisons and bounded index movement.

The compiler inlines this search into production `sri_spectrum_feed`, whose
linked text is now 1,432 bytes versus 1,460 in 8216. The standalone threshold
function is retained only in the three DIAGNOSTIC images for the separate
benchmark translation unit. The 1,020-byte immutable table is in `.flash.rodata`
in all sixteen images, including log10-default images; it is not heap storage.
The spectrum state remains 184 bytes and no additional output-code buffer is
allocated. The log10 implementation remains the default.

The finite compression microbenchmark measures the standalone function
boundary, while production processing uses an inlined search. Whole-profile
service timing is therefore still needed alongside that microbenchmark.
Neither smaller linked text nor removal of calls proves a runtime speedup,
cache behavior or sustained S3 processing rate. The AES3 wrapper similarly
proves a compiled kernel path, not blanket SIMD acceleration or measured
performance.

## Other compiled DSP findings and resource boundaries

The final measurement helper is 1,062 linked text bytes with a 144-byte
individual entry frame. Both per-bin `fmaxf` calls are absent. The graph spectrum
callback is 402 linked text bytes and uses cached admitted band geometry;
software double divisions and `ceil` calls from region construction are no
longer repeated there. Other normalization and timestamp divisions remain.

Cached FM scaling, bounded decimation counters, symmetric FIR choices and
the integer generated-source loop are unchanged. Detailed code-generation
tradeoffs remain in the [f34](COMPILED-DSP-F34.md),
[a04](COMPILED-DSP-A04.md) and [8216](COMPILED-DSP-8216.md) reports. In particular,
the general Q15 symmetric kernel's wider pair arithmetic does not establish
fewer target integer multiplies than the direct implementation. Defaults
remain unchanged pending actual timing.

The primary diagnostic BIN is **289,648 bytes**. Initialized data plus BSS are
**13,692 bytes** (11,460 + 2,232); the `.dram0.dummy` instruction alias is kept
separate rather than counted again. Actual target sizes are:

| Object or caller storage | Bytes |
|---|---:|
| Spectrum state | 184 |
| Single channel state | 192 |
| Multistage channel state | 400 |
| Per-channel graph output state | 88 |
| Whole graph | 8,064 |
| Enclosing finite run owner, already containing graph | 15,136 |
| Portable spectrum workspace | 23N |
| External FFT spectrum workspace | 19N |
| Float 4×4 channel kernel workspace, 33/65 taps | 1,216 |
| Float 4×8 channel kernel workspace, 33/129 taps | 1,984 |

These are compiled sizes and caller allocation requests. They exclude
allocator metadata and do not measure live stack depth or heap peaks.
Per-image `task-resources.json` and the architecture memory supplement account
for queues, stacks, retention and ownership domains. ESP-DSP table requirements
depend on the initialized maximum: the diagnostic's 2,048-point setup requires
more library payload than an ordinary small FFT profile. The SDK/ROM table
versus dynamic-twiddle distinction remains explicit in the a04 report.

## Numerical evidence and local evaluation

The production numerical gates and retained
[filter-response laboratory](filter-response-f15/README.md) accompany these
builds. The latter uses actual C initializers, independent coefficient and
frequency-response constructions, and twelve float/Q15 candidates. Its full
input-band figures retain distant folded images and the weak direct D16/D32
alternatives. It is source-bound native coefficient evidence, with separate
Linux/Windows coefficient agreement; it is not an RF rejection measurement.

Local evaluation should first run radio-disabled finite diagnostics on an
authenticated board: portable and AES3 FFTs on identical inputs, selected
channel kernels and rich demodulation, the two compressors, heap deltas and
sequential/concurrent profile service. Distinguish standalone compression
measurements from the compiler-inlined production path. Only subsequent owner
approval permits the separately gated receive-only adapter. Preserve original
sample identities, gaps, refusals, memory admission failures and restoration
receipts. No target throughput, calibrated RF amplitude or successful physical
demodulation is inferred from the generated populations or these builds.
