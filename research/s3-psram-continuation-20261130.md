# S3 PSRAM continuation — 2026-11-30

## Ownership and scope

The owner resumed this chat for the ESP32-S3 PSRAM investigation after moving
ESP8266 duties to a fresh chat. This chat owns COM27 and, when available,
COM16. The three ESP8266s and RP2040/ESP8285 hybrid are excluded. No ESP8266
port was opened in this increment. The S3 work uses branch
`campaign/s3-psram` and worktree `C:/cyd-diviner/SDR8266-s3-psram`, based on
`b6ec0780edb52827cd011a4df909d61279054da1`. Keep changes confined to S3
specimens/evidence rather than replacing the principal campaign's active plan.

## Problem and resolved uncertainty

The previous COM27 IQTEL2 image used a 14,536-byte internal telemetry block.
It passed radio initialization but failed at FIR setup (status 1/detail 4),
before acquisition. An earlier octal-PSRAM configuration failed to link because
static sections extended past the RF-ring boundary. Its failure did not
establish working PSRAM hardware configuration.

Fresh ROM identification reconfirmed ESP32-S3 rev0.2, embedded 4 MiB XMC flash
and 2 MiB PSRAM (AP_3v3). Espressif's FH4R2 package listing specifies quad
PSRAM, consistent with that report. A new radio-disabled probe establishes
working quad mode at 40 MHz, reports 2 MiB physical/capability-heap size and
passes zeroing, three-pattern/host-checksum and release checks on three buffer
sizes through 1 MiB. It also exercises an injected allocation failure.
See the [specimen](../specimens/s3-psram-probe/README.md) and
[physical receipt](../evidence/physical/auxiliary/s3-psram-probe-20261130/com27-memory-result.json).

These tests validate the selected working mode and the tested memory blocks.
They do not qualify RF capture, full-address memory stability, PSRAM throughput
or the real receiver's allocation-failure handling.

## Restoration

COM27 was flashed only at application offset `0x10000` with verification, then
restored with verification to WiDAC SHA-256
`9E1BB61D6FB107BDC756C5140B5EF43FB833DEF62D39EFC3917B736C8442C39D`.
The subsequent `metal info` reports radio/driver uninitialized and RX disabled.
See the [session receipt](../evidence/physical/auxiliary/s3-psram-probe-20261130/com27-session.json).
COM16 is absent from this session's enumeration.

## Receiver candidate

The independent `safe-rx-quad-psram-adaptation.patch` retains IQTEL2 framing,
all fixed SRAM/ring linker guards and internal DMA IQS/FIR buffers. The
telemetry allocation moves to `MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT`, without
internal fallback. A first quad/dynamic-telemetry build still failed the BSS
guard by 3,840 bytes (`_bss_end=0x3fcb0f00`); its patch and receipt are preserved.
The revised candidate allocates the same 16 KiB USB output queue from internal
SRAM at runtime instead of static BSS. Both allocations occur before telemetry
radio startup. BSS now ends at `0x3fcacf00`, leaving 12,544 bytes below the
unchanged RF-ring guard. The separate `build-psram.ps1` pins the
upstream/ESP-DSP/IDF revisions, checks the exact normalized source patch and
uses quad 40 MHz capability-only PSRAM with external BSS placement disabled.
The original safe-RX and internal-IQTEL2 images/patch remain separate.

The capture source masks interrupts and contains no flash-write/cache-disable
operation in the inspected ring path. NVS use is disabled in receiver startup.
Direct PSRAM telemetry writes still need bounded target validation for timing
effects after the link-layout gate passes. No inference about RF sample-clock
accuracy or capture-to-host latency follows from transport telemetry.

## First bounded receiver execution

The 671,296-byte candidate SHA-256 is
`E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`.
On COM27 it passed the fixed 4.5-second 8-bit/125 ksample/s IQTEL2 profile:
562,600 complex samples, 1,099 contiguous frames, zero CRC/index/sequence gaps
or device drops, and 1,099 complete CRC-checked telemetry records. The queue
high-water mark was 1,328/16,384 bytes and it drained completely. Host payload
goodput was 248,782 bytes/s. Two further captures and a separate radio-disabled
memory performance specimen now complete the bounded qualification below.

The target was restored to WiDAC with radio uninitialized afterward. See
[telemetry result](../evidence/physical/auxiliary/s3-psram-probe-20261130/quad-iqtel2-run1/com27-iqs-telemetry-experiment.json)
and [session/restoration receipt](../evidence/physical/auxiliary/s3-psram-probe-20261130/com27-telemetry-session.json).

## Completed bounded qualification

All three 4.5-second captures pass independent raw-frame CRC, sequence/index,
telemetry CRC/event correspondence, artifact-hash and radio-off receipt checks.
Totals are 3,297 contiguous frames and 1,687,813 complex samples. Host payload
goodput is 248,782–248,834 bytes/s. Queue high-water is 1,264–1,328 bytes out
of 16,384, with zero remaining bytes after drain. Every run has zero reported
drops. Producer enqueue intervals have 4,040 µs medians and maxima of
4,243–4,246 µs; they are software timestamps, not RF sample-clock calibration.
The repeated runs include two image installations; runs 2–3 also exercise
reinitialization/teardown on the same running app.

Two radio-disabled memory benchmark sessions each run 31 repetitions per
kernel at configured 240 MHz CPU / 40 MHz quad PSRAM. All data checks pass:

| CPU store kernel | Internal SRAM | Quad PSRAM |
|---|---:|---:|
| 1,200 × 12-byte records, warm | 22.0067 cycles/record | 22.0067 cycles/record |
| Same records, after 128 KiB PSRAM cache churn | 22.0067 cycles/record | 194.9533 cycles/record |
| Sequential 64 KiB stores | 83.226 MiB/s | 9.744 MiB/s |

These are volatile CPU store-loop costs. The cache-churn preparation and
post-store verification are outside the timed region; the elapsed store loop
includes loop/addressing overhead, but excludes the real enqueue's timestamp,
counter and other bookkeeping work. The timing does not drain the cache to
prove every final write reached the physical chip. The 64 KiB workload exceeds
cache capacity but is not a raw bus, DMA, USB or application-bandwidth result.
The warm result depends on cache residency and does not justify moving the
USB queue or DMA working buffers to PSRAM. Benchmark source executes kernels
in a fixed order; these are two short sessions on one board, not thermal,
long-duration or cross-board qualification. 80 MHz PSRAM was not tested.

COM27 was restored app-only to WiDAC again after the repeats and benchmarks.
The final status confirms radio/driver uninitialized and RX disabled. The
ESP8266s, Pico/ESP8285 and absent COM16 were not operated.

- [Independent replay and metrics](../evidence/physical/auxiliary/s3-psram-probe-20261130/qualification.json)
- [Final session, exact image identities and restoration](../evidence/physical/auxiliary/s3-psram-probe-20261130/com27-qualification-session.json)
- [Benchmark session 1](../evidence/physical/auxiliary/s3-psram-probe-20261130/com27-memory-performance-1.json)
- [Benchmark session 2](../evidence/physical/auxiliary/s3-psram-probe-20261130/com27-memory-performance-2.json)

Host read traces are retained losslessly as gzip files; each experiment receipt
records the compressed artifact SHA-256 and the original uncompressed SHA-256.
The replay tool validates both. The 32 focused parser, negative-case, memory
and retained-capture tests pass. Hosted CI is not yet asserted for this branch.

## Disposition and continuation

The quad-PSRAM investigation and bounded receive telemetry implementation are
complete for COM27 at the tested settings. The startup memory probe, exact
source/build artifacts, negative linker result, corrected layout, three
captures, two memory benchmarks and independent replay are retained. No goal
requires further ESP8266 work or an S3 source-pilot run in this increment.

Optional later work: reproduce on COM16 when it becomes available, extend
duration in a separately bounded profile with appropriately sized telemetry,
or investigate host delivery batching using the newly available device events.
The real receiver's forced-allocation-failure path has been reviewed in source
but not physically fault-injected; only the standalone memory probe injection
was executed. RF calibration, generic demodulation and 80 MHz PSRAM performance
remain separate work. None is promoted by this finite transport result.
