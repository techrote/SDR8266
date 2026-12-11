# Compiled ESP32-S3 DSP inspection — f9269650

Classification: **TARGET BUILD / COMPILED CODE INSPECTION**. No device was
executed. Instruction selection, linked symbols and section sizes do not
establish processing throughput, deadline margin or physical heap peaks.

## Exact evidence

The inspected source is
[`f926965077145b957f8a0e1a7917b23ca6458b23`](https://github.com/techrote/SDR8266/commit/f926965077145b957f8a0e1a7917b23ca6458b23),
tree `7f61fa2674e618c9e8f5da79b0c436904acb09a2`. The hosted
[target matrix run 48691845639](https://github.com/techrote/SDR8266/actions/runs/48691845639)
successfully built eight baseline configurations and six memory/backend
configurations. This inspection uses the `diagnostic-sram-esp-dsp` subdirectory
of the baseline artifact, job `149668972726`.

All 20 files listed in that configuration's receipt were rehashed locally and
matched their declared SHA-256 values before inspection. Principal identities:

| Item | SHA-256 or pinned identity |
|---|---|
| ESP-IDF | `b774170ff46c393eeb5e495ea37936038d3f4f4f` / 5.5.5 |
| ESP-DSP | `a53a0756833c045311ea1d79a2badf495cdfde4c` |
| Compiler | Xtensa GCC 14.2.0, crosstool-NG `esp-14.2.0_20260121` |
| ELF | `7e67911ec42e4c605815f887a89540abd1f372af52b5e1a1d3e83103f25c695f` |
| Application BIN | `ab14ec2087797d1e88c768c77445893b041d0e3c5a069f5be1b04974ee55f3c4` |
| sdkconfig | `a4c90e78e77e5b1a8726527d02bcda3ec110c6e9bba21a6f31f22ebacf7cf895` |
| compile_commands.json | `7c18c509714a7b1fbc4995f3c6bbaed82377fe442136b2ad2f9aaa4536524f3d` |
| sri_dsp.c disassembly | `623e059d55cdf0e30642bc75a36deaf84a19516e026c30899caaf86599efb886` |
| sri_multistage.c disassembly | `cad35dca82b0b343cdc22f38e927dec53c987f5d3f80fec8692f60136cb93fa2` |
| IDF size output | `8b64b746f7d3809d11542aac5f3ca9b5ccb86ee01aa6d39db1a845011fac1599` |

The SDK configuration selects ESP32-S3, a nominal 240 MHz CPU setting,
`CONFIG_DSP_OPTIMIZED=y`, a 2048-point maximum FFT, and no PSRAM. The recorded
compile commands use `-O2`. The CPU setting is a configuration, not a measured
clock or execution receipt.

## What the compiler actually produced

The linked image defines `dsps_fft2r_fc32_aes3_`,
`dsps_bit_rev_lookup_fc32_aes3`, `dsps_bit_rev2r_fc32` and the resident ESP-DSP
adapter. The exact upstream assembly uses paired floating loads/stores with
scalar floating arithmetic; see the pinned
[AES3 source](https://github.com/espressif/esp-dsp/blob/a53a0756833c045311ea1d79a2badf495cdfde4c/modules/fft/float/dsps_fft2r_fc32_aes3_.S).
The evidence supports an S3-specific optimized FFT selection. It does not
justify describing all linked DSP arithmetic as vector SIMD.

The direct float FIR within `sri_channel_feed` compiles to a hardware `loop`,
two `madd.s` instructions per coefficient (I and Q), ordinary float loads and
conditional ring wrap. The multistage FIR in `pass_first` also uses `madd.s`.
The Q15 FIR uses `mull`/`mulsh` plus explicit carry accumulation. Its wider
headroom and int64 accumulator are real work; a fixed-point representation by
itself is not evidence of faster execution.

Neither `sri_channel_feed` nor multistage `pass_first` has a 64-bit integer
division/modulus relocation. Decimation uses bounded phase counters. The
spectrum still has `__umoddi3` and `__udivdi3` for checked timestamp
interpolation when an averaged observation is emitted. A global search for
those symbols would therefore give the wrong conclusion about the per-sample
channel loop.

Both demodulation paths in this exact source contain `__divdf3` for conversion
from phase radians to hertz. The constant depends only on configured sample
rate and decimation. A subsequent candidate caches it at initialization. This
finding is the reason for that change; its removal must be checked against a
new compiled receipt. The f926 receipt cannot qualify later source.

## Static resource accounting

The diagnostic application BIN is **266,224 bytes**. The IDF size report gives:

| IDF memory category | Used bytes |
|---|---:|
| Flash code | 136,052 |
| Flash data, including application descriptor | 58,708 |
| DIRAM instruction allocation | 43,471 |
| DIRAM initialized data | 11,460 |
| DIRAM BSS | 2,224 |
| DIRAM total | 57,155 |
| Dedicated IRAM text and vectors | 16,384 |
| RTC slow | 32 |
| RTC fast | 24 |

Initialized data plus BSS is **13,684 bytes**. This is not a full memory peak.
Queues, graph workspaces, capture retention, tasks, stacks, ESP-DSP dynamic
tables and allocator overhead must be added through runtime admission and the
finite resource instrument.

The raw section list also includes `.dram0.dummy` (43,520 bytes), an alias
reservation associated with the instruction layout. Summing every section
whose name starts with `.dram` would incorrectly call that reservation static
data and risk double counting. Prefer the IDF memory-category report above.

The ELF's DWARF types also provide actual compiled state sizes. The standalone
`tools/s3_resident_elf_types.py` tool checks the ELF against the supplied
receipt, resolves typedefs, and reports all duplicate declaration sizes. In
this exact build they agree:

| Compiled type | Bytes |
|---|---:|
| `sri_iq8` | 2 |
| `sri_sample_meta` | 40 |
| `sri_spectrum` | 184 |
| `sri_channel` | 192 |
| `sri_multistage` | 400 |
| `sri_graph_channel_output` | 80 |
| `sri_observer` | 1,192 |
| `sri_graph` | 6,728 |

These are Xtensa 32-bit object layouts. Native 64-bit state sizes differ.
Later changes, including cached FM scale and new measurement fields, require
fresh extraction from their own ELF. The extractor preserves `NOT_FOUND`
and conflicting type declarations explicitly; it does not silently fill
missing target values from host types.

The diagnostic portable-backend image intentionally still links ESP-DSP for
its comparison instrument. A production `spectral-hires-sram-portable` image
does not link the ESP-DSP FFT. Backend selection and linked-library presence
are therefore reported separately.

## Next local measurements

Run the radio-disabled finite diagnostic only after board identity, memory
configuration and restoration authority are established locally. Preserve
`SRI_BENCH` numerical, timing and memory records, then compare the same inputs
and transform sizes across backends. Recheck code generation after the cached
FM scale and symmetric FIR alternatives are integrated. Retain direct FIR as
the default until actual target cost, resource and numerical evidence justify
changing it. Generated benchmarks do not qualify RF acquisition or waveform
fidelity.
