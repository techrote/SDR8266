# S3 spool follow-up research — 2026-11-30

**Status:** offline code/evidence review only. No hardware, firmware or RF state changed for this review. S3-A and S3-B remain on the qualified IQTEL2 baseline and radio-off.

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
