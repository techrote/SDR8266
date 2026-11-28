"""Offline analysis of the fixed slow envelope pilot used for RX diagnostics."""

from __future__ import annotations

import math
from typing import Any

import numpy as np


PILOT_PATTERN_BITS = "10101010"
PILOT_ORTHOGONAL_PATTERN_BITS = "11001100"
PILOT_PATTERNS = {
    PILOT_PATTERN_BITS: np.asarray((1, 0, 1, 0, 1, 0, 1, 0), dtype=np.float64),
    # Balanced and orthogonal to 10101010 at the eight symbol centers.
    PILOT_ORTHOGONAL_PATTERN_BITS: np.asarray((1, 1, 0, 0, 1, 1, 0, 0), dtype=np.float64),
}
PILOT_PATTERN = PILOT_PATTERNS[PILOT_PATTERN_BITS]
PILOT_SYMBOL_DURATION_S = 0.200
PILOT_CORRELATION_THRESHOLD = 0.80
PILOT_START_SEARCH_S = 0.020
PILOT_PERIOD_TOLERANCE = 0.01


def analyze_fixed_envelope_pilot(
    envelope: np.ndarray,
    sample_rate_hz: float,
    pattern_bits: str = PILOT_PATTERN_BITS,
) -> dict[str, Any]:
    """Fit one supported fixed pilot near capture start; this is not frame decoding."""
    values = np.asarray(envelope, dtype=np.float64).reshape(-1)
    if pattern_bits not in PILOT_PATTERNS:
        raise ValueError(f"pattern_bits must be one of {tuple(PILOT_PATTERNS)}")
    pattern = PILOT_PATTERNS[pattern_bits]
    if not math.isfinite(sample_rate_hz) or sample_rate_hz <= 0:
        raise ValueError("sample_rate_hz must be finite and positive")
    if values.size < 64 or not np.isfinite(values).all():
        raise ValueError("envelope must contain at least 64 finite samples")

    nominal_period = sample_rate_hz * PILOT_SYMBOL_DURATION_S
    minimum_period = nominal_period * (1.0 - PILOT_PERIOD_TOLERANCE)
    maximum_period = nominal_period * (1.0 + PILOT_PERIOD_TOLERANCE)
    if values.size < math.ceil(maximum_period * pattern.size):
        raise ValueError("capture is too short to contain the complete fixed envelope pilot")

    # A small centered average suppresses estimator variance without blending
    # adjacent 200 ms states into one measurement.
    smoother_width = max(1, int(round(nominal_period * 0.10)))
    if smoother_width % 2 == 0:
        smoother_width += 1
    smoothed = np.convolve(
        values, np.ones(smoother_width, dtype=np.float64) / smoother_width, mode="same"
    )
    maximum_start = min(
        int(math.floor(sample_rate_hz * PILOT_START_SEARCH_S)),
        values.size - math.ceil(maximum_period * PILOT_PATTERN.size),
    )
    starts = np.arange(maximum_start + 1, dtype=np.int32)
    if starts.size == 0:
        raise ValueError("capture does not include the bounded pilot start-search interval")

    pattern_centered = pattern - pattern.mean()
    pattern_energy = float(np.sum(pattern_centered * pattern_centered))
    best: dict[str, Any] | None = None
    for period in np.linspace(minimum_period, maximum_period, 41):
        center_offsets = (np.arange(pattern.size, dtype=np.float64) + 0.5) * period
        indices = np.rint(starts[:, None] + center_offsets[None, :]).astype(np.int32)
        if int(indices.max()) >= smoothed.size:
            continue
        levels = smoothed[indices]
        centered = levels - np.mean(levels, axis=1, keepdims=True)
        energy = np.sum(centered * centered, axis=1)
        denominators = np.sqrt(energy * pattern_energy)
        correlations = np.divide(
            centered @ pattern_centered,
            denominators,
            out=np.zeros_like(denominators),
            where=denominators > 0,
        )
        row = int(np.argmax(np.abs(correlations)))
        mark_mean = float(np.mean(levels[row, pattern == 1]))
        space_mean = float(np.mean(levels[row, pattern == 0]))
        mean_level = max(float(np.mean(np.abs(levels[row]))), 1e-12)
        candidate = {
            "correlation": float(correlations[row]),
            "absolute_correlation": float(abs(correlations[row])),
            "start_sample": int(starts[row]),
            "start_offset_s": float(starts[row] / sample_rate_hz),
            "period_samples": float(period),
            "observed_symbol_duration_s": float(period / sample_rate_hz),
            "observed_symbol_rate_bps": float(sample_rate_hz / period),
            "mark_mean_relative": mark_mean,
            "space_mean_relative": space_mean,
            "mark_minus_space_relative": float(mark_mean - space_mean),
            "mark_space_contrast_over_mean": float((mark_mean - space_mean) / mean_level),
            "polarity": "mark-high" if correlations[row] >= 0 else "mark-low",
            "symbol_center_levels": [float(value) for value in levels[row]],
        }
        if best is None or candidate["absolute_correlation"] > best["absolute_correlation"]:
            best = candidate

    assert best is not None
    best.update({
        "metric_source": "real_envelope",
        "pilot_pattern_bits": pattern_bits,
        "nominal_symbol_duration_s": PILOT_SYMBOL_DURATION_S,
        "nominal_samples_per_symbol": float(nominal_period),
        "sample_rate_hz": float(sample_rate_hz),
        "sample_count": int(values.size),
        "capture_duration_s": float(values.size / sample_rate_hz),
        "search_start_s": [0.0, float(maximum_start / sample_rate_hz)],
        "search_period_s": [float(minimum_period / sample_rate_hz),
                            float(maximum_period / sample_rate_hz)],
        "correlation_threshold": PILOT_CORRELATION_THRESHOLD,
        "pattern_correlated": bool(best["absolute_correlation"] >= PILOT_CORRELATION_THRESHOLD),
        "scope": (
            f"Bounded correlation fit to the fixed {pattern_bits} ASK pilot near capture start. "
            "This tests relative envelope response only; it does not decode a payload or "
            "measure calibrated RF amplitude, spectrum, sensitivity, or compliance."
        ),
    })
    return best
