# S3 spool follow-up research — 2026-11-30

**Status:** initial sections record the offline review that motivated this work. A bounded receive-only timing comparison has since run; S3-A and S3-B are now on the qualified IQTEL2 baseline with radio off. No TX command was used.

## Best next experiment: internal USB queue capacity

The six-run pilot in [comparison-summary.json](../evidence/physical/auxiliary/s3-spool-20261130/comparison-summary.json) makes a queue-capacity sweep a more informative next step than simply repeating live-versus-spool captures.

In the failed live run, the IQTEL2 event log records drops at 4,133,523 µs and 4,379,324 µs. The attempted 1,052-byte frames arrived with 15,360 and 15,348 bytes already queued in a 16,384-byte ring, leaving less than one frame of free capacity. The run ultimately reached the full queue. The other two live runs had no drops but reached 15,900 and 14,716 bytes, so high-water alone does not predict failure.

Across the three streams, host framed goodput was 251,974–252,671 B/s. The receiver offered roughly 1.156 MB during a 4.5-second capture, about 256.9 kB/s. A simple rate-difference estimate implies roughly 18–22 kB of backlog over the finite capture. This is an inference from separate aggregate measurements, not a directly measured constant-rate deficit. A 32 KiB queue may absorb the finite excess; it cannot remedy a persistent transport rate below the source rate.

In pinned ESP-SDR `3ab3b65bb62f2d9427ee33c2c3b627427e729294`, `main/common/ring_capture.c` defines `TXQ_SIZE` as 16,384 bytes for S3. Under the telemetry build, the queue is allocated from internal 8-bit heap before radio startup. `txq_push` is atomic per frame; `txq_pump` attempts at most one 64-byte write per call. `main/common/ring_io.h` polls the USB Serial/JTAG low-level FIFO-writable flag, returns zero when not writable, and flushes each accepted packet.

The failed run logged 3,368,158 zero-write attempts from 3,386,189 pump calls, with 6,759 consecutive zero writes at most. The two zero-drop runs logged 3,364,754 / 3,382,822 and 3,365,005 / 3,383,071, with maxima of 688 and 518 consecutive zero writes. These counters show that FIFO-not-writable polling dominates call count; they do not measure the elapsed time or CPU share of those blocked bursts and do not prove the cause of the frame drops.

### Proposed controlled sweep

Add a constrained build-time/Kconfig capacity setting that retains 16 KiB as the default and permits the 32 KiB test variant. Build two receive-only images from the same pinned source and profile, differing only in queue capacity. Preserve the power-of-two ring invariant and IQS frame format. Use S3-B for both variants and leave S3-A on the qualified baseline. Predeclare ten captures per variant in balanced alternating order at 125 kcomplex pairs/s for 4.5 s. Treat the old six-run pilot as motivation, not as additional trials in this comparison.

Before RX, record internal free and largest blocks before and after queue allocation; establish an explicit internal-memory reserve and fail closed if it is not met. Keep the queue in internal RAM, DSP/FIR/DMA buffers in their existing locations, and the original linker guards. Record each queue occupancy and drop event, capture/late-work status, host-read timing, USB writable/zero-write counters, complete frame/sequence/sample indexes, CRCs, final drain and radio-off. Restore and verify the qualified baseline after the sweep. Any result remains descriptive finite-capture evidence; ten runs do not constitute a general reliability qualification.

If the 32 KiB variant does not improve the measured loss/occupancy behavior, or internal heap reserve is inadequate, retain the 16 KiB control and investigate pump cadence separately. Add elapsed duration of consecutive FIFO-not-writable bursts before trying pacing: a sleep or polling delay may reduce busy polling but can also reduce service opportunities and increase queue growth. Existing host-read gaps alone do not isolate the device-side scheduling cause.

## Later direction: faster finite spool

A separate 2-second, 250 kcomplex-pair/s, 8-bit spool is arithmetically within the current storage limit: 500,000 pairs require 977 whole IQS1 frames and about 1,027,356 framed bytes, below the 1,262,400-byte payload capacity. This is only a sizing estimate. The current command fixes 4.5 seconds and decimation 128; a faster profile needs a distinct bounded configuration and a fresh build, memory-admission, guard, CRC, safe-stop and physical-capture gate. A pass would show faster finite acquisition, not continuous host throughput or a calibrated RF sample clock.

## USB architecture limits

The current data path uses ESP-IDF's low-level USB Serial/JTAG FIFO API directly from the capture loop. The [ESP-IDF 5.5 USB Serial/JTAG guide](https://docs.espressif.com/projects/esp-idf/en/v5.5.1/esp32s3/api-guides/usb-serial-jtag-console.html) describes this controller as fixed-function, so it cannot itself be turned into USB Audio Class. ESP-IDF documents an interrupt-driven USB Serial/JTAG VFS mode in its [standard I/O guide](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32s3/api-guides/stdio.html), but the current low-level capture path does not use VFS; adopting another driver/pump is a separate timing-sensitive experiment. Do not assume the USB-OTG peripheral or its connector routing is available on these boards without verification.

## Evidence scope

The queue events and counters above are available in the [independent comparison summary](../evidence/physical/auxiliary/s3-spool-20261130/comparison-summary.json) and [failed-run telemetry receipt](../evidence/physical/auxiliary/s3-spool-20261130/comparison-01-stream/com27-iqs-telemetry-experiment.json). The pilot still supports only this narrow statement: finite spool capture completed 3/3 times without drops, while live streaming dropped two frames in one of three ambient runs. Comparative reliability remains **INCONCLUSIVE**.

## Physical follow-up — internal and hybrid queue sweep

The follow-up experiment completed ten 4.5-second captures per profile on S3-B / COM27, using the same host, 2.412 GHz channel, 125 kcomplex-pair/s configured IQS stream, 8-bit I/Q, native USB Serial/JTAG, and exact per-image build receipts. The [gzip-verified 20-run summary](../evidence/physical/auxiliary/s3-txq-sweep-20261130/comparison-summary-gzip-verified.json) rechecks IQS and IQTEL2 hashes, the uncompressed host-read-trace SHA values after lossless decompression, frame/drop counters, full queue drain and radio-off checks. The [compression manifest](../evidence/physical/auxiliary/s3-txq-sweep-20261130/host-trace-compression-manifest.json) records both storage and original trace identities.

| Profile | Zero-drop captures | Drops | Queue high-water | Framed host goodput |
|---|---:|---:|---:|---:|
| 16 KiB internal-only | 4/10 | 9 frames in 6 runs | 14,770–16,380 B | 251.9–252.6 kB/s |
| 32 KiB hybrid (16 KiB internal + 16 KiB PSRAM) | 10/10 | 0 | 13,816–20,016 B | 251.8–252.9 kB/s |

Hybrid high-water exceeded 16,384 bytes in 8/10 runs, so the spill segment held live queue contents in the physical experiment. Host goodput ranges overlap; the observed change is fewer drops from burst capacity, not increased steady transport rate. This is **PROMISING but INCONCLUSIVE for general reliability**: ten captures on one S3 board and one host are not a population qualification or an RF quality comparison. No calibrated source was used and no TX occurred.

The 32 KiB internal-only r5 attempt was fail-closed after Wi-Fi startup. It observed 16,572 bytes free internal heap against the 20,480-byte reserve (largest block 7,680 bytes, above its 4,096-byte floor); no receiver sampling or I/Q capture began. Wi-Fi was torn down, RXIDLE returned, and SAFEINFO passed. The [interpretation sidecar](../evidence/physical/auxiliary/s3-txq-sweep-20261130/pilot-txq32768-r5-run01/interpretation.json) clarifies the original host receipt's overly broad pre-RX label.

The hybrid r6 implementation keeps the first 16 KiB queue segment in internal RAM and allocates the second segment explicitly with `MALLOC_CAP_SPIRAM`. ESP-IDF documents PSRAM as allocator-managed memory with cache restrictions and application responsibility for coordinating access; the S3 queue uses CPU accesses rather than DMA, and no flash writes occurred during captures ([ESP-IDF 5.5 external RAM guide](https://docs.espressif.com/projects/esp-idf/en/release-v5.5/esp32s3/api-guides/external-ram.html)). The ten physical runs had no CRC, sequence, sample-index, gap-flag or drop-flag errors in the hybrid stream, which is bounded empirical evidence for this use, not proof of indefinite stability.

Exact hybrid candidate: [r6 app](../specimens/s3-spool/artifacts/esp-sdr-iqs-spool-quad-psram-txq32768-hybrid-r6-0.1.0.bin), SHA-256 `27022C8CC87A9B8F18462639F94762FE3B66001CA0EE7CD120D61CB16FBDF256`; [build receipt](../specimens/s3-spool/artifacts/psram-spool-build-receipt-txq32768-hybrid-r6.json); [source patch](../specimens/s3-rabbit-hole/patches/safe-rx-quad-psram-spool-txq-hybrid-r6.patch). A separate-output deterministic rebuild reproduced the image hash. S3-B was then restored to the qualified baseline and both S3 boards passed enrolled read-only preflight in [the sweep evidence directory](../evidence/physical/auxiliary/s3-txq-sweep-20261130/).

## Measured queue-pump timing comparison — 2026-11-30

Four crossover captures per profile compared r6 (IQTEL2; no extra timing samples) with r8 (IQTEL3; added cycle sampling) on S3-B / COM27. Both used the 32 KiB hybrid queue (16 KiB internal + 16 KiB PSRAM), same host, fixed receive configuration and 4.5-second duration. All eight runs passed with zero frame drops, CRC errors, sequence gaps or sample-index gaps; startup and teardown SAFEINFO checks passed.

Median framed host goodput was 252,236 B/s for r6 and 251,995 B/s for r8, a -0.095% change. Median queue high-water rose from 16,874 to 18,046 bytes. Median nonempty pump calls fell from 3,355,730 to 2,887,122 (-13.96%); host read-call counts remained exactly 4,406 per run in both profiles. Binary `read()` calls averaged 265.7 returned bytes, including frame prefixes, headers, payloads, CRCs and telemetry reads; those are pyserial calls, not USB packet sizes. Added instrumentation thus measurably perturbed pump-loop activity in this test, while finite-stream goodput changed little and all four r8 runs remained lossless. Four repeats on one board and host do not produce a general overhead or reliability estimate.

The r8 clock report was 240 MHz. Its mean sampled pump span was 79.8 cycles per nonempty call, with about 0.96 s accumulated per 4.5-second run. The end sample occurs before timing histogram/counter updates, so the accumulated span omits part of the measurement overhead. The median of each run's maximum first-failed-FIFO-attempt to next-accepted-write interval was 5.159 ms, with a 4.988–5.276 ms range. These intervals include time between pump calls and are not continuous FIFO-full durations. About half of recorded intervals exceeded 64,000 cycles (267 us at the reported clock).

See the [specimen results](../specimens/s3-spool/README.md#queue-pump-timing-comparison--2026-11-30), [analysis JSON](../evidence/physical/auxiliary/s3-txq-timing-r8-20261130/timing-sweep-analysis.json), and [raw run receipts and artifacts](../evidence/physical/auxiliary/s3-txq-timing-r8-20261130/). The initial r7 image lacked the timing capability in the spool `CAPS` response. The host correctly refused before issuing `RX`; [the preflight abort receipt](../evidence/physical/auxiliary/s3-txq-timing-20261130/r7-preflight-abort.json) and baseline restoration remain preserved separately.

## Spool-shaped PSRAM copy crossover

The spool results verify data integrity but do not time PSRAM append copies.
The first radio-disabled three-path comparison was implemented on S3-B with
the same quad-PSRAM configuration: per-frame CPU `memcpy` into PSRAM;
per-frame AHB GDMA `esp_async_memcpy` with bursts disabled; and CPU staging of
eight complete 1,052-byte frames followed by one 8,416-byte AHB GDMA copy with
32-byte bursts. The final spool shape is 1,098 full 1,052-byte frames plus one
908-byte frame, 1,156,004 bytes total. Two full frames plus the final frame
make a 3,012-byte CPU-copied tail for the batched path.

Frame size matters: 1,052 modulo 32 is 28, so consecutive frame starts rotate
through 32-byte alignment; an individual frame cannot use 32-byte data bursts.
Eight frames total 8,416 bytes, divisible by 32. The test uses internal source
and staging buffers, a 32-byte-aligned PSRAM destination with guards,
deterministic input, full destination CRC/content verification and rotated
trial order. Console output is outside measured sections. Each async DMA request
is awaited, so these are serialized end-to-end timings, not queued or overlapped
DMA throughput.

### Initial physical outcome — 2026-11-30

The first complete trial passed content, CRC and guard checks on all three
paths. Its single observation measured 7.802 MB/s for CPU frame copies,
6.669 MB/s for per-frame DMA, and 12.704 MB/s for staged eight-frame DMA. These
are preliminary readings only; there is no repetition supporting a crossover
claim.

In the next repetition the per-frame GDMA path accepted zero-based operation
index 657 (the 658th transfer; 1,052 B to PSRAM destination offset 691,164),
but no application completion callback or semaphore signal was observed within
five seconds. The application callback count stayed at 1,893 and semaphore-
give failures at zero. ESP-IDF's async memcpy helper returns success after its
queue/start request; it does not expose raw GDMA EOF or descriptor status through
its public handle, so the hardware completion/error state remains unknown. This
was not a host parser or rejected-alignment error. The firmware retained
DMA-owned buffers and reset instead of freeing memory while the transaction
might still be active. The
enrolled app-only IQTEL2 baseline was restored and radio-off verification passed.

The [attempt 03 receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261130-attempt03/copy-benchmark.json)
retains the partial timing data, and [attempt 04](../evidence/physical/auxiliary/s3-psram-copybench-20261130-attempt04/copy-benchmark.json)
adds the transfer index, destination offset and callback counters. Attempts 01
and 02 are preserved parser failures with zero benchmark trials. All four
attempts have passing app-only baseline-restoration receipts. The exact 0.1
firmware images and build receipts used in attempts 03 and 04 are retained beside
their receipts.

### Isolated follow-up

Firmware 0.2 keeps one GDMA handle installed per mode. The two-run `frame-repeat`
mode reproduced the failure on its second full-spool copy; the first per-frame
copy passed at 6.670 MB/s. This demonstrates that the timeout does not require a
second DMA handle or mode transition. No callback diagnostics were added to this
isolated image, so the specific failing frame/callback state is unknown.

The independent `cpu-batch` mode completed twelve balanced trials of each path.
All 24 trials passed complete data comparison, CRC32 (`76505282`), guard and
radio-state checks. Median elapsed time was 148,159 us for CPU frame copies and
91,013 us for eight-frame staged AHB GDMA. Median throughput was 7.802 MB/s CPU
and 12.702 MB/s batched DMA, a 1.63x result in this serialized memory benchmark.
The batched path used 137 GDMA operations plus a 3,012-byte CPU tail. It is
specific to this board, firmware, IDF build and test shape; it is not live-RX,
queued-DMA, sample-rate or capture-loop evidence. Startup and teardown
SAFEINFO passed, and the enrolled IQTEL2 baseline was restored after both
physical modes.

The v0.3 isolated `frame-repeat` run passed its first complete DMA copy at
6.636 MB/s, then reproduced the second-copy timeout at trial 1, zero-based
operation index 657 (the 658th transfer), destination offset 691,164, length
1,052 bytes. At timeout the application completion callback count was 1,756:
1,099 callbacks from trial 0 plus 657 from trial 1. The failed request produced
no application callback, and semaphore-give failures remained zero. This
matches the operation index and destination offset in attempt 04's mixed-path
run. The evidence now repeats at the same point in two firmware versions; raw
GDMA EOF/descriptor status remains unknown. The new failure-only diagnostic
image and build receipt are retained with the [v0.3 run receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-repeat-v0.3/copy-benchmark.json).
Its SHA-256 is
`3CD7857D3D5B0D937C3E38D4FA4912E76C6E812133D91C19F17808935D79307F`.
App-only baseline restore and post-flash radio-off verification passed.

### Destination mapping and handle-lifetime follow-up

The v0.4 and v0.5 runs changed only the second spool's destination mapping
while retaining the no-burst DMA handle. In v0.4, the sequential first spool
passed at 6.626 MB/s; the factor-5 permuted spool timed out at operation 649,
destination offset 1,103,548, with 1,748 application callbacks and no
semaphore-give failures. That permutation reached and successfully wrote the
previously implicated destination slot 657 at operation 351. In v0.5, the
sequential spool passed at 6.625 MB/s; factor-7 permutation timed out at
operation 643, source offset 3,156 and destination offset 114,668, after
1,742 callbacks. Both sampled internal heap series stayed at 295,784 free
bytes / 245,760 largest block after the first operation. These results weaken
a fixed PSRAM destination and a simple monotonic heap-loss explanation. They
still do not expose raw GDMA completion status.

The v0.6 experiment copied two identical sequential spools, uninstalling and
reinstalling the no-burst handle between them. Both full 1,156,004-byte copies
passed the independent content comparison, CRC32 `76505282`, guards and
radio-off checks: 6.625310 MB/s and 6.627703 MB/s. Reinstallation took 424 us;
the reported internal heap after installation was 295,968 free bytes with a
245,760-byte largest block. Heap samples during both copies settled at 295,784
free bytes / 245,760 largest block. S3-B was app-only restored to IQTEL2 and
the radio-off startup state was verified. Exact image SHA-256 is
`98B658C1B063AD9FE0CC3D0F704465CC388F31780BDBF5CDAFEDE2D407CB8AA6`; the
[v0.6 evidence directory](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-reinstall-v0.6/)
contains the image, build and restore receipts, and measurements.

This pass after handle reinstall is consistent with per-handle transaction
state or lifetime being involved, but it does not prove that reinstall is the
cause: there was no unchanged-handle control in the same v0.6 run, and raw
GDMA EOF/descriptor status remains unavailable from the public async-copy
wrapper. Review of the pinned IDF implementation found that a backlog-1 handle
reuses one transaction object and frees/rebuilds its descriptor lists and
cache-alignment stash for each transfer. Its receive-EOF wrapper discards the
raw event flags, and the helper does not register descriptor-error or TX
callbacks. This is a plausible lifecycle/telemetry lead, not a demonstrated
failure mechanism. Internal heap samples were flat after a small initial
184-byte change, which argues against a simple cumulative leak but cannot
exclude transient allocator or descriptor-state faults.

The v0.7 test retained one handle with `backlog=2` for up to four sequential
full-spool copies, waiting after every transfer. The pinned driver's idle queue
rotates T0/T1 for serialized requests. Its first spool passed all checks at
6.648592 MB/s with 1,099 application callbacks. The second spool timed out at
local operation 657 (zero-based), source offset 17,884 and destination offset
691,164, after 1,756 cumulative callbacks; there were no semaphore-give
failures. At that point each transaction object had completed 878 transfers.
The raw error object includes the current-spool heap samples, which remained at
295,536 free internal bytes / 245,760 largest block after operation 128. Setup
reported 295,904 free bytes after handle installation. S3-B was restored
app-only to the IQTEL2 baseline and radio-off verification passed.

This result weakens a strict per-transaction reuse threshold near 1,750 and
supports shared-handle/channel or global transaction-age/phase effects: the
failure again followed about 1,750 total callbacks despite alternating two
transaction objects. It does not distinguish these shared effects, prove a
DMA hardware error, or rule out an alignment interaction. The failure returned
to the sequential frame's familiar source/destination offsets even though the
permutation runs failed at different destinations. The raw GDMA EOF/descriptor
state remains unknown. The 193,648-byte v0.7 image SHA-256 is
`DAA7E999FE42A47FF308B77F2090DA97CFCA63FBED22CE8FFE575F6FAB30A69A`; the
[v0.7 evidence directory](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v0.7/)
retains firmware, build, flash, timeout and restore receipts.

The v0.8 specimen added callback and async-copy FSM accounting to the pinned
async-GDMA driver. It retained the same radio-off workload and failed at the
same second-spool operation 657 after 1,756 callbacks. Its raw GDMA register
bits were not exposed. See the [v0.8 run](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v0.8-gdma-diag/)
and [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-0.8.0-gdma-diag.json).

### Raw status follow-up

The v0.9 instrument preserved the ISR raw/masked status for EOF and descriptor
callbacks, counted per-IRQ EOF/error overlap and sampled pending status from
task context. The same timeout recurred on enrolled S3-B/COM27 at zero-based
operation 657 (the 658th transfer), source offset 17,884, destination offset
691,164, after 1,756 application callbacks. The RX/TX start attempt counts were
1,757 with zero reported start failures; semaphore-give failures were zero;
the async-copy FSM snapshot was `RUN` (3).

On the ESP32-S3, `RX_DESC_ERROR` is bit 3 and `RX_SUC_EOF` is bit 1 in the
pinned GDMA header. The last captured RX EOF and descriptor-error interrupt
snapshots each had raw mask `0x2B` and masked mask `0x0A`, which contain both
bits. Across the run, 1,537 RX EOF callback snapshots had both bits set, out of
1,756 normal EOF callbacks. The task-time pending samples at timeout were RX
raw/masked `0x21/0x00` and TX `0x09/0x00`; these are race-tolerant status reads,
not a historical interrupt record or coherent freeze-frame. This confirms the
descriptor-error bit was set during many completed RX events, but does not
identify why a later operation stopped before producing its application
completion callback.

The host result is `FAIL` because no complete trial integrity result exists;
`copy_integrity_result` is `NOT-RUN` and `gdma_diagnostic_status` is
`INCONCLUSIVE`. The firmware reported radio uninitialized. The wrapper restored
the qualified IQTEL2 baseline app-only and verified `SAFEINFO radio=off`.
Exact v0.9 image SHA-256 is
`813806E99211DD4613ECD7D2F80687602BBDED411E15D1281D4DB336894CECFD`. The
[retry evidence](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v0.9-gdma-raw-status-retry1/)
contains its image, build, flash, timeout and restore receipts. An earlier
preflight attempt is retained separately; it failed argument parsing before
the candidate reached the device and also verified baseline restoration.

### Next discriminating experiment

The strongest remaining lead is a shared GDMA channel/descriptor-phase or
engine-state stall. Destination permutations, stable internal-heap samples and
backlog 2 weaken a fixed destination, simple cumulative heap loss and a strict
per-transaction-object reuse threshold. The one successful v0.6 handle-reinstall
run is consistent with per-handle state involvement but is not a controlled
causal test.

The v1.0.0 radio-off freeze-frame image (198,016 bytes, SHA-256
`6C759F8D5E76E64E7DF8F3725ADF45BAF91229F2306810EA55F694CC51A7DC1B`) was
app-only written and verified on S3-B, but post-flash status verification did
not receive `CAPS`; the benchmark was `NOT-RUN`. The wrapper restored the
qualified IQTEL2 baseline and verified `SAFEINFO radio=off`. See the
[install failure receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v1.0-gdma-freeze-frame/candidate-install-failure.json)
and [baseline restore receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v1.0-gdma-freeze-frame/restore-S3-B-baseline.json).

R&D review found that the v1.0.0 freeze-frame getter read the driver's active
transaction pointer without its spin lock. v1.0.1 synchronizes pointer
publication, snapshot copying and completion/idle-pool reuse. It is built from
the same pinned IDF; its 198,160-byte image has SHA-256
`B0C4995F5A779D71150524DFECC5A485E653E0730F5E6E2DA47A8FC01BC9B74C` and a
[build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-1.0.1-gdma-freeze-frame.json).
Two early post-flash checks received `SAFEINFO` and `VERSION` but no `CAPS`;
both wrapper runs restored the baseline and verified radio off. The failed
attempts are preserved in [v1.0.0 evidence](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v1.0-gdma-freeze-frame/)
and [v1.0.1 CAPS-probe evidence](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v1.0.1-caps-probe1/).
The flasher was then aligned with the benchmark runner's actual `SAFEINFO` +
`INFO` startup exchange; it verifies the exact profile, `radio_initialized=false`,
and 2 MiB PSRAM before accepting the copybench image.

The v1.0.1 radio-off physical benchmark reproduced the stall at trial 1,
operation 657 (`dma_frame`), source offset 17,884, destination offset 691,164,
after 1,756 application callbacks and a 5 s wait. Host status is `FAIL`, copy
integrity `NOT-RUN`, and GDMA diagnosis `INCONCLUSIVE`; exact evidence is in the
[v1.0.1 physical run](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v1.0.1-info-verify1/).
The wrapper restored IQTEL2 and verified `SAFEINFO radio=off`.

Both RX/TX mount results and all 1,757 start calls reported `ESP_OK`; neither
channel's start-failure count increased. The application callback and normal
RX EOF counts were 1,756; TX EOF was also 1,756, with zero TX descriptor-error
callbacks. At timeout the FSM remained `RUN`. RX's current head was
`0x3FCED490`, its prefetched cursor `0x3FCED4B4`, and its descriptor FSM was not
parked. TX's head was `0x3FCED468`, its prefetched cursor read as zero, and its
descriptor FSM was parked. Those TX values were identical after the successful
first spool, so they do not distinguish the timeout. RX's timeout snapshot did
differ from the successful end-of-spool snapshot, but its cursor is a prefetch
pointer, not a progress counter, and the read is not coherent. RX/TX pending
raw/masked samples were `0x21/0x00` and `0x09/0x00`; RX EOF and descriptor-error
snapshots co-occurred (`0x2B/0x0A`) in 1,537 of 1,756 callbacks. No single
snapshot field establishes which side caused the stall.

The v1.1.0 aligned PSRAM screen completed 2,048 serialized 1,024-byte copies
from aligned internal addresses into a guarded 32 KiB PSRAM ring. Copy
integrity passed: all callbacks arrived, the ring matched byte-for-byte, guards
were intact and host CRC32 was `1193C5A9`. One physical run took 343,028 us
(6,113,646 B/s); per-copy completion latency p50/p95/max was 40,128 / 40,155 /
119,964 CPU cycles. The image, setup and exact trial are in the
[v1.1.0 physical evidence](../evidence/physical/auxiliary/s3-psram-copybench-20261130-aligned-psram-v1.1.0-aligned-psram/).

The instrumented disposition is `INCONCLUSIVE`: RX normal EOF=2,048 and RX
descriptor errors=2,048 with zero co-occurrences; last EOF raw/masked was
`0x23/0x02`, while the separate descriptor-error sample was `0x08/0x08`. TX
EOF=2,048, TX descriptor errors=0, and start failures=0. The receipt lacks
per-operation event times and faulting descriptor addresses, so it cannot
establish whether the descriptor error occurred before or after a given app
completion.

The pinned driver mounts RX as three possible cache-aligned buffers. In the
aligned body-only case, its final nonempty descriptor points to the next
CPU-owned spare; mounting the empty tail clears that spare. In the old
unaligned case, three segments are populated and the final segment points at a
different spare slot. This is a concrete link-list hypothesis, not proof of
hardware traversal or the stall cause.

The matched v1.1.0 default-link control repeated the original timeout on
S3-B/COM27 at operation 657 (source offset 17,884; destination offset 691,164),
after 1,756 application completions and 1,757 RX/TX start attempts. RX normal
EOF and descriptor-error counts were both 1,756; TX EOF was 1,756; RX EOF and
descriptor-error samples co-occurred in 1,537 callbacks. See the
[default-link control receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v1.1.0-aligned-psram/copy-benchmark.json).

The v1.2.0 arm changes only the final link on the last nonempty RX mount to
`GDMA_FINAL_LINK_TO_NULL`; the four-spool workload, buffers, pattern, one
backlog-2 no-burst handle, TX links, EOF flags, owner checks and 5 s timeout
remain fixed. It timed out at the same operation after 1,756 callbacks and
1,757 starts per channel. RX EOF=1,756 and TX EOF=1,756, while RX descriptor
errors fell from 1,756 to zero; TX descriptor errors and start failures
remained zero. The incomplete spool's data integrity is `NOT-RUN`. The
[RX-null run receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v1.2.0-rx-null-termination/copy-benchmark.json)
records the `FAIL` timeout; its
[restore receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v1.2.0-rx-null-termination/restore-S3-B-baseline.json)
confirms COM27/S3-B was restored app-only to IQTEL2 with radio off.

The v1.3.0 RX-null live-register run repeated the operation 657 timeout after
1,756 callbacks and 1,757 successful starts on both channels. Software mount
geometry gives expected EOF descriptors TX=`0x3FCEBF80` (one descriptor) and
RX=`0x3FCEBFC0` (three 12-byte descriptors from head `0x3FCEBFA8`). Before
start 1,757 and at timeout, hardware EOF latches stayed RX success/error
`0x3FCEC06C/0x00000000` and TX `0x3FCEC038`; neither latch held the current
transfer's expected EOF address. The last completed transfer's ISR EOF
addresses were also `0x3FCEC06C/0x3FCEC038`.

At timeout the enabled interrupt masks were RX/TX `0x0E/0x06`, while pending
raw/masked statuses were RX `0x21/0x00` and TX `0x09/0x00`. TX raw `0x09`
was already present before start, so it is not a new enabled EOF/error event.
Register byte counts showed nonzero data at every FIFO level: RX
L1/L2/L3=20/16/16 bytes, TX=16/16/16. The same v1.3 image passed the aligned
PSRAM screen with 2,048 callbacks, CRC `1193C5A9`, zero descriptor errors and
zero final FIFO counts. This supports a buffered AHB data-path stall before
normal EOF; it does not show how many bytes reached PSRAM or which channel
stopped first. The aligned run's EOF latches repeated across later successful
transfers, so equality of pre-start and later latch values alone is not
decisive without comparing against the expected current EOF address.

See the [v1.3 timeout receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v1.3.0-rx-null-live-status/copy-benchmark.json),
[aligned-screen receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261130-aligned-psram-v1.3.0-rx-null-live-status/copy-benchmark.json)
and [restore receipts](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v1.3.0-rx-null-live-status/restore-S3-B-baseline.json).
Both runs were on S3-B/COM27, sent no RF command, and restored app-only to
IQTEL2 with radio off.

Next read the S3 group-level external-memory-reject raw/status/address
registers at timeout without clearing them. Treat them as relevant only if
the recorded reject channel matches active RX or TX. If no matching reject
explains the stall, add a bounded sequence-correlated ISR/task trace around
start 1,757 and dump it only after timeout. Do not inspect mutable descriptor
memory while DMA may own it. Destination+28 remains deferred because it
changes cache split, stash/merge work and descriptor geometry at once.

- RX/TX descriptor-FSM idle/park bits and prefetched descriptor cursors.
- Current transaction RX/TX descriptor-list head addresses.
- RX/TX `gdma_link_mount_buffers()` return codes, which the pinned wrapper
  currently ignores.

These are read-only, best-effort snapshots. Do not stop DMA or inspect mutable
descriptor words while hardware may own them. The earlier successful spool
showed that TX parked/cursor-zero is normal after completion in this setup; the
remaining snapshot fields add context but do not alone identify a cause. The
run remains radio-off and USB-only.

See [CPU/batch results and exact firmware](../evidence/physical/auxiliary/s3-psram-copybench-20261130-cpu-batch/),
[frame-repeat outcome](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-repeat/),
the per-frame DMA failure diagnostics in [attempt 04](../evidence/physical/auxiliary/s3-psram-copybench-20261130-attempt04/copy-benchmark.json),
the [v0.4 factor-5 permutation](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-permute-v0.4/copy-benchmark.json),
the [v0.5 factor-7 permutation](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-permute-v0.5/copy-benchmark.json),
the [v0.6 handle-reinstall pass](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-reinstall-v0.6/copy-benchmark.json),
and the [v0.7 backlog-2 failure](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v0.7/copy-benchmark.json).
A clean memory-copy result still would not demonstrate DMA improvement in the
capture path; receiver-loop integration requires separate timing and reliability
work.

Pinned primary references are the IDF 5.5.5
[AHB-GDMA async memcpy test](https://github.com/espressif/esp-idf/blob/b774170ff46c393eeb5e495ea37936038d3f4f4f/components/esp_hw_support/test_apps/dma/main/test_async_memcpy.c),
[GDMA implementation](https://github.com/espressif/esp-idf/blob/b774170ff46c393eeb5e495ea37936038d3f4f4f/components/esp_hw_support/dma/async_memcpy_gdma.c),
and [external RAM guidance](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32s3/api-guides/external-ram.html).
The vendor example demonstrates API feasibility, not performance on this board.
This test remains a radio-off memory-copy benchmark, not evidence of live
receiver benefit; CPU cache writes may beat DMA for short chunks and PSRAM DMA
bandwidth is limited.

Afterward, benchmark ESP-IDF's `usb_serial_jtag_write_bytes()` separately with
RX stopped. Use deterministic data and the same host read policy; measure
driver-ring admission separately from host receipt/drain. The interrupt-driven
driver ISR cannot drain its TX ring inside the current interrupt-masked live
capture loop, so this is a separate post-capture transfer path, not an
equivalent live-pump replacement. Keep VFS/stdio as a separate experiment.

## Destination-layout controls (1 December 2026)

The v1.4 external-memory reject monitor recorded a clear raw flag. Both the
original-layout backlog-2 v1.4 arm and backlog-1 v1.5 arm passed the first
1,099-copy spool, then timed out at operation 657 of trial 1 after 1,756
callbacks. Mounts and starts returned success. This does not support an
EXTMEM permission rejection or backlog-depth explanation; see the [v1.4](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v1.4.0-rx-null-extmem-status/copy-benchmark.json)
and [v1.5](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog1-v1.5.0-rx-null-extmem-backlog-control/copy-benchmark.json)
receipts.

The v1.6 1,056-byte-stride phase-0 control passed all four trials (4,396
copies), CRC32 76505282, contents and guards. RX/TX EOF counts matched
callbacks; descriptor/start errors and EXTMEM rejects were zero. Measured
throughput was 6.229–6.236 MB/s. The [202,064-byte image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-1.6.0-rx-null-extmem-aligned-destination-control.bin)
has SHA-256 BBE0FFE5DA28AA7F96978D6677F9EC9E409584C4CCB462997594AC540A2FE044.

The v1.7 phase-28 run's payload passed, but its guard result was invalid: the
checker read 60 trailing bytes although only 32 were allocated, an out-of-bounds
read of 28 bytes. Do not treat this as device-side guard corruption. v1.8
corrected the prefix/trailing checks and passed four fixed-phase-28 trials
(4,396 copies), CRC32 76505282, zero data/canary errors, matching callback and
RX/TX EOF counts, zero descriptor/start errors, and zero EXTMEM rejects.
Throughput was 6.204–6.210 MB/s. The [v1.8 image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-1.8.0-rx-null-extmem-phase28-guard-control.bin)
is 202,576 bytes, SHA-256 B6B63E4DFD7BEF883660A2ADAB4F52FD365EA2A8DFE07AB00078F59DB6367581.

The v1.9 phase-cycling control used stride 1,084 (=1,052+32), keeping the
original source offsets, lengths, backlog and destination phase sequence while
leaving 32-byte zero gaps between full frames. Trial 0 passed CRC and all
canary/gap checks. Trial 1 timed out again at operation 657 (source offset
17,884; destination offset 712,188) after 1,756 callbacks. There were 1,757
successful starts per channel, successful mounts, no descriptor errors and no
EXTMEM rejection; RX was unparked and TX parked, and the EOF latches remained
at their pre-start values. Integrity for the incomplete trial is NOT-RUN and
the GDMA cause remains INCONCLUSIVE. Its [203,104-byte image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-1.9.0-rx-null-extmem-phasecycle-gap32-control.bin)
has SHA-256 465DA6FFC36C7A92E809617552D9E265FE5BBFE945570AD14CC5E1AF18E20B2F.

Fixed phase 0 and fixed phase 28 both pass; the phase-28 guard control passed
four trials. Original contiguous phase-cycling stride 1,052 and gapped
phase-cycling stride 1,084 both fail, ruling out strict destination adjacency
as necessary. The v1.9 gap control does not prove phase cycling causal because
its failing destination offset moved by 21,024 bytes. v1.9 setup metadata
records exact prefix, padding, trailing and allocation sizes, and host
validation independently checks canary counts and first-error offsets.
Thirty-four focused host tests pass (32 benchmark checks and 2 flash-CLI
checks). Every physical run was radio-off/USB-only and
restored S3-B/COM27 to IQTEL2 with SAFEINFO radio=off verified.

The v2.0 rotate-one control passed a sequential trial 0 (1,099 copies), then
timed out in trial 1 at zero-based operation 656. It targeted slot 657,
allocation-relative offset 712,188 (0xADDFC), phase 28, pointer 0x3C0DE63C,
and source offset 16,832. The timeout snapshot recorded 1,755 callbacks,
normal RX EOFs and TX EOFs; 1,756 starts per channel; zero semaphore,
descriptor, start or EXTMEM errors; RX unparked and TX parked. The incomplete
trial remains NOT-RUN for integrity and GDMA cause INCONCLUSIVE. Its
[build and physical receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261130-phasecycle-gap32-rotate1-1084-v2.0.0-rx-null-extmem-phasecycle-gap32-rotate1-control/copy-benchmark.json)
contains timeout telemetry; the wrapper restored IQTEL2 and verified
radio-off.

v2.0 matches v1.9's destination offset and phase while moving the failure from
operation 657 to 656. This weakens a fixed operation-index or callback-count
threshold and supports a repeated destination-location or address/phase
interaction. Trial 0 passed that slot, so a static unwritable address is not
supported. The two source offsets differ (17,884 versus 16,832). v1.9 did not
record a raw pointer, so cross-run pointer equality is inferred from the
unchanged allocation layout, not measured.

The v2.1 rotate-eight control passed sequential trial 0 with all 1,099 copies,
CRC32 `76505282`, zero data/gap/canary errors and 6.109 MB/s. Its corrected
setup receipt confirms the intended 1,084-byte stride, 1,191,140-byte span,
32-byte gaps and backlog 2. Trial 1 timed out at operation 657, now targeting
slot 665 at allocation-relative offset 720,860 (`0xAFFDC`), raw pointer
`0x3C0E081C`, phase 28 and source offset 17,884. The rotated mode keeps
per-operation destination phase through operation 1089 and changes destination
order while keeping source order sequential; slot 657 therefore occurs at
operation 649. The failure stayed at operation 657 and phase 28, but moved to
slot 665, weakening a single relative-slot cause. The recorded pointers move
by exactly 8,672 bytes, matching eight strides, and both imply the same
destination allocation base (`0x3C030840`). Temporal lifecycle and
phase-at-operation remain confounded because this rotation preserves phase at
operation 657.

At timeout, application callbacks and normal RX/TX EOF counts were all 1,756,
while each channel had 1,757 start attempts and no start failures. Mount
results were zero; descriptor errors, semaphore-give failures and EXTMEM
reject status were zero. RX remained unparked and TX parked. This describes
one in-flight copy without either channel's completion EOF; it does not show a
lost application callback. The incomplete trial integrity is NOT-RUN and GDMA
cause remains INCONCLUSIVE. The
[v2.1 build and physical receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-rotate8-v2.1.0-final/copy-benchmark.json)
and [PASS baseline restore](../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-rotate8-v2.1.0-final/restore-S3-B-baseline.json)
are retained. Three earlier no-copy preflights were rejected by the host
geometry validator after exposing missing rotate8 setup selectors; none began
a DMA trial, and each app-only run restored the baseline. The
[setup diagnostic](../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-rotate8-v2.1.0-setup-diagnostic/copy-benchmark.json)
records the observed 1,052-byte-stride/backlog-1 configuration.

Pinned ESP-IDF v5.5.5 source confirms that the application callback follows RX
EOF, whereas TX EOF is diagnostic, and that `gdma_start()` returning success
only confirms the start request. The driver enabled external-memory access;
all observed mount/start results passed. Espressif documents AHB GDMA access
to PSRAM and general cache/bandwidth limits, but not an offset-specific stall
matching this experiment ([async memcpy](https://docs.espressif.com/projects/esp-idf/en/v5.5.5/esp32s3/api-reference/system/async_memcpy.html),
[external RAM](https://docs.espressif.com/projects/esp-idf/en/v5.5.5/esp32s3/api-guides/external-ram.html),
[memory synchronization](https://docs.espressif.com/projects/esp-idf/en/v5.5.5/esp32s3/api-reference/system/mm_sync.html)).

The v2.2 source-one/rotate-eight control passed trial 0 with all 1,099 copies,
CRC32 `76505282`, zero data/canary errors and 6.111 MB/s. Trial 1 timed out
again at operation 657, retaining destination slot 665, allocation-relative
offset 720,860, pointer `0x3C0E081C` and phase 28, but changing source offset
from 17,884 to 18,936 (source phase 28→24 mod32). It recorded 1,756 callbacks
and normal RX/TX EOFs against 1,757 starts per channel; descriptor/start/mount
errors and EXTMEM rejects were zero, RX was unparked and TX parked. The
interrupted trial integrity remains NOT-RUN and GDMA cause INCONCLUSIVE. This
shows that the v2.1 source offset and its source phase are not required for
the same stall at that destination and operation. The
[v2.2 build and physical receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-v2.2.0/copy-benchmark.json)
and [PASS baseline restore](../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-v2.2.0/restore-S3-B-baseline.json)
are retained. Firmware SHA-256:
`3B4B1D4B5EBFBA0B7C425DED04C68B3C8A1DACABD0CE24372C114226541A4690`.

The v2.3 origin+4 control retained v2.2's source/destination mapping and
shifted the destination pointer by four bytes. Setup reports origin phase 4,
a 4-byte prefix pad, a 32-byte immediate guard, a 36-byte prefix check and a
1,191,208-byte allocation. Trial 0 passed all 1,099 copies with CRC32
`76505282` and 6.101 MB/s. Trial 1 timed out at operation 642, targeting slot
650, relative offset 704,600, pointer `0x3C0DC89C`, phase 28 and source offset
3,156. Counts were 1,741 callbacks/normal RX EOF/TX EOF against 1,742 starts
per channel; no descriptor/start/mount errors or EXTMEM reject were recorded,
RX remained unparked and TX parked. Incomplete-trial integrity is NOT-RUN and
GDMA cause INCONCLUSIVE. The failure moved 15 operations earlier and to a
different address/source offset, while the destination phase at the stall
remained 28. A phase-at-operation or phase-history interaction is therefore
plausible, but the fixed-phase-28 control passed, so phase 28 alone is not
sufficient. The
[v2.3 build and physical receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-origin4-v2.3.0/copy-benchmark.json)
and [PASS baseline restore](../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-origin4-v2.3.0/restore-S3-B-baseline.json)
are retained. Firmware SHA-256:
`7F1DD2E65F1BC4765FE0F409B3E8BDD1FAE97DC98AE66BD17734438BE9900597`.

Both new runs were radio-off and USB-only. The wrapper app-only restored
S3-B/COM27 to IQTEL2 and verified `SAFEINFO radio=off` after each candidate.

The v2.4 origin+8 control retains the v2.2 source/destination mapping and
shifts the destination origin to phase 8. Setup reports a 40-byte prefix
(8-byte alignment pad plus 32-byte guard), a 1,191,140-byte destination span,
and a 1,191,212-byte allocation. Trial 0 passed all 1,099 copies with CRC32
`76505282` at 6.115 MB/s. Trial 1 timed out at operation 643, targeting slot
651, relative offset 705,684, pointer `0x3C0DCCDC`, phase 28, source offset
4,208. This is the predicted next phase-28 event after v2.3's operation 642;
operation 657 would instead have phase 4. The failure therefore moved with
the phase-28 event rather than staying at a fixed operation index. At timeout,
callbacks and RX/TX EOF counts were 1,742 against 1,743 starts per channel;
descriptor/start/mount errors, semaphore failures and EXTMEM rejects were
zero, RX remained unparked and TX parked. Incomplete-trial integrity is
NOT-RUN and GDMA cause INCONCLUSIVE. The result supports a phase-event
interaction, but does not prove phase 28 alone is causal: the fixed-phase-28
control passed, and cumulative driver state may still interact with phase.
The [v2.4 build and physical receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-origin8-v2.4.0/copy-benchmark.json)
and [PASS baseline restore](../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-origin8-v2.4.0/restore-S3-B-baseline.json)
are retained. Firmware SHA-256:
`C8902DE267223DC8B5F59B84458844F4BF5AFF12B50E856BBAC9D3836E49469C`.

All v2.2–v2.4 runs were radio-off and USB-only. Each wrapper run app-only
restored S3-B/COM27 to IQTEL2 and verified `SAFEINFO radio=off`.

The v2.5 origin+24 control passed trial 0 with all 1,099 copies, CRC32
`76505282`, intact guards and 6.115 MB/s. With origin 24, operation 643 is
phase 12 and phase-28 events occur at operations congruent to 7 mod 8. Trial 1
passed the predicted operation 647 phase-28 event, then timed out at operation
655, targeting slot 663, relative offset 718,692, pointer `0x3C0DFFBC`, phase
28 and source offset 16,832. At timeout, callbacks and normal RX/TX EOF counts
were 1,754 against 1,755 starts per channel; mounts and starts succeeded, with
zero semaphore, descriptor, start or EXTMEM-reject errors. RX remained
unparked and TX parked. Integrity is NOT-RUN and GDMA cause INCONCLUSIVE.
Thus phase 28 appears at the failure again, but two earlier phase-28 events in
the same trial completed. This weakens a simple “first phase-28 event” rule
and leaves destination address, source/destination pairing, phase history and
cumulative GDMA state unresolved. The [v2.5 build and physical receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-origin24-v2.5.0/copy-benchmark.json)
and [PASS baseline restore](../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-origin24-v2.5.0/restore-S3-B-baseline.json)
are retained. Firmware SHA-256:
`E79FBD319DD966B01F4726D93D87D978D26B3594949E1C939860C001659AB6DD`.

The v2.6 origin24 reinstall control passed trial 0 on the original handle and
trial 1 on a newly installed backlog-2 handle. Each completed 1,099-copy spool
passed its independent CRC and guards; trial 1 used the source-one/destination-
rotate-eight mapping and CRC32 `A712CD20`. Reinstall took 576 us and reported
284,304 internal free bytes with a 229,376-byte largest block. Driver snapshots
show the new handle restarted at 1,099 starts/EOFs; its last EOF descriptor
addresses matched the pre-reinstall snapshot, so allocator reuse did not
produce an observed address change at that point.

Because trial 1 and trial 2 use the same mapping, operation 655's exact source,
destination, phase and length passed in trial 1 before failing in trial 2. This
weakens a deterministic failing-transfer-tuple explanation. The inferred
since-boot totals are 2,854 starts and 2,853 completions (1,099 on the original
handle plus 1,755 on the reinstalled handle); these totals are reconstructed
from the trial and reinstall receipts.

The next mapped spool timed out at operation 655 on the same source offset
16,832, destination slot 663/offset 718,692, pointer `0x3C0DFFBC` and phase 28
seen in v2.5. The reinstalled handle had accumulated 1,755 starts against 1,754
RX/TX EOFs, with zero descriptor/start/semaphore/EXTMEM-reject errors; RX was
unparked and TX parked. This demonstrates that reinstall delayed the failure
by one complete mapped spool, but did not remove it. The recurring cumulative
start count is a stronger lead than a phase-28-only explanation, though the
cause remains INCONCLUSIVE and the failing copy was not integrity-checked. The
[v2.6 build and physical receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261130-phasecycle-gap32-source1-rotate8-1084-v2.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-control/copy-benchmark.json)
and [PASS baseline restore](../evidence/physical/auxiliary/s3-psram-copybench-20261130-phasecycle-gap32-source1-rotate8-1084-v2.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-control/restore-S3-B-baseline.json)
are retained. Firmware SHA-256:
`A91E8D6D2F8BF19EDF2DA08625F1026788A7E6D2CE9DEB19044A2C7F83DA879B`.

The v2.7 reinstall-each control preserved v2.6's origin24 mapping and
reinstalled the same backlog-2 handle after trials 0, 1 and 2. All four
1,099-copy trials passed byte integrity, guards, callback accounting and GDMA
diagnostics. Sequential trial 0 produced CRC32 `76505282`; mapped trials 1–3
each produced `A712CD20`. Every fresh handle recorded 1,099 starts and RX/TX
EOFs, with zero descriptor/start errors or EXTMEM rejects. Reinstallation
took 571/564/553 us and left 284,304 internal bytes free with a 229,376-byte
largest block. Throughput was 6.114805–6.116132 MB/s (median 6.115597 MB/s).
The physical event sequence was trial0/reinstall/trial1/reinstall/trial2/
reinstall/trial3.

The contrast with v2.6 strengthens a per-handle lifetime or accumulated
handle/channel-state lead: v2.6's new handle completed one mapped spool, then
stalled at operation 655 during the next identical spool; with a new handle
for every trial, all three mapped spools completed. This remains inconclusive
as to mechanism. RX/TX last-EOF descriptor addresses were identical across all
v2.7 trials (`0x3FCEBFE0`/`0x3FCEBFA0`), so allocator relocation is not tested.
The [v2.7 build and physical receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261130-phasecycle-gap32-source1-rotate8-1084-v2.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-control/copy-benchmark.json)
and [PASS baseline restore](../evidence/physical/auxiliary/s3-psram-copybench-20261130-phasecycle-gap32-source1-rotate8-1084-v2.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-control/restore-S3-B-baseline.json)
retain trial, firmware, and restoration evidence. Image SHA-256:
`8B2F8F9CB05A93F482BFCB52C359419E584C89BFF6CDEFEDF0C6E57BC1455FE9`.
S3-B/COM27 was restored app-only to IQTEL2 and verified radio off; the run
sent no RF commands.

### v2.8 backlog-4 reinstall control

v2.8 raised the handle backlog to 4, completed the sequential trial, then
reinstalled once before the mapped trials. Trial 0 and mapped trial 1 passed
all 1,099 copies. Trial 2 timed out at operation 655, slot 663, source offset
16,832, destination offset 718,692/address `0x3C0DFFBC`, phase 28. The fresh
handle had 1,755 starts against 1,754 normal RX/TX EOFs and application
callbacks; start, descriptor, mount, semaphore and EXTMEM-reject errors were
zero. RX was unparked and TX parked. Incomplete-copy integrity is NOT-RUN and
GDMA cause is INCONCLUSIVE. The [v2.8 receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261201-backlog4-reinstall-v2.8.0/copy-benchmark.json)
and [PASS restore](../evidence/physical/auxiliary/s3-psram-copybench-20261201-backlog4-reinstall-v2.8.0/restore-S3-B-baseline.json)
retain the run. Image SHA-256: `B35CD19D3A860AFFFBB39C0C65967EACC9DA881CE2D83E0903E05E388A89CD84`.

### v2.9 channel-reset control

v2.9 held the same backlog-4 geometry and handle across trials, resetting the
RX and TX channels at the verified idle barrier after trial 0. The reset
returned success for both channels. Trial 1 passed; trial 2 again timed out at
operation 655 on the same source/destination tuple. At timeout the handle had
2,854 lifetime starts and 2,853 EOFs/callbacks; subtracting the 1,099 starts
before reset gives 1,755 starts in the post-reset channel epoch. There were no
descriptor/start/semaphore or EXTMEM-reject errors. One `gdma_reset()` at the
trial boundary therefore did not prevent a later stall in that same epoch;
the retained async-memcpy context remains a confound. Integrity of the
incomplete copy remains NOT-RUN. The [v2.9 receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261201-channelreset-backlog4-v2.9.0/copy-benchmark.json)
and [PASS restore](../evidence/physical/auxiliary/s3-psram-copybench-20261201-channelreset-backlog4-v2.9.0/restore-S3-B-baseline.json)
retain the result. Image SHA-256: `D30DACAF2D6C2FBEC6D600717103917D4C9F94EB6F6FF50AFA822745AC3ECB82`.

### v3.0 retained-link-list channel-reset control

v3.0 kept each transaction's TX/RX link-list containers across remounts and
reset the channels after trial 0. It allocated four lists and reused each
2,850 times before timing out at trial 2, operation 655, on the same tuple.
The run had 2,854 lifetime starts and 2,853 EOFs/callbacks, again 1,755 starts
after the channel reset, zero descriptor/start or EXTMEM-reject errors, RX
unparked and TX parked. Retaining the lists and successfully mounting them did
not remove the stall, even though the observed descriptor addresses differed
from v2.9. Its mapped-trial throughput was
about 7.39 MB/s versus about 6.12 MB/s for the allocation-per-copy path, so
retention improved throughput without fixing the failure. Incomplete-copy
integrity is NOT-RUN and GDMA cause is INCONCLUSIVE. The [v3.0 receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261201-retained-linklists-channelreset-backlog4-v3.0.0/copy-benchmark.json)
and [PASS restore](../evidence/physical/auxiliary/s3-psram-copybench-20261201-retained-linklists-channelreset-backlog4-v3.0.0/restore-S3-B-baseline.json)
are retained. Image SHA-256: `AEF5861B6C51CDCDD8DD56E84BC228950A8733902486FCB21124B1C9BF1B3D00`.

### v3.1 reinstall-each-trial backlog-4 control

v3.1 kept v2.8's backlog-4 workload and mapping but installed a fresh handle
for each 1,099-copy trial. All four trials passed CRC, guards, callback
accounting and GDMA diagnostics; total work was 4,396 copies. Sequential trial
0 produced CRC32 `76505282`; mapped trials 1–3 each produced `A712CD20`. Each
handle recorded exactly 1,099 RX starts, normal RX EOFs, TX starts/EOFs and
application callbacks, with zero descriptor/start errors and zero EXTMEM
rejects. Reinstalls took 557/555/551 us. Throughput was 6.120730–6.122027 MB/s
(median 6.121508 MB/s). Event order was trial0/reinstall/trial1/reinstall/
trial2/reinstall/trial3.

This result materially sharpens the lifetime hypothesis. The run passed
4,396 total starts, so a run-global threshold near v2.8–v3.0's 2,854 starts is
not sufficient to explain the stall. The same operation-655 tuple passed in
all three mapped trials when each handle was new. However, v2.8 and the
post-reset epochs in v2.9/v3.0 each show the same pattern: one 1,099-copy
mapped trial passes, then the next stalls after 1,755 starts in that epoch.
Thus v3.1 supports a resource or state reset at each trial, but does not by
itself favor async-context lifetime over channel/interrupt lifecycle. The exact
state remains unproven. The [v3.1 receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261201-reinstall-each-backlog4-v3.1.0-attempt04-parserfix/copy-benchmark.json),
[flash identity receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261201-reinstall-each-backlog4-v3.1.0-attempt04-parserfix/flash-copybench-S3-B.json),
[PASS restore](../evidence/physical/auxiliary/s3-psram-copybench-20261201-reinstall-each-backlog4-v3.1.0-attempt04-parserfix/restore-S3-B-baseline.json)
and [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-3.1.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-backlog4-control.json)
retain the image, run and recovery. The 204,864-byte image SHA-256 is
`50B606A0981145625BFAF1986B876AF9D1BFBE51C4A8EB3A50C25B118F80B740`.

For serial startup diagnosis, this image also emits one `TRACE command=` line
before each USB command dispatch. It runs only in the command loop, before the
measured copies; the benchmark data path is unchanged. The first two v3.1
attempts failed identity verification and restored the baseline; attempt 3
completed two trials before a host collector guard incorrectly rejected the
second expected reinstall. Those receipts remain in separate attempt
directories. Attempt 4 fixed the collector and completed the full run.
S3-B/COM27 was app-only restored to IQTEL2 and verified `SAFEINFO radio=off`;
the experiment sent no RF commands.

Pinned IDF source review shows `gdma_reset()` pulses the per-direction channel
reset (FIFO/FSM), but retains the async-memcpy context, transaction pool,
channel objects, and interrupt registrations. On the pinned ESP32-S3 backend,
M2M `gdma_connect()` also pulses that same per-channel FSM/FIFO reset before
applying the peripheral route (`gdma.h` documents this; `gdma_hal_ahb_v1.c`
calls the S3 RX/TX LL reset). `gdma_disconnect()` removes the route without
resetting the channel. Channel deletion adds distinct effects: it frees the
interrupt, disables and clears channel interrupt status, and releases channel
and pair objects; the GDMA group itself is destroyed only if its shared
reference count reaches zero. Full async-memcpy uninstall additionally frees
the transaction pool and its lists/stash buffers. Therefore v3.1 does not
prove that a GDMA group reset occurred.

v3.2 preserved one async-memcpy context, pool, queues, counters and transaction
metadata through four matched 1,099-copy trials. Between the first three
trials, it deleted/recreated the RX/TX GDMA channels and their interrupt
registrations. All 4,396 copies passed integrity and guard checks. CRC32 was
`76505282` for trial 0 and `A712CD20` for trials 1–3; throughput ranged
6.115129–6.115937 MB/s (median 6.115436 MB/s). There were zero data,
descriptor, start or EXTMEM-reject errors. All three recreation calls returned
`ESP_OK` at every lifecycle/configuration step. Cumulative starts/EOFs and
callbacks at the three barriers were 1,099/2,198/3,297; generation advanced
1–3. Group/pair IDs stayed 0/0 and the M2M trigger stayed instance 0, bus `-1`
(`SOC_GDMA_BUS_ANY`). Raw TX pending status was `0x9` while the masked status
was zero at each trial snapshot.

This rules out a requirement to reinstall the async-memcpy software context
and pool for this workload, because v3.2 passed while retaining them. It does
not distinguish channel/interrupt teardown from a possible GDMA group reset:
deleting the final group reference deinitializes its HAL/clock and the next
allocation may reset group registers. The reported group/pair IDs can be
reused, so their stability does not prove the group stayed initialized. The
v3.3 same-group keeper control below addresses that confound. Preserve v3.1 as
the matched passing fresh-handle control; all runs remain radio-off.

The first two v3.2 attempts stopped after trial 0 because the check rejected
the valid M2M `SOC_GDMA_BUS_ANY == -1` sentinel. Attempt 2 retains that trial's
successful DMA and channel-recreation state plus a PASS restore. The corrected
[attempt 3 receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-v3.2.0-channelrecreate-attempt03/copy-benchmark.json),
[PASS baseline restore](../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-v3.2.0-channelrecreate-attempt03/restore-S3-B-baseline.json),
[build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-3.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-backlog4-control.json)
and [208,032-byte image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-3.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-backlog4-control.bin)
retain complete evidence. Image SHA-256:
`4DA333349A553DB30F82DD8BB242941312B6F96B62F98AAA5B55AE2882CEC74F`. S3-B/COM27
restored app-only to IQTEL2 and verified `SAFEINFO radio=off`; no RF command
was issued.

### v3.3 same-group keeper control

v3.3 retained the async-memcpy context and transaction pool, recreated its
RX/TX copy-channel pair between four 1,099-copy trials, and kept a separate
unconnected RX keeper channel allocated on pair 1 in the same GDMA group. The
copy channels occupied pair 0. This kept one additional group reference alive
while channel interrupts and the copy pair were deleted and recreated.

S3-B/COM27 passed all 4,396 copies. CRC32 was `76505282` in trial 0 and
`A712CD20` in trials 1–3; guards and contents passed with zero data,
descriptor, start, or EXTMEM-reject errors. Throughput ranged from
6.125368–6.133981 MB/s (median 6.133461 MB/s). Across each of the three
recreation barriers, the group reference count remained 2, init count remained
1, and deinit count remained 0. Keeper identity stayed group/pair 0/1; copy
pair recreation succeeded with new channel generations 1–3.

This shows that the v3.2 workload does not need a GDMA group teardown/reset to
survive channel recreation. It is scoped to this idle-barrier async-memcpy
workload and does not establish behavior for active-transfer teardown,
uninstall, other GDMA clients, or different mapping geometries. Short-run
median throughput was 6.121508 MB/s for v3.1, 6.115436 MB/s for v3.2, and
6.133461 MB/s for v3.3; these separate runs are descriptive rather than a
statistical comparison.

The v2.9 reset-before-phase run stalled after 1,755 submissions, while channel
recreation passed at each 1,099-copy epoch in v3.2/v3.3. v3.4 then reset the
same channels after trials 0, 1, and 2 without reallocating channels or
reinstalling the context/pool. S3-B/COM27 passed all 4,396 copies with intact
guards/content and zero data, descriptor, start, or EXTMEM-reject errors.
Trial CRC32 was `76505282` then `A712CD20` three times. Throughput was
6.123486–6.126569 MB/s (median 6.126147 MB/s). Each reset returned zero with
the FSM idle and cumulative counters aligned at 1,099, 2,198, and 3,297.

This shows that per-epoch reset is sufficient for this bounded memory-copy
workload; it does not show reset is necessary, identify the minimum cadence, or
qualify a capture-to-USB SDR stream. The first v3.4 run stopped because the host
mistook `channel_reset` for completion. The parser now requires a validated
`done` event; the [host false-stop receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261201-channelreset-each-backlog4-v3.4.0/copy-benchmark.json)
and its [PASS restore](../evidence/physical/auxiliary/s3-psram-copybench-20261201-channelreset-each-backlog4-v3.4.0/restore-S3-B-baseline.json)
are kept alongside the corrected [full run](../evidence/physical/auxiliary/s3-psram-copybench-20261201-channelreset-each-backlog4-v3.4.0-attempt02/copy-benchmark.json)
and [PASS IQTEL2 restore](../evidence/physical/auxiliary/s3-psram-copybench-20261201-channelreset-each-backlog4-v3.4.0-attempt02/restore-S3-B-baseline.json).
Both runs were radio-off and sent no RF commands.

The 208,464-byte [v3.4 image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-3.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control.bin)
has SHA-256 `25BE65A0B3BFF9D6D5F1F31DA4B7B7D05C7A482E7CDF04871398018C07E015A7`;
its [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-3.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control.json)
pins ESP-IDF 5.5.5 base commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`
and the v3.3 instrumentation patch SHA-256
`E437930853F546332B5FBBF12CA4F58CBBF1488C87FC136E98C03C26731B4C75`.

### Reset-interval bracket: v3.5 result

v3.5 held the v3.4 source/destination mapping, backlog, channel objects, idle
checks, and explicit same-object `gdma_reset()` constant, then compared a
1,754-operation interval with 1,755. S3-B / COM27 has 4 MiB flash and 2 MiB
quad PSRAM at 40 MHz. The firmware omitted radio initialization; both arms
verified radio-off before and after, and neither sent RF commands.

The [1,754-operation arm passed](../evidence/physical/auxiliary/s3-psram-copybench-20261201-v3.5-flash-retry/reset-interval-1754/copy-benchmark.json):
trial 0 was the 1,099-operation baseline; trials 1–3 each completed 1,754
operations and 1,845,064 bytes. CRC32 was `76505282` throughout, guards and
contents passed, and data, descriptor, start, and EXTMEM-reject errors were
zero. Reset-barrier callback totals were 1,099, 2,853, and 4,607; the final
count was 6,361. Mean internal-copy throughput over all trials was 6.143
MB/s. These are short memory-copy measurements, not SDR sample or USB rates.

The [1,755-operation arm](../evidence/physical/auxiliary/s3-psram-copybench-20261201-v3.5-flash-retry/reset-interval-1755/copy-benchmark.json)
is `INCONCLUSIVE` for copy integrity and retains the preregistered
`expected_boundary_timeout` classification. Its 1,099-operation baseline
passed. The following trial timed out at operation index 1,754 (the 1,755th
submission since reset), on a 1,052-byte copy at destination phase 28, after
2,853 callbacks. The snapshot recorded 2,854 RX/TX start attempts against
2,853 normal RX/TX EOFs; abnormal EOF, descriptor errors, and start failures
were zero. RX/TX pending raw status was `0x21`/`0x09`, masked status zero, FSM
3, RX unparked/TX parked, and EXTMEM_REJECT raw/status/address zero.

Register decoding maps RX raw `0x21` to `IN_DONE` plus `INFIFO_FULL_WM`, and TX
raw `0x09` to `OUT_DONE` plus `OUT_TOTAL_EOF`. No latched RX/TX FIFO
overflow/underflow, descriptor error/empty, RX success/error EOF, or TX EOF
bits were present; `INT_ST` masked zero indicates these raw causes were not
asserting through the enabled/masked path. RX's descriptor FSM was working
and unparked; TX's was idle and parked. RX FIFO level counts were L1/L2/L3 =
20/16/16 bytes, with L2/L3 reporting full; TX levels were 16/16/16 bytes and
all reported full. This register snapshot is not a coherent freeze. The zero
EXTMEM_REJECT readout does not exclude transient/cleared status or other
memory/cache faults.

This reproduces the [v2.9 result](../evidence/physical/auxiliary/s3-psram-copybench-20261201-channelreset-backlog4-v2.9.0/copy-benchmark.json)
at the same reset-age count. v2.9's failing operation was index 655 after its
preceding 1,099-operation epoch, which also means 1,754 completed submissions
since reset before submission 1,755 stalled. Its recorded
raw/FIFO/FSM/parked/EXTMEM signature matches v3.5: RX/TX raw `0x21`/`0x09`,
both masks zero, FSM 3, RX unparked, TX parked, RX FIFO
`0xF810514`, TX FIFO `0x408415`, and EXTMEM_REJECT zero. The v3.5 1,754 arm
then reset and completed epochs through global start attempt 6,361. The
evidence supports a boundary of **1,754 completed submissions since a
same-channel reset, then a stall on the next submission**, scoped to this
workload and mapping. It does not establish a universal GDMA limit or explain
the cause.

Both arms restored app-only IQTEL2 with PASS and radio-off verification. The
same baseline image SHA-256 was
`E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`. The
clean [241,120-byte v3.5 image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-3.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-backlog4-control.bin)
has SHA-256 `EE3FE432D6D36EFA03141768EACDF627E00CFD5EA598A24266F586D1750365A1`.
Its [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-3.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-backlog4-control.json)
records ESP-IDF commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`, patch
SHA-256 `8E72822C70B5F1FA10D36DFA38DB0D7E138C944188B825CFEA56FD4623F389BA`,
`idf_submodule_check_skipped: true`, and absent radio initialization.

An earlier v3.5 wrapper attempt was rejected by the flash-admission CLI before
candidate flash because it lacked the new capability mapping. No copy trial
ran; the wrapper restored IQTEL2 with PASS/radio-off verification. That
[restore receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261130-phasecycle-gap32-source1-rotate8-1084-v3.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-1754-backlog4-control/restore-S3-B-baseline.json)
is separate from the [completed arm receipts](../evidence/physical/auxiliary/s3-psram-copybench-20261201-v3.5-flash-retry/README.md).
The capability mapping and focused flash-admission tests were corrected
before either candidate arm was run.

### Prior art relevant to directional-reset interpretation

The [ESP32-S3 Technical Reference Manual, §3.4.3 and §3.6.4](https://documentation.espressif.com/esp32-s3_technical_reference_manual_en.pdf)
describes memory-to-memory transfer as the TX channel feeding its paired RX
channel and specifies separate TX and RX reset pulses for their respective
FSMs and FIFO pointers. The pinned
[`esp_async_memcpy` v5.5.5 backend](https://github.com/espressif/esp-idf/blob/v5.5.5/components/esp_hw_support/dma/async_memcpy_gdma.c)
reserves sibling channels, connects both to the same M2M trigger, starts RX
then TX, and completes the software operation from the RX EOF callback. This
supports testing directional reset while keeping the result scoped to a
coupled transfer path.

The v5.5.5 [`gdma_reset()` implementation](https://github.com/espressif/esp-idf/blob/v5.5.5/components/esp_hw_support/dma/gdma.c)
dispatches to the selected channel direction's HAL reset; the TRM describes
that pulse as resetting its FSM and FIFO pointer, not clearing every channel
configuration register. A related open
[ESP-IDF issue #18640](https://github.com/espressif/esp-idf/issues/18640)
reports suspected retained state after GDMA channel reuse on ESP32-S3 with
IDF 6.0.1 and I2S/AES workloads. It is not the same IDF revision or workload
and does not establish the cause of this copy-stall observation. Espressif's
[emulator v1.0.0 release](https://github.com/espressif/esp-emulator/releases/tag/v1.0.0)
also records a model-only case where memory copies occurred without the
expected GDMA completion interrupt. That reinforces retaining data integrity,
EOF, interrupt, callback, and driver-state evidence separately; it is not
physical-device evidence.

### v3.5 selective-reset plan (executed in v3.6)

The planned RX-only and TX-only arms were completed after the same 1,099-copy
baseline; detailed outcomes are recorded in the
[v3.6 directional pair](#v36-selective-reset-directional-pair). The planned
arms reset one channel once and retained callback, descriptor, and register
snapshots. The outcomes show why the firmware's derived channel-age fields
must not be treated as independent hardware counters. The next physical
discriminator is an order-reversed repeat on S3-B with radio off.

The original plan reset one channel once in each arm and retained full
callback, descriptor, and register snapshots. It predicted candidate
boundaries at global attempts 1,755 and 2,854. The completed runs are below.
A reset-free route-only control still requires custom IDF-internal LL
programming because `gdma_connect()` itself resets the S3 FSM/FIFO. The next
physical discriminator is the order-reversed RX/TX pair on S3-B. Do not
promote this memory-copy result into SDR acquisition or sustained streaming
qualification.

### v3.6 RX-only arm: task stack failure before a usable boundary record

Physical run: `evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-rx-retry3/selective-reset-RX/`.
S3-B was identified on COM27, received the v3.6 app-only image
(`187044E1C852F04D8C72970D9BF23D7E99568C66A0950FC57F38F51E14FD8993`),
and reported 2 MiB PSRAM at 40 MHz with `radio_initialized=false`. The
1,099-operation baseline passed byte and guard checks: 1,156,004 bytes,
189,784 us, 6,091,156 B/s, matching CRC32 `76505282`, zero data errors,
and 1,099 callbacks. The RX-only reset then reported PASS at a strict idle
barrier; RX `gdma_reset()` returned 0 and TX was recorded as not attempted.

The UART transcript records `***ERROR*** A stack overflow in task main has
been detected.` 234 ms after the reset record, followed by a software reboot.
No post-reset trial, completed boundary snapshot, or DMA timeout record was
received. The runner's 60-second no-progress guard therefore saved
`INCONCLUSIVE`; the transcript makes the device stack overflow the observed
failure. The exact operation at which the task overflowed is unknown. In
particular, this does not establish a GDMA boundary stall or a causal effect
of resetting RX. The complete transcript is
[`copy-benchmark.uart.jsonl`](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-rx-retry3/selective-reset-RX/copy-benchmark.uart.jsonl),
and the machine-readable runner result is
[`copy-benchmark.json`](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-rx-retry3/selective-reset-RX/copy-benchmark.json).

The wrapper restored the qualified IQTEL2 app on S3-B and verified radio off:
[`restore-S3-B-baseline.json`](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-rx-retry3/selective-reset-RX/restore-S3-B-baseline.json).
An earlier host interruption also required manual app-only restoration and
has its own
[`interruption receipt`](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-rx-retry2/selective-reset-RX/host-interruption-receipt.json)
and recovery receipt. Neither earlier RX retry reached DMA because host-side
setup validation rejected it.

The IDF default `CONFIG_ESP_MAIN_TASK_STACK_SIZE=3584` was too small for this
instrumented run, based on the explicit FreeRTOS stack-overflow report. The
next build raised the main-task stack to 8,192 bytes and added direct UART fault
classification plus stack-watermark receipts. Preserve retry3 as the
stack-failure control; the completed retry5 RX arm and TX arm below reached
validated boundary records with 4,332 bytes of task stack headroom.

### v3.6 selective-reset directional pair

Both arms used the v3.6.0 radio-off candidate on S3-B / COM27 (240 MHz CPU,
40 MHz PSRAM, 2 MiB PSRAM). The 213,152-byte image has SHA-256
`443F7CA233CD0C340CAA99EB7A78788FAE07CC0FBFEB4B40D4F6A48C198BA13B` and was
built with ESP-IDF commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`; the
build script enforced and re-read `CONFIG_ESP_MAIN_TASK_STACK_SIZE=8192` and
the [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-3.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-selective-channelreset-backlog4-control.json)
binds generated sdkconfig SHA-256
`9CE0290E457A97D9A53CC4D79F4174EB3FD7E52EF05A7E4CA122E17C341FA086`. Each run started
with the same passing 1,099-copy control: 1,156,004 bytes in about 189.7 ms,
CRC32 `76505282`, 6.095 MB/s, 1,099 callbacks, zero data/guard errors. The
minimum free main-task stack watermark was 4,332 bytes after the trial, after
reset, and before every recorded boundary. Radio initialization was absent.

The [RX-only reset arm](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-rx-retry5/selective-reset-RX/copy-benchmark.json)
passed its selected RX reset at an idle barrier. It did not stall at the first
snapshot (global attempt 1,755), then timed out on operation index 1,754 at
global attempt 2,854. Both RX and TX had 2,853 EOFs and 2,854 start attempts;
the 1,052-byte destination slot was 655 (`src_offset=15780`,
`dst_offset=710020`, phase 28). The timeout had no abnormal EOF, descriptor or
start errors, or EXTMEM_REJECT readout. Raw pending status was RX `0x21`, TX
`0x09`, masked status zero, FSM state 3, RX unparked and TX parked. The runner
classified the timeout and copy integrity **INCONCLUSIVE**. Its [UART
transcript](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-rx-retry5/selective-reset-RX/copy-benchmark.uart.jsonl)
contains the four 4,332-byte stack-watermark events.

The [TX-only reset arm](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-tx-retry1/selective-reset-TX/copy-benchmark.json)
also passed the same baseline and TX reset at idle, but timed out at the first
snapshot: global attempt 1,755, operation index 655, after 1,754 total
callbacks and 1,754 RX/TX EOFs. It showed the same status/FSM/parked and
error-counter signature as RX retry5. Copy integrity is **INCONCLUSIVE**.
Its [UART transcript](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-tx-retry1/selective-reset-TX/copy-benchmark.uart.jsonl)
and [restore receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-tx-retry1/selective-reset-TX/restore-S3-B-baseline.json)
preserve the complete run and safe disposition.

The pair shows an observed difference of one mapping cycle: RX-only reset
allowed 1,099 additional completed transfers relative to TX-only reset. Do
not interpret the firmware's selected/unreset "age" fields as independent
hardware counters; they are derived from the shared application callback
count and reset point. Both channels participate in the single M2M transfer,
and the register snapshots are not coherent freezes. The result therefore
does not establish that resetting RX caused the difference or identify a
GDMA root cause. Keep both copy-integrity results INCONCLUSIVE. Both wrappers
restored the app-only IQTEL2 baseline, SHA-256
`E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`, and
verified radio-off SAFEINFO: [RX restore](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-rx-retry5/selective-reset-RX/restore-S3-B-baseline.json),
[TX restore](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-tx-retry1/selective-reset-TX/restore-S3-B-baseline.json).

Retry4's physical timeout and both boundary snapshots are preserved in its
[UART transcript](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-rx-retry4/selective-reset-RX/copy-benchmark.uart.jsonl)
and [runner receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-rx-retry4/selective-reset-RX/copy-benchmark.json).
That receipt was marked FAIL because the host validator expected `src_offset`
from the unwrapped operation index. The firmware wraps source offset with the
1,099-slot mapping cycle. The validator and its regression fixture now use the
mapped slot; the retry5 receipt is the accepted machine-checked RX result.
Retry4 remains preserved as evidence of the corrected host-side defect.

### v3.6 order-reversed selective-reset replication

The pair was repeated in reverse execution order on the same S3-B / COM27,
with the same 213,152-byte image and a fresh 1,099-copy baseline in each arm.
TX ran first, then RX. Both baseline controls passed with CRC32 `76505282`,
zero data/guard errors, and 4,332 bytes of minimum task-stack headroom.

The [TX-first arm](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-reverse-order-tx1/selective-reset-TX/copy-benchmark.json)
again timed out at global attempt 1,755 / operation index 655, after 1,754
callbacks and RX/TX EOFs. It measured 6,094,817 B/s on the baseline. The
[RX-second arm](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-reverse-order-rx1/selective-reset-RX/copy-benchmark.json)
again passed the first boundary and timed out at global attempt 2,854 /
operation index 1,754, after 2,853 callbacks and RX/TX EOFs; baseline throughput
was 6,095,042 B/s. Both timeout snapshots again reported RX/TX raw status
`0x21`/`0x09`, zero descriptor/start/abnormal-EOF errors and zero
EXTMEM_REJECT. Both results are **INCONCLUSIVE** for copy integrity. Their
[TX-first restore](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-reverse-order-tx1/selective-reset-TX/restore-S3-B-baseline.json)
and [RX-second restore](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-reverse-order-rx1/selective-reset-RX/restore-S3-B-baseline.json)
are PASS and verify radio off.

The same outcome after reversing run order makes a simple order effect less
likely. It still does not establish reset causality or independent hardware
channel ages: only one pair was run in each ordering, the “age” values are
derived from application callbacks, and both directions share the M2M trigger.

### Additional order-reversed repeat — 2026-12-03

A second TX-first/RX-second pair was run on S3-B / COM27 with the same
213,152-byte image (SHA-256
`443F7CA233CD0C340CAA99EB7A78788FAE07CC0FBFEB4B40D4F6A48C198BA13B`). Both
fresh baselines passed 1,099 operations with CRC32 `76505282`, zero data or
guard errors, and throughputs 6,094,495 / 6,094,720 B/s. The build receipt
SHA-256 was `CE26BA8957E9C810229DBF17D6C9BB7CB756B58705AB9AED89A5B758EFD5253E`.

TX-only reset stalled at its unreset RX boundary on attempt 1,755 / operation
655, after 1,754 callbacks and matching RX/TX EOF counts. In the RX-only arm,
the unreset TX boundary at 1,755 completed; the selected RX boundary stalled
at attempt 2,854 / operation 1,754 after 2,853 callbacks and matching EOFs.
Both timeout snapshots repeated the `0x21`/`0x09` RX/TX raw-status shape,
zero masks, zero descriptor/start/abnormal-EOF errors, FSM state 3, RX
unparked and TX parked. Copy integrity remains **INCONCLUSIVE** in both arms.
The [TX receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v3.6-order-reversed-repeat/tx-first/selective-reset-TX/copy-benchmark.json)
and [RX receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v3.6-order-reversed-repeat/rx-second/selective-reset-RX/copy-benchmark.json)
retain the machine records and UART events.

Each run restored app-only IQTEL2 and verified radio off before and after the
benchmark: [TX restore](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v3.6-order-reversed-repeat/tx-first/selective-reset-TX/restore-S3-B-baseline.json),
[RX restore](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v3.6-order-reversed-repeat/rx-second/selective-reset-RX/restore-S3-B-baseline.json).
The [paired summary](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v3.6-order-reversed-repeat/order-reversed-repeat-summary.md)
is generated by
[`summarize_v36_order_reversed_repeat.py`](../specimens/s3-psram-probe/summarize_v36_order_reversed_repeat.py)
and rejects changes to run, image, baseline, timeout, flash, or restore identity.
The repeated order reversal reinforces this S3-B directional association but
does not add a board replicate, establish reset causality, or validate a
general-purpose DMA or SDR receive path.

The matched no-reset control was implemented as v3.7 and repeated twice on
S3-B. The details and evidence are recorded below. The next work is an offline
comparison of the pre-start register snapshots across the six selective/no-reset
arms, followed by a targeted idle-only intervention if the register diffs point
to a useful discriminator. This remains radio-off PSRAM M2M copy research, not
receiver, RF, or capture-to-USB qualification.

### v3.7 matched no-reset control — two repeats

v3.7 reuses the v3.6 backlog-4 source-one/rotate-eight geometry and
instrumentation, but accepts `FRAMEGAP8SRC1SNONE`. At the baseline barrier the
firmware requires the driver idle, verifies that RX/TX start and EOF counters
remain 1,099 before and after, records zero errors, and returns before the
selective reset API. The Python runner requires one passing checkpoint, zero
reset records, exact global boundary snapshots, and the expected timeout
record before classifying an epoch timeout as **INCONCLUSIVE**.

The exact image is
[`s3-psram-spool-copybench-3.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control.bin`](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-3.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control.bin),
SHA-256 `0D0BF5BDBCE35B4C82E5FC7CA7AF40DB03DACB48480E5B8DCAFE4853F4DFA914`.
Its [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-3.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control.json)
records pinned IDF commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`, the v3.6
driver patch hash `2688AE1F1A43E353360C5148FFAD3BBCD5BC89F3037CEC259226D3096DB5B0F8`,
quad PSRAM at 40 MHz, and radio initialization absent.

Both physical runs used S3-B / COM27 and this exact image. Their baseline
controls passed 1,099 operations, CRC32 `76505282`, no data/guard errors, and
6,095,363 / 6,095,588 B/s. The no-reset checkpoint passed with zero reset calls.
Each mapped epoch completed operations 0–654 and timed out submitting operation
655 at global attempt 1,755, after 1,754 callbacks and matching RX/TX EOF counts.
The timeout snapshot reported RX/TX raw status `0x21`/`0x09`, FSM state 3,
zero descriptor/start/abnormal-EOF errors, and no EXTMEM_REJECT. Both mapped
epochs remain **INCONCLUSIVE** for copy integrity, with
`STALLED_AT_ATTEMPT_1755` as the repeat disposition.

The [initial run receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v3.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control/copy-benchmark.json),
[repeat receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.7-no-reset-retry1/no-reset-control/copy-benchmark.json),
and [comparison summary](../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v3.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control/comparison-summary.json)
preserve the run data. Both wrappers restored the IQTEL2 baseline and verified
radio off: [initial restore](../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v3.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control/restore-S3-B-baseline.json)
and [repeat restore](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.7-no-reset-retry1/no-reset-control/restore-S3-B-baseline.json).

The first wrapper returned nonzero after producing the valid expected timeout
receipt because its disposition handler did not include the new no-reset
outcome; its `finally` path did restore the baseline. The handler now admits
only the exact no-reset timeout, zero reset records, and one PASS checkpoint.
The corrected repeat exited 0 after restoration. Focused tests now pass 68,
including the wrapper-admission regression; Python compilation and both
PowerShell syntax parses pass.

Compared with the v3.6 arms, the repeated pattern is: no-reset and TX-only reset
stall at attempt 1,755, while RX-only reset crosses attempt 1,755 and stalls at
2,854. This raises the value of a directional reset hypothesis but does not
prove it. The age estimates are derived from application callbacks/reset
bookkeeping, both channels share the M2M trigger, and snapshots are not coherent
freezes. The repeat is on the same board and does not add independent-board
evidence.

### Cross-arm boundary-register comparison — six valid outcomes

Before changing the intervention point, I compared the two valid RX-only arms,
the two valid TX-only arms, and both v3.7 no-reset arms. At the idle software
boundary immediately before global attempt 1,755, all six receipts report 1,754
application callbacks, RX/TX starts and EOFs each at 1,754, FSM state 1 (IDLE),
and zero abnormal-EOF, descriptor, or start-failure counters. The pending
interrupt values also match: RX raw/masked `0x00`/`0x00`, TX
`0x09`/`0x00`. The reset receipts show the selected API returned PASS and the
before/after counters and pending status did not change. These are live
best-effort samples, not coherent DMA freezes.

The driver-level pre-start samples are similarly non-discriminating. At
attempt 1,755, all six have FSM state 3 (RUN), RX/TX raw/masked status
`0x00`/`0x00` and `0x09`/`0x00`, parked RX/TX links, and zero EXTMEM_REJECT.
At timeout, RX-only and TX/no-reset arms have the same reported RX/TX
start-counter increment without corresponding EOF completion, pending raw
status `0x21`/`0x09` (masked zero), no recorded descriptor/start/abnormal-EOF
errors, and no EXTMEM_REJECT. The RX-only run also logged the same pre-start
register shape at attempts 1,757 and 2,854; it completed the first two starts
and stalled at the third. Therefore this sampled register set does not by
itself explain why the RX-reset run crosses attempt 1,755 while the other arms
do not.

Compared receipts: [RX repeat](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-rx-retry5/selective-reset-RX/copy-benchmark.json),
[RX order reversal](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-reverse-order-rx1/selective-reset-RX/copy-benchmark.json),
[TX repeat](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-tx-retry1/selective-reset-TX/copy-benchmark.json),
[TX order reversal](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.6-reverse-order-tx1/selective-reset-TX/copy-benchmark.json),
[no-reset initial](../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v3.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control/copy-benchmark.json),
and [no-reset repeat](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.7-no-reset-retry1/no-reset-control/copy-benchmark.json).

### v3.8 experimental design — selective reset at the first boundary

The most informative next experiment is a paired v3.8 boundary intervention.
After the 1,099-copy baseline and a passing no-reset checkpoint, each arm should
run 655 mapped operations. Immediately before global start attempt 1,755, capture
a fresh snapshot and apply one selected reset (RX in one arm, TX in the other)
only if all idle predicates hold: FSM idle; RX/TX start and EOF counters equal
the 1,754 application callbacks; `dma_may_be_active` false; zero descriptor,
start, abnormal-EOF, and semaphore errors; no pending transaction. Re-read after
the selected reset and require idle, unchanged counters, and no new errors
before submitting operation 655. If any predicate fails, fail closed, do not
reset, and restore the baseline.

Primary outcome: whether operation 655 completes after the intervention.
Secondary outcome: whether progress reaches the existing 2,854 boundary. Do not
reset after the five-second DMA-completion timeout; at that point the transfer
may still be active. Keep separate RX and TX arms on S3-B, radio initialization
absent, app-only flash, and automatic IQTEL2 restoration. Even if RX completes
and TX stalls (or both recover), the result is mechanistic evidence for this
firmware/board configuration, not proof of a general GDMA behavior.

### v3.8 first-boundary selective reset — repeated directional result

**Trial-count clarification:** when these boundary-reset receipts report
`trial:1.operations=1755`, that is the full second-trial total, not 1,755 copies
after the reset. The reset occurs at operation index 655. Thus 655 mapped copies
precede the intervention, and 1,100 mapped copies follow a successful reset
(or the reset plus canary in v4.0 and later profiles). Interpret the older
“1,755-operation epoch” wording below as a total second-trial count.

The 214,160-byte v3.8 image has SHA-256
`3A4B3F8986838300E81499DFDB8C870B903E72C2C2CB4B06A08C92F8401CA7A4`. Its
[build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-3.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-selective-reset-control.json)
records pinned IDF commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`, quad
PSRAM at 40 MHz, the v3.6 patch, and absent radio initialization.

Four physical arms on S3-B / COM27 used this exact image in two orders. Every
1,099-copy baseline passed CRC32 `76505282`, zero data errors, and both guards.
At global attempt 1,755, the software FSM was IDLE, the driver queue was empty,
`dma_may_be_active=false`, callback/start/EOF counts were all 1,754, error
counters were zero, RX pending raw/masked status was `0/0`, and TX pending
status was `9/0`. The selected `gdma_reset()` call returned 0 and the counters
remained unchanged after reset.

| Order | Arm | Mapped-workload result |
|---|---|---|
| TX, then RX | TX-only reset | Timed out submitting operation 655 at attempt 1,755 after 655 mapped completions; copy integrity **INCONCLUSIVE**. |
| TX, then RX | RX-only reset | Passed attempts 1,755 and 2,854, then completed 1,755 mapped operations / 1,846,116 bytes; CRC32 `76505282`, no data or guard errors. |
| RX, then TX | RX-only reset | Same full mapped-epoch PASS and CRC/guard result. |
| RX, then TX | TX-only reset | Same timeout at attempt 1,755 / operation 655 after 655 mapped completions; copy integrity **INCONCLUSIVE**. |

The [first TX arm](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.8-TX-retry4/boundary-selective-reset-TX/copy-benchmark.json),
[first RX arm](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.8-RX-retry1/boundary-selective-reset-RX/copy-benchmark.json),
[order-reversed RX arm](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.8-order-reversal-RX/boundary-selective-reset-RX/copy-benchmark.json),
and [order-reversed TX arm](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.8-order-reversal-TX/boundary-selective-reset-TX/copy-benchmark.json)
are the accepted records. All four wrappers restored the same app-only IQTEL2
image, verified `radio=off`, and issued no RF command.

Pinned IDF source shows `gdma_reset()` dispatches to one selected direction:
the ESP32-S3 low-level helper toggles that direction's reset bit, documented
as resetting that channel's FSM and FIFO pointer. The repeatable split supports
a per-direction channel-state hypothesis for this exact radio-off workload,
but does not identify root cause. It is one physical specimen; callback counts
are driver/application bookkeeping rather than independent channel-age
counters, and live register reads are not coherent freezes. It is not evidence
about radio reception, capture-to-USB, or general GDMA limits.

Harness failures are preserved but excluded from the paired result. The
[TX-retry3 receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.8-TX-retry3/boundary-selective-reset-TX/copy-benchmark.json)
contains the same valid timeout plus a host finalizer error, corrected in the
clean retry. The [TX-retry2 disposition](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.8-TX-retry2/boundary-selective-reset-TX/run-disposition.json)
records a malformed boundary line, so whether the reset call ran is unknown.
The [TX-retry1 preflight failure](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.8-TX-retry1/boundary-selective-reset-TX/preflight-failure-patch-identity/runner-preflight-failure.json)
and [RX-first profile mismatch](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.8-RX-first/runner-preflight-failure.json)
started no benchmark workload; restoration passed in both cases. None is
counted as a measured arm.

### v3.9 boundary-reset hardware snapshots

The 215,152-byte v3.9 image has SHA-256
`00C20F87FE2B2F1569D145A5D5AA2089EB89A481DAFD9FDEB17EF57CF58D3EBA` and
retains the pinned IDF/v3.6 patch, quad PSRAM at 40 MHz, and radio-disabled
startup. The [RX-first physical receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.9-RX-attempt03/boundary-selective-reset-RX/copy-benchmark.json)
passed the guarded RX reset at attempt 1,755 and completed 1,755 mapped
operations with CRC32 `76505282`, zero data errors, and intact guards. In the
reversed [TX-second receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.9-TX-second/boundary-selective-reset-TX/copy-benchmark.json),
the reset API returned success but mapped operation 655 timed out after 655
mapped completions. That transfer's integrity remains **INCONCLUSIVE**.

Both arms passed the baseline, and both strict reset gates saw 1,754 prior
completions, idle software state, zero errors, zero masked pending status, and
both descriptor engines parked. The before/after snapshots were identical in
each arm: RX/TX link heads and prefetch fields stayed zero; parked bits stayed
one; interrupt enables stayed `0xe`/`0x6`; FIFO status stayed `0xf00003a`/
`0x780002a`; pending raw/masked fields stayed `0/0` and `9/0`; sampled EOF and
EXTMEM_REJECT values did not change. These registers do not expose internal
reset FSM state, and live reads are not coherent freezes. The observation does
not demonstrate that reset had no internal effect.

The [first host-runner rejection](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.9-RX-first/boundary-selective-reset-RX/runner-preflight-failure.json)
and [INFO? preflight retry](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.9-RX-attempt02/boundary-selective-reset-RX/runner-info-preflight-failure.json)
started no physical benchmark; candidate installations were restored
afterward. The [manual query summary](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v3.9-INFO-diagnostic/manual-serial-query.json)
is marked as reconstructed because no raw transcript was retained. All accepted
arms restored app-only IQTEL2 and verified radio off; no RF command was issued.

### Next experiment — v4.0 internal-memory canary after reset

At the first guarded boundary, preserve the v3.9 baseline and reset procedure,
then issue exactly one 1,052-byte DMA copy from the existing internal DMA
source buffer to the internal DMA staging buffer. Validate byte-for-byte
equality and CRC before submitting mapped operation 655. This intentional
extra start moves that mapped operation to global start attempt 1,756; the
runner must encode that event order explicitly and must not mislabel the canary
as a mapped operation. Run the RX and TX arms in reversed order, include the
physical identity/image hashes and separate canary/mapped outcomes, and restore
IQTEL2 after each arm. If the internal canary succeeds but mapped PSRAM stalls,
the failure is narrowed to the PSRAM-mapped transfer path, without distinguishing
cache/coherency, address mapping, descriptors, or trigger coupling. If the
canary itself stalls, preserve it as **INCONCLUSIVE** and do not issue another
reset while DMA may remain active.

### v4.0 internal-memory canary — counterbalanced two-board result

The 217,376-byte v4.0 image is SHA-256
`C9AE37E4384648C7770079AD2644114222FA660001C42545F8915F5231DD2BDA`. Its
[build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.0.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-control.json)
pins IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f`, the v3.6 patch
(`2688AE1F1A43E353360C5148FFAD3BBCD5BC89F3037CEC259226D3096DB5B0F8`),
quad PSRAM at 40 MHz, and absent radio initialization.

The first S3-B TX arm exposed a host admission bug after the physical run: the
hardware correctly retained register-snapshot tag 1,755 while the first
post-canary mapped start timed out at 1,756, but the v3.8 validator demanded
that both tags match. The raw log, failed live receipt, flash receipt and
successful restoration are preserved unchanged. The corrected v4 validator
now expects that tag only for the immediate v4.0 timeout while still requiring
1,756 starts and 1,755 completions. The [separate revalidation receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v4.0.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-TX-control/copy-benchmark-revalidated.json)
revalidates the TX raw UART events; it does not overwrite or relabel the
original parser-failure receipt.

Four counterbalanced arms on S3-B / COM27 gave the same outcome by selected
reset channel in both orders:

| Arm order | Selected reset | Internal canary | First mapped follow-up |
|---|---|---|---|
| TX, RX | TX | PASS, 1,052 bytes, CRC32 `F45CB9A4` | Timed out at operation 655 / global start 1,756; **INCONCLUSIVE**. |
| TX, RX | RX | PASS, CRC32 `F45CB9A4` | Completed 1,755 mapped operations / 1,846,116 bytes; CRC32 `76505282`, zero data errors, guards intact. |
| RX, TX | RX | PASS, CRC32 `F45CB9A4` | Same full mapped-epoch PASS and CRC/guard result. |
| RX, TX | TX | PASS, CRC32 `F45CB9A4` | Same operation-655 timeout at global start 1,756; **INCONCLUSIVE**. |

The [S3-B comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.0.0-paired-comparison.json)
binds each arm to its firmware, raw UART, install and baseline-restore hashes.
Every arm passed the 1,099-copy baseline (CRC32 `76505282`, about 6.095 MB/s)
and restored the same app-only IQTEL2 image with PASS and `radio=off`.

The result reproduced on the independently enrolled, same-model S3-A / COM16
in two more counterbalanced pairs. Its first order was RX then TX; its second
was TX then RX. Across both S3s, all four RX-selected-reset arms completed the
mapped epoch, while all four TX-selected-reset arms passed the internal canary
then timed out on the first mapped operation. The [two-board comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.0.0-two-board-replication.json)
links each S3-A arm and the S3-B comparison. Both S3-A and S3-B restored to
the qualified IQTEL2 app and verified radio off after every arm; no RF command
was issued.

All four TX timeouts report the same mapped source offset 15,780, destination
offset 710,020 / address `0x3C0DDDDC`, and destination phase 28. At timeout,
both GDMA start counts are 1,756 with 1,755 EOF completions; RX/TX raw pending
status is `0x21`/`0x09` and both masks are zero; FSM is 3; RX reports unparked
and TX parked; the recorded EXTMEM_REJECT status is zero. No descriptor,
start, or abnormal-EOF error counter rose. These are best-effort register
observations, not coherent freezes, and a zero EXTMEM_REJECT sample does not
exclude a transient event.

The consistent, order-counterbalanced difference is now replicated on two
specimens and supports a reset-selection association for this exact instrumented
workload. It is not a general ESP32-S3 or SDR limit and does not identify the
mechanism.

### v4.1 no-reset internal-canary control — replicated on both S3 boards

The 213,760-byte radio-disabled image is SHA-256
`BCA49E62910B9A8F2C586673E975455F28DD0C0BF8A8CAA7DC442AF1F53A3A9C`; its
[build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.1.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-no-reset-control.json)
pins the same v3.6 GDMA patch and IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f`,
quad PSRAM at 40 MHz, and absent radio initialization.

The accepted [S3-B / COM27 run](../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v4.1.0-no-reset-canary-attempt02/copy-benchmark.json)
and [S3-A / COM16 replication](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.1.0-s3a-no-reset-canary-replication-attempt01/copy-benchmark.json)
both passed the 1,099-copy baseline (CRC32 `76505282`, about 6.094 MB/s),
passed the guarded no-reset checkpoints before and after a 1,052-byte internal
DMA canary (CRC32 `F45CB9A4`), and made zero reset API calls. The immediately
following mapped operation 655 timed out at global start attempt 1,756 on both
boards. Each run had 1,755 completed starts/EOFs, zero reported start, EOF, or
descriptor errors, and a failed mapped transfer whose integrity is
**INCONCLUSIVE**. The stop path issued no further reset.

The [two-board comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.1.0-two-board-comparison.json)
binds both runs to the candidate image, build, UART, flash, and restore hashes.

Both wrappers passed app-only IQTEL2 restoration and verified `radio=off`.
No RF command was issued. A first S3-B runner attempt is retained at
[`preflight rejection and restore`](../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v4.1.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-no-reset-control/restore-S3-B-baseline.json): the flash CLI did not yet admit the new profile, so it made no candidate app write; the baseline restoration passed. The profile admission and its focused tests were corrected before the accepted S3-B attempt.

This reproduces the no-reset mapped stall with and without the internal canary
on both boards and leaves the RX-reset association intact for this specific
workload. It does not show that the canary caused or cured the stall, establish
a hardware mechanism, or characterize an SDR capture path.

### v4.2 ordered dual-channel reset control — six runs on both S3 boards

The radio-disabled v4.2 image is 231,248 bytes with SHA-256
`7F2963A3143BD0385221F191E0FF41E16D2A02867B38F8BEED8965C68248464C`. Its
[build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-order-control.json)
pins IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f`, the v3.6 GDMA patch, quad
PSRAM at 40 MHz, and no radio initialization.

The [comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.2-dual-reset-order-comparison.json)
validates six accepted runs: four on S3-B / COM27 in two counterbalanced run
orders, then an execution-order-reversed pair on S3-A / COM16. Every run passed
the 1,099-copy baseline, two individually guarded one-channel resets at global
attempt 1,755, all four valid parked/radio-off snapshots, and the 1,052-byte
internal-to-internal canary (CRC32 `F45CB9A4`). The run's second trial contains
1,755 mapped copies total: 655 copies precede the reset boundary, and 1,100
copies resume after the canary. Those 1,100 resumed copies completed with CRC32
`76505282`, zero data errors, and intact guards. All six runs report
`BOUNDARY_DUAL_RESET_EPOCH_COMPLETED`.

Both reset orders passed on both boards. The order-specific median second-trial
rates were 2.5048 MB/s for RX→TX and 2.5050 MB/s for TX→RX; these trial rates
include the 655-copy pre-reset prefix, both reset calls, and the internal canary.
Baseline medians were 6.0857 and 6.0854 MB/s respectively. These nearly
identical descriptive statistics show no order-dependent difference in these
six runs. Each candidate app write was ROM-identity and post-flash-status verified, then app-only
IQTEL2 restoration passed with `SAFEINFO radio=off`. The firmware contained no
radio initialization and no RF commands were issued.

This changes the narrow evidence: the earlier TX-only first-boundary timeout
does not recur when both channel resets are issued, regardless of order, on
these two specimens. The dual-reset arms do not isolate whether the RX reset,
the TX reset, or their combination is necessary; they do not establish a GDMA
or PSRAM mechanism and do not qualify capture or streaming.

### v4.3.1 extended epoch, dual reset order pair — S3-B

The [radio-disabled v4.3.1 image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.3.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-control.bin)
is 231,792 bytes with SHA-256
`8EF636A5FD9709DA7E400A770AFFC69A3A01E9E245B92C20C1AE838BFB6793FE`. Its
[build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.3.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-control.json)
pins IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f`, the v3.6 GDMA patch,
quad PSRAM at 40 MHz, and absent radio initialization.

The [hash-bound comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.3.1-extended-epoch-order-pair-attempt03/comparison-receipt.json)
validates RX→TX and TX→RX arms on S3-B / COM27. Both passed the 1,099-copy
baseline, the two separately guarded channel resets at global start attempt
1,755, all four valid parked/radio-off snapshots, a 1,052-byte internal DMA
canary (CRC32 `F45CB9A4`), and a second boundary snapshot at attempt 2,854.
Both arms then timed out on trial operation index 2,413, at global attempt
3,514. The failed operation targets slot 215 (relative destination offset
233,060) from source offset 24,196. The slot index is `2413 % 1099`, so it is
the third visit to that destination slot in the 5,920-operation extended
trial; visits one and two completed. This is a newly identified, testable
lead, not a proven cause.

At timeout, both arms report 3,513 callbacks and RX/TX EOFs against 3,514
starts, FSM state RUN, RX link not parked, TX link parked, zero descriptor
errors, and no external-memory rejection. Both candidates were ROM-identity
and app-write verified; app-only IQTEL2 restores passed and verified
`SAFEINFO radio=off`. The radios were never initialized and no RF command was
issued. Copy integrity after the timeout is **INCONCLUSIVE**. Order reversal
does not change the observed stall in these two runs, but the pair cannot
distinguish repeated-address behavior from cumulative operation count, source
data, or another interaction.

An [independent RX→TX replication on S3-A / COM16](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.3.1-s3a-extended-epoch-replication/dual-reset-order-RX-TX/copy-benchmark.json)
matched the same baseline, reset/canary sequence, attempt-2,854 snapshot, and
timeout signature at global attempt 3,514 / mapped operation 2,413 / slot 215.
The [three-arm comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.3.1-three-arm-replication-comparison.json)
hash-binds this S3-A arm with the two S3-B arms. This makes a single-board
anomaly less likely; S3-A has only been tested in RX→TX order so far.

The initial v4.3.0 candidate preflight rejection, the v4.3.0 `INFO?` identity
mismatch, the v4.3.1 stale setup validator, and the v4.3.1 post-run extended
epoch validator mismatch are retained in separate attempt directories. These
are implementation/host-tool failures, not additional accepted trial
measurements. The accepted attempt03 arm logs and all install/restore receipts
remain unmodified.

### v4.3.1 close plan — updated by the v4.4 experiments

The initial follow-up proposal rotated the entire mapped epoch by one slot.
The first v4.4.0 physical attempt then timed out at operation 654, before the
reset/canary boundary, so it could not answer the intended post-boundary
question. The v4.4.1 design retained the original mapping through the guarded
reset and canary, then rotated only subsequent operations. Its accepted
three-arm result is documented below; the next planned intervention shifts
the second trial's destination base by 32 bytes while preserving phase.

Keep all results scoped to radio-disabled internal-source-to-quad-PSRAM copy
behavior. They do not qualify SDR reception, transmission, or RF sample
transport.

### v4.4.1 post-canary destination rotation — both reset orders and two specimens

The 232,016-byte radio-disabled v4.4.1 image has SHA-256
`B492AEF74E6EFFB18094B6C6F0AE4CE221E770F08CAA9C94ADACBE5F65E1C558`. Its
[build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.4.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate1-control.json)
pins the same IDF/GDMA source revision and radio-off configuration as v4.3.1.
The added rotation starts only after the guarded two-channel reset and passing
internal-memory canary at the first boundary; the first 655 mapped operations
retain the v4.3.1 destination map.

The [hash-bound comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.4.1-post-canary-slot-rotation-control/rotation-comparison.json)
validates three arms: RX→TX and TX→RX on S3-B / COM27, then TX→RX on S3-A /
COM16. Every arm passed the baseline, both guarded reset calls, all four
parked-link hardware snapshots, the 1,052-byte internal-memory canary (CRC32
`F45CB9A4`), and the second boundary snapshot at global attempt 2,854. All
three then timed out on the mapped copy at operation index 2,412 / global
attempt 3,513. The transfer targeted slot 215 at relative offset 233,060 and
address `0x3C0696BC` (phase 28), from source offset 23,144. At timeout, 3,512
callbacks and RX/TX EOFs had completed against 3,513 starts; FSM remained RUN,
RX was unparked, TX was parked, and there were no descriptor errors or
EXTMEM rejects. The mapped-copy disposition remains **INCONCLUSIVE**.

Compared with v4.3.1, source offset changes by one 1,052-byte frame, while
operation and global start count each move by one; the destination slot,
relative offset, phase, and absolute address stay fixed. The same signature
appears under both reset orders on S3-B and on S3-A in TX→RX order. This makes
one fixed source offset, one cumulative attempt count, and a single-board
anomaly less likely explanations. It is localization evidence for the repeated
destination mapping, not a proof of cause. The prior v4.4.0 whole-epoch
rotation arm timed out at operation 654 before the reset/canary boundary and is
context only; it is excluded from the accepted three-arm comparison.

All candidate writes were ROM-identity verified and app-only. Each wrapper
restored the IQTEL2 baseline, verified `SAFEINFO radio=off`, and sent no RF
command. The next radio-off experiment will shift the destination base used by
the second mapped trial by +32 bytes. This retains the 32-byte phase while
changing the absolute PSRAM address, separating a slot-relative lead from a
fixed-address lead.

### v4.5.0 post-canary base shift — both reset orders on S3-B

The 232,176-byte radio-disabled v4.5.0 image has SHA-256
`20BE42D319EC02627293ADF826BBF5B3A58181B632B6C1DCCAF52ACAAEC44173`. Its
[build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-base-shift32-control.json)
pins IDF commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`, the v3.6 GDMA
patch, quad PSRAM at 40 MHz, and no radio initialization. The intervention
retains v4.4.1's post-canary one-slot rotation and advances the mapped trial's
destination base by 32 bytes after the guarded reset and canary. It preserves
the destination phase modulo 32 while changing the absolute PSRAM address.

The [hash-bound comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.5.0-base-shift32-attempt02/base-shift-comparison.json)
validates the matched v4.4.1 TX→RX control and v4.5.0 TX→RX and RX→TX runs on
S3-B / COM27. Both v4.5.0 arms passed the 1,099-operation baseline (CRC32
`76505282`), guarded RX/TX resets in the assigned order, the 1,052-byte
internal-memory canary (CRC32 `F45CB9A4`), and the valid boundary snapshot at
attempt 2,854. Both timed out at attempt 3,513 / mapped operation 2,412 / slot
215 / offset 233,060 / source offset 23,144 / phase 28. The destination
address was `0x3C0696DC`, exactly 32 bytes above the matched v4.4.1 address
`0x3C0696BC`. At timeout the firmware had 3,512 application callbacks and
RX/TX EOFs against 3,513 starts; FSM was RUN, RX was not parked, TX was parked,
and there were no descriptor errors or EXTMEM rejects. Integrity is
**INCONCLUSIVE**.

Reproduction in both reset orders weakens a reset-order-specific explanation.
The same relative mapping and operation recur after the +32-byte move, which
weakens a fixed-absolute-address explanation for the tested displacement. It
does not establish a cause or distinguish destination-slot identity from
operation/source age and other coupled effects. The
[comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.5.0-base-shift32-attempt02/base-shift-comparison.json)
hash-binds the raw UART records, firmware, build receipts, candidate flash
receipts, and app-only IQTEL2 restorations. Both restorations passed identity
checks and `SAFEINFO radio=off`; firmware radio initialization was absent and
no RF command was issued. A preliminary host-admission failure before the
accepted runs did not flash the candidate; its recovery path also left the
board on the verified radio-off baseline.

The v4.6.0 follow-up below completed the one-to-two-slot rotation
comparison in both reset orders. The next registered experiment increases
post-canary rotation from two to three while retaining the +32-byte base shift
and all remaining settings.

### v4.6.0 post-canary two-slot rotation — both reset orders on S3-B

The 232,192-byte radio-disabled v4.6.0 image has SHA-256
`48E2B846B6711A6C6755FBBAC6F87CAE30A0544A0FD2BD149E081FFC1CD8C73A`. Its
[build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate2-base-shift32-control.json)
pins IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f`, the v3.6 GDMA patch,
quad PSRAM at 40 MHz, and no radio initialization. It retains the v4.5.0
+32-byte mapped-trial-1 destination base shift and changes only post-canary
destination rotation from one to two slots beginning at operation 655.

The [hash-bound comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.6-post-canary-rotate2-base-shift32-attempt02/rotation-comparison.json)
validates TX→RX and RX→TX arms on S3-B / COM27 and revalidates the matched
v4.4.1/v4.5.0 control evidence. Both v4.6.0 arms passed the 1,099-operation
baseline (CRC32 `76505282`), guarded resets, internal-memory canary (CRC32
`F45CB9A4`), and both boundary snapshots. Both timed out at global attempt
3,512 / mapped operation 2,411 / destination slot 215 / source offset 22,092 /
destination offset 233,060 / phase 28 / address `0x3C0696DC`. Each had 3,511
callbacks and RX/TX EOFs versus 3,512 starts, with no descriptor errors or
EXTMEM reject. Copy integrity remains **INCONCLUSIVE**.

Compared with v4.5.0's operation 2,412 / source offset 23,144 timeout, the v4.6.0
signature stayed at slot 215 and the same destination address, offset, and
phase while moving one operation and one source payload earlier. This matches
the preregistered slot-following signature rather than operation/source age,
but does not identify the underlying mechanism or validate a completed copy.
Both app-only IQTEL2 restores passed, verified `SAFEINFO radio=off`, and no RF
command was sent. The [comparison script](../specimens/s3-psram-probe/compare_v460_destination_rotate2.py)
regenerates the receipt and verifies raw UART and installation/restoration
hashes. The [attempt01 failure record](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.6-post-canary-rotate2-base-shift32-attempt01/dual-reset-order-TX-RX/host-admission-failure.json)
records the observed profile-admission `ValueError` before serial acquisition;
raw runner stdout was not retained. The candidate app install and IQTEL2
restoration receipts passed, and the attempt is excluded from measured arms.

Next increase post-canary rotation from two to three while retaining the
+32-byte base shift, source sequence, stride, reset/canary boundary, backlog,
and 5,920-operation epoch. The slot-following prediction is operation 2,410 /
slot 215 / source offset 21,040 / destination offset 233,060 / address
`0x3C0696DC` / phase 28. The operation/source-age prediction is operation
2,411 / slot 216 / source offset 22,092 / destination offset 234,144 / address
`0x3C069B18` / phase 24. Record either signature as **INCONCLUSIVE** unless the
whole mapped interval completes and integrity checks pass; restore the
qualified IQTEL2 baseline after each arm.

### v4.7.0 post-canary three-slot rotation — both reset orders on S3-B

The 232,192-byte radio-disabled v4.7.0 image has SHA-256
`24AF17596ED5B75847132367C13E49720F6DC3DCFE8568AB364589AF74003E6F`. Its
[build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift32-control.json)
pins IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f`, the v3.6 GDMA patch,
quad PSRAM at 40 MHz, and no radio initialization. It retains v4.6.0's
+32-byte destination base shift for mapped trial 1 and changes only
post-canary rotation from two slots to three, beginning at operation 655.

The [hash-bound comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.7-post-canary-rotate3-base-shift32-attempt02/rotation-comparison.json)
validates TX→RX and RX→TX on S3-B / COM27 and revalidates the v4.6.0 pair.
Both v4.7 arms passed the 1,099-copy baseline (CRC32 `76505282`), both
guarded resets, internal canary (CRC32 `F45CB9A4`), and both boundary snapshots.
Each then timed out at global attempt 3,511 / operation 2,410 / destination
slot 215 / source offset 21,040 / destination offset 233,060 / phase 28 /
address `0x3C0696DC`. Each had 3,510 callbacks and RX/TX EOFs against 3,511
starts, no descriptor errors, and no EXTMEM reject. The mapped copy-integrity
result is **INCONCLUSIVE**.

Relative to v4.6.0, the destination slot, offset, absolute address, and phase
remain fixed while operation and source position each move earlier by one
1,052-byte copy. This matches the preregistered slot-following signature in
both reset orders and rejects the tested fixed operation/source-age signature
for these arms. The exact address and phase remain coupled to that logical
slot, so this is not root-cause attribution. The [comparison script](../specimens/s3-psram-probe/compare_v470_destination_rotate3.py)
checks both raw UART timeouts, firmware/build/flash/restore hashes, reset and
canary evidence, and the matched v4.6.0 arms.

The initial TX→RX wrapper attempt installed the candidate but the Python host
runner rejected its profile before serial acquisition. The [failure record](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.7-post-canary-rotate3-base-shift32-attempt01/dual-reset-order-TX-RX/host-admission-failure.json)
links the PASS app install and IQTEL2 restore receipts; raw runner stdout was
not retained. It is excluded from measurements. The accepted pair also passed
app-only baseline restoration and verified `SAFEINFO radio=off`; no RF command
was issued.

Next retain rotation 3, reset/canary order, source mapping, stride, backlog,
operation age, and epoch, and change only the mapped-trial-1 destination base
shift from +32 to +36 bytes. At the slot-following operation 2,410 / slot 215 /
source offset 21,040 / destination offset 233,060, the predicted address moves
to `0x3C0696E0` and phase 0. The alternative operation/source-age signature is
operation 2,411 / slot 216 / source offset 22,092 / destination offset 234,144 /
address `0x3C069B1C` / phase 28. +36 remains four-byte aligned. This changes
absolute address and phase together; either timeout remains **INCONCLUSIVE**.

### v4.8.0 mapped-trial-1 base shift +36 — both reset orders on S3-B

The 232,192-byte radio-disabled v4.8.0 image has SHA-256
`052E2092985F9D007BC1A1B6370055D3A93BF5CFC27DBCBD322FE85FC46136AA`.
Its [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift36-control.json)
pins IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f`, the v3.6 GDMA patch,
quad PSRAM at 40 MHz, and no radio initialization. It holds post-canary
rotation=3 and advances only the mapped-trial-1 destination base shift from
+32 to +36 bytes.

The [hash-bound comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.8-post-canary-rotate3-base-shift36-attempt02/destination-base-shift-comparison.json)
validates S3-B / COM27 in TX→RX and RX→TX order and revalidates v4.7.0. Both
arms passed the 1,099-copy baseline (CRC32 `76505282`), guarded resets, the
1,052-byte internal-memory canary (CRC32 `F45CB9A4`), and both boundary
snapshots. Both then timed out at global attempt 3,496 / mapped operation
2,395 / slot 200 / source offset 5,260 / destination offset 216,800 / phase 28
/ address `0x3C06575C`. Each had 3,495 application callbacks and RX/TX EOFs
against 3,496 starts, with no descriptor errors or EXTMEM reject. Copy
integrity remains **INCONCLUSIVE**.

Relative to v4.7.0, the timeout moved 15 operations, source payloads, and
slots earlier and to another absolute address, but retained modulo-32 phase
28. The same signature in both reset orders weakens a reset-order explanation.
The preserved phase correlation motivates a +40-byte phase perturbation, but
operation, source, slot, address, and other device state remain coupled; the
comparison establishes no mechanism. Candidate app writes and IQTEL2 app-only
restores passed identity checks and verified `SAFEINFO radio=off`; no RF
command was sent.

The initial `attempt01` TX→RX run also captured the timeout, then exposed a
host-side `KeyError` while assembling the unexpected-timeout receipt. Its
candidate write and restore receipts passed. It is retained separately and
excluded from the comparison. The corrected `attempt02` runner completed both
order arms without host errors. The
[comparison script](../specimens/s3-psram-probe/compare_v480_destination_rotate3_base_shift36.py)
hash-checks both arms' raw UART, firmware, build, flash, and restore receipts.

Next change only the mapped-trial-1 base shift from +36 to +40 bytes. The
operation/source-age hypothesis predicts the same operation 2,395 / slot 200 /
source 5,260 / destination offset 216,800 at address `0x3C065760` / phase 0.
If phase 28 is the immediate discriminator, the next slot predicts operation
2,396 / slot 201 / source 6,312 / destination offset 217,884 / address
`0x3C065B9C` / phase 28. These are preregistration predictions, not evidence;
an observed timeout remains **INCONCLUSIVE** until the full copy integrity
criterion passes. Restore the qualified IQTEL2 baseline after each arm.
### v4.9.0 mapped-trial-1 base shift +40 — both reset orders on S3-B

The 232,224-byte radio-disabled v4.9.0 image has SHA-256
52984A4AEAB9EAE7E06B3E2A797C5D1674C79FBC7A6F107510B30F6A179D1D80.
Its build receipt pins IDF b774170ff46c393eeb5e495ea37936038d3f4f4f,
the v3.6 selective-reset patch, quad PSRAM at 40 MHz, and no radio
initialization. It retains rotation=3 and changes only the mapped-trial-1
destination base shift from +36 to +40 bytes.

The [comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.9-post-canary-rotate3-base-shift40-attempt04/destination-base-shift-comparison.json)
hash-validates the S3-B / COM27 TX→RX and RX→TX arms and revalidates v4.8.
Both passed the 1,099-copy baseline (CRC32 76505282), guarded resets,
internal canary (CRC32 F45CB9A4), and boundary snapshots, then produced the
same unregistered timeout at global attempt 3,513 / operation 2,412 / slot 217
/ source offset 23,144 / destination offset 235,228 / address 0x3C069F5C /
phase 28. Both had 3,512 callbacks and RX/TX EOFs against 3,513 starts, no
descriptor errors, and no EXTMEM reject. Copy integrity is **INCONCLUSIVE**.
The timeout moved 17 operations and slots later than v4.8, but its phase,
source, slot, address, and operation age remain correlated.

Attempts01–03 retain host admission and validator failures separately; every
attempt restored the radio-off IQTEL2 baseline. The accepted pair is the
error-free attempt04 comparison. The +40-byte shift results are evidence, not
a cause diagnosis.

### v4.10.0 mapped-trial-1 base shift +44 — same pre-reset timeout in both orders

The 232,224-byte radio-disabled image has SHA-256
92FD5466702D46DFBCA28FEE32511569FD308050836A9D7BE01A4C862C1717C7.
The build retains the IDF/v3.6 driver patch and rotation=3 and changes only
the mapped-trial-1 base shift to +44 bytes.

The [comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.10-post-canary-rotate3-base-shift44-attempt05-RX-TX/destination-base-shift-comparison.json)
validates corrected-wrapper TX→RX and RX→TX runs on S3-B / COM27. Each passed
the 1,099-copy baseline, then stalled at global start 1,751 / operation 650 /
slot 650 / source offset 10,520 / destination offset 704,600 / address
0x3C0DC8DC / phase 28. Both captured 1,749 callbacks and RX/TX EOFs against
1,750 starts; descriptor errors and EXTMEM reject were zero. The timeout is
before the first planned reset at 1,755: neither reset order was reached and
the pair contains no reset records, hardware snapshots, canary, or boundary
snapshot. The registered +44 signatures at 3,496 and 3,498 were not reached.
Both arms are **INCONCLUSIVE** for copy integrity and mechanism attribution.

Initial attempt01 was blocked by the flasher's missing v4.10 capability choice.
Attempts02–03 retained the same physical timeout but exited nonzero in stale
wrapper receipt checks; corrected repeats are attempt04–05. Every attempt
restored the qualified IQTEL2 baseline and verified radio off. No RF command
was issued. The comparator revalidates raw UART, exact image/build/flash/restore
hashes, and the v4.9 pair.

Next preregister v4.11 with only a +48-byte mapped-trial-1 base shift. At
operation 650 / slot 650 / source offset 10,520 / destination offset 704,600,
predict address 0x3C0DC8E0 / phase 0. A timeout at that same operation would
show phase 28 is not necessary for this failure. If it passes, address and
phase still move together; a later +76-byte same-phase, different-address
arm could further examine their association. Any timeout remains
**INCONCLUSIVE**.

### v4.11 mapped-trial-1 base shift +48 — same timeout in both reset orders

The corrected-wrapper TX→RX and RX→TX pair is recorded in the
[hash-bound comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v411-retry2/dual-reset-order-RX-TX/destination-base-shift-comparison.json).
Both arms passed the baseline, then timed out before any boundary reset at
attempt 1,752 / operation 651 / slot 651 / source offset 11,572 / destination
offset 705,684 / address `0x3C0DCD1C` / phase 28. Counts were 1,750 callbacks
and RX/TX EOFs against 1,751 starts, with zero descriptor errors and no
EXTMEM reject. No reset/canary evidence exists; mapped-copy integrity is
**INCONCLUSIVE**. Both app-only restores passed and verified radio off.

Against v4.10 (+44), the +48 shift advanced the timeout one operation while
keeping phase 28. Since operation, source and absolute address changed too,
this strengthens a phase association but does not isolate a cause. Initial
host/validator failures are preserved in
[retry1](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v411-retry1/dual-reset-order-TX-RX/launch-status.json)
and the [first attempt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v4.11.0-post-canary-rotate3-base-shift48-TX-RX/launch-status.json).

Next change only the mapped-trial-1 destination base shift to +52 bytes. If
phase 28 tracks, preregister attempt 1,753 / operation 652 / slot 652 / source
12,624 / destination 706,768 / address `0x3C0DD15C` / phase 28. Unexpected
outcomes remain **INCONCLUSIVE**; do not infer a GDMA/PSRAM mechanism.

### v4.12 mapped-trial-1 base shift +52 — registered timeout in both orders

The [v4.12 comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4120-destination-rotate3-base-shift52-retry2/dual-reset-order-RX-TX/destination-base-shift-comparison.json)
validates the candidate image/build identity, raw UART timeout events, both
S3-B / COM27 reset-order configurations, and each baseline restoration. The
first host attempt is also recorded: an old +48 maximum rejected the new +52
configuration before any trial/reset; the candidate was restored and radio-off
verified before the runner was corrected.

Both accepted arms passed the baseline (1,099 copies, CRC32 `76505282`) and
matched the preregistered timeout at attempt 1,753 / operation 652 / slot 652 /
source 12,624 / destination 706,768 / address `0x3C0DD15C` / phase 28. There
were 1,751 callbacks and RX/TX EOFs against 1,752 starts, zero descriptor
errors, and no EXTMEM reject. Neither reset nor canary ran, so integrity and
cause are **INCONCLUSIVE**; the reset-order factor remains untested. Both
restores passed and verified radio off; no RF command was issued.

The +44/+48/+52 sequence has a one-operation advance for each +4-byte shift at
the same destination phase, but payload, operation, destination offset and
absolute address vary with it. This is an association, not a cause. Next vary
only the mapped-trial-1 base shift from +52 to +84 bytes. The +32-byte change
preserves phase at the same operation and moves the absolute destination
address. If the operation-652 signature remains, predict attempt 1,753 / slot
652 / source 12,624 / destination 706,768 / address `0x3C0DD17C` / phase 28.
This is an address contrast at fixed logical position; deviations remain
**INCONCLUSIVE**.

### v4.13.1 mapped-trial-1 base shift +84 — timeout before reset in both orders

The corrected v4.13.1 image and both S3-B / COM27 order arms are revalidated by
the [v4.13.1 comparison tool](../specimens/s3-psram-probe/compare_v4131_destination_rotate3_base_shift84.py)
and its [comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.13.1-corrected-base-shift84-retry1/dual-reset-order-RX-TX/destination-base-shift-comparison.json).
Each arm passed the 1,099-copy baseline (CRC32 `76505282`) and then timed out
before the first reset at global attempt 1,753 / trial operation 652 / slot 652
/ source offset 12,624 / destination offset 706,768 / address `0x3C0DD17C` /
phase 28. No reset, snapshot, or canary ran, so reset order was configured but
not exercised and copy integrity remains **INCONCLUSIVE**. Both restores passed
and verified `SAFEINFO radio=off`.

### v4.14.0 mapped-trial-1 base shift +85 — both reset orders pass

The 232,336-byte v4.14.0 image SHA-256 is
`7647C03239BB6447A08F004502C0E382DD1F57CB5573E5787B799C4D44570307`.
The [comparison tool](../specimens/s3-psram-probe/compare_v4140_destination_rotate3_base_shift85.py)
hash-checks the pinned build and image, candidate flash and restore receipts,
report/UART agreement, reset sequence, four hardware snapshots, canary, and
both opposite-order runs. TX→RX and RX→TX each passed the baseline (1,099
copies, CRC32 `76505282`), both channel resets at mapped operation 655, the
internal canary (CRC32 `F45CB9A4`), and the 5,920-operation mapped epoch (CRC32
`1A4E76D8`, 7,020 callbacks). Data and guard errors were zero; GDMA diagnostic
counts matched application callbacks. Both arms restored app-only to the
qualified IQTEL2 image and verified radio off. No radio initialization, RF
capture or transmission occurred.

The [comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.14.0-final-host-fix/dual-reset-order-RX-TX/destination-base-shift-comparison.json)
records an **INCONCLUSIVE** +84/+85 causal comparison while the +85 physical
pair itself is **PASS**. The +84 arms timed out at operation 652, address
`0x3C0DD17C` / phase 28; +85 advances that same logical destination to
`0x3C0DD17D` / phase 29, passes it, reaches the reset/canary boundary, and
completes. Since the image and base shift change together and each setting is
represented by one board/image, the outcome is an intervention-associated
difference, not proof of a one-byte alignment cause or a GDMA/PSRAM diagnosis.

### v4.15.0 mapped-trial-1 base shift +86 — two-board replication PASS

The 232,336-byte image SHA-256 is
`0563267E9C7EF61BF17A3AEA3FC4DCA3CACA2A3DD1DAF5980388D448A262AE62`; its
build receipt pins the patched ESP-IDF v3.6 worktree, quad PSRAM at 40 MHz,
and no radio initialization. The [S3-B comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v4.15.0-shift86/dual-reset-order-RX-TX/destination-base-shift-comparison.json)
validates the RX→TX/TX→RX pair on COM27. The [S3-A replication comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v4.15.0-shift86-board-replication/dual-reset-order-RX-TX/destination-base-shift-comparison.json)
validates the same image on COM16 in both orders.

All four arms passed the baseline (1,099 copies, CRC32 `76505282`), two
channel resets at operation 655, internal-memory canary (CRC32 `F45CB9A4`),
and 5,920-operation mapped epoch (CRC32 `1A4E76D8`, 7,020 callbacks).
Contents, guards, reset snapshots, callback/EOF consistency, identity-bound
candidate writes, and IQTEL2 radio-off restorations passed. No RF command was
sent.

The physical +86 result is **PASS_BOTH_RESET_ORDERS on both boards**. The
+84/+85/+86 causal comparison remains **INCONCLUSIVE**: +84 timed out before
reset, while +85 and +86 completed, but each shift uses a different firmware
build. Two boards now support the repeatability of the +86 image; they do not
identify the failure mechanism or establish population-wide reliability.

Next preregister +87 bytes while holding source mapping, stride, rotation,
reset/canary boundary and operation epoch fixed. Predict address
`0x3C0DD17F` / phase 31 at the +84 timeout's logical destination. Run both
reset orders on the same registered image, preserve raw UART and exact build
identities, and restore IQTEL2 radio-off after each arm. Keep the result
evidence scoped to synthetic internal-memory-to-PSRAM copies.

### v4.16.0 mapped-trial-1 base shift +87 — four-arm, two-board pair PASS

Image SHA-256:
`9F6738E7061DE200768504A220E2D748289DFBDBB79C0F83074041B026231D64`.
Build-receipt SHA-256:
`DB060B6CD4F88178D3FB480E7275CEE4E24BF8131A0F216724E0D3FC6FB4EF4E`.
The image used pinned ESP-IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f`,
quad PSRAM at 40 MHz, and no radio initialization.

The v4.16.0 image passed RX→TX and TX→RX on S3-B / COM27, then both orders on
S3-A / COM16. Every run passed 1,099 baseline copies (CRC32 `76505282`), two
guarded resets at operation 655 in the configured order, one internal-memory
canary (CRC32 `F45CB9A4`), and the 5,920-operation mapped epoch (CRC32
`1A4E76D8`, 7,020 callbacks). Copy integrity, guards, four boundary snapshots,
and GDMA diagnostics passed. All candidate app writes and IQTEL2 restorations
passed enrolled ROM identity and application verification; every final status
reported radio off. No RF command was sent.

The [aggregate comparison receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.16.0-shift87-cross-board-pair-comparison.json)
is reproducible with the [v4.16.0 verifier](../specimens/s3-psram-probe/compare_v4160_destination_rotate3_base_shift87.py).
It checks all four arms, raw UART, exact firmware/build hashes, reset
sequence, canary, and restoration identity. Two earlier host validation
attempts stopped before trials or resets and restored the baseline; the final
four-arm result excludes those preflight failures.

The +87 physical result is **PASS_BOTH_RESET_ORDERS_ON_BOTH_BOARDS**. The
+84/+85/+86/+87 mechanism comparison remains **INCONCLUSIVE** because every
offset changes firmware image and allocation slack. The next useful test is a
single-image runtime offset control with a fixed-size allocation covering
+84…+87. This keeps source mapping, stride, rotation, reset/canary boundary,
and epoch fixed while varying the in-buffer destination offset; both boards
and both reset orders will be counterbalanced, with radio initialization
absent.

### v4.18 equal-phase address discriminator — two boards, both orders — 2026-12-02

All 16 accepted arms use one v4.18 radio-off image and a fixed 1,191,345-byte
destination allocation with +117 bytes of shift slack. On S3-A / COM16 and
S3-B / COM27 in both RX-TX and TX-RX orders, +84 and +116 matched the
registered timeout at attempt 1,753 / operation 652 / destination offset
706,768. The addresses were `0x3C0DD17C` and `0x3C0DD19C`, 32 bytes apart at
phase 28. Each passed the 1,099-copy baseline, but mapped integrity remains
**INCONCLUSIVE** because these arms never reach the reset boundary.

+85 and +117 both passed the baseline, ordered resets, four valid parked-state
snapshots, internal canary CRC32 `F45CB9A4`, and full 5,920-copy epoch CRC32
`1A4E76D8` with 7,020 callbacks in all eight remaining board/order arms. Their
operation-652 target addresses were `0x3C0DD17D` and `0x3C0DD19D`, 32 bytes
apart at phase 29. All 16 arms restored IQTEL2 and radio-off status. The
[comparison validator](../specimens/s3-psram-probe/compare_v418_phase_address_discriminator.py)
checks the report against raw UART and the image/build/flash/restore evidence.

This gives a strong modulo-32 association across both boards and reset orders:
phase 28 timed out at two addresses, phase 29 completed at two addresses. Every
phase-28 timeout snapshot recorded 1,751 RX and TX EOFs against 1,752 starts,
zero descriptor errors and no EXTMEM_REJECT, with RX unparked and TX parked.
It does not identify whether phase, another 32-byte-periodic bus behavior, or a
specific interaction is causal. Four earlier v4.18 attempts exposed and
corrected profile admission, allocation accounting and case-sensitive address
validation defects; each preserved its own receipt and IQTEL2 restore, and
none is counted as an admitted arm.

The v4.19 phase sweep, board replication and selected order comparisons are
complete; see the later addendum below for the current interpretation and next
discriminator.

### v4.19 two-board/order replication and corrected phase interpretation

The single 251,216-byte v4.19 image (`28B6AD6EE11F918EAD1D0D80D4403CD8F4D3826FD26997D7C7F3920D76F9D787`)
was tested on S3-B / COM27 and S3-A / COM16. Each full 34-offset RX→TX sweep
produced 25 PASS, 9 INCONCLUSIVE, 0 FAIL and 34 radio-off app restores. The
two-board full-sweep signatures match at every offset. The selected TX→RX
subset contains 18 arms per board; across both boards and orders, all 72
selected arms match at each of the 18 shifts, and every restore verified
radio off. Only +84 and +116 meet the registered timeout signature across all
four board/order arms. The +92 reset/canary summary-versus-raw-event mismatch
remains INCONCLUSIVE. No radio initialization or RF command was used.

The reproducible schedule audit is
[`analyze_v419_stride_alignment.py`](../specimens/s3-psram-probe/analyze_v419_stride_alignment.py),
with the
[JSON receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v419-stride-alignment-analysis.json)
and [table](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v419-stride-alignment-analysis.md).
It validates setup/base phase and trial-0 baseline evidence across all 68
per-arm receipts, and checks all 18 raw timeout tuples against operation
index, slot, source offset, destination offset, full destination address,
phase and transfer length. It also reconstructs the complete trial-0 and
mapped-trial-1 phase histories. The 1,084-byte stride is 28 modulo 32 and 0
modulo 4. Trial 0
uses origin phase 24 and visits phase 28 137 times before passing. In the
mapped trial, all nine timeout bases on each board are four-byte aligned, all
25 passing bases are not, and each timeout follows 81–302 earlier successful
phase-28 starts. Complete mapped PASS epochs have zero phase-28 starts. Thus
phase 28 is not a sufficient condition by itself, but the mapped outcome is
confounded with base alignment because the 1,084-byte stride preserves each
base's modulo-4 class.

### v4.20 discriminator design — before build

Use one radio-off image, a fixed destination allocation sized for stride 1,085
plus the maximum +117-byte shift, and runtime controls for mapped-trial stride,
base shift, and pre-boundary slot rotation. Trial 0 stays unshifted at the
original 1,084-byte stride; the mapped-trial post-boundary rotation remains 3
from global operation 655. Since a 1,085-byte stride increases the logical
destination span by 1,098 bytes, the allocation must be common across arms and
trailing guards must be checked at the selected logical endpoint.

The preregistered 1,085-byte primary cells are:

| Base shift | Base phase mod 32 | Pre-boundary rotation | Operation 652 | Operation 653 |
|---:|---:|---:|---:|---:|
| +84 | 12 | 4 | 28 | 25 |
| +87 | 15 | 5 | 28 | 25 |
| +84 | 12 | 3 | 31 | 28 |
| +87 | 15 | 4 | 31 | 28 |

The table and full operation-window calculations are generated and checked by
[`plan_v420_stride_rotation_matrix.py`](../specimens/s3-psram-probe/plan_v420_stride_rotation_matrix.py)
in the [offline plan receipt](../evidence/offline/s3-psram-copybench-20261203-v420-stride-rotation-plan.md).

All four cells have 20 earlier phase-28 destination starts before operation
652. The matched target cells cross base modulo-4 class while holding phase
and phase history constant; their absolute destination addresses differ by
1,088 bytes. The phase-31 cells place phase 28 at operation 653, providing a
near-boundary operation control. Preregister operations 650–654 as the primary
window and completion of all 5,920 mapped operations as the secondary outcome.
Include same-image 1,084-byte, pre-rotation-zero +84/+87 anchors. Report full
destination addresses and raw timeout tuples. A timeout is INCONCLUSIVE until
copy integrity completes; no result alone establishes a controller or memory
root cause. Validate the schedule and offline signatures before compiling,
then start with S3-B and restore its IQTEL2 radio-off baseline after every arm.
Only replicate informative cells on S3-A if the first-board results justify it.

### v4.20 physical outcome — 2026-12-03

The six preregistered cells ran on S3-B / COM27 with the same 252,032-byte
radio-off image (`75E8FF2A08A6A36FEFCE6C2FBD98F7A002868757C007B22910A07526DD40E6FE`),
fixed 1,192,443-byte destination allocation, and RX→TX reset order. All six
app installations and IQTEL2 app-only restorations passed with radio off.
The [generated summary](../evidence/physical/auxiliary/s3-psram-copybench-v420-stride-rotation/v420-matrix-summary.md)
and its JSON counterpart validate and link each raw receipt.

| Cell | Mapping | Disposition |
|---|---|---|
| v4.19 anchor | +84 / 1084 / pre-rotation 0 | **INCONCLUSIVE**: DMA timeout at operation 652, phase 28, address `0x3C0DD17C`; mapped integrity did not complete |
| v4.19 control anchor | +87 / 1084 / 0 | **PASS**: 5,920 mapped operations |
| phase 28, base phase 12 | +84 / 1085 / 4 | **PASS**: phase 28 at operation 652; CRC, guards, and canary pass |
| phase 28, base phase 15 | +87 / 1085 / 5 | **PASS**: phase 28 at operation 652; CRC, guards, and canary pass |
| phase 31, base phase 12 | +84 / 1085 / 3 | **PASS**: phase 28 moves to operation 653; CRC, guards, and canary pass |
| phase 31, base phase 15 | +87 / 1085 / 4 | **PASS**: phase 28 moves to operation 653; CRC, guards, and canary pass |

The result is 5 PASS, 1 INCONCLUSIVE, and 0 FAIL. Since stride, slot
rotation, and the absolute address sequence changed together, the passing
1085-byte cells show only that phase 28 alone is insufficient to explain the
single timeout. They do not isolate a cause. Each tuple ran once; diagnostic
callbacks and register snapshots may affect timing. Next, repeat the timeout
anchor against a passing control, then vary one schedule factor at a time. No
RF activity was used.

### v4.20 interleaved repeatability — 2026-12-03

After the six-cell matrix, S3-B / COM27 ran four additional arms with the same
252,032-byte image in ABBA order: +84/1084/0, +87/1084/0, +87/1084/0,
+84/1084/0. Both +84 anchors reproduced the operation-652 phase-28 timeout
at `0x3C0DD17C`, remaining INCONCLUSIVE for mapped integrity. Both +87 controls
passed all 5,920 mapped operations with CRC `1A4E76D8`. All four app installs
and IQTEL2 app-only radio-off restores passed. No RF commands were used.

The [validated repeatability summary](../evidence/physical/auxiliary/s3-psram-copybench-v420-repeatability-20261203/v420-repeatability-summary.md)
links the raw receipts; its generator is
[`summarize_v420_repeatability.py`](../specimens/s3-psram-probe/summarize_v420_repeatability.py).
This is two repetitions per tuple on one board, not evidence of a hardware
cause. The +84/+87 contrast also changes base modulo-four phase.

The v4.21 phase-preserving rotation discriminator is complete. It varied
pre-boundary slot rotation 0 versus 8 at fixed base shifts +84 and +87, with
stride 1,084 and post-boundary rotation 3 unchanged. The eight-slot shift
moved each operation-652 address by 8,672 bytes while preserving every
pre-boundary modulo-32 phase. Both +84 cells timed out at operation 652,
phase 28; both +87 cells passed all 5,920 mapped operations with CRC
`1A4E76D8`, guards, and internal canary. This indicates that the tested
slot/address sequence shift did not change the observed outcome at either
base shift. It does not prove that phase causes the base-shift contrast.

The [receipt-validated physical summary](../evidence/physical/auxiliary/s3-psram-copybench-v421-phase-preserving-rotation/attempt02/v421-phase-preserving-rotation-summary.md)
links each run, UART log, exact candidate, build, flash, and restore receipt.
Its generator is
[`summarize_v421_phase_preserving_rotation.py`](../specimens/s3-psram-probe/summarize_v421_phase_preserving_rotation.py).
The [offline schedule](../evidence/offline/s3-psram-copybench-20261203-v421-phase-preserving-rotation-plan.md)
contains the tested tuples and phase/address calculations. The image had no
radio initialization; candidate and restored-image SAFEINFO checks showed
radio off. This was memory-copy testing only, with no RF operation.

The +84 runs stopped before the first configured boundary reset and therefore
executed none; each +87 pass executed both RX-then-TX reset records and the
internal canary. The
[v4.20/v4.21 snapshot comparison](../evidence/physical/auxiliary/s3-psram-copybench-v421-phase-preserving-rotation/attempt02/v420-v421-timeout-snapshot-comparison.md)
validates five preserved +84 operation-652 timeouts. Their GDMA snapshots are
identical field for field, including the v4.21 rotation-8 arm where the
destination address moves by 8,672 bytes. Each has 1,752 start attempts and
1,751 RX normal-EOF, TX-EOF, and application callbacks; the post-timeout
snapshot reports FSM RUN, no descriptor errors or extmem rejection, RX
unparked, and TX parked. This is a repeatable endpoint signature in the
retained measurements, not a root-cause result; register reads are not a
frozen hardware capture.

Next, derive passive software-side records for the RX cache-alignment split
buffers and mounted descriptor geometry around operation 652. The pinned
helper plus the v4.21 build's 32-byte data-cache-line setting gives
4/1,024/24-byte RX segments at phase 28 and 1/1,024/27-byte segments at phase
31 for a 1,052-byte transfer. The
[offline geometry report](../evidence/physical/auxiliary/s3-psram-copybench-v421-phase-preserving-rotation/attempt02/v420-v421-rx-cache-split-geometry.md)
compares all ten v4.20/v4.21 operation-652 cells. Phase-28 split lengths also
occur in completed v4.20 +84/1085 and +87/1085 cases, so lengths alone do not
account for the timeout. Add passive software-owned split pointer/length and
link-list-head records, without MMIO reads or descriptor-memory inspection in
the time-critical path. Compare a phase-28 timeout with a phase-28 completed
control before preregistering another physical arm. There was one v4.21 run
per tuple, so the result remains scoped to S3-B and the tested instrumented
schedule.

### v4.22 transaction-geometry capture — 2026-12-03

The v3.7 passive instrumentation captured the software-owned transaction at
global start attempt 1,752 on S3-B / COM27. At +84/1084/0 it recorded one TX
node, one RX node, four RX links, zero mount errors, and a 4/1,024/24-byte RX
split before the known operation-652 timeout. The host validated the geometry
and preserved copy integrity as **INCONCLUSIVE**. At +87/1084/0 it recorded a
1/1,024/27-byte split and the mapped epoch passed 5,920 operations with CRC
1A4E76D8, guards, and canary passing. Both app-only restores verified the
IQTEL2 baseline and radio-off state.

The [geometry journal](S3-PSRAM-GDMA-TRANSACTION-GEOMETRY.md) links the exact
image, patch manifest, raw UART logs, benchmark receipts, and restores. The
build now verifies the geometry compile definition in the actual compiler
command. First and second attempts that exposed host manifest and compile
receipt bugs remain retained but excluded from accepted evidence. The split
lengths correlate with these two outcomes but do not establish causation.

**Cross-board replication completed:** the exact v4.22 image and +84/+87 tuple
pair ran on S3-A / COM16. Its +84 cell reproduced the operation-652 timeout
with measured 4/1,024/24-byte geometry (**INCONCLUSIVE** integrity); +87
passed all 5,920 mapped operations with CRC `1A4E76D8` and measured
1/1,024/27-byte geometry. The same pair was previously measured on S3-B /
COM27. Candidate installs and app-only baseline restores passed on both
boards, with radio off verified after every run. The updated
[v3.7 manifest](../specimens/s3-psram-probe/patches/gdma-transaction-geometry-v3.7-manifest.json)
and [geometry journal](S3-PSRAM-GDMA-TRANSACTION-GEOMETRY.md) link the receipts.

**Same-image follow-up completed:** the v4.20.1 geometry image was run on
S3-B / COM27 at +84/1085/4 (PASS) and +84/1084/0 (operation-652 timeout).
At global attempt 1,752, both had the identical 4/1,024/24-byte RX split,
1 TX and 1 RX data node, four RX links, successful mount results, and phase 28.
The completed cell passed all 5,920 mapped operations with CRC `1A4E76D8`; the
timeout remains **INCONCLUSIVE** for copy integrity. The images were identical
and radio remained off. The timeout endpoint also exactly matches the retained
v4.21 +84 snapshot, including transaction geometry. This rules out split shape
alone as a sufficient explanation, while address, stride, rotation and phase
history remain confounded. See the
[reproducible comparison](../evidence/offline/s3-psram-copybench-20261203-v4201-transaction-geometry-comparison.md)
and the detailed [journal](S3-PSRAM-GDMA-TRANSACTION-GEOMETRY.md).

**Source trace and predecessor lead completed:** the pinned application-to-IDF
path now records RX split preparation, cache handling, link mounting, RX-then-TX
start, RX EOF merge, and callback publication in the
[transaction-geometry journal](S3-PSRAM-GDMA-TRANSACTION-GEOMETRY.md). Although
the same-image PASS and timeout have identical physically measured geometry at
operation 652, the acknowledged mapping projects different immediate
predecessors at operation 651: timeout `0x3C0DCD40`, split 0/1,024/28 bytes;
PASS `0x3C0DE0BF`, split 1/1,024/27 bytes. Those predecessor values are
source-derived projections, not physical captures. The [offline crossover
plan](../evidence/offline/s3-psram-copybench-20261203-v4201-op651-alignment-crossover-plan.md)
moves operation 651 by one byte while preserving the corresponding measured
operation-652 target. It also changes the gap between writes, so this is a
discriminator for the predecessor address/split/adjacency group, not proof of a
cache, GDMA, PSRAM, or silicon cause.

**v4.23 operation-651 prefix crossover completed:** after three retained
pre-DMA host/firmware protocol failures, the bounded ACK poll and exact host
trace/ACK validation ran four cells on S3-B / COM27. Both 1084/rotation-0
predecessor-bias settings timed out at operation 652 (**INCONCLUSIVE** for
copy integrity); both 1085/rotation-4 settings passed the checked 653-operation
prefix. Each baseline trial, candidate install, IQTEL2 restore, and radio-off
SAFEINFO check passed. Changing the operation-651 bias did not change the
result within either mapping tuple. The measured operation-652 target retained
phase 28 and the same RX split, while its absolute address changed by 4,992
bytes. Stride, rotation, and address history still covary; no cause is known.
See the [comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v423-op651-prefix-crossover-comparison.md)
and [journal](S3-PSRAM-OP651-PREFIX-CROSSOVER.md).

**Next:** implement the offline v4.24
[fixed-target crossover](../evidence/offline/s3-psram-copybench-20261203-v424-op652-fixed-target-plan.md).
Keep operation 652 at one absolute address and phase while crossing stride
1084/1085 with pre-rotation 0/4. Reserve the calculated destination capacity,
verify the live address before the host ACK, and reject mismatches before
DMA. Continue to classify a 653-operation success as PASS_PREFIX only and a
timeout as **INCONCLUSIVE** for the unfinished copy. Restore the radio-off
IQTEL2 baseline after every physical arm.

**v4.26 completed:** grouped and alternating local histories both passed the
bounded prefix on S3-A / COM16 and S3-B / COM27 with fixed operation-651/652
addresses, splits, and gap. All four mapped CRCs were `76C6B656`; data, guard,
RX-start, and descriptor errors were zero; IQTEL2 was restored and radio-off
verified after each arm. See the [pair comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v426-op651-local-history-order-comparison.md)
and [focused journal](S3-PSRAM-OP651-PREFIX-CROSSOVER.md).

This does not explain the earlier uniform 1,084-byte timeout: v4.26's 5,068
byte shift moves earlier destinations by eight bytes before the local 1,085
byte increments catch up. The next test relocates those increments into an
early window to separate early address-phase changes from the recent prefix
history while holding the final two destinations fixed. The bounded offline
oracle is now recorded in the [v4.27 plan](../evidence/offline/s3-psram-copybench-20261203-v427-history-window-relocation-plan.md);
it moves the eight 1,085-byte increments from operations 620–635 to 100–115,
retains the +5,068-byte base shift and exact operation-651/652 targets, and
marks the resulting address-history difference at operations 109–635.

**v4.27 physical result:** the early (100–115) and late (620–635) windows
both passed on S3-A / COM16 and S3-B / COM27. All mapped CRCs were `76C6B656`;
data, guard, RX-start, and descriptor errors were zero. The fixed operation
651/652 addresses and transaction splits matched the preregistered layout,
and every cell restored the IQTEL2 radio-off baseline. The complete
[comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v427-op651-history-window-relocation-comparison.md)
includes exact elapsed values, failed-attempt classifications, and the
[receipt validator](../specimens/s3-psram-probe/summarize_v427_history_window_relocation.py).

The late-minus-early elapsed differences were -265 μs (S3-A) and -270 μs
(S3-B), one run per cell in fixed order; these values do not support a
performance claim. Both tested histories pass the 653-operation prefix, so
relocating the cumulative +8-byte correction between the early and late
windows did not change this bounded result. The 5,920-operation epoch was not
reached. The next planned step moved the 16-step window to steps 0–15 while
retaining the eight 1,085-byte pitches and fixed endpoint addresses; the
physical outcome is recorded below.

**v4.28 head-window result:** two runs on each S3 board passed the
1,099-operation baseline with CRC `76505282`, then timed out at mapped
operation 652 at destination `0x3C0DE4FC` / phase 28. All four runs reported
the same 1,751 callbacks, zero semaphore-give failures, and five-second
completion timeout; no mapped-prefix CRC or canary receipt exists. Candidate
flash, radio-off preflight, and IQTEL2 restoration passed in all four runs.
The [receipt-validated report](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v428-op651-head-pitch-window-comparison.md)
and [validator](../specimens/s3-psram-probe/summarize_v428_head_pitch_window.py)
link the raw records. The result contrasts with the v4.27 early/late passes but
is not causal because the candidate image changed. The original run records
also contain a host metadata flag error for the head mode; the source fix is
documented without rewriting raw receipts.

The v4.29 one-image follow-up put head, early, and late histories behind a
runtime selector and repeated each on both S3 boards. Early and late each
passed all four bounded prefixes; head timed out in all four cells, leaving
copy integrity INCONCLUSIVE. The exact candidate was radio-off and every
radio-off IQTEL2 restore passed.

The v4.30 follow-up added an immediate pre-start register snapshot at attempt
1752 without changing the matched histories or fixed operation-652 target.
Across twelve cells, every sampled pre-start register and descriptor value
was identical across board and history modes. Thus the capture found no
history-linked pre-start state difference that explains the repeated
head-vs-early/late outcome; it does not establish a cause. The
[v4.30 receipt-validated comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v430-runtime-history-prestart-1752-comparison.md)
contains the raw evidence, and its [summarizer](../specimens/s3-psram-probe/summarize_v430_runtime_history_prestart_1752.py)
revalidates all twelve cells. The next bounded measurement adds a snapshot
immediately after the RX and TX start calls return for attempt 1752, while
retaining the pre-start snapshot, runtime history control, fixed layout, and
radio-off restore protocol.

The v4.31 follow-up completed that after-both-start capture in twelve more
counterbalanced cells. All radio-off candidates and IQTEL2 restores verified.
Early/late again passed four of four bounded prefixes each, while all four
head cells timed out at operation 652 and remain INCONCLUSIVE for copy
integrity. The [retry2 comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v431-runtime-history-poststart-1752-retry2-comparison.md)
contains the exact image, all raw receipts, and decoded fields.

Every pre-start RX FIFO sample was empty. Immediately after both starts,
head-history RX L1 FIFO state was 20 bytes, not full; early/late state was 24
bytes, full. Both start return codes were zero and the other captured fields
matched. The bit interpretation follows the pinned ESP-IDF v5.5.5 ESP32-S3
GDMA register definitions. This localizes an observed difference after
submission but does not show that FIFO state is causal. Next, capture only
RX `INFIFO_STATUS` between the RX and TX start calls, retaining the existing
after-both snapshot. The extra observation may itself perturb timing.

## v4.32 pre-TX RX FIFO capture — two-board history association remains INCONCLUSIVE

The exact radio-off v4.32 image added one read of RX `INFIFO_STATUS` immediately after RX `gdma_start()` returned and before TX start. It retained the pre-start and after-both snapshots. All twelve candidate identity checks, radio-off preflights, and IQTEL2 restores passed on S3-A/COM16 and S3-B/COM27. Early/late prefixes passed 8/8 with CRC `76C6B656`; head timed out at operation 652 in 4/4 and remains INCONCLUSIVE for mapped-copy integrity.

All twelve pre-start and pre-TX samples showed RX FIFO 0 bytes, empty, with RX start result 0. After both starts, head consistently read 20 L1 bytes/not-full and early/late 24 bytes/full. The difference is therefore visible after the TX start interval, not in the sample immediately before it. This is a time-bracketed state association, not proof that TX start caused it; the MMIO read itself may perturb timing.

The [comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v432-runtime-history-pretx-rx-fifo-1752-retry1-comparison.md) and [strict validator](../specimens/s3-psram-probe/summarize_v432_pretx_rx_fifo_1752.py) retain all cells. The first helper attempt is preserved as `PREFLIGHT_BLOCKED_NO_WRITE`; it failed CLI argument validation before serial/device access. The planned inside-TX-start sample was completed in v4.33.

## v4.33 TX-start RX FIFO capture — temporal localization only

The exact radio-off v4.33 image retained the v4.30 pre-start, v4.32 pre-TX,
and after-both observations and added one RX FIFO status read immediately
after the TX start request while the TX channel lock remained held. All twelve
candidate checks, radio-off preflights, and IQTEL2 restores passed across
S3-A/COM16 and S3-B/COM27. Early/late passed 8/8 prefixes; head timed out at
operation 652 in 4/4 and remains INCONCLUSIVE for mapped-copy integrity.

The pre-start and pre-TX states remained empty in every cell. The inside-TX
sample was 24 bytes/full in all twelve cells, while the after-both sample was
20 bytes/not-full in all head cells and 24 bytes/full in all early/late cells.
The difference first appears between those two samples, but the added MMIO
read may perturb the interval and asynchronous hardware progress is not
excluded. This is a temporal bracket, not a causal result.

The [comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v433-runtime-history-tx-start-rx-fifo-1752-comparison.md),
[strict summarizer](../specimens/s3-psram-probe/summarize_v433_tx_start_rx_fifo_1752.py),
and [offline plan](../evidence/offline/s3-psram-copybench-20261203-v433-tx-start-rx-fifo-1752-plan.md)
retain the exact run and build identity. Next, sample once immediately after
the TX channel lock exits and before the start function returns, retaining the
existing inside-lock and after-both samples.


## v4.34 post-unlock RX FIFO capture — 2026-12-03

The radio-off v4.34 image added one attempt-1752 RX `INFIFO_STATUS` read just after the TX channel lock exits. The two initial setup attempts on S3-A and S3-B caught a 64 KiB mapped-base shift (`0x3c031c24` to `0x3c041c24`); the host correctly stopped before GO/DMA, and each baseline restore passed. The v4.34 target was then recalibrated from `0x3c0de4fc` to `0x3c0ee4fc`, retaining phase 28, the 4/1024/24 split, and the 32-byte gap across the pair.

In twelve counterbalanced cells, the stage-2 inside-lock and stage-3 post-unlock reads were 24 bytes/full throughout. The after-both stage-4 value separated by history: head 20 bytes/not-full, early/late 24 bytes/full. Early/late passed 8/8 prefixes with CRC `76C6B656`; all four head cells timed out at operation 652 after 1,751 callbacks and remain INCONCLUSIVE for mapped integrity. All candidate images and IQTEL2 restores passed; radio initialization and RF operation were absent.

The [comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v434-runtime-history-tx-unlock-rx-fifo-1752-rebased-target-comparison.md), [strict summarizer](../specimens/s3-psram-probe/summarize_v434_tx_unlock_rx_fifo_1752.py), [rebased plan](../evidence/offline/s3-psram-copybench-20261203-v434-tx-unlock-rx-fifo-1752-rebased-target-plan.md), and [v3.12 manifest](../specimens/s3-psram-probe/patches/gdma-transaction-geometry-v3.12-tx-unlock-rx-fifo-1752-manifest.json) retain the exact receipts and hashes. This narrows the observed separation to after unlock and before the after-both sample; it does not establish cause. Next, investigate that interval with one minimal read-only observation.

## v4.37 pre-unlock RX FIFO capture — 2026-12-03

The radio-off v4.37 image added one attempt-1752 RX `INFIFO_STATUS` read immediately before TX lock exit, while retaining the prior inside-start and post-unlock observations. Both boards passed fresh setup-only target calibration at `0x3c041c24`; operation 651/652 remained `0x3c0ee0c0` / `0x3c0ee4fc`, with the same split/gap geometry and 1,197,432-byte destination. Setup-only calibration withheld GO and ran no DMA.

Across twelve counterbalanced cells, the new pre-unlock stage 3 was 24 bytes/full for every history, as was stage 2. Stage 4 after unlock first separated the histories: head 20 bytes/not-full; early/late 24 bytes/full. Eight early/late prefixes passed with CRC `76C6B656`; four head attempts timed out at operation 652 after 1,751 callbacks and remain INCONCLUSIVE for mapped-copy integrity. All twelve candidate flashes and radio-off restores passed. v4.36 signatures matched at corresponding retained stages. Because the extra read extends the TX critical section and the FIFO advances asynchronously, this is temporal localization only.

The [comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v437-runtime-history-tx-pre-unlock-rx-fifo-1752-confirmed-target-comparison.md), [strict summarizer](../specimens/s3-psram-probe/summarize_v437_tx_pre_unlock_rx_fifo_1752.py), [focused regression test](../tests/test_s3_psram_v437_tx_pre_unlock_rx_fifo.py), [offline plan](../evidence/offline/s3-psram-copybench-20261203-v437-tx-pre-unlock-rx-fifo-1752-plan.md), and [v3.15 patch manifest](../specimens/s3-psram-probe/patches/gdma-transaction-geometry-v3.15-tx-pre-unlock-rx-fifo-1752-manifest.json) preserve the run. The same-image observer A/B proposed here was completed in v4.38.

## v4.38 pre-unlock observer A/B — 2026-12-03

The v4.38 radio-off image adds an idle-only control for the attempt-1752 stage-3 RX FIFO read. S3-A/COM16 and S3-B/COM27 independently passed setup-only calibration at mapped base `0x3c041c24`, operation 651/652 `0x3c0ee0c0` / `0x3c0ee4fc`, splits `[0,1024,28]` / `[4,1024,24]`, 32-byte gap, 653 mapped operations, and 1,197,432-byte destination allocation.

All 24 counterbalanced capture cells passed candidate-image verification and IQTEL2 radio-off restoration. Sixteen early/late mapped prefixes passed with CRC `76C6B656`, zero data errors, and intact canaries. Eight head cells timed out at operation 652 after 1,751 callbacks, with no mapped CRC/canary result; copy integrity remains INCONCLUSIVE.

Enabled stage 3 read 24 bytes/full/non-empty in all 12 enabled cells; disabled stage 3 was not read. In all twelve same-board/history/repeat pairs, stages 2 and 4–7 had identical raw FIFO values and sample indices, and the copy outcome matched. Stage 4 remained the first retained history split (head: 20 bytes/not-full; early/late: 24 bytes/full). In the full stage-7 snapshot, raw RX `INFIFO_STATUS` was the only field that differed between head and early/late across all 16 board/repeat/observer comparisons; sampled interrupt, EOF, prefetch, FSM, parked, TX FIFO, and external-memory-rejection fields matched. The reported link-head addresses identify software list bases, not hardware progress cursors. At timeout, 1,752 starts were attempted, only 1,751 RX/TX EOFs were counted, and no start or descriptor errors were recorded. The A/B shows no measured observer effect at retained samples or copy outcome; it does not exclude timing changes between observations or explain the head timeout.

The [comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v438-tx-pre-unlock-observer-ab-1752-confirmed-target-comparison.md), [strict receipt summarizer](../specimens/s3-psram-probe/summarize_v438_tx_pre_unlock_observer_ab_1752.py), [focused regression test](../tests/test_s3_psram_v438_observer_ab_summary.py), [plan](../evidence/offline/s3-psram-copybench-20261203-v438-tx-pre-unlock-observer-ab-1752-plan.md), and [v3.16 manifest](../specimens/s3-psram-probe/patches/gdma-transaction-geometry-v3.16-tx-pre-unlock-observer-ab-1752-manifest.json) retain source, build, and physical receipts. Radio initialization is absent and no RF operation occurred.

**Next:** capture RX/TX descriptor ownership at the operation-652 timeout boundary, clearly separated from software link-list bases. Compare that snapshot against the completed operation's owner transitions; keep radio off and preserve the timeout as INCONCLUSIVE until mapped integrity is available.

## v4.40.4 post-result state-only replication — 2026-12-04

The [v4.40.4 radio-off image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.40.4-state-registers-1752-post-result-ceil-delay-state-only-v3.18-control.bin) (`53AC2FE1860B692047E8CEF0BCAA07D1025DA55C11880057B37C6EE07131DB21`) completed all 12 counterbalanced cells across S3-A and S3-B. The eight early/late cells each passed two mapped prefixes. Each of the four head cells passed its first copy and timed out on the second at operation 652 (`0x3c0ee4fc`) with 1,751/1,752 callbacks. All 20 completed copies passed CRC, guard and zero-data-error checks; the four second-copy outcomes remain **INCONCLUSIVE**. Every candidate was restored to the radio-off IQTEL2 baseline.

The state-only capture returned all 48 requested 0/10/100/1000 ms samples after their deadlines. At 1000 ms, all head timeouts shared raw RX/TX words `0x002ECB28` / `0x0022CAE8`; completed prefixes shared `0x0002CB28` / `0x0002CAE8`. The low18 addresses were identical in all cells (RX `0x2CB28`, TX `0x2CAE8`). The upper fields are reserved in the pinned register definition and remain uninterpreted. This replicates an outcome-associated raw difference but does not identify its semantics, freeze GDMA, or explain the timeout. No RF activity occurred.

The [receipt-validated comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261204-v4404-post-result-ceil-delay-state-only-campaign-attempt01-comparison.md) remains unchanged; the [supplementary detailed analysis](../evidence/physical/auxiliary/s3-psram-copybench-20261204-v4404-post-result-ceil-delay-state-only-campaign-attempt01-comparison-detail.md) has JSON SHA-256 `6B9C9631CCF33CA3E0ECBDB30279C4DBE5AAF373ECBAD0DE372E17D1B7D53380`. The [plan](../evidence/offline/s3-psram-copybench-20261204-v4404-post-result-state-only-plan.md) marks the physical capture complete. Focused v4.40 tests pass 16/16.

**Completed in v4.42.0:** the next section records the selected-channel reset under the strict-idle gate, its per-cell results, and immediate descriptor observations. The gate rejected all four active timeouts; no reset was forced.

## v4.41.0 delayed descriptor replication — same outcome, richer state evidence

The [v4.41.0 radio-off image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.41.0-state-registers-1752-post-result-ceil-delay-descriptors-v3.18-control.bin) (`AD5477D62CE70C5D66981E08F12CA448BA197F66634F095F1843A07AA723700E`, 267,664 bytes) was built against ESP-IDF base `b774170ff46c393eeb5e495ea37936038d3f4f4f` with the v3.18 GDMA instrumentation (`3FDC37CFCF049DFDD0959A97E644DFB9CA265863796F9C2BA4CC4437ED94D63B`). Radio initialization is absent.

Both boards passed fresh exact-image setup-only calibration with zero DMA trials, four strict descriptor samples, and verified radio-off IQTEL2 restoration. The 12-cell capture again yielded 8 `PASS_PREFIX_RESTORED` and 4 `INCONCLUSIVE_RESTORED`. The 20 completed copies passed CRC, guard, and zero-data-error checks; every inconclusive cell is a second-copy timeout at operation 652 with 1,751/1,752 callbacks. All 12 candidate restores verified radio off. No RF operation occurred.

The [descriptor analysis](../evidence/physical/auxiliary/s3-psram-copybench-20261204-v4410-post-result-ceil-delay-descriptors-campaign-attempt01-comparison-descriptor-analysis-v2.md) validates all 48 post-result samples. In all four head timeouts, the completed-operation-652 snapshot is absent while the driver-current snapshot remains valid at attempt 1752 across the 0/10/100/1000 ms observations. In all eight completed cells the inverse holds. The 96 valid RX/TX lists are non-truncated, error-free, and two-pass equal. Raw control words decode using bit 31 as CPU/DMA owner and bit 30 as the descriptor `suc_eof` mark: completed RX `CPU/CPU/CPU/CPU` with index 2 marked and completed TX `CPU`; timeout RX `CPU/DMA/DMA/CPU` with no index marked and TX `DMA`. This reproduces descriptor-state patterns across both boards and delays, but does not prove why the timeout occurs.

The [receipt-validated comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261204-v4410-post-result-ceil-delay-descriptors-campaign-attempt01-comparison.md), [analysis JSON](../evidence/physical/auxiliary/s3-psram-copybench-20261204-v4410-post-result-ceil-delay-descriptors-campaign-attempt01-comparison-descriptor-analysis-v2.json) (SHA-256 `CC66808D46DC4D7B348D81F0D6B8FDEE6F52C723C2C1E09961C95D74E1F97F4F`), [plan](../evidence/offline/s3-psram-copybench-20261204-v4410-post-result-descriptors-plan.md), [strict summarizer](../specimens/s3-psram-probe/summarize_v4410_post_result_descriptors.py), and [focused tests](../tests/test_s3_psram_v4410_post_result_descriptors.py) retain reproduction and validation details. Short completed-copy rates were 1,606,937–6,069,759 bytes/s (median 6,068,803.5); this is not sustained-bandwidth evidence.

## v4.42.0 strict-idle RX reset — guarded recovery behavior measured

The [radio-off v4.42.0 image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.42.0-state-registers-1752-post-result-strict-idle-rx-reset-descriptors-v3.18-control.bin) (268,208 bytes; SHA-256 `2486B09FF2588BCA0DB8A00142C238DE49848F49E41009B4CE9C65F4895BFF53`) adds one RX-only selected-channel reset request after the existing 1000 ms descriptor read. The new code leaves the start and ISR callback path unchanged and records API status, per-channel status, and an immediate snapshot.

Fresh setup-only calibration passed on S3-A/COM16 and S3-B/COM27 with zero DMA trials and verified radio-off IQTEL2 restoration. The [12-cell capture](../evidence/physical/auxiliary/s3-psram-copybench-20261204-v4420-post-result-strict-idle-rx-reset-descriptors-campaign-attempt01-comparison.md) again produced 8 `PASS_PREFIX_RESTORED` and 4 `INCONCLUSIVE_RESTORED`; all 20 completed copies passed CRC, guards, and data-error checks. All four head repeats timed out at operation 652 after 1,751/1,752 callbacks. Their copy integrity remains **INCONCLUSIVE**. Every cell restored radio off.

The reset API was rejected with result 259 (`ESP_ERR_INVALID_STATE`) in all four active head cells. It was accepted in all eight completed early/late cells with RX reset result zero; post-call observations were idle. The strict idle gate therefore prevented resetting the active transaction, as intended. This experiment records guarded recovery behavior and does not identify why the final callback was missing. Descriptor control-word patterns and 48 delayed samples reproduce v4.41; two-pass list equality is observational, not an ownership guarantee. The comparison JSON SHA-256 is `B1423867893E1A258E6A3290837AEE5A34A207C08C43E4489FF41BF7128F5CA6`.

The [plan](../evidence/offline/s3-psram-copybench-20261204-v4420-post-result-descriptors-plan.md), [summarizer](../specimens/s3-psram-probe/summarize_v4420_post_result_descriptors.py), and [focused test](../tests/test_s3_psram_v4420_strict_idle_rx_reset.py) preserve the checks. The image restores to the IQTEL2 baseline after every cell; no RF operation occurred. Short completed-copy throughput was 1,607,147–6,072,438 bytes/s, median 6,071,194 bytes/s, and is not sustained bandwidth evidence.

Source review narrows the missing event. All four head-timeout receipts show 1,752 starts with no start failures but only 1,751 RX normal-EOF and TX-EOF callbacks. The timeout snapshot has RX raw status `33` (`IN_DONE` and FIFO watermark), masked status `0`, and enable mask `0xE`; it has neither `RX_SUC_EOF` nor `RX_ERR_EOF`. The last stored RX EOF event (`raw=35`, `masked=2`) belongs to the preceding callback. The pinned RX ISR clears raw status then dispatches the async-memcpy callback only when raw successful/error EOF is present. The direct evidence therefore favors no RX EOF event at the timeout snapshot, rather than an EOF event lost after callback dispatch. That snapshot is read after the 5 s wait and does not time the status transition.

TX raw status `9` (`OUT_DONE | OUT_TOTAL_EOF`) was already present before attempt 1752 with masked status zero, so it cannot be attributed to the final attempt. The ESP32-S3 [TRM GDMA section](https://documentation.espressif.com/esp32-s3_technical_reference_manual_en.pdf#page=367) defines `IN_DONE` per descriptor and `IN_SUC_EOF` for a received descriptor marked with `suc_eof`; `IN_DONE` alone does not prove all four RX descriptors completed. `gdma.c` and the patched async memcpy source identities are retained in the local IDF checkout; the exact file SHA-256 values were recorded during this review.

**Completed in v4.43.0:** the new post-result interrupt-status experiment completed on both boards. Its measurements and limits are recorded below.

## v4.43.0 post-result interrupt-status replication — recurring head-window state

The radio-off [v4.43.0 candidate](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.43.0-post-result-gdma-interrupt-status-strict-idle-rx-reset-v3.18-control.bin) is 268,736 bytes with SHA-256 `5BCDB827E81C069C9A42384723E36DECD38D0B13B9ABDF3847D80A702C0E1191`. The [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.43.0-post-result-gdma-interrupt-status-strict-idle-rx-reset-v3.18-control.json) SHA-256 is `4A666EA6ED76A9FF31E858D344BCA6DB7205C2E2744D6DCB00440BCD413C3C2E`; it pins ESP-IDF base `b774170ff46c393eeb5e495ea37936038d3f4f4f`, GDMA v3.18 patch SHA-256 `3FDC37CFCF049DFDD0959A97E644DFB9CA265863796F9C2BA4CC4437ED94D63B`, quad PSRAM at 40 MHz, and no radio initialization.

Both boards passed exact-image setup-only calibration with zero DMA trials and verified radio-off IQTEL2 restoration. The [12-cell campaign](../evidence/physical/auxiliary/s3-psram-copybench-20261204-v4430-post-result-gdma-interrupt-status-strict-idle-rx-reset-campaign-attempt01-comparison.md) yielded 8 `PASS_PREFIX_RESTORED` and 4 `INCONCLUSIVE_RESTORED`; every cell restored radio off. All 20 completed copies passed CRC, guards, and data-error checks. The four head-history second copies timed out at operation 652 with 1,751/1,752 RX and TX EOF callbacks, leaving those four copies **INCONCLUSIVE** for integrity. No RF operation occurred.

All 48 samples at 0/10/100/1000 ms were valid and at or beyond their requested deadlines. The four timeouts retained RX raw status `0x21` (`IN_DONE | INFIFO_FULL_WM`), masked `0`, and enable `0x0E` at every sample. RX had 1,752 starts, 1,751 normal EOF callbacks, no abnormal EOF, and no pending successful/error EOF. The most recent RX EOF callback (`raw=0x23`, masked `0x02`) was from before the timeout. TX raw `0x09` (`OUT_DONE | OUT_TOTAL_EOF`) was already present before attempt 1752 and is not evidence about that attempt. The current descriptor and raw state patterns match the prior v4.41/v4.42 active-timeout observations. This is stronger replicated correlation, not a causal timeline.

The strict-idle reset returned 259 and issued no reset in all four active head cells; the eight completed early/late cells accepted it with RX reset result zero. Retain the gate. The capture validated 96 descriptor-list observations, all non-truncated, error-free, and two-pass equal. Completed-copy rates were 1,607,189–6,072,342 bytes/s (median 6,071,306), which is not sustained-throughput qualification. The comparison JSON SHA-256 is `7E4C9A40E7F30942942288D428E79E556145C77FCB4E7D0C41914A82D885698C`.

**Completed by v4.44.0:** the two-board, eight-cell observer A/B enabled and disabled the `IN_DONE`/RX_DONE callback on the same image. It confirmed one callback at attempt 1752 in each enabled cell with no change to timeout outcome; the next section records the result.

## v4.44.0 RX_DONE observer A/B — descriptor event visible, transaction still times out

The radio-off [v4.44.0 candidate](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.44.0-rx-done-observer-ab-1752-v3.19-control.bin) is 270,400 bytes, SHA-256 `7000CA709B69E08B8CCF8F095B2D537B3D5D1881B80205B0F28BD40AF254EDE9`. Its [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.44.0-rx-done-observer-ab-1752-v3.19-control.json) has SHA-256 `AA7D0E6D4C6FB922E6E060504AFF2AC64D5E075E4DD1CEEAE4B2F0691F4FE57C`; it pins ESP-IDF base `b774170ff46c393eeb5e495ea37936038d3f4f4f`, GDMA v3.19 patch SHA-256 `06E96B0DBCD73BE12A6E973B5A205007EDCA32DF44CE7D6910FE78834EFC75BE`, quad PSRAM at 40 MHz, and absent radio initialization. The snapshot labels these as RX descriptor-done callback invocations.

Both enrolled boards passed setup-only calibration with zero DMA trials and verified IQTEL2 radio-off restoration. The preregistered eight-cell comparison used two repeats of each runtime observer state on S3-A and S3-B. Every candidate cell restored the same radio-off baseline. All eight prefix runs still timed out at start attempt 1,752 after 1,751 normal RX/TX EOF callbacks; copy integrity is **INCONCLUSIVE** in every cell. The strict-idle reset returned 259 (`ESP_ERR_INVALID_STATE`) and issued no reset in all eight active timeouts.

The observer-disabled cells recorded zero callback invocations because that A/B state masks the RX_DONE interrupt in hardware; this is expected instrumentation behavior, not evidence that the hardware generated no descriptor event. Each observer-enabled cell recorded 3,285 descriptor-done callback invocations overall and exactly one callback tagged to attempt 1,752. That event retained raw status `0x21` (`IN_DONE | INFIFO_FULL_WM`) and masked status `0x01` (`IN_DONE`). The EOF callback count and timeout disposition did not change.

All four delayed active-RX descriptor snapshots in every cell had control words `0x00004004 / 0x80400400 / 0x80018018 / 0x00000000`; TX remained `0xC041C41C`. Using the pinned link-item field layout, RX ownership reads CPU/DMA/DMA/CPU with the last allocated slot unused. The words encode 4-, 1,024-, and 24-byte active segments. Combined with one RX_DONE callback at attempt 1,752, this is consistent with the first 4-byte head descriptor completing while body and tail remain DMA-owned. The observer did not capture an event descriptor address, so this item-level association remains an inference from the callback count and delayed descriptor snapshots, not a directly paired event identity or proof of full transfer completion.

The [machine-readable plan and capture summary](../evidence/offline/s3-psram-copybench-20261204-v4440-rx-done-observer-ab-plan.json) and [rendered plan](../evidence/offline/s3-psram-copybench-20261204-v4440-rx-done-observer-ab-plan.md) validate all eight receipts and preserve the four time samples per cell. Focused host validation passes 8/8; image and receipt hashes match. No RF receive or transmission occurred.

The order-reversed S3-B v3.6 selective-reset pair was independently revalidated from its staged build, flash, benchmark, UART, and restoration receipts in this continuation. TX-first again timed out at attempt 1,755 / operation 655; RX-second timed out at attempt 2,854 / operation 1,754. Both baseline copies passed CRC 76505282 and guards, and both mapped-copy outcomes remain **INCONCLUSIVE**. This reproduces run-order stability for that one S3-B schedule without establishing reset causality.

**Follow-up completed in v4.45.0:** bounded event-time pointer words were captured for the known attempt-1 terminal EOF and the attempt-1,752 timeout, using the same radio-off image with a pointer-read A/B and the existing observer enabled in both arms. Results and their interpretation boundary are recorded in the [v4.45.0 research journal](S3-SPOOL-FOLLOWUP.md). The v3.6 order-reversed pair remains scoped to one S3-B schedule and inconclusive for mapped-copy integrity.

## GDMA RX descriptor-pointer semantics review — 2026-12-04

Reviewing the primary [ESP32-S3 TRM v1.8, GDMA registers 3.24–3.29](https://documentation.espressif.com/esp32-s3_technical_reference_manual_en.pdf#page=390) found a useful distinction the v4.44 plan had not resolved. The TRM says `IN_STATE` (`0x24`) holds the lower 18 bits of the next RX descriptor address that has been pre-read but not processed (with a special case for the final descriptor); `IN_SUC_EOF_DES_ADDR` (`0x28`) identifies a descriptor whose `suc_eof` bit is set; `IN_DSCR` (`0x30`) points to the descriptor after the current pre-read descriptor; `IN_DSCR_BFO` (`0x34`) is the current pre-read descriptor; and `IN_DSCR_BF1` (`0x38`) is the previous pre-read descriptor.

The pinned ESP-IDF base commit `b774170ff46c393eeb5e495ea37936038d3f4f4f` has [GDMA register-header comments](https://github.com/espressif/esp-idf/blob/b774170ff46c393eeb5e495ea37936038d3f4f4f/components/soc/esp32s3/register/soc/gdma_reg.h) that label `IN_DSCR` as the current descriptor, BF0 as the last (`x-1`), and BF1 as second-to-last (`x-2`). Its [LL accessor](https://github.com/espressif/esp-idf/blob/b774170ff46c393eeb5e495ea37936038d3f4f4f/components/hal/esp32s3/include/hal/gdma_ll.h) calls `dev->channel[channel].in.dscr` a pre-fetched RX descriptor address, which also does not match the TRM's description of the `0x30` register. This is a source-description conflict, not evidence of a silicon fault; retain the exact commit and the TRM revision when interpreting any capture.

The v4.44 observer receives `gdma_event_data_t`, but the pinned [GDMA ISR](https://github.com/espressif/esp-idf/blob/b774170ff46c393eeb5e495ea37936038d3f4f4f/components/esp_hw_support/dma/gdma.c#L850-L880) assigns `rx_eof_desc_addr` only when an RX successful/error EOF bit is set. An RX_DONE-only callback therefore cannot identify a descriptor through that field. v4.44 captured callback count and status but did not read `IN_STATE`, `IN_DSCR`, BF0, or BF1 at callback time. Its 4-byte-head-completed interpretation remains inferential from the callback count plus later descriptor ownership.

**Completed in v4.45.0:** a single radio-off image kept the RX_DONE counter enabled in both arms and toggled only bounded pointer-register reads. Four pointer-disabled and four pointer-enabled cells ran counterbalanced across S3-A/COM16 and S3-B/COM27. Both setup-only calibrations passed. All eight cells timed out at start 1,752 after 1,751 normal RX EOF callbacks and restored the enrolled IQTEL2 baseline. Copy integrity remains **INCONCLUSIVE**. The strict-idle RX reset returned 259 and issued no reset in every active timeout.

## v4.45.0 RX_DONE pointer-capture A/B — terminal EOF pattern and timeout state

The radio-off [v4.45.0 image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.45.0-rx-done-pointer-capture-ab-1752-v3.20-control.bin) is 272,704 bytes, SHA-256 `49653F14799AAEEED20C8CBC8F325CF4A0D769C50E87F55C53AFA6151F2FAEC0`. Its [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.45.0-rx-done-pointer-capture-ab-1752-v3.20-control.json) SHA-256 is `C011BBDA0BFA7CC9340FDBCACAC0D94F8F0A3674A69724571F398F1C5478DFBE`; it pins ESP-IDF base `b774170ff46c393eeb5e495ea37936038d3f4f4f`, GDMA patch v3.20 SHA-256 `6604417884C988B87E3A97EAB1E16C10C70DD7B50B7117FDB61A704350AA1A0E`, quad PSRAM at 40 MHz, and absent radio initialization.

Each cell counted 3,285 RX_DONE descriptor callbacks; one was tagged to attempt 1,752. Callback counts and the timeout were identical with pointer reads disabled or enabled. The four enabled cells produced identical raw event-time pointer records across boards and repeats. All eight cells also had the same active RX descriptor address list: `0x3FCECC90 / 0x3FCECC9C / 0x3FCECCA8 / 0x3FCECCB4`. This A/B found no observed completion or callback-count perturbation; because all cells timed out, it does not bound smaller latency changes or prove copy integrity.

At the successful attempt-1 EOF callback, status was raw/masked `0x23/0x03`, event EOF address was `0x3FCECA80`, `IN_SUC_EOF_DES_ADDR` and BF0 matched that address, `IN_STATE` low 18 bits were `0x2CA80`, `IN_DSCR` was zero, and BF1 was `0x3FCECA74`. At the preceding callback, status was `0x21/0x01` and event EOF / `IN_SUC_EOF_DES_ADDR` were zero. The final callback's pattern is consistent with the TRM's special final-descriptor case and conflicts with a literal reading of the pinned IDF comments. It supports the TRM mapping for this terminal event without fully resolving intermediate-state semantics.

At attempt 1,752, the callback status was raw/masked `0x21/0x01`, event EOF was zero, `IN_STATE` was `0x2ECCA8` (low 18 bits `0x2CCA8`), `IN_DSCR` was zero, BF0/BF1 were `0x3FCECCA8 / 0x3FCECC9C`, and `IN_SUC_EOF_DES_ADDR` was `0x3FCECBE4`. That success-EOF value matched the previous last-success log and live-success register, and was absent from the current four-entry active descriptor list. This is a raw event association, not proof of which descriptor was owned or why the EOF stopped.

The [machine-readable plan](../evidence/offline/s3-psram-copybench-20261204-v4450-rx-done-pointer-capture-ab-plan.json) SHA-256 is `802C00529668DA8D8DACA269018C2857EDC9F9589B846A674B421A284D46033C`; its [rendered form](../evidence/offline/s3-psram-copybench-20261204-v4450-rx-done-pointer-capture-ab-plan.md) records all eight cells. The [derived comparison JSON](../evidence/offline/s3-psram-copybench-20261204-v4450-rx-done-pointer-capture-ab-comparison.json) SHA-256 is `11AFCD3426B423EFF459C0E156F1E1D092EE3B7EF76491DF56ABDBCABE0976F1`; the [Markdown report](../evidence/offline/s3-psram-copybench-20261204-v4450-rx-done-pointer-capture-ab-comparison.md) is `60B65951A207B1AE5B331059CA869F6D6AAB035B8B5AF1166C1599D93083DE62`.

The v4.45 capability mode was initially missing from the S3 flash enrollment tool. Setup attempt 01 stopped with `PREFLIGHT_BLOCKED_NO_WRITE`; no candidate flash was attempted. The tool registry and exact CAPS validation were updated, regression-tested, and used for setup attempt 02 and all eight capture cells.

**Next:** build a small radio-off GDMA specimen with a known one-descriptor EOF and a controlled multi-descriptor chain. Sample the same raw pointer registers at known non-final and final EOF events. Keep the attempt-1,752 timeout separate and continue refusing reset while the driver reports an active transaction.

## Minimal GDMA EOF chain probe — short-chain callback association — 2026-12-04

The [standalone v0.1.1 specimen](../specimens/s3-psram-probe/gdma-eof-probe/main/main.c) was built against ESP-IDF v5.5.5 base `b774170ff46c393eeb5e495ea37936038d3f4f4f` and GDMA patch v3.20 SHA-256 `6604417884C988B87E3A97EAB1E16C10C70DD7B50B7117FDB61A704350AA1A0E`. The 180,704-byte radio-off image SHA-256 is `B0C3666908D585ACA308C8CE7B545197B0A15568323157BF6F06516D9D4E361B`. It transfers a patterned 96-byte internal-SRAM source into three 32-byte RX descriptors and samples the callback-delivery event plus raw RX pointer registers. One case marks descriptor 1 EOF and links to descriptor 2; the other marks terminal descriptor 2 EOF.

The six-cell-per-board campaign passed the transfer integrity checks in all 12 runs on S3-A/COM16 and S3-B/COM27. Each delivered 96/96 bytes, RX owner mask 7, one RX EOF, one TX EOF, zero RX errors, and RX idle. In every non-final-mark trial, callback event address, `IN_SUC_EOF_DES_ADDR`, `IN_STATE` low18, and BF0 mapped to descriptor 2, while BF1 mapped to descriptor 1. In every final-mark trial, those same four fields mapped to descriptor 2 and BF1 to descriptor 1. Thus the callback-facing values agree with the terminal descriptor in both cases, while BF1 identifies the preceding link item. The measured fact is the register-to-address association at callback delivery for this short chain; the capture does not freeze the EOF edge, distinguish rapid hardware progress from register-specific semantics, or establish a general rule.

The raw capture analyzer originally made the event-pointer association a transfer pass condition, so its six middle-mark entries per board were labeled `FAIL` despite complete data, ownership return, EOF accounting, and idle state. The [derived comparison](../evidence/physical/auxiliary/s3-gdma-eof-probe-20261204/physical-attempt02/derived-comparison.md) corrects the classification without changing the raw captures: all 12 transfers are PASS, while the six non-final EOF associations are recorded as MISMATCH and all six final associations MATCH. The JSON SHA-256 is `AD693DF30CE20B33D084ED35CF8CB71B24A0E2AF8E6CE1095E533DB00EB19A17`; the Markdown SHA-256 is `D3495B6FAB14C62B910A754D2E1F9A8E844276D1964666CC2AE88488B6BD6093`. Per-board candidate, restore, and final-preflight receipts all pass; both boards returned to IQTEL2 baseline SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA` with radio off. No PSRAM, Wi-Fi/PHY, or RF path was used.

The earlier v0.1.0 physical attempt remains **INCONCLUSIVE**. Its three-RX_DONE callback gate timed out after one RX_DONE, RX EOF, and TX EOF and captured neither destination data nor pointer registers. The v0.1.1 campaign resolves that instrumentation issue but not intermediate pointer semantics.

**Next discriminator:** increase the internal-SRAM transfer horizon after a marked early descriptor. Use a longer descriptor chain and substantially more trailing data, retain identical EOF and final-EOF controls, and compare callback-time pointer mapping across boards. If the pointer snapshot remains terminal after the EOF-marked descriptor, the test will strengthen the distinction between EOF event identity and the later callback-delivery state. Keep it as a separate radio-off GDMA observation; it must not be presented as an explanation for the mapped-PSRAM attempt-1,752 timeout.

## Long-chain GDMA EOF callback observation — 2026-12-04

The v0.1.0 long-chain specimen uses 16 × 3,072-byte RX descriptors, for a 49,152-byte internal-SRAM AHB-GDMA copy. The [radio-off build](../specimens/s3-psram-probe/artifacts/s3-gdma-eof-long-chain-0.1.0.bin) is 278,992 bytes, SHA-256 `B195A524AD0F81EE647D56DCFB7E79B023380833C420A92FEA72621FA25DEB33`. Its [build receipt](../specimens/s3-psram-probe/artifacts/s3-gdma-eof-long-chain-0.1.0.build.json) pins ESP-IDF v5.5.5 base `b774170ff46c393eeb5e495ea37936038d3f4f4f`, GDMA patch v3.20 SHA-256 `6604417884C988B87E3A97EAB1E16C10C70DD7B50B7117FDB61A704350AA1A0E`, no radio initialization, and no PSRAM/RF path in the specimen.

Attempt 01 is **NOT-RUN**. The host sent the unsupported string `RUN EARLY`, and the firmware returned `ERR unsupported_command` before emitting probe records or starting DMA. The runner restored both apps and reverified radio-off baseline state. The corrected attempt 02 ran six interleaved early/terminal cases on each board. All 12 transfers completed the full 49,152 bytes with 16 RX_DONE callbacks, one RX EOF, one TX EOF, zero RX errors, owner mask `0xFFFF`, and RX idle. All six non-final-marker cases placed `suc_eof` on RX descriptor 1; all six terminal controls marked descriptor 15.

For every case on both boards, callback-time event address, `IN_SUC_EOF_DES_ADDR`, `IN_STATE` low18, and BF0 map to descriptor 15, while BF1 maps to descriptor 14. This includes the early-marker cases even though their data and ownership checks pass after the callback. The ISR samples these words after dispatch starts, not at an atomic hardware EOF edge. The observation establishes the register-to-descriptor association at callback delivery; the post-run completion record does not establish whether the chain finished before or after that snapshot. It does not distinguish hardware progress before the sample from register-field semantics or identify the intermediate EOF edge.

Both candidates were written application-only at `0x10000` and restored to IQTEL2 SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`; final preflights confirm radio off. No RF, Wi-Fi/PHY, or PSRAM operation occurred. The [derived comparison](../evidence/physical/auxiliary/s3-gdma-eof-long-chain-20261204/physical-attempt02/derived-comparison.md) records raw receipt hashes; its JSON SHA-256 is `ED957D1A122789B5CF0E144B273963373BE04E3FC1AE253F5E9B9B287576EED0` and Markdown SHA-256 is `437EDDAB6F2FC8E033578E0901D26EFA186B7246BFACCE51642B6BC3A61AF49E`. The receipt-checking [summarizer](../specimens/s3-psram-probe/gdma-eof-long-chain/summarize_gdma_eof_long_chain.py) and [focused comparison test](../tests/test_s3_gdma_eof_long_chain_comparison.py) reproduce the split between transfer integrity and pointer association.

This does not explain the independent mapped-PSRAM attempt-1,752 timeout. The next per-descriptor observer discriminator is complete below.

## RX_DONE callback pointer progression — paired radio-off capture, 2026-12-04

The standalone v0.1.0 specimen captured bounded pointer/status snapshots in each `on_recv_done` callback for the same 16 × 3,072-byte internal-SRAM chain. Pointer reads were switched on/off while RX_DONE counting remained enabled. S3-A/COM16 and S3-B/COM27 each ran three repeats of non-final and terminal EOF placement per mode, for 24 physical runs.

All 24 runs passed full 49,152-byte matching, all 16 descriptor ownership returns, 16 RX_DONE callbacks, one RX EOF, one TX EOF, zero RX errors, and idle-state checks. Observer-on cells produced 16 snapshots each with no overflow. Count-only cells recorded zero snapshots and the same callback count. This outcome A/B detects no integrity or event-count difference; elapsed time was not measured, so smaller timing perturbations remain unbounded.

The 16 callback-order samples were identical across boards, EOF placement, and repeats. `IN_STATE` low18 and BF0 mapped to descriptors 2–15 for ordinals 1–14 and descriptor 15 for ordinals 15–16. BF1 mapped to descriptors 1–14 and then 14 for ordinals 15–16. `IN_DSCR` mapped to 3–15 through ordinal 13 and then not to a known descriptor. `IN_SUC_EOF_DES_ADDR` was zero through ordinal 15 and mapped to descriptor 15 at ordinal 16. Raw status carried `IN_DONE` on all samples, with `INFIFO_FULL_WM` also set at ordinal 5; ordinal 16 carried RX EOF. Callback ordinal is delivery order, not a descriptor identity, and the MMIO reads are after callback dispatch begins rather than atomic hardware-edge samples.

Both boards were restored app-only to IQTEL2 SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`, with final radio-off preflight passing. No PSRAM, Wi-Fi/PHY, or RF path was used. The candidate SHA-256 is `F08476B77CB8AA4FA13907CBA6E3A83AFF469F7366EA51743624FF52493FF459`. See the [receipt-checked comparison](../evidence/physical/auxiliary/s3-gdma-eof-progress-20261204/physical-attempt01/derived-comparison.md) (Markdown SHA-256 `AE9AAEA8A7A4DD99F10EA66944486AB8057DC26BDF9C34CA8F1EFBF0C470352E`; JSON SHA-256 `78B49E0DA4A509CEEBF712700DCCC2B67C1707BCD51CCC040EEB9DA31D87E5F5`), [firmware specimen](../specimens/s3-psram-probe/gdma-eof-progress/main/main.c), [summarizer](../specimens/s3-psram-probe/gdma-eof-progress/summarize_gdma_eof_progress.py), and [focused tests](../tests/test_s3_gdma_eof_progress_comparison.py).

The sequence establishes repeatable register-to-descriptor associations for this callback-delivery trace only. It does not establish universal pointer semantics or explain the mapped-PSRAM timeout. The matched callback-cycle observer described below measures the cost of the bounded pointer reads for this exact SRAM path.

## GDMA callback pointer-observer cycle cost — paired radio-off capture, 2026-12-04

The `gdma-eof-cycle-cost` specimen samples `esp_cpu_get_cycle_count()` on entry to `on_recv_done` and immediately after the optional pointer observer. Both count-only and observe arms perform the same entry/exit counter reads and save one delta per callback; the observer arm additionally reads the pointer registers and stores their values. No pointer data is printed from callback context.

S3-A/COM16 and S3-B/COM27 each completed three repeats of non-final and terminal EOF placement in both arms, for 24 transfers. Every 49,152-byte internal-SRAM copy passed data, descriptor ownership, callback/EOF, error, and idle gates. All 192 matched callback ordinals were present with zero sample overflow. Each board/EOF condition measured count-only median 7 cycles, pointer-observer median 159 cycles, and paired difference median 152 cycles (range 152–153). At the configured 240 MHz, the paired difference is approximately 0.63 μs.

The cycle interval starts at the first callback-entry CCOUNT read and ends after the observer arm's MMIO reads and pointer stores. The measured delta includes the observer branch and any interrupt preemption; it excludes dispatch latency before the first read and callback work after the second. This is not full ISR latency, transfer duration, PSRAM timing, or evidence about the mapped-PSRAM timeout. Both app-only restores and final preflights passed to the IQTEL2 radio-off baseline.

The app image SHA-256 is `8BA90B1C3FFB04103541A59C315A716EA52D4C67F1C0525884200F07BC6A3A2A`; build receipt SHA-256 is `837BCFEE8D6834E04A53F5B47A21C962C575FBC8DB59E8685F3B00FBBAC3A16C`. The [receipt-checked comparison](../evidence/physical/auxiliary/s3-gdma-eof-cycle-cost-20261204/physical-attempt01/derived-comparison.md) is SHA-256 `C7D8481CAA6A62004A55ED6CDE56D5394FA68BAB1076DE5CDE4E22FD943A8C04`, with JSON SHA-256 `975804714812BC1B9B58A793B2C61BB4CD87DE4FD9016A983EE275CC99B2DECC`. The focused cycle capture/summary tests pass 6/6 and the enrollment regression passes 7/7.

**Completed in the single-descriptor follow-up:** a fixed 1,024-byte chain passed on both boards for internal-SRAM and PSRAM destinations at 16/32/64-byte burst settings. This verifies a finite radio-off copy path only; it does not establish sustained streaming or explain the separate three-descriptor PSRAM corruption.

## Raw-byte descriptor geometry and offset-32 association — 2026-12-04

The fixed 1,052-byte, 32-byte-burst, terminal-EOF matrix was completed on S3-A/COM16 and S3-B/COM27 with radio initialization absent. The corrected raw-byte v0.1.1 specimen passed all SRAM conditions and the single-descriptor PSRAM condition (15/24 passes per board); all three multi-descriptor PSRAM conditions failed 3/3 on both boards. Attempt02 is preserved as a deployment failure: a mismatched CAPS identity blocked verification before any DMA test and S3-B was restored.

Attempt03 captured the actual bytes for every RX descriptor. All 48 corresponding segment hashes are identical across boards. In the `[4,1048]` and `[4,1024,24]` PSRAM layouts, descriptor 1 begins with the 32-byte prefix at source-buffer offset 32 in every repeat on both boards. It matches 1,024 bytes in each layout; the 1,048-byte descriptor then ends in four zeros and 24 untouched sentinel bytes. The `[1028,24]` layout instead copies the first 1,028 expected bytes and leaves its 24-byte tail sentinel and DMA-owned. The raw summary classifies expected matches, other bytes, and sentinel bytes independently of firmware totals.

This is evidence of a repeated content association against the statically zero-initialized 4 KiB source buffer. It is not proof that GDMA rounded a source address, skipped a burst, or followed any particular undocumented mechanism. The complete [attempt03 receipt-checked comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-20261204/physical-attempt03/derived-comparison-v2/derived-comparison.md) records the 30/48 PASS, 18/48 FAIL result, 48/48 cross-board raw hash matches, firmware identity, and successful IQTEL2 restoration/final preflight.

**Completed below:** the paired 28/32-byte cut campaign ran on both S3 boards and preserved raw bytes for every RX descriptor.

## Two-board 28/32-byte GDMA descriptor-cut campaign — 2026-12-04

With a 1,052-byte internal-SRAM source, 32-byte burst, terminal EOF, and radio-off startup, all SRAM destinations passed (36/36 transfers). PSRAM passed the one-descriptor `[1052]` control and the two-descriptor `[32,1020]` cut (12/36 transfers total); it failed `[4,1048]`, `[28,1024]`, `[4,24,1024]`, and `[4,28,1020]` on all repeats on both boards (24/24 failures). The `[28,1024]` geometry failed 3/3 per board while `[32,1020]` passed 3/3 per board.

Independent raw analysis matched 78/78 corresponding descriptor-segment hashes between S3-A/COM16 and S3-B/COM27. Failed PSRAM segments retain the previously observed source-buffer offset-32/64 byte-pattern associations; for `[28,1024]`, the second descriptor matches source-buffer offset 32 for 1,024/1,024 bytes. This is byte evidence, not proof of an address-rounding, cache, or GDMA root cause. Both boards restored app-only to IQTEL2 radio-off baseline SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA` and passed final preflight; no RF path ran.

The [receipt-checked comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-cut32-20261204/physical-attempt01/derived-comparison/derived-comparison.md) has SHA-256 `0DD78BA442A7D6AE420F8345E1930D0F4C838474D61459900CF4970D5D19B57A`; the JSON comparison SHA-256 is `2CF84F8B69E6155767B462477451E147EDD3385B8EB71FDFFF3B885336C66735`. The candidate app SHA-256 is `E57CAC6D4AA6B9A3316E7D8C02702DC6F90B934830E06843983D67D8C9E4B62B`.

**Completed below:** the nine-geometry paired cut sweep compared PSRAM destination behavior around the tested 32-byte boundary and recorded an additional 31-byte SRAM timeout.

## Descriptor-cut sweep and source-buffer boundary association — 2026-12-04

The two-board radio-off sweep kept the source and total transfer at 1,052 bytes, the configured burst at 32 bytes, and EOF on the terminal descriptor. It completed 108 transfers, with 66 PASS and 42 FAIL. SRAM passed 48/54; `[31,1021]` timed out before RX_DONE/EOF in all six trials and left RX non-idle, with no raw descriptor data. PSRAM passed 18/54: all repeats for single-descriptor `[1052]` and aligned first cuts `[32,1020]` and `[64,988]`. The other six paired two-descriptor PSRAM cuts failed across all repeats.

Raw descriptor bytes from failures associate the second segment with source-buffer offsets rounded to the next 32-byte boundary (32, 64, or 96). The corresponding 96 raw descriptor hashes match across S3-A/COM16 and S3-B/COM27. This is a measured byte-pattern and completion result, not proof of how GDMA forms addresses. Both boards passed app-only restoration and final radio-off preflight. No RF path ran.

The [comparison report](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-cutsweep-20261204/physical-attempt01/derived-comparison/derived-comparison.md) SHA-256 is `4B7EFA1FBD7550D3EB3AC7A58FBC1D512657BC9FE2834D1E94D55B23D57337E5`, and its JSON SHA-256 is `FA77D06E495954646EA4D344200CDB1E5B08250C869D8DACD513C688046B61AA`.

**Completed below:** the burst-size sweep varied terminal-EOF descriptor cuts and captured raw data on both boards.

## GDMA burst-size and descriptor-cut sweep — 2026-12-04

The radio-off 1,052-byte specimen tested seven partitions at 16-, 32-, and 64-byte configured burst, using SRAM and PSRAM destinations, three repeats, and both S3 boards. All 252 transfers completed; 186 passed and 66 failed. Every SRAM transfer passed. Per board, PSRAM passed 15/21 trials at burst 16, 9/21 at 32, and 6/21 at 64; every cell reproduced in all repeats. The single-descriptor control passed for every burst size.

In every failing PSRAM split, the second descriptor's bytes associate with the source backing buffer beginning at the next configured burst boundary after the first cut. For example, first cuts 28/33/48 associate with offsets 32/48/48 at burst 16, 32/64/64 at burst 32, and 64/64/64 at burst 64. The cut-33 body also retains 11 sentinel bytes at burst 16 and 27 at burst 32. All 234 corresponding raw segment hashes match across boards. This extends the boundary pattern beyond a fixed 32-byte setting, but does not identify a DMA or cache mechanism.

The [comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-burst-sweep-20261204/physical-attempt01/derived-comparison.md) SHA-256 is `7297B7E8D62DFD5C7399427B498C51B6A39ED358BA7C294CE4C0F73E777A8D27`; its [JSON receipt](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-burst-sweep-20261204/physical-attempt01/derived-comparison.json) SHA-256 is `2E3E8BE71EB7D3DD1C9F0659D64B854B3E2680CB507F6942D45281B83975F455`. Both boards restored app-only to IQTEL2 radio-off image SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA` and passed final preflight. No RF path ran.

**Completed:** destination phase did not change the observed outcomes. The source-phase sweep below likewise found invariant results and raw bytes across its selected TX pointer phases.

## Source-pointer phase versus PSRAM RX descriptor boundary — 2026-12-04

The independently buildable [v0.6.0 source-phase specimen](../specimens/s3-psram-probe/gdma-eof-geometry-1052-source-phase-sweep/) uses one 1,052-byte internal-SRAM TX descriptor, five terminal-EOF RX partitions, internal-SRAM/PSRAM destinations, 16/32/64-byte configured bursts, and four burst-compatible source phases. It captures the complete 4 KiB source backing region and all raw RX descriptor bytes. The destination pointer phase is fixed at zero. The app-only image SHA-256 is `AE1DF29C3A7EFC4B587D6B6D5047D485BF0A051684F26FBBE143D273AC6629DB`; the build receipt SHA-256 is `3B950F83FCF6A9C5B92C6249950CDCACE4CAEB7E16A5DEE1022AA5EBD0CFEDA4`.

S3-A/COM16 and S3-B/COM27 each ran 360 copies. There were 504 PASS and 216 target-reported FAIL outcomes in the paired matrix. All 360 SRAM-destination copies passed. PSRAM repeated the cut/burst-dependent pattern on both boards: `[28,1024]` failed at all bursts; `[32,1020]` failed only at 64; `[33,1019]` failed at all bursts; `[48,1004]` failed at 32/64; and `[1052]` passed at all bursts. Within each cell, the result repeated for every source phase and all three repetitions.

There were 180 matched four-phase families; result and raw segment hashes were invariant across source phase in every family. All 360 paired condition/repeat groups matched between boards in raw segment hashes, source backing hashes, and outcomes. The anomalous second PSRAM segment remained associated with a fixed logical TX-payload offset as its physical backing-region offset changed with source phase. It followed the next configured burst boundary after the first RX cut: for example, cut 28 mapped to logical offset 32 at bursts 16/32 and 64 at burst 64; cut 33 mapped to 48 at burst 16 and 64 at bursts 32/64. The TX source is a single descriptor throughout, so the varied descriptor geometry is exclusively on the RX chain.

This strengthens the observation that failed PSRAM split behavior is tied to RX cut and configured burst rather than the absolute TX source address phase. It does not prove a source-address rounding rule or identify an RX, cache, PSRAM, or silicon mechanism. The [receipt-checked comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-source-phase-sweep-20261204/source-phase-comparison/derived-comparison.md) SHA-256 is `DF308BE070B228D14E70801B9AFC049D4E73499FDAAD7690D677F3A042B5AE52`; its JSON SHA-256 is `F2B68C33E81BC0A63A40943A54CAABE7C0D74A762201B8A1C34558A054E5B781`. Both boards restored app-only to IQTEL2 radio-off baseline SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA` and passed final preflight. No Wi-Fi/PHY, RF receive, or transmission path ran. Focused host/enrollment tests passed 21/21.

**Completed below:** direct AHB-GDMA exercised the pinned IDF split/merge helper with raw body, stash, and merged-payload readback.

## GDMA same-base raw PSRAM terminal-tail control — 2026-12-04

The v0.1.3 paired radio-off campaign put the pinned IDF cache-split helper and raw all-PSRAM `[1024,28]` descriptor chain on the same persistent 1,088-byte PSRAM allocation. Both arms used the same 1,024-byte body base; the raw tail began at +1,024 while the helper tail used a separate internal-SRAM stash. Three repeats per burst and board yielded 18 matched within-board pairs. Both arms passed every transfer, and their two raw descriptor-segment hashes were identical in all 18 pairs.

The full seven-condition-per-burst matrix produced 108 PASS and 18 target FAIL of 126 trials. All failures remained the nonterminal PSRAM `[28,1024]` geometry. The other PSRAM control and every SRAM control passed. All 63 cross-board condition/repeat hash and disposition pairs matched; both boards restored app-only to radio-off IQTEL2 and passed final preflight. The evidence shows that the internal stash is unnecessary for this terminal-tail transfer, without explaining why the same short segment fails when it is first. The result is scoped to this payload, helper, IDF/patch build, and burst range.

The [v0.1.3 specimen README](../specimens/s3-psram-probe/gdma-eof-geometry-1052-idf-cache-split-tail-control/README.md) contains reproduction commands. **Completed below:** the follow-up placed segment 2 at a burst-compatible offset in the same aligned PSRAM allocation and captured the intervening gap.

## Shared-allocation gap control for PSRAM `[28,1024]` — 2026-12-04

The v0.1.4 radio-off candidate used one 1,088-byte allocation for each shared case, initialized and cache-synchronized once. The second descriptor began at offset 32 for configured bursts 16/32 and offset 64 for burst 64. Both boards completed the 81-trial matrix (three repeats for each of 27 conditions). There were 126 PASS and 36 target FAIL outcomes; all 81 cross-board condition/repeat pairs matched in raw bytes and disposition.

The shared allocation did not change the `[28,1024]` disposition: in 36 matched board/domain/burst/repetition comparisons, separate and shared arms had identical result and segment hashes. The PSRAM canary changed in 18/18 shared trials; the SRAM canary remained intact in 18/18 controls. For every PSRAM shared trial, the gap exactly held source bytes from index 28 to the chosen offset, while segment 2 held the payload suffix beginning at that offset and then zero padding. This ties the observed byte association to the measured gap/offset layout, but not to a known internal DMA or cache mechanism.

Attempt01 is preserved as a firmware command registration failure and performed no matrix. Attempt02's raw captures are complete. The original S3-A receipt's `INCONCLUSIVE` analyzer status and per-trial classifications remain unmodified; the derived v3 report reanalyzes unchanged raw records and corrects 12 analyzer-affected rows because the v0.1.4 host check assumed a zero phase for shared SRAM segment 2. It verifies the exact PSRAM payload/gap byte pattern. Both boards app-only restored IQTEL2 SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA` and passed radio-off preflight.

The [receipt-checked v3 Markdown comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-shared-gap-control-20261204/physical-attempt02/derived-comparison-v3/derived-comparison.md) SHA-256 is `3A9F5B13B88C45494477F0DA56C50BB4C3159A978D4B8362C8EAF190B421C241`; its JSON SHA-256 is `8B3EFBC64B1DFF76DF33B45C2E4F6D2B0F9140A0DC932DB9D2561385772D124D`. The summarizer SHA-256 is `9926649A0C7A967B9C138E9FFBE4ACE1566D2E32D1BE2B66618F14F14F0FFA78`; the capture analyzer SHA-256 is `490CAC6F602C62AD7A92625AF6DEB3B8C89FCB090ADE6AC95DFDDF8181989AFD`. The 245,008-byte candidate SHA-256 is `13B76E1A32C6B121B3EF0D88671828155EE7D22301AD77A6D86A983A30CBA785`.

**Completed below:** the fixed-extent destination-offset sweep held burst 32 and varied the shared second destination pointer through offsets 32/64/96 with a constant 1,152-byte backing allocation.


**Completed:** a fixed-extent destination-offset sweep held burst 32 and moved the shared second-destination pointer through offsets 32/64/96.

## Fixed-extent destination-offset sweep — 2026-12-04

The v0.2.1 radio-off specimen used a constant 1,152-byte backing allocation for every shared PSRAM/SRAM destination and each offset. The ten-condition matrix included separate `[28,1024]` and single `[1052]` controls, then shared `[28,1024]` offsets 32/64/96 at burst 32. Both S3 boards ran three repeats per condition: 60 trials, 36 PASS and 24 target FAIL. All 30 cross-board paired rows matched in raw segment hashes and disposition; all 36 within-board separate/shared comparisons matched in result and raw hashes.

The SRAM shared controls passed 18/18 with intact gap canaries. PSRAM shared trials failed 18/18 for every offset. In every PSRAM trial the first four gap bytes equal source payload `[28:32]`, and segment 2 equals source payload `[32:1052]` followed by four zero bytes. The remaining gap bytes stayed canary for offsets 64/96. The result is unchanged as the destination pointer varies; that rejects destination offset as the control for this signature within the tested conditions. It remains an empirical byte association and does not locate the address advance inside the DMA/cache path.

Attempt01 used offset-dependent backing extents (1,088 or 1,152 bytes) and remains exploratory; it is not mixed into this result. Attempt02 capture receipts used analyzer 0.2.1; v3 offline reanalysis used analyzer 0.2.2 to correct the expected-gap-length metadata while preserving all raw UART records and target dispositions. The [comparison Markdown](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-destination-offset-sweep-20261204/physical-attempt02/derived-comparison-v4/derived-comparison.md) SHA-256 is `BE1C8B63EAEE1F8F509AE2D143C5FABCC66A48ADD306DF503F4620A86B5807A4`; the [JSON](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-destination-offset-sweep-20261204/physical-attempt02/derived-comparison-v4/derived-comparison.json) SHA-256 is `43A2EB8A02C1F7677B59DD7DCB237E2C9B8C3F6D1641077375CDD50B954699C1`.

The 245,280-byte candidate app SHA-256 is `F14BEA7BAC0C6F5659E750B667345CF5892C320A6DC06D28A973E00D41016D3C`; its build receipt SHA-256 is `EDB8625D765908AF34D54919DFDF6A6A9F34DC386D9102D4BD73836AE4C5858F`. Both boards restored app-only to IQTEL2 radio-off baseline SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA` and passed final preflight. No radio was initialized.

**Completed below:** the paired fixed-offset burst sweep held the second destination at offset 64 and varied configured burst 16/32/64 in matched PSRAM/SRAM controls.


## Fixed destination offset / GDMA burst sweep — 2026-12-04

The radio-off v0.1.0 specimen fixed the `[28,1024]` shared second destination at offset 64 inside a 1,152-byte allocation, then varied configured burst 16/32/64. Separate-allocation `[28,1024]` and single `[1052]` controls ran in PSRAM and SRAM. The paired S3-A/COM16 and S3-B/COM27 matrix completed 108 trials: 72 PASS and 36 target FAIL. Every SRAM and single-descriptor PSRAM trial passed; both separate and shared PSRAM `[28,1024]` failed at every burst. All 54 cross-board condition/repeat pairs matched in disposition and raw segment hashes. All 36 within-board separate/shared pairs matched in disposition and raw bytes.

With destination offset held at 64, the shared PSRAM byte association moved from source offset 32 at bursts 16/32 to offset 64 at burst 64. At bursts 16/32, the gap prefix held source `[28:32]`, segment 2 held `[32:1052]` plus four zeros, and the rest of the gap stayed canary. At burst 64, the entire 36-byte gap held `[28:64]`; segment 2 held `[64:1052]` plus 36 zeros. All shared SRAM gap canaries stayed intact. This separates the observed transition from destination-offset changes and supports a configured-burst association in this bounded copy matrix, but it does not identify whether GDMA, cache handling, or PSRAM access causes the result.

The [standalone specimen record](../specimens/s3-psram-probe/gdma-eof-geometry-1052-fixed-offset-burst-sweep/README.md) includes commands and limits. Candidate app SHA-256 `C1F86A8F4BCBA4236A84A8C61F485DDBE34172A87B7D5B7E48113946FA235265`; build receipt SHA-256 `53703E90FC15FBC43634C74CAC12C5C7F99B948250BF94BC8FA3DBF2C27E0682`; comparison Markdown SHA-256 `51D8DFA2160B0185302B2AFB940A3EA538F963D332F2C1BAAFAC47F9BF07869D`; JSON SHA-256 `F6389AB2C1D508CB3E88D061B753D86521AD040F56CC91A1FFDE4954594383F1`. Both boards restored app-only to the IQTEL2 radio-off baseline and passed final preflight. No RF path ran.

**Completed below:** the paired fixed-offset cut sweep varied descriptor length across the 32-byte boundary on both boards.

## Fixed-offset descriptor-cut sweep — 2026-12-04

At burst 32 and shared destination offset 64, the 26-condition matrix completed with three repeats on S3-A and S3-B (156 total trials). There were 96 PASS and 60 target FAIL outcomes. Every SRAM condition passed. In PSRAM, the single descriptor and `[32,1020]` split passed; cuts 24/28/33/36/40 failed in both shared and separate-allocation forms. All 78 cross-board paired condition/repeat rows matched in raw hashes and disposition, and all 72 separate/shared pairs matched in result and raw hashes.

Shared PSRAM captures associated segment 2 with source offset 32 for cuts 24/28 and offset 64 for cuts 33/36/40. Cut 32 passed with intact gap canaries. The association is limited to this finite memory-to-memory geometry and does not identify the internal address/cache mechanism.

Attempt01 is retained as an incomplete capture after candidate deployment, with both boards restored. Attempt02 records a post-flash capability-verification failure on S3-A after app write; S3-A was restored and S3-B was not modified. Attempt03 is a one-board/one-repeat smoke and is not pooled. Attempt04 is the paired result. Its [receipt-checked Markdown](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-fixed-offset-cut-sweep-20261204/physical-attempt04/derived-comparison/derived-comparison.md) SHA-256 is `44DA814F489361F7CBC104BB013FF23C4E40F4C81F73B2D989082FEA5BFD210A`; the [machine comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-fixed-offset-cut-sweep-20261204/physical-attempt04/derived-comparison/derived-comparison.json) SHA-256 is `590EFF2C7BA5B144DCF149D2EA5049E879B50303582E988C941F607F196C4474`.

**Completed below:** the paired 29–34-byte microcut sweep mapped the tested transition and exposed a repeated partial-segment tail.

## GDMA 32-byte boundary microcut — 2026-12-04

Attempt04 of the [radio-off microcut specimen](../specimens/s3-psram-probe/gdma-eof-geometry-1052-boundary-microcut-sweep/README.md) completed 156 trials on S3-A/COM16 and S3-B/COM27: 60 PASS and 96 target FAIL. All 78 cross-board dispositions matched. Sixty cross-board pairs had bytes and matching segment hashes; 18 matching SRAM timeout pairs had no bytes. Separate/shared outcomes matched in 72/72 pairs; 54 byte-bearing pairs had matching hashes and 18 timeout pairs had no bytes.

PSRAM shared cuts 29/30/31 failed 6/6 and matched the burst-32 source-offset-32 pattern. Cut 32 passed 6/6 with intact gap. Cuts 33/34 failed 6/6 and associated segment 2 with source offset 64, but the exact pattern did not match: in all six trials per cut, 988 bytes matched the payload suffix, followed by four zero bytes and 27/26 untouched `0xA5` bytes. Captured source backing at indexes 1052–1055 was `7A FD 80 03`, unlike those returned zeros. SRAM cuts 29–31 timed out before callbacks/EOF without segment bytes; cuts 32–34 passed. These observations are a repeatable finite-copy signature; the mechanism remains unresolved.

The corrected [comparison Markdown](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-boundary-microcut-sweep-20261204/physical-attempt04/derived-comparison-corrected/derived-comparison.md) SHA-256 is `8E781CDF8A7C47C7D86D06FB4D38C4DBA42486E9073615FC4021A6119A24BCFF`, with JSON SHA-256 `52725078CD32DE967EAEB20D32D9D2486AEAE2B3450815F85E65F127E4B5BA18`. The app-only image SHA-256 is `7BA99B95B2A06B46048F93C304AB0D2C68DB44239C7A014750CD518DE54A4A3D`, build receipt SHA-256 `6B6C0D79A0D9F692081FCCEC47701E23A407BBAA53204DB9B6445CBBAC1CA359`. Both boards restored app-only to IQTEL2 and passed final preflight. No RF/streaming path ran. The [attempt ledger](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-boundary-microcut-sweep-20261204/attempt-dispositions.md) preserves the incomplete and commissioning runs.

**Completed below:** the source-tail marker was captured beyond the TX descriptor's declared extent on both S3 boards.

## Source-tail boundary check and next discriminator — 2026-12-04

The source-tail specimen kept the burst-32 cut matrix, source payload, RX descriptor lengths, destination offset, and allocation forms fixed. It changed the internal-SRAM source backing at offsets 1052–1115 to a repeating D0..EF marker and captured the complete 4 KiB backing region in every trial. The TX descriptor remained exactly 1,052 bytes.

Both S3-A/COM16 and S3-B/COM27 completed three repeats of all 26 conditions: 156 trials, 60 PASS and 96 target FAIL. All 78 cross-board outcomes matched; all 60 byte-bearing raw segment-hash pairs matched. Both boards restored app-only to the IQTEL2 radio-off baseline and passed final preflight.

Receipt-checked reanalysis verified the marker in every captured source backing, then inspected 804 candidate-tail positions across the 60 PSRAM split trials. Zero bytes matched the D0..EF marker. The candidate positions held zeros for cuts 29–31, and four zeros followed by untouched 0xA5 sentinels for cuts 33/34.

The descriptor extent limits the conclusion: source offset 1052 was outside the declared 1,052-byte TX descriptor. The result shows no visible read beyond that TX extent; its absence is consistent with ordinary descriptor-length enforcement. It cannot test whether an explicit TX continuation would fill the candidate source-offset shortfall, nor locate the zeros.

The [authoritative comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-source-tail-discriminator-20261204/physical-attempt01/derived-comparison-v4/derived-comparison.md) has Markdown SHA-256 5A2073123247FA1E4A2ED24814C91F3BB390FD34C93C14856AE5F1EBEB9105E7 and JSON SHA-256 900B54469DF0FEB2744858B9E44BCFC9F888B15ADBAEDB4C7C20DD842720084B. The [attempt ledger](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-source-tail-discriminator-20261204/attempt-dispositions.md) separates the S3-A commissioning smoke, paired campaign, and superseded summaries.

Next keep the RX extent at 1,052 bytes, and explicitly extend TX only by the 32-byte rounding shortfall for each PSRAM cut. Retain matched 1,052-byte TX and SRAM controls. This tests whether a deliberately transmitted continuation fills the measured candidate span without changing RX destination geometry; any match remains byte-level evidence, not mechanism proof.

## Explicit TX continuation — paired result, 2026-12-04

The independently buildable radio-off v0.1.0 specimen held all RX descriptors at a total of 1,052 bytes and extended only the PSRAM two-descriptor TX stream to the next 32-byte boundary. The commissioning smoke completed all 26 conditions on S3-A/COM16. The paired S3-A/COM16 and S3-B/COM27 campaign completed 26 conditions × three repeats × two boards (156 trials); 60 target PASS and 96 target FAIL were retained. Both app partitions were restored to the IQTEL2 baseline and passed final radio-off preflight.

The candidate source backing matched its independent fixture in every trial. In the 60 PSRAM split trials with nonzero TX extension, all 804 inspected candidate-tail bytes matched D0..EF and all 60 sequences were exact. The extension lengths were 3, 2, 1, 31, and 30 bytes for first cuts 29, 30, 31, 33, and 34. The previously observed candidate source offsets (32 or 64) therefore returned the exact bytes made available by extending TX. This supports the source-offset interpretation of the earlier zero-fill signature in this finite profile; it does not locate the hardware mechanism. The 60 marker-delivery trials remain target FAIL against the original logical payload.

The [authoritative v3 comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-continuation-20261204/physical-attempt01/derived-comparison-v3/derived-comparison.md) has Markdown SHA-256 38565FB3B9DDE2D5B04777000D2C58C8554478F261ABBA6C81B0B9529ACFC9EB and JSON SHA-256 C64579A1C0D0AA85ED3E331BCC94A39B9F7BA59B529FFD6EB685BABC813AE737. Candidate image SHA-256 is 35B65B39856AFFEA5A6BACB2154FC5E065B4B456C3001B7E8886C8C7F57B56F1; its build receipt SHA-256 is AC0DC1A1A9589810D5EEDAF0C4682439CF4D764DD4F58C65A641AFF8A8FA2AB8. The [attempt ledger](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-continuation-20261204/attempt-dispositions.md) marks earlier summary versions superseded and preserves the separate smoke.

No Wi-Fi/PHY, RF, or streaming path ran. The [standalone specimen](../specimens/s3-psram-probe/gdma-eof-geometry-1052-tail-continuation/README.md) includes build and campaign reproduction commands.

Next hold the first RX cut at 33 bytes and sweep only TX extension from 0 through 31 bytes, with matched SRAM, zero-extension, and exact-RX-length controls. Measure how the exact candidate-tail span grows with declared TX length, preserving every target FAIL classification.

## Fixed-cut TX-extension dose sweep — 2026-12-05

The independently buildable [dose-sweep specimen](../specimens/s3-psram-probe/gdma-eof-geometry-1052-tail-dose-sweep/README.md) tested whether the candidate source-tail span changes with declared TX length while holding RX length and destination geometry fixed. S3-A/COM16 and S3-B/COM27 each completed 108 trials: shared PSRAM cut 33/1,019 with TX extension 0–31 (three repeats each), plus unchanged-length single-descriptor, separate-allocation PSRAM, separate SRAM, and shared SRAM controls.

All 192 extension trials were receipt- and raw-byte-validated. For every extension e, all six trials across both boards showed an exact D0.. prefix of e bytes at candidate source offset 1,052 / destination segment offset 988. At extension 31, D0..EE filled the 31 scored positions. The remaining tail bytes have a sharp, repeatable transition: extensions 0–4 show zero fill only up to the next four-byte boundary and then 0xA5; extensions 5–31 show zero after the marker prefix. This begins between TX lengths 1,056 and 1,057. It is an observed byte pattern, not a cache or DMA mechanism finding. The logical target result remained FAIL for every shared-PSRAM extension condition. Each board had 9 PASS and 99 FAIL: single-descriptor PSRAM and both SRAM controls passed; separate-allocation PSRAM cut-33 and every shared-PSRAM extension failed. All 108 cross-board condition/repeat dispositions and byte-bearing raw-segment hashes matched.

The [comparison report](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-dose-sweep-20261205/physical-attempt01/derived-comparison-v2/dose-sweep-comparison.md) SHA-256 is 9A77975FA2013179CD8DB31A4A157252E4CE3B20B6B443F2E56316C09358E55B; JSON SHA-256 is F2D9EFD4A3EECE6EA1694441DAFB44766A456EE3EE92B92D187CB7C3EAA63114. The image is D4ED38D6E7EE00A79E70E155F5B51199CAFB7006FB91842388C2BE1A509979E7; its build receipt is CE6E106F625A51C4558CE02D84EB672D063717A82A8FCADA2D9D40F4167F7670.

Both S3 specimens restored app-only to the IQTEL2 radio-off baseline and passed final preflight. No Wi-Fi/PHY or RF code ran. This supports exact TX-length-dependent marker visibility for this finite geometry, not a hardware-mechanism explanation.

**Next:** run a destination-prefill crossover at extensions 0, 4, 5, and 31, changing only the full-allocation prefill between 0xA5 and 0x5A. Keep source, geometry, burst, cache preparation, and RX total fixed; counterbalance on both boards and capture complete destination/gap bytes. This directly tests whether the suffix follows the new canary or remains zero.

## Destination-prefill crossover — paired result, 2026-12-05

The [standalone specimen](../specimens/s3-psram-probe/gdma-eof-geometry-1052-tail-prefill-crossover/README.md) crossed TX extensions 0/4/5/31 with full 1,152-byte shared-destination prefills 0xA5/0x5A. RX stayed 1,052 bytes at cuts 33/1,019; the second destination began at offset 64; burst remained 32. S3-A/COM16 and S3-B/COM27 each completed 24 trials (eight conditions × three repetitions), and all 48 target transfer results remained FAIL.

The marker prefix length matched the requested extension in every trial. After TX=1,056 (extension 4), the 27-byte suffix matched the selected prefill. After TX=1,057 (extension 5), the 26-byte suffix was zero under both prefill patterns on both boards. At extension 0, the 31-byte scored window held four zero bytes and 27 prefill bytes; extension 31 filled the entire window with the marker. All 24 cross-board condition/repetition pairs matched in both the tail and full-allocation SHA-256, and every raw allocation agreed with the captured RX segments and gap.

The [derived comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-prefill-crossover-20261205/physical-attempt01/derived-comparison/comparison.md) SHA-256 is 2FA429A8926A2F24D7D4BBC529A225720471BAE7B1C752E45C0FCDEFCC878555; JSON SHA-256 is 6F36831309E07C9D64962462A1AD9C4412E3FA7AD65035A0AE84B68BFAD95125. Candidate image SHA-256 is B8843FDCE3BA15F45706BD01E30155F0E87A6A2609BB642743D21D2509B87792; build-receipt SHA-256 is E9572457535C5F14D8B0CC4E9A003A1874043380E7EE222C2C93F4C0E996A913. Both boards restored app-only to the IQTEL2 radio-off image and passed final preflight; no RF path ran.

This confirms the zero suffix is invariant to these destination canaries in the tested finite profile. It does not distinguish an active zero write from cache visibility or another memory-path effect. Next pair DMA with a CPU-only zero-write plus identical cache-sync/readback and a no-DMA prefill-preservation control, retaining full-allocation receipts and the original target FAIL classification.

## Destination-prefill controls — paired result and analyzer correction, 2026-12-05

The radio-off [prefill-controls specimen](../specimens/s3-psram-probe/gdma-eof-geometry-1052-tail-prefill-controls/README.md) held RX at 1,052 bytes, cuts 33/1,019, shared destination offset 64, burst 32, and a 1,152-byte PSRAM allocation. DMA extensions 4/5 were crossed with 0xA5/0x5A; NO_DMA and CPU_ZERO controls used the same allocation and synchronization path. S3-A/COM16 and S3-B/COM27 each produced the complete eight-condition, three-repeat matrix.

An initial host analyzer marked the software-control rows INCONCLUSIVE because it required a `destination_prefill_byte` scalar in `gap` records, which carry the gap data without that scalar. The original captures were retained unchanged. The corrected analyzer also derives each DMA full-allocation hash from the raw hex record. Offline reanalysis validated both 24-row matrices; all 24 cross-board condition/repetition full-allocation hashes and analyzed outcomes matched. Per board, 12 DMA trials remained target FAIL, six NO_DMA controls passed with the canary intact, and six CPU_ZERO controls passed with exactly bytes 1057–1082 written to zero.

DMA extension 4 showed a suffix following the selected canary; extension 5 showed the 26-byte zero suffix for both canaries. The NO_DMA and CPU_ZERO controls reproduce the expected visible outcomes under the same cache synchronization/readback sequence. This distinguishes the observed DMA bytes from untouched prefill and demonstrates that the software zero control can create the same suffix, but it still does not locate the zero write or resolve the cache/memory path.

The [offline paired comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-prefill-controls-20261205/physical-attempt01/reanalysis/comparison.md) and [attempt ledger](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-prefill-controls-20261205/physical-attempt01/attempt-dispositions.md) preserve both the as-run INCONCLUSIVE receipts and corrected reanalysis. Candidate image SHA-256: `C3B0F2AE68D1ADB2C55A6414A292611319ACB65A2A85979C8B2DE27E9F6E7938`. Both boards restored app-only to the IQTEL2 baseline and passed final radio-off preflight. No radio path ran.

**Completed below:** the paired cache-residency run retained the DMA, no-DMA, and CPU-zero arms and recorded the CPU-visible window before and after M2C synchronization.

## GDMA destination-cache residency — 2026-12-05

The standalone [radio-off specimen](../specimens/s3-psram-probe/gdma-eof-geometry-1052-cache-residency/README.md) held the previous geometry fixed: RX 1,052 bytes at cuts 33/1,019, shared PSRAM destination offset 64, burst 32, 1,152-byte allocation, and TX extension five. It crossed DMA_COLD, DMA_WARM, NO_DMA_WARM, and CPU_ZERO_WARM with full-allocation canaries 0xA5 and 0x5A, three repetitions on each of S3-A/COM16 and S3-B/COM27.

The 12 DMA rows per board remained target FAIL; the six NO_DMA and six CPU_ZERO controls per board passed. For both boards, all DMA_WARM pre-M2C reads retained the complete selected 31-byte canary, while the post-M2C view contained the five D0..D4 marker bytes and 26 zeros. In DMA_COLD, the pre-M2C view already equaled the post-M2C value. No-DMA retained its canary; CPU_ZERO produced five canary bytes and 26 zeros before and after sync. All 24 cross-board condition/repetition comparisons matched across disposition, snapshots, and full-allocation hash.

This directly demonstrates that the warmed CPU cache view can remain at the pre-transfer canary until M2C synchronization for this finite PSRAM test. It is consistent with stale cache-line visibility, while the post-M2C contents still leave the zero-suffix writer/mechanism unresolved. The target FAIL outcomes remain separate from the cache-window observations.

This result agrees with the [ESP-IDF v5.5.5 ESP32-S3 memory-synchronization guide](https://docs.espressif.com/projects/esp-idf/en/v5.5.5/esp32s3/api-reference/system/mm_sync.html): S3 DMA bypasses the CPU cache and M2C invalidates cached data before CPU reads. The same pinned worktree's implementation requires cache-line-aligned start and size unless unaligned handling is selected; M2C forbids unaligned handling. The experiment's whole destination allocation is 64-byte aligned and its 1,152-byte length is a multiple of the measured 32-byte line size. Exact implementation file hashes are in the comparison report.

The [paired report](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-cache-residency-20261205/physical-attempt01/comparison.md) and [machine comparison](../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-cache-residency-20261205/physical-attempt01/comparison.json) retain the hashes and raw-data links. Both boards restored app-only to the IQTEL2 radio-off baseline and passed final preflight. No RF path ran.

The adjacent [paired spool replication](../evidence/physical/auxiliary/s3-spool-paired-replication-20261205/physical-attempt01/comparison.md) then exercised the ordinary receive path on both enrolled S3s. Source review confirmed that this spool uses CPU `memcpy`, CPU CRC reads, and CPU copies into the USB Serial/JTAG FIFO; the IQS PSRAM pointer is not a GDMA buffer. The cache experiment therefore must not be generalized to this spool path, and M2C invalidation should not be inserted here.

The [live-I/Q source audit](S3-LIVE-IQ-MEMORY-OWNERSHIP.md) found that the exercised S3 sample path uses a register-controlled dump ring in on-chip SRAM1, not an ESP-IDF GDMA channel or PSRAM buffer. The CPU follows the ring's bank-select/write-index protocol, then decimates and copies samples into the CPU-owned PSRAM spool. No `esp_cache_msync()` call was found in the active S3 path, and the separate GDMA cache result does not justify adding one.

**Completed below:** validate sample-level quantization, I/Q offsets, RMS, and spectra from the paired IQS1 captures. They contain no frame/index/CRC continuity concern that would justify a bank-handoff trace.

## Paired spool sample analysis - 2026-12-05

The dependency-free [analyzer](../specimens/s3-spool/analyze_iqs_samples.py) verified the paired comparison, board capture receipts, full SPH1 envelopes, IQS1 frame and stream CRCs, raw I/Q hashes, and safe restoration before converting signed 8-bit I-then-Q sample codes. The byte order and signed clamp are backed by pinned ESP-SDR [`iqs_put()`](https://github.com/ESPARGOS/esp-sdr/blob/3ab3b65bb62f2d9427ee33c2c3b627427e729294/main/common/ring_capture.c#L884-L903).

Both records contained zero rail samples, 21 occupied I codes and 20 occupied Q codes. S3-A measured mean I/Q -3.2192/-0.8872 LSB and 2.6254 LSB complex AC RMS; S3-B measured +0.1566/-1.5498 LSB and 2.4456 LSB complex AC RMS. Their strongest non-DC 2,048-point Hann-Welch bin was +61.035 Hz, -47.020 dBFS/bin on S3-A and -48.368 dBFS/bin on S3-B, after per-window complex mean removal. These are separate, uncontrolled ambient records. The near-DC bin is an observed digital component, not an identified RF signal; neither its level nor code occupancy measures calibrated noise or ADC ENOB. The configured sample rate remains nominal.

The [human report](../evidence/physical/auxiliary/s3-spool-paired-replication-20261205/physical-attempt01/sample-analysis/sample-analysis.md), [machine JSON](../evidence/physical/auxiliary/s3-spool-paired-replication-20261205/physical-attempt01/sample-analysis/sample-analysis.json), and [frequency-ordered CSVs](../evidence/physical/auxiliary/s3-spool-paired-replication-20261205/physical-attempt01/sample-analysis/) retain results. Four synthetic tests passed, including known-tone peak/amplitude reconstruction and signed-byte ordering. See the [evidence hashes](../docs/EVIDENCE.md).

The next useful step is a matched source-off/source-on test with one repeatable, bounded ISM-band stimulus and counterbalanced capture order on both S3s. Measure only relative digital response unless the source waveform and RF level are independently characterized; do not use the independent ambient files to infer hardware mismatch.

## Shared-barrier source-off spool pair — 2026-12-05

The ESP8266 source on COM12 was not connected during this continuation, so no TX command was issued. A new [concurrent receive runner](../specimens/s3-spool/run_concurrent_replication.ps1) preflighted both enrolled baseline apps before writing either board, installed the exact spool candidate app-only, released both captures from a shared barrier, then restored and final-preflighted each board. COM16 remained S3-A and COM27 S3-B; both have the radio-off IQTEL2 image installed after the run.

Both captures passed. S3-A recorded 562,617 pairs / 4,500,945 µs; S3-B recorded 562,616 / 4,500,938 µs. Both reported zero drops/overflows and all spool guards, IQS1 frame CRCs, stream CRCs, deferred exports, discards, and final radio-off checks passed. Host command-send skew was 103.8 µs; `SPOOL CAPTURE_STARTED` receipt skew was 104.5 µs; `RXIDLE` receipt skew was 7,203.5 µs. Firmware-reported capture duration differed by 7 µs. The shared host serial transaction intervals overlapped 4,663.720 ms. This is not a sample-clock or RF-aperture synchronization measurement: the firmware emits `SPOOL CAPTURE_STARTED` before `rx_radio_start()` and `RXIDLE` after shutdown.

The dependency-free [sample analyzer](../specimens/s3-spool/analyze_iqs_samples.py) verified IQS bytes, frame/sample indexes, CRCs, hashes, export envelopes, and restoration receipts. Complex AC RMS was 3.1289 / 2.5278 LSB. The strongest non-DC bins were −61.035 Hz / −46.193 dBFS/bin and +61.035 Hz / −47.909 dBFS/bin. No signal identity, calibrated amplitude, receiver mismatch, dBm, sensitivity, or ENOB claim follows from this ambient pair. Deferred exports were 427.7 and 483.7 kB/s apparent rates during concurrent export; this single run is not a live-stream or maximum-throughput qualification.

The original capture receipts used an overstrong label for the acknowledgement-to-idle timing interval. Raw timestamps and serial transcripts were preserved; the [rederived pair receipt](../evidence/physical/auxiliary/s3-spool-simultaneous-baseline-20261205/physical-attempt01/pair-receipt.json) corrects the interpretation to a serial transaction interval and explicitly withholds exact RF sample-edge overlap. The [comparison](../evidence/physical/auxiliary/s3-spool-simultaneous-baseline-20261205/physical-attempt01/comparison.md) and [sample analysis](../evidence/physical/auxiliary/s3-spool-simultaneous-baseline-20261205/physical-attempt01/sample-analysis/sample-analysis.md) retain all derived outputs.

**Next:** when COM12 is reconnected, independently verify its source firmware and fixed low-power 2412 MHz profile, then run the planned counterbalanced bounded source-off/source-on capture. Do not infer a source response from the current ambient baseline.

## Finite 250k/2s profile — S3-B first physical run — 2026-12-05

An isolated ESP-IDF 5.5.5 build and profile overlay produced a 675,952-byte finite spool candidate. It retains the fixed quad-PSRAM configuration and original linker guards while setting a 2-second capture, input rate 16 MHz and decimation 64. Build receipt capacity arithmetic predicts 500,000 pairs and about 1.03 MB of IQS1 within the 1,262,400-byte spool.

S3-B/COM27 passed app-only install, bounded receive, export, discard, baseline restore and final radio-off preflight. The capture yielded 500,273 complex pairs / 2,001,097 µs, 978 frames, 1,027,930 IQS1 bytes, zero drops/overflows and guards `7`. The 1,028,070-byte enveloped export took 4.094 s in this run. This is about 251 kB/s apparent export throughput; continuous signed 8-bit I/Q at the configured 250 kpair/s would require 500 kB/s before framing. The deferred transfer therefore does not demonstrate live-stream margin. The configured rate is not independently calibrated. Offline analysis is hash-bound in the physical attempt folder. Source-off sample statistics (3.051 LSB complex AC RMS; strongest bin +122.070 Hz / −47.256 dBFS/bin) are ambient digital codes with no identified or calibrated RF stimulus.

Attempt01 stopped before RX due to an orchestration bug comparing string `0x10000` against integer `65536`. The candidate installation and restoration receipts both passed, as did a subsequent baseline preflight; the attempt remains FAIL with capture NOT-RUN, and its amendment preserves the correction. The runner and analyzer now accept the actual flash receipt offset representation.

The same profile subsequently passed on S3-A/COM16: 500,271 pairs in 2,001,092 µs, 978 frames, zero drops/overflows and guard flags `7`. Its restore and final baseline preflight passed. The reproducible [pair analyzer](../specimens/s3-spool/analyze_250k2s_pair.py) revalidated both individual attempt receipts and freshly reanalyzed the raw captures before producing a [comparison](../evidence/physical/auxiliary/s3-spool-250k2s-20261205/pair-comparison02/comparison.md): S3-B exceeded S3-A by two pairs and 5 µs, with equal frame counts. These were sequential captures with no source or sample-edge synchronization; separate ambient spectra do not establish receiver mismatch.

S3-B's physical gates all passed, although that runner invocation returned exit code `1` after restore because its analyzer CLI call omitted `--attempt-dir`; offline reanalysis passed from the retained capture. The [postprocessing amendment](../evidence/physical/auxiliary/s3-spool-250k2s-20261205/physical-attempt02/postprocessing-amendment.json) distinguishes the physical PASS from that wrapper failure. The corrected runner completed end-to-end on S3-A.

The [campaign attempt ledger](../evidence/physical/auxiliary/s3-spool-250k2s-20261205/attempt-dispositions.md) also retains the earlier S3-B pre-capture wrapper failure and its successful restoration/final preflight.

**Next:** use the already authorized low-power 2.4 GHz source for counterbalanced source-off/source-on captures when COM12 is connected and positively identified. Keep continuous acquisition and calibrated RF measurement as distinct open gates.

## Spool USB path source audit — 2026-12-05

The 250k/2s export measurement is scoped to the implementation actually used by the spool. At pinned ESP-SDR base `3ab3b65bb62f2d9427ee33c2c3b627427e729294`, `main/common/burst_serial.c` is unchanged from upstream (SHA-256 `145327B687D93F63E867F35427662E49CD9B2E26809988AF77C47E000016200D`). On ESP32-S3, `burst_serial_try_send()` polls `usb_serial_jtag_ll_txfifo_writable()`, submits up to 64 bytes with `usb_serial_jtag_ll_write_txfifo()`, and calls `usb_serial_jtag_ll_txfifo_flush()` for each accepted chunk. The spool handler in the receiver patch requests at most 4,096 bytes per iteration, retries/yields on a full FIFO, and shares a 15-second deadline across the export; it does not call `usb_serial_jtag_write_bytes()` or issue a final `usb_serial_jtag_wait_tx_done()`.

Accordingly, 1.028 MB in 4.094 seconds is a host-observed finite-transfer rate for the low-level FIFO loop and the fixed pyserial reader configured at 2,000,000 baud. It is not a driver write-ring admission/drain result or a transport maximum, and it does not establish continuous-stream margin for 500 kB/s of signed 8-bit I/Q payload. A separate driver-backed run must report write-ring acceptance and final `usb_serial_jtag_wait_tx_done()` drain separately, with the same bounded deterministic host framing. Do not merge those results into the spool number or use either result alone as live-capture qualification.

The source audit was performed against the local pinned ESP-SDR checkout at `C:\cyd-diviner\s3-spool-250k2s-source-20261205`. Its `main/targets/esp32s3/receiver.c` (SHA-256 `A2C5F93663A50C46D8F792FB1B1BED5090242BE331406276E331CA6CC60B304F`) contains the bounded spool handler used for the 250k profile. No firmware was changed or hardware accessed for this audit.

## Spool-shaped PSRAM copy crossover — S3-A physical result — 2026-12-05

The new [radio-off copy specimen](../specimens/s3-spool-copy-crossover/README.md) built with ESP-IDF 5.5.5 commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`. Its 206,816-byte app SHA-256 is `1CDFBE63B43A3FFA4B8ED60A9ECC6CC579BCC2D987CE4D034757B37799592A9B`; the build receipt SHA-256 is `98D6A108680FF911F28423279B388551844FB4D01758CA72D88240F22D1159A0`, and its source-manifest SHA-256 is `4AD7046A7A02DEF53A020EF115B4401F85837BABA018A70C68C78BEA3C8B4C48`.

On S3-A/COM16, 12 counterbalanced trials compared CPU per-frame `memcpy`, AHB GDMA per-frame with bursts off, and internal staging of eight frames followed by 32-byte-burst GDMA plus a CPU tail. All 36 rows passed full content, frame CRC, stream CRC, guard and callback checks. Median elapsed times were 354,385 µs, 385,841 µs and 300,705 µs, respectively; corresponding median rates were 3.262, 2.996 and 3.844 MB/s. Thus per-frame GDMA was 8.2% below CPU `memcpy` throughput, while the staged batch path was 17.9% above it in this finite synthetic workload. No RF was initialized or measured, and no receiver gain is inferred.

The first physical attempt installed the candidate but found no enrolled COM16 serial endpoint immediately after reset. It issued no `RUN`; baseline restore and final radio-off preflight passed. The corrected runner waits up to 30 seconds for the enrolled USB identity. S3-A attempt02 and S3-B attempt01 then passed candidate install, explicit `RUN`, transcript analysis, baseline restore and final radio-off preflight. The [attempt ledger](../evidence/physical/auxiliary/s3-copy-crossover-20261205/attempt-dispositions.md), [S3-A receipt](../evidence/physical/auxiliary/s3-copy-crossover-20261205/S3-A/physical-attempt02/physical-receipt.json), [S3-B receipt](../evidence/physical/auxiliary/s3-copy-crossover-20261205/S3-B/physical-attempt01/physical-receipt.json), and [paired comparison](../evidence/physical/auxiliary/s3-copy-crossover-20261205/pair-comparison02/comparison.md) preserve the runs.

Both boards reproduced the same ordering: internal staging of eight frames followed by burst-32 GDMA and CPU tail was 17.9% faster than CPU per-frame copies; per-frame GDMA without bursts was slower. All 72 path rows passed data/CRC/guard/callback checks. The result supports a bounded prototype in the receive spool with drop, integrity, memory-reserve and cadence checks; it is still a synthetic copy result and does not establish a radio or live-IQ improvement.

## S3 USB Serial/JTAG driver-ring physical pair — 2026-12-05

An isolated radio-off ESP-IDF 5.5.5 benchmark measured the IDF USB Serial/JTAG driver ring on both S3s. S3-A/COM16 passed a 1,024,000-byte deterministic payload at 254,986.835 B/s over 4.015894 s; S3-B/COM27 passed the identical payload at 254,972.651 B/s over 4.016117 s. The same 250-frame wire block and payload hashes matched. Producer time was 3.888 s and final driver drain 128.107 ms on both boards. The full paired receipts and raw data are in the [attempt ledger](../evidence/physical/auxiliary/s3-usb-driver-bench-20261205/attempt-dispositions.md) and [paired report](../evidence/physical/auxiliary/s3-usb-driver-bench-20261205/pair-comparison02/comparison.md).

This is a finite deterministic USB transfer, not RF or continuous IQ. Its payload rate is roughly half the 500 kB/s raw signed-I/Q rate needed by the nominal 250 kcomplex-pair/s profile. The prior spool FIFO export was about 251 kB/s apparent; because frame accounting and host timer boundaries differ, the similar values do not demonstrate a driver-ring speedup. Both candidates restored app-only to the IQTEL2 baseline and passed final radio-off preflight. The host validated the 56-byte completion receipt but its raw bytes were not retained.

**Next:** prototype the replicated eight-frame staged GDMA copy inside the real receive spool and use a matched CPU-copy control to check capture integrity, loss, memory reserve, cadence and end-to-end export. Keep live-stream margin as a separate gate from finite transfer goodput.

## Callback-free raw-poll GDMA under interrupt masking — 2026-12-05

The standalone [radio-off specimen](../specimens/s3-spool-gdma-poll/README.md) exercised repeated AHB-GDMA memory-to-memory transfers through raw completion-status polling, with no GDMA callback or interrupt service installed. The deterministic spool-shaped workload moved 1,156,004 bytes from internal SRAM staging into quad PSRAM using eight-frame staging, 32-byte bursts, 137 transfers, and a CPU tail. S3-A/COM16 and S3-B/COM27 each completed 12 counterbalanced CPU/GDMA pairs and all 24 path rows.

End-to-end median goodput, including both cache-sync calls, was 13,645,317 / 13,644,593 B/s for GDMA and 7,804,984 / 7,804,984 B/s for CPU on S3-A / S3-B (1.7483× / 1.7482×). Copy-only medians were 13,989,896 / 13,989,202 B/s for GDMA and 7,804,940 B/s for CPU. The longest masked interval was 0.743 ms for an individual GDMA transfer, compared with 148.119 ms for the CPU control's full copy path. Each GDMA trial reported 137 RX/TX DONE and EOF events, zero error counters, CPU ownership restored for every descriptor, idle channels, valid bytes/CRC/guards, and no terminal RX descriptor-empty events.

S3-A `physical-attempt01` remains a host-runner FAIL with `campaign=NOT-RUN`: after candidate install, the monitor attached too late for startup SAFEINFO, and `INFO?` repeated only the ready record. The host withheld `RUN`; baseline restore and final radio-off preflight passed. Firmware now repeats SAFEINFO with ready on `INFO?`; S3-A attempt02 and S3-B attempt01 then passed candidate install, campaign, analysis, restore, and final preflight. No Wi-Fi/PHY or RF path ran.

The [paired comparison](../evidence/physical/auxiliary/s3-gdma-raw-poll-20261205/pair-comparison03/comparison.md) SHA-256 is `F3138BA3D9520B99A8D4C142C1D308ACA6A678853C91E97064303A8A507CEA15`; its [machine JSON](../evidence/physical/auxiliary/s3-gdma-raw-poll-20261205/pair-comparison03/comparison.json) SHA-256 is `E3FE3ED3B2152F25D843838D95BA877F449BC03A2FE638CAEEE410D34ACB6794`. The [attempt ledger](../evidence/physical/auxiliary/s3-gdma-raw-poll-20261205/attempt-dispositions.md) retains the failed pre-RUN attempt and both passing runs. The 195,200-byte as-flashed app SHA-256 is `C1196940EBF47175559D2BB07C02C8502DDFF0B5D7B860115FC7379DD9D529A9`. After adding this result to the specimen README, a pinned rebuild remained bit-identical and refreshed the source-bound build receipt (SHA-256 `678DBBEE1B1D9089CA0AC46E2F71C87540F9BC6E9BF1931E9B050301AC3502B9`).

This establishes callback-free polling for the tested synthetic M2M geometry only. It does not establish an improvement to captured-IQ spooling or receiver timing. **Next:** qualify a raw-LL-only masked transfer path before attempting receiver integration; the call-context audit below supersedes the initial integration suggestion.

## Receiver-spool GDMA call-context audit — 2026-12-05

Review of the pinned 250k/2s source found that `ring_capture_run()` masks core-0 interrupts from the ring start through cleanup. In dual IQ mode, the custom core-1 entry consumes units at interrupt level 15 and `c1_iq_unit()` can flush complete IQS frames into `iqs_spool_append()`. The existing CPU spool therefore performs its PSRAM append on the core-1 worker, not in an ordinary task. `gdma_link_mount_buffers()` and `gdma_start()` are flash-resident; `gdma_start()` also enters a driver critical section. The standard asynchronous-copy completion ISR cannot run while core 0 is masked, and core 1 is not an RTOS context that may call the driver.

The standalone raw-poll specimen's physical pass is narrower than initially proposed: it calls the GDMA driver start wrapper from a normal task with interrupts masked, and proves transfer status polling and data integrity for that synthetic workload. It does not qualify driver calls from the receiver's core-1 worker or establish that a blocking transfer fits the approximately 12,288-pair bank-switch cadence.

The viable experiment path is a bounded internal-DRAM staging queue written by core 1 and serviced asynchronously by core 0, with channels, trigger selection, cache synchronization and descriptor storage prepared before capture. Inside the ring loop, the candidate should use only prequalified low-level MMIO to re-arm descriptors, start and poll transfers; no ISR completion, wait, allocator, or cache sync belongs in the masked interval. Queue overflow, DMA timeout/error, descriptor ownership failure, radio-ring lateness, abandoned work, or capture integrity failure must invalidate the spool. The raw-LL prequalification gate has now passed on both boards for a synthetic normal-task path; it does not prove safe operation from the receiver's core-1 worker or preserve radio timing, so integration must remain a separate fail-closed specimen.

Timing is tighter than the standalone transfer's 0.743 ms maximum might suggest: at 16 Msps and 240 MHz the 12,288-pair threshold is 0.768 ms, the 16,384-pair ring wraps in 1.024 ms, and the configured 2,000-pair late allowance is 125 µs. Eight 1,052-byte IQS1 frames form an 8,416-byte batch aligned to 32-byte bursts and arrive nominally every 16.384 ms. A later receiver prototype must launch nonblocking transfers only inside a measured ring-slack gate, preserve a separate immutable source slot until TX EOF, and handle the final partial batch after RF stop. Allocate the PSRAM spool base on a 32-byte boundary before keeping the 32-byte guard offset; the current ordinary heap allocation does not itself guarantee that alignment. Perform any cache synchronization in task context before capture or after radio stop because the IDF cache-sync path takes a task-context mutex.

No receiver firmware was changed or flashed for this audit. It is a source-context finding. The subsequent radio-off raw-LL specimen removes the low-level synthetic transfer gate, but is not a receiver result.

## Paired raw-LL descriptor-rearm physical result — 2026-12-05

The isolated [v0.1.0](../specimens/s3-spool-gdma-rawll/README.md) and [v0.1.1](../specimens/s3-spool-gdma-rawll-0.1.1/README.md) specimens passed on S3-A/COM16 and S3-B/COM27. Each completed 12 counterbalanced CPU/GDMA trials across a deterministic 1,156,004-byte workload, with 137 manual raw-LL descriptor-rearm transfers per GDMA trial. Each transfer reported RX/TX DONE and EOF, zero DMA errors, restored CPU descriptor ownership, idle channels, terminal EOF addresses, exact data/CRC and intact guards. All four app-only baseline restores and final radio-off preflights passed; no radio initialization or RF command occurred.

Both boards reproduced median end-to-end goodput of 7,804,984 B/s for CPU per-frame copies and 13,935,986 B/s for raw-LL burst-32 GDMA including cache synchronization (1.785524×). Copy-only GDMA medians were 14,295,523.5 B/s on S3-A and 14,295,519 B/s on S3-B. The median longest masked transfer per trial was 135,555 / 135,552 cycles (about 0.565 ms at 240 MHz). Version 0.1.0 had three non-fatal CPU0 IDLE0 watchdog events in each transcript; v0.1.1 yields one tick between rows and the explicitly warning-aware analysis found zero events on either board without changing per-path medians. The [paired comparison](../evidence/physical/auxiliary/s3-gdma-rawll-v011-20261205/pair-comparison01/comparison.md) and JSON preserve receipt and transcript hashes.

**Next:** create a separate receiver-spool prototype. Copy each complete IQS frame from core 1 into a preallocated internal-DRAM queue and immediately return to DSP; let core 0 drain that queue only when current raw-ring slack safely exceeds measured service cost. Use a distinct aligned source slot that stays immutable until TX EOF, and a 32-byte-aligned PSRAM destination. Prepare channels/descriptors before RX and cache-sync outside the masked capture interval. Keep a CPU-copy control with identical acquisition settings and stop after a single bounded finite capture. Any queue overflow, missed service window, late ring switch, timeout, error status, descriptor-ownership mismatch, CRC/guard failure or unaccounted DSP work must invalidate the capture and force radio stop. Export only after RX is stopped, then restore the radio-off baseline.

## Finite receiver IQ spool with raw-LL GDMA to quad PSRAM — two-board repeat result — 2026-12-05

The independently buildable [GDMA spool specimen](../specimens/s3-spool-gdma-rx/README.md) uses the pinned ESP-SDR base `3ab3b65bb62f2d9427ee33c2c3b627427e729294`, ESP-DSP `a53a0756833c045311ea1d79a2badf495cdfde4c`, and ESP-IDF 5.5.5 commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`. Candidate 0.1.3 is 682,800 bytes with SHA-256 `EA8865F2D0E3A99F45BBC72513EB3674803F5E66B5AFE2F195F524367EC68CED`; it uses one 8,448-byte internal staging slot and three bounded GDMA descriptors per 8,416-byte batch. The status-line buffer correction fixed the 0.1.2 completion framing failure.

S3-A/COM16 attempts04/05 and S3-B/COM27 attempts01/02 each passed a CPU reference followed by a two-second, 250,000-configured-pair/s source-off GDMA capture, deferred export, discard, app-only baseline restore and final radio-off preflight. All four GDMA captures recorded 977 IQS1 frames, 122 live batches, queue HWM 1, zero DMA failures, zero reported drops/overflows, and guard flags 7. Their capture counts spanned 500,082–500,086 pairs. Within-board repeat deltas were +2 pairs/+9 µs on S3-A and −3 pairs/−10 µs on S3-B; these two observations do not qualify statistical reliability or physical sample-clock accuracy.

The four raw-IQS payload exports measured 250,982–251,905 B/s with the 2 Mbit/s USB Serial/JTAG host session. Timer bounds cover the `SPOOL EXPORT` command and IQS body read. The configured signed-8-bit stream requires 500,000 B/s of raw payload at 250,000 complex pairs/s, so the tested export path delivered about half that nominal requirement and took about 2.04 seconds to return a two-second capture after RX stopped. This suggests the current path cannot provide the full nominal rate continuously, but no live 250k/8-bit stream was tested. The separate driver-ring benchmark measured about 255 kB/s using different timing boundaries; it is not a continuous-IQ result.

The [first paired comparison](../evidence/physical/auxiliary/s3-spool-gdma-rx-20261205/paired-comparison01/comparison.md), [repeat paired comparison](../evidence/physical/auxiliary/s3-spool-gdma-rx-20261205/paired-comparison02/comparison.md), and [four-attempt repeatability report](../evidence/physical/auxiliary/s3-spool-gdma-rx-20261205/repeatability-comparison01/comparison.md) revalidate the physical, capture, analysis and restoration receipt hashes. No external source or TX command was used.

**Next:** return to the pinned ESP-SDR continuous IQS path documented in [the ownership investigation](S3-CONTINUOUS-IQ-OWNERSHIP.md). Select a bounded sample representation/rate that fits the measured host path, and keep ring handovers, firmware frame admission, USB acceptance and host decode as separate counters. Preserve the finite spool as a separate storage mode; signal-specific response, calibrated RF levels and continuous-stream qualification remain open.
