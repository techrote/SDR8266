"""Versioned binary framing and integrity checks for serial experiments."""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass

MAGIC = b"S26B"
VERSION = 1
KIND_TRANSPORT = 1
KIND_IQ_CF32 = 2
KIND_IQ_E4_U32 = 3
KIND_IQ_MOMENT_U32X4 = 4
KIND_IQ_RAW_REGISTER_U32X3 = 5
HEADER = struct.Struct("<4sBBIIH")
TRAILER = struct.Struct("<I")
MAX_PAYLOAD = 512


@dataclass(frozen=True)
class Frame:
    kind: int
    sequence: int
    device_us: int
    payload: bytes


@dataclass
class ParseStats:
    bytes_seen: int = 0
    frames_ok: int = 0
    crc_errors: int = 0
    malformed: int = 0
    resync_bytes: int = 0
    sequence_gaps: int = 0
    duplicate_or_reordered: int = 0
    last_sequence: int | None = None


def encode_frame(kind: int, sequence: int, device_us: int, payload: bytes) -> bytes:
    if not 0 <= kind <= 255 or not 0 <= sequence <= 0xFFFFFFFF or not 0 <= device_us <= 0xFFFFFFFF:
        raise ValueError("frame fields are outside their wire ranges")
    if len(payload) > MAX_PAYLOAD:
        raise ValueError(f"payload exceeds {MAX_PAYLOAD} bytes")
    header = HEADER.pack(MAGIC, VERSION, kind, sequence, device_us, len(payload))
    body = header + payload
    return body + TRAILER.pack(zlib.crc32(body) & 0xFFFFFFFF)


class FrameParser:
    """Incremental parser that bounds buffering and reports loss/corruption."""

    def __init__(self, max_buffer: int = 1 << 20) -> None:
        self.buffer = bytearray()
        self.max_buffer = max_buffer
        self.stats = ParseStats()

    def feed(self, data: bytes) -> list[Frame]:
        self.stats.bytes_seen += len(data)
        self.buffer.extend(data)
        if len(self.buffer) > self.max_buffer:
            # Keep the newest bounded suffix; this is explicitly reported as lost input.
            excess = len(self.buffer) - self.max_buffer
            del self.buffer[:excess]
            self.stats.resync_bytes += excess
            self.stats.malformed += 1
        frames: list[Frame] = []
        while True:
            start = self.buffer.find(MAGIC)
            if start < 0:
                keep = min(len(self.buffer), len(MAGIC) - 1)
                discarded = len(self.buffer) - keep
                if discarded:
                    del self.buffer[:discarded]
                    self.stats.resync_bytes += discarded
                break
            if start:
                del self.buffer[:start]
                self.stats.resync_bytes += start
            if len(self.buffer) < HEADER.size:
                break
            magic, version, kind, sequence, device_us, payload_len = HEADER.unpack_from(self.buffer)
            if magic != MAGIC or version != VERSION or payload_len > MAX_PAYLOAD:
                del self.buffer[0]
                self.stats.malformed += 1
                self.stats.resync_bytes += 1
                continue
            total = HEADER.size + payload_len + TRAILER.size
            if len(self.buffer) < total:
                break
            body = bytes(self.buffer[:HEADER.size + payload_len])
            expected = TRAILER.unpack_from(self.buffer, HEADER.size + payload_len)[0]
            actual = zlib.crc32(body) & 0xFFFFFFFF
            if actual != expected:
                del self.buffer[0]
                self.stats.crc_errors += 1
                self.stats.resync_bytes += 1
                continue
            payload = body[HEADER.size:]
            del self.buffer[:total]
            if self.stats.last_sequence is not None:
                delta = (sequence - self.stats.last_sequence) & 0xFFFFFFFF
                if delta == 0 or delta >= 0x80000000:
                    self.stats.duplicate_or_reordered += 1
                elif delta > 1:
                    self.stats.sequence_gaps += delta - 1
            self.stats.last_sequence = sequence
            self.stats.frames_ok += 1
            frames.append(Frame(kind, sequence, device_us, payload))
        return frames
