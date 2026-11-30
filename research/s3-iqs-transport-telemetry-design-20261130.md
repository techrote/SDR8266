# ESP32-S3 IQS transport telemetry design — 2026-11-30

## Disposition

This is a source-based design for a receive-only follow-up on the S3 specimens.
It is not firmware, a physical measurement, or a claim that any one USB/host
stage is the present bottleneck. It builds on the [host-timing-path audit](s3-iqs-host-timing-path-20261130.md)
of ESPARGOS/esp-sdr commit
[`3ab3b65bb62f2d9427ee33c2c3b627427e729294`](esp32s3-sdr-prior-art-20261130.md).

## Source seams

- **IQS producer:** [`iqs_put()` and `iqs_flush()` in `ring_capture.c`](https://github.com/ESPARGOS/esp-sdr/blob/3ab3b65bb62f2d9427ee33c2c3b627427e729294/main/common/ring_capture.c#L857-L915)
  (around lines 884–915 and 857–882). A full 1,024-byte payload
  becomes a 24-byte header, payload and 4-byte CRC. A successful `txq_push()`
  increments the frame count; a full queue increments the drop count. The
  header's sample index describes sample order, not enqueue time.
- **Software output queue:** [`txq_push()` and `txq_pump()` in `ring_capture.c`](https://github.com/ESPARGOS/esp-sdr/blob/3ab3b65bb62f2d9427ee33c2c3b627427e729294/main/common/ring_capture.c#L249-L276)
  (around lines 257–276). The S3 queue is 16 KiB. The pump tries at most 64
  bytes and advances its tail only for bytes accepted by `ring_write()`.
- **USB FIFO acceptance:** [`ring_write()` in `ring_io.h`](https://github.com/ESPARGOS/esp-sdr/blob/3ab3b65bb62f2d9427ee33c2c3b627427e729294/main/common/ring_io.h#L31-L45).
  On the native USB Serial/JTAG path it checks FIFO writability,
  writes the accepted bytes, flushes, and returns the write count. A positive
  return is peripheral FIFO acceptance, not host receipt. The UART alternative
  must be recorded separately and must not be pooled with USB results.
- **Pump scheduling and finish:** [`ring_capture_run()`](https://github.com/ESPARGOS/esp-sdr/blob/3ab3b65bb62f2d9427ee33c2c3b627427e729294/main/common/ring_capture.c#L1656-L1754)
  calls the pump during
  bank polling, while finishing IQS work, and during the bounded 500 ms drain
  (around lines 1736–1750 and 1918–1962). The receive command invokes
  [`ring_capture_run()` and reports `IQSEND` only after it returns](https://github.com/ESPARGOS/esp-sdr/blob/3ab3b65bb62f2d9427ee33c2c3b627427e729294/main/targets/esp32s3/receiver.c#L427-L439).
- The source already measures cycle cost around one core-0 pump call in the
  dual-core path. The [ESP-IDF 5.5 timer API](https://docs.espressif.com/projects/esp-idf/en/release-v5.5/esp32/api-reference/system/esp_timer.html#obtaining-current-time)
  describes `esp_timer_get_time()` as a fast, lock-free microsecond timebase
  usable in tasks and ISR routines. These are source/API facts; telemetry
  overhead and safety in this exact capture configuration still require a
  diagnostic build and mock/native validation.

## Proposed receive-only instrumentation

Build a separate, explicitly selected diagnostic firmware profile. Leave the
existing receiver and pilot protocol unchanged when telemetry is disabled.
Allocate the bounded event buffer before enabling the receiver; fail the run
before acquisition if allocation or capacity checks fail. Use this exact
packed record layout for the fixed 4.5 s, 125 kpair/s, 8-bit-IQS diagnostic
profile:

| Field | Type | Bytes | Meaning |
|---|---:|---:|---|
| `enqueue_us_from_start` | `uint32_t` | 4 | `esp_timer_get_time() - run_start_us`; telemetry profile rejects runs over 30 s, so this cannot wrap. |
| `sample_index` | `uint32_t` | 4 | First output sample index for this flush attempt; reject values above `UINT32_MAX`. A 4.5 s capture at 125 kpair/s spans about 562,500 output pairs. |
| `frame_seq` | `uint32_t` | 4 | Full current IQS frame sequence value at the attempt. |
| `queue_bytes_after` | `uint16_t` | 2 | Queue occupancy after push attempt; 16 KiB maximum fits. |
| `push_status` | `uint8_t` | 1 | `1` for enqueued, `0` for queue rejection. |
| `reserved` | `uint8_t` | 1 | Must be zero for version 1. |

The record's zero-based array position is its attempt ordinal, so it is not
duplicated in each record. The six fields total exactly 16 bytes. A 1,536
record buffer therefore uses 24,576 bytes (24 KiB), enough for the roughly
1,100 complete 512-pair frames expected in this 4.5 s profile plus margin.
Enforce the fixed duration, 8-bit setting and field bounds before capture;
record-buffer overflow invalidates the run.

1. **Producer records:** immediately after each `txq_push()` attempt in
   `iqs_flush()`, append the defined record above. This costs one timestamp
   and one small fixed-size record per nominal 4.096 ms frame at 125 kpair/s.
   The sample index remains the RF-derived sample axis; the timestamp
   measures firmware enqueue.
2. **Pump summary:** in `txq_pump()`, always count calls with a non-empty queue,
   accepted bytes, zero-write attempts, maximum consecutive zero-write count,
   and maximum queue depth. In a
   USB-specific build, a zero return on a non-empty write identifies a failed
   FIFO-writable check; confirm that with a dedicated `fifo_not_writable`
   counter in `ring_write()` so it is not confused with a UART result. Keep a
   small logarithmic histogram of core-0 cycles between pump attempts and
   accepted writes, using the already-present `esp_cpu_get_cycle_count()`
   style. Do not retain every 64-byte service event. Include the existing
   `tx_max_cycles` and capture/drop/abandon totals.
3. **Host read trace:** for each pyserial `read()` return, log host monotonic
   start/end, requested and returned byte counts, and `in_waiting` before and
   after. Keep each IQS frame's sequence, sample index, CRC status and existing
   `host_complete_ns`. This separates read batching from indexed sample
   continuity. `in_waiting` is the host serial driver's buffer, not the USB
   device FIFO.

Use the shared `esp_timer_get_time()` timebase for the sparse producer records;
use per-core cycle deltas for pump histograms. Do not subtract core-0 and
core-1 `CCOUNT` values as though they shared an epoch. Producer and host traces
can be compared by frame order and relative timing after aligning the first
frame; without clock synchronization they do not yield absolute end-to-end
latency. A future physical trial requires a built and hash-receipted diagnostic
image, native/mock validation of the 16-byte record framing, CRC and bounds,
and a telemetry-off/on check showing no added IQS drops. Then run the fixed
4.5 s receive-only profile on one assigned S3. This experiment needs no custom
RF transmission.

## Emission and host acceptance

Never print logs or call ordinary logging macros during IQS streaming. Keep
the diagnostic profile's normal IQS frames and standard `IQSEND` field layout
unchanged. After `ring_capture_run()` has returned and the existing bounded
drain has been attempted, emit one versioned `IQTEL1` record block after the
`IQSEND` terminal report. Give the block an explicit byte length and CRC, and
teach only the diagnostic-profile host reader to consume and hash it before
releasing the port to its command loop. The host must check that all expected
IQS frames and CRCs arrived before accepting telemetry. If the 500 ms drain
expires with software-queue bytes remaining, mark the run incomplete and do
not emit a record block; a missing telemetry marker is a host-side failure,
not a successful empty trace. FIFO acceptance and host completion remain
distinct events even when their byte order is preserved.

Include firmware image hash, transport, requested/actual duration, producer
record count/overflow, enqueue/drop counts, queue high-water, pump counters,
FIFO-not-writable count, histogram, remaining queue bytes at drain completion,
and payload hash. The counters are emitted once after streaming and must not
appear in the live binary path.

## Reading the result

| Observation | Supported inference |
|---|---|
| Irregular producer enqueue intervals before queue growth | IQS production or DSP scheduling is irregular; sample-index continuity alone does not provide wall-clock cadence. |
| Producer intervals stay regular, queue occupancy rises, and pump intervals stretch | Core-0 service scheduling is a candidate bottleneck; compare with the ring polling phase and pump-cycle histogram. |
| Queue grows with many USB FIFO-not-writable attempts | Peripheral USB Serial/JTAG backpressure is directly observed at the driver's FIFO readiness check. It does not identify why the host/device endpoint is not ready. |
| Queue stays shallow and FIFO accepts bytes regularly, but host `read()` completions batch | Burstiness occurs after peripheral FIFO acceptance—in USB delivery, Windows buffering, or Python scheduling. These receipts alone cannot separate those downstream layers. |
| Sample-index gaps, IQS drop flags/counts, host sequence/CRC loss, or telemetry-buffer overflow | Classify the evidence using target drop/abandon counts, IQS flags and host receipts. Any such condition makes the run incomplete; a sample-index gap alone does not distinguish acquisition/processing loss from transport loss. |

No result from this experiment would establish RF sample-clock accuracy,
calibrated frequency, sensitivity, or absolute capture-to-host latency. The
current COM16/COM27 source-off receipts remain physical observations; this
telemetry design has not been executed.
