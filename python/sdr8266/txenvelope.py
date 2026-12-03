"""Post-process fixed-tone RX captures for coarse burst-envelope evidence.

This reports the ESP8266 IQ_EST complex-envelope behavior only. It is not an RF
power measurement and cannot prove that an internal gate bit maps directly to
physical RF blanking.
"""

from __future__ import annotations

from typing import Any, Sequence

import numpy as np


def _block_geometry(sample_rate_hz: float, block_ms: float) -> tuple[int, float]:
    block_samples = max(1, int(round(sample_rate_hz * block_ms / 1000.0)))
    return block_samples, block_samples * 1000.0 / sample_rate_hz


def rms_envelope(iq: np.ndarray, sample_rate_hz: float,
                 block_ms: float = 1.0) -> np.ndarray:
    """Return non-overlapping complex RMS windows at a requested duration."""
    values = np.asarray(iq, dtype=np.complex128).reshape(-1)
    if values.size == 0 or not np.all(np.isfinite(values)):
        raise ValueError("I/Q must be nonempty and finite")
    if not np.isfinite(sample_rate_hz) or sample_rate_hz <= 0:
        raise ValueError("sample rate must be finite and positive")
    if not np.isfinite(block_ms) or block_ms <= 0:
        raise ValueError("envelope block duration must be finite and positive")
    block_samples, _ = _block_geometry(sample_rate_hz, block_ms)
    complete = values.size // block_samples
    if complete == 0:
        raise ValueError("capture is shorter than one envelope block")
    blocks = values[:complete * block_samples].reshape(complete, block_samples)
    return np.sqrt(np.mean(np.abs(blocks) ** 2, axis=1))


def scalar_mean_envelope(samples: np.ndarray, sample_rate_hz: float,
                         block_ms: float = 1.0) -> np.ndarray:
    """Return non-overlapping scalar means without assigning physical units."""
    values = np.asarray(samples, dtype=np.float64).reshape(-1)
    if values.size == 0 or not np.all(np.isfinite(values)) or np.any(values < 0):
        raise ValueError("scalar samples must be nonempty, finite and nonnegative")
    if not np.isfinite(sample_rate_hz) or sample_rate_hz <= 0:
        raise ValueError("sample rate must be finite and positive")
    if not np.isfinite(block_ms) or block_ms <= 0:
        raise ValueError("envelope block duration must be finite and positive")
    block_samples, _ = _block_geometry(sample_rate_hz, block_ms)
    complete = values.size // block_samples
    if complete == 0:
        raise ValueError("capture is shorter than one envelope block")
    blocks = values[:complete * block_samples].reshape(complete, block_samples)
    return np.mean(blocks, axis=1)


def envelope_segments(envelope: np.ndarray, threshold: float,
                      block_ms: float) -> list[dict[str, float]]:
    """Find contiguous envelope regions above threshold."""
    values = np.asarray(envelope, dtype=np.float64).reshape(-1)
    if values.size == 0 or not np.all(np.isfinite(values)):
        raise ValueError("envelope must be nonempty and finite")
    if not np.isfinite(threshold) or threshold < 0:
        raise ValueError("threshold must be finite and nonnegative")
    if not np.isfinite(block_ms) or block_ms <= 0:
        raise ValueError("block duration must be finite and positive")
    active = values > threshold
    out: list[dict[str, float]] = []
    start: int | None = None
    for index, is_active in enumerate(np.append(active, False)):
        if is_active and start is None:
            start = index
        elif not is_active and start is not None:
            out.append({
                "start_ms": float(start * block_ms),
                "end_ms": float(index * block_ms),
                "duration_ms": float((index - start) * block_ms),
            })
            start = None
    return out


def matches_gate_pattern(segments: Sequence[dict[str, float]], *,
                         pulse_count: int = 4, pulse_ms: float = 10.0,
                         gap_ms: float = 10.0, tolerance_ms: float = 2.0) -> bool:
    """Check whether detected segments resemble a complete fixed pulse train."""
    if pulse_count < 1 or pulse_ms <= 0 or gap_ms < 0 or tolerance_ms < 0:
        raise ValueError("invalid expected pulse pattern")
    if len(segments) != pulse_count:
        return False
    for segment in segments:
        if abs(float(segment["duration_ms"]) - pulse_ms) > tolerance_ms:
            return False
    for left, right in zip(segments, segments[1:]):
        observed_gap = float(right["start_ms"]) - float(left["end_ms"])
        if abs(observed_gap - gap_ms) > tolerance_ms:
            return False
    return True


def analyze_envelope_groups(
    baseline_captures: Sequence[tuple[np.ndarray, dict[str, Any]]],
    active_captures: Sequence[tuple[np.ndarray, dict[str, Any]]],
    *,
    block_ms: float = 1.0,
    threshold_multiplier: float = 3.0,
    pulse_count: int = 4,
    pulse_ms: float = 10.0,
    gap_ms: float = 10.0,
    tolerance_ms: float = 2.0,
) -> dict[str, Any]:
    """Analyze active and baseline captures with one threshold from baselines."""
    if not baseline_captures or not active_captures:
        raise ValueError("at least one baseline and one active capture are required")
    if not np.isfinite(threshold_multiplier) or threshold_multiplier <= 1.0:
        raise ValueError("threshold multiplier must be greater than one")
    all_captures = list(baseline_captures) + list(active_captures)
    sample_rates = [float(metadata["sample_rate_hz"]) for _, metadata in all_captures]
    if not all(np.isfinite(rate) and rate > 0 for rate in sample_rates):
        raise ValueError("every capture requires a finite positive sample rate")
    baseline_envelopes = [rms_envelope(iq, rate, block_ms)
                          for (iq, _), rate in zip(baseline_captures, sample_rates)]
    pooled_baseline = np.concatenate(baseline_envelopes)
    baseline_p99 = float(np.percentile(pooled_baseline, 99.0))
    threshold = baseline_p99 * threshold_multiplier

    def summarize(captures: Sequence[tuple[np.ndarray, dict[str, Any]]],
                  rates: Sequence[float]) -> list[dict[str, Any]]:
        rows = []
        for index, ((iq, metadata), rate) in enumerate(zip(captures, rates), start=1):
            envelope = rms_envelope(iq, rate, block_ms)
            _, effective_block_ms = _block_geometry(rate, block_ms)
            segments = envelope_segments(envelope, threshold, effective_block_ms)
            rows.append({
                "capture_index": index,
                "sample_count": int(np.asarray(iq).size),
                "sample_rate_hz": float(rate),
                "rms_dimensionless": float(np.sqrt(np.mean(np.abs(iq) ** 2))),
                "envelope_block_count": int(envelope.size),
                "effective_block_ms": float(effective_block_ms),
                "envelope_p50_dimensionless": float(np.percentile(envelope, 50.0)),
                "envelope_p99_dimensionless": float(np.percentile(envelope, 99.0)),
                "windows_above_threshold": int(np.count_nonzero(envelope > threshold)),
                "high_segments": segments,
                "matches_expected_gate_pattern": matches_gate_pattern(
                    segments, pulse_count=pulse_count, pulse_ms=pulse_ms,
                    gap_ms=gap_ms, tolerance_ms=tolerance_ms),
                "duration_s": float(np.asarray(iq).size / rate),
                "capture_mode": metadata.get("capture_mode"),
                "claim_class": metadata.get("claim_class"),
            })
        return rows

    baseline_rates = sample_rates[:len(baseline_captures)]
    active_rates = sample_rates[len(baseline_captures):]
    baseline_summary = summarize(baseline_captures, baseline_rates)
    active_summary = summarize(active_captures, active_rates)
    all_match = all(row["matches_expected_gate_pattern"] for row in active_summary)
    same_rate = (max(sample_rates) - min(sample_rates)) <= min(sample_rates) * 1e-6
    return {
        "claim_class": "NATIVE-EXECUTED",
        "input_claim_class": "PHYSICAL",
        "result": "PASS" if all_match else "INCONCLUSIVE",
        "analysis": "non-overlapping complex RMS envelope thresholded relative to radio-off baseline captures",
        "sample_rate_hz": sample_rates[0] if same_rate else None,
        "sample_rate_hz_range": {
            "minimum": float(min(sample_rates)),
            "maximum": float(max(sample_rates)),
        },
        "sample_rates_hz": {
            "baseline": [float(rate) for rate in baseline_rates],
            "active": [float(rate) for rate in active_rates],
        },
        "block_ms": float(block_ms),
        "effective_block_ms_range": {
            "minimum": float(min(row["effective_block_ms"]
                                 for row in baseline_summary + active_summary)),
            "maximum": float(max(row["effective_block_ms"]
                                 for row in baseline_summary + active_summary)),
        },
        "baseline_p99_dimensionless": baseline_p99,
        "threshold_multiplier": float(threshold_multiplier),
        "threshold_dimensionless": threshold,
        "expected_pattern": {
            "pulse_count": int(pulse_count),
            "pulse_ms": float(pulse_ms),
            "gap_ms": float(gap_ms),
            "tolerance_ms": float(tolerance_ms),
        },
        "baseline_captures": baseline_summary,
        "active_captures": active_summary,
        "rf_gate_timing_conclusion": (
            "Estimator envelope resembles the requested pulse pattern. This does not establish "
            "calibrated RF timing or power."
            if all_match else
            "The estimator envelope does not resolve the requested pulse pattern. This is "
            "inconclusive about physical RF gate timing because IQ_EST estimator/AGC response "
            "is not independently characterized."
        ),
        "absolute_rf_measurement": False,
    }


def analyze_e4_envelope_groups(
    baseline_captures: Sequence[tuple[np.ndarray, dict[str, Any]]],
    active_captures: Sequence[tuple[np.ndarray, dict[str, Any]]],
    *,
    block_ms: float = 1.0,
    pulse_count: int = 4,
    pulse_ms: float = 10.0,
    gap_ms: float = 10.0,
    tolerance_ms: float = 2.0,
) -> dict[str, Any]:
    """Describe raw E4-series envelopes relative to paired radio-off baselines."""
    if not baseline_captures or not active_captures:
        raise ValueError("at least one E4 baseline and active capture are required")
    all_captures = list(baseline_captures) + list(active_captures)
    sample_rates = [float(metadata["sample_rate_hz_derived"])
                    for _, metadata in all_captures]
    if not all(np.isfinite(rate) and rate > 0 for rate in sample_rates):
        raise ValueError("every E4 capture requires a finite positive derived sample rate")
    baseline_envelopes = [scalar_mean_envelope(values, rate, block_ms)
                          for (values, _), rate in zip(baseline_captures, sample_rates)]
    pooled_baseline = np.concatenate(baseline_envelopes)
    baseline_p99 = float(np.percentile(pooled_baseline, 99.0))

    def summarize(captures: Sequence[tuple[np.ndarray, dict[str, Any]]],
                  rates: Sequence[float]) -> list[dict[str, Any]]:
        rows = []
        for index, ((values, metadata), rate) in enumerate(zip(captures, rates), start=1):
            raw = np.asarray(values, dtype=np.float64).reshape(-1)
            envelope = scalar_mean_envelope(raw, rate, block_ms)
            block_samples, effective_block_ms = _block_geometry(rate, block_ms)
            segments = envelope_segments(envelope, baseline_p99, effective_block_ms)
            rows.append({
                "capture_index": index,
                "sample_count": int(raw.size),
                "sample_rate_hz_derived": float(rate),
                "raw_p50_uncalibrated": float(np.percentile(raw, 50.0)),
                "raw_p99_uncalibrated": float(np.percentile(raw, 99.0)),
                "envelope_block_count": int(envelope.size),
                "envelope_block_samples": int(block_samples),
                "effective_block_ms": float(effective_block_ms),
                "envelope_p50_uncalibrated": float(np.percentile(envelope, 50.0)),
                "windows_above_baseline_p99": int(
                    np.count_nonzero(envelope > baseline_p99)),
                "high_segments": segments,
                "matches_expected_gate_pattern": matches_gate_pattern(
                    segments, pulse_count=pulse_count, pulse_ms=pulse_ms,
                    gap_ms=gap_ms, tolerance_ms=tolerance_ms),
                "duration_s": float(raw.size / rate),
                "capture_mode": metadata.get("capture_mode"),
                "claim_class": metadata.get("claim_class"),
                "input_file": metadata.get("input_file"),
                "input_sha256": metadata.get("raw_sha256_verified"),
                "sidecar_file": metadata.get("sidecar_file"),
                "sidecar_sha256": metadata.get("sidecar_sha256_verified"),
            })
        return rows

    baseline_rates = sample_rates[:len(baseline_captures)]
    active_rates = sample_rates[len(baseline_captures):]
    baseline_summary = summarize(baseline_captures, baseline_rates)
    active_summary = summarize(active_captures, active_rates)
    all_match = all(row["matches_expected_gate_pattern"] for row in active_summary)
    return {
        "claim_class": "NATIVE-EXECUTED",
        "input_claim_class": "PHYSICAL",
        "result": "PASS" if all_match else "INCONCLUSIVE",
        "analysis": "1 ms mean of raw E4 register samples thresholded at the pooled radio-off baseline 99th percentile",
        "sample_rate_hz_derived": {
            "minimum": float(min(sample_rates)),
            "maximum": float(max(sample_rates)),
            "baseline": [float(rate) for rate in baseline_rates],
            "active": [float(rate) for rate in active_rates],
        },
        "block_ms": float(block_ms),
        "effective_block_ms_range": {
            "minimum": float(min(row["effective_block_ms"]
                                 for row in baseline_summary + active_summary)),
            "maximum": float(max(row["effective_block_ms"]
                                 for row in baseline_summary + active_summary)),
        },
        "baseline_p99_raw_uncalibrated": baseline_p99,
        "expected_pattern": {
            "pulse_count": int(pulse_count),
            "pulse_ms": float(pulse_ms),
            "gap_ms": float(gap_ms),
            "tolerance_ms": float(tolerance_ms),
        },
        "baseline_captures": baseline_summary,
        "active_captures": active_summary,
        "limitations": [
            "E4 values are raw uncalibrated register readings, not RF power.",
            "A resolved estimator envelope does not establish physical RF gate timing.",
        ],
        "absolute_rf_measurement": False,
    }
