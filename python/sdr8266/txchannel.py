"""Stratified analysis for bounded ESP8266 receiver-channel screens."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any


_EXPECTED_PATTERN = "four 10 ms gated bursts separated by 10 ms gaps"


def _read_comparison(path: Path, repository_root: Path) -> dict[str, Any]:
    resolved = path if path.is_absolute() else repository_root / path
    resolved = resolved.resolve()
    if not resolved.is_file():
        raise ValueError(f"comparison file does not exist: {path}")
    raw = resolved.read_bytes()
    try:
        comparison = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"comparison file is not valid JSON: {path}") from exc
    try:
        display_path = resolved.relative_to(repository_root.resolve()).as_posix()
    except ValueError:
        display_path = resolved.name
    comparison["_analysis_file"] = display_path
    comparison["_analysis_sha256"] = hashlib.sha256(raw).hexdigest()
    return comparison


def _positive_values(comparison: dict[str, Any], key: str) -> list[float]:
    values = comparison.get(key)
    if not isinstance(values, list) or not values:
        raise ValueError(f"{comparison['_analysis_file']}: {key} must be a nonempty list")
    parsed = [float(value) for value in values]
    if any(not math.isfinite(value) or value <= 0 for value in parsed):
        raise ValueError(f"{comparison['_analysis_file']}: {key} values must be finite and positive")
    return parsed


def _validate_comparison(comparison: dict[str, Any], on_channel: int,
                         off_channel: int) -> dict[str, Any]:
    name = comparison["_analysis_file"]
    if comparison.get("claim_class") != "PHYSICAL":
        raise ValueError(f"{name}: comparison is not marked PHYSICAL")
    if comparison.get("receiver_capture_integrity") != "PASS":
        raise ValueError(f"{name}: capture integrity is not PASS")
    if comparison.get("source_stops_verified") is not True:
        raise ValueError(f"{name}: transmitter shutdown was not verified")

    channel = comparison.get("receiver_channel")
    if channel not in (on_channel, off_channel):
        raise ValueError(f"{name}: receiver channel is outside the requested pair")
    if comparison.get("source_channel") != 1:
        raise ValueError(f"{name}: source channel is not the fixed channel 1 profile")
    if comparison.get("receiver_window_k") != 10 or comparison.get("receiver_sample_count") != 4096:
        raise ValueError(f"{name}: receiver acquisition settings do not match k=10 / 4096")
    if comparison.get("device_alias") != "Board A" or comparison.get("source_device_alias") != "Board B":
        raise ValueError(f"{name}: expected Board A RX and Board B TX roles")

    baseline = _positive_values(comparison, "baseline_rms_relative")
    active = _positive_values(comparison, "active_rms_relative")
    if len(baseline) != len(active):
        raise ValueError(f"{name}: baseline and active counts differ")
    recomputed_ratio = min(active) / max(baseline)
    reported_ratio = comparison.get("minimum_active_to_max_baseline_ratio")
    if (not isinstance(reported_ratio, (int, float))
            or not math.isclose(float(reported_ratio), recomputed_ratio,
                                rel_tol=1e-9, abs_tol=1e-12)):
        raise ValueError(f"{name}: reported conservative contrast does not match its capture values")
    expected_contrast = "PASS" if recomputed_ratio >= 2.0 else "INCONCLUSIVE"
    if comparison.get("relative_estimator_rms_contrast") != expected_contrast:
        raise ValueError(f"{name}: estimator contrast disposition does not match its capture values")
    if comparison.get("result") != expected_contrast:
        raise ValueError(f"{name}: comparison result does not match capture integrity and contrast")
    controls = comparison.get("source_controls")
    if not isinstance(controls, list) or len(controls) != len(active):
        raise ValueError(f"{name}: source-control count differs from active capture count")
    if not all(isinstance(control, dict) and control.get("stop_verified") is True
               for control in controls):
        raise ValueError(f"{name}: at least one source-control stop is unverified")

    for control in controls:
        config = control.get("configuration", {})
        expected = {
            "band_scope": "2.4 GHz ISM only",
            "channel": 1,
            "center_frequency_hz": 2_412_000_000,
            "receiver_channel": channel,
            "receiver_sample_count": 4096,
            "pattern": _EXPECTED_PATTERN,
            "tone_code": 0,
            "ask_code": 63,
            "apwr_input_code": 0,
        }
        if any(config.get(key) != value for key, value in expected.items()):
            raise ValueError(f"{name}: fixed source or receiver configuration mismatch")

    return {
        "comparison_file": name,
        "comparison_sha256": comparison["_analysis_sha256"],
        "created_utc": comparison.get("created_utc"),
        "receiver_channel": channel,
        "receiver_sample_count": 4096,
        "receiver_window_k": 10,
        "capture_count": 2 * len(active),
        "pair_count": len(active),
        "comparison_result": comparison["result"],
        "relative_estimator_rms_contrast": expected_contrast,
        "minimum_active_to_maximum_baseline_ratio": recomputed_ratio,
        "baseline_rms_relative": baseline,
        "active_rms_relative": active,
        "pairwise_active_to_baseline_rms_ratios": [a / b for a, b in zip(active, baseline)],
    }


def _channel_summary(records: list[dict[str, Any]]) -> dict[str, Any]:
    baseline = [value for record in records for value in record["baseline_rms_relative"]]
    active = [value for record in records for value in record["active_rms_relative"]]
    pairwise = [value for record in records
                for value in record["pairwise_active_to_baseline_rms_ratios"]]
    sorted_pairwise = sorted(pairwise)
    middle = len(sorted_pairwise) // 2
    median_pairwise = (
        sorted_pairwise[middle] if len(sorted_pairwise) % 2
        else (sorted_pairwise[middle - 1] + sorted_pairwise[middle]) / 2.0
    )
    worst_case_ratio = min(active) / max(baseline)
    return {
        "comparison_count": len(records),
        "capture_count": sum(record["capture_count"] for record in records),
        "pair_count": sum(record["pair_count"] for record in records),
        "minimum_active_rms_relative": min(active),
        "maximum_baseline_rms_relative": max(baseline),
        "minimum_active_to_maximum_baseline_ratio": worst_case_ratio,
        "relative_contrast_db": 20.0 * math.log10(worst_case_ratio),
        "two_x_conservative_response_screen": (
            "PASS" if worst_case_ratio >= 2.0 else "INCONCLUSIVE"
        ),
        "median_pairwise_active_to_baseline_ratio": median_pairwise,
        "pairwise_active_to_baseline_rms_ratios": pairwise,
    }


def analyze_tx_channel_screen(comparison_paths: list[str | Path],
                              on_channel: int = 1,
                              off_channel: int = 6,
                              repository_root: str | Path | None = None) -> dict[str, Any]:
    """Combine balanced per-channel physical comparisons without mixing baselines.

    A PASS validates and aggregates the supplied relative IQ_EST receipts. The
    selectivity disposition intentionally stays INCONCLUSIVE because this
    internal estimator is uncalibrated and is not an RF spectrum analyzer.
    """
    root = Path(repository_root).resolve() if repository_root is not None else Path.cwd().resolve()
    if (not isinstance(on_channel, int) or isinstance(on_channel, bool)
            or not 1 <= on_channel <= 13):
        raise ValueError("on-channel must be an integer in 1..13")
    if (not isinstance(off_channel, int) or isinstance(off_channel, bool)
            or not 1 <= off_channel <= 13):
        raise ValueError("off-channel must be an integer in 1..13")
    if on_channel == off_channel:
        raise ValueError("on-channel and off-channel must differ")
    if len(comparison_paths) < 4:
        raise ValueError("at least two comparison receipts per channel are required")

    loaded = [_read_comparison(Path(path), root) for path in comparison_paths]
    names = [comparison["_analysis_file"] for comparison in loaded]
    if len(set(names)) != len(names):
        raise ValueError("comparison receipt paths must be unique")
    records = [_validate_comparison(comparison, on_channel, off_channel)
               for comparison in loaded]
    on_records = [record for record in records if record["receiver_channel"] == on_channel]
    off_records = [record for record in records if record["receiver_channel"] == off_channel]
    if len(on_records) < 2 or len(off_records) < 2:
        raise ValueError("at least two comparison receipts per channel are required")
    if len(on_records) != len(off_records):
        raise ValueError("on-channel and off-channel comparison counts must be balanced")

    on_summary = _channel_summary(on_records)
    off_summary = _channel_summary(off_records)
    on_off_ratio = (on_summary["minimum_active_to_maximum_baseline_ratio"] /
                    off_summary["minimum_active_to_maximum_baseline_ratio"])
    result_direction = (
        "PRELIMINARY_ON_CHANNEL_EXCESS" if on_off_ratio > 1.0
        else "NO_CLEAR_ON_CHANNEL_EXCESS"
    )
    measurement_disposition = (
        "INCONCLUSIVE: the off-channel pooled minimum-active/maximum-baseline ratio "
        "is below the 2x relative screening criterion"
        if off_summary["two_x_conservative_response_screen"] != "PASS"
        else "PRELIMINARY: relative estimator response is higher on the source channel"
        if on_off_ratio > 1.0
        else "INCONCLUSIVE: no clear on-channel excess in the relative estimator screen"
    )
    return {
        "schema": "sdr8266-tx-channel-screen-analysis-v1",
        "claim_class": "DERIVED",
        "result": "PASS",
        "selectivity_disposition": "INCONCLUSIVE",
        "tuning_response_disposition": result_direction,
        "measurement_disposition": measurement_disposition,
        "method": (
            "Each input comparison contains an interleaved radio-off baseline/active pair "
            "at one receiver channel. Summaries are stratified by receiver channel; the "
            "conservative ratio is minimum active RMS across captures divided by maximum "
            "baseline RMS on that same channel."
        ),
        "source_profile": {
            "source_device_alias": "Board B",
            "source_channel": 1,
            "center_frequency_hz": 2_412_000_000,
            "pattern": _EXPECTED_PATTERN,
            "source_shutdown_verified_for_every_pair": True,
        },
        "receiver_profile": {
            "device_alias": "Board A",
            "firmware": "sdr8266-rx-iqest 0.1.4",
            "sample_count_per_capture": 4096,
            "window_k": 10,
        },
        "channel_schedule": [record["receiver_channel"] for record in records],
        "comparison_receipts": records,
        "channel_summaries": {
            str(on_channel): on_summary,
            str(off_channel): off_summary,
        },
        "relative_on_to_off_channel_ratio": on_off_ratio,
        "relative_on_to_off_difference_db": 20.0 * math.log10(on_off_ratio),
        "limitations": [
            "IQ_EST RMS values are dimensionless, uncalibrated estimator codes; they are not RF power or voltage.",
            "The two receiver-channel groups share an interleaved schedule but gain/AGC behavior is not independently controlled.",
            "A relative response difference does not identify the received tone or establish selectivity, sensitivity, or bandwidth.",
            "No calibrated spectrum, RF power, occupied-bandwidth, EIRP, or compliance measurement is provided.",
        ],
    }
