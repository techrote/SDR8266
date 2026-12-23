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
powershell.exe -NoProfile -ExecutionPolicy Bypass -File specimens/s3-psram-probe/run_copy_benchmark.ps1 -Mode aligned-psram -FreezeFrameInstrumentation -PlanOnly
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
off. The v0.8 follow-up added RX/TX callback, `gdma_start` and async-copy FSM
accounting. It reproduced the second-spool timeout at operation 657 after
1,756 callbacks; no start or semaphore failures were recorded. The [v0.8 run](../../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v0.8-gdma-diag/)
retains image and restore receipts; raw GDMA status was not yet captured.

Firmware 0.9 records the S3 GDMA ISR raw/masked status, same-IRQ RX EOF and
descriptor-error overlap, and best-effort task-time pending status. It again
timed out on the second spool at zero-based operation 657 after 1,756
callbacks. The last RX EOF/error raw snapshot was `0x2B`, with enabled mask
`0x0A`; both contain RX descriptor-error (bit 3) and successful EOF (bit 1).
The per-EOF overlap counter is 1,537 / 1,756. At timeout, task-time pending
raw/masked status was RX `0x21/0x00`, TX `0x09/0x00`, and the driver FSM was
`RUN`. These fields are not a coherent hardware freeze-frame, and the
descriptor-error status coexisting with successful EOF does not explain why
the next transfer stopped. The host reports `FAIL`, copy integrity `NOT-RUN`,
and GDMA diagnosis `INCONCLUSIVE`. The wrapper then restored S3-B to IQTEL2 and
verified radio off. The exact image SHA-256 is
`813806E99211DD4613ECD7D2F80687602BBDED411E15D1281D4DB336894CECFD`; see its
[build receipt](artifacts/copybench-build-receipt-0.9.0-gdma-raw-status.json)
and [physical retry evidence](../../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v0.9-gdma-raw-status-retry1/).

The radio-off v1.0 freeze-frame diagnostic adds read-only RX/TX descriptor
cursors and idle/park bits, active link-list heads, and both
`gdma_link_mount_buffers()` return codes. It does not stop DMA or inspect
mutable descriptors. The initial v1.0.0 candidate was written and verified on
S3-B, but post-flash status verification did not receive `CAPS`; the benchmark
was `NOT-RUN`, and the wrapper restored IQTEL2 with `SAFEINFO radio=off`:
[failure receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v1.0-gdma-freeze-frame/candidate-install-failure.json).

R&D review then found the diagnostic getter sampled the driver's active
transaction pointer without its existing spin lock. The v1.0.1 specimen fixes
pointer publication, snapshot copying, and the completion/idle-pool transition.
It was rebuilt from the pinned IDF worktree as a 198,160-byte radio-disabled
image, SHA-256 `B0C4995F5A779D71150524DFECC5A485E653E0730F5E6E2DA47A8FC01BC9B74C`;
see the [build receipt](artifacts/copybench-build-receipt-1.0.1-gdma-freeze-frame.json).
Two initial post-flash verifications got `SAFEINFO` and `VERSION` but no `CAPS`;
both runs restored IQTEL2 and verified radio off. Their receipts remain at the
[first install failure](../../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v1.0-gdma-freeze-frame/candidate-install-failure.json)
and [v1.0.1 CAPS probe flash receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v1.0.1-caps-probe1/flash-copybench-S3-B.json).

The flash helper now verifies copybench firmware with the same `SAFEINFO` then
`INFO` exchange used by the benchmark runner. `INFO` must identify the exact
profile, report radio uninitialized, and report the enrolled 2 MiB PSRAM. With
that handshake, the v1.0.1 physical benchmark ran and reproduced a timeout on
trial 1, operation 657, source offset 17,884 and PSRAM destination offset
691,164. It reported `FAIL`, `copy_integrity_result=NOT-RUN`, and GDMA diagnosis
`INCONCLUSIVE`; the wrapper restored IQTEL2 and verified radio off. The
[physical run](../../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v1.0.1-info-verify1/)
contains candidate and restore receipts plus the complete snapshot. Both mount
results and start calls were `ESP_OK`; the RX cursor was `0x3FCED4B4` (head
`0x3FCED490`, park bit clear), while TX cursor was zero (head `0x3FCED468`,
park bit set). The successful first spool also ended with TX parked, cursor
zero, and raw status `0x09`, so those TX values do not distinguish success from
the timeout. RX differed from the successful end-of-spool snapshot, but its
cursor is a prefetch pointer, not a progress counter, and the snapshot is not
coherent. Neither result establishes DMA suitability in the live RX capture
loop.

### Aligned PSRAM screen and RX descriptor follow-up

The v1.1.0 radio-off screen completed 2,048 sequential 1,024-byte copies with
32-byte-aligned internal sources and PSRAM destinations into a guarded 32 KiB
ring. The backlog-2 no-burst handle serialized operations and awaited each
callback. All 2,048 callbacks arrived; the byte comparison, guards and host
CRC `1193C5A9` passed. Elapsed time was 343,028 us, aggregate throughput
6,113,646 B/s, per-copy completion latency p50/p95/max was 40,128 / 40,155 /
119,964 CPU cycles, and submission p50/p95/max was 16,384 / 16,414 / 82,186
cycles. One instrumented run is a measured case, not a performance distribution.

The overall result is `INCONCLUSIVE`: RX normal EOF and RX descriptor-error
counts were each 2,048, with zero co-occurrences; EOF raw/masked status was
`0x23/0x02` and the separate descriptor-error status was `0x08/0x08`. TX EOF
count was 2,048 with no TX descriptor errors, and start failures were zero.
Thus data completion and an RX descriptor diagnostic occurred for every
request, but the receipt has no per-operation event timestamps or faulting
descriptor address to prove their order or cause. The
[v1.1.0 physical receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261130-aligned-psram-v1.1.0-aligned-psram/copy-benchmark.json)
preserves the complete counters; its
[restore receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261130-aligned-psram-v1.1.0-aligned-psram/restore-S3-B-baseline.json)
confirms COM27/S3-B returned to IQTEL2 with radio off.

The pinned list code gives a testable spare-descriptor hypothesis: for the
aligned body, the RX mount links the active descriptor to a following slot,
then clears that next slot while mounting an empty tail. It is CPU-owned with
owner checking enabled. The failed unaligned transfer has three populated
segments and a different spare-link shape. This could explain the recurring
descriptor-error events, but neither the successful aligned copy nor the old
timeout snapshot proves hardware followed that link.

The matched v1.1.0 default-link control repeated the original timeout on
S3-B/COM27: operation 657 (source offset 17,884; destination offset 691,164)
timed out after 1,756 application completions, with 1,757 RX and TX start
attempts. RX EOF and descriptor-error counts were both 1,756; TX EOF was
1,756; the two RX events co-occurred in 1,537 callbacks. The
[default-link control receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v1.1.0-aligned-psram/copy-benchmark.json)
preserves its freeze-frame and counter data.

The v1.2.0 RX-null arm changed one driver setting: it sets
`GDMA_FINAL_LINK_TO_NULL` on the last nonempty RX descriptor before mounting
the list. TX links, EOF flags, owner checks, buffers, source pattern, handle,
timeout and workload stayed fixed. It hit the same operation 657 timeout after
1,756 callbacks and 1,757 starts per channel. RX EOF remained 1,756, but RX
descriptor errors fell from 1,756 to zero; TX EOF remained 1,756, with no TX
descriptor errors or start failures. The timeout snapshot showed the FSM in
`RUN`, RX unparked and TX parked, with zero prefetched cursors; the pending
raw/masked status reads were RX `0x21/0x00` and TX `0x09/0x00`. These are
best-effort task-time reads, not an atomic hardware snapshot. The incomplete
spool's content integrity is `NOT-RUN`, so the experiment result is `FAIL`
for the reproducible missing completion, despite the zero RX descriptor-error
count.

This differential supports the spare-link explanation for the repeated RX
descriptor-error events, but shows null termination alone does not resolve the
missing completion. The
[v1.2.0 physical receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v1.2.0-rx-null-termination/copy-benchmark.json)
and [restore receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v1.2.0-rx-null-termination/restore-S3-B-baseline.json)
show the measured run and successful app-only return to IQTEL2/radio-off. The
199,808-byte
[v1.2 firmware](artifacts/s3-psram-spool-copybench-1.2.0-rx-null-termination.bin)
has SHA-256
`31EDE8CA1F2D6BF1AE7A9FC080A4221858C1F20BCA12281E0E9F02246BEE7ADF`; the
[build receipt](artifacts/copybench-build-receipt-1.2.0-rx-null-termination.json)
pins ESP-IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f` and the RX-null patch.
No RF command was sent.

### v1.3.0 live-register follow-up

The v1.3.0 image preserves RX-null termination and adds bounded, read-only S3
register samples immediately before start 1,757 and at the existing timeout.
It does not read descriptor memory, pop FIFO data, clear status or stop DMA.
The four-spool run again timed out at operation 657 after 1,756 application
callbacks and 1,757 successful starts per channel. The incomplete spool's
content integrity is `NOT-RUN`.

Software mount geometry gives expected EOF descriptors for this transfer:
TX is one descriptor at head `0x3FCEBF80`; RX is split into 4, 1,024 and
24-byte mounts, so its final descriptor is `0x3FCEBFA8 + 24 = 0x3FCEBFC0`.
At timeout the live success/error EOF latches remained RX
`0x3FCEC06C/0x00000000` and TX `0x3FCEC038`, the same values sampled before
start 1,757. Neither held the expected EOF address for the stalled transfer.
The last successfully reported RX/TX EOF addresses were also
`0x3FCEC06C/0x3FCEC038`. This is stronger evidence of no recorded normal EOF
for start 1,757 than address equality by itself; the aligned run shows latches
can repeat across later successful transfers when descriptor objects are
reused.

At timeout, RX/TX interrupt enables were `0x0E/0x06`; pending raw/masked
status was `0x21/0x00` and `0x09/0x00`. TX raw `0x09` was already present
before this start, so it is not a newly pending enabled EOF/error event. The
S3 FIFO byte-count fields reported RX levels L1/L2/L3 as 20/16/16 bytes and
TX levels as 16/16/16 bytes. By comparison, the aligned successful run's
final FIFO counts were zero at all levels. These are single status samples:
they show queued data at timeout, not how many bytes reached PSRAM or which
channel stopped first. The current-channel cursors/park bits and FIFO counts
therefore support an in-flight AHB data-path stall before normal EOF, but do
not identify its first cause.

The same v1.3.0 image passed the aligned PSRAM screen: 2,048 serialized
1,024-byte copies (2 MiB total), 2,048 callbacks, byte comparison and guards
passed with CRC `1193C5A9`; RX/TX descriptor-error counts were zero. Elapsed
time was 338,639 us (6,192,883 B/s). This shows the RX-null setup works for the
aligned screen and confirms its FIFO counts drain after success; it does not
reproduce the unaligned spool geometry.

Both runs were on S3-B/COM27, radio off, and restored app-only to IQTEL2 with
`SAFEINFO radio=off` verified. See the
[v1.3 timeout receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v1.3.0-rx-null-live-status/copy-benchmark.json),
[v1.3 aligned receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261130-aligned-psram-v1.3.0-rx-null-live-status/copy-benchmark.json),
and their restore receipts in the same directories. The
200,800-byte
[v1.3 firmware](artifacts/s3-psram-spool-copybench-1.3.0-rx-null-live-status.bin)
has SHA-256
`5771013F7E96DAF2770A2CD63C76715F7072A5213D2201305AEFD57C95ACBAA5`; its
[build receipt](artifacts/copybench-build-receipt-1.3.0-rx-null-live-status.json)
pins ESP-IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f` and patch SHA-256
`7D746ECD09E91399D7271EC06FA8467BD169594B56A329D3B13FB8443948E9E9`.
No RF command was sent.

Next read the S3 group-level external-memory-reject raw/status/address
registers at the timeout, without clearing them. Interpret a rejection only
when its recorded channel matches the active RX or TX channel. If that status
does not explain the stall, add a small sequence-correlated ISR/task trace for
the bounded window around start 1,757; dump it only after timeout and continue
to avoid descriptor-memory reads while DMA may own them. These copy experiments
do not measure live receiver-loop timing or reliability.

### Destination-layout results through v1.9 (1 December 2026)

- v1.4 backlog 2 and v1.5 backlog 1 both pass trial 0, then time out at
  operation 657 in trial 1 after 1,756 callbacks. EXTMEM reject raw remains
  clear; starts/mounts succeed.
- v1.6: four 1,099-copy trials pass with 1,056-byte stride, phase 0,
  CRC32 76505282 and throughput 6.229–6.236 MB/s.
- v1.7: phase-28 checker result is invalid. The checker read 60 trailing
  bytes although only 32 were allocated; this was not evidence of device
  guard corruption.
- v1.8: corrected checker; four fixed phase-28 trials pass with CRC32
  76505282, zero data/canary errors and throughput 6.204–6.210 MB/s.
- v1.9: 1,084-byte stride inserts 32-byte gaps but preserves the original
  destination phase cycle. Trial 0 passes; trial 1 times out again at
  operation 657, source offset 17,884, destination offset 712,188. At timeout
  RX/TX EOF and callbacks remain 1,756, starts 1,757, descriptor/start
  errors and EXTMEM rejection are zero, RX is unparked and TX parked.
  Incomplete-trial integrity is NOT-RUN; GDMA cause INCONCLUSIVE.
- v2.0: after a sequential trial 0 passes, trial 1's destination slots are
  rotated by one. It times out at operation 656, targeting the same
  allocation-relative destination offset 712,188 (slot 657, phase 28), with
  source offset 16,832 and pointer 0x3C0DE63C. The operation index moved with
  the destination slot, weakening a fixed operation-index explanation. v1.9
  did not record a raw pointer, so a cross-run physical-address match is not
  established. RX/TX EOF and callbacks are 1,755, starts are 1,756, and
  EXTMEM/descriptor/start errors remain zero. Integrity is NOT-RUN and GDMA
  cause INCONCLUSIVE. The wrapper restored S3-B/COM27 to IQTEL2 and verified
  radio off.

Both fixed phase 0 and fixed phase 28 pass; contiguous and gapped phase-cycling
layouts fail at the same operation. This rules out strict frame adjacency as a
requirement for the timeout, but does not isolate phase cycling from address
progression or lifecycle effects. All runs restored COM27/S3-B to IQTEL2 and
verified radio off. See [S3-SPOOL-FOLLOWUP](../../research/S3-SPOOL-FOLLOWUP.md)
and the linked physical receipts there.

The one-slot control points toward a repeated access to the same relative
destination region, or an address/phase interaction, rather than a fixed
operation index. Phase alone is insufficient: the fixed phase-28 v1.8 control
passed. A one-slot rotation changes source/destination pairing and phase
sequence as well as target order, so it is not a complete causal isolation.
v2.1 rotated destination slots by eight on trials 1–3 while preserving source
order. Its corrected setup used the 1,084-byte stride, 1,191,140-byte span,
32-byte inter-frame gaps and DMA backlog 2. Trial 0 passed all 1,099 copies
with CRC32 `76505282`, intact gap/canary checks and 6.109 MB/s. Trial 1 timed
out at operation 657, now targeting slot 665 at offset 720,860, address
`0x3C0E081C`, phase 28, source offset 17,884. The run again had 1,756 callbacks
and normal RX/TX EOFs against 1,757 starts per channel, no descriptor/start
errors or EXTMEM rejects, RX unparked and TX parked. Integrity is NOT-RUN and
GDMA cause INCONCLUSIVE. The exact slot changed from 657 to 665 while the
operation and phase remained the same, weakening a single relative-slot
explanation. Its pointer is 8,672 bytes above v2.0's and both imply the same
destination allocation base (`0x3C030840`). This does not separate a temporal
threshold from a phase-at-operation effect. The [v2.1 receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-rotate8-v2.1.0-final/copy-benchmark.json)
and [verified IQTEL2 restore](../../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-rotate8-v2.1.0-final/restore-S3-B-baseline.json)
are retained.

Three earlier v2.1 no-copy preflights caught rotate8 omissions in firmware
setup selection/reporting. The host rejected the wrong geometry before trial
0; no copy began. Each app-only run restored the IQTEL2 baseline and verified
radio off. The [setup diagnostic receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-rotate8-v2.1.0-setup-diagnostic/copy-benchmark.json)
preserves the observed 1,052-byte stride/backlog-1 mismatch. These were
implementation failures, not GDMA timeout evidence.

### v2.2–v2.4 phase-cycle origin shifts

v2.2 changed source order while retaining the rotate-eight destination mapping.
It still timed out at operation 657, slot 665, phase 28 and destination pointer
`0x3C0E081C`, though source offset changed from 17,884 to 18,936. v2.3 shifted
the destination origin by four bytes and failed at operation 642, phase 28, at
a different pointer/source offset. v2.4 shifted the origin to eight bytes and
failed at operation 643, again at phase 28. Its operation 657 address would
have phase 4, so the timeout followed the next phase-28 event when that event
moved from operation 642 to 643. Trial 0 passed all 1,099 copies in each run,
with CRC32 `76505282`; v2.4 measured 6.115 MB/s. Each incomplete trial has
integrity `NOT-RUN` and GDMA cause `INCONCLUSIVE`. The v2.5 origin24 run passed
operation 647 at phase 28, then timed out at operation 655, also phase 28.
Operation 643 was phase 12. This weakens a simple first-event or fixed-operation
explanation: the failed event moved, but not to the first predicted phase-28
operation. The v1.8 fixed-phase control also shows phase 28 alone is
insufficient. Address/source pairing, phase history and accumulated GDMA state
remain candidates.

See the [v2.2 receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-v2.2.0/copy-benchmark.json),
[v2.3 receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-origin4-v2.3.0/copy-benchmark.json),
[v2.4 receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-origin8-v2.4.0/copy-benchmark.json),
and their `restore-S3-B-baseline.json` files. All were radio-off/USB-only on
S3-B/COM27; each app-only restore returned to IQTEL2 and verified radio off.
The v2.4 image SHA-256 is
`C8902DE267223DC8B5F59B84458844F4BF5AFF12B50E856BBAC9D3836E49469C`.
The v2.5 run failed at slot 663, allocation-relative offset 718,692, pointer
`0x3C0DFFBC`, source offset 16,832 and phase 28. It had 1,754 callbacks and
normal RX/TX EOFs against 1,755 starts per channel; starts/mounts succeeded,
with zero semaphore, descriptor, start or EXTMEM-reject errors. RX remained
unparked and TX parked. The incomplete trial integrity is NOT-RUN and GDMA
cause INCONCLUSIVE. Trial 0 passed all 1,099 copies, CRC32 `76505282`, guards
and 6.115 MB/s. The [v2.5 receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-origin24-v2.5.0/copy-benchmark.json)
and [PASS IQTEL2 restore](../../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-origin24-v2.5.0/restore-S3-B-baseline.json)
document the run. Its image SHA-256 is
`E79FBD319DD966B01F4726D93D87D978D26B3594949E1C939860C001659AB6DD`.

### v2.6 reinstall control

v2.6 preserved the origin24 source-one/rotate-eight mapping and reinstalled
the same backlog-2 handle after trial0. Trial0 passed on the original handle;
the fresh handle then passed a full mapped trial1 (1,099 copies, CRC32
`A712CD20`). Reinstall took 576 us. The new handle's counters restarted at
1,099 starts/EOFs, and its last EOF descriptor addresses were reused from the
prior handle (`0x3FCEBFE0` RX, `0x3FCEBFA0` TX).

Trial2 timed out again at operation655, slot663, source offset16,832, destination
offset718,692/address `0x3C0DFFBC`, phase28. The new handle had 1,755 starts
against 1,754 RX/TX EOFs, with no descriptor/start/semaphore/EXTMEM errors; RX
was unparked and TX parked. Integrity of the failing transfer is NOT-RUN and
GDMA cause is INCONCLUSIVE. Reinstall let the new handle complete one mapped
spool, but the next identical spool failed at the v2.5 tuple. The recurring
1,755-start count supports an accumulated handle/channel-state lead, not proof
of causation. Operation 655's source/destination tuple passed in trial1 and
failed in trial2. Inferred since-boot totals are 2,854 starts and 2,853
completions, reconstructed from the two handle lifetimes. The v2.6 image SHA-256 is
`A91E8D6D2F8BF19EDF2DA08625F1026788A7E6D2CE9DEB19044A2C7F83DA879B`; the
[build receipt](artifacts/copybench-build-receipt-2.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-control.json)
and [physical evidence](../../evidence/physical/auxiliary/s3-psram-copybench-20261130-phasecycle-gap32-source1-rotate8-1084-v2.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-control/)
retain the image, failure receipt and successful IQTEL2 restoration.

### v2.7 reinstall-each control

v2.7 preserved v2.6's source-one/rotate-eight mapping, origin24 placement,
trial order, payload and backlog-2 configuration. It reinstalled the same
handle after trials 0, 1 and 2. All four 1,099-copy trials completed: trial 0
sequential with CRC32 `76505282`; mapped trials 1–3 with CRC32 `A712CD20`.
Payload, guards, callback accounting and GDMA diagnostics passed. Each handle
recorded exactly 1,099 starts and RX/TX EOFs, with zero descriptor/start errors
and zero EXTMEM rejects. The three reinstalls took 571, 564 and 553 us; each
reported 284,304 free internal bytes and a 229,376-byte largest block. Throughput
was 6.114805–6.116132 MB/s (median 6.115597 MB/s). Event order was
trial0/reinstall/trial1/reinstall/trial2/reinstall/trial3.

This changes the v2.6 result materially: the identical mapped spool that passed
once and then stalled at operation 655 now passed three times when each copy
started with a newly installed handle. It strengthens a handle-lifetime or
accumulated handle/channel-state explanation, but does not identify the fault
mechanism. The last RX/TX EOF descriptor addresses remained
`0x3FCEBFE0`/`0x3FCEBFA0` across all four handles, so descriptor relocation was
not varied. The [v2.7 firmware image](artifacts/s3-psram-spool-copybench-2.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-control.bin),
[build receipt](artifacts/copybench-build-receipt-2.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-control.json)
and [physical evidence](../../evidence/physical/auxiliary/s3-psram-copybench-20261130-phasecycle-gap32-source1-rotate8-1084-v2.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-control/)
retain the 204,448-byte image (SHA-256
`8B2F8F9CB05A93F482BFCB52C359419E584C89BFF6CDEFEDF0C6E57BC1455FE9`), all
trial/reinstall records and the successful IQTEL2 restoration. S3-B/COM27 was
restored app-only to image SHA-256
`E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA` and
verified `SAFEINFO radio=off`.

### v2.8–v3.0 backlog-4 controls

The v2.8–v3.0 controls kept backlog4, origin24 and the same failing geometry.
v2.8 reinstalled once after trial0 and then timed out in trial2/op655 on
slot663, source offset16,832, destination offset718,692/address `0x3C0DFFBC`,
phase28. That handle had 1,755 starts and 1,754 EOFs. v2.9 reset both channels
after trial0 but reused the handle; v3.0 did the same reset while retaining
transaction link-list containers. Both failed on the identical tuple at 2,854
lifetime starts/2,853 completions, which is 1,755 starts since reset. v3.0
reduced allocation churn (four lists, 2,850 reuses per direction) and reached
about 7.39 MB/s on the mapped trial, but did not eliminate the stall. Thus one
`gdma_reset()` did not prevent failure in a 1,755-start post-reset epoch.
Failing-copy integrity is NOT-RUN; the GDMA cause remains INCONCLUSIVE.
Evidence: [v2.8](../../evidence/physical/auxiliary/s3-psram-copybench-20261201-backlog4-reinstall-v2.8.0/),
[v2.9](../../evidence/physical/auxiliary/s3-psram-copybench-20261201-channelreset-backlog4-v2.9.0/),
[v3.0](../../evidence/physical/auxiliary/s3-psram-copybench-20261201-retained-linklists-channelreset-backlog4-v3.0.0/).

### v3.1 reinstall-each-trial backlog-4 control

v3.1 preserved the same mapping and backlog4, installing a fresh handle after
each 1,099-copy trial. All four trials passed byte CRC, guards, callback counts
and GDMA diagnostics: trial0 CRC32 `76505282`, trials1–3 `A712CD20`; each
handle recorded 1,099 RX starts, RX/TX EOFs and application callbacks, with no
data, descriptor, start or EXTMEM-reject errors. The run completed 4,396
copies, with throughput 6.120730–6.122027 MB/s (median 6.121508 MB/s).
Reinstalls took 557/555/551 us. The mapped operation-655 tuple passed in all
three mapped trials when each handle was new.

All 4,396 copies passed, ruling against a simple run-global threshold near
2,854 starts. The mapped tuple passed when work was divided into fresh-handle
1,099-copy epochs. Yet v2.8 and v2.9/v3.0 each failed after 1,755 starts in a
fresh-handle or post-reset epoch, so v3.1 does not establish whether the
relevant state belongs to the async-memcpy context or the GDMA
channel/interrupt lifecycle. The [v3.1 image](artifacts/s3-psram-spool-copybench-3.1.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-backlog4-control.bin)
is 204,864 bytes, SHA-256
`50B606A0981145625BFAF1986B876AF9D1BFBE51C4A8EB3A50C25B118F80B740`. The
[build receipt](artifacts/copybench-build-receipt-3.1.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-backlog4-control.json)
and [full physical evidence](../../evidence/physical/auxiliary/s3-psram-copybench-20261201-reinstall-each-backlog4-v3.1.0-attempt04-parserfix/)
include the identity, benchmark and PASS restore receipts.

The tested image also printed `TRACE command=` once before each USB command
dispatch to investigate a missing INFO response; it did not instrument the
copy loop. The host runner now checks VERSION/CAPS as well as MCOPY identity,
settles and retries the idempotent INFO query once, and accepts the three
expected reinstall events. Two earlier identity-only attempts and one partial
two-trial collector-aborted run remain separately receipted. S3-B/COM27 was
restored app-only to the qualified IQTEL2 image and verified radio-off; no RF
commands were sent.

### v3.2 retained-context channel-recreation control

v3.2 kept one async-memcpy context, transaction pool, queues, counters and
transaction metadata for all four 1,099-copy trials. It deleted and recreated
the RX/TX GDMA channel pair and interrupt registrations between trials 0–2,
while keeping the workload geometry and stock per-copy link-list lifecycle.
All four trials passed, for 4,396 copies total. CRC32 was `76505282` in trial 0
and `A712CD20` in trials 1–3; guards and contents passed with zero data,
descriptor, start or EXTMEM-reject errors. Per-trial throughput was
6.115129–6.115937 MB/s (median 6.115436 MB/s). Each recreation returned
`ESP_OK` for disconnect, delete, allocate, connect, strategy, transfer and
callback registration, and preserved cumulative starts/EOFs/callbacks at
1,099, 2,198 and 3,297. Channel generation advanced 1–3. Old/new group and
pair IDs remained 0/0; M2M trigger instance remained 0 with bus `-1`
(`SOC_GDMA_BUS_ANY`). Raw TX pending status was `0x9` with masked status zero
at each trial snapshot; this was not counted as a GDMA error.

This demonstrates that the async-memcpy software context and pool do not need
to be reinstalled for this workload to pass when channels are recreated. It
does not separate interrupt/channel teardown from a possible GDMA group reset:
deleting the last channel reference can deinitialize the HAL and disable the
group clock, after which allocation may reset the group registers. Stable
group/pair IDs do not show whether that happened. The next control is to keep a
spare GDMA channel allocated in the same group while recreating the copy pair,
so the group reference cannot fall to zero; record the refcount/clock/reset
state if the pinned API permits it. All work remained radio-off.

The first two physical attempts stopped at trial 0 because the image/parser
incorrectly treated M2M bus ID `-1` as invalid. Pinned ESP32-S3 IDF defines it
as `SOC_GDMA_BUS_ANY`; attempt 2 preserved the successful copy and channel
recreation details plus a PASS IQTEL2 restore. The corrected [attempt 3
receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-v3.2.0-channelrecreate-attempt03/copy-benchmark.json),
[PASS baseline restore](../../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-v3.2.0-channelrecreate-attempt03/restore-S3-B-baseline.json),
[build receipt](artifacts/copybench-build-receipt-3.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-backlog4-control.json)
and [firmware image](artifacts/s3-psram-spool-copybench-3.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-backlog4-control.bin)
retain the complete run. Image size is 208,032 bytes; SHA-256
`4DA333349A553DB30F82DD8BB242941312B6F96B62F98AAA5B55AE2882CEC74F`. S3-B/COM27
was restored app-only to IQTEL2 and verified `SAFEINFO radio=off`; no RF
commands were sent.


## v3.3 same-group keeper control

v3.3 repeated the four-trial, 1,099-copy workload while keeping the async-
memcpy context and transaction pool, recreating only the RX/TX copy channel
pair between trials, and holding one unconnected RX channel on a separate pair
in the same GDMA group. At the first recreation, the keeper was allocated on
pair 1; the copy pair was recreated on pair 0. The same keeper was reused
through all three recreations.

The physical run passed on S3-B/COM27: all 4,396 copies, CRCs, guards and
contents passed, with zero data, descriptor, start or EXTMEM-reject errors.
Group reference count remained 2 before and after each recreation; group init
count remained 1 and deinit count remained 0. Keeper group/pair identity was
0/1 throughout, distinct from the copy pair. The copy pair was disconnected,
deleted, reallocated and reconnected successfully at all three barriers.
Throughput ranged from 6.125368 to 6.133981 MB/s (median 6.133461 MB/s).

This establishes that, for this idle-barrier channel-recreation workload, the
async-memcpy context and pool pass without tearing down or resetting their
GDMA group. It does not show that the keeper can be removed while the async-
memcpy context remains installed, nor does it generalize to other drivers or
active-transfer teardown. The separate v3.1 and v3.2 runs had medians of
6.121508 and 6.115436 MB/s; these short independent runs are descriptive, not
a statistical throughput comparison.

The earlier channel-reset control failed after 1,755 post-reset submissions,
while v3.2 and v3.3 passed when the RX/TX channel pair was recreated at each
1,099-copy idle barrier. Source review shows the recreation path reconnects
channels with `gdma_connect()`, which itself resets the channel FSM/FIFO. The
v2.9/v3.2/v3.3 contrast therefore does not isolate a channel lifecycle effect
beyond reset; channel recreation also bundles interrupt and object replacement.
v3.4 separately establishes that resetting the same channel objects each epoch
is sufficient for this workload. Its minimum useful interval remains unknown:
compare its 1,099-copy epochs with 1,754 and 1,755 copies between resets, where
v2.9 previously stalled after 1,755 post-reset submissions.

The [v3.3 physical receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-v3.3.0-groupkeeper-attempt03/copy-benchmark.json),
[PASS baseline restore](../../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-v3.3.0-groupkeeper-attempt03/restore-S3-B-baseline.json),
[build receipt](artifacts/copybench-build-receipt-3.3.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control.json)
and [209,536-byte firmware image](artifacts/s3-psram-spool-copybench-3.3.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control.bin)
retain exact evidence. Image SHA-256:
`B49EBB0079869C7CCF6240AB9374635CD45083C70040947FE383A986A3D7E7B1`. The
image was built from ESP-IDF 5.5.5 base commit
`b774170ff46c393eeb5e495ea37936038d3f4f4f`, for ESP32-S3 with 4 MB flash,
quad PSRAM at 40 MHz, and radio initialization absent. The v3.3 GDMA patch SHA-256
is `E437930853F546332B5FBBF12CA4F58CBBF1488C87FC136E98C03C26731B4C75`. The
specimen was restored app-only to IQTEL2 and verified `SAFEINFO radio=off`;
no RF commands were sent.

Two setup attempts are preserved independently from the successful run.

- Attempt 1 flashed the v3.3 candidate, then host preflight selected the v3.2
  instrumentation manifest and rejected the patch identity before sending a
  benchmark command. The [host-abort receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-v3.3.0-groupkeeper-attempt01/host-validation-failure.json),
  [PASS candidate-flash receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-v3.3.0-groupkeeper-attempt01/flash-copybench-S3-B.json)
  and [PASS baseline restore](../../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-v3.3.0-groupkeeper-attempt01/restore-S3-B-baseline.json)
  retain the sequence. No benchmark command or copy trial ran.
- Attempt 2 flashed the candidate and sent the benchmark command, but the host
  omitted the origin-24 setup expectation and rejected the otherwise expected
  1,084-byte guarded setup before trial 0. The setup remains in the
  [benchmark receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-v3.3.0-groupkeeper-attempt02/copy-benchmark.json);
  the [host-abort receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-v3.3.0-groupkeeper-attempt02/host-validation-failure.json),
  [PASS candidate-flash receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-v3.3.0-groupkeeper-attempt02/flash-copybench-S3-B.json)
  and [PASS baseline restore](../../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-v3.3.0-groupkeeper-attempt02/restore-S3-B-baseline.json)
  retain the sequence. No copy trial ran.

Both failed setup attempts were restored to IQTEL2 and verified radio-off. The
corrected third attempt completed the full discriminator.

## v3.4 same-channel reset-each-epoch control — PASS

v3.4 retains the v3.3 copy channels, interrupt registrations, async-memcpy
context/pool, and source/destination mapping, then calls `gdma_reset()` on the
same RX/TX channels at each idle barrier after trials 0, 1, and 2. S3-B/COM27
passed all four 1,099-copy trials (4,396 copies). Data and guards passed with
zero data, descriptor, start, or EXTMEM-reject errors. Trial CRC32 was
`76505282` then `A712CD20` for trials 1–3. Throughput ranged from 6.123486 to
6.126569 MB/s (median 6.126147 MB/s). Both reset calls returned zero at all
three barriers; the FSM was idle before and after, and cumulative RX/TX start,
EOF, and callback counts remained 1,099, 2,198, then 3,297.

This establishes that a reset at every 1,099-copy epoch is sufficient for this
specific radio-off memory-copy workload without channel reallocation or context
reinstall. It does not show reset is necessary, identify a minimum reset
interval, or qualify a live receiver/USB stream. TX pending raw status remained
`0x9` across reset while its masked status stayed zero; RX pending status stayed
zero. The pinned ESP-IDF 5.5.5 S3 definitions identify TX bits 0 and 3 as the
normal `TX_DONE` and `TX_TOTAL_EOF` latches, consistent with the zero error
counters and successful subsequent epochs. No status-clearing action was taken.

The first physical run stopped after trial 0 and the first reset because the
host parser mistook the `channel_reset` intertrial event for the final `done`
record. It was a host protocol false-stop, not a firmware/GDMA failure; the
runner was corrected to require an explicit, validated `done` record. The
[failed host attempt](../../evidence/physical/auxiliary/s3-psram-copybench-20261201-channelreset-each-backlog4-v3.4.0/copy-benchmark.json)
and its [PASS baseline restore](../../evidence/physical/auxiliary/s3-psram-copybench-20261201-channelreset-each-backlog4-v3.4.0/restore-S3-B-baseline.json)
are retained separately from the [completed physical receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261201-channelreset-each-backlog4-v3.4.0-attempt02/copy-benchmark.json)
and [PASS restore](../../evidence/physical/auxiliary/s3-psram-copybench-20261201-channelreset-each-backlog4-v3.4.0-attempt02/restore-S3-B-baseline.json).
The completed run verified `SAFEINFO radio=off` before and after. No RF
commands were sent.

The [208,464-byte image](artifacts/s3-psram-spool-copybench-3.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control.bin)
has SHA-256
`25BE65A0B3BFF9D6D5F1F31DA4B7B7D05C7A482E7CDF04871398018C07E015A7`. Its
[build receipt](artifacts/copybench-build-receipt-3.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control.json)
pins ESP-IDF 5.5.5 base commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`,
quad PSRAM at 40 MHz, no radio initialization, and the v3.3 diagnostic patch
SHA-256 `E437930853F546332B5FBBF12CA4F58CBBF1488C87FC136E98C03C26731B4C75`.
The [reset-interval bracket](../../research/S3-SPOOL-FOLLOWUP.md#reset-interval-bracket-v35-result)
was completed in v3.5; see the section below. A true reset-free route-only
control would require test-only LL programming that bypasses the reset
performed by `gdma_connect()`.

## v3.5 same-channel reset-interval bracket — scoped boundary reproduced

The v3.5 radio-off run used S3-B / COM27 (ESP32-S3, 4 MiB flash, 2 MiB quad
PSRAM at 40 MHz) and retained the v3.4 mapping, backlog, channel objects,
callbacks, async-memcpy context/pool, and same-object `gdma_reset()` at each
idle barrier. The four trials were one 1,099-operation baseline followed by
three epochs at the selected interval. This remained internal-source to PSRAM
copy traffic; firmware omitted radio initialization, both SAFEINFO checks
reported radio off, and no RF commands were sent.

The **1,754-operation arm passed** all four trials. Each mapped epoch moved
1,845,064 bytes; all trial CRCs were `76505282`, guards and contents passed,
and data, descriptor, start, and EXTMEM-reject errors stayed at zero. Reset
barrier callback totals were 1,099, 2,853, and 4,607; the final callback count
was 6,361. Mean reported internal-copy throughput was 6.143 MB/s across four
trials. This is a short memory-copy rate, not RF or USB throughput.

The **1,755-operation arm is INCONCLUSIVE** for copy integrity and records the
preregistered `expected_boundary_timeout`. Trial 0 passed its 1,099-operation
baseline. Trial 1 stopped at zero-based `operation_index=1754`, the 1,755th
submission since reset: a 1,052-byte copy at destination phase 28, after
2,853 callbacks. The preserved GDMA snapshot showed global RX/TX start attempts
2,854 and normal RX/TX EOF counts 2,853; abnormal EOF, descriptor errors, and
start failures were zero. RX/TX raw pending status was `0x21`/`0x09` with
masked status zero; FSM state was 3, RX was unparked and TX parked, and
EXTMEM_REJECT raw/status/address were all zero. The snapshot matches the
[v2.9 stall receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261201-channelreset-backlog4-v2.9.0/copy-benchmark.json)
signature, which occurred at operation index 655 after its preceding
1,099-operation epoch: that run had also completed 1,754 submissions since its
last reset before stalling on the next submission. Together, v3.5 and v2.9
support a boundary of 1,754 completed submissions after same-channel reset,
then a stall on submission 1,755 for this exact workload and mapping. They do
not establish a general GDMA limit or explain the underlying stall mechanism.

Register decoding narrows the observed state: RX raw `0x21` is `IN_DONE` plus
`INFIFO_FULL_WM`; TX raw `0x09` is `OUT_DONE` plus `OUT_TOTAL_EOF`. No latched
RX/TX FIFO overflow or underflow, descriptor error or empty, RX success/error
EOF, or TX EOF bits were present. `INT_ST` masked zero means these raw causes
were not asserting through the enabled/masked path. The RX descriptor FSM was
working and unparked; TX was idle and parked. RX FIFO level counts were
L1/L2/L3 = 20/16/16 bytes, with L2/L3 reporting full; TX levels were 16/16/16
bytes and all reported full. The register snapshot was not a coherent freeze.
The zero EXTMEM_REJECT readout does not rule out transient/cleared status or
other memory/cache faults.

Both completed arms restored the app-only IQTEL2 baseline; restore receipts
report PASS, the same baseline image SHA-256
`E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`, and
radio-off SAFEINFO. The clean 241,120-byte [v3.5 firmware image](artifacts/s3-psram-spool-copybench-3.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-backlog4-control.bin)
has SHA-256
`EE3FE432D6D36EFA03141768EACDF627E00CFD5EA598A24266F586D1750365A1`. Its
[build receipt](artifacts/copybench-build-receipt-3.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-backlog4-control.json)
records ESP-IDF commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`, the
GDMA patch SHA-256
`8E72822C70B5F1FA10D36DFA38DB0D7E138C944188B825CFEA56FD4623F389BA`,
`idf_submodule_check_skipped: true`, and radio initialization absent.

The [1,754 receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261201-v3.5-flash-retry/reset-interval-1754/copy-benchmark.json)
and [restore](../../evidence/physical/auxiliary/s3-psram-copybench-20261201-v3.5-flash-retry/reset-interval-1754/restore-S3-B-baseline.json),
and the [1,755 receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261201-v3.5-flash-retry/reset-interval-1755/copy-benchmark.json)
and [restore](../../evidence/physical/auxiliary/s3-psram-copybench-20261201-v3.5-flash-retry/reset-interval-1755/restore-S3-B-baseline.json)
retain both physical outcomes. An earlier wrapper attempt was rejected at
candidate-flash admission because the host CLI did not yet map the v3.5
capability; no candidate was flashed and no copy trial ran. The attempt and
its PASS IQTEL2/radio-off restore are preserved
[here](../../evidence/physical/auxiliary/s3-psram-copybench-20261130-phasecycle-gap32-source1-rotate8-1084-v3.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-1754-backlog4-control/restore-S3-B-baseline.json).
The capability mapping was then corrected and its focused flash-admission
tests passed before the two completed arms.

The [v3.6 evidence record](../../docs/EVIDENCE.md#s3-selective-gdma-channel-reset-arms--2026-12-02)
and [follow-up analysis](../../research/S3-SPOOL-FOLLOWUP.md#v36-selective-reset-directional-pair)
complete the planned fresh RX-only and TX-only arms. They show a one-mapping-
cycle difference in this pair, but not an independent channel-age measurement
or causal reset effect: both channels share the M2M path and the snapshots are
not coherent freezes. Keep radio off and transfer geometry fixed. Do not treat
this copy path as SDR acquisition qualification.

## v3.6 selective-reset RX arm — stack overflow, not a boundary result

The first fully validated v3.6 RX-only physical arm passed the 1,099-copy
baseline (1.156 MB in 189.8 ms, CRC32 `76505282`, zero content or guard errors)
and reported an RX-only reset success at strict idle. About 234 ms later the
device reported `A stack overflow in task main has been detected.` and rebooted.
No post-reset trial or usable boundary snapshot was received. The runner saved
an INCONCLUSIVE receipt and a timestamped UART transcript; this is a target
task-stack failure and does not establish a GDMA timeout or reset-channel
effect. The wrapper restored the IQTEL2 baseline and verified radio off.

The v3.6 main task used IDF's 3,584-byte default stack. Retry5 raised
`CONFIG_ESP_MAIN_TASK_STACK_SIZE` to 8,192 bytes; `build.ps1` enforces and
re-reads that setting, while the build receipt records the generated sdkconfig
hash. The host runner also persists each UART line, prints parsed `MCOPY` event progress, classifies target stack
overflow, and exits INCONCLUSIVE after 60 seconds without a device event. See
the [physical run and UART evidence](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-rx-retry3/selective-reset-RX/)
and [follow-up journal](../../research/S3-SPOOL-FOLLOWUP.md#v36-rx-only-arm-a-task-stack-failure-before-a-usable-boundary-record).
The 8,192-byte build and retry5 RX run subsequently reached a validated
boundary record with 4,332 bytes of task-stack headroom; the paired results
are recorded below.

## v3.6 selective channel reset — scoped directional observation

The 213,152-byte v3.6 image (SHA-256
`443F7CA233CD0C340CAA99EB7A78788FAE07CC0FBFEB4B40D4F6A48C198BA13B`) was
run radio-off on S3-B / COM27. The [firmware artifact](artifacts/s3-psram-spool-copybench-3.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-selective-channelreset-backlog4-control.bin)
and [build receipt](artifacts/copybench-build-receipt-3.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-selective-channelreset-backlog4-control.json)
preserve the exact image and configuration. Both arms passed the 1,099-copy baseline with
CRC32 `76505282`, zero content/guard errors, 1,099 callbacks, and about
6.095 MB/s. Main-task stack watermark stayed at 4,332 bytes free.

The [RX-only reset receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-rx-retry5/selective-reset-RX/copy-benchmark.json)
passed the reset at idle and continued through global attempt 1,755, then
timed out at attempt 2,854 (operation 1,754, 1,754 post-reset completions).
The [TX-only reset receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-tx-retry1/selective-reset-TX/copy-benchmark.json)
timed out at attempt 1,755 (operation 655, 655 post-reset completions).
Both have matched RX/TX EOF counts and no descriptor/start/abnormal-EOF errors;
both are **INCONCLUSIVE** for copy integrity. Both wrappers restored the same
IQTEL2 app-only baseline and verified radio off: [RX restore](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-rx-retry5/selective-reset-RX/restore-S3-B-baseline.json),
[TX restore](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-tx-retry1/selective-reset-TX/restore-S3-B-baseline.json).

This pair observes a one-cycle difference between the RX-only and TX-only
reset runs, but the firmware age fields are derived from shared application
callback bookkeeping, not independent channel counters. The async copy still
uses a coupled M2M trigger, and the snapshots are not coherent freezes. The
physical difference is not a causal conclusion or a general GDMA limit. See
the [research journal](../../research/S3-SPOOL-FOLLOWUP.md#v36-selective-reset-directional-pair)
for detailed counters and limitations. The order-reversed replication below
confirmed the same observed pattern.

### v3.6 order-reversed replication

With TX run first and RX second, the [TX arm](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-reverse-order-tx1/selective-reset-TX/copy-benchmark.json)
again timed out at attempt 1,755 (operation 655), and the [RX arm](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-reverse-order-rx1/selective-reset-RX/copy-benchmark.json)
again timed out at attempt 2,854 (operation 1,754). Their baselines passed
with CRC32 `76505282` and throughput 6.094817/6.095042 MB/s; each retained
4,332 bytes of minimum stack watermark. Both outcomes are INCONCLUSIVE for
copy integrity, and both restores verified radio-off. See their [TX restore](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-reverse-order-tx1/selective-reset-TX/restore-S3-B-baseline.json)
and [RX restore](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-reverse-order-rx1/selective-reset-RX/restore-S3-B-baseline.json).

The result is stable under reversed run order but still does not establish a
reset cause. The next useful comparator is the matched v3.6 no-reset arm; v3.5
already covers resetting both channels.

### Additional order-reversed repeat — 2026-12-03

A fresh TX-first/RX-second repeat on S3-B / COM27 used the same 213,152-byte
radio-off image (SHA-256
`443F7CA233CD0C340CAA99EB7A78788FAE07CC0FBFEB4B40D4F6A48C198BA13B`). Both
1,099-copy baselines passed CRC32 `76505282` and guards at 6,094,495 and
6,094,720 B/s. TX-only reset again stalled at attempt 1,755 / operation 655;
RX-only reset crossed attempt 1,755, then stalled at attempt 2,854 / operation
1,754. Each timeout had matching RX/TX EOF counts and no descriptor, start, or
abnormal-EOF errors; both copy-integrity results are **INCONCLUSIVE**. The
raw [TX-first](../../evidence/physical/auxiliary/s3-psram-copybench-20261203-v3.6-order-reversed-repeat/tx-first/selective-reset-TX/copy-benchmark.json)
and [RX-second](../../evidence/physical/auxiliary/s3-psram-copybench-20261203-v3.6-order-reversed-repeat/rx-second/selective-reset-RX/copy-benchmark.json)
receipts retain the boundary snapshots and UART records. Both app-only IQTEL2
restores passed and verified radio off: [TX](../../evidence/physical/auxiliary/s3-psram-copybench-20261203-v3.6-order-reversed-repeat/tx-first/selective-reset-TX/restore-S3-B-baseline.json),
[RX](../../evidence/physical/auxiliary/s3-psram-copybench-20261203-v3.6-order-reversed-repeat/rx-second/selective-reset-RX/restore-S3-B-baseline.json).
The [paired receipt summary](../../evidence/physical/auxiliary/s3-psram-copybench-20261203-v3.6-order-reversed-repeat/order-reversed-repeat-summary.md)
is reproducible with
[`summarize_v36_order_reversed_repeat.py`](summarize_v36_order_reversed_repeat.py).

This is a second reversed-order pair, not an independent board replication.
The same directional association recurs, but the selected/unselected channel
ages are still inferred from shared callback bookkeeping and the M2M trigger is
coupled. No reset-causality or SDR-capability claim follows.

### v3.7 matched no-reset control — two radio-off repeats

The [v3.7 build receipt](artifacts/copybench-build-receipt-3.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control.json)
binds the 215,136-byte no-reset image, SHA-256
`0D0BF5BDBCE35B4C82E5FC7CA7AF40DB03DACB48480E5B8DCAFE4853F4DFA914`, to
pinned IDF commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`. The image keeps
radio initialization absent and adds the `NONE` mode: after the baseline it
checks idle counters and errors, confirms zero reset API calls, and returns to
the mapped epoch without resetting either channel.

Two runs on S3-B / COM27 used that exact image. Both passed the 1,099-copy
baseline with CRC32 `76505282`, zero data/guard errors, and 6,095,363 / 6,095,588
B/s. Both strict no-reset checkpoints passed with zero API calls and unchanged
idle counters. Each then completed 655 mapped copies and timed out on operation
655 at global attempt 1,755. Both timeout snapshots reported RX/TX raw pending
status `0x21`/`0x09`, FSM state 3, matching 1,754 RX/TX EOFs, and zero
descriptor/start/abnormal-EOF errors. The mapped-copy result is
**INCONCLUSIVE**. This repeats on the same board and does not provide independent
board evidence.

Receipts: [initial run](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v3.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control/copy-benchmark.json),
[repeat](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.7-no-reset-retry1/no-reset-control/copy-benchmark.json),
and [comparison summary](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v3.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control/comparison-summary.json).
Both runs restored the IQTEL2 baseline and verified radio off: [initial restore](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v3.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control/restore-S3-B-baseline.json)
and [repeat restore](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.7-no-reset-retry1/no-reset-control/restore-S3-B-baseline.json).

No-reset and TX-only reset each stalled at attempt 1,755 in both repetitions;
RX-only reset crossed attempt 1,755 and reached 2,854 in both run orders. This
directional association does not prove causality: channel-age fields are
derived from application bookkeeping, RX/TX share the M2M trigger, and timeout
snapshots are not coherent freezes. The next useful step is a matched
RX-versus-TX reset intervention at the first boundary, guarded by a fresh
strict-idle check immediately before each reset.

### v3.8 first-boundary selective reset — repeated directional result

Count clarification: `trial:1.operations=1755` reports the full second trial,
including the 655 mapped copies completed before the reset at operation index
655. A completed arm therefore performed 1,100 mapped copies after that reset;
the 1,755 count is not a post-reset-only count.

The [v3.8 artifact](artifacts/s3-psram-spool-copybench-3.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-selective-reset-control.bin)
is 214,160 bytes, SHA-256
`3A4B3F8986838300E81499DFDB8C870B903E72C2C2CB4B06A08C92F8401CA7A4`; its
[build receipt](artifacts/copybench-build-receipt-3.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-selective-reset-control.json)
pins IDF commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`, quad PSRAM at
40 MHz, the v3.6 GDMA patch, and radio initialization absent.

Four radio-off runs on S3-B / COM27 repeated the first-boundary RX/TX-only
reset comparison in both orders. All baseline trials passed 1,099 copies with
CRC32 `76505282`, zero data/guard errors, and about 6.095 MB/s. At global
attempt 1,755, the reset guard and selected API passed with unchanged counts
(1,754 callbacks/starts/EOFs), software FSM IDLE, empty software queue,
`dma_may_be_active=false`, and zero errors. RX/TX pending raw/masked status was
`0/0` and `9/0`.

The [TX-first arm](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.8-TX-retry4/boundary-selective-reset-TX/copy-benchmark.json)
and [order-reversed TX arm](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.8-order-reversal-TX/boundary-selective-reset-TX/copy-benchmark.json)
each passed the TX reset API, then timed out on mapped operation 655 at the
same attempt after 655 mapped completions; mapped-copy integrity is
**INCONCLUSIVE**. The [RX-second arm](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.8-RX-retry1/boundary-selective-reset-RX/copy-benchmark.json)
and [RX-first arm](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.8-order-reversal-RX/boundary-selective-reset-RX/copy-benchmark.json)
passed the RX reset API and completed 1,755 mapped operations total (655 before
the reset and 1,100 after; 1,846,116 bytes) with CRC32 `76505282`, no data
errors, and intact guards. Both snapshots
at attempts 1,755 and 2,854 were recorded. Every wrapper restored app-only
IQTEL2 and verified radio off; no RF command was issued.

Pinned IDF source shows that `gdma_reset()` resets only the selected direction's
FSM and FIFO pointer. The repeated RX/TX split is a useful same-board
association, not proof of root cause, independent channel age, or a general
GDMA/SDR limitation. The [journal](../../research/S3-SPOOL-FOLLOWUP.md#v38-first-boundary-selective-reset--repeated-directional-result)
records scope and harness failures; the [evidence catalogue](../../docs/EVIDENCE.md#s3-v38-boundary-selective-reset--2026-12-02)
links each accepted receipt and restoration.

### v3.9 boundary-reset hardware snapshots

The [v3.9 artifact](artifacts/s3-psram-spool-copybench-3.9.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-state-snapshot-control.bin)
is 215,152 bytes with SHA-256
`00C20F87FE2B2F1569D145A5D5AA2089EB89A481DAFD9FDEB17EF57CF58D3EBA`. It
uses the pinned v3.6 GDMA instrumentation patch, IDF commit
`b774170ff46c393eeb5e495ea37936038d3f4f4f`, quad PSRAM at 40 MHz, and no
radio initialization.

On S3-B / COM27, the [RX arm](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.9-RX-attempt03/boundary-selective-reset-RX/copy-benchmark.json)
passed its guarded reset at attempt 1,755 and completed all 1,755 mapped
copies (CRC32 `76505282`, zero errors, intact guards). In reversed order, the
[TX arm](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.9-TX-second/boundary-selective-reset-TX/copy-benchmark.json)
returned PASS from the reset API but timed out on mapped operation 655 after
655 mapped completions; copy integrity is **INCONCLUSIVE**. Both 1,099-copy
baselines passed. The reset gate required software idle and both hardware
links parked; each reset call returned success.

Visible hardware state was unchanged before/after either reset. Both links
remained parked, heads/prefetch addresses were zero, interrupt-enable and FIFO
registers were identical, RX/TX pending raw/masked status stayed `0/0` and
`9/0`, and the sampled EOF/EXTMEM_REJECT fields did not change. The snapshots
do not expose reset-internal FSM state and are not coherent freezes. Every
physical arm restored app-only IQTEL2 and verified radio off. There was no RF
command.

The [first runner preflight](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.9-RX-first/boundary-selective-reset-RX/runner-preflight-failure.json)
and [INFO? retry](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.9-RX-attempt02/boundary-selective-reset-RX/runner-info-preflight-failure.json)
are recorded but excluded; neither started a benchmark. Next add one
1,052-byte internal-SRAM DMA canary after the reset, then retry the mapped
operation. A successful canary followed by a PSRAM stall would narrow the
fault to the mapped path, while a failed canary would point to a broader
post-reset DMA/handle problem. Neither outcome alone identifies a specific
hardware cause.

### v4.0 boundary internal-canary control — replicated on both S3 boards

The 217,376-byte radio-disabled v4.0 image is SHA-256
`C9AE37E4384648C7770079AD2644114222FA660001C42545F8915F5231DD2BDA`; its
[build receipt](artifacts/copybench-build-receipt-4.0.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-control.json)
records IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f`, the v3.6 selective-reset
patch, quad PSRAM at 40 MHz, and no radio initialization. The firmware adds one
1,052-byte internal-DMA source-to-stage canary immediately after the guarded
first-boundary reset and before mapped PSRAM operation 655.

Four counterbalanced S3-B / COM27 arms produced the same result by reset
selection: both RX-only reset runs completed 1,755 mapped operations with CRC32
`76505282`, zero errors, and intact guards; both TX-only reset runs passed the
internal canary (CRC32 `F45CB9A4`) then timed out at mapped operation 655 / global
start attempt 1,756. Every run passed the 1,099-copy baseline and restored the
app-only IQTEL2 image with radio-off verification. The first TX live receipt
contains a host validator error; its original UART and receipt are preserved,
and a separate [offline revalidation receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v4.0.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-TX-control/copy-benchmark-revalidated.json)
applies the corrected v4.0 timeout validator.

The same two-order pair was then repeated on S3-A / COM16. Both RX-selected
arms again passed the mapped epoch; both TX-selected arms again timed out on
operation 655 after the canary passed. The
[S3-B pair comparison](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.0.0-paired-comparison.json)
and [two-board comparison](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.0.0-two-board-replication.json)
contain the arm receipts, raw UART hashes, app-only candidate write records,
and per-arm IQTEL2 restoration receipts.

All four TX timeout snapshots agree on 1,756 RX/TX starts and 1,755 EOF
completions, pending raw status `0x21`/`0x09` with masks zero, FSM state 3,
RX link not parked, TX link parked, and sampled EXTMEM_REJECT status zero.
These read-only snapshots are not coherent freezes. The repeated two-board,
two-order result is a strong selection-associated observation for this build
and workload, not an identified DMA/PSRAM mechanism or general S3 limitation.
All eight arms used radio-off firmware and issued no RF commands; both boards
are currently restored to the qualified IQTEL2 baseline.

### v4.1 no-reset internal-canary control — replicated on both S3 boards

The [v4.1 artifact](artifacts/s3-psram-spool-copybench-4.1.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-no-reset-control.bin)
is 213,760 bytes with SHA-256
`BCA49E62910B9A8F2C586673E975455F28DD0C0BF8A8CAA7DC442AF1F53A3A9C`. Its
[build receipt](artifacts/copybench-build-receipt-4.1.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-no-reset-control.json)
pins IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f`, the v3.6 GDMA patch,
quad PSRAM at 40 MHz, and no radio initialization.

The [S3-B / COM27 run](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v4.1.0-no-reset-canary-attempt02/copy-benchmark.json)
and [S3-A / COM16 replication](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.1.0-s3a-no-reset-canary-replication-attempt01/copy-benchmark.json)
both passed the 1,099-copy baseline (CRC32 `76505282`, about 6.094 MB/s), the
strict no-reset checkpoints, and the same 1,052-byte internal-to-internal DMA
canary (CRC32 `F45CB9A4`). Neither called a reset API. On both boards the next
mapped operation 655 timed out at global start attempt 1,756 after 655 mapped
completions. Data integrity for that incomplete mapped operation is
**INCONCLUSIVE**; each run reported zero start, descriptor, and EOF errors.

The [two-board comparison receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.1.0-two-board-comparison.json)
records the matching outcome and hashes of the candidate, UART captures,
candidate writes, and restorations.

Both wrappers restored app-only IQTEL2 and verified radio off: [S3-B restore](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v4.1.0-no-reset-canary-attempt02/restore-S3-B-baseline.json)
and [S3-A restore](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.1.0-s3a-no-reset-canary-replication-attempt01/restore-S3-A-baseline.json).
The earlier [S3-B preflight rejection](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v4.1.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-no-reset-control/restore-S3-B-baseline.json)
did not write the candidate; its baseline restore passed and it is excluded
from the measured pair. No RF command was issued.

This reproduces the no-reset timeout with a passing internal canary on both
boards. It narrows neither the exact GDMA/PSRAM failure mechanism nor general
radio/capture capability.

### v4.2 dual-reset order control — six runs across both S3 boards

The [v4.2 firmware](artifacts/s3-psram-spool-copybench-4.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-order-control.bin)
is 231,248 bytes, SHA-256
`7F2963A3143BD0385221F191E0FF41E16D2A02867B38F8BEED8965C68248464C`. Its
[build receipt](artifacts/copybench-build-receipt-4.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-order-control.json)
identifies the pinned IDF/v3.6 GDMA environment, quad PSRAM at 40 MHz, and
absent radio initialization.

The [hash-bound comparison](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.2-dual-reset-order-comparison.json)
validates six runs: four S3-B / COM27 runs in counterbalanced execution order,
and one TX→RX then RX→TX pair on S3-A / COM16. All six passed the 1,099-copy
baseline, the two separately guarded one-channel resets, four valid
parked/radio-off snapshots, and the 1,052-byte internal-memory canary (CRC32
`F45CB9A4`). The second trial had 1,755 mapped copies total: 655 before the
reset boundary and 1,100 after the canary. Those resumed copies completed with
CRC32 `76505282`, zero errors, and intact guards.

RX→TX and TX→RX both completed on each board. Median second-trial rates were
2.5048 and 2.5050 MB/s respectively; these include the 655-copy prefix, reset
calls and canary. No order-dependent difference was observed. Every candidate
install passed ROM identity and app verification;
every wrapper restored the app-only IQTEL2 baseline and verified `radio=off`.
No RF command was issued. This does not determine which reset is necessary or
identify a GDMA/PSRAM mechanism.

Per-arm receipts and raw UART logs are under
[`pair 1`](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.2-dual-reset-order-pair),
[`counterbalanced pair 2`](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.2-dual-reset-order-counterbalanced-pair),
and [`S3-A replication`](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.2-dual-reset-order-s3a-replication).

### v4.3.1 extended epoch — same stall in both reset orders

The [v4.3.1 firmware](artifacts/s3-psram-spool-copybench-4.3.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-control.bin)
is 231,792 bytes, SHA-256
`8EF636A5FD9709DA7E400A770AFFC69A3A01E9E245B92C20C1AE838BFB6793FE`. Its
[build receipt](artifacts/copybench-build-receipt-4.3.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-control.json)
pins the radio-disabled ESP32-S3 quad-PSRAM/40 MHz image and IDF 5.5.5 with the
v3.6 selective-reset patch.

The [comparison receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.3.1-extended-epoch-order-pair-attempt03/comparison-receipt.json)
validates the two S3-B / COM27 arms and hashes their raw UART logs, candidate
images, build receipts, app-only install receipts, and IQTEL2 restore receipts.
Both arms passed the 1,099-copy baseline, two individually guarded channel
resets at global attempt 1,755, four valid parked/radio-off reset snapshots,
and a 1,052-byte internal-memory canary (CRC32 `F45CB9A4`). Both recorded a
second state snapshot at attempt 2,854, then timed out at attempt 3,514 while
copying trial operation 2,413. The timed-out transfer targeted destination
slot 215 (relative offset 233,060 bytes) from source offset 24,196 bytes.

At timeout, 3,513 RX/TX EOFs and application callbacks had completed; the next
start had been attempted, the driver FSM remained RUN, RX was not parked and
TX was parked. No descriptor error or external-memory reject was reported.
The mapped copy integrity is **INCONCLUSIVE**. The same location and count in
both reset orders makes reset order an unlikely explanation for this profile,
but does not distinguish repeated-address behavior from cumulative transaction
count or another interaction. Candidate install and app-only baseline restore
passed identity and image verification; `SAFEINFO` remained radio-off. No RF
command was issued.

The [accepted attempt directory](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.3.1-extended-epoch-order-pair-attempt03)
contains per-arm firmware, build, install, UART, run, and restore receipts.
Earlier history remains separate: [v4.3.0 preflight rejection](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.3-extended-epoch-order-pair),
[v4.3.0 profile identity mismatch](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.3-extended-epoch-order-pair-attempt02),
[v4.3.1 setup pre-trial rejection](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.3.1-extended-epoch-order-pair),
and [v4.3.1 post-run validator mismatch](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.3.1-extended-epoch-order-pair-attempt02).
The post-run arm logs retain the physical timeout observations, but all four
directories are excluded from the accepted, hash-validated comparison because
their host/profile failures differ from the clean attempt03 receipts.

### v4.3.1 S3-A replication — RX-TX

The [three-arm comparison receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.3.1-three-arm-replication-comparison.json)
adds an independently identified S3-A / COM16 RX-TX run using the exact same
firmware SHA and build receipt. It matches both S3-B arms: baseline, reset
sequence, snapshots, canary, second boundary, and timeout at global attempt
3,514 / mapped operation 2,413 / destination slot 215. Candidate install and
IQTEL2 restore receipts both passed identity verification and confirmed
radio-off. This makes a single-board anomaly less likely; S3-A has only one
reset order so far, and the copy result remains **INCONCLUSIVE**. Raw files are
under the [S3-A arm directory](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.3.1-s3a-extended-epoch-replication/dual-reset-order-RX-TX).

### v4.3.1 close plan — updated by the v4.4 experiments

The original whole-epoch destination rotation timed out at operation 654 in
v4.4.0, before its reset/canary boundary, and did not answer the intended
post-boundary question. The v4.4.1 follow-up preserved the original mapping
through the guarded reset and canary, then rotated the later mapped operations.
That accepted result is recorded below.

### v4.4.1 post-canary destination rotation — both reset orders and two specimens

The [radio-disabled v4.4.1 image](artifacts/s3-psram-spool-copybench-4.4.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate1-control.bin)
is 232,016 bytes, SHA-256
`B492AEF74E6EFFB18094B6C6F0AE4CE221E770F08CAA9C94ADACBE5F65E1C558`. The
[build receipt](artifacts/copybench-build-receipt-4.4.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate1-control.json)
pins IDF commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`, the v3.6 GDMA patch,
quad PSRAM at 40 MHz, and absent radio initialization.

The [comparison receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.4.1-post-canary-slot-rotation-control/rotation-comparison.json)
validates RX→TX and TX→RX on S3-B / COM27 and TX→RX on S3-A / COM16. Each arm
passed its 1,099-copy baseline, both guarded resets, parked-link snapshots,
internal-memory canary, and second boundary snapshot. All three timed out at
attempt 3,513 / mapped operation 2,412 on destination slot 215, offset 233,060,
address `0x3C0696BC`, phase 28, while reading source offset 23,144. This differs
from v4.3.1 by one source frame and one operation/start count, but preserves the
destination signature. The finding localizes the failure toward the repeated
destination mapping, but does not establish a mechanism; copy integrity remains
**INCONCLUSIVE**.

Both S3-B reset orders match, and S3-A reproduces the TX→RX signature. All
candidate writes and app-only IQTEL2 restorations passed identity checks and
verified radio off. No RF command was issued. The next discriminator shifts
the second mapped trial's destination base by 32 bytes while preserving phase,
to separate a slot-relative effect from an absolute-address effect.

### v4.5.0 post-canary base shift — both reset orders on S3-B

The [radio-disabled v4.5.0 image](artifacts/s3-psram-spool-copybench-4.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-base-shift32-control.bin)
is 232,176 bytes, SHA-256
`20BE42D319EC02627293ADF826BBF5B3A58181B632B6C1DCCAF52ACAAEC44173`. Its
[build receipt](artifacts/copybench-build-receipt-4.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-base-shift32-control.json)
pins IDF commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`, the v3.6 GDMA patch,
quad PSRAM at 40 MHz, and absent radio initialization. The v4.5.0 change
advances only the mapped trial's destination base by 32 bytes after the
guarded reset and canary, retaining the post-canary one-slot rotation and
destination phase modulo 32.

The [hash-bound comparison receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.5.0-base-shift32-attempt02/base-shift-comparison.json)
validates two v4.5.0 arms on S3-B / COM27, TX→RX and RX→TX, against the matched
v4.4.1 TX→RX control. Both v4.5.0 arms passed the baseline (1,099 operations,
CRC32 `76505282`), guarded resets, internal-memory canary (1,052 bytes, CRC32
`F45CB9A4`), and the attempt-2,854 state snapshot. Both then timed out at
attempt 3,513 / mapped operation 2,412 / slot 215 / offset 233,060 / source
offset 23,144 / phase 28, at address `0x3C0696DC`. The v4.4.1 control has the
same mapped signature at `0x3C0696BC`. Each v4.5.0 timeout had 3,512 callbacks
and RX/TX EOFs against 3,513 starts, no descriptor error, and no EXTMEM reject.
The result is **INCONCLUSIVE**.

Both candidate app-only writes passed identity checks. Both wrappers restored
the IQTEL2 baseline app-only, verified `SAFEINFO radio=off`, and issued no RF
command. A first host-admission attempt stopped before candidate flash because
the new capability mode was missing from the helper's CLI choices; its
recovery receipt passed and is not counted as a benchmark arm. The later
TX→RX and RX→TX runs are the two accepted measurements in the comparison.

The repeated timeout at the shifted address weakens the fixed-absolute-address
explanation for this +32-byte displacement but does not prove a destination
slot cause. The subsequent v4.6.0 two-slot rotation arm is recorded below.

### v4.6.0 post-canary two-slot rotation — both reset orders on S3-B

The [radio-disabled v4.6.0 image](artifacts/s3-psram-spool-copybench-4.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate2-base-shift32-control.bin)
is 232,192 bytes, SHA-256
`48E2B846B6711A6C6755FBBAC6F87CAE30A0544A0FD2BD149E081FFC1CD8C73A`. Its
[build receipt](artifacts/copybench-build-receipt-4.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate2-base-shift32-control.json)
pins IDF commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`, the v3.6 GDMA patch,
quad PSRAM at 40 MHz, and absent radio initialization. It retains v4.5.0's
mapped-trial-1 base shift of 32 bytes and changes only post-canary destination
rotation from one to two slots beginning at mapped operation 655.

The [hash-bound comparison receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.6-post-canary-rotate2-base-shift32-attempt02/rotation-comparison.json)
validates TX→RX and RX→TX arms on S3-B / COM27 and revalidates the matched
v4.4.1/v4.5.0 comparison. Both v4.6.0 arms passed the 1,099-copy baseline
(CRC32 `76505282`), both separately guarded channel resets, the 1,052-byte
internal-memory canary (CRC32 `F45CB9A4`), and both boundary snapshots. Both
timed out at global attempt 3,512 / mapped operation 2,411 / slot 215 / source
offset 22,092 / relative destination offset 233,060 / phase 28 / address
`0x3C0696DC`. Each had 3,511 callbacks and RX/TX EOFs against 3,512 starts,
with no descriptor error or EXTMEM reject. Copy integrity is **INCONCLUSIVE**.

Against v4.5.0's rotation-1 result, v4.6.0 timed out one operation and one
1,052-byte source payload earlier while retaining destination slot 215, its
relative offset, absolute address, and phase. This matches the preregistered
slot-following signature rather than the operation/source-age signature. It
supports a slot-relative association in these tested mappings but does not
identify the GDMA/PSRAM mechanism. The [v4.6.0 comparison script](compare_v460_destination_rotate2.py)
regenerates the receipt and verifies raw UART, build, flash, and restoration
hashes.

An initial v4.6.0 TX-RX attempt installed the candidate app, then the host
runner raised a profile-admission `ValueError` before serial acquisition or a
benchmark command. The [failure record](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.6-post-canary-rotate2-base-shift32-attempt01/dual-reset-order-TX-RX/host-admission-failure.json)
links the observed exception to the PASS app-install and IQTEL2 restore
receipts. Raw runner stdout was not retained, so this remains a scoped
operator-recorded failure, not a benchmark measurement. The restore verified
radio off. Both accepted `attempt02` arms also restored IQTEL2 app-only, verified
`SAFEINFO radio=off`, and issued no RF command.

Next keep the +32-byte shift, source sequence, stride, reset/canary boundary,
backlog, and epoch fixed while increasing post-canary rotation from two to
three. The slot-following prediction is operation 2,410 / slot 215 / source
offset 21,040 / destination offset 233,060 / address `0x3C0696DC` / phase 28.
The operation/source-age prediction is operation 2,411 / slot 216 / source
offset 22,092 / destination offset 234,144 / address `0x3C069B18` / phase 24.
Any other timeout remains exploratory and **INCONCLUSIVE**; a timeout never
establishes copy integrity.

### v4.7.0 post-canary three-slot rotation — both reset orders on S3-B

The [radio-disabled v4.7.0 image](artifacts/s3-psram-spool-copybench-4.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift32-control.bin)
is 232,192 bytes, SHA-256
`24AF17596ED5B75847132367C13E49720F6DC3DCFE8568AB364589AF74003E6F`. Its
[build receipt](artifacts/copybench-build-receipt-4.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift32-control.json)
pins IDF commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`, the v3.6 GDMA
patch, quad PSRAM at 40 MHz, and no radio initialization. It preserves the
v4.6.0 +32-byte mapped-trial-1 base shift and changes only the post-canary
destination rotation from two slots to three beginning at mapped operation
655.

The [hash-bound comparison](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.7-post-canary-rotate3-base-shift32-attempt02/rotation-comparison.json)
validates the TX→RX and RX→TX arms on S3-B / COM27 and revalidates both v4.6.0
arms. Each v4.7 run passed the 1,099-operation baseline (CRC32 `76505282`),
two guarded resets, the 1,052-byte internal canary (CRC32 `F45CB9A4`), and both
boundary snapshots. Both timed out at global attempt 3,511 / mapped operation
2,410 / slot 215 / source offset 21,040 / relative destination offset 233,060 /
phase 28 / address `0x3C0696DC`. Each had 3,510 application callbacks and
RX/TX EOFs against 3,511 starts, no descriptor errors, and no EXTMEM reject.
Copy integrity remains **INCONCLUSIVE**.

Relative to v4.6.0, the timeout shifted back one operation and one 1,052-byte
source payload but retained destination slot 215 and the same offset, address,
and phase. That is the preregistered slot-following signature in both reset
orders and rejects the fixed operation/source-age prediction for these runs;
it does not distinguish a slot effect from the destination address/phase that
coincide at that mapping. Candidate installs and app-only IQTEL2 restores
passed on both arms, both restore receipts verified `SAFEINFO radio=off`, and
no RF command was sent. The [comparison script](compare_v470_destination_rotate3.py)
hash-checks the image, build/flash/restore receipts, raw UART traces, reset and
canary data, and matched v4.6.0 arms.

The first TX→RX wrapper attempt installed the candidate and then hit a Python
profile-allowlist `ValueError` before serial acquisition. The [attempt01 record](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.7-post-canary-rotate3-base-shift32-attempt01/dual-reset-order-TX-RX/host-admission-failure.json)
links the successful install and baseline restore. Raw runner stdout was not
retained; this is a host admission failure, not a measurement. S3-B was restored
to IQTEL2 app-only and verified radio-off. The accepted TX→RX and RX→TX runs
are in `attempt02`.

Next retain rotation 3, the operation/source sequence, reset/canary sequence,
stride, backlog, and 5,920-operation epoch while changing only the mapped-trial-1
base shift from +32 to +36 bytes. The slot-following prediction is operation
2,410 / slot 215 / source 21,040 / destination offset 233,060 / address
`0x3C0696E0` / phase 0. The operation/source-age alternative is operation
2,411 / slot 216 / source 22,092 / destination offset 234,144 / address
`0x3C069B1C` / phase 28. The +4-byte change preserves four-byte alignment, but
address and phase change together; neither timeout establishes cause. Keep
radio initialization absent, retain raw UART/GDMA evidence, and restore the
qualified IQTEL2 baseline after each arm.

### v4.8.0 mapped-trial-1 base shift +36 — both reset orders on S3-B

The [radio-disabled v4.8.0 image](artifacts/s3-psram-spool-copybench-4.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift36-control.bin)
is 232,192 bytes, SHA-256
`052E2092985F9D007BC1A1B6370055D3A93BF5CFC27DBCBD322FE85FC46136AA`. Its
[build receipt](artifacts/copybench-build-receipt-4.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift36-control.json)
pins IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f`, the v3.6 GDMA patch,
quad PSRAM at 40 MHz, and absent radio initialization. It preserves v4.7.0's
rotation=3 and changes only the mapped-trial-1 destination base shift from +32
to +36 bytes.

The [hash-bound comparison](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.8-post-canary-rotate3-base-shift36-attempt02/destination-base-shift-comparison.json)
validates TX→RX and RX→TX on S3-B / COM27 and revalidates the v4.7.0 pair.
Both v4.8 runs passed the 1,099-copy baseline (CRC32 `76505282`), both guarded
resets, the 1,052-byte internal canary (CRC32 `F45CB9A4`), and both boundary
snapshots. Each then timed out at global attempt 3,496 / mapped operation
2,395 / destination slot 200 / source offset 5,260 / destination offset
216,800 / phase 28 / address `0x3C06575C`. Each had 3,495 callbacks and RX/TX
EOFs against 3,496 starts, no descriptor errors, and no EXTMEM reject. The
copy-integrity result remains **INCONCLUSIVE**.

The timeout moved 15 operations and slots earlier than v4.7.0 and moved to a
different absolute address, while retaining phase 28. This cross-version
correlation makes a modulo-32 phase effect a useful next hypothesis, but it
does not isolate phase from source state, operation age, slot mapping, or other
coupled state. No GDMA/PSRAM cause is established. The two reset orders match.
Both candidate writes passed device identity checks and both app-only IQTEL2
restores passed `SAFEINFO radio=off`; no RF command was issued.

The first TX→RX attempt in `attempt01` recorded the same raw timeout, but the
host runner then raised `KeyError: expected_boundary_timeout_record` while
assembling its receipt. Its install and restore passed; it is retained as a
runner-error artifact and excluded from the validated pair. The corrected
runner's `attempt02` arms have no host errors and are validated by
[`compare_v480_destination_rotate3_base_shift36.py`](compare_v480_destination_rotate3_base_shift36.py).

Next preregister a +40-byte mapped-trial-1 base shift while preserving rotation,
source sequence, reset/canary order, stride, and epoch. At the v4.8 operation
and source age (2,395 / slot 200 / source 5,260 / destination offset 216,800),
the base shift predicts address `0x3C065760` / phase 0. A phase-28-following
alternative predicts operation 2,396 / slot 201 / source 6,312 / destination
offset 217,884 / address `0x3C065B9C` / phase 28. These are predictions only;
any timeout remains **INCONCLUSIVE** and must be recorded before revising the
hypotheses. Restore IQTEL2 and verify radio off after each arm.
### v4.9.0 mapped-trial-1 base shift +40 — both reset orders on S3-B

The radio-disabled v4.9.0 image is 232,224 bytes with SHA-256
52984A4AEAB9EAE7E06B3E2A797C5D1674C79FBC7A6F107510B30F6A179D1D80.
It pins IDF b774170ff46c393eeb5e495ea37936038d3f4f4f, the v3.6 selective-reset
patch, quad PSRAM at 40 MHz, and absent radio initialization. It preserves
post-canary rotation=3 and changes only the mapped-trial-1 base shift from +36
to +40 bytes.

The [hash-bound comparison](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.9-post-canary-rotate3-base-shift40-attempt04/destination-base-shift-comparison.json)
validates TX→RX and RX→TX on S3-B / COM27 and revalidates v4.8. Both arms
passed the 1,099-copy baseline, two guarded resets, the 1,052-byte internal
canary, and both boundary snapshots, then timed out at global attempt 3,513 /
operation 2,412 / slot 217 / source offset 23,144 / destination offset 235,228
/ address 0x3C069F5C / phase 28. Each had 3,512 callbacks and RX/TX EOFs
against 3,513 starts, with no descriptor errors or EXTMEM reject. Both results
and copy integrity remain **INCONCLUSIVE**.

The timeout moved 17 operations/slots later than v4.8 while retaining phase
28; the mapped address and source also changed, so the observation is not a
mechanism diagnosis. The initial host failures are captured in attempt01–03
launch-status.json files; each attempt restored S3-B to the radio-off
baseline. The accepted pair is validated by
[compare_v490_destination_rotate3_base_shift40.py](compare_v490_destination_rotate3_base_shift40.py).

### v4.10.0 mapped-trial-1 base shift +44 — same pre-reset timeout in both orders

The radio-disabled v4.10.0 image is 232,224 bytes with SHA-256
92FD5466702D46DFBCA28FEE32511569FD308050836A9D7BE01A4C862C1717C7.
It retains the v4.9 build/toolchain and rotation=3, changing only the
mapped-trial-1 destination base shift from +40 to +44 bytes.

The [hash-bound comparison](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.10-post-canary-rotate3-base-shift44-attempt05-RX-TX/destination-base-shift-comparison.json)
validates the corrected-wrapper TX→RX and RX→TX runs on S3-B / COM27. Each
passed the 1,099-copy baseline (CRC32 76505282), then timed out at global
attempt 1,751 / operation 650 / slot 650 / source offset 10,520 / destination
offset 704,600 / address 0x3C0DC8DC / phase 28. Each recorded 1,749 callbacks
and RX/TX EOFs against 1,750 start attempts, with no descriptor errors or
EXTMEM reject. The timeout preceded the first scheduled reset; neither reset
order was exercised, and there are no reset records, snapshots, or canaries.
The registered attempts 3,496 and 3,498 were not reached. Copy integrity and
causal attribution remain **INCONCLUSIVE**.

The initial host admission and receipt-validation failures are preserved in
attempt01–03 status files; the corrected physical repeats are attempt04–05.
All attempts restored app-only IQTEL2 and verified SAFEINFO radio=off.
No RF command was issued. The
[compare_v410_destination_rotate3_base_shift44.py](compare_v410_destination_rotate3_base_shift44.py)
validates both exact images, build receipts, raw UART timeout records,
candidate installs, and restores, then revalidates the v4.9 pair.

Next keep the observed operation/slot/source/destination state fixed and
advance only the base shift to +48. This predicts destination address
0x3C0DC8E0 / phase 0 at operation 650. If it times out there, phase 28 is
not necessary for the observed failure. If it passes, absolute address and
phase remain coupled; do not claim a mechanism from this pair.

### v4.11 mapped-trial-1 base shift +48 — same timeout signature in both reset orders

The 232,224-byte radio-disabled image has SHA-256
`BADEF614D34CB936538B1EB60E4DF897E143B2F468D3F25A2555EDA789D21827`.
The [paired comparison](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v411-retry2/dual-reset-order-RX-TX/destination-base-shift-comparison.json)
validates TX→RX and RX→TX on S3-B / COM27. Both common baselines passed
(1,099 copies, CRC32 `76505282`); both arms then timed out before any reset at
attempt 1,752 / operation 651 / slot 651 / source 11,572 / destination 705,684
/ address `0x3C0DCD1C` / phase 28. Each reported 1,750 callbacks and RX/TX
EOFs for 1,751 starts, zero descriptor errors and no EXTMEM reject. No reset,
snapshot, or canary ran. Copy integrity remains **INCONCLUSIVE**. Both arms
restored the qualified radio-off IQTEL2 baseline; no RF command was issued.

Relative to v4.10's +44-byte shift, the stop advanced exactly one operation
and remained at phase 28. This is a reproducible association, not a mechanism:
the operation, source payload and absolute address changed. The earlier host
and wrapper failures are retained in [retry1](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v411-retry1/dual-reset-order-TX-RX/launch-status.json)
and [attempt01](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v4.11.0-post-canary-rotate3-base-shift48-TX-RX/launch-status.json).

Next change only the mapped-trial-1 base shift from +48 to +52 bytes. If the
same phase tracks, preregister attempt 1,753 / operation 652 / slot 652 / source
12,624 / destination 706,768 / address `0x3C0DD15C` / phase 28. Any deviation
remains **INCONCLUSIVE**; radio initialization stays absent.

### v4.12 mapped-trial-1 base shift +52 — preregistered timeout in both reset orders

The [radio-off v4.12 image](artifacts/s3-psram-spool-copybench-4.12.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift52-control.bin)
is 232,224 bytes (SHA-256
`506C09F8CA604807E6F0A05BF4CDF8F74E1AF06A09A04EDCD3C60550C0C0D2DF`). Its
[build receipt](artifacts/copybench-build-receipt-4.12.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift52-control.json)
pins IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f`, quad PSRAM at 40 MHz,
and no radio initialization.

Both S3-B / COM27 reset-order configurations passed the common 1,099-copy
baseline (CRC32 `76505282`) and timed out before reset at attempt 1,753 /
operation 652 / slot 652 / source 12,624 / destination 706,768 / address
`0x3C0DD15C` / phase 28. The result matched the preregistered +52 signature.
Counts were 1,751 callbacks and RX/TX EOFs against 1,752 starts, with zero
descriptor errors and no EXTMEM reject. No reset, hardware snapshot, or canary
ran; mapped-copy integrity remains **INCONCLUSIVE** and reset order was not
exercised. Both app-only IQTEL2 restores verified radio off, and no RF command
was issued. The [comparison receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4120-destination-rotate3-base-shift52-retry2/dual-reset-order-RX-TX/destination-base-shift-comparison.json)
revalidates v4.11 and includes the initial host allowlist failure, its zero
trial/reset disposition, and verified restoration.

Across +44/+48/+52, each +4-byte base shift moved the timeout one operation
forward and phase stayed 28. This does not isolate address, operation, or
payload as the cause. The more useful next step is to increase only the base
shift from +52 to +84 bytes. This moves the absolute destination address by
32 bytes while preserving phase and, under the current mapping, the operation
and source offset. If operation 652 fails again, predict attempt 1,753 / slot
652 / source 12,624 / destination 706,768 / address `0x3C0DD17C` / phase 28.
Any different result remains **INCONCLUSIVE**.

## v4.14.0 mapped-trial-1 destination base shift +85 — both reset orders pass

The 232,336-byte v4.14.0 image has SHA-256
`7647C03239BB6447A08F004502C0E382DD1F57CB5573E5787B799C4D44570307`. Its
build receipt pins ESP-IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f`, quad
PSRAM at 40 MHz, and absent radio initialization.

The [hash-bound comparison](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.14.0-final-host-fix/dual-reset-order-RX-TX/destination-base-shift-comparison.json)
revalidates both S3-B / COM27 arms, their raw UART event streams, firmware and
build hashes, reset records, hardware snapshots, internal canaries, candidate
app writes and baseline restorations. Both orders passed the 1,099-copy
baseline (CRC32 `76505282`), applied both resets at mapped operation 655,
passed the 1,052-byte internal-memory canary (CRC32 `F45CB9A4`), and completed
all 5,920 mapped operations (CRC32 `1A4E76D8`) with 7,020 application
callbacks, zero data/guard errors, and matching RX/TX EOF counts. Both arms
restored the qualified IQTEL2 application and verified `SAFEINFO radio=off`.
No RF or radio operation was used.

The corrected v4.13.1 +84-byte pair stopped before reset at operation 652 / slot
652 / source offset 12,624 / destination offset 706,768 / address
`0x3C0DD17C` / phase 28 in both configured orders. At +85 the same logical
destination is one byte later (`0x3C0DD17D`, phase 29); both runs passed that
position and completed. The observed difference is associated with the
one-byte shift and revised image, not causal attribution. The comparison result
is **INCONCLUSIVE** for mechanism; the +85 pair's measured copy-integrity result
is **PASS**.

### v4.15.0 mapped-trial-1 base shift +86 — two-board replication PASS

The v4.15.0 image is 232,336 bytes with SHA-256
`0563267E9C7EF61BF17A3AEA3FC4DCA3CACA2A3DD1DAF5980388D448A262AE62`. Its
[build receipt](artifacts/copybench-build-receipt-4.15.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift86-control.json)
pins the patched ESP-IDF v3.6 worktree, ESP32-S3 target, quad PSRAM at 40 MHz,
and absent radio initialization.

The [S3-B pair](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v4.15.0-shift86/dual-reset-order-RX-TX/destination-base-shift-comparison.json)
completed on COM27; the same image then passed as a cross-board replication
on [S3-A](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v4.15.0-shift86-board-replication/dual-reset-order-RX-TX/destination-base-shift-comparison.json),
COM16. On both boards, RX→TX and TX→RX runs passed the 1,099-copy baseline
(CRC32 `76505282`), applied both resets at operation 655, passed the
internal-memory canary (CRC32 `F45CB9A4`), and completed the 5,920-operation
mapped epoch (CRC32 `1A4E76D8`, 7,020 callbacks). All data, guards, callback
counts, and boundary snapshots passed. Candidate app writes and IQTEL2 app-only
restores passed enrolled-device identity verification, and each restore ended
with radio-off SAFEINFO.

The +86 physical result is **PASS_BOTH_RESET_ORDERS on both enrolled boards**.
The causal comparison against the +84 timeout remains **INCONCLUSIVE**:
destination shift and firmware build change together across +84/+85/+86.
Cross-board replication supports the repeatability of +86 with this image, not
a general ESP32-S3 guarantee or a GDMA/PSRAM cause. The experiment used
internal synthetic copies only; no RF command was sent.

Next vary only the mapped-trial-1 destination base from +86 to +87 bytes. Keep
the shared image/build identity explicit, retain both reset orders and the
same baseline/canary/epoch, and restore each board to app-only IQTEL2 with
radio off.

### v4.16.0 mapped-trial-1 base shift +87 — four-arm, two-board pass

The v4.16.0 image SHA-256 is
`9F6738E7061DE200768504A220E2D748289DFBDBB79C0F83074041B026231D64`; its
[build receipt](artifacts/copybench-build-receipt-4.16.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift87-control.json)
pins ESP-IDF commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`, quad PSRAM at
40 MHz, and absent radio initialization.

The [aggregate verifier](compare_v4160_destination_rotate3_base_shift87.py)
validates the [four-arm receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.16.0-shift87-cross-board-pair-comparison.json)
against both boards' JSON reports, raw UART logs, image/build hashes, reset
records, canaries, and app-only restorations. S3-B / COM27 passed RX→TX and
TX→RX; S3-A / COM16 passed the same image in both orders. Each run passed the
1,099-copy baseline (CRC32 `76505282`), two guarded resets at operation 655,
the internal canary (CRC32 `F45CB9A4`), and the 5,920-operation mapped epoch
(CRC32 `1A4E76D8`, 7,020 callbacks). Copy integrity, guards, snapshots, and
GDMA diagnostics passed. Each run restored IQTEL2 and verified radio off. No
RF command was sent.

Physical execution is **PASS_BOTH_RESET_ORDERS_ON_BOTH_BOARDS**. Causal
attribution is **NOT_ESTABLISHED**: the +84/+85/+86/+87 arms used separate
firmware builds and allocation sizes. The next implementation is a single
runtime-selectable +84…+87 profile that fixes allocation size and varies only
the mapped-trial-1 offset. Keep radio initialization absent and run both reset
orders on both enrolled boards.

### v4.17 runtime-selected mapped destination offset — two-board matrix

The v4.17 firmware fixes the destination allocation reserve at +87 bytes and
accepts a runtime-selected mapped-trial-1 shift of +84, +85, +86, or +87. The
single radio-off image is 251,136 bytes with SHA-256
`236BB9E6FF05100D261371BD1B9FCA36E98D9F93E538DC7D2D2F4DE89D8AF134`; its
build receipt pins ESP-IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f` and
quad PSRAM at 40 MHz.

The [eight-arm validator](compare_v4170_runtime_destination_shift.py) creates
the [cross-board comparison receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.17-runtime-offset-cross-board-comparison.json)
and checks each report against raw UART, exact image/build hashes, offset
acknowledgment, reset/canary records, identity-bound app writes, and the
radio-off IQTEL2 restore.

On both S3-A / COM16 and S3-B / COM27, +84 passed the 1,099-copy baseline and
then reproduced the registered timeout at attempt 1,753 / operation 652 /
destination address `0x3C0DD17C` / phase 28. It stopped before the reset
boundary, so mapped-copy integrity is **INCONCLUSIVE**. At +85, both boards
completed the baseline and 5,920-operation mapped epoch in both reset orders,
including both ordered resets and the internal canary. S3-B also completed +86
and +87 in TX-RX order. Every run restored the enrolled IQTEL2 image and
verified radio off; no RF command was sent.

This fixed-image experiment associates the selected offset with the completion
boundary more directly than the earlier static-image tests, but +84/+85 changes
absolute address and address phase together. The +86 and +87 observations are
single-arm results. The next profile will hold each phase constant while
moving the address by 32 bytes (+84/+116 and +85/+117), using one fixed +117
byte allocation and reporting the effective mapped destination address.

### v4.18 equal-phase address discriminator — both boards and reset orders

The single v4.18 image fixes destination allocation at 1,191,345 bytes (+117
bytes of offset slack) and accepts runtime shifts +84, +85, +116, and +117.
This pairs +84 with +116 and +85 with +117: each pair keeps its operation-652
destination phase fixed while moving the absolute address by 32 bytes. The
image SHA-256 is
`B654D668869834DBA943E56B42815F7F196ED7FAB6D7C8E0355A08124195DC4C`.

The 16-arm matrix covered S3-A / COM16 and S3-B / COM27 in both RX→TX and
TX→RX orders. In every group, +84 and +116 reproduced the validated timeout
at attempt 1,753 / operation 652 / phase 28, at addresses `0x3C0DD17C` and
`0x3C0DD19C`. Both passed only the baseline; mapped integrity is
**INCONCLUSIVE**. +85 and +117 passed both resets, canary and the entire
5,920-operation mapped epoch at phase 29, at addresses `0x3C0DD17D` and
`0x3C0DD19D`. All 16 arms restored IQTEL2 radio-off. No RF command was sent.

All eight timeout diagnostic snapshots matched: RX/TX each recorded 1,751 EOFs
and 1,752 starts; descriptor errors and EXTMEM_REJECT were zero; RX was
unparked while TX was parked. This supports a modulo-32 association across the
two tested boards and orders, without identifying the mechanism.

The result supports an address-modulo-32 association within this matrix; it
does not establish the underlying hardware cause. The
[comparison report](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.18-runtime-phase-address-discriminator.json)
is reproduced and checked by
[`compare_v418_phase_address_discriminator.py`](compare_v418_phase_address_discriminator.py).

### v4.19 runtime destination phase sweep — S3-B / RX→TX

The v4.19 image holds allocation at 1,191,345 bytes (+117 shift reserve) and
allows the mapped-trial-1 destination shift to vary from +84 through +117. Its
251,216-byte image SHA-256 is
`28B6AD6EE11F918EAD1D0D80D4403CD8F4D3826FD26997D7C7F3920D76F9D787`; the
build receipt pins ESP-IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f` and
confirms radio initialization is absent.

Run the full physical phase sweep on an enrolled board with:

```powershell
.\run_v419_phase_sweep.ps1 -BoardId S3-B -DualResetOrder RX-TX
```

The runner validates each identity-bound candidate flash, +117-byte reserve,
runtime offset, benchmark receipt, and successful IQTEL2 radio-off restore. It
stops on a missing or inconsistent receipt and preserves each arm's UART
stream and arm log. Aggregate split or resumed runs with
[`compare_v419_phase_sweep.py`](compare_v419_phase_sweep.py); the validated
[summary table](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v419-runtime-phase-sweep-summary.md)
and [JSON receipt](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v419-runtime-phase-sweep-summary.json)
combine the three physical run manifests.

The 34 accepted offsets cover all 32 effective base phases plus the equal-
phase +116/+117 controls. S3-B RX→TX produced 25 PASS and 9 INCONCLUSIVE
timeouts; every arm restored radio-off. All nine timeouts ended at destination
phase 28, at global attempts 1,751–1,755 before/during the first checkpoint or
3,496–3,513 after the second checkpoint. The other phases completed the
5,920-copy mapped epoch. This is an association scoped to the instrumented
copy/reset schedule. The later two-board audit shows why the original
interpretation needs qualification: the unshifted baseline reaches phase 28
137 times, and each mapped timeout follows 81–302 earlier phase-28 starts,
but the mapped PASS epochs never visit phase 28. Under this 1,084-byte stride,
phase-28 visitation is confounded with four-byte alignment of the mapped base.

The +92 receipt has a summary/event mismatch: summary counts report two reset
API calls and a canary pass, while raw event arrays are empty. It remains
INCONCLUSIVE. The first v4.19 protocol probe also remains preserved as a
no-trial failure because `DSTSHIFT` was advertised but its firmware dispatch
branch was nested under the older v4.17 macro; that branch was corrected before
the measured sweep. Its baseline restore passed.

The selected reverse-order run is complete for +84/+85, +88/+89, +92/+93,
+96/+97, +100/+101, +104/+105, +108/+109, +112/+113, and +116/+117. The
[paired comparison](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v419-reset-order-paired-comparison.md)
confirms nine PASS/PASS pairs and nine INCONCLUSIVE/INCONCLUSIVE pairs. All
paired timeouts agree in global attempt, address, and phase 28. Only +84 and
+116 meet the registered signature in both orders; the others remain
unexpected INCONCLUSIVE, with the RX→TX +92 raw reset/canary mismatch
preserved. All 18 TX→RX arms restored the radio-off baseline. No RF command
was sent.

The full 84…117 S3-A / COM16 RX→TX sweep and selected TX→RX replication were
completed with the same image and reserve. Their exact per-shift comparison
and the current stride/alignment interpretation follow.

That replication and the selected reset-order matrix are complete. The
[two-board comparison](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v419-two-board-comparison.md)
matches all 34 RX→TX offsets across S3-A and S3-B. The
[S3-A paired reset-order comparison](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v419-S3-A-reset-order-paired-comparison.md)
and [four-way selected comparison](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v419-selected-four-way-comparison.md)
show matching selected outcomes across both boards and both orders (72 arms,
all restores radio off); only +84 and +116 validate the registered timeout
signature in all four arms. The +92 raw-event/summary discrepancy remains
INCONCLUSIVE.

The
[stride/alignment audit](../../evidence/physical/auxiliary/s3-psram-copybench-20261202-v419-stride-alignment-analysis.md)
is generated by
[`analyze_v419_stride_alignment.py`](analyze_v419_stride_alignment.py). It
confirms the mapped PASS arms do not visit phase 28, while the unshifted
baseline visits it 137 times and the mapped timeout arms complete 81–302
earlier phase-28 operations. This establishes that one earlier access at that
phase is not sufficient, but the v4.19 mapped result cannot separate phase
visitation from base modulo-4 alignment.

Next implement a radio-off v4.20 image with fixed allocation and runtime
stride, mapped base shift, and pre-boundary slot-rotation controls; preserve
the trial-0 baseline and post-boundary rotation-3 mapping. Size the shared
allocation for stride 1,085 plus the shift reserve; that raises the logical
span by 1,098 bytes, so verify the trailing guard at the selected logical
endpoint. Include 1,084-byte v4.19-equivalent anchors and a 1,085-byte stride
matrix: phase-28 targets at
operation 652 for base phases 12 and 15, and phase-31 controls that put the
phase-28 target at operation 653. Validate all slot/address math offline
before building using the
[generated schedule plan](../../evidence/offline/s3-psram-copybench-20261203-v420-stride-rotation-plan.md)
from [`plan_v420_stride_rotation_matrix.py`](plan_v420_stride_rotation_matrix.py),
then begin with one-board physical arms and the existing
identity-bound flash/restore gates. No RF operations are part of this
PSRAM-copy experiment.

### v4.20 physical matrix result

Reproduce the validated six-cell result with:

```powershell
python specimens/s3-psram-probe/summarize_v420_stride_rotation.py
```

The [matrix summary](../../evidence/physical/auxiliary/s3-psram-copybench-v420-stride-rotation/v420-matrix-summary.md)
was generated from all six UART/benchmark, candidate-flash, and baseline-
restore receipts. One radio-off image (252,032 bytes,
`75E8FF2A08A6A36FEFCE6C2FBD98F7A002868757C007B22910A07526DD40E6FE`) ran on
S3-B / COM27 with fixed 1,192,443-byte destination allocation. Every candidate
flash and app-only IQTEL2 radio-off restore passed.

The +84/1084/0 anchor is **INCONCLUSIVE**: mapped DMA timed out at operation
652, phase 28, before the mapped epoch completed. The +87/1084/0 anchor and
all four 1085-byte stride/rotation cells passed all 5,920 mapped operations,
CRC `1A4E76D8`, guard checks, and internal-canary checks. Overall: 5 PASS,
1 INCONCLUSIVE, 0 FAIL. Phase 28 also passed at operations 652 and 653 in the
1085-byte cells, so phase 28 alone is insufficient to explain the timeout.
Stride, slot rotation, and address sequence are confounded; the one-run-per-
cell result is not causal evidence. Instrumentation may perturb timing. Next,
repeat the timeout anchor interleaved with a passing control, then vary one
factor at a time. No radio/RF operation was performed.

### v4.20 interleaved repeatability

Four additional S3-B / COM27 arms used the same radio-off v4.20 image in ABBA
order: +84/1084/0, +87/1084/0, +87/1084/0, +84/1084/0. Both +84 anchors
timed out at operation 652 / phase 28 / `0x3C0DD17C` after trial 0 passed;
both are **INCONCLUSIVE** for mapped-copy integrity. Both +87 controls passed
5,920 mapped operations, CRC, guards, and canary. All candidate app installs
and IQTEL2 radio-off restores passed.

The [validated repeatability summary](../../evidence/physical/auxiliary/s3-psram-copybench-v420-repeatability-20261203/v420-repeatability-summary.md)
links each benchmark, flash, and restore receipt. Regenerate it with:

```powershell
python specimens/s3-psram-probe/summarize_v420_repeatability.py
```

Same-tuple outcomes matched across the two repetitions. The contrast remains
noncausal because the two anchor tuples have different base shifts/phases.
Next, use a radio-off candidate with shift and 1,084-byte stride fixed and
vary only pre-boundary rotation by eight. This changes the pre-boundary
address/slot sequence by 8,672 bytes while retaining the modulo-32 phase
history; preserve post-boundary rotation 3. No RF operations were used.
The [offline v4.21 schedule](../../evidence/offline/s3-psram-copybench-20261203-v421-phase-preserving-rotation-plan.md)
is generated by
[`plan_v421_phase_preserving_rotation.py`](plan_v421_phase_preserving_rotation.py);
its four-cell phase-history and operation-window validation passes. The radio-
off v4.21 profile was built from IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f`
and run on S3-B with app-only restoration after every arm. The
[receipt-validated physical summary](../../evidence/physical/auxiliary/s3-psram-copybench-v421-phase-preserving-rotation/attempt02/v421-phase-preserving-rotation-summary.md)
is regenerated by
[`summarize_v421_phase_preserving_rotation.py`](summarize_v421_phase_preserving_rotation.py).
It verifies the four runtime tuples and their UART, firmware, build, install,
and restoration identities. The +84 cells at rotations 0 and 8 both timed out
at operation 652, phase 28; the +87 cells both passed 5,920 mapped operations
with CRC `1A4E76D8`. In each fixed-shift pair, rotation moved the operation-652
address by 8,672 bytes while preserving phase history, without changing the
observed disposition. This rejects slot rotation alone as a sufficient change
to the outcome, but does not prove the base phase is causal. All four installs
and IQTEL2 baseline restores verified radio-off status; no RF operation was
used. Both +84 timeout arms stopped before the first scheduled boundary reset
and therefore executed no reset; the two +87 passing arms executed and
verified the RX-then-TX resets and internal canary. The timeout cases remain
INCONCLUSIVE for mapped-copy integrity.

### v4.22 transaction-geometry capture

The [v3.7 IDF instrumentation manifest](patches/gdma-transaction-geometry-v3.7-manifest.json)
and [research journal](../../research/S3-PSRAM-GDMA-TRANSACTION-GEOMETRY.md)
document the S3-B / COM27 radio-off pair. The verified image is 252,848 bytes
with SHA-256
A0F1D818444579A716FD4EF2CB5A63494C29DBF211FA782A542C34F61FECE9F0; the build
script checks that the geometry macro reached copy_benchmark.c before it
writes the receipt.

At attempt 1,752, +84/1084/0 captured an RX split of 4/1,024/24 bytes then
timed out at operation 652; integrity remains **INCONCLUSIVE**. +87/1084/0
captured 1/1,024/27 bytes and passed the complete 5,920-operation mapped
epoch. Both used four RX link items and reported zero RX/TX mount errors.
Each candidate was restored to IQTEL2 with radio off. Geometry length alone
is not a root-cause result.

The same image and +84/+87 tuple pair were subsequently run on S3-A / COM16.
The +84 arm again recorded the 4/1,024/24-byte split and timed out at mapped
operation 652 (**INCONCLUSIVE**); +87 again recorded 1/1,024/27 bytes and
passed 5,920 mapped operations with CRC `1A4E76D8`. All candidate installs
and IQTEL2 restores passed, with radio off verified after each arm. See the
[S3-A +84 receipts](../../evidence/physical/auxiliary/s3-psram-copybench-v422-transaction-geometry-v3.7/attempt04/v4.21.0-S3-A-shift84-stride1084-pre0-RX-TX/)
and [S3-A +87 receipts](../../evidence/physical/auxiliary/s3-psram-copybench-v422-transaction-geometry-v3.7/attempt04/v4.21.0-S3-A-shift87-stride1084-pre0-RX-TX/).
The same paired outcome and geometry now replicate across both S3 specimens,
without isolating destination address, phase, or split shape as the cause.

The same-image follow-up then compared +84/1085/4 (PASS) with +84/1084/0
(operation-652 timeout) on S3-B / COM27. At global attempt 1,752 both recorded
the same phase-28 transaction geometry, including the 4/1,024/24-byte RX
split, source/stash, node and link counts, and mount results. The passing cell
completed all 5,920 mapped operations with CRC `1A4E76D8`; timeout integrity
remains **INCONCLUSIVE**. The exact timeout snapshot and geometry match the
retained v4.21 +84 record. Same split in PASS and timeout shows split shape
alone is insufficient, without identifying a cause. See the
[comparison report](../../evidence/offline/s3-psram-copybench-20261203-v4201-transaction-geometry-comparison.md)
and the [v4.20.1 image](artifacts/s3-psram-spool-copybench-4.20.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-1084-1085-transaction-geometry-v3.7-control.bin).

The pinned source trace now covers application destination mapping,
`mcp_gdma_memcpy()`, RX split/cache preparation, link mounting, RX-then-TX
start, RX EOF merge, and callback publication; see the
[transaction-geometry journal](../../research/S3-PSRAM-GDMA-TRANSACTION-GEOMETRY.md).
The same-image physical pair has identical measured operation-652 geometry,
while acknowledged mapping projects operation-651 at `0x3C0DCD40` with
0/1,024/28-byte split in the timeout cell and `0x3C0DE0BF` with 1/1,024/27-byte
split in the PASS cell. The operation-651 rows are source-derived, not direct
physical captures. The [offline crossover plan](../../evidence/offline/s3-psram-copybench-20261203-v4201-op651-alignment-crossover-plan.md)
shifts only that predecessor by one byte while retaining each cell's measured
operation-652 target. Since predecessor address, split, and inter-write gap
change together, an outcome would not identify a specific cache or hardware
mechanism.

Before another physical arm, implement the plan's distinct fail-closed,
radio-off firmware/host support and verified-prefix reporting. Admit only the
preregistered parameters, require exact host/device acknowledgments for both
addresses and resulting geometry before DMA, and restore the IQTEL2 app-only
baseline with SAFEINFO radio-off verification after each arm. A timeout at
operation 652 remains **INCONCLUSIVE** for copy integrity; a completed prefix
is not a full-epoch PASS.

The [v4.20/v4.21 timeout snapshot comparison](../../evidence/physical/auxiliary/s3-psram-copybench-v421-phase-preserving-rotation/attempt02/v420-v421-timeout-snapshot-comparison.md)
validates five operation-652 timeout records with identical GDMA snapshots.
The [cache-split geometry comparison](../../evidence/physical/auxiliary/s3-psram-copybench-v421-phase-preserving-rotation/attempt02/v420-v421-rx-cache-split-geometry.md)
derives the head/body/tail lengths from the pinned IDF helper. It shows that
the same phase-28 4/1,024/24-byte split occurs in both PASS and INCONCLUSIVE
cells, so that geometry alone does not explain the result. Further work should
record software-owned buffer and link-list metadata without adding register
reads to the transfer path.

### v4.23 operation-651 prefix crossover

The v4.23 radio-off candidate fixed the earlier pre-DMA stdio/ACK protocol
failures and ran four bounded cells on S3-B / COM27. Both shift-84,
stride-1084, pre-rotation-0 arms timed out on operation 652 and remain
INCONCLUSIVE for the unfinished copy. Both shift-84, stride-1085,
pre-rotation-4 arms passed the CRC-checked 653-operation prefix through
operation index 652. Candidate app installs and IQTEL2 restores passed in all
four cells, with SAFEINFO confirming radio off.

Within each mapping tuple, changing only the operation-651 bias changed its
predecessor address/split/gap but did not change disposition. The measured
operation-652 transaction retained phase 28 and the 4/1,024/24-byte RX split
in all cells; the absolute destination moved by 4,992 bytes between tuples.
Stride, pre-rotation, absolute target, and the earlier destination sequence
remain confounded. This does not establish a cause or a full-epoch result.

The [focused journal](../../research/S3-PSRAM-OP651-PREFIX-CROSSOVER.md),
[receipt-validated summary](../../evidence/physical/auxiliary/s3-psram-copybench-20261203-v423-op651-prefix-crossover-comparison.md),
and its generator document the protocol debugging, original host-classifier
defect and corrected repeat, all four physical cells, and safe restoration.
The next planned test crosses stride 1,084/1,085 with pre-rotation 0/4 at a
fixed absolute operation-652 destination and phase. See the
[v4.24 offline plan](../../evidence/offline/s3-psram-copybench-20261203-v424-op652-fixed-target-plan.md).

**v4.24 physical result:** the four-cell fixed-target crossover completed on
S3-B / COM27 at `0x3C0DE4FC`, phase 28, RX split 4/1024/24. Both stride-1085
arms passed the CRC-checked 653-operation prefix for rotations 0 and 4; both
stride-1084 arms timed out at operation 652 and remain **INCONCLUSIVE** for
copy integrity. All candidate installs, IQTEL2 restores, and radio-off checks
passed. The initial allocation-size mismatch was rejected before mapped DMA
and restored. See the [receipt-validated comparison](../../evidence/physical/auxiliary/s3-psram-copybench-20261203-v424-op652-fixed-target-comparison.md),
[generator](summarize_v424_op652_fixed_target.py), and
[focused journal](../../research/S3-PSRAM-OP651-PREFIX-CROSSOVER.md). The
comparison validates receipt identity and preserves prefix, timeout, and
pre-DMA-rejection dispositions separately.

The next offline discriminator is the
[v4.25 matched-predecessor plan](../../evidence/offline/s3-psram-copybench-20261203-v425-op651-matched-predecessor-plan.md).
It holds the effective operation-651 address/split/gap and operation-652
target/geometry constant while changing stride/rotation history. The C
allocation remains 1,197,432 bytes against a calculated 1,197,402-byte need;
the live setup must still verify capacity and both target addresses before DMA.

**v4.25 physical result:** the four-cell matched-predecessor comparison ran on
S3-B / COM27. All cells held operation 651 at `0x3C0DE0C0` (RX split
0/1024/28), operation 652 at `0x3C0DE4FC` (RX split 4/1024/24), and their
intervening gap at 32 bytes. Both stride-1084 cells timed out at operation 652
and remain **INCONCLUSIVE** for copy integrity; both stride-1085 cells passed
the CRC-checked 653-operation prefix. The outcome repeated at pre-rotations 0
and 4. All candidate installs, IQTEL2 restores, and radio-off checks passed.
The first S3-B v4.25 launch was rejected by a host validation defect before
host GO or mapped DMA, then restored safely. The same four-cell matrix has now
been repeated on S3-A / COM16 with the same dispositions; the enrolled
radio-off baseline was checked read-only before flashing. See the [S3-B
receipt-validated
comparison](../../evidence/physical/auxiliary/s3-psram-copybench-20261203-v425-op651-matched-predecessor-comparison.md),
[S3-A comparison](../../evidence/physical/auxiliary/s3-psram-copybench-20261203-v425-op651-matched-predecessor-comparison-S3-A.md),
[pair comparison](../../evidence/physical/auxiliary/s3-psram-copybench-20261203-v425-s3-pair-replication.md),
[validator](summarize_v425_op651_matched_predecessor.py), and [focused
journal](../../research/S3-PSRAM-OP651-PREFIX-CROSSOVER.md). The immediate
two-write destination geometry is now controlled; earlier destination history
still covaries with stride, so the mechanism remains unknown. Holding op651
fixed also makes the rotation-specific base shift cancel: each stride's two
rotation settings are the same operation-index address history, not independent
history replicates.

**v4.26 local-history crossover:** grouped and alternating orders of eight
1,084-byte and eight 1,085-byte increments were tested on both S3 boards. Both
orders passed the CRC-checked prefix through operation 652 on each board with
the same final operation-651/652 addresses, RX splits, and 32-byte gap. Every
mapped CRC was `76C6B656`, all reported data/guard/GDMA error counts were zero,
and each candidate was followed by a verified radio-off IQTEL2 restore. The
14/19 μs grouped-versus-alternating timing deltas are single-run descriptive
values. See the [pair comparison](../../evidence/physical/auxiliary/s3-psram-copybench-20261203-v426-op651-local-history-order-comparison.md),
[summary generator](summarize_v426_local_history_order.py), and [plan](../../evidence/offline/s3-psram-copybench-20261203-v426-local-history-order-plan.md).
The tested [firmware artifact](artifacts/s3-psram-spool-copybench-4.26.0-op651-local-history-order-crossover-v3.7-control.bin)
has SHA-256 `3BB157852B1F684C10F6B888BC9E4E989392F9AB94D399ACBE40A0268A25AD95`;
its [build receipt](artifacts/copybench-build-receipt-4.26.0-op651-local-history-order-crossover-v3.7-control.json)
records the ESP-IDF v5.5.5 GDMA v3.7 worktree and radio-absent build.

The guarded cell runner is
[run_op651_fixed_target_crossover.ps1](run_op651_fixed_target_crossover.ps1).
Use `-PlanOnly` first, then provide a fresh repository-relative
`-EvidenceRoot` for each physical rerun; the runner verifies the enrolled board,
checks radio-off IQTEL2 before app-only flashing, and restores IQTEL2 after each
cell.

**v4.27 history-window relocation:** the grouped eight 1,085-byte pitch
increments were moved from steps 620–635 to steps 100–115. Both schedules
passed the CRC-checked prefix through operation 652 on S3-A / COM16 and S3-B /
COM27 with identical operation-651/652 addresses, RX splits, and 32-byte gap.
All four mapped CRCs were `76C6B656`; data, canary, RX-start, and descriptor
error counts were zero, and every cell restored the radio-off IQTEL2 baseline.
See the [comparison report](../../evidence/physical/auxiliary/s3-psram-copybench-20261203-v427-op651-history-window-relocation-comparison.md),
[summary generator](summarize_v427_history_window_relocation.py), and
[offline plan](../../evidence/offline/s3-psram-copybench-20261203-v427-history-window-relocation-plan.md).
The late-minus-early elapsed-time differences of -265/-270 μs are
single-run, fixed-order observations only.

The exact [v4.27 firmware image](artifacts/s3-psram-spool-copybench-4.27.0-op651-history-window-relocation-v3.7-control.bin)
has SHA-256 `B4498E9727FC60DE9DE8BA63A7B35FE9699F80BB76826FFB62230363E08BC3F7`;
the [build receipt](artifacts/copybench-build-receipt-4.27.0-op651-history-window-relocation-v3.7-control.json)
records ESP-IDF v5.5.5 with the GDMA v3.7 instrumentation worktree.

Two S3-B failures are retained in the comparison: the first exposed a
post-flash capability-verifier bug after the app write verified; the second
expired the device's five-second host-ack window before DMA. Both attempts
restored the IQTEL2 baseline. The v4.27 runner now sends a setup-derived exact
layout command; firmware independently compares it with its live addresses
before DMA, and the host still validates the layout record before accepting
results.

The early and late placements both pass, so the location of the temporary
phase offset within those two tested windows did not change the bounded-prefix
disposition. The next planned discriminator moves the 16-step window to steps
0–15 while retaining the same eight wider pitches and fixed endpoints; the
[v4.27 plan](../../evidence/offline/s3-psram-copybench-20261203-v427-history-window-relocation-plan.md)
and [receipt-validated result](../../evidence/physical/auxiliary/s3-psram-copybench-20261203-v427-op651-history-window-relocation-comparison.md)
provide the reproducible starting point.

**v4.28 head pitch window:** the eight 1,085-byte increments were moved to
steps 0–15 with the v4.27 +5,068-byte base shift and operation-651/652 targets
held fixed. Two runs per board passed the deterministic baseline, then
timed out at operation 652 at `0x3C0DE4FC` / phase 28. The timeout signature
was identical across all four runs; the candidate flash and radio-off IQTEL2
restore passed every time. No mapped CRC or canary result exists, so the
disposition is **INCONCLUSIVE** for copy integrity. The
[four-run comparison](../../evidence/physical/auxiliary/s3-psram-copybench-20261203-v428-op651-head-pitch-window-comparison.md)
contains the raw receipt links and strict validator; the
[summary generator](summarize_v428_head_pitch_window.py) and
[offline plan](../../evidence/offline/s3-psram-copybench-20261203-v428-head-pitch-window-plan.md)
reproduce the checks and address oracle. The
[radio-off image](artifacts/s3-psram-spool-copybench-4.28.0-op651-head-pitch-window-v3.7-control.bin)
SHA-256 is `8E1500B09B9DEE6ADED95732B8F06CAED746571C96FDD5E983BA35E4D42793CB`.

The outcome contrasts with v4.27 early and late schedules, which passed on
both boards. Head differs from those address histories at operations 9–115
and 9–635, respectively. Since the image changed between v4.27 and v4.28, this
does not establish a causal schedule effect. The v4.28 run JSON also carries
the original host metadata bug that marked head as a relocation control; the
runner now distinguishes the head-window flag and the original evidence is
preserved. The next useful comparison is one common firmware image with
head/early/late selected at runtime, counterbalanced repeats, and the existing
pre-DMA target checks and radio-off restore procedure.

**v4.29 same-image runtime history comparison:** the candidate image exposes
head, early, and late histories through OP651HISTORY at runtime. Two cells per
mode ran on each board in the preregistered counterbalanced order. All twelve
baselines passed CRC 76505282; all candidate flashes and radio-off IQTEL2
restores passed. Early and late each passed four of four bounded prefixes
through operation 652 with CRC 76C6B656 and intact canaries. Head timed out at
operation 652 in all four cells after 1,751 callbacks; its copy-integrity
disposition is INCONCLUSIVE because no mapped trial record was produced. All
four head runs then showed the fail-safe software restart, radio-off SAFEINFO
after restart, and successful baseline restoration. The
[twelve-cell report](../../evidence/physical/auxiliary/s3-psram-copybench-20261203-v429-runtime-history-window-comparison.md)
and [strict summarizer](summarize_v429_runtime_history_window.py) retain and
validate every raw receipt. The [offline plan](../../evidence/offline/s3-psram-copybench-20261203-v429-runtime-history-window-plan.md)
records the shared targets and counterbalanced schedule. Image SHA-256:
F3ABD7102EB3262D77D9CA9CE716D89B76B9D4DEE8ED050B3C1F7102498EAD09.

The [terminal GDMA/UART analysis](../../evidence/physical/auxiliary/s3-psram-copybench-20261203-v429-runtime-history-trace-analysis.md)
shows head remaining in MCP_FSM_RUN with an active transaction, while
early/late snapshots ended in MCP_FSM_IDLE. Head raw RX pending status was
0x21 with no descriptor errors. The completed snapshots' mount-result value
259 means ESP_ERR_INVALID_STATE because no transaction remained; the head
value 0 is the still-active transaction's successful mount result. These
freeze-frames describe state but do not identify a cause.

The v4.30 follow-up ran the same-image head/early/late comparison twice on
each board with an immediate pre-start GDMA register snapshot at attempt 1752.
All twelve candidates and radio-off IQTEL2 restores verified. Early/late
passed all eight bounded prefixes; the four head cells timed out and remain
INCONCLUSIVE for mapped-copy integrity. The pre-start register snapshot was
identical across both boards and all three history modes: the same FSM state,
RX/TX interrupt status, FIFO state, descriptor pointers, parked flags, and
successful transaction mounts. This finds no history-linked difference
before the operation starts; it does not identify why head-mode completion
later times out.

The [receipt-validated comparison](../../evidence/physical/auxiliary/s3-psram-copybench-20261203-v430-runtime-history-prestart-1752-comparison.md),
[strict summarizer](summarize_v430_runtime_history_prestart_1752.py),
[offline preregistration](../../evidence/offline/s3-psram-copybench-20261203-v430-runtime-history-prestart-1752-plan.md),
[firmware image](artifacts/s3-psram-spool-copybench-4.30.0-op651-runtime-history-window-prestart-1752-capture-v3.8-control.bin)
(SHA-256 5F2D7F0DAB0785B0C24A1D181A87501394174618103C9618F1A5FED13D64CF5E),
and [build receipt](artifacts/copybench-build-receipt-4.30.0-op651-runtime-history-window-prestart-1752-capture-v3.8-control.json)
provide the reproducible record. The run executes memory-copy diagnostics only;
radio initialization is absent. The next bounded step captures the register
state immediately after the same operation's RX and TX start calls return.

## v4.31 — post-start attempt-1752 FIFO state association

The v4.31 radio-off image retains the v4.30 pre-start snapshot and adds the
same register set immediately after both `gdma_start()` calls return for
attempt 1752. Across the twelve counterbalanced cells, early and late each
passed all four bounded prefixes through operation 652; all four head cells
timed out and remain INCONCLUSIVE for mapped-copy integrity. All candidate
checks, radio-off preflights, and IQTEL2 restores passed.

The pre-start register set remained identical. Post-start, both start calls
returned zero and all sampled fields matched except RX `INFIFO_STATUS`: head
history read as 20 L1 FIFO bytes, full=0; early/late read as 24 bytes, full=1.
The field decode follows the ESP32-S3 GDMA definitions in pinned ESP-IDF
v5.5.5 `gdma_reg.h`. This is a repeatable mode association after submission,
not evidence that FIFO occupancy caused the later timeout.

See the [retry2 physical comparison](../../evidence/physical/auxiliary/s3-psram-copybench-20261203-v431-runtime-history-poststart-1752-retry2-comparison.md),
[strict summarizer](summarize_v431_runtime_history_poststart_1752.py),
[offline preregistration](../../evidence/offline/s3-psram-copybench-20261203-v431-runtime-history-poststart-1752-plan.md),
[firmware image](artifacts/s3-psram-spool-copybench-4.31.0-op651-runtime-history-window-poststart-1752-capture-v3.9-control.bin)
(SHA-256 `ED33BC50DC66F8E3266DFB8F0B92A186C32051B0FEBDF37227DA7E4894310490`),
and [build receipt](artifacts/copybench-build-receipt-4.31.0-op651-runtime-history-window-poststart-1752-capture-v3.9-control.json).

The first CLI preflight attempt is preserved as `PREFLIGHT_BLOCKED_NO_WRITE`;
the helper did not yet list v4.31 as a valid capability choice. It stopped
before serial or device access. The corrected retry added that choice and a
regression test. Next, take a single read-only RX FIFO-status sample after the
RX start call and before the TX start call, retaining the existing after-both
snapshot and radio-off restoration protocol.

## v4.32 attempt-1752 pre-TX RX FIFO sample — 2026-12-03

The [v4.32 radio-off image](artifacts/s3-psram-spool-copybench-4.32.0-op651-runtime-history-window-pretx-rx-fifo-1752-capture-v3.10-control.bin) has SHA-256 `9CB82C6344097D27E6F4F75253713479F7D0851ADB8F429BC11115B504555189`; its [build receipt](artifacts/copybench-build-receipt-4.32.0-op651-runtime-history-window-pretx-rx-fifo-1752-capture-v3.10-control.json) pins ESP-IDF v5.5.5 base `b774170ff46c393eeb5e495ea37936038d3f4f4f`, the v3.10 patch, quad PSRAM at 40 MHz, and absent radio initialization.

The image retains the v4.30 pre-start and v4.31 after-both-start snapshots and adds one RX `INFIFO_STATUS` read immediately after RX `gdma_start()` returns and before TX start. Across twelve counterbalanced cells on S3-A/COM16 and S3-B/COM27, all candidate identity checks, radio-off preflights, and IQTEL2 restores passed. Early/late passed 8/8 bounded prefixes with CRC `76C6B656`; all four head cells timed out at operation 652 without a mapped CRC/canary result and remain INCONCLUSIVE.

The pre-start and pre-TX states matched in all cells: RX L1 FIFO 0 bytes, full=0, empty=1; RX start result 0. After both starts, head history consistently measured 20 bytes/not-full, while early/late measured 24 bytes/full. The observed history association therefore appears after the pre-TX measurement, within the TX-start interval. This does not prove that TX start caused the state difference; asynchronous time elapses and the added MMIO read may perturb timing.

The [receipt-validated comparison](../../evidence/physical/auxiliary/s3-psram-copybench-20261203-v432-runtime-history-pretx-rx-fifo-1752-retry1-comparison.md), [strict summarizer](summarize_v432_pretx_rx_fifo_1752.py), and [offline plan](../../evidence/offline/s3-psram-copybench-20261203-v432-pretx-rx-fifo-1752-plan.md) preserve the twelve run/UART/flash/restore sets. The first helper attempt is retained as `PREFLIGHT_BLOCKED_NO_WRITE`; its CLI rejected v4.32 before serial or device access. The corrected helper choice has a regression test. The inside-TX-start measurement was completed in v4.33.

## v4.33 attempt-1752 TX-start RX FIFO sample — 2026-12-03

The [v4.33 radio-off image](artifacts/s3-psram-spool-copybench-4.33.0-op651-runtime-history-window-tx-start-rx-fifo-1752-capture-v3.11-control.bin) has SHA-256 `1CAF410F6F2E6B09E598C147F39F0EB882F6833EB28CC82A23AE02A3E9A6CF24`; its [build receipt](artifacts/copybench-build-receipt-4.33.0-op651-runtime-history-window-tx-start-rx-fifo-1752-capture-v3.11-control.json) pins the ESP-IDF v5.5.5 base `b774170ff46c393eeb5e495ea37936038d3f4f4f`, v3.11 patch, quad PSRAM at 40 MHz, and absent radio initialization.

The image retains the pre-start, pre-TX, and after-both observations and adds one RX `INFIFO_STATUS` read after the TX start request, inside the TX channel critical section. Across twelve counterbalanced cells on S3-A/COM16 and S3-B/COM27, all candidate checks, radio-off preflights, and IQTEL2 restores passed. Early/late passed 8/8 bounded prefixes with CRC `76C6B656`; all four head cases timed out at operation 652 without mapped CRC/canary results and remain INCONCLUSIVE for mapped-copy integrity.

All pre-start and pre-TX samples were RX FIFO 0 bytes, empty. The inside-TX-start read was 24 bytes/full in every cell. At the after-both sample, head was 20 bytes/not-full in all four cells and early/late 24 bytes/full in all eight. The observed split therefore first appears after the inside-TX sample and before the later sample. Asynchronous hardware progress and the extra MMIO read prevent a causal interpretation.

The [comparison report](../../evidence/physical/auxiliary/s3-psram-copybench-20261203-v433-runtime-history-tx-start-rx-fifo-1752-comparison.md), [strict summarizer](summarize_v433_tx_start_rx_fifo_1752.py), and [offline plan](../../evidence/offline/s3-psram-copybench-20261203-v433-tx-start-rx-fifo-1752-plan.md) preserve the per-cell receipts, localization and limitations. Next, capture the same status immediately after the TX channel lock exits but before the start function returns, keeping the two existing later/earlier samples.


## v4.34 attempt-1752 post-unlock RX FIFO sample — 2026-12-03

The [v4.34 radio-off image](artifacts/s3-psram-spool-copybench-4.34.0-op651-runtime-history-window-tx-unlock-rx-fifo-1752-capture-v3.12-control.bin) is 263,184 bytes with SHA-256 `40AE75D5E37B25A88F1FAE97C9B553822FF2294C7547DF12AD5E1A59FB2AFFF4`. Its [build receipt](artifacts/copybench-build-receipt-4.34.0-op651-runtime-history-window-tx-unlock-rx-fifo-1752-capture-v3.12-control.json) pins ESP-IDF base `b774170ff46c393eeb5e495ea37936038d3f4f4f`, quad PSRAM at 40 MHz, and radio initialization absent. The cumulative [v3.12 patch manifest](patches/gdma-transaction-geometry-v3.12-tx-unlock-rx-fifo-1752-manifest.json) records patch SHA-256 `61D9ED703A5DE74EFE02B1601F0ED74788989A662E7C6B6976E24DAB22643414` and the physical disposition.

The firmware retains the v4.30 pre-start, v4.32 pre-TX, v4.33 inside-TX-start (stage 2), and after-both snapshots, and adds stage 3 immediately after TX channel unlock. In the first setup-only attempt on each S3, the live mapped base was `0x3c041c24`, one 64 KiB page above the v4.33 base. The old fixed target failed the host's pre-DMA layout gate; no DMA ran and both boards restored IQTEL2 with radio off verified. The rebased v4.34 pair holds operation 651 at `0x3c0ee0c0` and operation 652 at `0x3c0ee4fc`; phase, RX split, 32-byte gap, allocation size, and reported PSRAM free space match across both boards. Absolute address equivalence with v4.33 is not claimed.

Across twelve physical cells on S3-A/COM16 and S3-B/COM27, the inside-lock stage 2 and post-unlock stage 3 read 24 bytes/full in every history. The later stage 4 read 20 bytes/not-full for all four head cells and 24 bytes/full for all eight early/late cells. Early/late passed eight 653-operation prefixes with CRC `76C6B656`, zero data errors, and intact canaries. Head timed out at operation 652 in all four cells after 1,751 callbacks; no mapped CRC/canary result exists, so copy integrity remains INCONCLUSIVE. All final cell candidate flashes and radio-off restores passed; no RF operation occurred.

The [receipt-validated comparison](../../evidence/physical/auxiliary/s3-psram-copybench-20261203-v434-runtime-history-tx-unlock-rx-fifo-1752-rebased-target-comparison.md) records the two setup-only target rejections and all twelve final cells. The [strict summarizer](summarize_v434_tx_unlock_rx_fifo_1752.py), [rebased offline plan](../../evidence/offline/s3-psram-copybench-20261203-v434-tx-unlock-rx-fifo-1752-rebased-target-plan.md), and [patch manifest](patches/gdma-transaction-geometry-v3.12-tx-unlock-rx-fifo-1752-manifest.json) preserve reproducibility. Stage 3 and stage 4 only bracket the first observed change; asynchronous progress and the extra MMIO read preclude causal claims.

## v4.35 attempt-1752 caller-return RX FIFO sample — 2026-12-03

The [v4.35 radio-off image](artifacts/s3-psram-spool-copybench-4.35.0-op651-runtime-history-window-tx-return-rx-fifo-1752-capture-v3.13-control.bin) is 263,680 bytes with SHA-256 `67E2C503CEC7E703130FAF057D2CDED338F375EE4425B4C15DF7FB7DA00D0016`. Its [build receipt](artifacts/copybench-build-receipt-4.35.0-op651-runtime-history-window-tx-return-rx-fifo-1752-capture-v3.13-control.json) pins ESP-IDF base `b774170ff46c393eeb5e495ea37936038d3f4f4f`, quad PSRAM at 40 MHz, and absent radio initialization. The cumulative [v3.13 patch manifest](patches/gdma-transaction-geometry-v3.13-tx-return-rx-fifo-1752-manifest.json) records exact source hashes and physical status.

The image retains stages 2 and 3 inside TX start and after TX unlock, then adds stage 4 immediately after the staged TX-start helper returns, before caller-side snapshot construction. The after-both snapshot is stage 5. Two setup-only runs matched the target on both boards: mapped base `0x3c041c24`, operation 651 `0x3c0ee0c0`, operation 652 `0x3c0ee4fc`, splits 0/1024/28 and 4/1024/24, and a 32-byte gap. Both runs intentionally rejected GO before DMA and restored the IQTEL2 radio-off baseline.

Across the twelve counterbalanced capture cells on S3-A/COM16 and S3-B/COM27, stages 2 and 3 were 24 bytes/full in every cell. Stage 4, immediately after helper return, was 20 bytes/not-full for all four head cells and 24 bytes/full for all eight early/late cells. Stage 5 retained the same split. This narrows the first observed difference to after the post-unlock stage-3 read and by the caller-return stage-4 read; it does not identify cause because the hardware advances asynchronously and the extra MMIO read can perturb timing.

All eight early/late prefixes completed 653 mapped operations with CRC `76C6B656`, zero data errors, and intact prefix/trailing canaries. All four head cells timed out on operation 652 after 1,751 callbacks; no mapped CRC or canary result exists, so mapped-copy integrity remains INCONCLUSIVE. All twelve candidate flashes and IQTEL2 restores passed with radio-off status verified. No RF receive or transmit occurred.

The [receipt-validated comparison](../../evidence/physical/auxiliary/s3-psram-copybench-20261203-v435-runtime-history-tx-return-rx-fifo-1752-confirmed-target-comparison.md), [strict summarizer](summarize_v435_tx_return_rx_fifo_1752.py), [setup calibration](../../evidence/physical/auxiliary/s3-psram-copybench-20261203-v435-runtime-history-tx-return-rx-fifo-1752-target-calibration.md), [preregistered plan](../../evidence/offline/s3-psram-copybench-20261203-v435-tx-return-rx-fifo-1752-plan.md), and [patch manifest](patches/gdma-transaction-geometry-v3.13-tx-return-rx-fifo-1752-manifest.json) preserve the experiment. The next bounded sample is immediately before the staged helper returns; compare it with the post-unlock and caller-return reads to separate the helper tail from caller-side execution.

## v4.36 attempt-1752 pre-return RX FIFO sample — 2026-12-03

The [v4.36 radio-off image](artifacts/s3-psram-spool-copybench-4.36.0-op651-runtime-history-window-tx-pre-return-rx-fifo-1752-capture-v3.14-control.bin) is 264,144 bytes with SHA-256 `DC492597E96D83EF69264504231F71A249E036149880DBF5FAC4188D382728D5`. Its [build receipt](artifacts/copybench-build-receipt-4.36.0-op651-runtime-history-window-tx-pre-return-rx-fifo-1752-capture-v3.14-control.json) pins ESP-IDF base `b774170ff46c393eeb5e495ea37936038d3f4f4f`, cumulative v3.14 patch SHA-256 `45184C9498B57DC97F6BDB026B9F090E7F5978C9DCC084D77339C4078A0D5B87`, quad PSRAM at 40 MHz, and absent radio initialization. It retains attempt-1752 stages 2/3 and 5/6 and adds stage 4 immediately before the staged TX-start helper returns.

Setup-only calibration passed on S3-A/COM16 and S3-B/COM27 before any DMA: mapped base `0x3c041c24`, operation 651/652 at `0x3c0ee0c0` / `0x3c0ee4fc`, splits `[0, 1024, 28]` / `[4, 1024, 24]`, a 32-byte gap, and a 1,197,432-byte destination allocation. Each calibration withheld GO and restored the IQTEL2 radio-off baseline.

Across twelve counterbalanced capture cells, stage 2 was 24 bytes/full in all histories. At stage 3 immediately after TX unlock, head was 20 bytes/not-full in all four cells while early/late remained 24 bytes/full in all eight. Stage 4 immediately before helper return, stage 5 immediately after helper return, and stage 6 after both start calls preserved that split. This run therefore observes the split by stage 3; the newly added stage 4 does not narrow it further. The v4.35-to-v4.36 cross-build comparison shows all four head cells changed at stage 3 from 24/full to 20/not-full, while stages 2, post-return, and after-both match. The firmware images differ, so the change cannot be attributed to the added read alone.

Early/late passed eight mapped prefixes through operation 652 with CRC `76C6B656`, zero data errors, and intact canaries. All four head cells timed out at operation 652 after 1,751 callbacks; no mapped CRC or canary result exists, so head copy integrity remains **INCONCLUSIVE**. All twelve candidate flashes and radio-off baseline restores passed. No RF receive or transmit occurred.

The [receipt-validated comparison](../../evidence/physical/auxiliary/s3-psram-copybench-20261203-v436-runtime-history-tx-pre-return-rx-fifo-1752-confirmed-target-comparison.md), [strict summarizer](summarize_v436_tx_pre_return_rx_fifo_1752.py), [calibrated plan](../../evidence/offline/s3-psram-copybench-20261203-v436-tx-pre-return-rx-fifo-1752-plan.md), and [v3.14 patch manifest](patches/gdma-transaction-geometry-v3.14-tx-pre-return-rx-fifo-1752-manifest.json) preserve the full evidence. The first preflight attempt is retained as `PREFLIGHT_BLOCKED_NO_WRITE`: the host capability registry omitted v4.36 and stopped before writing; the corrected retry passed on both boards.

The wrapper initially labeled v4.36 session-summary records with the generic v4.24 schema. The per-cell runner receipts carry the v4.36 schema and were independently validated by the strict summarizer. The wrapper now emits a v4.36-specific session-summary schema on subsequent runs; original receipts remain unchanged.

**Next discriminator:** add one attempt-1752 RX FIFO read late in the TX start critical section, immediately before unlock, retaining the current inside-start and post-unlock observations. This should split the stage-2-to-stage-3 interval while keeping the same target, paired history schedule, baseline preflight, and per-cell restoration. Treat the read as a timing perturbation and keep timeout results INCONCLUSIVE.

## v4.37 attempt-1752 pre-unlock RX FIFO sample — 2026-12-03

The [v4.37 radio-off image](artifacts/s3-psram-spool-copybench-4.37.0-op651-runtime-history-window-tx-pre-unlock-rx-fifo-1752-capture-v3.15-control.bin) is 264,640 bytes with SHA-256 `CC11C2CE47280092123DA7285946F8B0D3445B395F4E921E4BF477D5CAFEF4A2`. Its [build receipt](artifacts/copybench-build-receipt-4.37.0-op651-runtime-history-window-tx-pre-unlock-rx-fifo-1752-capture-v3.15-control.json) pins ESP-IDF base `b774170ff46c393eeb5e495ea37936038d3f4f4f`, cumulative v3.15 patch SHA-256 `F9ABA3BAE4055E7A8C481FAF582D7543F1452609C55025CB00F30E1B1995DA6B`, quad PSRAM at 40 MHz, and absent radio initialization.

Setup-only target calibration passed on S3-A/COM16 and S3-B/COM27 before DMA. Both boards matched mapped base `0x3c041c24`, operation 651/652 at `0x3c0ee0c0` / `0x3c0ee4fc`, RX splits `[0, 1024, 28]` / `[4, 1024, 24]`, a 32-byte gap, and a 1,197,432-byte destination allocation. GO was withheld and zero DMA trials ran during calibration.

The added stage-3 RX `INFIFO_STATUS` read occurs immediately before TX lock exit. In twelve counterbalanced capture cells, stage 2 (inside TX start) and stage 3 (pre-unlock) were 24 bytes/full in every history. Stage 4 (post-unlock) first separated head history (20 bytes/not-full in all four head cells) from early/late (24 bytes/full in all eight). Stages 5–7 preserved that split. Early/late passed eight bounded prefixes with CRC `76C6B656`, zero data errors, and intact canaries. The four head cells timed out at operation 652 after 1,751 callbacks, with no mapped CRC/canary result, and remain **INCONCLUSIVE** for copy integrity.

Existing stage signatures matched v4.36 after mapping v4.36 stages 2/3/4/5/6 to v4.37 stages 2/4/5/6/7 across all twelve cells. The v4.37 new stage 3 remained 24 bytes/full in every history. All twelve candidate flashes and IQTEL2 restores passed with radio-off status verified. No RF receive or transmit occurred. Because the FIFO advances asynchronously and this added read extends the TX critical section, the split is temporal evidence and does not establish cause.

The [receipt-validated comparison](../../evidence/physical/auxiliary/s3-psram-copybench-20261203-v437-runtime-history-tx-pre-unlock-rx-fifo-1752-confirmed-target-comparison.md) has JSON SHA-256 `8E222327C5E88C4D4C10F73C9E4D42BF3FDE79B63BC2B17BFE7A66EB477E9497` and Markdown SHA-256 `3EDDA7744E30EF7D028B4985199FC4E51F0B8A701E13DDDC537AB315201AC994`. The [strict summarizer](summarize_v437_tx_pre_unlock_rx_fifo_1752.py), [focused regression test](../../tests/test_s3_psram_v437_tx_pre_unlock_rx_fifo.py), [preregistered plan](../../evidence/offline/s3-psram-copybench-20261203-v437-tx-pre-unlock-rx-fifo-1752-plan.md), and [v3.15 patch manifest](patches/gdma-transaction-geometry-v3.15-tx-pre-unlock-rx-fifo-1752-manifest.json) retain implementation identity and cell evidence.

The proposed same-image observer A/B was completed in v4.38 below.

## v4.38 attempt-1752 pre-unlock observer A/B — 2026-12-03

The [v4.38 radio-off image](artifacts/s3-psram-spool-copybench-4.38.0-op651-tx-pre-unlock-observer-ab-1752-v3.16-control.bin) is 265,632 bytes with SHA-256 `009BB18E86ACA1B2F17FE36798B72378B0CAEE054E5C6D624E54889700F144F8`. Its [build receipt](artifacts/copybench-build-receipt-4.38.0-op651-tx-pre-unlock-observer-ab-1752-v3.16-control.json) pins ESP-IDF base `b774170ff46c393eeb5e495ea37936038d3f4f4f`, cumulative v3.16 patch SHA-256 `C6961574466893FF29907B6A1CCA891552DC8E8FFF499A8F784A202E1ADDEC45`, quad PSRAM at 40 MHz, and absent radio initialization. The attempt-1752 stage-3 read is controlled by an idle-only setter and defaults off.

Setup-only calibration passed on S3-A/COM16 and S3-B/COM27: mapped base `0x3c041c24`, operation 651/652 `0x3c0ee0c0` / `0x3c0ee4fc`, splits `[0, 1024, 28]` / `[4, 1024, 24]`, 32-byte gap, 653 operations, and 1,197,432-byte destination allocation. Calibration withheld GO and ran zero DMA trials.

The same image ran 24 counterbalanced capture cells, with every candidate flash and IQTEL2 restore verified. Sixteen early/late cells passed the 653-operation mapped prefix with CRC `76C6B656`, zero data errors, and intact canaries. Eight head cells timed out at operation 652 after 1,751 callbacks and remain **INCONCLUSIVE** for mapped-copy integrity.

The enabled stage-3 sample was 24 bytes/full/non-empty in all 12 enabled cells. Stage 3 was left unread in all disabled cells. In all twelve matched pairs, raw FIFO status and sample indices at stages 2 and 4–7 were identical between arms; outcomes were identical too. The head-versus-early/late split appears at stage 4 (20 bytes/not-full versus 24 bytes/full). In the full stage-7 snapshot, raw RX `INFIFO_STATUS` was the only field that differed between head and early/late in all 16 board/repeat/observer comparisons. Sampled FSM, interrupt, EOF descriptor, hardware prefetch, parked, TX FIFO, and external-memory-rejection fields matched. The reported `rx_link_head_addr` and `tx_link_head_addr` come from `gdma_link_get_head_addr()` and identify software list bases, not the hardware's current descriptor. The timeout snapshots report 1,752 starts, 1,751 RX/TX EOFs, and zero start or descriptor errors. This state narrows the observed association to RX FIFO status but does not identify cause or show descriptor progress at the timeout.

The [receipt-validated comparison](../../evidence/physical/auxiliary/s3-psram-copybench-20261203-v438-tx-pre-unlock-observer-ab-1752-confirmed-target-comparison.md) has JSON SHA-256 `2262293A3A608E749F8C8DF35BB5509F054F4D3454F18F23642A24BFCA134C53` and Markdown SHA-256 `6AE3A5BE11C6705CBD79DF7C7243A0ED99B24AC1A6CAB727520860840A403BB7`. The [strict summarizer](summarize_v438_tx_pre_unlock_observer_ab_1752.py), [focused regression test](../../tests/test_s3_psram_v438_observer_ab_summary.py), [offline plan](../../evidence/offline/s3-psram-copybench-20261203-v438-tx-pre-unlock-observer-ab-1752-plan.md), and [v3.16 patch manifest](patches/gdma-transaction-geometry-v3.16-tx-pre-unlock-observer-ab-1752-manifest.json) retain reproducibility. No RF operation occurred.

## v4.39 attempt-1752 descriptor capture — 2026-12-03

The radio-off v4.39 image (`AFE712D6BC0B2A1AAAA01FD8F12307B0F8602D2438B73275EEF668DB726392D8`) added bounded double-read snapshots of four RX and one TX descriptor at attempt 1752. It uses pinned ESP-IDF v5.5.5 and patch v3.17; radio initialization is absent. Fresh setup-only calibration passed on both S3-A/COM16 and S3-B/COM27 before the 12-cell run.

Eight early/late cells passed all 653 mapped operations with CRC32 `76C6B656`, zero data errors, and intact guards/canaries. Four head-history cells timed out at operation 652 after 1,751 RX/TX EOF callbacks from 1,752 starts. They have no mapped-prefix CRC/canary result and remain **INCONCLUSIVE** for copy integrity. All twelve candidate identity checks, enrolled IQTEL2 restores, and post-restore radio-off checks passed. No RF receive or transmit occurred.

The [receipt-validated comparison](../../evidence/physical/auxiliary/s3-psram-copybench-20261203-v439-descriptor-ownership-1752-confirmed-target-comparison.md), [strict summarizer](summarize_v439_descriptor_ownership_1752.py), [focused receipt tests](../../tests/test_s3_psram_v439_descriptor_ownership_summary.py), and [preregistered plan](../../evidence/offline/s3-psram-copybench-20261203-v439-descriptor-ownership-1752-plan.md) retain each run, UART transcript, candidate flash, and restore receipt.

The pinned IDF descriptor `dw0` layout defines owner bit 31 as CPU=0/DMA=1 and `suc_eof` bit 30. In all four active head-timeout snapshots, RX descriptor 0 is CPU-owned, RX descriptors 1 and 2 remain DMA-owned, the TX descriptor remains DMA-owned, and the RX tail `suc_eof` bit is clear. In all eight completed snapshots, RX/TX descriptors are CPU-owned and RX descriptor 2 has `suc_eof` set. Addresses, buffers, and next pointers repeat across both boards and all history windows. This associates the live DMA ownership state with the incomplete operation, but the task-context reads are not atomic and do not explain why progress stopped.

The recommended v4.39 state-register snapshot was implemented and qualified in the v4.40.1 specimen below.

## v4.40.1 attempt-1752 raw GDMA state-register capture — 2026-12-04

The radio-off [v4.40.1 firmware](artifacts/s3-psram-spool-copybench-4.40.1-state-registers-1752-compact-caps-v3.18-control.bin), 266,544 bytes, has SHA-256 `D9B8EEF6E732D2004A89DD23A1294C78CD88B0E7FC725F8FAF1072847E6FE737`. The [build receipt](artifacts/copybench-build-receipt-4.40.1-state-registers-1752-compact-caps-v3.18-control.json) pins ESP-IDF base `b774170ff46c393eeb5e495ea37936038d3f4f4f` and the v3.18 patch; its SHA-256 is `C73DFA09EBD7C2489E6BCB8F8B625824FEF53EE83DA2CB32CEB16A07C436209C`. Radio initialization is absent.

Setup-only calibration passed on S3-A/COM16 and S3-B/COM27 before DMA. Both live targets matched operation 651 `0x3c0ee0c0`, operation 652 `0x3c0ee4fc`, mapped base `0x3c041c24`, splits `[0,1024,28]` and `[4,1024,24]`, 32-byte gap, 653 operations, and 1,197,432-byte destination allocation. Calibration withheld GO, ran zero DMA trials, and restored the IQTEL2 radio-off baseline.

The two-board counterbalanced capture completed all twelve cells. Eight early/late cells passed the 653-operation mapped prefix with CRC32 `76C6B656`; four head cells timed out at operation 652 and remain **INCONCLUSIVE** for mapped-copy integrity. All candidate identity checks and radio-off restores passed. No RF receive or transmit occurred.

In all twelve cells, the low18 fields matched the captured descriptor inventory: RX `0x2CB28`, TX `0x2CAE8`. Full raw state words were RX/TX `0x002ECB28` / `0x0022CAE8` in all four head timeouts, and `0x0002CB28` / `0x0002CAE8` in all eight completed prefixes. Bits 19:18 and 22:20 are reserved by the pinned ESP-IDF GDMA register definition. They remain raw-only observations; their association with timeout outcome does not establish their meaning or the cause of the timeout. The samples are task-context and do not freeze GDMA.

The [receipt-validated comparison](../../evidence/physical/auxiliary/s3-psram-copybench-20261203-v440-state-registers-1752-confirmed-target-comparison.md) has JSON SHA-256 `5A9DF44EC52B42532361626751C28943842A0ABF33869BD28B0312D47880D017` and Markdown SHA-256 `E7E25186418228585F7369BF05894A3D97C8898A7CA6A89ED5277403DE1E12EF`. The [strict summarizer](summarize_v440_state_registers_1752.py), [focused test](../../tests/test_s3_psram_v440_state_registers.py), [preregistered plan](../../evidence/offline/s3-psram-copybench-20261203-v440-state-registers-1752-plan.md), and [v3.18 manifest](patches/gdma-transaction-geometry-v3.18-state-registers-1752-manifest.json) retain reproducibility.

**Next discriminator:** collect bounded post-timeout state-register and descriptor snapshots at preregistered delays, then compare head timeouts with early/late completions on both boards. Do not add reads to the start or ISR path, decode reserved bits, or promote timeout cells to copy-integrity passes.

## v4.40.4 post-result state-only capture — 2026-12-04

The [radio-off v4.40.4 image](artifacts/s3-psram-spool-copybench-4.40.4-state-registers-1752-post-result-ceil-delay-state-only-v3.18-control.bin) has SHA-256 `53AC2FE1860B692047E8CEF0BCAA07D1025DA55C11880057B37C6EE07131DB21`; the [build receipt](artifacts/copybench-build-receipt-4.40.4-state-registers-1752-post-result-ceil-delay-state-only-v3.18-control.json) has SHA-256 `A4095ADEE41BB3A0CBAA144EF97218A3EB4DF811609FA93F428B98CBB84545D5`. ESP-IDF base is pinned at `b774170ff46c393eeb5e495ea37936038d3f4f4f`; radio initialization is absent.

The [receipt-validated 12-cell comparison](../../evidence/physical/auxiliary/s3-psram-copybench-20261204-v4404-post-result-ceil-delay-state-only-campaign-attempt01-comparison.md) includes S3-A/COM16 and S3-B/COM27, with two repeats each for head, early and late histories. Eight early/late cells passed two copies each. Four head cells each passed the first copy and timed out on the second at operation 652 after 1,751/1,752 callbacks. All 20 completed copies passed CRC, guard and data-error checks; timeout copy integrity remains **INCONCLUSIVE**. Every capture restored the IQTEL2 baseline with radio off. No RF operation occurred.

All 48 post-result state-only samples parsed at requested delays of 0, 10, 100 and 1000 ms. The low18 RX/TX address decode remained `0x2CB28` / `0x2CAE8`; raw upper bits differed by outcome but are reserved and uninterpreted. The [expanded analysis](../../evidence/physical/auxiliary/s3-psram-copybench-20261204-v4404-post-result-ceil-delay-state-only-campaign-attempt01-comparison-detail.md) records trial rates and timeout fields; its JSON SHA-256 is `6B9C9631CCF33CA3E0ECBDB30279C4DBE5AAF373ECBAD0DE372E17D1B7D53380`. Focused v4.40 tests pass 16/16.

## v4.41.0 delayed descriptor replication — same timeout boundary

The radio-off [v4.41.0 image](artifacts/s3-psram-spool-copybench-4.41.0-state-registers-1752-post-result-ceil-delay-descriptors-v3.18-control.bin) (267,664 bytes; SHA-256 `AD5477D62CE70C5D66981E08F12CA448BA197F66634F095F1843A07AA723700E`) was built with pinned IDF base `b774170ff46c393eeb5e495ea37936038d3f4f4f` and the v3.18 patch. The [build receipt](artifacts/copybench-build-receipt-4.41.0-state-registers-1752-post-result-ceil-delay-descriptors-v3.18-control.json) has SHA-256 `9855C5EED654D947EC410393B751B28F0A83C23C3F66EDDAC2149759E3822E48`; radio initialization is absent.

Fresh exact-image setup-only calibration passed on S3-A/COM16 and S3-B/COM27 with zero DMA trials, four validated delayed descriptor records on each, and verified radio-off IQTEL2 restoration. The [12-cell counterbalanced capture](../../evidence/physical/auxiliary/s3-psram-copybench-20261204-v4410-post-result-ceil-delay-descriptors-campaign-attempt01-comparison.md) produced 8 `PASS_PREFIX_RESTORED` and 4 `INCONCLUSIVE_RESTORED`. The early/late cells passed two copies each; every head cell passed its first copy and timed out on the second at operation 652 with 1,751/1,752 callbacks. All 20 completed copies passed CRC, guard, and zero-data-error checks. All twelve candidate restores passed and verified radio off. No RF receive or transmit occurred.

The [strict descriptor analysis](../../evidence/physical/auxiliary/s3-psram-copybench-20261204-v4410-post-result-ceil-delay-descriptors-campaign-attempt01-comparison-descriptor-analysis-v2.md) accepts all 48 samples at 0/10/100/1000 ms. In the four head-timeout cells, the completed-operation-652 snapshot is invalid/empty and the driver-current snapshot remains valid with `current_start_attempt=1752` and `active_transaction=true` at all four delays. In the eight completed cells, the completed-operation-652 snapshot is valid and the driver-current snapshot is absent. All 96 valid RX/TX descriptor-list observations are non-truncated, report no capture errors, and have matching two-pass comparisons.

The pinned `dma_types.h` layout (SHA-256 `29513EB49717FDA37F0693DDDCC958BB156CE16D1808FE129895F67D5445BCBF`) defines owner bit 31 as CPU=0/DMA=1 and `suc_eof` at bit 30. Completed snapshots repeat RX control words `0x00004004 / 0x00400400 / 0x40018018 / 0x00000000` (CPU/CPU/CPU/CPU; `suc_eof` at list index 2) and TX `0x4041C41C` (CPU). Timeout driver-current snapshots repeat RX `0x00004004 / 0x80400400 / 0x80018018 / 0x00000000` (CPU/DMA/DMA/CPU; no `suc_eof` mark) and TX `0xC041C41C` (DMA). The repeated patterns are consistent with the completed-versus-current descriptor distinction; delayed task-context sampling does not freeze GDMA or establish the cause of timeout.

The descriptor-analysis JSON SHA-256 is `CC66808D46DC4D7B348D81F0D6B8FDEE6F52C723C2C1E09961C95D74E1F97F4F`; its Markdown SHA-256 is `C5F779A57222D64264979E52964DAB4CEA0F2FEC465D9BF595A80E62192BE0B2`. The [plan](../../evidence/offline/s3-psram-copybench-20261204-v4410-post-result-descriptors-plan.md), [strict summarizer](summarize_v4410_post_result_descriptors.py), and [focused tests](../../tests/test_s3_psram_v4410_post_result_descriptors.py) preserve the exact profile and validation rules.

Completed-copy rates ranged from 1,606,937 to 6,069,759 bytes/s (median 6,068,803.5 bytes/s); these short runs do not qualify sustained PSRAM bandwidth. The focused v4.41 descriptor tests pass 5/5, and the preceding v4.40 state-register regression passes 16/16.

**Completed by v4.42.0:** the selected-channel reset was attempted under the existing strict-idle gate, with pre-reset and post-reset descriptor controls. See the next section; active timeout states were rejected and no reset was forced.

## v4.42.0 strict-idle RX reset — recovery gate behavior

The radio-off [v4.42.0 image](artifacts/s3-psram-spool-copybench-4.42.0-state-registers-1752-post-result-strict-idle-rx-reset-descriptors-v3.18-control.bin) is 268,208 bytes; SHA-256 `2486B09FF2588BCA0DB8A00142C238DE49848F49E41009B4CE9C65F4895BFF53`. The [build receipt](artifacts/copybench-build-receipt-4.42.0-state-registers-1752-post-result-strict-idle-rx-reset-descriptors-v3.18-control.json) is SHA-256 `1E0C5AEBF5F942B0DA5A48544DC40E7C5CF9D32FFBFF5D591942E358EFBC4334`. Radio initialization is absent. The reset request runs once after the final delayed sample; the attempt-1752 start and ISR path are unchanged.

Fresh exact-image setup-only calibration passed on S3-A/COM16 and S3-B/COM27 with four delayed descriptor samples, zero DMA operations, and verified radio-off IQTEL2 restoration. In the [12-cell campaign](../../evidence/physical/auxiliary/s3-psram-copybench-20261204-v4420-post-result-strict-idle-rx-reset-descriptors-campaign-attempt01-comparison.md), all four head-history cells remained **INCONCLUSIVE_RESTORED**, timing out at operation 652 after 1,751/1,752 callbacks. In each, the reset API returned 259 (`ESP_ERR_INVALID_STATE`), issued no reset, and the transaction remained active. In the eight completed early/late cells the API returned zero, RX reset result was zero, and the immediate snapshot remained idle. These receipts verify the strict-idle guard's behavior; they do not constitute active-timeout recovery.

The capture completed 20 integrity-passing copies across the 8 passing cells, retained 48 ordered delayed samples, and validated 96 error-free non-truncated descriptor-list observations with equal two-pass reads. Completed/timeout control-word patterns reproduce v4.41. The [comparison JSON](../../evidence/physical/auxiliary/s3-psram-copybench-20261204-v4420-post-result-strict-idle-rx-reset-descriptors-campaign-attempt01-comparison.json) SHA-256 is `B1423867893E1A258E6A3290837AEE5A34A207C08C43E4489FF41BF7128F5CA6`. Short completed-copy rates were 1,607,147–6,072,438 bytes/s (median 6,071,194), not a sustained bandwidth qualification. No RF operation occurred.

See the [preregistered plan](../../evidence/offline/s3-psram-copybench-20261204-v4420-post-result-descriptors-plan.md), [strict summarizer](summarize_v4420_post_result_descriptors.py), and [focused tests](../../tests/test_s3_psram_v4420_strict_idle_rx_reset.py).

### Callback-path finding

All four timeout receipts report 1,752 starts, zero start failures, and 1,751 RX normal-EOF/TX-EOF callbacks. The timeout snapshot contains RX raw status `33` (`IN_DONE` plus FIFO watermark), masked `0`, and enable mask `0xE`; no successful or error RX EOF bit is pending. The last RX EOF callback record is from the preceding operation. The ISR dispatches the async-memcpy EOF callback only when RX successful/error EOF is present, so current evidence favors the hardware EOF event being absent at the timeout snapshot. This snapshot is read after the 5 s wait; it does not identify when the status changed. TX raw `9` (`OUT_DONE | OUT_TOTAL_EOF`) was already present before attempt 1752 and is not attributable to that attempt. The [ESP32-S3 TRM](https://documentation.espressif.com/esp32-s3_technical_reference_manual_en.pdf#page=367) defines RX done per descriptor, so this alone does not establish completion of the entire four-descriptor link.

**Completed by v4.43.0:** raw/masked interrupt status, live enable masks, and EOF callback counts were captured at the existing delayed sample points on both boards. See below.

## v4.43.0 post-result GDMA interrupt status — recurring timeout signature

The radio-off [v4.43.0 image](artifacts/s3-psram-spool-copybench-4.43.0-post-result-gdma-interrupt-status-strict-idle-rx-reset-v3.18-control.bin) is 268,736 bytes with SHA-256 `5BCDB827E81C069C9A42384723E36DECD38D0B13B9ABDF3847D80A702C0E1191`. Its [build receipt](artifacts/copybench-build-receipt-4.43.0-post-result-gdma-interrupt-status-strict-idle-rx-reset-v3.18-control.json) is SHA-256 `4A666EA6ED76A9FF31E858D344BCA6DB7205C2E2744D6DCB00440BCD413C3C2E`. It pins ESP-IDF base `b774170ff46c393eeb5e495ea37936038d3f4f4f` and GDMA patch SHA-256 `3FDC37CFCF049DFDD0959A97E644DFB9CA265863796F9C2BA4CC4437ED94D63B`; PSRAM is quad mode at 40 MHz and radio initialization is absent.

Exact-image setup-only calibration passed on S3-A/COM16 and S3-B/COM27 with zero DMA trials and verified IQTEL2 radio-off restoration. The [12-cell capture](../../evidence/physical/auxiliary/s3-psram-copybench-20261204-v4430-post-result-gdma-interrupt-status-strict-idle-rx-reset-campaign-attempt01-comparison.md) completed with 8 `PASS_PREFIX_RESTORED` and 4 `INCONCLUSIVE_RESTORED`; all 12 cells restored the baseline. All 20 completed copies passed CRC, guard, and data-error checks. Every head-window second copy timed out at operation 652 (`0x3c0ee4fc`) after 1,751/1,752 RX and TX EOF callbacks. The four timeout copies remain **INCONCLUSIVE** for integrity. No RF operation occurred.

The 48/48 delayed samples met their 0/10/100/1000 ms deadlines. In each head timeout, RX raw status stayed `0x21` (`IN_DONE | INFIFO_FULL_WM`), masked `0`, enable `0x0E`, with 1,752 RX starts and 1,751 normal EOF callbacks. The last RX EOF record (`raw=0x23`, masked `0x02`) was from the preceding completion; no successful or error RX EOF was pending. TX raw `0x09` (`OUT_DONE | OUT_TOTAL_EOF`) was already present before attempt 1752, so it is not attributable to the timeout. The strict-idle reset gate rejected all four still-active timeouts with result 259 and issued no reset; it reset the eight completed cases with RX result zero. These snapshots add replicated state evidence but do not freeze GDMA or prove cause.

The [comparison JSON](../../evidence/physical/auxiliary/s3-psram-copybench-20261204-v4430-post-result-gdma-interrupt-status-strict-idle-rx-reset-campaign-attempt01-comparison.json) SHA-256 is `7E4C9A40E7F30942942288D428E79E556145C77FCB4E7D0C41914A82D885698C`. The [plan](../../evidence/offline/s3-psram-copybench-20261204-v4430-post-result-gdma-interrupt-status-plan.md), [summarizer](summarize_v4430_gdma_interrupt_status.py), [focused tests](../../tests/test_s3_psram_v4430_interrupt_status.py), and [campaign runner](run_v4430_gdma_interrupt_status_campaign.ps1) retain the exact profile and gates. Short completed-copy rates were 1,607,189–6,072,342 bytes/s (median 6,071,306), not sustained-bandwidth results.

**Completed by v4.44.0:** the bounded RX_DONE observer A/B completed on both boards. See the new section below; disabled event counts are intentionally masked and must not be read as proof of event absence.

## v4.44.0 RX_DONE observer A/B — descriptor event visible, copy timeout unchanged

The radio-off [v4.44.0 image](artifacts/s3-psram-spool-copybench-4.44.0-rx-done-observer-ab-1752-v3.19-control.bin) is 270,400 bytes with SHA-256 `7000CA709B69E08B8CCF8F095B2D537B3D5D1881B80205B0F28BD40AF254EDE9`. Its [build receipt](artifacts/copybench-build-receipt-4.44.0-rx-done-observer-ab-1752-v3.19-control.json) has SHA-256 `AA7D0E6D4C6FB922E6E060504AFF2AC64D5E075E4DD1CEEAE4B2F0691F4FE57C` and pins ESP-IDF base `b774170ff46c393eeb5e495ea37936038d3f4f4f` with GDMA v3.19 patch `06E96B0DBCD73BE12A6E973B5A205007EDCA32DF44CE7D6910FE78834EFC75BE`. The firmware has no radio initialization.

Setup-only calibration passed on S3-A/COM16 and S3-B/COM27 with zero DMA trials; each board was restored to IQTEL2 with radio off. All eight preregistered capture cells were **INCONCLUSIVE_RESTORED**: each timed out at RX start attempt 1,752 after 1,751 normal RX/TX EOF callbacks, so copy integrity remains **INCONCLUSIVE**. The strict-idle reset gate returned 259 and issued no reset in all eight active timeouts.

With the observer disabled, the RX_DONE interrupt was masked and the callback count was zero in all four cells; that is expected and does not show that no hardware event occurred. With it enabled, each of four cells counted 3,285 RX descriptor-done callback invocations overall and one at attempt 1,752, with raw status `0x21` and masked `0x01`. The EOF count and timeout outcome did not change.

Across all four delayed samples in all eight cells, active RX descriptor controls remained `0x00004004 / 0x80400400 / 0x80018018 / 0x00000000` and TX remained `0xC041C41C`. Under the pinned descriptor layout this is CPU/DMA/DMA/CPU ownership for RX, with active 4/1,024/24-byte segments and an unused final slot. One callback plus that state is consistent with the 4-byte head descriptor completing while body and tail remain DMA-owned; the callback captured no descriptor address, so this remains an association rather than direct identity or full-transfer evidence.

The [machine-readable plan and summary](../../evidence/offline/s3-psram-copybench-20261204-v4440-rx-done-observer-ab-plan.json) and [rendered plan](../../evidence/offline/s3-psram-copybench-20261204-v4440-rx-done-observer-ab-plan.md) validate all eight cell receipts and retain each delayed sample. Focused observer tests pass 8/8. No RF receive or transmission occurred.

## v4.45.0 RX_DONE pointer-capture A/B — terminal register pattern observed

The radio-off [v4.45.0 image](artifacts/s3-psram-spool-copybench-4.45.0-rx-done-pointer-capture-ab-1752-v3.20-control.bin) is 272,704 bytes, SHA-256 `49653F14799AAEEED20C8CBC8F325CF4A0D769C50E87F55C53AFA6151F2FAEC0`. The [build receipt](artifacts/copybench-build-receipt-4.45.0-rx-done-pointer-capture-ab-1752-v3.20-control.json) SHA-256 is `C011BBDA0BFA7CC9340FDBCACAC0D94F8F0A3674A69724571F398F1C5478DFBE`; it pins ESP-IDF base `b774170ff46c393eeb5e495ea37936038d3f4f4f` and GDMA patch v3.20 (`6604417884C988B87E3A97EAB1E16C10C70DD7B50B7117FDB61A704350AA1A0E`). PSRAM is quad at 40 MHz; radio initialization is absent.

Both boards passed setup-only calibration. Eight counterbalanced capture cells completed on S3-A/COM16 and S3-B/COM27. Each timed out at RX start attempt 1,752 after 1,751 normal EOF callbacks, leaving copy integrity **INCONCLUSIVE**. Every candidate application was restored to the enrolled IQTEL2 image and verified radio off. The strict-idle reset gate returned `ESP_ERR_INVALID_STATE` (259) and issued no reset in all eight active timeouts. No RF operation occurred.

The RX_DONE observer was enabled in both pointer-sampling arms. Each cell counted 3,285 descriptor callbacks, including one at attempt 1,752; enabling pointer sampling did not change the callback counts or timeout outcome. The four pointer-enabled cells produced byte-identical records, and all eight timeout snapshots had the same active RX descriptor address list `0x3FCECC90 / 0x3FCECC9C / 0x3FCECCA8 / 0x3FCECCB4`.

At the successful attempt-1 EOF callback, raw/masked status was `0x23/0x03`; event EOF, `IN_SUC_EOF_DES_ADDR`, `IN_STATE` low 18 bits, and BF0 all identified `0x3FCECA80`. `IN_DSCR` was zero and BF1 was `0x3FCECA74`. This terminal-event pattern supports the TRM v1.8 special final-descriptor description over a literal reading of the pinned IDF register comments, while leaving non-final pointer semantics unresolved. At attempt 1,752, raw/masked status was `0x21/0x01`, event EOF was zero, `IN_STATE` was `0x2ECCA8` (low 18 bits `0x2CCA8`), `IN_DSCR` was zero, and BF0/BF1 were `0x3FCECCA8 / 0x3FCECC9C`. `IN_SUC_EOF_DES_ADDR=0x3FCECBE4` matched the last-success address from the preceding operation and was absent from the active list. These values do not explain the timeout or establish ownership.

The [comparison](../../evidence/offline/s3-psram-copybench-20261204-v4450-rx-done-pointer-capture-ab-comparison.md), [preregistered plan](../../evidence/offline/s3-psram-copybench-20261204-v4450-rx-done-pointer-capture-ab-plan.md), [summarizer](summarize_v4450_rx_done_pointer_capture.py), and [focused tests](../../tests/test_s3_psram_v4450_pointer_capture_comparison.py) preserve raw values and restore checks. Next use a minimal GDMA chain to sample known non-final and final EOF events. Keep the attempt-1,752 timeout as separate evidence and preserve radio-off restoration.

## Radio-off minimal GDMA EOF chain — paired physical result, 2026-12-04

The standalone [v0.1.1 probe](gdma-eof-probe/main/main.c) uses a single 96-byte internal-SRAM AHB-GDMA memory-to-memory transfer with three 32-byte RX descriptors. Six repetitions per board alternate the EOF mark between descriptor 1 (a non-final mark with a following link) and descriptor 2 (terminal mark). The 180,704-byte image SHA-256 is `B0C3666908D585ACA308C8CE7B545197B0A15568323157BF6F06516D9D4E361B`; the [build receipt](artifacts/s3-gdma-eof-probe-0.1.1.build.json) records ESP-IDF v5.5.5 base `b774170ff46c393eeb5e495ea37936038d3f4f4f`, the v3.20 patch SHA-256 `6604417884C988B87E3A97EAB1E16C10C70DD7B50B7117FDB61A704350AA1A0E`, and no Wi-Fi/PHY initialization.

On S3-A/COM16 and S3-B/COM27, all 12 transfers copied 96/96 bytes, returned all three RX descriptors to CPU ownership (`mask=7`), reported one RX EOF and TX EOF with zero RX errors, and left RX idle. For all six descriptor-1 EOF trials, the callback event address, `IN_SUC_EOF_DES_ADDR`, `IN_STATE` low 18 bits, and BF0 associated with terminal descriptor 2; BF1 associated with marked descriptor 1. In all six descriptor-2 terminal EOF trials, those first four pointers associated with descriptor 2 and BF1 with descriptor 1. This is a callback-delivery-time association for the tested short chain; it does not show values at the EOF edge or identify why the callback-facing registers had advanced. The small chain completed too quickly to resolve intermediate pointer semantics or explain the independent PSRAM timeout.

The [receipt-checked derived comparison](../../evidence/physical/auxiliary/s3-gdma-eof-probe-20261204/physical-attempt02/derived-comparison.md) and [JSON](../../evidence/physical/auxiliary/s3-gdma-eof-probe-20261204/physical-attempt02/derived-comparison.json) reanalyze the preserved raw captures. The initial raw receipts label the six middle-mark trials `FAIL` because the first analyzer made pointer association part of transfer integrity; this is corrected only in the derived comparison, not by rewriting raw evidence. Its JSON SHA-256 is `AD693DF30CE20B33D084ED35CF8CB71B24A0E2AF8E6CE1095E533DB00EB19A17` and Markdown SHA-256 is `D3495B6FAB14C62B910A754D2E1F9A8E844276D1964666CC2AE88488B6BD6093`. The [paired physical receipts](../../evidence/physical/auxiliary/s3-gdma-eof-probe-20261204/physical-attempt02/) preserve candidate writes, raw captures, restoration, and final preflight. Both boards restored the radio-off IQTEL2 image (`E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`); no Wi-Fi/PHY, PSRAM, RF receive, or transmission was used.

The [capture analyzer](gdma-eof-probe/capture_gdma_eof_probe.py), [paired summarizer](gdma-eof-probe/summarize_gdma_eof_campaign.py), and [focused unit tests](../../tests/test_s3_gdma_eof_probe_capture.py) separate transfer integrity from the register-association measurement. The earlier v0.1.0 attempt is retained as **INCONCLUSIVE**: its firmware waited for three RX_DONE callbacks, observed one plus RX EOF and TX EOF, then timed out before recording destination bytes or EOF registers.

**Next:** repeat with a longer internal-SRAM chain and place EOF on an early descriptor while later descriptors carry substantially more data. Use this to test whether callback-delivery pointers track progress beyond the marked descriptor. Preserve event-time sampling and radio-off startup; keep the PSRAM timeout a separate experiment.

## Radio-off long-chain GDMA EOF probe — paired physical result, 2026-12-04

The standalone [v0.1.0 firmware](gdma-eof-long-chain/main/main.c) extends the preceding three-descriptor test to a 16 × 3,072-byte internal-SRAM RX chain (49,152 bytes). The [build receipt](artifacts/s3-gdma-eof-long-chain-0.1.0.build.json) pins ESP-IDF v5.5.5 base `b774170ff46c393eeb5e495ea37936038d3f4f4f` and GDMA patch v3.20 SHA-256 `6604417884C988B87E3A97EAB1E16C10C70DD7B50B7117FDB61A704350AA1A0E`. The 278,992-byte app image SHA-256 is `B195A524AD0F81EE647D56DCFB7E79B023380833C420A92FEA72621FA25DEB33`. It has no Wi-Fi/PHY, PSRAM, or RF path.

Attempt 01 is retained as **NOT-RUN**: the host sent `RUN EARLY`, the target rejected that command before a GDMA transfer, and both app-only restores passed. Attempt 02 then completed 12/12 transfers across S3-A/COM16 and S3-B/COM27. Each copied 49,152/49,152 bytes, completed 16 RX descriptor callbacks, reported one RX EOF and one TX EOF with zero RX errors, returned all RX descriptors to CPU ownership (`mask=0xFFFF`), and left RX idle. The schedule used three non-final EOF marks at descriptor 1 and three terminal EOF marks at descriptor 15 on each board.

In all 12 EOF callbacks, the callback event address, `IN_SUC_EOF_DES_ADDR`, `IN_STATE` low18, and BF0 mapped to terminal descriptor 15; BF1 mapped to descriptor 14. Thus all six non-final marks mismatch the configured descriptor at callback delivery, while all transfers pass integrity. Since the callback reads MMIO after event dispatch begins, this is not an atomic EOF-edge measurement. Full-chain content and descriptor completion are verified in the post-run record; that record does not time completion relative to the callback snapshot. The test does not tell whether progress between interrupt assertion and observation or register-specific semantics account for the mapping.

Both boards passed app-only restoration to the enrolled IQTEL2 image, SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`, and final radio-off preflight. The [receipt-checked comparison](../../evidence/physical/auxiliary/s3-gdma-eof-long-chain-20261204/physical-attempt02/derived-comparison.md) SHA-256 is `437EDDAB6F2FC8E033578E0901D26EFA186B7246BFACCE51642B6BC3A61AF49E`; the JSON SHA-256 is `ED957D1A122789B5CF0E144B273963373BE04E3FC1AE253F5E9B9B287576EED0`. Attempt receipts remain under [attempt01](../../evidence/physical/auxiliary/s3-gdma-eof-long-chain-20261204/physical-attempt01/) and [attempt02](../../evidence/physical/auxiliary/s3-gdma-eof-long-chain-20261204/physical-attempt02/).

The [receipt-checking summarizer](gdma-eof-long-chain/summarize_gdma_eof_long_chain.py) reproduces the comparison. The focused comparison and capture tests pass 1/1 and 5/5. This longer-chain result narrows callback-time behavior but still does not establish universal GDMA register semantics, PSRAM bandwidth, or a cause for the separate mapped-PSRAM timeout.

**Completed below:** the bounded per-RX_DONE observer was run on both boards with pointer reads on and off, with restoration to IQTEL2 after each board.

## Radio-off GDMA RX_DONE pointer progression — paired physical result, 2026-12-04

The standalone [v0.1.0 observer](gdma-eof-progress/main/main.c) adds bounded snapshots of five RX pointer/status fields to the `on_recv_done` callback for the same 16 × 3,072-byte internal-SRAM chain. Pointer capture was enabled and disabled without changing chain geometry. S3-A/COM16 and S3-B/COM27 each ran three repeats of non-final and terminal EOF placement in both modes: 24 physical transfers total.

All 24 transfers passed full 49,152-byte content comparison, 16 RX_DONE, one RX EOF, one TX EOF, zero RX errors, owner mask `0xFFFF`, and RX idle. The 12 observer-on runs each recorded 16 snapshots with no overflow. The 12 count-only controls recorded zero pointer snapshots but the same 16 RX_DONE callbacks. The outcome and callback totals were unchanged; this campaign collected no elapsed-time or timing-jitter measurement, so it does not bound smaller observer timing effects.

Across both boards, EOF placements, and repeats, the callback-order trace was identical. `IN_STATE` low18 and BF0 mapped to RX descriptors 2–15 at ordinals 1–14, then remained on descriptor 15 for ordinals 15 and 16. BF1 mapped to descriptors 1–14, then remained on 14 for the last two observations. `IN_DSCR` mapped to descriptors 3–15 through ordinal 13 and then no longer matched a known descriptor. `IN_SUC_EOF_DES_ADDR` was zero for the first 15 observations and mapped to descriptor 15 at ordinal 16. The raw status had `IN_DONE` at every callback, with `INFIFO_FULL_WM` also present at ordinal 5; ordinal 16 carried RX EOF. These are address associations at callback delivery. Callback ordinal is not asserted to be a descriptor identity, and the reads are not atomic samples at a hardware edge.

Both candidate apps were written only at `0x10000`; both boards were restored and final-preflighted to the IQTEL2 radio-off image SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`. No Wi-Fi/PHY, PSRAM, RF, receive, or transmission path was used. The candidate app SHA-256 is `F08476B77CB8AA4FA13907CBA6E3A83AFF469F7366EA51743624FF52493FF459`. The [receipt-checked comparison](../../evidence/physical/auxiliary/s3-gdma-eof-progress-20261204/physical-attempt01/derived-comparison.md) SHA-256 is `AE9AAEA8A7A4DD99F10EA66944486AB8057DC26BDF9C34CA8F1EFBF0C470352E`; its JSON SHA-256 is `78B49E0DA4A509CEEBF712700DCCC2B67C1707BCD51CCC040EEB9DA31D87E5F5`. The [summarizer](gdma-eof-progress/summarize_gdma_eof_progress.py) and [focused tests](../../tests/test_s3_gdma_eof_progress_comparison.py) reproduce the validated counts, address mapping, artifact identity, and restores.

This reproduces callback-delivery pointer progression for one internal-SRAM AHB-GDMA chain. It neither establishes general register semantics nor explains the separate PSRAM timeout. A matched instrumentation-cost probe follows.

## GDMA callback pointer-observer cycle cost — paired physical result, 2026-12-04

The standalone [v0.1.0 cycle-cost firmware](gdma-eof-cycle-cost/main/main.c) records one CCOUNT delta per RX_DONE callback from callback entry to immediately after the optional bounded pointer observer. Both arms read CCOUNT twice and save the delta; the observe arm adds pointer-register MMIO reads and snapshot stores. Results are accumulated in internal SRAM and emitted after the transfer.

S3-A/COM16 and S3-B/COM27 each ran three repeats of non-final and terminal EOF placement in count-only and pointer-observer modes. All 24 internal-SRAM transfers passed 49,152-byte integrity, 16 RX_DONE callbacks, one RX EOF and TX EOF, zero RX errors, owner mask `0xFFFF`, and RX idle. All 192 paired callback ordinals were available, and no cycle-sample overflow occurred. The count-only median was 7 cycles; observer median was 159 cycles; observer-minus-count median was **152 cycles** (range 152–153) in each board/EOF condition. At the configured 240 MHz, 152 cycles is approximately 0.63 μs.

The measured interval includes the branch, pointer MMIO reads, snapshot stores, and any interrupt preemption; it excludes dispatch delay before the first CCOUNT read and callback work after the second. It is not full ISR latency, DMA transfer duration, or PSRAM behavior. Both boards were app-only restored and final-preflighted to the IQTEL2 radio-off baseline. No Wi-Fi/PHY, PSRAM, RF receive, or transmission path was used.

The candidate app SHA-256 is `8BA90B1C3FFB04103541A59C315A716EA52D4C67F1C0525884200F07BC6A3A2A`; its [build receipt](artifacts/s3-gdma-eof-cycle-cost-0.1.0.build.json) SHA-256 is `837BCFEE8D6834E04A53F5B47A21C962C575FBC8DB59E8685F3B00FBBAC3A16C`. The [receipt-checked comparison](../../evidence/physical/auxiliary/s3-gdma-eof-cycle-cost-20261204/physical-attempt01/derived-comparison.md) is SHA-256 `C7D8481CAA6A62004A55ED6CDE56D5394FA68BAB1076DE5CDE4E22FD943A8C04`; the JSON comparison is SHA-256 `975804714812BC1B9B58A793B2C61BB4CD87DE4FD9016A983EE275CC99B2DECC`. The [capture runner](gdma-eof-cycle-cost/run_physical_campaign.ps1) restores each board in `finally`; the [summarizer](gdma-eof-cycle-cost/summarize_gdma_eof_cost.py) verifies capture, image, flash, restore, and final-preflight receipts.

**Next:** use the single-descriptor baseline below, then keep 32-byte bursts and terminal EOF fixed while varying the 1,052-byte descriptor partition.

## Paired GDMA SRAM/PSRAM single-descriptor burst sweep — 2026-12-04

The independently buildable radio-off [v0.1.5 specimen](gdma-eof-memory-domain/main/main.c) transfers one 1,024-byte internal-SRAM source into a single terminal-EOF RX descriptor. The host varies the GDMA maximum burst setting among 16, 32, and 64 bytes and selects an internal-SRAM or PSRAM destination. Its [build receipt](artifacts/s3-gdma-eof-memory-domain-0.1.5.build.json) pins ESP-IDF v5.5.5 base `b774170ff46c393eeb5e495ea37936038d3f4f4f`, GDMA patch v3.20 SHA-256 `6604417884C988B87E3A97EAB1E16C10C70DD7B50B7117FDB61A704350AA1A0E`, quad PSRAM at 40 MHz, 240 MHz CPU, and no radio initialization. The 197,888-byte app image SHA-256 is `B5D6DF0A5FDE0329240D2A3093E8A4D0649CB4BD5BA3865A9AF7AF308219A67A`.

S3-A/COM16 and S3-B/COM27 each passed all six memory/burst conditions in three repeats: 36/36 physical transfers copied 1,024/1,024 bytes, left no sentinel or unclassified bytes, returned the RX descriptor to CPU ownership, reported RX/TX EOF, zero errors, and both engines idle. The per-board comparison is in [physical-attempt07](../../evidence/physical/auxiliary/s3-gdma-eof-memory-domain-20261204/physical-attempt07/derived-comparison.md); the JSON includes SHA-256 references to each candidate, capture, restore, and final-preflight receipt. Both boards restored app-only to IQTEL2 baseline SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA` and passed final radio-off preflight. No RF, Wi-Fi/PHY, receive, or transmission operation occurred.

Task-context elapsed time ranged 49–72 μs for internal SRAM and 90–124 μs for PSRAM over these 1,024-byte cells. The interval starts before RX and ends when the task observes both EOFs and both engines idle; it is not isolated bus time or a sustained throughput measurement. This establishes successful single-descriptor PSRAM destination copies at these lengths and settings, not continuous receiver streaming or general PSRAM DMA support.

Two earlier attempts are retained separately. Attempt05's v0.1.3 host parser stopped at an error record before consuming the matching completion, shifting response association; its capture is **INCONCLUSIVE**. Attempt06's v0.1.4 parser preserved command alignment and showed all PSRAM single-descriptor cells passing, but its SRAM controls failed before DMA. The v0.1.4 SRAM allocator still wrote descriptor slots 1 and 2 after the arrays had been reduced to one entry; the link map shows those writes overlap `destination_parts[0]` and `destination_allocated_bytes[0]`. v0.1.5 removes those stale writes. The archived snapshots [v0.1.3](gdma-eof-memory-domain-v013/) and [v0.1.4](gdma-eof-memory-domain-v014/) plus the raw [attempt05](../../evidence/physical/auxiliary/s3-gdma-eof-memory-domain-20261204/physical-attempt05/) and [attempt06](../../evidence/physical/auxiliary/s3-gdma-eof-memory-domain-20261204/physical-attempt06/) receipts retain those failures without rewriting them.

The [campaign runner](gdma-eof-memory-domain/run_physical_campaign.ps1) checks exact image identity and baseline state before app-only writes, then restores and verifies each board in `finally`. The [receipt-checked summarizer](gdma-eof-memory-domain/summarize_gdma_psram_single_desc.py), [capture analyzer](gdma-eof-memory-domain/capture_gdma_psram_single_desc.py), [capture tests](../../tests/test_s3_gdma_psram_single_desc_capture.py), and [summary tests](../../tests/test_s3_gdma_psram_single_desc_summary.py) preserve condition correlation and claim limits.

**Completed below:** the fixed 1,052-byte descriptor-geometry matrix reproduced the multi-descriptor PSRAM failure on both boards. The byte-level follow-up found a stable offset-32 pattern in two failing geometries and retained the intermediate deployment failure separately.

## Paired raw-byte descriptor geometry — 2026-12-04

The radio-off [raw-byte specimen](gdma-eof-geometry-1052-raw/) records the bytes from every RX descriptor after the engines are idle, in addition to the firmware's byte counters. The corrected v0.1.1 image is 238,720 bytes with SHA-256 `72C2382CB83064B70B7113E75EA251606CF95C2FC386AD4D6E43B30D5E472D57`; its [build receipt](artifacts/s3-gdma-eof-geometry-1052-raw-0.1.1.build.json) SHA-256 is `CAB26CDB586769E475EE4C7137C8BAEE41C8834D7D0894954CBACB1B79B104A0`. It pins ESP-IDF 5.5.5, the v3.20 GDMA patch, 32-byte burst configuration, terminal EOF, and radio-disabled source.

Attempt01 with the preceding counter-only v0.1.0 showed 15/24 passes per board: every SRAM geometry passed and single-descriptor `[1052]` PSRAM passed, while all three multi-descriptor PSRAM geometries failed. Attempt02 did not enter the DMA matrix because the raw specimen's CAPS identity string was wrong; S3-B was restored and final-preflighted. This parser/deployment failure remains in the raw [attempt02 receipts](../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-20261204/physical-attempt02/).

After correcting the CAPS identity, attempt03 completed all 24 cells on each board. The receipt-checked result is **FAIL** for the tested matrix: 30/48 transfers passed and 18/48 failed. All SRAM conditions passed 3/3 per board, as did single-descriptor PSRAM `[1052]`. PSRAM `[4,1048]`, `[1028,24]`, and `[4,1024,24]` each failed 3/3 on both boards. All 48 corresponding raw descriptor-segment hashes match across S3-A and S3-B.

Raw-byte analysis repeatedly associates descriptor 1 with source-buffer offset 32 in `[4,1048]` (1,024/1,048 bytes match the zero-padded 4 KiB source buffer) and `[4,1024,24]` (1,024/1,024 bytes match). The latter cells also retain the correct 4-byte head and 24-byte untouched sentinel tail. In `[4,1048]`, the 24-byte tail is sentinel and four bytes after the offset-32 data are zero. In `[1028,24]`, the first 1,028 bytes match but the 24-byte tail remains sentinel and DMA-owned. This is a repeated content/offset association, not proof of an address-generation or burst-rounding cause.

Both candidate apps were written only at `0x10000`; both boards were restored and final-preflighted to IQTEL2 radio-off image SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`. No radio initialization, RF, Wi-Fi/PHY, receive, or transmission path ran. The [attempt03 comparison](../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-20261204/physical-attempt03/derived-comparison-v2/derived-comparison.md) retains per-cell byte classes, raw hashes, identity-bound flash/restore receipts, and the source-offset candidate analysis.

**Completed below:** the paired 28/32-byte cut campaign was run on both boards with six descriptor partitions and both destination domains.

## Paired 28 and 32-byte descriptor-cut follow-up — 2026-12-04

The independently buildable radio-off [cut32 specimen](gdma-eof-geometry-1052-cut32/) uses a 1,052-byte internal-SRAM source, configured 32-byte burst, terminal EOF, and raw per-descriptor readback. Its app-only image is 238,784 bytes with SHA-256 `E57CAC6D4AA6B9A3316E7D8C02702DC6F90B934830E06843983D67D8C9E4B62B`; the [build receipt](artifacts/s3-gdma-eof-geometry-1052-cut32-0.2.0.build.json) SHA-256 is `85F7C27A6BF0160864049470228765282DFC2E51B499273D90A987695A5A478E`.

S3-A/COM16 and S3-B/COM27 completed 72 transfers. All 36 SRAM transfers passed. PSRAM passed 12/36: the single-descriptor `[1052]` control and `[32,1020]` each passed three repeats per board. PSRAM `[4,1048]`, `[28,1024]`, `[4,24,1024]`, and `[4,28,1020]` failed all 24 paired repeats. All 78 corresponding raw descriptor hashes matched between boards. The `[28,1024]` second descriptor matched source-buffer offset 32 for 1,024/1,024 bytes, while `[32,1020]` copied correctly; this remains a byte-pattern association, not a causal explanation.

The [receipt-checked comparison](../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-cut32-20261204/physical-attempt01/derived-comparison/derived-comparison.md) has SHA-256 `0DD78BA442A7D6AE420F8345E1930D0F4C838474D61459900CF4970D5D19B57A`; its [JSON receipt](../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-cut32-20261204/physical-attempt01/derived-comparison/derived-comparison.json) SHA-256 is `2CF84F8B69E6155767B462477451E147EDD3385B8EB71FDFFF3B885336C66735`. Both boards were restored app-only to IQTEL2 radio-off baseline SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA` and passed final preflight; no RF path ran.

**Completed below:** the follow-up sweep tested cuts at 28, 31, 32, 33, 36, 64, and 65 bytes with both memory-domain controls.

## Paired descriptor-cut sweep — 2026-12-04

The independently buildable radio-off [cutsweep specimen](gdma-eof-geometry-1052-cutsweep/) tests a 1,052-byte internal-SRAM source with terminal EOF and configured 32-byte burst. Its nine geometries are the single-descriptor control and two-descriptor first cuts at 4, 28, 31, 32, 33, 36, 64, and 65 bytes. The 238,896-byte app-only image SHA-256 is `CA8BA505438066864399BB308B6C13CA0D923183CDC1A7DB10DBE453CF0F92ED`; its [build receipt](artifacts/s3-gdma-eof-geometry-1052-cutsweep-0.3.0.build.json) SHA-256 is `815EC696F81CB0824D6740056F29BB2F595C635DB3D5FC3ACD270C3FD469A862`.

S3-A/COM16 and S3-B/COM27 completed 108 copies: 66 PASS and 42 FAIL. SRAM passed 48/54; the six `[31,1021]` trials timed out before RX_DONE or EOF and left RX non-idle, with no raw descriptor bytes emitted. PSRAM passed 18/54: `[1052]`, `[32,1020]`, and `[64,988]` passed three times per board. The other six two-descriptor PSRAM cuts failed all 36 paired repeats.

In failed PSRAM captures, second-descriptor data repeatedly matches the zero-padded source buffer beginning at the next 32-byte boundary: offset 32 for first cuts 4, 28, and 31; offset 64 for 33 and 36; offset 96 for 65. The aligned 32- and 64-byte cuts pass end to end. All 96 corresponding available raw descriptor hashes match across boards. This is finite-copy evidence consistent with a 32-byte boundary relation under the configured burst, not an identified GDMA mechanism.

The [receipt-checked comparison](../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-cutsweep-20261204/physical-attempt01/derived-comparison/derived-comparison.md) SHA-256 is `4B7EFA1FBD7550D3EB3AC7A58FBC1D512657BC9FE2834D1E94D55B23D57337E5`; its [JSON comparison](../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-cutsweep-20261204/physical-attempt01/derived-comparison/derived-comparison.json) SHA-256 is `FA77D06E495954646EA4D344200CDB1E5B08250C869D8DACD513C688046B61AA`. Both boards restored app-only to the IQTEL2 radio-off baseline and passed final preflight; no RF path ran.

**Completed below:** the follow-up varied burst size across seven cuts and preserved raw descriptor bytes for each trial.

## Paired GDMA burst-size and descriptor-cut sweep — 2026-12-04

The radio-off [burst-sweep specimen](gdma-eof-geometry-1052-burst-sweep/) varied configured AHB-GDMA burst sizes of 16, 32, and 64 bytes across seven 1,052-byte partitions, internal-SRAM/PSRAM destinations, three repeats, and both boards. Its 238,912-byte app image has SHA-256 `707AA5761D1559EF4ABA2DA84F0FA8F8ADA626B90160F4EBB89A2EC3E61D58BC`; the [build receipt](artifacts/s3-gdma-eof-geometry-1052-burst-sweep-0.4.0.build.json) SHA-256 is `C0261697E63F4D9DEA7762870C85D3FEC230ADCAE8960917BD6F3955F8BF3CD9`.

The pair completed all 252 transfers. Every internal-SRAM transfer passed. Per board, PSRAM passed 15/21 trials at burst 16, 9/21 at burst 32, and 6/21 at burst 64; each pass/fail cell repeated consistently in three trials. The single-descriptor `[1052]` control passed for all burst settings. Across all failed PSRAM splits, the second descriptor's raw bytes associated with source-buffer content at the next configured burst boundary after the first cut. The 33-byte cut retained 11 sentinel bytes at burst 16 and 27 at burst 32. These are measured raw-byte associations, not a proven GDMA address, cache, or PSRAM mechanism. All 234 corresponding segment hashes match across S3-A/COM16 and S3-B/COM27.

Both boards were restored app-only to IQTEL2 radio-off baseline SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA` and passed final preflight. No Wi-Fi/PHY, RF receive, or transmission ran. The [receipt-checked comparison](../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-burst-sweep-20261204/physical-attempt01/derived-comparison.md) SHA-256 is `7297B7E8D62DFD5C7399427B498C51B6A39ED358BA7C294CE4C0F73E777A8D27`; the JSON comparison SHA-256 is `2E3E8BE71EB7D3DD1C9F0659D64B854B3E2680CB507F6942D45281B83975F455`. The machine receipt links per-board capture, candidate-flash, restore, and final-preflight receipts.

The focused burst/capture, prior-cut, raw-summary, and flash-enrollment tests pass 35/35. The build uses the entire 16 KiB IRAM region, so future ISR-resident additions need explicit size checks.

**Completed below:** the paired destination-phase sweep tested every legal aligned phase with matched SRAM controls and raw readback.

## Paired GDMA destination-phase sweep — 2026-12-04

The independently buildable radio-off [phase-sweep specimen](gdma-eof-geometry-1052-phase-sweep/) kept source, total transfer size, descriptor cut, configured burst, and terminal EOF fixed while varying each RX destination pointer within a 64-byte cache line. Because PSRAM RX alignment equals the configured burst, legal phases were 0/16/32/48 for burst 16, 0/32 for burst 32, and 0 only for burst 64. Cache maintenance covered each full 64-byte-aligned backing allocation; the firmware and host recorded and checked both allocation bases and DMA-visible pointers.

Both boards completed 210 trials each (420 total): 312 PASS, 108 target-reported FAIL, no inconclusive trials. All 105 SRAM transfers per board passed. PSRAM copy outcomes followed cut/burst combinations, not tested destination phase. On each board all 108/108 multi-phase raw-segment groups retained identical hashes across legal phases, and all 60/60 multi-phase trial groups had unchanged PASS/FAIL outcomes. The 54 raw groups and 30 trial groups at burst 64 have only one legal phase. All 378 corresponding raw segment hashes matched between boards.

The exact failure matrix is in the [phase-invariance comparison](../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-phase-sweep-20261204/physical-attempt01/derived-phase-invariance-v2/derived-comparison.md), which has SHA-256 `32F69D9DF6EB8D5D41BCDE60C208B370A89F4B74FE427A4BF27DB9B918810803`; its [JSON comparison](../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-phase-sweep-20261204/physical-attempt01/derived-phase-invariance-v2/derived-comparison.json) SHA-256 is `06C1597E42607AC5204A6B74D57CECF89E5D5D698923FB9223C1C702475DDC73`. The 239,504-byte app-only image SHA-256 is `566BE26727E264803A40855D31B2B7AB50F46C8F1287A6D52F09AE5BD8D93678`; its [build receipt](artifacts/s3-gdma-eof-geometry-1052-phase-sweep-0.5.0.build.json) SHA-256 is `DC0202928500A26EE94CE6CE1D1FDBA4D08690C3648B9D575B56C51AFB6BA01D`.

Both boards restored app-only to IQTEL2 radio-off baseline SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA` and passed final preflight. No RF path ran. Focused phase, burst-regression, and flash-enrollment validation passed 26/26 tests.

**Completed below:** the paired source-phase sweep varied the internal-SRAM TX pointer while holding destination phase at zero and retained full source-backing and raw RX bytes.

## Paired GDMA source-phase and descriptor-cut sweep — 2026-12-04

The radio-off [source-phase specimen](gdma-eof-geometry-1052-source-phase-sweep/) copied a fixed 1,052-byte payload from one internal-SRAM TX descriptor into one of five terminal-EOF RX geometries. It varied source pointer phase within a 64-byte aligned backing allocation (0/4/8/12, 0/8/16/24, or 0/16/32/48 bytes at configured bursts of 16/32/64 bytes), kept RX destination phase at zero, and tested SRAM/PSRAM destinations. The 240,064-byte app image SHA-256 is `AE1DF29C3A7EFC4B587D6B6D5047D485BF0A051684F26FBBE143D273AC6629DB`; its [build receipt](artifacts/s3-gdma-eof-geometry-1052-source-phase-sweep-0.6.0.build.json) SHA-256 is `3B950F83FCF6A9C5B92C6249950CDCACE4CAEB7E16A5DEE1022AA5EBD0CFEDA4`.

Both boards completed 360 transfers. Overall, 504 passed and 216 failed; all 360 SRAM-destination transfers passed, while PSRAM produced 144 passes and 216 failures. The result matrix was identical across boards and repeated three times for every source phase. Outcomes and raw segment hashes were invariant across all 180 matched four-phase families. Across 360 matched condition/repeat pairs, raw segment hashes, source-backing hashes, and result dispositions were identical between S3-A/COM16 and S3-B/COM27.

The PSRAM failures followed the same cut/burst combinations observed in the preceding burst and destination-phase sweeps. In every failing split, the second RX segment's bytes associate with the logical TX-payload offset at the next configured burst boundary after the first RX cut: `[28,1024]` maps to 32/32/64 at bursts 16/32/64; `[32,1020]` fails only at burst 64 and maps to 64; `[33,1019]` maps to 48/64/64; `[48,1004]` fails at bursts 32/64 and maps to 64. The association remained fixed in logical payload coordinates while the physical source address phase changed. This strengthens the measured burst-boundary association but does not identify the GDMA, cache, PSRAM, or silicon mechanism.

The [receipt-checked comparison](../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-source-phase-sweep-20261204/source-phase-comparison/derived-comparison.md) SHA-256 is `DF308BE070B228D14E70801B9AFC049D4E73499FDAAD7690D677F3A042B5AE52`; the [machine-readable comparison](../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-source-phase-sweep-20261204/source-phase-comparison/derived-comparison.json) SHA-256 is `F2B68C33E81BC0A63A40943A54CAABE7C0D74A762201B8A1C34558A054E5B781`. Both boards restored app-only to the IQTEL2 radio-off baseline and passed final preflight. No Wi-Fi/PHY, RF receive, or transmission path ran. Focused host and enrollment validation passed 21/21 tests.

**Completed below:** the pinned ESP-IDF cache-aligned split/stash helper was exercised directly, with raw body, stash, and merged-payload verification.

## Paired radio-off ESP-IDF cache-aligned RX split/stash — 2026-12-04

The independently buildable [cache-split specimen](gdma-eof-geometry-1052-idf-cache-split/) tested 1,052-byte memory-to-memory transfers at configured 16/32/64-byte bursts. Its pinned IDF helper produced a 1,024-byte PSRAM body and 28-byte internal-SRAM stash tail. Raw regions were captured before merge; the host separately checked the merged result.

The complete sequential board replication contains 108 validated trials: 90 PASS and 18 target-reported FAIL. S3-A and S3-B each completed 54 trials with the same 45 PASS/9 FAIL outcomes; all 54 cross-board condition/repeat pairs have matching raw segment hashes. The helper passed all 18 trials across both boards and all burst settings, producing identical 1,052-byte merged payload SHA-256 `9CB0C7D0C2C053E5F0B44650C6926DA0C2EAEAD49EBD777879AD39D1E5588738`. All single-descriptor PSRAM and all SRAM controls passed. The raw PSRAM `[28,1024]` control failed all 18 repeats.

In that failing raw PSRAM geometry, the first 28-byte segment matched the source. Segment 2 associated with source offset 32 at bursts 16/32, matching 1,020 bytes then ending in four zero-filled bytes; at burst 64 it associated with offset 64, matching 988 bytes and ending in 36 zero-filled bytes. This supports a burst-dependent byte discontinuity after a short PSRAM descriptor, without identifying its hardware mechanism. A raw all-PSRAM `[1024,28]` control remains outstanding, so the internal stash's contribution is not yet isolated from descriptor ordering.

The [receipt-checked sequential comparison](../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-idf-cache-split-20261204/paired-sequential-attempt05-S3-A-attempt06-S3-B/derived-comparison-sequential/derived-comparison.md) SHA-256 is `54125C9D982915C495C15B8BE1F80DE693CE6A5808464393113F92BA939170D6`; its JSON SHA-256 is `37E76A9EA86333051BE107831FB99B7BF587976FD8F30585C25229D268588DE5`. S3-A evidence is from physical-attempt05 and S3-B from physical-attempt06, performed sequentially with app-only candidate writes; the original incomplete S3-B attempt05 and other failed attempts remain preserved. Both boards were restored to the IQTEL2 radio-off baseline and passed final preflight. No Wi-Fi/PHY, RF receive, or transmission path ran.

The 242,704-byte app image SHA-256 is `3D7156604C9B1B989A324B5E3E34693B02DC8C921FE10FAC83963D0E88840A14`; the [build receipt](artifacts/s3-gdma-eof-geometry-1052-idf-cache-split-0.1.2.build.json) SHA-256 is `D08E4D745EF2C6F70052B61785BCB8090723DFC7CF7E809E39C1A1D705230C63`. Focused host and flash-enrollment tests passed 21/21. The image consumes all 16 KiB of IRAM.

**Completed below:** the same-base raw all-PSRAM `[1024,28]` control was compared with the IDF mixed-domain helper.

## Paired IDF split/stash versus same-base raw PSRAM tail control — 2026-12-04

The [v0.1.3 specimen](gdma-eof-geometry-1052-idf-cache-split-tail-control/) compared the IDF helper's 1,024-byte PSRAM body plus internal-SRAM tail stash with a raw all-PSRAM `[1024,28]` chain on the same persistent PSRAM allocation. At 16/32/64-byte configured bursts, three repeats per board, both arms passed every transfer. Their two segment hashes were identical across all 18 matched board/burst/repeat pairs, and the same-base checks passed in every pair.

The 126-trial matrix produced 108 PASS and 18 target FAIL; all failures remained PSRAM `[28,1024]` at each burst, while all SRAM and single-descriptor controls passed. All 63 cross-board raw hash and disposition pairs matched. The paired comparison reports exact image/build identities and app-only radio-off restoration. The v0.1.3 firmware used all 16 KiB of IRAM and did not initialize the radio or emit RF.

For this terminal 28-byte tail, direct all-PSRAM DMA returned identical bytes without the internal stash. This result does not explain why the 28-byte segment fails when it is nonterminal. See the [receipt-checked comparison](../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-idf-cache-split-tail-control-20261204/physical-attempt02/derived-comparison-v2/derived-comparison.md), [specimen instructions](gdma-eof-geometry-1052-idf-cache-split-tail-control/README.md), and [build receipt](artifacts/s3-gdma-eof-geometry-1052-idf-cache-split-tail-control-0.1.3.build.json).

**Completed below:** the shared-allocation gap control retained the failing `[28,1024]` PSRAM geometry and captured the aligned gap with full-allocation synchronization.

## Shared-allocation gap control for `[28,1024]` — 2026-12-04

The v0.1.4 radio-off specimen compared separate and shared-allocation `[28,1024]` descriptor chains at 16/32/64-byte bursts, with PSRAM and internal-SRAM controls. Each shared case placed the second segment at the next burst-aligned offset (32 bytes for bursts 16/32; 64 bytes for burst 64) and captured the complete inter-segment gap.

Both boards completed 81 trials each. The paired matrix produced 126 PASS and 36 target FAIL; all 81 cross-board condition/repeat pairs matched in raw segment hashes and disposition. Within the shared-versus-separate comparison, all 36 paired rows had identical outcomes and raw segment hashes. All PSRAM shared-gap cases failed and changed the gap canary (18/18), while all SRAM shared-gap controls passed and kept it intact (18/18).

In every PSRAM shared-gap capture, gap bytes equaled source-payload bytes `[28:offset]`; the second descriptor held the source-payload suffix beginning at `offset`, followed by zero padding to 1,024 bytes. This repeats the burst-alignment association with a captured spill region, but does not prove a GDMA/cache/PSRAM mechanism. Attempt02's original S3-A stored classification is retained: offline raw-record reanalysis corrected 12 trials affected by an analyzer phase assumption. Attempt01 remains as a preserved deployment failure where the candidate command table rejected the shared-gap commands.

The [receipt-checked derived comparison](../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-shared-gap-control-20261204/physical-attempt02/derived-comparison-v3/derived-comparison.md) SHA-256 is `3A9F5B13B88C45494477F0DA56C50BB4C3159A978D4B8362C8EAF190B421C241`; the JSON is in the same directory. Both boards restored app-only to radio-off IQTEL2 and passed final preflight. No Wi-Fi/PHY, RF, or streaming path ran.

**Completed below:** the fixed-extent destination-offset sweep ran burst 32 with second-segment offsets 32/64/96 and matched SRAM controls.

**Next:** hold the destination pointer at offset 64 and vary burst 16/32/64 with the first segment still 28 bytes.


## Fixed-extent destination-offset sweep — 2026-12-04

The [v0.2.1 standalone specimen](gdma-eof-geometry-1052-destination-offset-sweep/README.md) held shared PSRAM and SRAM backing allocations at 1,152 bytes and varied the second `[28,1024]` destination pointer among offsets 32/64/96 at burst 32. It retained separate-allocation and single-descriptor controls. S3-A/COM16 and S3-B/COM27 completed 60 copies: 36 PASS and 24 target FAIL. All 30 cross-board paired raw-hash/disposition rows matched; all 36 separate/shared matched pairs had the same result and raw hashes.

Every shared SRAM trial passed with an intact gap canary. Every shared PSRAM trial failed with a stable byte signature, unchanged across the destination offsets: the first four gap bytes were source payload `[28:32]`; segment 2 contained source payload `[32:1052]` plus four zero bytes. Remaining gap bytes at offsets 64/96 stayed canary. This strengthens the measured association with a 32-byte boundary after the first 28-byte segment, but does not locate its cause inside GDMA/cache handling. The [receipt-checked comparison](../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-destination-offset-sweep-20261204/physical-attempt02/derived-comparison-v4/derived-comparison.md) Markdown SHA-256 is `BE1C8B63EAEE1F8F509AE2D143C5FABCC66A48ADD306DF503F4620A86B5807A4`; its JSON SHA-256 is `43A2EB8A02C1F7677B59DD7DCB237E2C9B8C3F6D1641077375CDD50B954699C1`.

Both boards restored the app-only IQTEL2 radio-off baseline and passed final preflight. No RF path ran. Attempt01 remains preserved but is not combined because its backing-allocation size covaried with offset. **Completed below:** the follow-up held the second destination at offset 64 and varied burst 16/32/64 with matched SRAM controls.


## Fixed destination offset / GDMA burst sweep — 2026-12-04

The standalone [v0.1.0 specimen](gdma-eof-geometry-1052-fixed-offset-burst-sweep/README.md) held the second `[28,1024]` destination at offset 64 in a fixed 1,152-byte allocation and varied burst 16/32/64. Separate-allocation and single-descriptor controls ran in PSRAM and SRAM. S3-A/COM16 and S3-B/COM27 completed 108 trials: 72 PASS and 36 target FAIL. All SRAM and single-descriptor PSRAM conditions passed. Both separate and shared PSRAM `[28,1024]` failed at every burst. All 54 cross-board raw-hash/disposition pairs and all 36 within-board separate/shared raw-hash/disposition pairs matched.

The shared PSRAM byte transition followed configured burst size although destination offset remained fixed: source offset 32 at burst 16/32, and 64 at burst 64. At burst 16/32, the first four bytes of the gap matched source payload `[28:32]`, segment 2 matched `[32:1052]` plus four zeros, and the rest of the gap stayed canary. At burst 64, the 36-byte gap matched `[28:64]` and segment 2 matched `[64:1052]` plus 36 zeros. Shared SRAM controls passed and preserved the gap canary. This strengthens the measured burst association without identifying an internal DMA/cache/PSRAM mechanism.

The [receipt-checked comparison](../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-fixed-offset-burst-sweep-20261204/physical-attempt01/derived-comparison/derived-comparison.md) SHA-256 is `51D8DFA2160B0185302B2AFB940A3EA538F963D332F2C1BAAFAC47F9BF07869D`; its JSON SHA-256 is `F6389AB2C1D508CB3E88D061B753D86521AD040F56CC91A1FFDE4954594383F1`. Both boards restored app-only to the IQTEL2 radio-off baseline and passed final preflight. No RF path ran.

**Completed below:** the paired fixed-offset cut sweep varied the first descriptor length across the 32-byte boundary on both boards.

## Fixed-offset descriptor-cut sweep — 2026-12-04

The standalone [cut-sweep specimen](gdma-eof-geometry-1052-fixed-offset-cut-sweep/README.md) fixes burst at 32 bytes and shared segment-2 destination offset at 64, then sweeps first cuts 24/28/32/33/36/40. Both boards completed three repeats of the 26-condition matrix: 156 trials, 96 PASS and 60 target FAIL. SRAM passed every cell; PSRAM passed the single descriptor and aligned 32-byte split. All 78 cross-board paired condition/repeat rows matched in raw hashes and disposition, and all 72 separate/shared pairs matched.

For shared PSRAM failures, segment 2 associated with source offset 32 at cuts 24/28 and offset 64 at cuts 33/36/40. Cut 32 passed with an intact full gap canary. This is repeatable raw-byte evidence for this finite copy geometry; it does not identify the GDMA/cache/PSRAM mechanism.

The [derived comparison](../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-fixed-offset-cut-sweep-20261204/physical-attempt04/derived-comparison/derived-comparison.md) SHA-256 is `44DA814F489361F7CBC104BB013FF23C4E40F4C81F73B2D989082FEA5BFD210A`; JSON SHA-256 is `590EFF2C7BA5B144DCF149D2EA5049E879B50303582E988C941F607F196C4474`. The 245,488-byte app-only image SHA-256 is `054B55EB7AB00FDE1C502F3AF4BE27AD9AC4D7A4E9442CAA1AE301671FD8E1A9`; build receipt SHA-256 is `EF055B27512971C1E5689ABD6B64B487DA1E27D18DEAEA60BC9DD2B8205237CC`.

Attempts01/02 are retained as incomplete deployment/capture attempts; both boards were restored, and attempt02 modified only S3-A before restoration. Attempt03 is an S3-A one-repeat commissioning smoke and is not pooled. Attempt04 is the paired result. Both boards ended on the IQTEL2 radio-off baseline and passed final preflight; no RF path ran.

**Completed below:** the paired 29–34-byte microcut sweep resolved the tested outcomes and captured the remaining source-offset-64 tail signature.

## Paired GDMA boundary microcut — 2026-12-04

The independently buildable [boundary microcut specimen](gdma-eof-geometry-1052-boundary-microcut-sweep/README.md) swept first cuts 29–34 at burst 32 with the shared second destination fixed at offset 64. Attempt04 completed the paired three-repeat matrix on S3-A/COM16 and S3-B/COM27: 156 trials, 60 PASS and 96 target FAIL. All 78 cross-board dispositions matched; 60 byte-bearing pairs had matching raw hashes and 18 matching SRAM-timeout pairs had no bytes. Separate/shared outcomes matched 72/72; 54 byte-bearing pairs had matching raw hashes and 18 timeout pairs had no bytes.

The main discriminator is now precise: shared PSRAM cuts 29/30/31 fail with source offset 32 and the full predicted pattern; cut 32 passes with intact gap; cuts 33/34 fail with source offset candidate 64 but an incomplete segment signature. For cuts 33/34, all six trials per cut return 988 source-payload bytes, four zeros, then 27/26 untouched `0xA5` bytes. The captured source backing at indexes 1052–1055 is `7A FD 80 03`. Shared SRAM cuts 29–31 report target timeouts before callbacks/EOF and no bytes; cuts 32–34 pass. These finite memory-copy observations do not identify a hardware cause.

See the [corrected comparison](../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-boundary-microcut-sweep-20261204/physical-attempt04/derived-comparison-corrected/derived-comparison.md) and [attempt dispositions](../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-boundary-microcut-sweep-20261204/attempt-dispositions.md). The paired image SHA-256 is `7BA99B95B2A06B46048F93C304AB0D2C68DB44239C7A014750CD518DE54A4A3D`. Both boards restored app-only to the IQTEL2 radio-off baseline and passed final preflight; no RF path ran.

**Completed below:** the paired source-tail boundary check captured distinct backing bytes beyond the TX descriptor length on both boards.

## Paired source-tail boundary check — 2026-12-04

The standalone source-tail specimen changed only the internal-SRAM source backing after byte 1051 while holding the RX geometry, source payload, burst, destination offset, and allocation forms fixed. The 64-byte marker repeats D0..EF. All full 4 KiB source backing records were captured and checked.

The paired S3-A/COM16 and S3-B/COM27 matrix completed three repeats of 26 conditions: 156 trials, 60 PASS and 96 target FAIL. All 78 cross-board dispositions matched, and all 60 byte-bearing raw-segment hash pairs matched. Both boards restored app-only to the IQTEL2 radio-off baseline and passed final preflight.

The TX descriptor remained exactly 1,052 bytes, so the marker at source offsets 1052–1115 was not part of its declared transfer. Across 60 PSRAM split trials, 804 output positions aligned with the candidate source-tail span were inspected; none matched D0..EF. Cuts 29/30/31 showed zeros at these positions. Cuts 33/34 showed four zeros followed by untouched 0xA5 destination sentinels. This is evidence of no visible read beyond the declared TX extent, not evidence about bytes that were not transmitted.

The [authoritative v4 comparison](../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-source-tail-discriminator-20261204/physical-attempt01/derived-comparison-v4/derived-comparison.md) has Markdown SHA-256 5A2073123247FA1E4A2ED24814C91F3BB390FD34C93C14856AE5F1EBEB9105E7; its JSON SHA-256 is 900B54469DF0FEB2744858B9E44BCFC9F888B15ADBAEDB4C7C20DD842720084B. The candidate app SHA-256 is 754226840D39ED9652397BD50547BDECCC87A61F252032E16B30A7378E94A6DE; build-receipt SHA-256 is 00215D0F00B866D0D6443E8DE98D689EBE29CC52241E45B80395DF49338F4FF8. The [attempt ledger](../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-source-tail-discriminator-20261204/attempt-dispositions.md) preserves the commissioning smoke and paired capture separately.

Next hold the RX extent at 1,052 bytes and extend the TX descriptor only by the burst-rounding shortfall for PSRAM split cuts, with unchanged-length and SRAM controls. This tests whether deliberately transmitted continuation bytes fill the candidate span. It remains a finite radio-off DMA test, not RF acquisition or a mechanism proof.

**Completed below:** the paired TX-tail continuation delivered the exact patterned source bytes at the candidate source offsets while RX geometry stayed fixed.

## Paired GDMA TX-tail continuation — 2026-12-04

The standalone [tail-continuation specimen](gdma-eof-geometry-1052-tail-continuation/README.md) retained the 1,052-byte RX total and extended TX only for PSRAM two-descriptor cuts by the 32-byte rounding shortfall. It completed the S3-A smoke and the paired 156-trial matrix on S3-A/COM16 and S3-B/COM27. The paired disposition was 60 PASS and 96 target FAIL; all 78 cross-board dispositions and all 60 byte-bearing raw-segment hash pairs matched. Both boards restored app-only to the IQTEL2 baseline and passed final preflight.

In the 60 PSRAM split trials with nonzero extension, all 804 candidate-tail bytes and all 60 sequences matched the independent source fixture. This shows that explicitly extending the finite TX descriptor supplied the exact candidate source-tail span on both boards and all repeats. The target FAILs remain because those marker bytes exceed the logical 1,052-byte payload. The evidence supports the tested source-offset association; it does not identify a GDMA/cache/PSRAM mechanism and does not qualify RF acquisition.

The [receipt-checked v3 comparison](../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-continuation-20261204/physical-attempt01/derived-comparison-v3/derived-comparison.md) and [attempt ledger](../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-continuation-20261204/attempt-dispositions.md) retain hashes and per-board receipts. Candidate application SHA-256 is 35B65B39856AFFEA5A6BACB2154FC5E065B4B456C3001B7E8886C8C7F57B56F1. No RF or Wi-Fi/PHY path ran.

Next sweep TX extension length with a fixed 33-byte RX cut and destination layout, including zero extension and matched SRAM controls, to quantify how the visible candidate-tail span scales with the declared TX extent.

## Paired fixed-cut TX-extension dose sweep — 2026-12-05

The standalone [dose-sweep specimen](gdma-eof-geometry-1052-tail-dose-sweep/README.md) held the RX total at 1,052 bytes, the PSRAM split at 33/1,019, the shared second destination at offset 64, and configured burst at 32 bytes. Only the shared-PSRAM TX descriptor extension varied from 0 to 31 bytes; single-descriptor PSRAM, separate PSRAM cut-33, and separate/shared SRAM controls retained TX=1,052.

S3-A/COM16 and S3-B/COM27 each completed 108 physical trials. In all six trials at each extension e, the destination candidate positions at segment offset 988 contained exactly the ordered e-byte prefix of the D0..EF source marker beginning at source offset 1,052. At extension 31 the 31 scored positions were D0..EE. The suffix behavior also changed sharply: extensions 0–4 retained 0xA5 after zero fill up to the next four-byte boundary, while extensions 5–31 retained zeros after the marker prefix. This transition occurs between TX lengths 1,056 and 1,057. Its mechanism remains unknown. All shared-PSRAM dose conditions remained target FAIL; single-descriptor PSRAM and both SRAM controls passed all repeats, while separate-allocation PSRAM cut-33 failed all repeats. All 108 cross-board disposition pairs and byte-bearing segment hashes matched. The comparison preserves raw outputs and per-board flash, restore, and final-radio-off receipts.

The [receipt-checked comparison](../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-dose-sweep-20261205/physical-attempt01/derived-comparison-v2/dose-sweep-comparison.md) SHA-256 is 9A77975FA2013179CD8DB31A4A157252E4CE3B20B6B443F2E56316C09358E55B; the JSON SHA-256 is F2D9EFD4A3EECE6EA1694441DAFB44766A456EE3EE92B92D187CB7C3EAA63114. Candidate app SHA-256 is D4ED38D6E7EE00A79E70E155F5B51199CAFB7006FB91842388C2BE1A509979E7; build receipt SHA-256 is CE6E106F625A51C4558CE02D84EB672D063717A82A8FCADA2D9D40F4167F7670.

Both boards were restored app-only to IQTEL2 and passed final radio-off preflight. No Wi-Fi/PHY or RF operation occurred. Marker visibility and target payload integrity remain separate results; no DMA/cache/PSRAM/silicon mechanism is inferred.

**Next:** compare full-destination prefill patterns 0xA5 and 0x5A at TX extensions 0, 4, 5, and 31. Hold source, RX geometry, burst, and cache preparation fixed; counterbalance repetitions across both boards and retain every destination/gap byte. This tests whether the observed suffix follows the canary or remains zero.

## Paired GDMA destination-prefill crossover — 2026-12-05

The new standalone [prefill-crossover specimen](gdma-eof-geometry-1052-tail-prefill-crossover/README.md) kept the 1,052-byte RX total, cut 33/1,019, shared PSRAM destination offset 64, and burst 32 fixed. It crossed TX extensions 0/4/5/31 with full-allocation prefills 0xA5/0x5A, three repeats per condition on S3-A/COM16 and S3-B/COM27: 48 target trials total, all retaining target FAIL.

Every extension e showed exactly e bytes of the independent D0..EF marker at destination offset 1,052. The suffix follows either selected prefill at TX length 1,056 (extension 4: 27 canary bytes), but remains 26 zero bytes at TX length 1,057 (extension 5) under both canaries on both boards. Extension 0 shows four zeros followed by 27 canary bytes; extension 31 fills the 31-byte scored span. All 24 paired condition/repetition rows match across boards in both observed tail bytes and full-allocation SHA-256, with zero host validation issues.

The [comparison report](../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-prefill-crossover-20261205/physical-attempt01/derived-comparison/comparison.md) SHA-256 is 2FA429A8926A2F24D7D4BBC529A225720471BAE7B1C752E45C0FCDEFCC878555; the [JSON report](../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-prefill-crossover-20261205/physical-attempt01/derived-comparison/comparison.json) SHA-256 is 6F36831309E07C9D64962462A1AD9C4412E3FA7AD65035A0AE84B68BFAD95125. S3-A and S3-B raw capture hashes are 24D8161A97EAE5E518FB8A08049C5F02CBB934BAE3F817B872BBE12587A69595 and B9762E8EAAD78EC081EC4C557431EC18326DD37053F83BB9B744C086B048D3D8. Candidate image SHA-256 is B8843FDCE3BA15F45706BD01E30155F0E87A6A2609BB642743D21D2509B87792; build receipt SHA-256 is E9572457535C5F14D8B0CC4E9A003A1874043380E7EE222C2C93F4C0E996A913.

Both boards restored app-only to the IQTEL2 radio-off baseline and passed final preflight. No RF path ran. The observation does not distinguish active writes from cache visibility or another memory-path behavior. Next compare a CPU-only zero-write/cache-sync control, a no-DMA canary-readback control, and the DMA condition while capturing the full allocation.

## Paired destination-prefill controls — 2026-12-05

The standalone [prefill-controls specimen](gdma-eof-geometry-1052-tail-prefill-controls/README.md) compared DMA extensions 4/5, with full-destination prefill 0xA5/0x5A, against NO_DMA and CPU_ZERO controls. RX stayed at 1,052 bytes with cut 33/1,019, shared destination offset 64, burst 32, and a complete 1,152-byte PSRAM readback. S3-A and S3-B each completed 24 records. The DMA target disposition remained FAIL in all 24 DMA cells (12 per board); the no-DMA and CPU-zero controls passed (six of each per board).

The capture receipts’ original analyzer marked the control rows INCONCLUSIVE due to a host schema check that expected a prefill scalar on `gap` records. The raw gap bytes were correct; the corrected analyzer reprocessed the retained receipts offline. All 24 cross-board condition/repetition full-allocation hashes matched. NO_DMA retained the selected canary, CPU_ZERO wrote only offsets 1057–1082, DMA extension 4 followed the prefill, and DMA extension 5 showed zeros under both canaries. See the [corrected comparison](../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-prefill-controls-20261205/physical-attempt01/reanalysis/comparison.md) and [attempt ledger](../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-prefill-controls-20261205/physical-attempt01/attempt-dispositions.md).

Both S3 boards restored app-only to the IQTEL2 radio-off baseline and passed final radio-off preflight. No radio path ran. The observation narrows the byte-level behavior but does not resolve whether the DMA zero suffix is actively written or arises from cache/memory visibility.

## Paired destination-cache residency — 2026-12-05

The standalone [cache-residency specimen](gdma-eof-geometry-1052-cache-residency/README.md) added DMA_COLD and DMA_WARM arms plus matching NO_DMA_WARM and CPU_ZERO_WARM controls. Both S3 boards completed 24 runs each, and all 24 cross-board condition/repetition pairs matched. DMA target status remained FAIL in all 12 DMA runs per board; both control classes passed all six runs per board.

All DMA_WARM pre-M2C snapshots retained the prefilled 31-byte window, while post-M2C snapshots showed the five-byte source marker and 26 zero bytes. DMA_COLD pre-M2C snapshots already matched the post-M2C pattern. This measures a cache-residency effect in the CPU-visible view while preserving the unresolved suffix mechanism. Both boards restored to IQTEL2 radio-off and passed final preflight.

See the [paired report](../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-cache-residency-20261205/physical-attempt01/comparison.md). Next review the pinned cache-sync implementation and use this ordering to build a cache-safe receive-buffer handoff for SDR sample data.
