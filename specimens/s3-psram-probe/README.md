# S3 quad PSRAM probe

This independently buildable ESP-IDF 5.5.5 diagnostic validates the memory
needed for the S3 IQTEL2 telemetry experiment. It contains no Wi-Fi/PHY
initialization, NVS or flash-write calls. The minimal build excludes Wi-Fi/PHY
components. Only COM27 was operated in this round; the ESP8266s and hybrid
belong to a separate chat.

## Physical result — COM27, 2026-11-30

**PASS:** quad PSRAM at 40 MHz initializes and reports 2,097,152 physical bytes.
The capability heap reports 2,097,152 total bytes and 2,095,116 free bytes at
the test point. This resolves the previous uncertainty about working bus mode.
The earlier receiver candidate had selected octal PSRAM.

The diagnostic allocates and frees 14,536-byte, 65,536-byte and 1,048,576-byte
blocks sequentially, using only `MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT`. Each
allocation is checked as external at both ends. Zero initialization and three
address-dependent patterns pass with zero errors and host-verified FNV-1a
checksums. The 1 MiB pattern exceeds cache capacity. The external heap recovers
to the same free-byte count after every release. Forced allocation failure
returns without any radio initialization. This injection tests the diagnostic
allocation helper, not the receiver command handler.

The app is 168,688 bytes; SHA-256
`ABEDD3868915FC071B6D61375D2AFB2EAB012F8FD2C505B6BFDD3A391CB9C4FE`.
The successful app-only install and WiDAC restoration were both verified at
`0x10000`. Post-restore `metal info` confirms initialization was not attempted,
radio/driver uninitialized and RX disabled. COM27 is currently restored to
WiDAC, not running this probe.

- [Physical records](../../evidence/physical/auxiliary/s3-psram-probe-20261130/com27-memory-result.json)
- [Write verification and restoration](../../evidence/physical/auxiliary/s3-psram-probe-20261130/com27-session.json)
- [Build identity](artifacts/build-receipt.json)

This validates the reported capacity and tested allocations/patterns in one
session. It is not an exhaustive full-address-space memory test, performance
benchmark, continuous stability qualification or receiver telemetry result.

## Build and operate

Use the pinned ESP-IDF commit
`b774170ff46c393eeb5e495ea37936038d3f4f4f` and installed IDF toolchain. From
the repository root:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File specimens/s3-psram-probe/build.ps1
```

The script builds without opening a port. Confirm the board identity and the
restoration image before flashing. The tested installation writes only the
application, retaining bootloader, partitions and NVS:

```powershell
python -m esptool --chip esp32s3 --port COM27 --baud 460800 --after hard_reset write_flash --flash_mode dio --flash_size 4MB --flash_freq 80m --verify 0x10000 specimens/s3-psram-probe/artifacts/s3-psram-quad-probe-0.1.0.bin
python specimens/s3-psram-probe/run_probe.py --port COM27 --image specimens/s3-psram-probe/artifacts/s3-psram-quad-probe-0.1.0.bin --output evidence/physical/auxiliary/s3-psram-probe-20261130/new-result.json
```

The host opens with DTR/RTS low, checks firmware identity and independently
validates returned records. It preserves failed records and refuses to
overwrite a receipt. Restore the known WiDAC app afterward, then verify its
`metal info` state. The tested restoration SHA-256 is
`9E1BB61D6FB107BDC756C5140B5EF43FB833DEF62D39EFC3917B736C8442C39D`;
the local restore image is outside this specimen's tracked distribution.

## Source basis

Espressif lists ESP32-S3FH4R2 as 4 MiB quad flash plus 2 MiB quad PSRAM in its
[hardware guide](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/schematic-checklist.html).
The ROM's embedded memory report is consistent with that package. The actual
working quad mode and reported size above were established by target execution.
ESP-IDF documents [capability allocation and cache access restrictions](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32s3/api-guides/external-ram.html).
Before receiver use, keep DMA working buffers internal, retain fixed RF-ring
linker guards, and ensure telemetry writes cannot overlap cache-disabled work.

## Memory performance and receiver integration

The completed [S3 investigation](../../research/s3-psram-continuation-20261130.md)
records the receiver integration and two standalone memory benchmark sessions.
To build the benchmark app, add `-Performance` to `build.ps1`. It writes the
separate `s3-psram-quad-perf-0.1.0.bin` and performance build receipt. After
identity-checked app-only installation, run:

```powershell
python specimens/s3-psram-probe/run_performance.py --port COM27 --image specimens/s3-psram-probe/artifacts/s3-psram-quad-perf-0.1.0.bin --output new-memory-performance.json
```

The internal/PSRAM kernels use 31 repetitions, verify every stored value and
report cycles for warm and deliberately cache-churned 12-byte record stores
plus a sequential 64 KiB store loop. Read the journal's timing/cache limitations
before interpreting the rates. No radio is initialized by the benchmark.

Replay the retained qualification without opening a port:

```powershell
python specimens/s3-psram-probe/analyze_qualification.py evidence/physical/auxiliary/s3-psram-probe-20261130 --output new-qualification.json
```

## Spool-shaped PSRAM copy investigation

`build.ps1 -CopyBenchmark` creates a radio-disabled image for the
1,156,004-byte internal-to-PSRAM spool shape: 1,098 frames of 1,052 bytes plus
a 908-byte final frame. Firmware 0.2 established the base modes; later
diagnostic revisions added:

- `cpu-batch`: twelve balanced CPU frame-copy versus eight-frame staging and
  8,416-byte AHB GDMA comparisons using 32-byte bursts. The batched path copies
  the two remaining complete frames and final frame with the CPU.
- `frame-repeat`: two repeated full-spool per-frame AHB GDMA runs with bursts
  disabled and only that DMA handle installed. This isolates the unaligned
  per-frame path implicated by the earlier three-path run.
- `frame-permute`: sequential spool then a permuted destination spool on the
  same handle. v0.4 used factor 5; v0.5/v0.6 use factor 7.
- `frame-reinstall`: two sequential full-spool copies with a no-burst DMA
  handle uninstall/reinstall between copies.
- `frame-backlog2`: four sequential full-spool copies on one no-burst handle
  configured with backlog 2; each transfer still waits for completion. This
  alternates the pinned driver's two transaction objects without concurrent
  outstanding requests.

Every trial checks full destination contents, CRC32 and guards; host validation
checks the exact workload and trial order. Timing arrays are allocated from
internal heap, and setup records include the allocation size and heap state.
The build receipt records the exact ESP-IDF commit, image/configuration and
source SHA-256 values.
Build without opening a port:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File specimens/s3-psram-probe/build.ps1 -CopyBenchmark
```

After checking the identity enrollment and baseline image, the bounded
S3-B-only runner verifies the radio-disabled firmware, captures the results,
app-only restores IQTEL2, and confirms radio-off state. `-PlanOnly` performs no
serial operation; select the isolated mode explicitly:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File specimens/s3-psram-probe/run_copy_benchmark.ps1 -Mode cpu-batch -PlanOnly
powershell.exe -NoProfile -ExecutionPolicy Bypass -File specimens/s3-psram-probe/run_copy_benchmark.ps1 -Mode frame-repeat -PlanOnly
powershell.exe -NoProfile -ExecutionPolicy Bypass -File specimens/s3-psram-probe/run_copy_benchmark.ps1 -Mode frame-permute -PlanOnly
powershell.exe -NoProfile -ExecutionPolicy Bypass -File specimens/s3-psram-probe/run_copy_benchmark.ps1 -Mode frame-reinstall -PlanOnly
powershell.exe -NoProfile -ExecutionPolicy Bypass -File specimens/s3-psram-probe/run_copy_benchmark.ps1 -Mode frame-backlog2 -PlanOnly
```

Each DMA operation waits for completion, so latency and aggregate rate are
serialized end-to-end figures that include descriptor creation, cache handling
and completion scheduling. The initial three-path trial later timed out after
an accepted per-frame DMA transfer produced no application completion callback
or semaphore signal; raw GDMA EOF/descriptor status is unknown. Firmware reset
before releasing its buffers, and app-only baseline restoration passed. The
[attempt 04 receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261130-attempt04/copy-benchmark.json)
preserves zero-based operation index 657 (the 658th transfer), destination
offset and application callback counters. This is
a reliability failure, not a measured copy result. These tests do not establish
queued DMA throughput, live receiver timing, receiver improvement or DMA
suitability inside the capture loop. See the
[R&D rationale and evidence status](../../research/S3-SPOOL-FOLLOWUP.md#spool-shaped-psram-copy-crossover).

In the isolated per-frame mode, the first full copy passed at 6.670 MB/s but
the second timed out, confirming the failure does not require a second DMA
handle. The separate CPU/batch mode completed 12 trials per path with zero data
errors and passing CRC/guard checks. Median CPU rate was 7.802 MB/s; median
staged eight-frame GDMA rate was 12.702 MB/s (1.63x) for this serialized,
radio-off memory benchmark. The [result receipt and exact image](../../evidence/physical/auxiliary/s3-psram-copybench-20261130-cpu-batch/)
and [per-frame repeat receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-repeat/)
retain raw trial measurements and restoration proof. S3-B is restored to the
qualified IQTEL2 baseline with radio off. The tested 0.2.0 image is 191,312
bytes, SHA-256
`12706C60A3051C20F896EE075D221F2E1EB3D7A437A34CE8C03E9A0A9DB5C421`, built
with ESP-IDF commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`; its build
receipt is [here](artifacts/copybench-build-receipt-0.2.0.json).

Firmware 0.3 adds failure-only trial, path, zero-based operation, destination
offset, application-callback and semaphore-give counts for another isolated
per-frame DMA repeat. It preserves the same radio-off workload and resets on a
completion timeout before releasing DMA-owned buffers. Its repeat passed the
first full copy (6.636 MB/s) and timed out on the second at operation index
657, destination offset 691,164. The application callback count equalled the
1,099 successful first-run transfers plus 657 successful transfers in the
second, with no semaphore-give failures. This matches attempt 04's operation
index and destination offset, but raw GDMA EOF and descriptor status remain
unknown through the public async-copy API. S3-B was restored app-only to IQTEL2
and radio-off verification passed. Exact v0.3 image, SHA-256
`3CD7857D3D5B0D937C3E38D4FA4912E76C6E812133D91C19F17808935D79307F`, build
receipt and [physical result](../../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-repeat-v0.3/)
are retained.

Firmware 0.4 permuted the second spool's destination with factor 5; it reached
and passed the former failing destination slot 657 at operation 351, then
timed out at operation 649 / destination offset 1,103,548. Firmware 0.5 used
factor 7 and timed out at operation 643 / destination offset 114,668. Both
first sequential copies passed near 6.63 MB/s, while sampled internal free
heap remained 295,784 bytes after the initial 184-byte drop. These runs weaken
fixed-address and monotonic heap-loss explanations. They do not expose raw
GDMA status; see the [v0.4 receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-permute-v0.4/copy-benchmark.json)
and [v0.5 receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-permute-v0.5/copy-benchmark.json).

Firmware 0.6 copied two sequential spools with a fresh no-burst DMA handle
installed between them. Both passed content, CRC32 `76505282`, guards and
radio-off checks at 6.625310 and 6.627703 MB/s. Handle reinstall took 424 us.
This pass is consistent with per-handle transaction state being involved, but
does not prove causation; there was no unchanged-handle control in the same
run, and raw GDMA EOF/descriptor status remains unknown. The exact 193,360-byte
image SHA-256 is
`98B658C1B063AD9FE0CC3D0F704465CC388F31780BDBF5CDAFEDE2D407CB8AA6`.
The [v0.6 build receipt](artifacts/copybench-build-receipt-0.6.0.json) and
[physical evidence](../../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-reinstall-v0.6/)
include the image and successful IQTEL2 restoration. S3-B ended on the
qualified IQTEL2 baseline with radio off.

Firmware 0.7 adds a four-spool `frame-backlog2` run using one retained
no-burst handle with two rotating transaction objects. The first full spool
passed at 6.648592 MB/s. The second timed out at local operation 657 after
1,756 cumulative application callbacks; the callback count implies 878
completed operations per transaction object, and semaphore-give failures were
zero. The sampled internal heap settled at 295,536 free bytes / 245,760 largest
block. This weakens a per-object reuse threshold near 1,750 and supports a
shared-handle/channel or global-age/phase lead, but raw GDMA status remains
unknown. The [v0.7 evidence directory](../../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v0.7/)
contains the exact 193,648-byte image, SHA-256
`DAA7E999FE42A47FF308B77F2090DA97CFCA63FBED22CE8FFE575F6FAB30A69A`, build,
flash, timeout and passing restore receipts. S3-B ended on IQTEL2 with radio
off. Next, instrument the pinned async-GDMA wrapper to expose RX/TX EOF,
descriptor-error, `gdma_start` and state-transition signals.
