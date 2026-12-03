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
COMPLEX_PILOT_WINDOW_FRACTION = 0.40
FIXED_VECTOR_PILOT_CODE_BITS = "1000110111010100001001011001111"
FIXED_VECTOR_PILOT_SYMBOL_DURATION_S = 0.100
FIXED_VECTOR_PILOT_PERIOD_TOLERANCE = 0.005
FIXED_VECTOR_PILOT_START_SEARCH_S = 0.500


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


def analyze_fixed_complex_envelope_pilot(
    iq: np.ndarray,
    sample_rate_hz: float,
    pattern_bits: str = PILOT_PATTERN_BITS,
    *,
    start_search_s: float = PILOT_START_SEARCH_S,
    period_tolerance: float = PILOT_PERIOD_TOLERANCE,
) -> dict[str, Any]:
    """Fit the fixed pilot to central-symbol complex means, invariant to phase.

    This is an exploratory diagnostic, not a qualified detector. It searches
    the same bounded start and symbol-period ranges as the magnitude analyzer,
    then evaluates the alternate reviewed pattern at the selected timing.
    """
    values = np.asarray(iq, dtype=np.complex128).reshape(-1)
    if pattern_bits not in PILOT_PATTERNS:
        raise ValueError(f"pattern_bits must be one of {tuple(PILOT_PATTERNS)}")
    if not math.isfinite(sample_rate_hz) or sample_rate_hz <= 0:
        raise ValueError("sample_rate_hz must be finite and positive")
    if values.size < 64 or not np.isfinite(values.real).all() or not np.isfinite(values.imag).all():
        raise ValueError("complex I/Q must contain at least 64 finite samples")

    pattern = PILOT_PATTERNS[pattern_bits]
    alternative_bits = next(candidate for candidate in PILOT_PATTERNS if candidate != pattern_bits)
    alternative = PILOT_PATTERNS[alternative_bits]
    pattern_centered = pattern - pattern.mean()
    alternative_centered = alternative - alternative.mean()
    pattern_energy = float(np.sum(pattern_centered * pattern_centered))
    alternative_energy = float(np.sum(alternative_centered * alternative_centered))

    if not math.isfinite(start_search_s) or start_search_s < 0:
        raise ValueError("start_search_s must be finite and nonnegative")
    if not math.isfinite(period_tolerance) or not 0 <= period_tolerance <= 0.10:
        raise ValueError("period_tolerance must be finite and in 0..0.10")

    nominal_period = sample_rate_hz * PILOT_SYMBOL_DURATION_S
    minimum_period = nominal_period * (1.0 - period_tolerance)
    maximum_period = nominal_period * (1.0 + period_tolerance)
    if values.size < math.ceil(maximum_period * pattern.size):
        raise ValueError("capture is too short to contain the complete fixed envelope pilot")

    maximum_start = min(
        int(math.floor(sample_rate_hz * start_search_s)),
        values.size - math.ceil(maximum_period * pattern.size),
    )
    starts = np.arange(maximum_start + 1, dtype=np.int64)
    if starts.size == 0:
        raise ValueError("capture does not include the bounded pilot start-search interval")

    prefix = np.empty(values.size + 1, dtype=np.complex128)
    prefix[0] = 0.0
    np.cumsum(values, out=prefix[1:])
    symbols = np.arange(pattern.size, dtype=np.float64)[None, :]
    best: dict[str, Any] | None = None
    period_steps = 1 if period_tolerance == 0 else 41
    for period in np.linspace(minimum_period, maximum_period, period_steps):
        # Average the central 40% of each symbol so estimator transition
        # samples and timing edges do not dominate the complex vector.
        low = np.ceil(
            starts[:, None] + (symbols + (1.0 - COMPLEX_PILOT_WINDOW_FRACTION) / 2.0) * period
        ).astype(np.int64)
        high = np.floor(
            starts[:, None] + (symbols + (1.0 + COMPLEX_PILOT_WINDOW_FRACTION) / 2.0) * period
        ).astype(np.int64) + 1
        high = np.minimum(high, values.size)
        counts = high - low
        if np.any(counts <= 0):
            continue
        levels = (prefix[high] - prefix[low]) / counts
        centered_levels = levels - np.mean(levels, axis=1, keepdims=True)
        observed_energy = np.sum(np.abs(centered_levels) ** 2, axis=1)
        denominator = np.sqrt(observed_energy * pattern_energy)
        numerator = centered_levels @ pattern_centered
        correlations = np.divide(
            numerator,
            denominator,
            out=np.zeros_like(numerator),
            where=denominator > 0,
        )
        scores = np.abs(correlations)
        row = int(np.argmax(scores))
        alt_numerator = centered_levels[row] @ alternative_centered
        alt_denominator = math.sqrt(
            float(np.sum(np.abs(centered_levels[row]) ** 2)) * alternative_energy
        )
        alt_correlation = alt_numerator / alt_denominator if alt_denominator > 0 else 0j
        correlation = correlations[row]
        candidate = {
            "absolute_correlation": float(scores[row]),
            "complex_correlation_real": float(correlation.real),
            "complex_correlation_imag": float(correlation.imag),
            "fitted_phase_deg": float(np.degrees(np.angle(correlation))),
            "same_timing_alternative_absolute_correlation": float(abs(alt_correlation)),
            "same_timing_pattern_margin": float(scores[row] - abs(alt_correlation)),
            "start_sample": int(starts[row]),
            "start_offset_s": float(starts[row] / sample_rate_hz),
            "period_samples": float(period),
            "observed_symbol_duration_s": float(period / sample_rate_hz),
            "observed_symbol_rate_bps": float(sample_rate_hz / period),
            "central_symbol_complex_means": [
                {"i": float(value.real), "q": float(value.imag)}
                for value in levels[row]
            ],
        }
        if best is None or candidate["absolute_correlation"] > best["absolute_correlation"]:
            best = candidate

    if best is None:
        raise ValueError("no complete central-symbol window fit was available")
    best.update({
        "metric_source": "complex_iq_vector_central_40_percent",
        "pilot_pattern_bits": pattern_bits,
        "alternative_pattern_bits": alternative_bits,
        "same_timing_alternative_pattern_bits": alternative_bits,
        "nominal_symbol_duration_s": PILOT_SYMBOL_DURATION_S,
        "nominal_samples_per_symbol": float(nominal_period),
        "sample_rate_hz": float(sample_rate_hz),
        "sample_count": int(values.size),
        "capture_duration_s": float(values.size / sample_rate_hz),
        "symbol_window_fraction": COMPLEX_PILOT_WINDOW_FRACTION,
        "period_tolerance_fraction": float(period_tolerance),
        "search_start_s": [0.0, float(maximum_start / sample_rate_hz)],
        "search_period_s": [float(minimum_period / sample_rate_hz),
                            float(maximum_period / sample_rate_hz)],
        "qualification": "EXPLORATORY_NOT_QUALIFIED",
        "scope": (
            "Phase-invariant normalized fit of central 40% complex I/Q means to the fixed ASK pattern; "
            "the alternate pattern is scored at the same selected timing. This exploratory metric "
            "has no qualification threshold and does not decode a payload or measure calibrated RF power."
        ),
    })
    return best


def analyze_complex_code_sequence(
    iq: np.ndarray,
    sample_rate_hz: float,
    code_bits: str = FIXED_VECTOR_PILOT_CODE_BITS,
    *,
    symbol_duration_s: float = FIXED_VECTOR_PILOT_SYMBOL_DURATION_S,
    start_search_s: float = PILOT_START_SEARCH_S,
    period_tolerance: float = FIXED_VECTOR_PILOT_PERIOD_TOLERANCE,
    window_fraction: float = COMPLEX_PILOT_WINDOW_FRACTION,
    polarity: str = "either",
) -> dict[str, Any]:
    """Fit a known longer binary code to central-symbol complex means.

    The normalized correlation is invariant to one constant complex gain and
    phase across the code. This function detects only the supplied code; it
    does not decode arbitrary payloads or qualify RF performance by itself.
    """
    values = np.asarray(iq, dtype=np.complex128).reshape(-1)
    if not isinstance(code_bits, str) or len(code_bits) < 7 or any(bit not in "01" for bit in code_bits):
        raise ValueError("code_bits must be a binary string with at least seven symbols")
    if not math.isfinite(sample_rate_hz) or sample_rate_hz <= 0:
        raise ValueError("sample_rate_hz must be finite and positive")
    if not math.isfinite(symbol_duration_s) or symbol_duration_s <= 0:
        raise ValueError("symbol_duration_s must be finite and positive")
    if not math.isfinite(start_search_s) or start_search_s < 0:
        raise ValueError("start_search_s must be finite and nonnegative")
    if not math.isfinite(period_tolerance) or not 0 <= period_tolerance <= 0.10:
        raise ValueError("period_tolerance must be finite and in 0..0.10")
    if not math.isfinite(window_fraction) or not 0 < window_fraction <= 1.0:
        raise ValueError("window_fraction must be finite and in (0, 1]")
    if polarity not in {"either", "positive", "negative"}:
        raise ValueError("polarity must be 'either', 'positive', or 'negative'")
    if values.size < 64 or not np.isfinite(values.real).all() or not np.isfinite(values.imag).all():
        raise ValueError("complex I/Q must contain at least 64 finite samples")

    code = np.fromiter((int(bit) for bit in code_bits), dtype=np.float64)
    centered_code = code - code.mean()
    code_energy = float(np.sum(centered_code * centered_code))
    if code_energy <= 0:
        raise ValueError("code_bits must include both zero and one symbols")

    nominal_period = sample_rate_hz * symbol_duration_s
    minimum_period = nominal_period * (1.0 - period_tolerance)
    maximum_period = nominal_period * (1.0 + period_tolerance)
    if values.size < math.ceil(maximum_period * code.size):
        raise ValueError("capture is too short to contain the complete code")

    maximum_start = min(
        int(math.floor(sample_rate_hz * start_search_s)),
        values.size - math.ceil(maximum_period * code.size),
    )
    starts = np.arange(maximum_start + 1, dtype=np.int64)
    if starts.size == 0:
        raise ValueError("capture does not include the bounded code start-search interval")

    prefix = np.empty(values.size + 1, dtype=np.complex128)
    prefix[0] = 0.0
    np.cumsum(values, out=prefix[1:])
    symbols = np.arange(code.size, dtype=np.float64)[None, :]
    if period_tolerance == 0:
        period_steps = 1
    else:
        period_steps = max(3, int(round(40 * period_tolerance / 0.01)) + 1)
    best: dict[str, Any] | None = None
    for period in np.linspace(minimum_period, maximum_period, period_steps):
        low = np.ceil(
            starts[:, None] + (symbols + (1.0 - window_fraction) / 2.0) * period
        ).astype(np.int64)
        high = np.floor(
            starts[:, None] + (symbols + (1.0 + window_fraction) / 2.0) * period
        ).astype(np.int64) + 1
        high = np.minimum(high, values.size)
        counts = high - low
        if np.any(counts <= 0):
            continue
        levels = (prefix[high] - prefix[low]) / counts
        centered_levels = levels - np.mean(levels, axis=1, keepdims=True)
        observed_energy = np.sum(np.abs(centered_levels) ** 2, axis=1)
        denominator = np.sqrt(observed_energy * code_energy)
        numerator = centered_levels @ centered_code
        correlations = np.divide(
            numerator,
            denominator,
            out=np.zeros_like(numerator),
            where=denominator > 0,
        )
        scores = (np.abs(correlations) if polarity == "either" else
                  correlations.real if polarity == "positive" else -correlations.real)
        row = int(np.argmax(scores))
        correlation = correlations[row]
        candidate = {
            "absolute_correlation": float(abs(correlation)),
            "correlation_magnitude": float(abs(correlation)),
            "signed_correlation": float(correlation.real),
            "search_score": float(scores[row]),
            "complex_correlation_real": float(correlation.real),
            "complex_correlation_imag": float(correlation.imag),
            "fitted_phase_deg": float(np.degrees(np.angle(correlation))),
            "start_sample": int(starts[row]),
            "start_offset_s": float(starts[row] / sample_rate_hz),
            "period_samples": float(period),
            "observed_symbol_duration_s": float(period / sample_rate_hz),
            "observed_symbol_rate_bps": float(sample_rate_hz / period),
            "central_symbol_complex_means": [
                {"i": float(value.real), "q": float(value.imag)}
                for value in levels[row]
            ],
        }
        if best is None or candidate["search_score"] > best["search_score"]:
            best = candidate

    if best is None:
        raise ValueError("no complete central-symbol window fit was available")
    best.update({
        "metric_source": "complex_iq_known_binary_code_central_window",
        "code_bits": code_bits,
        "symbol_count": int(code.size),
        "nominal_symbol_duration_s": float(symbol_duration_s),
        "nominal_samples_per_symbol": float(nominal_period),
        "sample_rate_hz": float(sample_rate_hz),
        "sample_count": int(values.size),
        "capture_duration_s": float(values.size / sample_rate_hz),
        "symbol_window_fraction": float(window_fraction),
        "period_tolerance_fraction": float(period_tolerance),
        "polarity_search": polarity,
        "search_start_s": [0.0, float(maximum_start / sample_rate_hz)],
        "search_period_s": [float(minimum_period / sample_rate_hz),
                            float(maximum_period / sample_rate_hz)],
        "qualification": "SYNTHETIC_SCREEN_REQUIRED",
        "scope": (
            "Phase-invariant normalized correlation against one known fixed binary code. "
            "This detects a code-shaped complex response only; it does not decode arbitrary payloads, "
            "measure calibrated RF amplitude, or prove spectrum/compliance."
        ),
    })
    return best


def analyze_iq_magnitude_code_sequence(
    iq: np.ndarray,
    sample_rate_hz: float,
    code_bits: str = FIXED_VECTOR_PILOT_CODE_BITS,
    *,
    symbol_duration_s: float = FIXED_VECTOR_PILOT_SYMBOL_DURATION_S,
    start_search_s: float = FIXED_VECTOR_PILOT_START_SEARCH_S,
    period_tolerance: float = FIXED_VECTOR_PILOT_PERIOD_TOLERANCE,
    window_fraction: float = COMPLEX_PILOT_WINDOW_FRACTION,
) -> dict[str, Any]:
    """Fit a fixed ASK envelope without assuming a stable residual carrier phase.

    The magnitude operation removes complex phase rotation before the known-code
    timing fit. It also makes the decision polarity-invariant, so this is an
    envelope detector and not a calibrated amplitude or arbitrary-data decoder.
    """
    values = np.asarray(iq, dtype=np.complex128).reshape(-1)
    if not np.isfinite(values.real).all() or not np.isfinite(values.imag).all():
        raise ValueError("complex I/Q must contain only finite samples")
    fit = analyze_complex_code_sequence(
        np.abs(values).astype(np.complex128),
        sample_rate_hz,
        code_bits,
        symbol_duration_s=symbol_duration_s,
        start_search_s=start_search_s,
        period_tolerance=period_tolerance,
        window_fraction=window_fraction,
        polarity="either",
    )
    fit.update({
        "metric_source": "iq_magnitude_envelope_known_binary_code_central_window",
        "input_transform": "absolute complex magnitude before symbol-timing fit",
        "scope": (
            "Phase-rotation-invariant normalized correlation of the complex-I/Q magnitude envelope "
            "against one known fixed ASK code. The absolute score accepts either envelope polarity; "
            "this detects a code-shaped response only and does not measure calibrated RF amplitude, "
            "sensitivity, arbitrary payloads, spectrum, or compliance."
        ),
    })
    return fit


def analyze_e4_code_sequence(
    e4_values: np.ndarray,
    sample_rate_hz: float,
    code_bits: str = FIXED_VECTOR_PILOT_CODE_BITS,
    *,
    symbol_duration_s: float = FIXED_VECTOR_PILOT_SYMBOL_DURATION_S,
    start_search_s: float = FIXED_VECTOR_PILOT_START_SEARCH_S,
    period_tolerance: float = FIXED_VECTOR_PILOT_PERIOD_TOLERANCE,
    window_fraction: float = 0.60,
) -> dict[str, Any]:
    """Fit a known mark-high code to sparse, uncalibrated E4 register values."""
    values = np.asarray(e4_values, dtype=np.float64).reshape(-1)
    if not np.isfinite(values).all():
        raise ValueError("E4 values must be finite")
    fit = analyze_complex_code_sequence(
        values.astype(np.complex128),
        sample_rate_hz,
        code_bits,
        symbol_duration_s=symbol_duration_s,
        start_search_s=start_search_s,
        period_tolerance=period_tolerance,
        window_fraction=window_fraction,
        polarity="positive",
    )
    fit.update({
        "metric_source": "e4_raw_register_known_binary_code_central_window",
        "e4_register_values_unsigned": bool(np.all(values >= 0)),
        "scale": "raw 32-bit estimator register; not calibrated RF power",
        "scope": (
            "Positive normalized correlation of one known mark-high binary code against sparse raw E4 "
            "register values. E4 is undocumented and uncalibrated; this does not measure RF amplitude, "
            "sensitivity, spectrum, frequency accuracy, or compliance."
        ),
    })
    return fit
