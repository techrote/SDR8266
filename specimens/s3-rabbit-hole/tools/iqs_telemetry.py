"""Wire format for the opt-in, post-capture ESP32-S3 IQS telemetry block."""
from __future__ import annotations

from dataclasses import dataclass
import struct
import zlib

HEADER_V2 = struct.Struct("<6sBBHHIIIIIIIHHIIIIIIHH16I")
HEADER_V3 = struct.Struct("<6sBBHHIIIIIIIHHIIIIIIHH16I20I")
HEADER_V4 = struct.Struct("<6sBBHHIIIIIIIHHIIIIIIHH16I20IQQI")
# Backward-compatible alias for existing V2 fixtures and consumers.
HEADER = HEADER_V2
RECORD = struct.Struct("<IIHBB")
MAGIC = b"IQTEL2"
VERSION = 2
HEADER_BYTES = 136
MAGIC_V3 = b"IQTEL3"
VERSION_V3 = 3
HEADER_BYTES_V3 = 216
MAGIC_V4 = b"IQTEL4"
VERSION_V4 = 4
HEADER_BYTES_V4 = 236
NO_IQS_INDEX0_TIMESTAMP = (1 << 64) - 1
RECORD_BYTES = 12
QUEUE_CAPACITY_BYTES = 16_384
MAX_RECORDS = 1_200
FLAG_CAPTURE_OK = 1 << 0
FLAG_OVERFLOW = 1 << 1
FLAG_DRAIN_INCOMPLETE = 1 << 2
FLAG_CAPTURE_ERROR = 1 << 3
KNOWN_FLAGS = FLAG_CAPTURE_OK | FLAG_OVERFLOW | FLAG_DRAIN_INCOMPLETE | FLAG_CAPTURE_ERROR

assert HEADER_V2.size == HEADER_BYTES
assert HEADER_V3.size == HEADER_BYTES_V3
assert HEADER_V4.size == HEADER_BYTES_V4
assert RECORD.size == RECORD_BYTES


def header_struct_for_prefix(prefix: bytes) -> struct.Struct:
    """Select the fixed header from the first eight bytes of an IQTEL block."""
    if len(prefix) < 8:
        raise ValueError("short IQTEL header prefix")
    magic, version, header_bytes = struct.unpack_from("<6sBB", prefix)
    if (magic, version, header_bytes) == (MAGIC, VERSION, HEADER_BYTES):
        return HEADER_V2
    if (magic, version, header_bytes) == (MAGIC_V3, VERSION_V3, HEADER_BYTES_V3):
        return HEADER_V3
    if (magic, version, header_bytes) == (MAGIC_V4, VERSION_V4, HEADER_BYTES_V4):
        return HEADER_V4
    raise ValueError("unsupported IQTEL header identity or version")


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
    """Validate an IQTEL2/3/4 block and reconstruct frame sequences."""
    if queue_capacity_bytes not in (16_384, 32_768):
        raise ValueError("unsupported TX queue capacity")
    if len(raw) < 8:
        raise ValueError(f"short IQTEL header prefix: {len(raw)}/8 bytes")
    try:
        header_struct = header_struct_for_prefix(raw[:8])
    except ValueError as exc:
        raise ValueError(f"unsupported IQTEL header identity or version: {exc}") from exc
    version_name = {
        HEADER_V2: "IQTEL2",
        HEADER_V3: "IQTEL3",
        HEADER_V4: "IQTEL4",
    }[header_struct]
    header_length = header_struct.size
    if len(raw) < header_length:
        raise ValueError(f"short {version_name} header: {len(raw)}/{header_length} bytes")
    values = header_struct.unpack_from(raw)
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
    ) = values[:22]
    histograms = values[22:38]
    timing_fields = values[38:58] if version in (VERSION_V3, VERSION_V4) else None
    epoch_fields = values[58:61] if version == VERSION_V4 else None
    if (magic, version, header_bytes, record_bytes) not in (
        (MAGIC, VERSION, HEADER_BYTES, RECORD_BYTES),
        (MAGIC_V3, VERSION_V3, HEADER_BYTES_V3, RECORD_BYTES),
        (MAGIC_V4, VERSION_V4, HEADER_BYTES_V4, RECORD_BYTES),
    ):
        raise ValueError(f"unsupported {version_name} header identity or version")
    if flags & ~KNOWN_FLAGS:
        raise ValueError(f"unknown {version_name} flags: 0x{flags:04X}")
    if reserved0 or reserved1:
        raise ValueError(f"{version_name} reserved header fields must be zero")
    epoch = None
    if epoch_fields is not None:
        t_start_us, iqs_index0_materialized_us, epoch_fields_crc32 = epoch_fields
        epoch_bytes = struct.pack("<QQ", t_start_us, iqs_index0_materialized_us)
        actual_epoch_crc = zlib.crc32(epoch_bytes) & 0xFFFFFFFF
        if actual_epoch_crc != epoch_fields_crc32:
            raise ValueError(
                f"IQTEL4 epoch fields CRC mismatch: {actual_epoch_crc:08X} != {epoch_fields_crc32:08X}"
            )
        if t_start_us == NO_IQS_INDEX0_TIMESTAMP:
            raise ValueError("IQTEL4 capture t_start_us uses the no-timestamp sentinel")
        if iqs_index0_materialized_us != NO_IQS_INDEX0_TIMESTAMP:
            if iqs_index0_materialized_us < t_start_us:
                raise ValueError("IQTEL4 index-zero materialization precedes t_start_us")
            if iqs_index0_materialized_us - t_start_us > total_elapsed_us:
                raise ValueError("IQTEL4 index-zero materialization occurs after the reported run end")
        epoch = {
            "timebase": "esp_timer_get_time_us_since_boot",
            "t_start_us": t_start_us,
            "iqs_index0_materialized_us": (
                None
                if iqs_index0_materialized_us == NO_IQS_INDEX0_TIMESTAMP
                else iqs_index0_materialized_us
            ),
            "iqs_index0_materialized_offset_us": (
                None
                if iqs_index0_materialized_us == NO_IQS_INDEX0_TIMESTAMP
                else iqs_index0_materialized_us - t_start_us
            ),
            "epoch_fields_crc32": f"{epoch_fields_crc32:08X}",
            "sample_time_interpretation": (
                "software time immediately after IQS output index zero was materialized; not an RF sample aperture"
            ),
        }
    if record_count > MAX_RECORDS or payload_bytes != record_count * RECORD_BYTES:
        raise ValueError(f"{version_name} record count/payload length mismatch")
    if len(raw) != header_length + payload_bytes:
        raise ValueError(f"{version_name} block length mismatch: {len(raw)} bytes")
    if bool(flags & FLAG_DRAIN_INCOMPLETE) != bool(queue_remaining_bytes):
        raise ValueError(f"{version_name} drain flag disagrees with queued-byte count")
    if bool(flags & FLAG_CAPTURE_OK) == bool(flags & FLAG_CAPTURE_ERROR):
        raise ValueError(f"{version_name} capture flags must identify exactly one capture disposition")
    if queue_high_water_bytes > queue_capacity_bytes or queue_remaining_bytes > queue_capacity_bytes:
        raise ValueError(f"{version_name} queue statistic exceeds the fixed TX queue capacity")
    if accepted_bytes > accepted_write_calls * 64:
        raise ValueError(f"{version_name} accepted-byte count exceeds the 64-byte pump bound")
    if zero_write_attempts + accepted_write_calls != pump_nonempty_calls:
        raise ValueError(f"{version_name} pump outcome counters do not reconcile")
    if fifo_not_writable > zero_write_attempts or max_consecutive_zero_writes > zero_write_attempts:
        raise ValueError(f"{version_name} zero-write counters do not reconcile")
    pump_histogram = histograms[:8]
    accepted_histogram = histograms[8:]
    if sum(pump_histogram) != max(0, pump_nonempty_calls - 1):
        raise ValueError(f"{version_name} pump interval histogram count does not reconcile")
    if sum(accepted_histogram) != max(0, accepted_write_calls - 1):
        raise ValueError(f"{version_name} accepted-write interval histogram count does not reconcile")

    timing = None
    if timing_fields is not None:
        cpu_frequency_hz = timing_fields[0]
        fifo_block_max_cycles = timing_fields[1]
        fifo_block_hist = timing_fields[2:10]
        pump_work_cycles_total = timing_fields[10]
        pump_work_cycles_max = timing_fields[11]
        pump_work_hist = timing_fields[12:20]
        if cpu_frequency_hz == 0:
            raise ValueError(f"{version_name} CPU frequency must be nonzero")
        if sum(pump_work_hist) != pump_nonempty_calls:
            raise ValueError(f"{version_name} pump-work histogram count does not reconcile")
        if sum(fifo_block_hist) > zero_write_attempts:
            raise ValueError(f"{version_name} FIFO interval histogram exceeds failed-write attempts")
        if pump_work_cycles_total < pump_work_cycles_max:
            raise ValueError(f"{version_name} pump-work total is smaller than its maximum")
        if bool(sum(pump_work_hist)) != bool(pump_work_cycles_max) or bool(sum(pump_work_hist)) != bool(
            pump_work_cycles_total
        ):
            raise ValueError(f"{version_name} pump-work summary disagrees with its histogram")
        if bool(sum(fifo_block_hist)) != bool(fifo_block_max_cycles):
            raise ValueError(f"{version_name} FIFO interval maximum disagrees with its histogram")

        def require_max_bin(histogram: tuple[int, ...], maximum: int, label: str) -> None:
            limits = (1000, 2000, 4000, 8000, 16000, 32000, 64000)
            max_bin = 0
            while max_bin < 7 and maximum > limits[max_bin]:
                max_bin += 1
            if not histogram[max_bin] or any(histogram[max_bin + 1 :]):
                raise ValueError(f"{version_name} {label} maximum disagrees with histogram bins")

        if sum(pump_work_hist):
            require_max_bin(pump_work_hist, pump_work_cycles_max, "pump-work")
        if sum(fifo_block_hist):
            require_max_bin(fifo_block_hist, fifo_block_max_cycles, "FIFO interval")
        timing = {
            "cpu_frequency_hz": cpu_frequency_hz,
            "fifo_block_max_cycles": fifo_block_max_cycles,
            "fifo_block_count": sum(fifo_block_hist),
            "fifo_block_histogram_cycles": list(fifo_block_hist),
            "fifo_block_interval_definition": (
                "cycles from the first sampled failed FIFO attempt through the next accepted write; "
                "includes time between pump calls"
            ),
            "pump_work_cycles_total": pump_work_cycles_total,
            "pump_work_cycles_max": pump_work_cycles_max,
            "pump_work_histogram_cycles": list(pump_work_hist),
        }

    payload = raw[header_length:]
    actual_crc = zlib.crc32(payload) & 0xFFFFFFFF
    if actual_crc != payload_crc32:
        raise ValueError(f"{version_name} payload CRC mismatch: {actual_crc:08X} != {payload_crc32:08X}")
    events = []
    previous_time = previous_index = None
    derived_sequence = 0
    enqueued_events = dropped_events = 0
    for ordinal in range(record_count):
        timestamp_us, sample_index, queue_after, enqueued, reserved = RECORD.unpack_from(
            payload, ordinal * RECORD_BYTES
        )
        if reserved or enqueued not in (0, 1) or queue_after > queue_capacity_bytes:
            raise ValueError(f"invalid {version_name} event {ordinal}")
        if timestamp_us > total_elapsed_us:
            raise ValueError(f"{version_name} event {ordinal} occurs after reported run end")
        if previous_time is not None and timestamp_us < previous_time:
            raise ValueError(f"{version_name} event timestamps move backward at event {ordinal}")
        if previous_index is not None and sample_index <= previous_index:
            raise ValueError(f"{version_name} sample indices do not advance at event {ordinal}")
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
        raise ValueError(f"{version_name} event outcomes do not reconcile with frame totals")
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
        "pump_interval_histogram_cycles": list(pump_histogram),
        "accepted_interval_histogram_cycles": list(accepted_histogram),
        "interval_histogram_bins": "<=1000, <=2000, <=4000, <=8000, <=16000, <=32000, <=64000, >64000 cycles",
    }
    if timing is not None:
        header.update(timing)
    if epoch is not None:
        header.update(epoch)
    return TelemetryBlock(header=header, events=tuple(events), raw=raw)
