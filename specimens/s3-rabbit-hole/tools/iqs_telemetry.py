"""Wire format for the opt-in, post-capture ESP32-S3 IQS telemetry block."""
from __future__ import annotations

from dataclasses import dataclass
import struct
import zlib

HEADER = struct.Struct("<6sBBHHIIIIIIIHHIIIIIIHH16I")
RECORD = struct.Struct("<IIHBB")
MAGIC = b"IQTEL2"
VERSION = 2
HEADER_BYTES = 136
RECORD_BYTES = 12
QUEUE_CAPACITY_BYTES = 16_384
MAX_RECORDS = 1_200
FLAG_CAPTURE_OK = 1 << 0
FLAG_OVERFLOW = 1 << 1
FLAG_DRAIN_INCOMPLETE = 1 << 2
FLAG_CAPTURE_ERROR = 1 << 3
KNOWN_FLAGS = FLAG_CAPTURE_OK | FLAG_OVERFLOW | FLAG_DRAIN_INCOMPLETE | FLAG_CAPTURE_ERROR

assert HEADER.size == HEADER_BYTES
assert RECORD.size == RECORD_BYTES


@dataclass(frozen=True)
class TelemetryBlock:
    header: dict
    events: tuple[dict, ...]
    raw: bytes

    @property
    def complete(self) -> bool:
        flags = self.header["flags"]
        return bool(flags & FLAG_CAPTURE_OK) and not flags & (
            FLAG_OVERFLOW | FLAG_DRAIN_INCOMPLETE | FLAG_CAPTURE_ERROR
        )


def parse_block(raw: bytes, *, queue_capacity_bytes: int = QUEUE_CAPACITY_BYTES) -> TelemetryBlock:
    """Validate an IQTEL2 block and reconstruct frame sequences."""
    if queue_capacity_bytes not in (16_384, 32_768):
        raise ValueError("unsupported TX queue capacity")
    if len(raw) < HEADER_BYTES:
        raise ValueError(f"short IQTEL2 header: {len(raw)}/{HEADER_BYTES} bytes")
    values = HEADER.unpack_from(raw)
    (
        magic,
        version,
        header_bytes,
        record_bytes,
        flags,
        record_count,
        payload_bytes,
        payload_crc32,
        capture_elapsed_us,
        total_elapsed_us,
        frames_enqueued,
        frames_dropped,
        queue_high_water_bytes,
        reserved0,
        pump_nonempty_calls,
        accepted_write_calls,
        accepted_bytes,
        zero_write_attempts,
        max_consecutive_zero_writes,
        fifo_not_writable,
        queue_remaining_bytes,
        reserved1,
        *histograms,
    ) = values
    if magic != MAGIC or version != VERSION or header_bytes != HEADER_BYTES or record_bytes != RECORD_BYTES:
        raise ValueError("unsupported IQTEL2 header identity or version")
    if flags & ~KNOWN_FLAGS:
        raise ValueError(f"unknown IQTEL2 flags: 0x{flags:04X}")
    if reserved0 or reserved1:
        raise ValueError("IQTEL2 reserved header fields must be zero")
    if record_count > MAX_RECORDS or payload_bytes != record_count * RECORD_BYTES:
        raise ValueError("IQTEL2 record count/payload length mismatch")
    if len(raw) != HEADER_BYTES + payload_bytes:
        raise ValueError(f"IQTEL2 block length mismatch: {len(raw)} bytes")
    if bool(flags & FLAG_DRAIN_INCOMPLETE) != bool(queue_remaining_bytes):
        raise ValueError("IQTEL2 drain flag disagrees with queued-byte count")
    if bool(flags & FLAG_CAPTURE_OK) == bool(flags & FLAG_CAPTURE_ERROR):
        raise ValueError("IQTEL2 capture flags must identify exactly one capture disposition")
    if queue_high_water_bytes > queue_capacity_bytes or queue_remaining_bytes > queue_capacity_bytes:
        raise ValueError("IQTEL2 queue statistic exceeds the fixed TX queue capacity")
    if accepted_bytes > accepted_write_calls * 64:
        raise ValueError("IQTEL2 accepted-byte count exceeds the 64-byte pump bound")
    if zero_write_attempts + accepted_write_calls != pump_nonempty_calls:
        raise ValueError("IQTEL2 pump outcome counters do not reconcile")
    if fifo_not_writable > zero_write_attempts or max_consecutive_zero_writes > zero_write_attempts:
        raise ValueError("IQTEL2 zero-write counters do not reconcile")
    pump_histogram = histograms[:8]
    accepted_histogram = histograms[8:]
    if sum(pump_histogram) != max(0, pump_nonempty_calls - 1):
        raise ValueError("IQTEL2 pump interval histogram count does not reconcile")
    if sum(accepted_histogram) != max(0, accepted_write_calls - 1):
        raise ValueError("IQTEL2 accepted-write interval histogram count does not reconcile")

    payload = raw[HEADER_BYTES:]
    actual_crc = zlib.crc32(payload) & 0xFFFFFFFF
    if actual_crc != payload_crc32:
        raise ValueError(f"IQTEL2 payload CRC mismatch: {actual_crc:08X} != {payload_crc32:08X}")
    events = []
    previous_time = previous_index = None
    derived_sequence = 0
    enqueued_events = dropped_events = 0
    for ordinal in range(record_count):
        timestamp_us, sample_index, queue_after, enqueued, reserved = RECORD.unpack_from(
            payload, ordinal * RECORD_BYTES
        )
        if reserved or enqueued not in (0, 1) or queue_after > queue_capacity_bytes:
            raise ValueError(f"invalid IQTEL2 event {ordinal}")
        if timestamp_us > total_elapsed_us:
            raise ValueError(f"IQTEL2 event {ordinal} occurs after reported run end")
        if previous_time is not None and timestamp_us < previous_time:
            raise ValueError(f"IQTEL2 event timestamps move backward at event {ordinal}")
        if previous_index is not None and sample_index <= previous_index:
            raise ValueError(f"IQTEL2 sample indices do not advance at event {ordinal}")
        previous_time, previous_index = timestamp_us, sample_index
        enqueued_events += enqueued
        dropped_events += 1 - enqueued
        events.append(
            {
                "ordinal": ordinal,
                "enqueue_us_from_start": timestamp_us,
                "sample_index": sample_index,
                "frame_sequence": derived_sequence,
                "queue_bytes_after": queue_after,
                "enqueued": bool(enqueued),
            }
        )
        derived_sequence += enqueued

    overflow = bool(flags & FLAG_OVERFLOW)
    if not overflow and (enqueued_events != frames_enqueued or dropped_events != frames_dropped):
        raise ValueError("IQTEL2 event outcomes do not reconcile with frame totals")
    header = {
        "magic": magic.decode("ascii"),
        "version": version,
        "header_bytes": header_bytes,
        "record_bytes": record_bytes,
        "flags": flags,
        "complete": flags == FLAG_CAPTURE_OK,
        "record_count": record_count,
        "payload_bytes": payload_bytes,
        "payload_crc32": f"{payload_crc32:08X}",
        "capture_elapsed_us": capture_elapsed_us,
        "total_elapsed_us": total_elapsed_us,
        "frames_enqueued": frames_enqueued,
        "frames_dropped": frames_dropped,
        "queue_high_water_bytes": queue_high_water_bytes,
        "queue_capacity_bytes": queue_capacity_bytes,
        "pump_nonempty_calls": pump_nonempty_calls,
        "accepted_write_calls": accepted_write_calls,
        "accepted_bytes": accepted_bytes,
        "zero_write_attempts": zero_write_attempts,
        "max_consecutive_zero_writes": max_consecutive_zero_writes,
        "fifo_not_writable": fifo_not_writable,
        "queue_remaining_bytes": queue_remaining_bytes,
        "queue_capacity_bytes": queue_capacity_bytes,
        "pump_interval_histogram_cycles": list(pump_histogram),
        "accepted_interval_histogram_cycles": list(accepted_histogram),
        "interval_histogram_bins": "<=1000, <=2000, <=4000, <=8000, <=16000, <=32000, <=64000, >64000 cycles",
    }
    return TelemetryBlock(header=header, events=tuple(events), raw=raw)
