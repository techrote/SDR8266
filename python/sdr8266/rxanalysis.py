"""Reproducible descriptive analysis for raw ESP8266 IQ_EST E4 sidecars."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any

import numpy as np


def _periodicity(values: np.ndarray, sample_rate_hz: float,
                 period_min_s: float, period_max_s: float) -> dict[str, Any]:
    if sample_rate_hz <= 0 or period_min_s <= 0 or period_max_s <= period_min_s:
        raise ValueError("sample rate and period bounds must be positive and ordered")
    series = np.asarray(values, dtype=np.float64)
    if series.ndim != 1 or series.size < 3 or not np.all(np.isfinite(series)):
        raise ValueError("E4 input must be a finite one-dimensional series")
    if np.any(series < 0):
        raise ValueError("raw E4 u32 values cannot be negative")
    transformed = np.log1p(series)
    if np.ptp(transformed) <= np.finfo(np.float64).eps * max(1.0, abs(float(np.mean(transformed)))):
        raise ValueError("E4 series is constant after log1p transform")
    transformed -= np.mean(transformed)
    energy = float(np.dot(transformed, transformed))
    if energy <= 0:
        raise ValueError("E4 series is constant after log1p transform")

    min_lag = max(1, math.ceil(sample_rate_hz * period_min_s))
    max_lag = min(series.size - 1, math.floor(sample_rate_hz * period_max_s))
    if max_lag < min_lag:
        raise ValueError("E4 series is too short for the requested period range")
    lags = np.arange(min_lag, max_lag + 1, dtype=np.int64)
    correlation = np.asarray([
        np.dot(transformed[:-int(lag)], transformed[int(lag):]) / energy
        for lag in lags
    ])
    peak = int(np.argmax(correlation))
    lag = int(lags[peak])
    return {
        "period_min_s": period_min_s,
        "period_max_s": period_max_s,
        "best_lag_samples": lag,
        "best_period_s": float(lag / sample_rate_hz),
        "best_frequency_hz": float(sample_rate_hz / lag),
        "normalized_log1p_autocorrelation": float(correlation[peak]),
        "correlation_lags_tested": int(lags.size),
    }


def analyze_e4_response(report_path: str | Path,
                        period_min_s: float = 0.09,
                        period_max_s: float = 0.11) -> dict[str, Any]:
    """Analyze active/baseline E4 sidecars linked from an RX response receipt.

    This only describes log-domain autocorrelation in a chosen period window.
    It does not identify a source or calibrate the undocumented register.
    """
    report_path = Path(report_path).resolve()
    report_bytes = report_path.read_bytes()
    report = json.loads(report_bytes)
    pairs: list[dict[str, Any]] = []
    by_channel: dict[str, list[dict[str, Any]]] = {}

    for pair in report.get("pairs", []):
        channel = str(pair["receiver_channel"])
        analyzed: dict[str, Any] = {
            "pair_id": pair["pair_id"],
            "receiver_channel": int(pair["receiver_channel"]),
        }
        for state in ("baseline", "active"):
            capture = pair[state]
            series_info = capture.get("e4_series")
            if not series_info:
                raise ValueError(f"{pair['pair_id']} {state}: no E4 sidecar in report")
            relative = Path(series_info["raw_file"])
            if relative.is_absolute() or ".." in relative.parts:
                raise ValueError("E4 sidecar path must remain beside the response report")
            raw_path = (report_path.parent / relative).resolve()
            if report_path.parent not in raw_path.parents:
                raise ValueError("E4 sidecar path escapes response report directory")
            raw = raw_path.read_bytes()
            expected_hash = series_info.get("raw_sha256")
            digest = hashlib.sha256(raw).hexdigest()
            if expected_hash is not None and digest != expected_hash:
                raise ValueError(f"{pair['pair_id']} {state}: E4 SHA-256 mismatch")
            sidecar_file = series_info.get("metadata_file")
            sidecar_digest = None
            if sidecar_file is not None:
                sidecar_relative = Path(sidecar_file)
                if sidecar_relative.is_absolute() or ".." in sidecar_relative.parts:
                    raise ValueError("E4 metadata path must remain beside the response report")
                sidecar_path = (report_path.parent / sidecar_relative).resolve()
                if report_path.parent not in sidecar_path.parents:
                    raise ValueError("E4 metadata path escapes response report directory")
                sidecar_bytes = sidecar_path.read_bytes()
                sidecar_digest = hashlib.sha256(sidecar_bytes).hexdigest()
                expected_sidecar_hash = series_info.get("metadata_sha256")
                if expected_sidecar_hash is not None and sidecar_digest != expected_sidecar_hash:
                    raise ValueError(f"{pair['pair_id']} {state}: E4 metadata SHA-256 mismatch")
                sidecar = json.loads(sidecar_bytes)
                if (sidecar.get("raw_file") != relative.name
                        or sidecar.get("raw_sha256") != digest
                        or sidecar.get("sample_count") != series_info.get("sample_count")):
                    raise ValueError(f"{pair['pair_id']} {state}: E4 metadata does not match raw series")
            if len(raw) % 4:
                raise ValueError(f"{pair['pair_id']} {state}: E4 file is not u32 aligned")
            values = np.frombuffer(raw, dtype="<u4")
            expected_count = series_info.get("sample_count")
            if expected_count is not None and values.size != expected_count:
                raise ValueError(f"{pair['pair_id']} {state}: E4 sample count mismatch")
            sample_rate = float(series_info["sample_rate_hz_derived"])
            metrics = _periodicity(values, sample_rate, period_min_s, period_max_s)
            metrics.update({
                "raw_file": relative.as_posix(),
                "raw_sha256": digest,
                "metadata_file": sidecar_file,
                "metadata_sha256": sidecar_digest,
                "sample_count": int(values.size),
                "sample_rate_hz_derived": sample_rate,
                "raw_mean_u32": float(np.mean(values, dtype=np.float64)),
                "raw_median_u32": float(np.median(values)),
                "raw_p95_u32": float(np.percentile(values, 95)),
                "raw_max_u32": int(np.max(values)),
            })
            analyzed[state] = metrics

        analyzed["active_minus_baseline_log1p_autocorrelation"] = (
            analyzed["active"]["normalized_log1p_autocorrelation"]
            - analyzed["baseline"]["normalized_log1p_autocorrelation"]
        )
        pairs.append(analyzed)
        by_channel.setdefault(channel, []).append(analyzed)

    if not pairs:
        raise ValueError("response report has no pairs")
    channel_summary: dict[str, Any] = {}
    for channel, channel_pairs in sorted(by_channel.items(), key=lambda item: int(item[0])):
        differences = np.asarray([
            pair["active_minus_baseline_log1p_autocorrelation"]
            for pair in channel_pairs
        ])
        channel_summary[channel] = {
            "pair_count": len(channel_pairs),
            "active_higher_count": int(np.count_nonzero(differences > 0)),
            "median_active_minus_baseline_log1p_autocorrelation": float(np.median(differences)),
            "active_peak_correlation_median": float(np.median([
                pair["active"]["normalized_log1p_autocorrelation"] for pair in channel_pairs
            ])),
            "baseline_peak_correlation_median": float(np.median([
                pair["baseline"]["normalized_log1p_autocorrelation"] for pair in channel_pairs
            ])),
        }
    return {
        "schema": "sdr8266-rx-e4-periodicity-analysis-v1",
        "claim_class": "DERIVED",
        "result": "PASS",
        "source_report": report_path.name,
        "source_report_sha256": hashlib.sha256(report_bytes).hexdigest(),
        "method": "For each raw u32 E4 series, apply log1p, subtract its mean, and maximize normalized non-circular autocorrelation over the requested lag window.",
        "period_min_s": period_min_s,
        "period_max_s": period_max_s,
        "pairs": pairs,
        "summary_by_receiver_channel": channel_summary,
        "limitations": [
            "E4 is an undocumented raw register series and is not calibrated RSSI, energy, voltage, amplitude, or power.",
            "A periodic autocorrelation peak does not prove that a received feature came from the owned beacon.",
            "The finite 0.437 s record contains only a few cycles near 100 ms; this is a descriptive screen, not a detection test.",
        ],
    }
