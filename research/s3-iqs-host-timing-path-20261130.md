# ESP-SDR S3 IQS host-timing path audit — 2026-11-30

## Scope and disposition

This is a source-code audit of ESPARGOS/esp-sdr commit
`3ab3b65bb62f2d9427ee33c2c3b627427e729294` and the local receive-only
adaptation. It used the pinned upstream `ring_capture.c` and `ring_io.h`, plus
the COM16/COM27 capture runner and receipts. No firmware or hardware was
changed for this audit. The source interpretation is not a new physical
measurement.

The main finding is that a host frame-completion timestamp cannot assign RF
sample time to an IQS frame. The S3's IQS `sample_index` provides a contiguous
sample axis; host arrival timing includes buffering and scheduling after
acquisition and is visibly bursty on both boards.

## What each time field represents

- The IQS1 header carries sequence, `sample_index`, count, configuration,
  flags, and CRC, but no device timestamp for frame production, queueing, USB
  acceptance, or host receipt (`ring_capture.c`, header construction around
  lines 639–659 and 898–916).
- In 8-bit mode, each standard frame has 512 complex pairs in a 1,024-byte
  payload, with a 24-byte header and 4-byte CRC. At 125 kpair/s, these samples
  span 4.096 ms. This is the indexed sample extent, not the time between frame
  emissions or host reads (`ring_capture.c`, lines 684–687).
- The pilot runner's `host_complete_ns` is `perf_counter_ns()` after Python has
  read the complete frame including CRC and before CRC checking and file
  output. It records host-side delivery completion through pyserial, Windows,
  USB, device buffering, and reader scheduling—not a device sample timestamp
  or USB-write timestamp (`cross_family_iqs_tx_pilot.py`, lines 410 and 477).
- `config_line_ns` is taken after the host reads the IQS configuration line.
  It is another host reference, not an RF-acquisition start time. Serial reads
  use a 5 ms timeout.
- `IQSEND elapsed_us` brackets active ring writing. It excludes completion of
  queued USB data and the final queue drain (`ring_capture.c`, lines
  1709–1712, 1990–1993, and 2032–2034).

The COM16 V3 source-on capture and the independent COM27 source-off replication
each delivered 1,099 contiguous frames. Respectively, 818/1,098 and 815/1,098
adjacent host-completion gaps were shorter than the nominal 4.096 ms frame
extent. Those overlapping host-time intervals are not overlapping RF samples:
the continuous sample-index sequences demonstrate that the timing artifact is
in delivery, while the independent COM27 source-off run shows it also occurs
without an ESP8266 source. Neither run locates its exact buffering stage.

## Queue and peripheral service

The upstream software TX queue is 16,384 bytes. A standard 1,052-byte frame
fits 15 times, leaving 604 bytes; because enqueue/drop is whole-frame, the
maximum no-service cushion is 15 × 4.096 ms = 61.44 ms at 125 kpair/s. A frame
that cannot be enqueued is dropped (`ring_capture.c`, lines 262–280 and
873–880).

Core 0's `txq_pump` attempts at most one write of up to 64 bytes per invocation.
It advances the queue tail only when `ring_write` accepts those bytes
(`ring_capture.c`, lines 284–293). For native USB Serial/JTAG, `ring_write`
checks FIFO writability, writes to the peripheral FIFO and flushes
(`ring_io.h`, lines 32–49). This is not Windows receipt: queue-tail progress
only proves acceptance by the peripheral FIFO. The 8 KiB ESP-IDF serial
buffers configured by the local adaptation are uninstalled before the IQS path
starts, so they are not the active IQS queue (`receiver.c`, lines 521–536 and
the safe-RX adaptation patch).

`IQSEND` frame and drop counts refer to enqueue outcomes, not the number of
frames completed by the host reader. Therefore neither those counters nor a
single host completion timestamp separates producer timing, firmware pump
service, peripheral backpressure, Windows USB/COM buffering, and Python reader
scheduling.

## Throughput interpretation

On COM16 and COM27, 8-bit complex IQS at 125 kpair/s was gap-free at about
244 kB/s of payload. 8-bit/250 kpair/s and 16-bit/125 kpair/s both require
about 500 kB/s and showed sample-index/frame drops. This is consistent with a
byte-throughput constraint near the observed host delivery rate. Existing
evidence does not identify whether firmware service cadence, FIFO backpressure,
USB servicing, Windows buffering, or Python scheduling is the limiting stage.
The baud-rate sweep did not raise the observed native USB Serial/JTAG ceiling.

## Lowest-risk instrumentation follow-up

For a receive-only firmware experiment, collect compact telemetry and emit it
only after capture, so debug traffic does not perturb streaming:

1. On each frame enqueue: device timestamp, sequence, queue occupancy, and
   high-water mark.
2. In the USB pump: invocation count/interval histogram, FIFO-not-writable
   count, accepted bytes, and queue high-water mark or oldest-frame age.
3. On the host: timestamp and returned byte count for each read, plus
   `in_waiting` before and after the read.

Regular enqueue and FIFO-acceptance timing paired with bursty host reads would
place the burstiness downstream of firmware queue service. Queue growth or
sparse pump calls would implicate firmware-side service. Frequent pump attempts
with a non-writable FIFO would indicate peripheral-path backpressure; separate
USB endpoint versus Windows COM diagnosis would still require Windows-side USB
tracing. Keep this as receive-only work; it does not alter the V3 source-pilot
disposition or authorize another source event.

## Sources and retained evidence

- [Pinned ESP-SDR source review](esp32s3-sdr-prior-art-20261130.md) and
  [physical S3 journal](esp32s3-sdr-rabbit-holes-20261130.md).
- [Pilot runner](../specimens/s3-rabbit-hole/tools/cross_family_iqs_tx_pilot.py).
- [COM27 source-off timing reproduction](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/com27-iqs-timestamp-replication/COM27-TIMING-NOTE.md).
- [V3 final timing audit](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/runs/authorized-pilot-v3-20261130T061238Z/paired-analysis-v3-timing-audit-final.json).

