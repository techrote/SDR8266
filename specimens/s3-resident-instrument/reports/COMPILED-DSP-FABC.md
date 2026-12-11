# DSP compiler inspection — fabc8e62

Classification: **TARGET BUILD / COMPILED CODE INSPECTION ONLY**. This is an
exact-source supplementary receipt, maintained outside the cumulative source
branch. It does not claim target execution, sustained processing throughput,
physical RF qualification or measured heap peaks.

## Exact source and gate outcome

The inspected source is
[`fabc8e62be26bc70327b16d9f9aebda055e0608e`](https://github.com/techrote/SDR8266/commit/fabc8e62be26bc70327b16d9f9aebda055e0608e),
tree `bfaef9c9601027c0b8c2c3c756c116ac2450d915`.
[Workflow 48708343398](https://github.com/techrote/SDR8266/actions/runs/48708343398)
completed both target jobs, covering **16 ordinary ESP32-S3 configurations**,
and all **four gated receiver builds** successfully. Linux native and the
thread-concurrency sanitizer job also passed.

The overall workflow failed in the Windows native threaded task harness,
`tasks_threads_test.exe`, with exit code 3221226505. Subsequent browser,
portable Windows and firmware-delivery jobs were skipped in this run. The
failure is retained here; these target receipts do not convert that checkpoint
into a fully qualified final delivery. A later correction or rerun needs its
own source and workflow identity.

| Target artifact | ID | Archive SHA-256 |
|---|---:|---|
| Baseline | 16485358304 | `f5a88af44aecf97751ef1094d9cd5bcb862c4dad84e6e7f2db46d038f3455f40` |
| Memory/backend/source/compression alternatives | 16485410753 | `754c97317b4cbd138baafbf06fbba4430bb5cf8469bad3142e888d2616beb92a` |

Both archive digests were verified. Every one of the **415 declared files**
in the sixteen target receipts was independently rehashed. All **139 declared
source files** match the exact Git commit. Each compiled-type record agrees
with its source, tree and ELF hash, with no inconsistent type declarations.
The companion [JSON](COMPILED-DSP-FABC.json) retains these file identities,
per-profile layouts, compiler flags and wrapper call paths.

The primary profile is `diagnostic-sram-esp-dsp-lookup-log10`:

| Item | SHA-256 |
|---|---|
| ELF | `8e695e86fa186890567dfc5cc5a152b588103b9ff137226813786f832160afcd` |
| Application BIN | `534ae7e2495ca74d7d9e10464377aeb9ac56e3e3862bc76efcbd004b08f41460` |
| SDK configuration | `a4c90e78e77e5b1a8726527d02bcda3ec110c6e9bba21a6f31f22ebacf7cf895` |
| Compile commands | `a92bf5e7b0db8f0b6412951c1e27ca903e1ac90b8afccced7e8f3feb017f55dc` |
| C response flags | `21b4c8d43b0d85f90f37512b6a9b85a4cc7e93f93133886dba9593e2eee10a70` |
| C++ response flags | `d2cb1b25e1da83fffb033feb70d34f9ac51fbe242fc7b029415987e7e9cff443` |
| DSP object disassembly | `39375fb4db096a44bb742f5222bd6bd4e19c4a4510806aafad42cf7230f9e647` |
| ESP-DSP wrapper object disassembly | `7ecb74843b5806215a25802089bdda793996aa3c15f8d7afafedd7a141f0e3cb` |

ESP-IDF is 5.5.5 at `b774170ff46c393eeb5e495ea37936038d3f4f4f`;
ESP-DSP is `a53a0756833c045311ea1d79a2badf495cdfde4c`. The compiler
remains Xtensa GCC 14.2.0, crosstool-NG esp-14.2.0_20260121, with `-O2`.

## Actual compiler flags and backend path

The newly retained `toolchain/cflags` contains:

```text
-mlongcalls
-fno-builtin-memcpy
-fno-builtin-memset
-fno-builtin-bzero
```

The C++ response file additionally contains `-fno-rtti`. Both response files
were verified for all sixteen profiles. Their hashes are part of the receipt,
so `@.../toolchain/cflags` in the compile command is now resolvable from retained
artifacts. The explicit `-fno-builtin-memcpy` flag explains why relying on an
ordinary four-byte memcpy to become a compiler builtin was unsuitable for
this build configuration.

Nine profiles contain a retained `sri_dsp_esp.c` wrapper object. In every one,
`sri_fft_esp` calls `sri_fft_valid_size`, then **`dsps_fft2r_fc32_aes3_`**, then
**`dsps_bit_rev2r_fc32`**. This directly verifies the selected S3 FFT call path;
it is stronger evidence than merely seeing an optimized library symbol in the
ELF. The wrapper also checks 16-byte buffer alignment and the initialized
maximum transform size before entering the kernel. Its linked text is 63 bytes
and individual entry frame is 32 bytes.

Seven profiles select ESP-DSP for their production graph. The two portable
DIAGNOSTIC images also link the wrapper for finite backend comparisons, while
their graph remains portable. The seven other profiles have no linked wrapper.
The receipt's `esp_dsp_selected`, `esp_dsp_linked`, actual
`-DSRI_USE_ESP_DSP=` macro and wrapper presence were checked together. A requested
backend name in a profile label must not be used as proof that a nonspectral
workload allocates FFT tables or performs FFT work.

The wrapper finding does not establish a runtime speedup or justify calling
every operation SIMD accelerated. The pinned kernel's actual instruction
characteristics and the scalar/symmetric FIR limits are discussed in the
[f34 inspection](COMPILED-DSP-F34.md). Device timing remains pending.

## Threshold encoder correction confirmed in target code

Across `common/`, `idf/` and `main/`, the only production-source change from
8216 to fabc is the reviewed C union representation transfer in
`sri_power_code_threshold`. No filter, window, FFT normalization or acquisition
sample is changed by that correction.

| Compiled item | 8216 | fabc |
|---|---:|---:|
| Standalone threshold encoder linked text | 84 B | 68 B |
| Threshold encoder individual entry frame | 64 B | 48 B |
| Threshold encoder external calls | `memcpy` | none |
| Production `sri_spectrum_feed` linked text | 1,460 B | 1,432 B |
| Primary diagnostic application BIN | 289,696 B | 289,648 B |

The fabc encoder retains its initial float comparison for NaN/nonpositive
handling, followed by the bounded integer threshold search. The compiler uses
a local store/load for the representation transfer; the out-of-line copy call
is gone. The table remains **1,020 bytes in `.flash.rodata` in all sixteen
images**, and there is no new dynamic allocation.

The compiler now **inlines the threshold search into production spectrum
processing**. Ordinary images consequently discard the unused standalone
threshold function at link time. The function remains in the three DIAGNOSTIC
images because the separate benchmark translation unit calls it directly.
Reference log10 compression remains callable and is still the default.

This matters when interpreting measurements: the finite compression
microbenchmark includes the standalone function boundary, while an ordinary
spectrum pass uses the inlined search. The benchmark still compares both
encoders on identical power arrays, but whole-profile target service timing
is the relevant additional check for real processing budgets. Existing
metadata-copy calls elsewhere in `sri_spectrum_feed` remain; this is not a
claim that the entire spectral pipeline performs no copying or calls.

Native threshold numerical evidence remains unchanged: 2,105,579 scalar cases,
zero disagreement with the independent double mathematical quantizer on that
population, at most one display code versus the float-log implementation, and
45,120 streamed bins with identical powers and sample spans. Those are native
results. The compiled target diagnostic contains its own finite checks but
has not run on hardware in this mission.

## Layout and resource implications

The fabc primary diagnostic retains 13,692 bytes of initialized data plus BSS
(11,460 + 2,232). The graph is 8,064 bytes, the enclosing run owner is 15,136,
and spectrum/channel/multistage states remain 184/192/400 bytes. The graph is
already contained in that owner. The threshold correction changes neither
those object layouts nor caller-workspace requirements.

| DSP caller storage | Requirement |
|---|---:|
| Portable spectrum | 23N bytes |
| External FFT spectrum | 19N bytes |
| Float 4×4 channel, 33/65 taps | 1,216 bytes |
| Float 4×8 channel, 33/129 taps | 1,984 bytes |
| Immutable threshold table | 1,020 flash bytes |

The per-image `task-resources.json` receipts account for graph ownership,
queue slots, payload pools, stacks and retention domains separately. ESP-DSP
library allocations depend on the initialized FFT maximum and selected graph;
the 2,048-point diagnostic initializes a larger table set than an ordinary
128-point profile. Prior table requirements and the ROM-table distinction are
retained in [the a04 report](COMPILED-DSP-A04.md).

The measurement helper remains 1,062 linked text bytes with a 144-byte entry
frame, with no per-bin `fmaxf` call. The graph spectrum callback remains 402
linked text bytes and uses cached admitted region geometry. Cached FM scaling,
bounded decimation counters and the fast generated-source loop are unchanged.
Their source-bound earlier evidence remains valid for those unchanged kernels.

These sizes are compiled requirements and individual function frames. They
are not measured allocator peaks, total nested stack depth, task deadlines or
PSRAM costs. The final local sequence should observe the portable/ESP-DSP and
log10/threshold alternatives on identical generated inputs, then compare
whole-profile sequential and concurrent service intervals. Preserve the
current defaults until those actual measurements support a change.
