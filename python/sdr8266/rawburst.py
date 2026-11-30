"""Independent host decoding for packed ESP8266 raw-I/Q burst words."""

from __future__ import annotations

from collections import Counter
from typing import Any

import numpy as np

RAW_BURST_MAX_SAMPLES = 2048
_COMPONENT_MASK = 0x3FF
_WORD_MASK = 0xFFFFF


def _validate_count(sample_count: int) -> int:
    if (not isinstance(sample_count, int) or isinstance(sample_count, bool)
            or not 1 <= sample_count <= RAW_BURST_MAX_SAMPLES):
        raise ValueError(f"sample_count must be an integer from 1 to {RAW_BURST_MAX_SAMPLES}")
    return sample_count


def _signed10(codes: np.ndarray) -> np.ndarray:
    values = np.asarray(codes, dtype=np.int32) & _COMPONENT_MASK
    return np.where(values < 512, values, values - 1024).astype(np.int16)


def _complex_from_words(words: np.ndarray) -> np.ndarray:
    a = _signed10(words & _COMPONENT_MASK)
    b = _signed10((words >> 10) & _COMPONENT_MASK)
    # ESPBoOm's documented browser convention is A - jB. Division by 512
    # keeps the signed 10-bit codes in a dimensionless approximately [-1, 1] range.
    i = a.astype(np.float32) / np.float32(512.0)
    q = -b.astype(np.float32) / np.float32(512.0)
    return (i + np.complex64(1j) * q).astype(np.complex64)


def decode_raw32(payload: bytes | bytearray | memoryview,
                 sample_count: int) -> tuple[np.ndarray, dict[str, Any]]:
    """Decode little-endian 32-bit sample words into normalized complex64.

    The low ten bits are signed component A and the next ten bits are signed
    component B. Upper twelve bits are retained only as a diagnostic count;
    their meaning is not part of the reviewed sample convention.
    """
    count = _validate_count(sample_count)
    view = memoryview(payload).cast("B")
    expected = count * 4
    if len(view) != expected:
        raise ValueError(f"RAW32 requires exactly {expected} bytes for {count} samples")
    words = np.frombuffer(view, dtype="<u4")
    upper = ((words >> np.uint32(20)) & np.uint32(0xFFF)).astype(np.uint16)
    upper_nonzero = int(np.count_nonzero(upper))
    upper_histogram = Counter(int(value) for value in upper)
    return _complex_from_words(words), {
        "encoding": "raw32-le",
        "payload_bytes": expected,
        "upper_word_bits_interpretation": "opaque bits 20..31; not sample extension or calibrated amplitude",
        "upper_twelve_bits_nonzero_words": upper_nonzero,
        "upper_twelve_bits_value_histogram": [
            {"value_hex": f"0x{value:03X}", "count": upper_histogram[value]}
            for value in sorted(upper_histogram)
        ],
        "upper_twelve_bits_set_count_by_bit": [
            int(np.count_nonzero(upper & np.uint16(1 << bit)))
            for bit in range(12)
        ],
        "pre_capture_sentinel_upper_twelve_bits": "0x5AA",
        "pre_capture_sentinel_upper_twelve_bits_match_count": upper_histogram.get(0x5AA, 0),
        "pre_capture_sentinel_upper_twelve_bits_match_fraction": (
            upper_histogram.get(0x5AA, 0) / count
        ),
    }


def decode_cap20(payload: bytes | bytearray | memoryview,
                 sample_count: int) -> tuple[np.ndarray, dict[str, Any]]:
    """Decode LSB-first little-endian 20-bit A/B words from CAP20 bytes."""
    count = _validate_count(sample_count)
    view = memoryview(payload).cast("B")
    expected = (count * 20 + 7) // 8
    if len(view) != expected:
        raise ValueError(f"CAP20 requires exactly {expected} bytes for {count} samples")

    words = np.empty(count, dtype=np.uint32)
    accumulator = 0
    held_bits = 0
    index = 0
    for byte in view:
        accumulator |= int(byte) << held_bits
        held_bits += 8
        while held_bits >= 20 and index < count:
            words[index] = accumulator & _WORD_MASK
            accumulator >>= 20
            held_bits -= 20
            index += 1

    if index != count:
        raise ValueError("CAP20 ended before the requested sample count")
    if held_bits > 7 or accumulator != 0:
        raise ValueError("CAP20 has nonzero or oversized trailing pad bits")
    expected_pad_bits = (8 - (count * 20) % 8) % 8
    if held_bits != expected_pad_bits:
        raise ValueError("CAP20 trailing bit count is inconsistent with the sample count")

    return _complex_from_words(words), {
        "encoding": "cap20-lsb-first",
        "payload_bytes": expected,
        "padding_bits": expected_pad_bits,
    }


def decode_raw_burst(payload: bytes | bytearray | memoryview,
                     sample_count: int, encoding: str) -> tuple[np.ndarray, dict[str, Any]]:
    """Dispatch one checked raw burst payload to the matching decoder."""
    if encoding == "raw32":
        return decode_raw32(payload, sample_count)
    if encoding == "cap20":
        return decode_cap20(payload, sample_count)
    raise ValueError("encoding must be 'raw32' or 'cap20'")
