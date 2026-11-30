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

## Next R&D step — spool-shaped PSRAM copy crossover

The spool results verify data integrity but do not time PSRAM append copies.
First run a radio-disabled three-path comparison on the same quad-PSRAM
configuration: per-frame CPU `memcpy` into PSRAM; per-frame AHB GDMA
`esp_async_memcpy` with bursts disabled; and CPU staging of eight complete
1,052-byte frames followed by one 8,416-byte AHB GDMA copy with 32-byte bursts.
The final spool shape is 1,098 full 1,052-byte frames plus one 908-byte frame,
1,156,004 bytes total. Two full frames plus the final frame make a 3,012-byte
CPU-copied tail for the batched path.

Frame size matters: 1,052 modulo 32 is 28, so consecutive frame starts rotate
through 32-byte alignment; an individual frame cannot use 32-byte data bursts.
Eight frames total 8,416 bytes, divisible by 32. Use internal source and staging
buffers, a 32-byte-aligned PSRAM destination with guards, deterministic input,
full destination CRC/content verification, twelve trials with rotated path
order, and no console output inside measured sections. Report end-to-end time,
throughput, per-copy latency distributions, DMA submission separately from
completion, staging cost, heap cost and all errors. Fail closed on unexpected
memory mode/size, placement, alignment, allocation or integrity state.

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
