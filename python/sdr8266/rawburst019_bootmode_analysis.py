"""Descriptive RAW32 code-vector metrics for the 0.1.9 boot-mode follow-up.

This decoder is intentionally independent of the capture-receipt and primary
screen analyzers. RAW32 words are little-endian u32 values: only bits 0..19
form the signed A/B sample code, with I=A/512 and Q=-B/512. Bits 20..31 are
opaque metadata and are excluded from the complex sample vector.

The returned metrics are descriptive. They apply no threshold or scientific
disposition and do not establish RF output, sample-clock calibration, or
generic complex-I/Q semantics.
"""

from __future__ import annotations

import math
import struct
from typing import Any


_LOWER20_MASK = 0x000FFFFF
_NORMALIZATION = 512.0


def _positive_sample_count(value: int | None) -> int | None:
    if value is None:
        return None
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise ValueError("expected_sample_count must be a positive integer")
    return value


def _signed10(value: int) -> int:
    value &= 0x3FF
    return value - 0x400 if value & 0x200 else value


def _longest_identical_run(values: list[int]) -> dict[str, int]:
    """Return the first longest run, with a zero-based start sample index."""
    best_start = current_start = 0
    best_length = current_length = 1
    best_value = current_value = values[0]
    for index, value in enumerate(values[1:], start=1):
        if value == current_value:
            current_length += 1
        else:
            if current_length > best_length:
                best_start, best_length, best_value = (
                    current_start, current_length, current_value)
            current_start = index
            current_length = 1
            current_value = value
    if current_length > best_length:
        best_start, best_length, best_value = (
            current_start, current_length, current_value)
    return {
        "start_sample_index": best_start,
        "sample_count": best_length,
        "value": best_value,
    }


def decode_rawburst019(payload: bytes, *,
                       expected_sample_count: int | None = None) -> dict[str, Any]:
    """Decode complete little-endian RAW32 words into descriptive metrics.

    ``payload`` must be nonempty bytes containing whole u32 words. An optional
    exact count can bind a caller to a known finite-capture length. Upper word
    bits are counted for full-word diagnostics but never enter I/Q arithmetic.
    """
    if not isinstance(payload, bytes):
        raise TypeError("RAW32 payload must be bytes")
    if not payload:
        raise ValueError("RAW32 payload must contain at least one complete word")
    if len(payload) % 4:
        raise ValueError("RAW32 payload length must be a multiple of four bytes")
    expected = _positive_sample_count(expected_sample_count)

    words = [item[0] for item in struct.iter_unpack("<I", payload)]
    sample_count = len(words)
    if expected is not None and sample_count != expected:
        raise ValueError(
            f"RAW32 payload has {sample_count} words; expected {expected}")

    lower20 = [word & _LOWER20_MASK for word in words]
    i_values: list[float] = []
    q_values: list[float] = []
    for code in lower20:
        a = _signed10(code)
        b = _signed10(code >> 10)
        i_values.append(a / _NORMALIZATION)
        q_values.append(-b / _NORMALIZATION)

    mean_i = math.fsum(i_values) / sample_count
    mean_q = math.fsum(q_values) / sample_count
    mean_removed_power = math.fsum(
        (i_value - mean_i) ** 2 + (q_value - mean_q) ** 2
        for i_value, q_value in zip(i_values, q_values)
    ) / sample_count
    mean_removed_rms = math.sqrt(mean_removed_power)
    mean_magnitude = math.hypot(mean_i, mean_q)

    return {
        "sample_count": sample_count,
        "complex_convention": "I=A/512, Q=-B/512",
        "normalization": "dimensionless signed 10-bit A/B codes divided by 512",
        "upper_12_bits": "opaque; excluded from the complex sample vector",
        "unique_full_u32_word_count": len(set(words)),
        "unique_lower20_sample_code_count": len(set(lower20)),
        "longest_full_u32_identical_run": _longest_identical_run(words),
        "longest_lower20_sample_code_identical_run": _longest_identical_run(lower20),
        "normalized_complex_arithmetic_mean": {
            "real": mean_i,
            "imag": mean_q,
        },
        "normalized_complex_arithmetic_mean_magnitude": mean_magnitude,
        "mean_removed_complex_rms_normalized": mean_removed_rms,
    }


def summarize_active_off_pair(active_payload: bytes,
                              source_off_payload: bytes, *,
                              expected_sample_count: int | None = None) -> dict[str, Any]:
    """Compare complex-mean magnitudes without applying a pass threshold.

    The sign is the sign of active minus source-off mean magnitude. The ratio
    is undefined only when the source-off mean magnitude is exactly zero.
    """
    active = decode_rawburst019(
        active_payload, expected_sample_count=expected_sample_count)
    source_off = decode_rawburst019(
        source_off_payload, expected_sample_count=expected_sample_count)
    active_magnitude = active["normalized_complex_arithmetic_mean_magnitude"]
    source_off_magnitude = source_off["normalized_complex_arithmetic_mean_magnitude"]
    difference = active_magnitude - source_off_magnitude
    sign = (1 if difference > 0 else -1 if difference < 0 else 0)
    ratio = (active_magnitude / source_off_magnitude
             if source_off_magnitude != 0.0 else None)
    return {
        "active_mean_magnitude_normalized": active_magnitude,
        "source_off_mean_magnitude_normalized": source_off_magnitude,
        "active_minus_source_off_mean_magnitude_normalized": difference,
        "active_minus_source_off_sign": sign,
        "active_to_source_off_mean_magnitude_ratio": ratio,
        "ratio_undefined_when_source_off_mean_is_zero": ratio is None,
    }
