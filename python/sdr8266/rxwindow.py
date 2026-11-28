"""Validate and summarize matched-duration ESP8266 IQ_EST window-k screens."""

from __future__ import annotations

import hashlib
import json
import math
import statistics
from pathlib import Path
from typing import Any, Sequence


EXPECTED_ORDER = (8, 12, 10, 10, 12, 8)
ALTERNATE_ORDER = (12, 10, 8, 8, 10, 12)
VALID_ORDERS = (EXPECTED_ORDER, ALTERNATE_ORDER)
EXPECTED_SAMPLES = {8: 3792, 10: 1338, 12: 375}


def _safe_child(parent: Path, value: str, description: str) -> Path:
    relative = Path(value)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f"{description} path must stay inside the repository")
    path = (parent / relative).resolve()
    if parent.resolve() not in path.parents:
        raise ValueError(f"{description} path escapes its parent directory")
    return path


def _load_json(path: Path, description: str) -> tuple[dict[str, Any], bytes]:
    raw = path.read_bytes()
    try:
        value = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{description} is not valid JSON: {path}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{description} must contain a JSON object: {path}")
    return value, raw


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _finite_positive(value: Any, description: str) -> float:
    result = float(value)
    if not math.isfinite(result) or result <= 0:
        raise ValueError(f"{description} must be finite and positive")
    return result


def _load_capture(repository_root: Path, receipt_ref: str, role: str,
                  expected_samples: int, window_k: int) -> dict[str, Any]:
    receipt_path = _safe_child(repository_root, receipt_ref, "capture receipt")
    capture, capture_bytes = _load_json(receipt_path, "capture receipt")
    if capture.get("result") != "PASS":
        raise ValueError(f"{receipt_ref}: capture did not pass")
    if capture.get("requested_samples") != expected_samples or capture.get("received_samples") != expected_samples:
        raise ValueError(f"{receipt_ref}: capture sample count does not match comparison")
    if capture.get("window_k") != window_k:
        raise ValueError(f"{receipt_ref}: capture window-k does not match comparison")
    if capture.get("channel") != 1:
        raise ValueError(f"{receipt_ref}: receiver did not remain on channel 1")

    stats = capture.get("frame_stats", {})
    if (stats.get("crc_errors") != 0 or stats.get("sequence_gaps") != 0
            or stats.get("dropped_samples_estimate") != 0
            or stats.get("dropped_e4_samples_estimate") != 0
            or stats.get("valid") != stats.get("expected")
            or stats.get("iq_valid") != stats.get("iq_expected")
            or stats.get("e4_valid") != stats.get("e4_expected")):
        raise ValueError(f"{receipt_ref}: capture frame integrity is not clean")
    tx = capture.get("transmission_control", {})
    if role == "active" and tx.get("stop_verified") is not True:
        raise ValueError(f"{receipt_ref}: source stop was not verified")
    configuration = tx.get("configuration", {})
    if role == "active" and (configuration.get("band_scope") != "2.4 GHz ISM only"
            or configuration.get("center_frequency_hz") != 2_412_000_000
            or configuration.get("absolute_rf_power_measured") is not False
            or configuration.get("receiver_window_k") != window_k):
        raise ValueError(f"{receipt_ref}: source configuration is outside the characterized profile")

    sidecar_path = _safe_child(receipt_path.parent, capture["metadata_file"], "CF32 metadata")
    sidecar, sidecar_bytes = _load_json(sidecar_path, "CF32 metadata")
    if (sidecar.get("format") != "complex-f32-le-interleaved-iq"
            or sidecar.get("sample_count") != expected_samples
            or sidecar.get("estimator_window_k") != window_k):
        raise ValueError(f"{receipt_ref}: CF32 metadata does not match the capture")
    firmware = sidecar.get("firmware", {})
    if (firmware.get("firmware") != "sdr8266-rx-iqest"
            or firmware.get("version") != "0.1.4"
            or firmware.get("chip") != "ESP8266EX"
            or firmware.get("radio") != "off"):
        raise ValueError(f"{receipt_ref}: receiver identity or radio-off readback differs from the screen")
    sample_rate = _finite_positive(sidecar.get("sample_rate_hz_observed_median"),
                                   f"{receipt_ref}: observed sample rate")
    duration_from_median_rate_s = _finite_positive(sidecar.get("duration_s"),
                                                    f"{receipt_ref}: sample-rate duration")
    if abs(duration_from_median_rate_s - expected_samples / sample_rate) > max(
            2e-6, 0.002 * duration_from_median_rate_s):
        raise ValueError(f"{receipt_ref}: sample rate and duration are inconsistent")
    elapsed_from_cycle_counter_s = _finite_positive(
        sidecar.get("capture_duration_s_from_cycles"), f"{receipt_ref}: cycle-counter capture span")

    complex_path = _safe_child(receipt_path.parent, capture["complex_file"], "CF32 samples")
    complex_bytes = complex_path.read_bytes()
    if len(complex_bytes) != expected_samples * 8:
        raise ValueError(f"{receipt_ref}: CF32 data length does not match its sample count")

    wire_path = _safe_child(receipt_path.parent, capture["raw_wire_file"], "wire capture")
    wire_digest = _digest(wire_path)
    if wire_digest != capture.get("raw_wire_sha256") or wire_digest != sidecar.get("wire_sha256"):
        raise ValueError(f"{receipt_ref}: wire SHA-256 mismatch")

    e4 = capture.get("e4_series")
    if not isinstance(e4, dict):
        raise ValueError(f"{receipt_ref}: E4 series is missing")
    e4_raw_path = _safe_child(receipt_path.parent, e4["raw_file"], "E4 raw data")
    e4_digest = _digest(e4_raw_path)
    if e4_digest != e4.get("raw_sha256") or e4_raw_path.stat().st_size != e4.get("sample_count", -1) * 4:
        raise ValueError(f"{receipt_ref}: E4 raw data hash or length mismatch")
    e4_metadata_path = _safe_child(receipt_path.parent, e4["metadata_file"], "E4 metadata")
    e4_metadata, e4_metadata_bytes = _load_json(e4_metadata_path, "E4 metadata")
    e4_metadata_digest = hashlib.sha256(e4_metadata_bytes).hexdigest()
    if e4_metadata_digest != e4.get("metadata_sha256"):
        raise ValueError(f"{receipt_ref}: E4 metadata SHA-256 mismatch")
    if (e4_metadata.get("raw_file") != e4_raw_path.name
            or e4_metadata.get("raw_sha256") != e4_digest
            or e4_metadata.get("sample_count") != e4.get("sample_count")):
        raise ValueError(f"{receipt_ref}: E4 metadata does not match its raw series")

    return {
        "role": role,
        "capture_receipt": receipt_path.relative_to(repository_root).as_posix(),
        "capture_receipt_sha256": hashlib.sha256(capture_bytes).hexdigest(),
        "device_alias": capture.get("device_alias"),
        "window_k": window_k,
        "sample_count": expected_samples,
        "sample_rate_hz": sample_rate,
        "duration_ms": elapsed_from_cycle_counter_s * 1000.0,
        "duration_ms_from_median_rate": duration_from_median_rate_s * 1000.0,
        "frames_valid": stats.get("valid"),
        "frames_expected": stats.get("expected"),
        "crc_errors": stats.get("crc_errors"),
        "sequence_gaps": stats.get("sequence_gaps"),
        "estimated_drops": stats.get("dropped_samples_estimate"),
        "source_stop_verified": tx.get("stop_verified") if role == "active" else None,
        "cf32_file": complex_path.relative_to(repository_root).as_posix(),
        "cf32_sha256": hashlib.sha256(complex_bytes).hexdigest(),
        "cf32_metadata_file": sidecar_path.relative_to(repository_root).as_posix(),
        "cf32_metadata_sha256": hashlib.sha256(sidecar_bytes).hexdigest(),
        "wire_file": wire_path.relative_to(repository_root).as_posix(),
        "wire_sha256": wire_digest,
        "e4_file": e4_raw_path.relative_to(repository_root).as_posix(),
        "e4_sha256": e4_digest,
        "e4_metadata_file": e4_metadata_path.relative_to(repository_root).as_posix(),
        "e4_metadata_sha256": e4_metadata_digest,
    }


def analyze_rx_window_k_screen(comparison_paths: Sequence[str | Path],
                               repository_root: str | Path | None = None,
                               target_duration_ms: float = 40.0,
                               duration_tolerance_ms: float = 0.2) -> dict[str, Any]:
    """Verify and summarize the balanced 8/12/10/10/12/8 matched-time screen.

    This records physical IQ_EST contrast and cadence only. It cannot calibrate
    RF power, receiver sensitivity, or the response of the internal estimator.
    """
    root = Path(repository_root).resolve() if repository_root is not None else Path.cwd().resolve()
    if len(comparison_paths) not in (6, 12):
        raise ValueError("six or twelve comparison receipts are required for one or two balanced screens")
    if not math.isfinite(target_duration_ms) or target_duration_ms <= 0:
        raise ValueError("target duration must be finite and positive")
    if not math.isfinite(duration_tolerance_ms) or duration_tolerance_ms < 0:
        raise ValueError("duration tolerance must be finite and non-negative")

    screen_orders = [tuple(
        EXPECTED_ORDER if index == 0 else ALTERNATE_ORDER
    ) for index in range(len(comparison_paths) // 6)]
    comparisons: list[dict[str, Any]] = []
    captures: list[dict[str, Any]] = []
    for index, reference in enumerate(comparison_paths):
        screen_index, within_screen_index = divmod(index, 6)
        expected_k = screen_orders[screen_index][within_screen_index]
        ordinal = within_screen_index + 1
        comparison_path = Path(reference).resolve()
        comparison, comparison_bytes = _load_json(comparison_path, "comparison receipt")
        window_k = comparison.get("receiver_window_k")
        sample_count = comparison.get("receiver_sample_count")
        if window_k != expected_k or sample_count != EXPECTED_SAMPLES[expected_k]:
            raise ValueError(f"comparison {ordinal}: window-k/sample count differs from the balanced plan")
        if (comparison.get("result") != "PASS"
                or comparison.get("receiver_capture_integrity") != "PASS"
                or comparison.get("source_stops_verified") is not True):
            raise ValueError(f"comparison {ordinal}: comparison integrity or stop gate failed")
        if comparison.get("receiver_channel") != 1 or comparison.get("source_channel") != 1:
            raise ValueError(f"comparison {ordinal}: source/receiver channel differs from channel 1")
        if (len(comparison.get("baseline_captures", [])) != 1
                or len(comparison.get("active_captures", [])) != 1):
            raise ValueError(f"comparison {ordinal}: expected one interleaved baseline/active pair")
        ratio = _finite_positive(comparison.get("minimum_pairwise_active_to_baseline_rms_ratio"),
                                 f"comparison {ordinal}: active/baseline ratio")

        pair_captures = []
        for role, receipt_ref in (
            ("baseline", comparison["baseline_captures"][0]),
            ("active", comparison["active_captures"][0]),
        ):
            loaded = _load_capture(root, receipt_ref, role, sample_count, window_k)
            loaded["pair_ordinal"] = ordinal
            pair_captures.append(loaded)
            captures.append(loaded)
        durations = [capture["duration_ms"] for capture in pair_captures]
        if abs(durations[1] - durations[0]) > duration_tolerance_ms:
            raise ValueError(f"comparison {ordinal}: baseline and active durations do not match")
        comparisons.append({
            "screen_number": screen_index + 1,
            "ordinal": ordinal,
            "comparison_file": comparison_path.relative_to(root).as_posix(),
            "comparison_sha256": hashlib.sha256(comparison_bytes).hexdigest(),
            "window_k": window_k,
            "sample_count": sample_count,
            "active_to_baseline_iq_estimator_rms_ratio": ratio,
            "active_to_baseline_relative_contrast_db": float(20.0 * math.log10(ratio)),
            "capture_duration_ms": float(sum(durations) / len(durations)),
            "capture_integrity": comparison["receiver_capture_integrity"],
            "source_stop_verified": comparison["source_stops_verified"],
            "receiver_agc_or_gain_change_excluded": comparison.get(
                "receiver_agc_or_gain_change_excluded", False),
            "captures": [capture["capture_receipt"] for capture in pair_captures],
        })

    order = [comparison["window_k"] for comparison in comparisons]
    actual_screen_orders = [
        tuple(order[index:index + 6]) for index in range(0, len(order), 6)
    ]
    if actual_screen_orders != screen_orders:
        raise ValueError("comparison receipts are not in the required balanced order")
    durations = [capture["duration_ms"] for capture in captures]
    duration_min = min(durations)
    duration_max = max(durations)
    if max(abs(value - target_duration_ms) for value in durations) > duration_tolerance_ms:
        raise ValueError("capture duration is outside the requested matched-time tolerance")

    by_k: dict[str, Any] = {}
    for window_k in (8, 10, 12):
        related = [item for item in comparisons if item["window_k"] == window_k]
        related_captures = [item for item in captures if item["window_k"] == window_k]
        ratios = [item["active_to_baseline_iq_estimator_rms_ratio"] for item in related]
        rates = [item["sample_rate_hz"] for item in related_captures]
        k_durations = [item["duration_ms"] for item in related_captures]
        k_rate_durations = [item["duration_ms_from_median_rate"] for item in related_captures]
        by_k[str(window_k)] = {
            "comparison_count": len(related),
            "samples_per_capture": EXPECTED_SAMPLES[window_k],
            "estimator_window_samples": 1 << (window_k + 0),
            "sample_rate_hz_min": min(rates),
            "sample_rate_hz_median": float(statistics.median(rates)),
            "sample_rate_hz_max": max(rates),
            "duration_ms_min": min(k_durations),
            "duration_ms_median": float(statistics.median(k_durations)),
            "duration_ms_max": max(k_durations),
            "duration_ms_from_median_rate_min": min(k_rate_durations),
            "duration_ms_from_median_rate_median": float(statistics.median(k_rate_durations)),
            "duration_ms_from_median_rate_max": max(k_rate_durations),
            "contrast_ratio_min": min(ratios),
            "contrast_ratio_median": float(statistics.median(ratios)),
            "contrast_ratio_max": max(ratios),
        }
    contrast_ranking = sorted(
        (8, 10, 12),
        key=lambda window_k: by_k[str(window_k)]["contrast_ratio_median"],
        reverse=True,
    )

    return {
        "schema": "sdr8266-rx-window-k-screen-v1",
        "claim_class": "DERIVED_FROM_PHYSICAL_RECEIPTS",
        "result": "PASS",
        "method": (
            "Balanced k screen(s), one interleaved radio-off baseline/active pair per comparison; "
            "sample count chosen per k to target a 40 ms timestamp span. Capture span is summed cycle-counter "
            "intervals; N/median-rate duration is recorded separately. "
            "Wire and E4 hashes are verified against capture metadata; CF32 length is checked and its digest recorded."
        ),
        "screen_design": {
            "comparison_count": len(comparisons),
            "pair_count": len(comparisons),
            "screen_count": len(screen_orders),
            "screen_orders": [list(item) for item in screen_orders],
            "order": order,
            "target_duration_ms": target_duration_ms,
            "duration_tolerance_ms": duration_tolerance_ms,
            "duration_ms_min": duration_min,
            "duration_ms_median": float(statistics.median(durations)),
            "duration_ms_max": duration_max,
            "duration_ms_from_median_rate_min": min(
                capture["duration_ms_from_median_rate"] for capture in captures),
            "duration_ms_from_median_rate_median": float(statistics.median(
                capture["duration_ms_from_median_rate"] for capture in captures)),
            "duration_ms_from_median_rate_max": max(
                capture["duration_ms_from_median_rate"] for capture in captures),
        },
        "by_window_k": by_k,
        "median_contrast_ranking_by_window_k": list(contrast_ranking),
        "comparisons": comparisons,
        "captures": captures,
        "interpretation": (
            "The estimator-result cadence changes with k. Median relative-contrast order in this dataset is "
            f"{','.join(str(item) for item in contrast_ranking)}; there are {len(comparisons) // 3} "
            "balanced comparisons per k. The observed ranking is descriptive and does not establish an "
            "optimal k or a statistically stable receiver response."
        ),
        "limitations": [
            "IQ_EST results are windowed estimator outputs, not raw ADC samples or calibrated RF amplitude.",
            "The fixed source uses undocumented ASK/APWR input codes; no absolute RF power, sensitivity, spectrum, or EIRP was measured.",
            "Receiver AGC/gain changes and unrelated channel changes were not independently excluded.",
            "Two baseline/active comparisons per k are a characterization screen, not a full repeatability study.",
            "Firmware stop readbacks confirm software-visible shutdown state; the ROM TX clock has no readback.",
        ],
    }
