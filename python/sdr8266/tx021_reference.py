"""Independent standard-library RAW32 code-domain reference calculation."""

from __future__ import annotations

import hashlib
import math
import struct
import zlib
from typing import Any


def analyze_raw32_bytes(payload: bytes, *, sample_count: int = 2048) -> dict[str, Any]:
    """Return exact-byte hashes and q from explicit little-endian signed-10 fields.

    This deliberately avoids NumPy and the production RAW32 decoder. The low
    ten bits are signed A, the next ten are signed B, and the upper twelve are
    ignored. q is sqrt(mean((A/512)^2 + (B/512)^2)).
    """
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    if not isinstance(sample_count, int) or isinstance(sample_count, bool) or sample_count <= 0:
        raise ValueError("sample_count must be a positive integer")
    if len(payload) != sample_count * 4:
        raise ValueError("RAW32 payload length must equal four bytes per sample")

    def signed10(value: int) -> int:
        value &= 0x3FF
        return value - 0x400 if value & 0x200 else value

    squares = []
    for (word,) in struct.iter_unpack("<I", payload):
        a = signed10(word)
        b = signed10(word >> 10)
        squares.append(a * a + b * b)
    q = math.sqrt(math.fsum(squares) / sample_count) / 512.0
    return {
        "sample_count": sample_count,
        "q_rms": q,
        "payload_bytes": len(payload),
        "payload_crc32": f"{zlib.crc32(payload) & 0xFFFFFFFF:08X}",
        "payload_sha256": hashlib.sha256(payload).hexdigest().upper(),
        "implementation": "stdlib struct.iter_unpack('<I'), explicit signed-10 extraction, math.fsum",
    }
