# Compiled DSP inspection — 8216a5c1

Classification: **TARGET BUILD / COMPILED CODE INSPECTION**. This report records
actual linked ESP32-S3 objects and debug types. It contains no target runtime,
physical acquisition, sustained deadline, power-consumption or heap-peak claim.

## Source and independently checked artifacts

Source [`8216a5c1d771fc68346f3503a2026cbde978558a`](https://github.com/techrote/SDR8266/commit/8216a5c1d771fc68346f3503a2026cbde978558a),
tree `313e064046dcd96af6470e1eaac45a90c998c4d0`, passed the complete
[workflow 48705584094](https://github.com/techrote/SDR8266/actions/runs/48705584094).
Its sixteen ordinary target configurations, four separately gated receiver
builds, native Linux/Windows, browser and portable Windows evaluator jobs all
completed successfully. This inspection covers the ordinary target artifacts.

| Artifact | ID | Archive SHA-256 |
|---|---:|---|
| Baseline | 16483264023 | `940c9c0a356fccd1771b11e564ecf5928dc5153673752f066e9d960b212937fe` |
| Memory/backend/source/compressor alternatives | 16484251510 | `f396c6f14b9cd26e9839e38f407ada2e37e6f7bb11150392df8a21ff69e87f40` |

Both archive hashes matched the downloaded bytes. All **374 declared files
across sixteen receipts** were rehashed successfully. All **114 declared source
files** were independently hashed from the exact Git commit and matched.
Compiled-type records match the commit, tree and ELF hashes and contain no
conflicting type sizes. The primary profile is
`diagnostic-sram-esp-dsp-lookup-log10`:

| Item | SHA-256 |
|---|---|
| ELF | `07b9845a7ea27508efba532923e0c5ee97520b353a97b4f256b950fde7e7acb8` |
| Application BIN | `273561254fdcb553856c95630ed005356df30c7915387017e78f083288fd7be6` |
| SDK configuration | `a4c90e78e77e5b1a8726527d02bcda3ec110c6e9bba21a6f31f22ebacf7cf895` |
| Compile commands | `1dbbccb51f5f1d9350a4b31ec6360b498947b1f0272262c3f7c9a37838a19f88` |
| DSP object disassembly | `1cee5483df03338d37722aaee017cf91b7b283135a47422f9671f7202b374f1e` |
| Measurement object disassembly | `b948016a7ef00b847b9b27c7fff6b78a18a491e79c6c087325573b5e524574ed` |
| Graph object disassembly | `003fef30ef15fd6f1a441b3074365a96a465d189c8c347c162b5161ccad9247f` |
| Compiled types | `49d6cafd47f369732baf3117402b6aa8cc1cfae5e278aa494f7457c027db27ff` |

The compiler is Xtensa GCC 14.2.0, crosstool-NG esp-14.2.0_20260121, with `-O2`.
ESP-IDF 5.5.5 remains pinned at
`b774170ff46c393eeb5e495ea37936038d3f4f4f` and ESP-DSP at
`a53a0756833c045311ea1d79a2badf495cdfde4c`. Exact per-profile files,
section sizes, type sizes and call relocations are retained in
[COMPILED-DSP-8216.json](COMPILED-DSP-8216.json).

The compile commands use an `@toolchain/cflags` response file not retained in
this older artifact set. Its absence prevents attributing a code-generation
choice to a specific hidden flag from this receipt alone. Subsequent receipts
are being extended to include the response files. SDK/configuration and
source pins remain recoverable here.

## Verified hot-path changes

| Function | a04 linked text (B) | 8216 linked text (B) | a04 entry frame (B) | 8216 entry frame (B) |
|---|---:|---:|---:|---:|
| `sri_band_measure` | 1,295 | 1,062 | 192 | 144 |
| Graph `spectrum_sink` | 490 | 402 | 160 | 160 |
| Reference `sri_power_code` | 133 | 133 | 48 | 48 |
| Threshold `sri_power_code_threshold` | absent | 84 | absent | 64 |

**Linked text sizes come from ELF symbols.** Object disassembly offsets are
pre-link values; relaxation changes some lengths. For example the graph
callback is 414 bytes before relaxation and 402 bytes after linking. The map
identifies its owning `sri_graph.c.obj`, distinguishing it from a separate
40-byte callback with the same local name in the diagnostic. An individual
entry frame is not the maximum task stack use or total nested call-chain depth.

Both per-bin `fmaxf` calls have disappeared from `sri_band_measure`. The two
passes now use comparison/subtraction for previously validated finite,
nonnegative powers and floor. The independent numerical gate remains the
basis for equivalence; the fresh object confirms the intended call removal.
Scalar normalization divisions and the final square root remain per
observation. The helper is not a zero-cost operation and should still be
included in finite target service measurements.

The graph spectral callback no longer calls `sri_band_region_hz`; admitted
region geometry is cached at graph initialization. The removed helper has
two software double divisions and two `ceil` calls, as recorded in the a04
inspection. Its absence removes those repeated geometry operations from this
callback. A separate `__udivdi3` timestamp calculation remains, so this finding
must not be described as removal of every division from spectral delivery.

The cached FM conversion and bounded decimation counters remain compiled into
`sri_channel_feed` and multistage `pass_first`; neither contains a software
double-division or 64-bit modulus relocation. Their linked text sizes are
2,125 and 1,386 bytes and individual entry frames are both 160 bytes. The
symmetric FIR tradeoffs documented in the [f34 report](COMPILED-DSP-F34.md)
remain relevant; no runtime acceleration claim follows from coefficient
symmetry alone.

## Optional threshold compressor: what this image actually contains

The new compressor has the bounded binary search and an immutable
**1,020-byte `sri_power_threshold_bits` object in `.flash.rodata`**. That object
is linked in **all sixteen images**, including profiles whose configured
default is `log10`. The common graph permits runtime selection, so the table
is not a dynamic allocation or a cost exclusive to a threshold-selected
configuration. The spectrum state is still 184 bytes: the enum fits existing
padding. The existing N-byte compact-code buffer is reused.

The search loop uses integer loads, comparisons and index updates. Its source
performs eight threshold comparisons for positive values; the initial float
comparison handles NaN and nonpositive values. The actual 8216 object also
contains an **out-of-line four-byte `memcpy` call per positive encoded bin** at
object offset `0x1c`. Thus the source-level removal of logarithms is not the same
as a call-free encoder. The reference function still calls `log10f` and
`floorf`; neither linked function size nor these call counts establish runtime
latency, cache behavior or a speed ratio.

A later focused candidate, source
[`ca75b1a169a52e47d08c9655c4beba7e35bebf6f`](https://github.com/techrote/SDR8266/commit/ca75b1a169a52e47d08c9655c4beba7e35bebf6f),
uses a C union object-representation access instead. It avoids aliasing pointer
casts and follows the compiler's documented
[union-access rule](https://gcc.gnu.org/onlinedocs/gcc-14.2.0/gcc/Optimize-Options.html).
It passed native Linux/Windows qualification in
[48706875056](https://github.com/techrote/SDR8266/actions/runs/48706875056), including
2,105,579 scalar cases and 45,120 streamed bins. That is later source than the
ELF examined here; actual call removal needs its own target inspection. The
log10 compressor remains the production default.

## Compiled state, image size and allocation boundaries

The primary application BIN is **289,696 bytes**. Relative to a04's 280,832-byte
image, this cumulative diagnostic adds 8,864 bytes, including new finite
compression benchmarks, telemetry and other integrated work. It is not an
isolated estimate of one kernel's flash cost. Its 154,404 flash-code bytes
and 63,828 flash-data/app-description bytes are reported by the SDK size tool.
Initialized data plus BSS remain **13,692 bytes** (11,460 + 2,232). The 43,520-byte
`.dram0.dummy` alias is kept separate rather than counted again as static data.

| Actual target type | Bytes |
|---|---:|
| Spectrum state | 184 |
| Single channel state | 192 |
| Multistage channel state | 400 |
| Per-channel graph output state | 88 |
| Band measurement | 64 |
| Whole graph | 8,064 |
| Enclosing finite run owner | 15,136 |

The graph and enclosing owner each grow by 16 bytes relative to a04; the owner
already contains the graph and must not be charged twice. This report does not
sum task/queue/retention allocations; those are covered by the per-image
`task-resources.json` receipts and the architecture resource report.

The DSP caller-workspace formulas are unchanged: portable spectrum 23N bytes,
external FFT spectrum 19N bytes, excluding the state and ESP-DSP's separate
initialization allocations. The default float 4×4 channel uses 1,216 kernel
workspace bytes and 144 input samples of delay; 4×8 uses 1,984 bytes and 272
samples of delay. The linked threshold table is flash data, not an additional
workspace request. The pinned ESP-DSP table payload requirements and their
ROM-table distinction remain documented in [the a04 report](COMPILED-DSP-A04.md).
Allocator overhead, memory-domain policy, PSRAM access costs and actual
maximum occupancy remain device measurements for the finite local sequence.
