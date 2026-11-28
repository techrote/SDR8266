# Independent firmware review — BYTEBANG-TV-001

**Disposition:** software control and portable-core review findings below are
resolved in the reviewed source. Target compilation and host execution are
separate gates; physical streaming and signal qualification remain NOT RUN.
This review does not authorize flashing, GPIO changes, or RF operation.

Specialist A implemented the portable core and ESP8266 specimen. Specialist B
implemented ESP32-S3 specimens and independently reviewed A's control path. A
independently reviewed B's parser, frame ownership, and stop path. The principal
integrator also reviewed both and ran cross-language waveform reconstruction.
The reviewers did not claim independent physical measurements.

## Source identity

Review base: [bdc7d4b5280a2ef777583fd167e2090c0d0b65bc](https://github.com/techrote/SDR8266/commit/bdc7d4b5280a2ef777583fd167e2090c0d0b65bc).
These exact Git blob identities identify the reviewed implementation and fixtures.
The S3 main file additionally contains a wording correction clarifying that START
acknowledges a request; it does not assert that asynchronous peripheral setup has
already succeeded. The ESP8266 main/helper and native tests additionally contain
the reviewed halt-time latching correction described below.

| Path | Reviewed Git blob SHA |
|---|---|
| `specimens/bytebang-tv-001/common/bytebang_core.h` | `5cc6fd0cb7a6aa01f3922b263d81be45085b2894` |
| `specimens/bytebang-tv-001/common/bytebang_protocol.h` | `26be1f4d9e61d60ddb144946530eff09889cb63d` |
| `specimens/bytebang-tv-001/esp8266/src/main.cpp` | `3e3be8660629a6e14d399c0ce4fb32b458f660f4` |
| `specimens/bytebang-tv-001/esp8266/src/elapsed_clock.h` | `70e65150c62d4501f6aa38410448a902a143aaf7` |
| `specimens/bytebang-tv-001/esp32s3/src/main.cpp` | `a48227601b1be23ff090b2ea38de841c62569512` |
| `specimens/bytebang-tv-001/esp32s3/src/protocol_limits.h` | `7a8a73b970e0506995694b9212a923fb5ab790a1` |
| `specimens/bytebang-tv-001/esp32s3/test_protocol.cpp` | `5f18cde591d83798f5fe73ed982851dd2e1c73f5` |
| `tests/bytebang/native/core_checks.cpp` | `bccd477fb02846e874bee23f932e92498d8d71f8` |
| `tests/bytebang/test_native_core.py` | `70a572f3906c710044da456d3e29fa4ac8b5a4e7` |

## Findings and corrections

| Finding | Consequence before correction | Resolution and verification |
|---|---|---|
| ESP8266 I2S output shares GPIO3 with UART0 RX | A typical USB bridge would continue driving the same net; serial control could be lost and electrical contention introduced. | The specimen never maps any pin to I2S. It is explicitly I2S-SLC-INTERNAL. This constraint is documented in [ESP8266.md](ESP8266.md). |
| A malformed ARM or CONFIG could retain a previous valid ESP8266 arm | `ARM 1000`, an invalid mutation, then START could use stale authorization. | The actual firmware parser is now the shared explicit-length parser; error handling invalidates an arm. Invalid re-arm also clears it in StreamGuard. Native rejection and restart cases pass. |
| Embedded NUL could truncate an ESP8266 command before validation | Bytes after NUL could be ignored by a C-string tokenizer. | The production parser validates every received byte against the explicit line length before tokenisation. Embedded NUL, prohibited control bytes, non-ASCII, overflow integers and extra arguments are rejected. The native test calls that same parser. |
| S3 BENCH retained a prior arm | A failed benchmark command could leave an older start authority live. | BENCH now clears the arm before argument parsing; CONFIG and ARM have the same invalidation policy. The branch was inspected in the actual command handler. |
| S3 stripped CR anywhere in a command | `ST\rART` could become START. | The production USB loop now uses the tested LineReceiver. It admits LF and terminal CRLF, and rejects embedded/repeated CR, NUL, non-ASCII, and oversized lines. Invalid framing clears the arm and requests stop. |
| S3 numeric conversions could wrap or accept signs without strict validation | An oversized decimal input could become an admitted duration or dimension. | The exact target parse_u32 helper rejects signs, suffixes and values above UINT32_MAX without modifying the destination. Its native adversarial tests pass. |
| ESP8266 DMA descriptor-index arithmetic could introduce division helpers into an ISR | A toolchain could emit a helper outside IRAM. | The ISR now matches one of eight descriptor addresses without division. ELF inspection places the ISR, halt function and system_get_time in IRAM. |
| Refilled ESP8266 DMA descriptors needed an explicit publication contract | Readiness and descriptor owner could otherwise be interpreted inconsistently during reuse. | Data is written first, owner restored, a memory barrier applied, and readiness published under a brief SLC IRQ mask. Late producer/order/descriptor faults stop the experiment and remain visible in telemetry. Hardware prefetch is still unmeasured. |
| ESP8266 deferred stop finalization extended reported elapsed time | An ISR stop could be timed at later main-loop cleanup; a later STOP could include idle time. A zero clock value also acted as an implicit inactive sentinel. | The production ElapsedClock latches the first software halt timestamp. Repeated halts and deferred acknowledgement preserve it; explicit state replaces the zero sentinel. The exact helper passes native delayed/repeated halt, boot, wraparound and restart tests. Physical last-bit timing remains unmeasured. |
| ESP8266 start unmasked the interrupt before the final I2S enable write | A pending fault ISR could halt output, then resumed start code could enable I2S again. | Independent re-review found the ordering race. I2S is now enabled while SLC interrupts remain masked, and interrupt unmasking is the final start action; a subsequent ISR halt cannot be overwritten by remaining start code. Target fault-injection remains NOT RUN. |

The S3 SPI path was also reviewed for stack descriptor lifetime: a transaction
whose completion is unresolved cannot be allowed to outlive its stack storage.
The implemented exceptional path disconnects pins and restarts into the stopped
boot state. That source property is not a measurement of electrical stop latency.

## Exact protocol and resource bounds

The command names and JSON envelope are shared; backend limits intentionally
remain different. Each response carries `protocol: BYTEBANG/1`, a boolean `ok`,
and a command discriminator. A host should match replies to the requested
command and retain asynchronous events separately.

| Property | ESP8266 | ESP32-S3 |
|---|---|---|
| Received command storage | 160 bytes; at most 159 pre-LF bytes, including any CR/TAB delimiters | 160 bytes; at most 159 printable payload bytes, with optional terminal CR outside the payload |
| Control-byte handling | CR/TAB are token delimiters; NUL and other prohibited control bytes are rejected | Only LF or terminal CRLF framing; embedded/repeated CR, TAB/NUL/non-ASCII are rejected |
| Decimal numeric range | Unsigned decimal only, no sign/suffix; explicit UINT32_MAX overflow rejection | Same numeric policy using the exact target helper |
| Source raster | 1–320 × 1–240, also constrained by line-bit geometry | Same portable-core bounds, plus complete-frame memory budget |
| Admitted bitclock requests | 4, 8, 10, 16, 20, 40, 80 Mbit/s | 2, 4, 8, 16 Mbit/s |
| ARM duration | 100–5,000 ms | 1–30,000 ms for digital images; radio-disabled build refuses ARM/START |
| Arm lifetime before START | Five seconds | Five seconds |
| BENCH | 1–625 lines | 1–4,096 lines |
| DMA/source storage | Eight static 640-byte line buffers and eight 12-byte descriptors | Two bounded DMA-capable internal-memory frame buffers; each frame at most 100,000 bytes, plus driver DMA buffers |
| Stop semantics | Stop request disables I2S and requests SLC stop; completion telemetry remains internal | STOP acknowledges a request; STATUS must establish software completion; driver waits can delay termination |

The S3 USB loop was inspected to verify that it invokes
`bytebang_s3::LineReceiver::push` directly and does not bypass its native-tested
framing policy. The ESP8266 command path invokes
`bytebang::parse_command(line, received_length)` directly. These are production
helpers, not separate test-only parser copies.

## Native verification

Seven portable-core/control cases passed using the exact reviewed sources:

- All 256 input levels: PWM density, ordered-PDM density, first-order sigma-delta
  accumulator bounds and exact long-period density.
- Chunk-boundary state continuity and packed-bit equality.
- Analytic PAL half-line sync checks across seven requested clocks; field parity,
  row count, PAL312 geometry and TAL broad marker checks.
- Optimised run writer versus scalar per-bit output across three profiles,
  three encoders and four clock rates; animated scene differences and word order.
- Invalid enum, geometry, clock, destination capacity and null-pointer rejection
  without changing the destination buffer.
- Timer wrap, arm expiry, rejected re-arm, underrun/fault recovery, and the exact
  production ESP8266 command parser's malformed-input cases.
- The actual ESP8266 halt timestamp helper: idle/boot state, zero start timestamp,
  delayed cleanup, repeated stop, 32-bit clock wrap and restart.

Command: `python -m unittest discover -s tests/bytebang -p test_native_core.py -v`.
These seven unittest methods invoke C++ cases; their numerous internal assertions
are not reported as separate device tests.
Specialist B independently reran all seven cases after reviewing the elapsed
helper and confirmed that the test includes the production header directly.

A independently rebuilt and executed the S3 target-parser test with undefined
behaviour checks enabled, using Debian g++ 14.2.0:

```sh
g++ -std=c++11 -O2 -Wall -Wextra -Werror -fsanitize=undefined \
  -fno-sanitize-recover=all \
  specimens/bytebang-tv-001/esp32s3/test_protocol.cpp -o review-s3-protocol
./review-s3-protocol
```

Result: `BYTEBANG S3 command bounds and framing: PASS`, with no sanitizer report.
The test covers both valid newline forms, embedded/repeated CR, embedded NUL,
non-ASCII, oversized lines, extra tokens, and decimal overflow/sign/suffix cases.
It does not emulate the ESP-IDF peripheral drivers or prove physical stop timing.

The principal integrator separately ran an independent Python decoder against
actual portable C++ waveform exports. Its integrated qualification report is the
source for that broader campaign's counts and artifact hashes; it is not part of
the S3 parser test above.

## Compilation and evidence boundary

The ESP8266 source before the final elapsed-time correction compiled locally
with the pinned framework and Xtensa toolchain. That checkpoint image was
279,696 bytes with SHA-256
`766eaf3bfda0cffb1aa15c41156853dfdfa20e12c03d9e1616cee66d8099e43c`.
PlatformIO reported RAM 39,420 / 81,920 bytes and flash 275,539 / 1,044,464 bytes.
The final pin-only rebuild completed successfully in 6.03 seconds. Image length,
linker flash usage, and runtime heap are distinct quantities.

That checkpoint's ELF symbol inspection found:

| Symbol | Address | Meaning |
|---|---|---|
| halt_dma_isr | `0x401000fc` | IRAM placement |
| dma_isr | `0x40100190` | IRAM placement |
| system_get_time | `0x40105f70` | IRAM placement |

This local checkpoint compilation is COMPILED evidence. It does not cover the
subsequent halt-time helper/source change; the corrected source requires its own
target build. Hosted run/artifact links and final source identity belong to the
integrated qualification handover. The first
hosted ESP8266 build predates the parser corrections and must not be presented as
the final fixed candidate.

## Remaining physical gates and implementation limits

No board was flashed or used for a physical experiment in this mission. Current
board-to-port mapping, board-specific flash authority, private backup/rollback,
GPIO ownership and the actual USB bridge/native-USB arrangement must be checked
before a physical continuation.

Internal descriptor completions, I2S queue callbacks and SPI driver clock reports
do not independently establish the pin waveform. ESP8266 output remains internal;
S3 pins are idle at boot and can be enabled only by a finite digital experiment.
The S3 renderer uses complete precomputed frames and may repeat one while the
next is rendered. Its encoder state resets per precomputed frame; continuous
sigma-delta/PDM carry across frame swaps is not claimed. The SPI backend has
transaction gaps; continuous television timing cannot be inferred from its clock
setting or submitted byte count. I2S callbacks detect queue overflow but do not
provide complete physical underrun observation.

CPU utilisation and temperature remain unavailable rather than inferred from
nominal clocks. DMA deadline handling, FIFO prefetch, scheduler latency, frame
changes, watchdog behaviour and actual stop latency require identified-device
runs and independent waveform observation. Analogue reconstruction, RF spectrum,
RF modulation and real receiver decoding are separate unperformed gates.

The native-radio specimen contains no custom RF transmission implementation and
refuses RF start. This review does not transfer earlier 2.4 GHz research authority
to conventional television bands or establish a controlled RF fixture.
