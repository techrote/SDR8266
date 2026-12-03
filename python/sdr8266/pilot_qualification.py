"""Deterministic synthetic controls for the exploratory complex pilot fit."""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from .pilot import (
    PILOT_PATTERNS,
    PILOT_PERIOD_TOLERANCE,
    PILOT_START_SEARCH_S,
    PILOT_SYMBOL_DURATION_S,
    analyze_fixed_complex_envelope_pilot,
)


SCHEMA = "SDR8266-PILOT-VECTOR-NULL-SCREEN-v1"
DEFAULT_SAMPLE_RATE_HZ = 583.0
DEFAULT_SAMPLE_COUNT = 4096
DEFAULT_TRIALS = 150
DEFAULT_SEED = 8266
ABSOLUTE_CORRELATION_MINIMUM = 0.80
ACTIVE_BASELINE_MARGIN_MINIMUM = 0.20
EXPECTED_ALTERNATIVE_MARGIN_MINIMUM = 0.20


def _complex_white_noise(rng: np.random.Generator, count: int) -> np.ndarray:
    return (rng.normal(size=count) + 1j * rng.normal(size=count)).astype(np.complex64)


def _slow_complex_drift(rng: np.random.Generator, count: int) -> np.ndarray:
    """Generate block-correlated complex drift plus a small white component."""
    knot_count = math.ceil(count / 64) + 1
    knots = (rng.normal(size=knot_count) + 1j * rng.normal(size=knot_count)).astype(np.complex64)
    drift = np.repeat(knots, 64)[:count]
    white = _complex_white_noise(rng, count)
    return (drift + 0.15 * white).astype(np.complex64)


def _tone_plus_noise(
    rng: np.random.Generator,
    count: int,
    sample_rate_hz: float,
) -> np.ndarray:
    phase = float(rng.uniform(-math.pi, math.pi))
    time_s = np.arange(count, dtype=np.float64) / sample_rate_hz
    tone = np.exp(1j * (2.0 * math.pi * 37.0 * time_s + phase))
    return (tone + 0.25 * _complex_white_noise(rng, count)).astype(np.complex64)


def _random_nonpilot_bits(rng: np.random.Generator) -> np.ndarray:
    reviewed = {
        tuple(int(bit) for bit in bits)
        for code in PILOT_PATTERNS
        for bits in (code, code[::-1])
    }
    while True:
        bits = rng.integers(0, 2, 8, dtype=np.int8)
        if tuple(int(bit) for bit in bits) not in reviewed and bits.any() and not bits.all():
            return bits


def _unrelated_eight_state_ask(
    rng: np.random.Generator,
    count: int,
    sample_rate_hz: float,
) -> np.ndarray:
    """Produce a source-present negative with an unreviewed 8-state code."""
    bits = _random_nonpilot_bits(rng)
    start = float(rng.uniform(0.0, 0.018))
    period = PILOT_SYMBOL_DURATION_S * float(rng.uniform(0.99, 1.01))
    time_s = np.arange(count, dtype=np.float64) / sample_rate_hz - start
    indices = np.floor(time_s / period).astype(np.int64)
    inside = (indices >= 0) & (indices < bits.size)
    signal = np.zeros(count, dtype=np.complex64)
    phase = float(rng.uniform(-math.pi, math.pi))
    signal[inside] = (2.0 * bits[indices[inside]] - 1.0) * np.exp(1j * phase)
    return (signal + 0.2 * _complex_white_noise(rng, count)).astype(np.complex64)


def _positive_pilot(
    rng: np.random.Generator,
    bits: str,
    count: int,
    sample_rate_hz: float,
) -> np.ndarray:
    pattern = np.asarray([int(bit) for bit in bits], dtype=np.float64)
    start = float(rng.uniform(0.0, 0.018))
    period = PILOT_SYMBOL_DURATION_S * float(rng.uniform(0.99, 1.01))
    phase = float(rng.uniform(-math.pi, math.pi))
    gain = 1.5 * np.exp(1j * phase)
    time_s = np.arange(count, dtype=np.float64) / sample_rate_hz - start
    indices = np.floor(time_s / period).astype(np.int64)
    inside = (indices >= 0) & (indices < pattern.size)
    signal = np.zeros(count, dtype=np.complex64)
    signal[inside] = gain * pattern[indices[inside]]
    return (signal + 0.35 * _complex_white_noise(rng, count)).astype(np.complex64)


def _analyze_pair(
    baseline: np.ndarray,
    active: np.ndarray,
    sample_rate_hz: float,
    start_search_s: float,
    period_tolerance: float,
) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for bits in PILOT_PATTERNS:
        active_fit = analyze_fixed_complex_envelope_pilot(
            active,
            sample_rate_hz,
            bits,
            start_search_s=start_search_s,
            period_tolerance=period_tolerance,
        )
        baseline_fit = analyze_fixed_complex_envelope_pilot(
            baseline,
            sample_rate_hz,
            bits,
            start_search_s=start_search_s,
            period_tolerance=period_tolerance,
        )
        active_score = float(active_fit["absolute_correlation"])
        baseline_score = float(baseline_fit["absolute_correlation"])
        alternative_score = float(active_fit["same_timing_alternative_absolute_correlation"])
        baseline_margin = active_score - baseline_score
        alternative_margin = active_score - alternative_score
        passed = (
            active_score >= ABSOLUTE_CORRELATION_MINIMUM
            and baseline_margin >= ACTIVE_BASELINE_MARGIN_MINIMUM
            and alternative_margin >= EXPECTED_ALTERNATIVE_MARGIN_MINIMUM
        )
        result[bits] = {
            "active_absolute_correlation": active_score,
            "baseline_absolute_correlation": baseline_score,
            "active_minus_baseline_correlation": baseline_margin,
            "active_alternative_pattern_correlation": alternative_score,
            "active_minus_alternative_pattern_correlation": alternative_margin,
            "active_period_samples": float(active_fit["period_samples"]),
            "active_start_sample": int(active_fit["start_sample"]),
            "passes_existing_margin_gate": bool(passed),
        }
    return result


def run_vector_null_screen(
    *,
    trials: int = DEFAULT_TRIALS,
    seed: int = DEFAULT_SEED,
    sample_rate_hz: float = DEFAULT_SAMPLE_RATE_HZ,
    sample_count: int = DEFAULT_SAMPLE_COUNT,
    start_search_s: float = PILOT_START_SEARCH_S,
    period_tolerance: float = PILOT_PERIOD_TOLERANCE,
) -> dict[str, Any]:
    """Run seeded positive and negative screens without making RF claims.

    A trial is a matched baseline/active pair. The existing 0.80 absolute,
    0.20 active-over-baseline, and 0.20 expected-over-alternative thresholds
    are applied unchanged so the output measures their synthetic false-hit
    behavior rather than tuning a new threshold after observing physical data.
    """
    if isinstance(trials, bool) or not isinstance(trials, int) or not 1 <= trials <= 10000:
        raise ValueError("trials must be an integer in 1..10000")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    if not math.isfinite(sample_rate_hz) or sample_rate_hz <= 0:
        raise ValueError("sample_rate_hz must be finite and positive")
    if isinstance(sample_count, bool) or not isinstance(sample_count, int) or sample_count < 64:
        raise ValueError("sample_count must be an integer of at least 64")
    if not math.isfinite(start_search_s) or start_search_s < 0:
        raise ValueError("start_search_s must be finite and nonnegative")
    if not math.isfinite(period_tolerance) or not 0 <= period_tolerance <= 0.10:
        raise ValueError("period_tolerance must be finite and in 0..0.10")

    class_specs = (
        ("complex_white_noise", 101),
        ("slow_complex_drift", 211),
        ("tone_plus_noise", 307),
        ("unrelated_eight_state_ask", 401),
    )
    false_hits: dict[str, dict[str, int]] = {
        name: {bits: 0 for bits in PILOT_PATTERNS} for name, _ in class_specs
    }
    false_any_pattern: dict[str, int] = {name: 0 for name, _ in class_specs}
    maximum_scores: dict[str, dict[str, list[float]]] = {
        name: {bits: [] for bits in PILOT_PATTERNS} for name, _ in class_specs
    }

    for class_name, class_seed in class_specs:
        rng = np.random.default_rng(seed + class_seed)
        for _ in range(trials):
            if class_name == "complex_white_noise":
                baseline = _complex_white_noise(rng, sample_count)
                active = _complex_white_noise(rng, sample_count)
            elif class_name == "slow_complex_drift":
                baseline = _slow_complex_drift(rng, sample_count)
                active = _slow_complex_drift(rng, sample_count)
            elif class_name == "tone_plus_noise":
                baseline = _tone_plus_noise(rng, sample_count, sample_rate_hz)
                active = _tone_plus_noise(rng, sample_count, sample_rate_hz)
            else:
                baseline = _complex_white_noise(rng, sample_count)
                active = _unrelated_eight_state_ask(rng, sample_count, sample_rate_hz)

            scores = _analyze_pair(
                baseline, active, sample_rate_hz, start_search_s, period_tolerance,
            )
            any_pattern = False
            for bits, metrics in scores.items():
                maximum_scores[class_name][bits].append(
                    metrics["active_absolute_correlation"]
                )
                if metrics["passes_existing_margin_gate"]:
                    false_hits[class_name][bits] += 1
                    any_pattern = True
            false_any_pattern[class_name] += int(any_pattern)

    positive_rng = np.random.default_rng(seed + 809)
    positive: dict[str, dict[str, int]] = {
        bits: {"pass_count": 0, "trial_count": trials} for bits in PILOT_PATTERNS
    }
    for bits in PILOT_PATTERNS:
        for _ in range(trials):
            baseline = _complex_white_noise(positive_rng, sample_count)
            active = _positive_pilot(positive_rng, bits, sample_count, sample_rate_hz)
            metrics = _analyze_pair(
                baseline, active, sample_rate_hz, start_search_s, period_tolerance,
            )[bits]
            positive[bits]["pass_count"] += int(metrics["passes_existing_margin_gate"])

    negative_results = {}
    for class_name, _ in class_specs:
        per_pattern = {}
        for bits in PILOT_PATTERNS:
            scores = np.asarray(maximum_scores[class_name][bits], dtype=np.float64)
            per_pattern[bits] = {
                "false_positive_count": false_hits[class_name][bits],
                "trial_count": trials,
                "false_positive_rate": false_hits[class_name][bits] / trials,
                "active_score_quantiles": {
                    f"p{percentile}": float(np.quantile(scores, percentile / 100.0))
                    for percentile in (50, 90, 95, 99)
                },
            }
        negative_results[class_name] = {
            "false_any_pattern_count": false_any_pattern[class_name],
            "trial_count": trials,
            "false_any_pattern_rate": false_any_pattern[class_name] / trials,
            "by_expected_pattern": per_pattern,
        }

    return {
        "schema": SCHEMA,
        "created_utc": None,
        "seed": seed,
        "trials_per_case": trials,
        "sample_count": sample_count,
        "sample_rate_hz": sample_rate_hz,
        "candidate_gate": {
            "absolute_correlation_minimum": ABSOLUTE_CORRELATION_MINIMUM,
            "active_minus_baseline_correlation_minimum": ACTIVE_BASELINE_MARGIN_MINIMUM,
            "active_minus_alternative_pattern_correlation_minimum": EXPECTED_ALTERNATIVE_MARGIN_MINIMUM,
            "all_conditions_required": True,
            "timing_search_start_s": [0.0, start_search_s],
            "period_tolerance_fraction": period_tolerance,
        },
        "positive_controls": {
            "disposition": "IDEAL_SYNTHETIC_ONLY",
            "by_pattern": {
                bits: {
                    **counts,
                    "pass_rate": counts["pass_count"] / trials,
                }
                for bits, counts in positive.items()
            },
        },
        "negative_controls": negative_results,
        "model_limitations": [
            "These NumPy-generated fixtures are not calibrated models of the ESP8266 PHY or estimator.",
            "The negative classes are stress cases, not a probability model of the 2.4 GHz band.",
            "Synthetic hit rates cannot establish physical sensitivity, selectivity, spectrum, or compliance.",
            "The physical fixed-gain 11001100 result is retained separately in the cited raw capture receipts.",
        ],
        "physical_claim": "NONE_SYNTHETIC_QUALIFICATION_ONLY",
    }
