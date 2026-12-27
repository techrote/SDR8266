"""Wire format and deterministic validation for the isolated S3 TX bench."""
from __future__ import annotations

import struct
import zlib

MAGIC = b"S3USBTX1"
FRAME_MAGIC = b"FRM1"
END_MAGIC = b"S3TXEND1"
VERSION = 1
RUN_ID = 0x20261205
FRAME_COUNT = 250
FRAME_PAYLOAD_BYTES = 4096
PAYLOAD_BYTES = FRAME_COUNT * FRAME_PAYLOAD_BYTES
HEADER = struct.Struct("<8sIIIIII")
FRAME_HEADER = struct.Struct("<4sIII")
END = struct.Struct("<8sIIIIIQQQI")
WIRE_BYTES = HEADER.size + FRAME_COUNT * (FRAME_HEADER.size + FRAME_PAYLOAD_BYTES)


def payload_pattern(size: int = FRAME_PAYLOAD_BYTES) -> bytes:
    out = bytearray(size)
    for i in range(size):
        out[i] = (((i * 73 + (i >> 3) * 19 + 0x5A) ^ (i >> 7)) & 0xFF)
    return bytes(out)


def encode_header(frame_count: int = FRAME_COUNT,
                  frame_payload_bytes: int = FRAME_PAYLOAD_BYTES,
                  run_id: int = RUN_ID) -> bytes:
    payload_bytes = frame_count * frame_payload_bytes
    wire_bytes = HEADER.size + frame_count * (FRAME_HEADER.size + frame_payload_bytes)
    return HEADER.pack(MAGIC, VERSION, run_id, frame_count, frame_payload_bytes,
                       payload_bytes, wire_bytes)


def parse_header(raw: bytes) -> dict[str, int]:
    if len(raw) != HEADER.size:
        raise ValueError("truncated benchmark header")
    magic, version, run_id, count, per_frame, payload_bytes, wire_bytes = HEADER.unpack(raw)
    if magic != MAGIC or version != VERSION:
        raise ValueError("invalid benchmark header magic or version")
    if not count or not per_frame or payload_bytes != count * per_frame:
        raise ValueError("inconsistent benchmark payload dimensions")
    if wire_bytes != HEADER.size + count * (FRAME_HEADER.size + per_frame):
        raise ValueError("inconsistent benchmark wire length")
    return {
        "run_id": run_id,
        "frame_count": count,
        "frame_payload_bytes": per_frame,
        "payload_bytes": payload_bytes,
        "wire_bytes": wire_bytes,
    }


def parse_bulk(raw: bytes) -> tuple[dict[str, int], bytes]:
    if len(raw) < HEADER.size:
        raise ValueError("truncated benchmark header")
    header = parse_header(raw[:HEADER.size])
    if len(raw) != header["wire_bytes"]:
        raise ValueError(f"truncated or oversized bulk stream: {len(raw)} != {header['wire_bytes']}")
    expected_payload = payload_pattern(header["frame_payload_bytes"])
    expected_crc = zlib.crc32(expected_payload) & 0xFFFFFFFF
    offset = HEADER.size
    payload_total = bytearray()
    for seq in range(header["frame_count"]):
        frame_magic, actual_seq, length, crc = FRAME_HEADER.unpack_from(raw, offset)
        offset += FRAME_HEADER.size
        data = raw[offset:offset + length]
        offset += length
        if frame_magic != FRAME_MAGIC or actual_seq != seq:
            raise ValueError(f"bad frame magic or sequence at frame {seq}")
        if length != header["frame_payload_bytes"]:
            raise ValueError(f"bad frame length at frame {seq}")
        if data != expected_payload:
            raise ValueError(f"deterministic payload mismatch at frame {seq}")
        if crc != expected_crc or (zlib.crc32(data) & 0xFFFFFFFF) != crc:
            raise ValueError(f"CRC mismatch at frame {seq}")
        payload_total.extend(data)
    if offset != len(raw):
        raise ValueError("bulk stream has trailing or unparsed bytes")
    return header, bytes(payload_total)


def parse_end(raw: bytes, header: dict[str, int]) -> dict[str, int]:
    if len(raw) != END.size:
        raise ValueError("truncated completion receipt")
    magic, version, status, frames, payload_bytes, wire_bytes, producer_us, write_call_us, drain_us, crc = END.unpack(raw)
    if magic != END_MAGIC or version != VERSION:
        raise ValueError("invalid completion receipt magic or version")
    if (zlib.crc32(raw[:-4]) & 0xFFFFFFFF) != crc:
        raise ValueError("completion receipt CRC mismatch")
    if frames != header["frame_count"] or payload_bytes != header["payload_bytes"]:
        raise ValueError("completion receipt count mismatch")
    if wire_bytes != header["wire_bytes"]:
        raise ValueError("completion receipt wire length mismatch")
    if status != 0:
        raise ValueError(f"device reported transport failure status {status}")
    return {
        "status": status,
        "frames_sent": frames,
        "payload_bytes": payload_bytes,
        "wire_bytes": wire_bytes,
        "producer_us": producer_us,
        "write_call_us": write_call_us,
        "drain_us": drain_us,
    }


def make_fixture(frame_count: int = 3, frame_payload_bytes: int = 64) -> tuple[bytes, bytes]:
    payload = payload_pattern(frame_payload_bytes)
    header = encode_header(frame_count, frame_payload_bytes)
    body = bytearray(header)
    crc = zlib.crc32(payload) & 0xFFFFFFFF
    for seq in range(frame_count):
        body.extend(FRAME_HEADER.pack(FRAME_MAGIC, seq, frame_payload_bytes, crc))
        body.extend(payload)
    return bytes(body), payload * frame_count


def make_end(header: dict[str, int], *, status: int = 0, producer_us: int = 1,
             write_call_us: int = 1, drain_us: int = 1) -> bytes:
    without_crc = struct.pack(
        "<8sIIIIIQQQ", END_MAGIC, VERSION, status, header["frame_count"],
        header["payload_bytes"], header["wire_bytes"], producer_us, write_call_us, drain_us,
    )
    return without_crc + struct.pack("<I", zlib.crc32(without_crc) & 0xFFFFFFFF)
