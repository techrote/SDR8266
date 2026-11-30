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
The first radio-disabled three-path comparison was implemented on S3-B withthe same quad-PSRAM configuration: per-frame CPU `memcpy` into PSRAM;
per-frame AHB GDMA `esp_async_memcpy` with bursts disabled; and CPU staging ofeight complete 1,052-byte frames followed by one 8,416-byte AHB GDMA copy with
32-byte bursts. The final spool shape is 1,098 full 1,052-byte frames plus one
908-byte frame, 1,156,004 bytes total. Two full frames plus the final frame
make a 3,012-byte CPU-copied tail for the batched path.

Frame size matters: 1,052 modulo 32 is 28, so consecutive frame starts rotatethrough 32-byte alignment; an individual frame cannot use 32-byte data bursts.
Eight frames total 8,416 bytes, divisible by 32. The test uses internal sourceand staging buffers, a 32-byte-aligned PSRAM destination with guards,
deterministic input, full destination CRC/content verification and rotated
trial order. Console output is outside measured sections. Each async DMA request
is awaited, so these are serialized end-to-end timings, not queued or overlapped
DMA throughput.

### Initial physical outcome — 2026-11-30

The first complete trial passed content, CRC and guard checks on all threepaths. Its single observation measured 7.802 MB/s for CPU frame copies,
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
adds the transfer index, destination offset and callback counters. Attempts 01and 02 are preserved parser failures with zero benchmark trials. All four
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

The most informative next specimen is a bounded copy of the pinned async-GDMA
driver with event accounting: count RX normal/abnormal EOF, RX descriptor
error, TX EOF/descriptor error, `gdma_start` results, and the async-copy FSM
transition around each submitted request. The public helper registers RX EOF
only, ignores the raw event flags and discards `gdma_start` results, so another
host-only counter cannot identify the failure state. Keep the workload
radio-off and compare the instrumented run against the exact v0.7 result.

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
