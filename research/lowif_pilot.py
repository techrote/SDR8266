"""Synthetic detector screen for the low-IF I/Q-magnitude ASK pilot."""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from sdr8266.pilot import (
    COMPLEX_PILOT_WINDOW_FRACTION,
    FIXED_VECTOR_PILOT_CODE_BITS,
    FIXED_VECTOR_PILOT_PERIOD_TOLERANCE,
    FIXED_VECTOR_PILOT_START_SEARCH_S,
    FIXED_VECTOR_PILOT_SYMBOL_DURATION_S,
    PILOT_PATTERN_BITS,
    analyze_iq_magnitude_code_sequence,
)


SCHEMA = "SDR8266-LOWIF-IQ-ENVELOPE-PILOT-SCREEN-v1"
DEFAULT_SAMPLE_RATE_HZ = 250_000.0 / 256.0
DEFAULT_SAMPLE_COUNT = 4096
ABSOLUTE_CORRELATION_MINIMUM = 0.80
ACTIVE_BASELINE_MARGIN_MINIMUM = 0.20


def _complex_white(rng: np.random.Generator, count: int) -> np.ndarray:
    return (rng.normal(size=count) + 1j * rng.normal(size=count)).astype(np.complex64)


def _unrelated_code(rng: np.random.Generator) -> str:
    target = FIXED_VECTOR_PILOT_CODE_BITS
    complement = "".join("1" if bit == "0" else "0" for bit in target)
    while True:
        positions = rng.choice(len(target), size=len(target) // 2, replace=False)
        bits = np.zeros(len(target), dtype=np.int8)
        bits[positions] = 1
        code = "".join(str(int(bit)) for bit in bits)
        if code not in (target, complement):
            return code


def _source_code(
    rng: np.random.Generator,
    code_bits: str,
    sample_count: int,
    sample_rate_hz: float,
    *,
    start_search_s: float = FIXED_VECTOR_PILOT_START_SEARCH_S,
    period_tolerance: float = FIXED_VECTOR_PILOT_PERIOD_TOLERANCE,
    noise_rms: float = 0.10,
) -> np.ndarray:
    start_s = float(rng.uniform(0.0, start_search_s))
    period_s = FIXED_VECTOR_PILOT_SYMBOL_DURATION_S * float(
        rng.uniform(1.0 - period_tolerance, 1.0 + period_tolerance)
    )
    time_s = np.arange(sample_count, dtype=np.float64) / sample_rate_hz - start_s
    indices = np.floor(time_s / period_s).astype(np.int64)
    inside = (indices >= 0) & (indices < len(code_bits))
    bits = np.fromiter((int(bit) for bit in code_bits), dtype=np.float64)
    # The 0.70/1.00 levels model an arbitrary relative ASK contrast only.
    envelope = np.ones(sample_count, dtype=np.float64)
    envelope[inside] = np.where(bits[indices[inside]] == 1.0, 0.70, 1.00)
    phase = float(rng.uniform(-math.pi, math.pi))
    residual_hz = float(rng.uniform(-0.40 * sample_rate_hz, 0.40 * sample_rate_hz))
    carrier = np.exp(1j * (2.0 * math.pi * residual_hz
                           * np.arange(sample_count, dtype=np.float64) / sample_rate_hz + phase))
    signal = envelope * carrier
    noise = noise_rms * _complex_white(rng, sample_count)
    return (signal + noise).astype(np.complex64)


def _slow_complex_drift(rng: np.random.Generator, count: int) -> np.ndarray:
    knot_count = math.ceil(count / 128) + 1
    knots = rng.normal(size=knot_count) + 1j * rng.normal(size=knot_count)
    x_knots = np.linspace(0.0, count - 1.0, knot_count)
    x = np.arange(count, dtype=np.float64)
    drift = np.interp(x, x_knots, knots.real) + 1j * np.interp(x, x_knots, knots.imag)
    return (drift + 0.25 * _complex_white(rng, count)).astype(np.complex64)


def _tone_plus_noise(rng: np.random.Generator, count: int, sample_rate_hz: float) -> np.ndarray:
    time_s = np.arange(count, dtype=np.float64) / sample_rate_hz
    phase = float(rng.uniform(-math.pi, math.pi))
    tone_hz = float(rng.uniform(-0.40 * sample_rate_hz, 0.40 * sample_rate_hz))
    tone = np.exp(1j * (2.0 * math.pi * tone_hz * time_s + phase))
    return (tone + 0.15 * _complex_white(rng, count)).astype(np.complex64)


def _repeated_short_code() -> str:
    repeats = math.ceil(len(FIXED_VECTOR_PILOT_CODE_BITS) / len(PILOT_PATTERN_BITS))
    return (PILOT_PATTERN_BITS * repeats)[:len(FIXED_VECTOR_PILOT_CODE_BITS)]


def _fit(iq: np.ndarray, sample_rate_hz: float) -> float:
    result = analyze_iq_magnitude_code_sequence(
        iq,
        sample_rate_hz,
        FIXED_VECTOR_PILOT_CODE_BITS,
        start_search_s=FIXED_VECTOR_PILOT_START_SEARCH_S,
        period_tolerance=FIXED_VECTOR_PILOT_PERIOD_TOLERANCE,
        window_fraction=COMPLEX_PILOT_WINDOW_FRACTION,
    )
    return float(result["absolute_correlation"])


def run_lowif_envelope_screen(
    *,
    trials: int = 100,
    seed: int = 8266,
    sample_rate_hz: float = DEFAULT_SAMPLE_RATE_HZ,
    sample_count: int = DEFAULT_SAMPLE_COUNT,
) -> dict[str, Any]:
    """Screen the envelope detector with paired deterministic synthetic controls."""
    if isinstance(trials, bool) or not isinstance(trials, int) or not 1 <= trials <= 10_000:
        raise ValueError("trials must be an integer in 1..10000")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    if not math.isfinite(sample_rate_hz) or sample_rate_hz <= 0:
        raise ValueError("sample rate must be finite and positive")
    if isinstance(sample_count, bool) or not isinstance(sample_count, int) or sample_count < 64:
        raise ValueError("sample count must be an integer of at least 64")
    minimum_samples = math.ceil(
        sample_rate_hz * FIXED_VECTOR_PILOT_SYMBOL_DURATION_S
        * (1.0 + FIXED_VECTOR_PILOT_PERIOD_TOLERANCE)
        * len(FIXED_VECTOR_PILOT_CODE_BITS)
        + sample_rate_hz * FIXED_VECTOR_PILOT_START_SEARCH_S
    )
    if sample_count < minimum_samples:
        raise ValueError(
            f"sample count must be at least {minimum_samples} for the full code and start-search interval"
        )

    case_names = (
        "complex_white_noise",
        "slow_complex_drift",
        "narrowband_tone_plus_noise",
        "unrelated_balanced_31_chip_envelope",
        "repeated_8_chip_envelope",
    )
    null_results: dict[str, Any] = {}
    for case_index, case_name in enumerate(case_names):
        rng = np.random.default_rng(seed + (case_index + 1) * 1009)
        false_positives = 0
        active_scores: list[float] = []
        margins: list[float] = []
        for _ in range(trials):
            baseline = _complex_white(rng, sample_count)
            if case_name == "complex_white_noise":
                active = _complex_white(rng, sample_count)
            elif case_name == "slow_complex_drift":
                active = _slow_complex_drift(rng, sample_count)
            elif case_name == "narrowband_tone_plus_noise":
                active = _tone_plus_noise(rng, sample_count, sample_rate_hz)
            elif case_name == "unrelated_balanced_31_chip_envelope":
                active = _source_code(
                    rng, _unrelated_code(rng), sample_count, sample_rate_hz,
                )
            else:
                active = _source_code(
                    rng, _repeated_short_code(), sample_count, sample_rate_hz,
                )
            baseline_score = _fit(baseline, sample_rate_hz)
            active_score = _fit(active, sample_rate_hz)
            margin = active_score - baseline_score
            false_positives += int(
                active_score >= ABSOLUTE_CORRELATION_MINIMUM
                and margin >= ACTIVE_BASELINE_MARGIN_MINIMUM
            )
            active_scores.append(active_score)
            margins.append(margin)
        null_results[case_name] = {
            "false_positive_count": false_positives,
            "trial_count": trials,
            "false_positive_rate": false_positives / trials,
            "active_absolute_correlation_quantiles": {
                f"p{percentile}": float(np.quantile(active_scores, percentile / 100.0))
                for percentile in (50, 90, 95, 99)
            },
            "active_minus_baseline_correlation_quantiles": {
                f"p{percentile}": float(np.quantile(margins, percentile / 100.0))
                for percentile in (50, 90, 95, 99)
            },
        }

    rng = np.random.default_rng(seed + 9901)
    positive_count = 0
    positive_scores: list[float] = []
    for _ in range(trials):
        baseline_score = _fit(_complex_white(rng, sample_count), sample_rate_hz)
        active_score = _fit(
            _source_code(rng, FIXED_VECTOR_PILOT_CODE_BITS, sample_count, sample_rate_hz),
            sample_rate_hz,
        )
        positive_count += int(
            active_score >= ABSOLUTE_CORRELATION_MINIMUM
            and active_score - baseline_score >= ACTIVE_BASELINE_MARGIN_MINIMUM
        )
        positive_scores.append(active_score)

    no_false_hits = all(
        item["false_positive_count"] == 0 for item in null_results.values()
    )
    screen_result = (
        "PASS" if positive_count == trials and no_false_hits else
        "FAIL" if positive_count < trials else
        "INCONCLUSIVE"
    )

    return {
        "schema": SCHEMA,
        "created_utc": None,
        "result": screen_result,
        "seed": seed,
        "trials_per_case": trials,
        "sample_rate_hz": sample_rate_hz,
        "sample_count": sample_count,
        "capture_duration_s": sample_count / sample_rate_hz,
        "metric": "absolute complex magnitude followed by known-code timing fit",
        "candidate_gate": {
            "absolute_correlation_minimum": ABSOLUTE_CORRELATION_MINIMUM,
            "active_minus_baseline_correlation_minimum": ACTIVE_BASELINE_MARGIN_MINIMUM,
            "start_search_s": [0.0, FIXED_VECTOR_PILOT_START_SEARCH_S],
            "period_tolerance_fraction": FIXED_VECTOR_PILOT_PERIOD_TOLERANCE,
            "symbol_window_fraction": COMPLEX_PILOT_WINDOW_FRACTION,
            "symbol_duration_s": FIXED_VECTOR_PILOT_SYMBOL_DURATION_S,
            "all_pairs_required": True,
        },
        "source_model": {
            "code_bits": FIXED_VECTOR_PILOT_CODE_BITS,
            "symbol_count": len(FIXED_VECTOR_PILOT_CODE_BITS),
            "amplitude_levels": {"mark_relative": 0.70, "space_relative": 1.00},
            "residual_phase_rotation_hz_range": [
                -0.40 * sample_rate_hz, 0.40 * sample_rate_hz,
            ],
            "complex_noise_rms": 0.10,
        },
        "positive_control": {
            "pass_count": positive_count,
            "trial_count": trials,
            "pass_rate": positive_count / trials,
            "active_absolute_correlation_quantiles": {
                f"p{percentile}": float(np.quantile(positive_scores, percentile / 100.0))
                for percentile in (50, 90, 95, 99)
            },
        },
        "negative_controls": null_results,
        "limitations": [
            "Synthetic CF32 controls are output-domain envelope fixtures, not a model of the ESP8266 analog RF chain or the low-IF CIC response.",
            "The 0.70/1.00 envelope levels and noise are arbitrary relative values, not calibrated RF power or sensitivity.",
            "The absolute fit accepts either ASK polarity and detects only this one known 31-chip code.",
            "This screen cannot establish RF amplitude, spectrum, frequency accuracy, range, or compliance.",
        ],
        "physical_claim": "NONE_SYNTHETIC_QUALIFICATION_ONLY",
    }
