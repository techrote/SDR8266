# Compiled source and DSP inspection — a04e4bef

Classification: **TARGET BUILD / COMPILED CODE INSPECTION**. No hardware was
executed. The instruction and object-layout findings below do not establish
target timing, live acquisition, concurrent deadlines or physical memory peaks.

## Source and verification

Source
[`a04e4bef5903013c17abbd4ac6b548008c07891c`](https://github.com/techrote/SDR8266/commit/a04e4bef5903013c17abbd4ac6b548008c07891c),
tree `a99b9078ec7f5b4109e4a72b8b79651bd61b4b65`, passed the complete
[workflow run 48702059032](https://github.com/techrote/SDR8266/actions/runs/48702059032).
That run includes fifteen ordinary ESP32-S3 configurations, four separately
gated receiver builds, native Linux/Windows, browser integration, and the
portable Windows evaluator checks.

Both ordinary target artifact ZIPs were verified after download:

| Artifact | ID | Archive SHA-256 |
|---|---:|---|
| Baseline | 16482571091 | `7508874f18f2727b1671db2a2ceb74baeee24648c8a15ff17647bf2b13b869fa` |
| Memory/backend/source alternatives | 16483140383 | `5cd8a297b417d72e483552b572b1fb7f2a949312da3925c05a0a96bc066df763` |

All **336 declared files across fifteen ordinary receipts** were rehashed and
matched. Compiled-type records match each source/tree and ELF hash. The primary
inspection uses `diagnostic-sram-esp-dsp-lookup`:

| Item | SHA-256 |
|---|---|
| ELF | `ca2265e376ff1306c3603b40593c513433ea2e79fde08be31558a7670278d2b9` |
| Application BIN | `5d865980cf71117a442985c76175271e47c11b2e791e25e74b347569da5afbcc` |
| SDK configuration | `a4c90e78e77e5b1a8726527d02bcda3ec110c6e9bba21a6f31f22ebacf7cf895` |
| Compile commands | `dff46da0645bc5f51813395fdd0502f9096a44939be96c3f1d4d2182fa201129` |
| Fast-source object disassembly | `58050f304b2f0604bede498c4bce17acc9d01b68f23661506306a368be1fa02a` |
| Measurement object disassembly | `82fabc7b878e35fe555158e01ab973c1a882380077e62ce450464879a73d230b` |
| Source-benchmark object disassembly | `8e89fadf639f9f6fe3420c75f9a84be1d8141aa0d59605f3c95d4ebae16bad4d` |

The compiler remains Xtensa GCC 14.2.0 with `-O2`, ESP-IDF 5.5.5 at
`b774170ff46c393eeb5e495ea37936038d3f4f4f`, and ESP-DSP at
`a53a0756833c045311ea1d79a2badf495cdfde4c`. Exact per-image identities, source
checks, function sizes and external-call relocations are retained in
`COMPILED-DSP-A04.json`.

## Generated source: expensive work moved out of the sample loop

The actual target `sri_signal_fast_generate` is **412 text bytes** with a
**64-byte individual entry frame**. Its sample loop, function offsets
`0xba..0x184`, contains integer hashing, threshold loads/comparisons, index
updates and byte stores. It contains no floating instructions, trigonometric
calls, division instructions or function calls.

There is one `__umoddi3` call at offset `0x83`, before the loop, to establish
`first_index % sample_rate`. The constant `%25` phase calculation has been
strength-reduced to integer operations by the compiler. Per-sample phase and
event-period movement use bounded counters. Searching the entire source object
for `sin`, `cos` or division would incorrectly characterize the hot loop:
those operations remain in table preparation and initialization.

The target DWARF sizes are `sri_signal_fast = 1608` and
`sri_signal_quantizer = 16` bytes. The table is prepared from the retained
analytic expression with the same operation order and half-away rounding.
Native exhaustive noise-code and partition tests qualify equality on their
explicit populations. The finite target source benchmark also compares both
generators, alternates timing order and reports preparation separately. Its
presence in the binary is not an observed numerical/timing result.

The retained analytic generator is 1,583 text bytes in the same ELF. That
function contains additional signal families, so comparing its total code size
with the specialized EVENT/MULTITONE lookup function is not a matched workload
performance comparison. The source choice remains explicit in configuration.

## Measurement and DSP findings

The cached FM conversion remains in place. `sri_channel_feed` and multistage
`pass_first` have no `__divdf3` or 64-bit integer division/modulus relocation.
Their individual entry frames remain 160 bytes. The symmetric FIR instruction
tradeoffs from [the f34 inspection](COMPILED-DSP-F34.md) remain applicable to
these unchanged FIR kernels; they still require actual target timing.

The a04 measurement helper is 1,295 text bytes with a 192-byte individual
entry frame. The two bounded bin passes each call `fmaxf` once per selected
bin, despite previously validated finite, nonnegative powers and noise floor.
This motivates a subsequent equivalent comparison/subtraction candidate:
`p > floor ? p - floor : 0`. The source-level reasoning and independent
measurement gate do not prove that a later compiler removed the calls; that
needs a fresh object inspection.

`sri_band_region_hz` contains two software double divisions and two `ceil`
calls. In a04, the graph calls it for each spectral observation, although
configured FFT size, sample rate and selected region are constant throughout
that graph lifetime. Caching its admitted bin geometry at initialization is a
separate integration improvement. Again, a04 is evidence of the original work,
not a receipt for the later cached graph.

## Compiled state and library allocation requirements

The diagnostic optimized BIN is **280,832 bytes**. Static initialized data plus
BSS is **13,692 bytes** (11,460 data and 2,232 BSS); flash code is 147,136 bytes
and flash data including the application descriptor is 62,228 bytes. These are
cumulative image values, not the isolated cost of the source optimization.
The graph state is 8,048 bytes; spectrum/channel/multistage remain
184/192/400 bytes. The `.dram0.dummy` instruction alias is kept separate from
initialized data and BSS. Task, queue and capture allocations require their
own domain accounting and later measured peaks.

The pinned ESP-DSP
[initialization source](https://github.com/espressif/esp-dsp/blob/a53a0756833c045311ea1d79a2badf495cdfde4c/modules/fft/float/dsps_fft2r_fc32_ansi.c)
and [bit-reversal sizes](https://github.com/espressif/esp-dsp/blob/a53a0756833c045311ea1d79a2badf495cdfde4c/modules/fft/float/dsps_fft2r_bitrev_tables_fc32.c)
give these additional allocation payloads:

| Initialized maximum FFT | Dynamic twiddle bytes | Dynamic bit-reversal bytes | Total requested payload |
|---|---:|---:|---:|
| 64 | 0 | 112 | 112 |
| 128 | 0 | 224 | 224 |
| 256 | 0 | 480 | 480 |
| 512 | 0 | 960 | 960 |
| 1,024 | 0 | 1,984 | 1,984 |
| 2,048 | 8,192 | 3,968 | 12,160 |

These figures are derived requirements, not measured heap consumption.
Allocator metadata, alignment and memory-domain policy are excluded. For sizes
up to 1024 the S3 library uses its SDK/ROM table pointer; the map resolves
`dsps_fft2r_w_table_fc32_1024` at `0x3fcefff8`. Do not add an invented per-profile
twiddle heap allocation in that case. The diagnostic initializes 2048 once;
ordinary graph initialization uses its own configured transform size. The
actual internal/PSRAM distribution of `malloc`/`memalign` allocations must be
observed through the finite heap-delta instrument.

## Scope of the next checkpoint

The optional threshold power compressor, equivalent maximum cleanup, and
cached measurement geometry are later source than a04. Their own target
receipt and object inspection must confirm implementation and layout. Keep
the reference compressor and direct float FIR defaults pending runtime
evidence. A compiled integer source loop and linked optimized FFT cannot
qualify sustained receiver operation, physical acquisition fidelity, calibrated
RF levels or the available deadline margin.
