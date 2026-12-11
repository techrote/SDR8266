# Compiled DSP comparison — f34f5531

Classification: **TARGET BUILD / COMPILED CODE INSPECTION**. These are compiled
instruction, object-layout and static-section observations. No ESP32-S3 has
executed these images; throughput, latency, concurrent service, physical heap
peaks and full task stack peaks remain unmeasured.

## Exact source and artifacts

The fresh source is
[`f34f5531ca0e94090acb590028c9fbe6e44a3800`](https://github.com/techrote/SDR8266/commit/f34f5531ca0e94090acb590028c9fbe6e44a3800),
tree `4a8514611f615cedfaa2b788386dea4bbb957b04`. The
[hosted run 48698725461](https://github.com/techrote/SDR8266/actions/runs/48698725461)
built all fourteen ordinary configurations and four separately gated receiver
candidates. Its Windows native job failed later on receiver heap-report field
widths; a successful target matrix is not a claim that this entire workflow
passed. The DSP native tests had passed before that Windows failure.

The baseline artifact is ID `16480793416`, ZIP SHA-256
`40ee959fef158e7b4b66531ebf3866ef87dde0a00349f90586fe5c5e1b864540`.
The memory/backend artifact is ID `16481110697`, ZIP SHA-256
`08b5b2f1dc0ffc8b374bf9785edc987a1cebb1ed5b35209010a8152173033712`.
Both archive hashes were checked after download. All **282 files** declared
by the fourteen ordinary target receipts were rehashed and matched. The
compiled-type records were also checked against each receipt's source and ELF.

The principal inspected image is `diagnostic-sram-esp-dsp`:

| Item | Identity |
|---|---|
| ELF SHA-256 | `57d9098cfc1f836843e73a51a113f65143b37cf4eddf457cb8d3daee457b5905` |
| Application BIN SHA-256 | `959e027cab29c4227657ac26c6fc14252321342a899533dc5581e452e34c98b4` |
| SDK configuration SHA-256 | `a4c90e78e77e5b1a8726527d02bcda3ec110c6e9bba21a6f31f22ebacf7cf895` |
| Compile commands SHA-256 | `a5561bfcac680899cd3edd393697c330892e33437012f4276da1b24149a7f2b0` |
| DSP object disassembly SHA-256 | `2224eed168788caf27632124d11af3552067b7fde1edac6d15697c5c0d8fa70f` |
| Multistage object disassembly SHA-256 | `b0f57f0ba63e5f4a8432da18713acd4517aff010c2f9ad25134a0b86785c4a1a` |
| ESP-IDF 5.5.5 | `b774170ff46c393eeb5e495ea37936038d3f4f4f` |
| ESP-DSP | `a53a0756833c045311ea1d79a2badf495cdfde4c` |

Compiler and flags remain Xtensa GCC 14.2.0, crosstool-NG
`esp-14.2.0_20260121`, `-O2`. The diagnostic portable image's ELF is
`dc0dabb68f8d0d6e9e090311dae93cf3aade5069e3842fce508881ea7ec77f3c`.
The production portable spectral image's ELF is
`e1f21efa577479c3f7bbdccd072a14ac19f23d6f9f0cfcd00db28bae3492f12f`.
The diagnostic portable image intentionally links both FFT implementations;
the production portable image does not link the ESP-DSP FFT. The machine-readable
`COMPILED-DSP-F34.json` retains receipt hashes, per-image identities, compiled
types, symbol sizes and function-scoped external-call relocations.

## Cached FM conversion and actual FIR instructions

Compared with the earlier source-bound
[f926 inspection](COMPILED-DSP-F926.md), **both** `sri_channel_feed` and multistage
`pass_first` have lost their per-output `__divdf3` call. After `atan2f`, the
fresh multistage object loads the cached scale at function offset `0x4e5` and
uses `mul.s` at `0x4eb`. The scale is now computed at initialization. Neither
hot function has a 64-bit integer division or modulus relocation. This does
not eliminate the deliberate periodic trigonometric NCO re-anchoring in the
first stage or the square root/phase computation when demodulation is enabled.

Both direct and symmetric FIR alternatives are genuinely compiled. Within
multistage `pass_first`, the float direct loop is at `0x19c..0x1b6`; the
symmetric loop is at `0x118..0x157`. Direct processing uses two `madd.s` per
coefficient for I/Q. Symmetric processing first adds each mirrored I/Q pair
with two `add.s`, then uses two `madd.s`, followed by the center coefficient.

The Q15 direct loop at `0x34c..0x38b` uses two `mull` and two `mulsh` per
coefficient. The symmetric loop widens both history values before addition,
as required by its extreme-int32 correctness contract. Its pair multiplication
therefore compiles to **six `mull` and two `muluh`**, plus multiword additions,
carry handling and ring movement. The center retains two `mull` and two `mulsh`.

| Dot product, 129 taps and one I/Q output | Direct | Symmetric |
|---|---:|---:|
| Float `madd.s` executions | 258 | 130 |
| Float pair `add.s` executions | 0 | 128 |
| Q15 integer multiply instructions | 516 | 516 |

These are counts of the specified loop bodies and center term, **not cycles**.
They exclude addressing, branches, conversion and surrounding pipeline work.
The symmetric float path reduces multiplier operations but replaces them with
pair additions; the general wide Q15 path does not reduce the compiled integer
multiply instruction count at all. A source-level count of half as many
coefficients would therefore be a misleading prediction of target speed.

The image defines the actual S3-specific ESP-DSP symbols
`dsps_fft2r_fc32_aes3_` and `dsps_bit_rev_lookup_fc32_aes3`. The pinned
[upstream AES3 implementation](https://github.com/espressif/esp-dsp/blob/a53a0756833c045311ea1d79a2badf495cdfde4c/modules/fft/float/dsps_fft2r_fc32_aes3_.S)
uses paired floating loads/stores with scalar floating arithmetic. This supports
an optimized S3 FFT selection; it does not establish a blanket SIMD claim for
these FIR kernels or for all DSP operations in the image.

## Static memory and compiler frames

All fourteen fresh target ELFs report consistent target sizes through DWARF:

| Compiled type | f926 bytes | f34 bytes |
|---|---:|---:|
| `sri_iq8` | 2 | 2 |
| `sri_sample_meta` | 40 | 40 |
| `sri_spectrum` | 184 | 184 |
| `sri_channel` | 192 | 192 |
| `sri_multistage` | 400 | 400 |
| `sri_graph_channel_output` | 80 | 88 |
| `sri_observer` | 1,192 | 1,192 |
| `sri_graph` | 6,728 | 7,832 |
| `sri_band_measurement` | absent | 64 |

Cached FM scale fits existing alignment padding in the two target DSP states;
their compiled sizes did not increase. The graph gains measurement/reporting
state and the channel record gains its FM-validity mask. These are actual
32-bit target layouts; native 64-bit `sizeof` values are not substitutes.

| Diagnostic optimized image resource | f926 | f34 | Change |
|---|---:|---:|---:|
| Application BIN bytes | 266,224 | 274,896 | +8,672 |
| Flash code bytes | 136,052 | 142,764 | +6,712 |
| Flash data including descriptor | 58,708 | 60,676 | +1,968 |
| DIRAM initialized data | 11,460 | 11,460 | 0 |
| DIRAM BSS | 2,224 | 2,224 | 0 |
| DIRAM instruction allocation | 43,471 | 43,471 | 0 |
| Dedicated IRAM text/vectors | 16,384 | 16,384 | 0 |

BIN size includes image layout and padding, so it need not equal the sum of
code/data changes. Initialized data plus BSS remains **13,684 bytes**. The
`.dram0.dummy` 43,520-byte instruction alias reservation is kept separate and
must not be counted again as static data. This image increase contains the
expanded diagnostic, measurements, graph and other cumulative work; it cannot
be attributed exclusively to one DSP optimization.

The linked ELF symbol table and object entry instructions also show:

| Function | Text f926 → f34 | Individual entry frame f926 → f34 |
|---|---:|---:|
| `sri_channel_feed` | 1,647 → 2,125 bytes | 144 → 160 bytes |
| Multistage `pass_first` | 914 → 1,386 bytes | 128 → 160 bytes |

An entry frame is a property of one compiled function. It is not a complete
task stack requirement: nested calls, interrupt context and stack high-water
measurements remain necessary. Likewise none of these static values measures
graph workspace, queue, retention, allocator or ESP-DSP table peaks.

## Candidate decision and remaining measurements

Keep direct float FIR as the ordinary channel default. Retain float symmetric,
Q15 direct and Q15 symmetric as selectable, numerically qualified alternatives.
The static evidence supports cached FM scale as a removal of unnecessary work,
but does not establish its speedup or justify a new fastest-backend claim.

The finite radio-disabled diagnostic now contains matched direct/symmetric
cases and rich envelope/FM cases with explicit generated-input numerical
checks. Local execution must measure medians, tails, full service costs,
allocation outcomes and queue behavior before selecting a backend by speed.
The diagnostic's global ESP-DSP table is initialized for 2048 points; subsequent
profile service sweeps are needed to capture each production profile's actual
table and memory context. A pure FFT timing is not an integrated profile budget.

This report qualifies only f34 source. Later spectrum timestamp and 100%-mass
endpoint corrections, and the proposed fast generated source, need their own
build receipts. No generated population or compiled optimized symbol qualifies
RF sensitivity, calibration, physical waveform fidelity or sustained receive.
