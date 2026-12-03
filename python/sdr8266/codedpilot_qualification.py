"""Seeded controls for a fixed long-code complex-I/Q detector."""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from .pilot import (
    FIXED_VECTOR_PILOT_CODE_BITS,
    FIXED_VECTOR_PILOT_PERIOD_TOLERANCE,
    FIXED_VECTOR_PILOT_SYMBOL_DURATION_S,
    FIXED_VECTOR_PILOT_START_SEARCH_S,
    PILOT_PATTERNS,
    PILOT_START_SEARCH_S,
    analyze_e4_code_sequence,
    analyze_complex_code_sequence,
)


SCHEMA = "SDR8266-LONG-CODE-PILOT-SCREEN-v1"
DEFAULT_SAMPLE_RATE_HZ = 583.0
DEFAULT_SAMPLE_COUNT = 4096
DEFAULT_TRIALS = 500
DEFAULT_SEED = 8266
E4_DEFAULT_SAMPLE_RATE_HZ = 145.5
E4_DEFAULT_SAMPLE_COUNT = 1024
E4_SYMBOL_WINDOW_FRACTION = 0.60
E4_SIGNED_CORRELATION_MINIMUM = 0.80
E4_ACTIVE_BASELINE_MARGIN_MINIMUM = 0.20
ABSOLUTE_CORRELATION_MINIMUM = 0.80
ACTIVE_BASELINE_MARGIN_MINIMUM = 0.20


def _white(rng: np.random.Generator, count: int) -> np.ndarray:
    return (rng.normal(size=count) + 1j * rng.normal(size=count)).astype(np.complex64)


def _slow_drift(rng: np.random.Generator, count: int) -> np.ndarray:
    knots = (rng.normal(size=math.ceil(count / 64) + 1)
             + 1j * rng.normal(size=math.ceil(count / 64) + 1)).astype(np.complex64)
    return (np.repeat(knots, 64)[:count] + 0.15 * _white(rng, count)).astype(np.complex64)


def _tone_noise(rng: np.random.Generator, count: int, sample_rate_hz: float) -> np.ndarray:
    time_s = np.arange(count, dtype=np.float64) / sample_rate_hz
    phase = float(rng.uniform(-math.pi, math.pi))
    tone = np.exp(1j * (2.0 * math.pi * 37.0 * time_s + phase))
    return (tone + 0.25 * _white(rng, count)).astype(np.complex64)


def _random_code(rng: np.random.Generator) -> str:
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
) -> np.ndarray:
    start_s = float(rng.uniform(0.0, 0.018))
    period_s = FIXED_VECTOR_PILOT_SYMBOL_DURATION_S * float(
        rng.uniform(1.0 - FIXED_VECTOR_PILOT_PERIOD_TOLERANCE,
                    1.0 + FIXED_VECTOR_PILOT_PERIOD_TOLERANCE)
    )
    phase = float(rng.uniform(-math.pi, math.pi))
    time_s = np.arange(sample_count, dtype=np.float64) / sample_rate_hz - start_s
    index = np.floor(time_s / period_s).astype(np.int64)
    inside = (index >= 0) & (index < len(code_bits))
    signal = np.zeros(sample_count, dtype=np.complex64)
    code = np.fromiter((int(bit) for bit in code_bits), dtype=np.float64)
    signal[inside] = (2.0 * code[index[inside]] - 1.0) * np.exp(1j * phase)
    return (signal + 0.2 * _white(rng, sample_count)).astype(np.complex64)


def _short_code_repeated(rng: np.random.Generator, sample_count: int, sample_rate_hz: float) -> np.ndarray:
    short_bits = next(iter(PILOT_PATTERNS))
    repeated = (short_bits * math.ceil(len(FIXED_VECTOR_PILOT_CODE_BITS) / len(short_bits)))[:
        len(FIXED_VECTOR_PILOT_CODE_BITS)
    ]
    return _source_code(rng, repeated, sample_count, sample_rate_hz)


def _passes(baseline: np.ndarray, active: np.ndarray, sample_rate_hz: float) -> tuple[bool, float, float, float]:
    baseline_fit = analyze_complex_code_sequence(baseline, sample_rate_hz)
    active_fit = analyze_complex_code_sequence(active, sample_rate_hz)
    active_score = float(active_fit["absolute_correlation"])
    baseline_score = float(baseline_fit["absolute_correlation"])
    margin = active_score - baseline_score
    passed = (
        active_score >= ABSOLUTE_CORRELATION_MINIMUM
        and margin >= ACTIVE_BASELINE_MARGIN_MINIMUM
    )
    return passed, active_score, baseline_score, margin


def run_long_code_screen(
    *,
    trials: int = DEFAULT_TRIALS,
    seed: int = DEFAULT_SEED,
    sample_rate_hz: float = DEFAULT_SAMPLE_RATE_HZ,
    sample_count: int = DEFAULT_SAMPLE_COUNT,
) -> dict[str, Any]:
    """Evaluate one fixed 31-chip detector against seeded paired controls."""
    if isinstance(trials, bool) or not isinstance(trials, int) or not 1 <= trials <= 10000:
        raise ValueError("trials must be an integer in 1..10000")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    if not math.isfinite(sample_rate_hz) or sample_rate_hz <= 0:
        raise ValueError("sample_rate_hz must be finite and positive")
    if isinstance(sample_count, bool) or not isinstance(sample_count, int) or sample_count < 64:
        raise ValueError("sample_count must be an integer of at least 64")
    minimum_count = math.ceil(
        sample_rate_hz * FIXED_VECTOR_PILOT_SYMBOL_DURATION_S
        * (1.0 + FIXED_VECTOR_PILOT_PERIOD_TOLERANCE)
        * len(FIXED_VECTOR_PILOT_CODE_BITS)
    )
    if sample_count < minimum_count:
        raise ValueError(f"sample_count must be at least {minimum_count} for the complete code")

    class_specs = (
        ("complex_white_noise", 101),
        ("slow_complex_drift", 211),
        ("tone_plus_noise", 307),
        ("unrelated_balanced_31_chip_code", 401),
        ("repeated_8_chip_pilot", 503),
    )
    negative_results: dict[str, dict[str, Any]] = {}
    for class_name, class_seed in class_specs:
        rng = np.random.default_rng(seed + class_seed)
        false_count = 0
        active_scores: list[float] = []
        baseline_scores: list[float] = []
        margins: list[float] = []
        for _ in range(trials):
            if class_name in ("complex_white_noise", "slow_complex_drift", "tone_plus_noise"):
                generator = {
                    "complex_white_noise": lambda: _white(rng, sample_count),
                    "slow_complex_drift": lambda: _slow_drift(rng, sample_count),
                    "tone_plus_noise": lambda: _tone_noise(rng, sample_count, sample_rate_hz),
                }[class_name]
                baseline, active = generator(), generator()
            elif class_name == "unrelated_balanced_31_chip_code":
                baseline = _white(rng, sample_count)
                active = _source_code(rng, _random_code(rng), sample_count, sample_rate_hz)
            else:
                baseline = _white(rng, sample_count)
                active = _short_code_repeated(rng, sample_count, sample_rate_hz)

            passed, active_score, baseline_score, margin = _passes(
                baseline, active, sample_rate_hz,
            )
            false_count += int(passed)
            active_scores.append(active_score)
            baseline_scores.append(baseline_score)
            margins.append(margin)
        negative_results[class_name] = {
            "false_positive_count": false_count,
            "trial_count": trials,
            "false_positive_rate": false_count / trials,
            "active_score_quantiles": {
                f"p{percentile}": float(np.quantile(active_scores, percentile / 100.0))
                for percentile in (50, 90, 95, 99)
            },
            "active_minus_baseline_quantiles": {
                f"p{percentile}": float(np.quantile(margins, percentile / 100.0))
                for percentile in (50, 90, 95, 99)
            },
        }

    positive_rng = np.random.default_rng(seed + 809)
    positive_count = 0
    positive_scores: list[float] = []
    for _ in range(trials):
        baseline = _white(positive_rng, sample_count)
        active = _source_code(
            positive_rng,
            FIXED_VECTOR_PILOT_CODE_BITS,
            sample_count,
            sample_rate_hz,
        )
        passed, active_score, _, _ = _passes(baseline, active, sample_rate_hz)
        positive_count += int(passed)
        positive_scores.append(active_score)

    bits = np.fromiter((int(bit) for bit in FIXED_VECTOR_PILOT_CODE_BITS), dtype=np.int64)
    bipolar = 2 * bits - 1
    periodic_autocorrelation = [
        int(np.dot(bipolar, np.roll(bipolar, shift)))
        for shift in range(1, len(bits))
    ]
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
            "all_conditions_required": True,
            "start_search_s": [0.0, PILOT_START_SEARCH_S],
            "symbol_duration_s": FIXED_VECTOR_PILOT_SYMBOL_DURATION_S,
            "period_tolerance_fraction": FIXED_VECTOR_PILOT_PERIOD_TOLERANCE,
            "symbol_window_fraction": 0.40,
        },
        "fixed_code": {
            "bits": FIXED_VECTOR_PILOT_CODE_BITS,
            "symbol_count": len(bits),
            "ones": int(bits.sum()),
            "zeros": int(len(bits) - bits.sum()),
            "periodic_bipolar_autocorrelation_nonzero_lags": sorted(set(periodic_autocorrelation)),
        },
        "positive_control": {
            "disposition": "IDEAL_SYNTHETIC_ONLY",
            "pass_count": positive_count,
            "trial_count": trials,
            "pass_rate": positive_count / trials,
            "active_score_quantiles": {
                f"p{percentile}": float(np.quantile(positive_scores, percentile / 100.0))
                for percentile in (50, 90, 95, 99)
            },
        },
        "negative_controls": negative_results,
        "limitations": [
            "Synthetic samples are not calibrated models of ESP8266 PHY, IQ_EST, AGC, or band noise.",
            "The screen evaluates only one fixed known code, not arbitrary payload decoding.",
            "The result cannot establish RF amplitude, sensitivity, frequency accuracy, spectrum, or compliance.",
        ],
        "physical_claim": "NONE_SYNTHETIC_QUALIFICATION_ONLY",
    }


def _e4_white(rng: np.random.Generator, count: int) -> np.ndarray:
    return (25_000_000.0 + 1_000_000.0 * rng.normal(size=count)).astype(np.float64)


def _e4_source(
    rng: np.random.Generator,
    code_bits: str,
    sample_count: int,
    sample_rate_hz: float,
    *,
    noise_scale: float = 750_000.0,
    period_tolerance: float = FIXED_VECTOR_PILOT_PERIOD_TOLERANCE,
) -> np.ndarray:
    start_s = float(rng.uniform(0.0, 0.018))
    period_s = FIXED_VECTOR_PILOT_SYMBOL_DURATION_S * float(
        rng.uniform(1.0 - period_tolerance, 1.0 + period_tolerance)
    )
    time_s = np.arange(sample_count, dtype=np.float64) / sample_rate_hz - start_s
    index = np.floor(time_s / period_s).astype(np.int64)
    inside = (index >= 0) & (index < len(code_bits))
    signal = np.zeros(sample_count, dtype=np.float64)
    code = np.fromiter((int(bit) for bit in code_bits), dtype=np.float64)
    signal[inside] = (2.0 * code[index[inside]] - 1.0) * 500_000.0
    return (25_000_000.0 + signal
            + noise_scale * rng.normal(size=sample_count)).astype(np.float64)


def _e4_null(rng: np.random.Generator, case: str, count: int,
             sample_rate_hz: float,
             period_tolerance: float = FIXED_VECTOR_PILOT_PERIOD_TOLERANCE) -> np.ndarray:
    if case == "register_white_noise":
        return _e4_white(rng, count)
    if case == "slow_register_drift":
        knots = (25_000_000.0 + 1_000_000.0
                 * rng.normal(size=math.ceil(count / 64) + 1))
        return (np.repeat(knots, 64)[:count]
                + 150_000.0 * rng.normal(size=count))
    if case == "sinusoidal_register_interference":
        time_s = np.arange(count, dtype=np.float64) / sample_rate_hz
        phase = float(rng.uniform(-math.pi, math.pi))
        return (25_000_000.0 + 1_000_000.0
                * np.sin(2.0 * math.pi * 21.7 * time_s + phase)
                + 250_000.0 * rng.normal(size=count))
    if case == "unrelated_balanced_code":
        target = FIXED_VECTOR_PILOT_CODE_BITS
        complement = "".join("1" if bit == "0" else "0" for bit in target)
        while True:
            positions = rng.choice(len(target), size=len(target) // 2, replace=False)
            bits = np.zeros(len(target), dtype=np.int8)
            bits[positions] = 1
            code = "".join(str(int(bit)) for bit in bits)
            if code not in (target, complement):
                return _e4_source(
                    rng, code, count, sample_rate_hz, noise_scale=600_000.0,
                    period_tolerance=period_tolerance,
                )
    if case == "repeated_8_chip_pilot":
        short_bits = next(iter(PILOT_PATTERNS))
        repeated = (short_bits * math.ceil(len(FIXED_VECTOR_PILOT_CODE_BITS) / len(short_bits)))[
            :len(FIXED_VECTOR_PILOT_CODE_BITS)
        ]
        return _e4_source(
            rng, repeated, count, sample_rate_hz, noise_scale=600_000.0,
            period_tolerance=period_tolerance,
        )
    if case == "complemented_target_code":
        complement = "".join(
            "1" if bit == "0" else "0" for bit in FIXED_VECTOR_PILOT_CODE_BITS
        )
        return _e4_source(
            rng, complement, count, sample_rate_hz, noise_scale=300_000.0,
            period_tolerance=period_tolerance,
        )
    raise ValueError(f"unknown E4 null case {case!r}")


def _e4_pair_passes(
    baseline: np.ndarray,
    active: np.ndarray,
    sample_rate_hz: float,
    period_tolerance: float = FIXED_VECTOR_PILOT_PERIOD_TOLERANCE,
) -> tuple[bool, float, float, float]:
    baseline_fit = analyze_e4_code_sequence(
        baseline, sample_rate_hz,
        period_tolerance=period_tolerance,
        window_fraction=E4_SYMBOL_WINDOW_FRACTION,
    )
    active_fit = analyze_e4_code_sequence(
        active, sample_rate_hz,
        period_tolerance=period_tolerance,
        window_fraction=E4_SYMBOL_WINDOW_FRACTION,
    )
    active_score = float(active_fit["signed_correlation"])
    baseline_score = float(baseline_fit["signed_correlation"])
    margin = active_score - baseline_score
    return (
        active_score >= E4_SIGNED_CORRELATION_MINIMUM
        and margin >= E4_ACTIVE_BASELINE_MARGIN_MINIMUM,
        active_score,
        baseline_score,
        margin,
    )


def run_e4_long_code_screen(
    *,
    trials: int = DEFAULT_TRIALS,
    seed: int = DEFAULT_SEED,
    sample_rate_hz: float = E4_DEFAULT_SAMPLE_RATE_HZ,
    sample_count: int = E4_DEFAULT_SAMPLE_COUNT,
    period_tolerance: float = FIXED_VECTOR_PILOT_PERIOD_TOLERANCE,
) -> dict[str, Any]:
    """Qualify the signed mark-high detector against seeded scalar E4-like controls."""
    if isinstance(trials, bool) or not isinstance(trials, int) or not 1 <= trials <= 10000:
        raise ValueError("trials must be an integer in 1..10000")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    if not math.isfinite(sample_rate_hz) or sample_rate_hz <= 0:
        raise ValueError("sample_rate_hz must be finite and positive")
    if isinstance(sample_count, bool) or not isinstance(sample_count, int) or sample_count < 64:
        raise ValueError("sample_count must be an integer of at least 64")
    if (isinstance(period_tolerance, bool)
            or not isinstance(period_tolerance, (int, float))
            or not math.isfinite(period_tolerance)
            or not 0 <= period_tolerance <= 0.10):
        raise ValueError("period_tolerance must be finite and in 0..0.10")
    minimum_count = math.ceil(
        sample_rate_hz * FIXED_VECTOR_PILOT_SYMBOL_DURATION_S
        * (1.0 + period_tolerance)
        * len(FIXED_VECTOR_PILOT_CODE_BITS)
    )
    if sample_count < minimum_count:
        raise ValueError(f"sample_count must be at least {minimum_count} for the complete code")

    cases = (
        "register_white_noise",
        "slow_register_drift",
        "sinusoidal_register_interference",
        "unrelated_balanced_code",
        "repeated_8_chip_pilot",
        "complemented_target_code",
    )
    negative_results: dict[str, dict[str, Any]] = {}
    for case_index, case in enumerate(cases):
        rng = np.random.default_rng(seed + 1009 * (case_index + 1))
        false_count = 0
        active_scores: list[float] = []
        margins: list[float] = []
        for _ in range(trials):
            baseline = _e4_white(rng, sample_count)
            active = _e4_null(
                rng, case, sample_count, sample_rate_hz, period_tolerance,
            )
            passed, active_score, baseline_score, margin = _e4_pair_passes(
                baseline, active, sample_rate_hz, period_tolerance,
            )
            false_count += int(passed)
            active_scores.append(active_score)
            margins.append(margin)
        negative_results[case] = {
            "false_positive_count": false_count,
            "trial_count": trials,
            "false_positive_rate": false_count / trials,
            "active_signed_correlation_quantiles": {
                f"p{percentile}": float(np.quantile(active_scores, percentile / 100.0))
                for percentile in (50, 90, 95, 99)
            },
            "active_minus_baseline_signed_correlation_quantiles": {
                f"p{percentile}": float(np.quantile(margins, percentile / 100.0))
                for percentile in (50, 90, 95, 99)
            },
        }

    positive_rng = np.random.default_rng(seed + 9901)
    positive_count = 0
    positive_scores: list[float] = []
    for _ in range(trials):
        baseline = _e4_white(positive_rng, sample_count)
        active = _e4_source(
            positive_rng, FIXED_VECTOR_PILOT_CODE_BITS,
            sample_count, sample_rate_hz, period_tolerance=period_tolerance,
        )
        passed, active_score, _, _ = _e4_pair_passes(
            baseline, active, sample_rate_hz, period_tolerance,
        )
        positive_count += int(passed)
        positive_scores.append(active_score)

    return {
        "schema": "SDR8266-E4-LONG-CODE-PILOT-SCREEN-v1",
        "created_utc": None,
        "seed": seed,
        "trials_per_case": trials,
        "sample_count": sample_count,
        "sample_rate_hz": sample_rate_hz,
        "fixed_code_bits": FIXED_VECTOR_PILOT_CODE_BITS,
        "symbol_duration_s": FIXED_VECTOR_PILOT_SYMBOL_DURATION_S,
        "symbol_window_fraction": E4_SYMBOL_WINDOW_FRACTION,
        "correlation_polarity": "mark-high-positive",
        "candidate_gate": {
            "signed_correlation_minimum": E4_SIGNED_CORRELATION_MINIMUM,
            "active_minus_baseline_signed_correlation_minimum": E4_ACTIVE_BASELINE_MARGIN_MINIMUM,
            "start_search_s": [0.0, FIXED_VECTOR_PILOT_START_SEARCH_S],
            "period_tolerance_fraction": period_tolerance,
            "all_pairs_required": True,
        },
        "positive_control": {
            "pass_count": positive_count,
            "trial_count": trials,
            "pass_rate": positive_count / trials,
            "active_signed_correlation_quantiles": {
                f"p{percentile}": float(np.quantile(positive_scores, percentile / 100.0))
                for percentile in (50, 90, 95, 99)
            },
        },
        "negative_controls": negative_results,
        "limitations": [
            "Scalar synthetic controls are not a calibrated model of ESP8266 IQ_EST or E4 hardware behavior.",
            "E4 is undocumented and uncalibrated; this method cannot measure RF power, sensitivity, spectrum, or compliance.",
            "The detector tests one known fixed code and does not decode arbitrary payloads.",
        ],
        "physical_claim": "NONE_SYNTHETIC_QUALIFICATION_ONLY",
    }
