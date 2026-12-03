"""Descriptive envelope analysis for the raw E4 stream in fixed TX comparisons."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any

import numpy as np

from . import dsp
from .formats import read_cf32


def _safe_child(parent: Path, value: str, description: str) -> Path:
    relative = Path(value)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f"{description} path must stay inside the repository")
    path = (parent / relative).resolve()
    if parent.resolve() not in path.parents:
        raise ValueError(f"{description} path escapes its parent directory")
    return path


def circular_frequency_delta_cycles(reference_cycles: float,
                                    observed_cycles: float) -> float:
    """Return the signed observed-minus-reference frequency modulo one cycle/sample."""
    if not math.isfinite(reference_cycles) or not math.isfinite(observed_cycles):
        raise ValueError("normalized frequencies must be finite")
    delta = observed_cycles - reference_cycles
    return (delta + 0.5) % 1.0 - 0.5


# Acceptance thresholds for the relative five-setting screen, not RF calibration.
_PLL_STEP_HZ = 976.5625
_PLL_NOMINAL_SHIFT_HZ = 4 * _PLL_STEP_HZ
_PLL_FRACTION_TOLERANCE = 0.25
_PLL_MIN_CONTRAST = 2.0
_PLL_REPEATS = 3
_PLL_SAMPLES = 4096


def _archive_bytes(root: Path, path: Path, archive: dict[str, str] | None) -> bytes:
    data = path.read_bytes()
    if archive is not None:
        relative = path.relative_to(root).as_posix()
        expected = archive.get(relative)
        candidates = [data]
        if path.suffix.lower() == ".json":
            # Windows autocrlf can change checked-out JSON line endings even
            # for older worktrees created before the evidence attributes landed.
            for converted in (data.replace(b"\r\n", b"\n"),
                              data.replace(b"\n", b"\r\n")):
                if converted not in candidates:
                    candidates.append(converted)
        matched = None
        for candidate in candidates:
            observed = hashlib.sha1(
                f"blob {len(candidate)}\0".encode("ascii") + candidate
            ).hexdigest()
            if expected and observed == expected:
                matched = candidate
                break
        if matched is None:
            raise ValueError(f"{relative}: historical Git blob identity mismatch")
        data = matched
    return data


def _check_sha256(data: bytes, expected: Any, label: str,
                  archive: dict[str, str] | None) -> str:
    observed = hashlib.sha256(data).hexdigest()
    if expected is None and archive is None:
        raise ValueError(f"{label}: required SHA-256 missing")
    if expected is not None and observed != expected:
        raise ValueError(f"{label}: SHA-256 mismatch")
    return observed


def _load_pll_capture(root: Path, capture_ref: str, expected_rx_units: int,
                      archive: dict[str, str] | None) -> dict[str, Any]:
    capture_path = _safe_child(root, capture_ref, "capture receipt")
    capture_bytes = _archive_bytes(root, capture_path, archive)
    capture = json.loads(capture_bytes)
    stats = capture.get("frame_stats", {})
    if (capture.get("result") != "PASS"
            or any(stats.get(key) != 0 for key in (
                "crc_errors", "sequence_gaps", "dropped_samples_estimate",
                "dropped_e4_samples_estimate"))
            or any(stats.get(key) != value for key, value in (
                ("expected", 128), ("valid", 128), ("iq_expected", 64),
                ("iq_valid", 64), ("e4_expected", 64), ("e4_valid", 64)))):
        raise ValueError(f"{capture_ref}: capture framing or gap checks failed")
    if (capture.get("requested_pll_offset_units") != expected_rx_units
            or capture.get("reported_pll_offset_units") != expected_rx_units
            or capture.get("requested_samples") != _PLL_SAMPLES
            or capture.get("received_samples") != _PLL_SAMPLES
            or capture.get("channel") != 1 or capture.get("window_k") != 10
            or capture.get("sample_decimation") != 1):
        raise ValueError(f"{capture_ref}: receiver configuration does not match the screen")
    complex_path = _safe_child(capture_path.parent, capture["complex_file"], "CF32 samples")
    metadata_path = _safe_child(capture_path.parent, capture["metadata_file"], "CF32 metadata")
    if metadata_path != complex_path.with_suffix(complex_path.suffix + ".json"):
        raise ValueError(f"{capture_ref}: metadata does not identify the CF32 sidecar")
    complex_sha = _check_sha256(
        _archive_bytes(root, complex_path, archive),
        capture.get("complex_sha256"), str(complex_path), archive)
    metadata_sha = _check_sha256(
        _archive_bytes(root, metadata_path, archive),
        capture.get("metadata_sha256"), str(metadata_path), archive)
    wire_path = _safe_child(capture_path.parent, capture["raw_wire_file"], "wire capture")
    wire_sha = _check_sha256(
        _archive_bytes(root, wire_path, archive),
        capture.get("raw_wire_sha256"), str(wire_path), None)
    iq, metadata = read_cf32(complex_path)
    sample_rate = float(metadata["sample_rate_hz"])
    if (not math.isfinite(sample_rate) or sample_rate <= 0 or iq.size != _PLL_SAMPLES
            or metadata.get("requested_pll_offset_units") != expected_rx_units
            or metadata.get("reported_pll_offset_units") != expected_rx_units
            or metadata.get("wire_sha256") != wire_sha):
        raise ValueError(f"{capture_ref}: inconsistent CF32 metadata")
    frequencies, levels = dsp.spectrum(iq, sample_rate, _PLL_SAMPLES)
    peak_hz = float(frequencies[int(np.argmax(levels))])
    return {
        "capture_receipt": capture_path.relative_to(root).as_posix(),
        "capture_receipt_sha256": hashlib.sha256(capture_bytes).hexdigest(),
        "cf32_file": complex_path.relative_to(root).as_posix(),
        "cf32_sha256": complex_sha,
        "cf32_metadata_sha256": metadata_sha,
        "raw_wire_sha256": wire_sha,
        "sample_count": int(iq.size),
        "sample_rate_hz": sample_rate,
        "strongest_bin_hz": peak_hz,
        "normalized_peak_cycles_per_sample": peak_hz / sample_rate,
        "relative_iq_rms": float(np.sqrt(np.mean(np.abs(iq) ** 2))),
    }


def _load_pll_offset_group(repository_root: Path, label: str,
                           comparison_ref: str | Path,
                           expected_rx_units: int,
                           expected_tx_units: int,
                           archive: dict[str, str] | None) -> dict[str, Any]:
    comparison_path = _safe_child(repository_root, str(comparison_ref), "comparison receipt")
    comparison_bytes = _archive_bytes(repository_root, comparison_path, archive)
    comparison = json.loads(comparison_bytes)
    if (comparison.get("result") != "PASS"
            or comparison.get("receiver_capture_integrity") != "PASS"
            or comparison.get("source_stops_verified") is not True):
        raise ValueError(f"{label}: physical comparison did not pass capture and stop checks")
    controls = comparison.get("source_controls", [])
    active_refs = comparison.get("active_captures", [])
    baseline_refs = comparison.get("baseline_captures", [])
    if (len(controls) != _PLL_REPEATS or len(active_refs) != _PLL_REPEATS
            or len(baseline_refs) != _PLL_REPEATS
            or len(set(active_refs + baseline_refs)) != 2 * _PLL_REPEATS):
        raise ValueError(f"{label}: exactly three distinct baseline/active pairs required")
    expected_configuration = {
        "receiver_pll_offset_units": expected_rx_units,
        "source_pll_offset_units": expected_tx_units,
    }
    for control in controls:
        config = control.get("configuration", {})
        if any(config.get(key) != value for key, value in expected_configuration.items()):
            raise ValueError(f"{label}: requested RX/TX PLL offsets do not match the screen design")
        if control.get("stop_verified") is not True:
            raise ValueError(f"{label}: source stop was not verified")
        if expected_tx_units and control.get("pll_offset_center_restore_issued") is not True:
            raise ValueError(f"{label}: transmitter PLL center restore was not reported")
    peaks = [_load_pll_capture(repository_root, p, expected_rx_units, archive)
             for p in active_refs]
    baselines = [_load_pll_capture(repository_root, p, expected_rx_units, archive)
                 for p in baseline_refs]
    ratio = min(p["relative_iq_rms"] for p in peaks) / max(
        max(p["relative_iq_rms"] for p in baselines), 1e-20)
    return {
        "label": label,
        "comparison_file": comparison_path.relative_to(repository_root).as_posix(),
        "comparison_sha256": hashlib.sha256(comparison_bytes).hexdigest(),
        "requested_receiver_pll_offset_units": expected_rx_units,
        "requested_transmitter_pll_offset_units": expected_tx_units,
        "requested_frequency_offset_hz": (expected_rx_units or expected_tx_units) * _PLL_STEP_HZ,
        "expected_relative_shift_hz": (expected_tx_units - expected_rx_units) * _PLL_STEP_HZ,
        "minimum_active_to_max_baseline_rms_ratio": ratio,
        "active_capture_count": len(peaks),
        "active_spectral_peaks": peaks,
        "baseline_captures": baselines,
        "median_sample_rate_hz": float(np.median([p["sample_rate_hz"] for p in peaks])),
    }


def analyze_pll_offset_screen(comparison_files: dict[str, str | Path],
                              repository_root: str | Path | None = None,
                              archive: dict[str, str] | None = None) -> dict[str, Any]:
    """Analyze the five-setting screen and explicitly gate relative observations."""
    required = {
        "center": (0, 0),
        "rx_minus4": (-4, 0),
        "rx_plus4": (4, 0),
        "tx_minus4": (0, -4),
        "tx_plus4": (0, 4),
    }
    if set(comparison_files) != set(required):
        raise ValueError(f"comparison files must contain exactly: {', '.join(required)}")
    root = Path(repository_root).resolve() if repository_root else Path.cwd().resolve()
    groups = {
        label: _load_pll_offset_group(root, label, comparison_files[label], *offsets, archive)
        for label, offsets in required.items()
    }
    all_refs = [p["capture_receipt"] for group in groups.values()
                for p in group["active_spectral_peaks"] + group["baseline_captures"]]
    if len(set(all_refs)) != len(all_refs):
        raise ValueError("captures must be distinct across the five settings")
    center_samples = groups["center"]["active_spectral_peaks"]
    anchor = center_samples[0]["normalized_peak_cycles_per_sample"]
    center_cycles = anchor + float(np.median([
        circular_frequency_delta_cycles(anchor, p["normalized_peak_cycles_per_sample"])
        for p in center_samples
    ]))
    tolerance = _PLL_NOMINAL_SHIFT_HZ * _PLL_FRACTION_TOLERANCE
    for label, group in groups.items():
        samples = group["active_spectral_peaks"]
        deltas = [
            circular_frequency_delta_cycles(
                center_cycles, sample["normalized_peak_cycles_per_sample"]
            ) * sample["sample_rate_hz"] for sample in samples
        ]
        expected = group["expected_relative_shift_hz"]
        median = float(np.median(deltas))
        group["measured_circular_frequency_shift_hz"] = deltas
        group["median_measured_circular_frequency_shift_hz"] = median
        group["measured_shift_to_requested_offset_ratio"] = (
            median / group["requested_frequency_offset_hz"]
            if group["requested_frequency_offset_hz"] else None)
        group["acceptance_checks"] = {
            "relative_contrast": group["minimum_active_to_max_baseline_rms_ratio"] >= _PLL_MIN_CONTRAST,
            "all_repeats_within_expected_shift_tolerance": all(
                abs(d - expected) <= tolerance for d in deltas),
            "repeat_spread_within_tolerance": max(deltas) - min(deltas) <= tolerance,
        }
        group["result"] = "PASS" if all(group["acceptance_checks"].values()) else "INCONCLUSIVE"
    return {
        "schema": "sdr8266-pll-offset-screen-v2",
        "claim_class": "DERIVED_FROM_PHYSICAL_CAPTURE",
        "analysis_completed": True,
        "result": "PASS" if all(g["result"] == "PASS" for g in groups.values()) else "INCONCLUSIVE",
        "acceptance": {
            "repeats_per_setting": _PLL_REPEATS,
            "minimum_active_to_max_baseline_rms_ratio": _PLL_MIN_CONTRAST,
            "absolute_shift_error_limit_hz": tolerance,
            "within_setting_shift_spread_limit_hz": tolerance,
            "scope": "Relative feature displacement only; thresholds are closure screening criteria, not RF specifications.",
        },
        "method": "Verify capture identities and framing, recompute baseline contrast and active Hann-windowed FFT peaks, then compare to the circular centered median.",
        "limitations": [
            "PLL API setting is reported configuration; the ESP8266 provides no offset readback here.",
            "Frequency values are relative IQ_EST baseband bins, not calibrated RF carrier measurements.",
            "ASK/APWR codes are uncalibrated; no RF power, spectrum, EIRP or compliance measurement was made.",
            "Baseline and active captures share each receiver setting; ambient RF and gain-state variation are not independently excluded.",
        ],
        "groups": groups,
    }


def _load_capture_series(repository_root: Path, receipt_ref: str,
                         role: str, window_ms: float) -> dict[str, Any]:
    receipt_path = _safe_child(repository_root, receipt_ref, "capture receipt")
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    series = receipt.get("e4_series")
    if not series:
        raise ValueError(f"{receipt_ref}: capture has no E4 series")
    raw_path = _safe_child(receipt_path.parent, series["raw_file"], "E4 raw")
    raw = raw_path.read_bytes()
    raw_sha256 = hashlib.sha256(raw).hexdigest()
    if series.get("raw_sha256") != raw_sha256:
        raise ValueError(f"{receipt_ref}: E4 raw SHA-256 mismatch")
    if len(raw) % 4:
        raise ValueError(f"{receipt_ref}: E4 raw file is not u32-aligned")
    values = np.frombuffer(raw, dtype="<u4")
    if values.size != series.get("sample_count"):
        raise ValueError(f"{receipt_ref}: E4 sample count mismatch")

    sidecar_path = _safe_child(receipt_path.parent, series["metadata_file"], "E4 metadata")
    sidecar_raw = sidecar_path.read_bytes()
    metadata_sha256 = hashlib.sha256(sidecar_raw).hexdigest()
    if series.get("metadata_sha256") != metadata_sha256:
        raise ValueError(f"{receipt_ref}: E4 metadata SHA-256 mismatch")
    sidecar = json.loads(sidecar_raw)
    if (sidecar.get("raw_file") != raw_path.name
            or sidecar.get("raw_sha256") != raw_sha256
            or sidecar.get("sample_count") != int(values.size)):
        raise ValueError(f"{receipt_ref}: E4 metadata does not match its raw series")

    sample_rate = float(series["sample_rate_hz_derived"])
    if sample_rate <= 0:
        raise ValueError(f"{receipt_ref}: E4 sample rate must be positive")
    window_samples = max(1, int(round(sample_rate * window_ms / 1000.0)))
    usable = (values.size // window_samples) * window_samples
    if usable == 0:
        raise ValueError(f"{receipt_ref}: E4 series is too short for one analysis window")
    bins = values[:usable].astype(np.float64).reshape(-1, window_samples).mean(axis=1)
    return {
        "role": role,
        "capture_receipt": receipt_ref,
        "capture_receipt_sha256": hashlib.sha256(receipt_path.read_bytes()).hexdigest(),
        "raw_file": raw_path.relative_to(repository_root).as_posix(),
        "raw_sha256": raw_sha256,
        "metadata_file": sidecar_path.relative_to(repository_root).as_posix(),
        "metadata_sha256": metadata_sha256,
        "sample_count": int(values.size),
        "sample_rate_hz_derived": sample_rate,
        "window_samples": window_samples,
        "window_duration_s": float(window_samples / sample_rate),
        "capture_duration_s": float(values.size / sample_rate),
        "raw_mean_u32": float(np.mean(values, dtype=np.float64)),
        "raw_median_u32": float(np.median(values)),
        "raw_p95_u32": float(np.percentile(values, 95)),
        "raw_max_u32": int(np.max(values)),
        "window_count": int(bins.size),
        "window_mean_raw_u32": bins,
    }


def _segments(bins: np.ndarray, threshold: float, window_s: float) -> list[dict[str, float]]:
    above = bins > threshold
    starts = np.flatnonzero(above & ~np.r_[False, above[:-1]])
    ends = np.flatnonzero(above & ~np.r_[above[1:], False])
    return [
        {
            "start_s": float(start * window_s),
            "duration_s": float((end - start + 1) * window_s),
            "peak_raw_u32_window_mean": float(np.max(bins[start:end + 1])),
        }
        for start, end in zip(starts, ends)
    ]


def analyze_tx_e4_envelope(comparison_path: str | Path,
                           repository_root: str | Path | None = None,
                           window_ms: float = 1.0,
                           baseline_percentile: float = 99.0,
                           conservative_multiplier: float = 3.0) -> dict[str, Any]:
    """Analyze E4 windows using a baseline-derived threshold.

    The E4 register is uncalibrated. This tool can compare traces and describe
    timing structure; it cannot identify RF power or prove the radiated gate.
    """
    comparison_path = Path(comparison_path).resolve()
    repo = Path(repository_root).resolve() if repository_root is not None else Path.cwd().resolve()
    if window_ms <= 0 or not 0 < baseline_percentile < 100 or conservative_multiplier <= 0:
        raise ValueError("window, percentile and threshold multiplier must be positive and valid")
    comparison_bytes = comparison_path.read_bytes()
    comparison = json.loads(comparison_bytes)
    baseline_refs = comparison.get("baseline_captures", [])
    active_refs = comparison.get("active_captures", [])
    if not baseline_refs or not active_refs or len(baseline_refs) != len(active_refs):
        raise ValueError("comparison must contain paired baseline and active capture receipts")

    captures = [
        _load_capture_series(repo, ref, "baseline", window_ms) for ref in baseline_refs
    ] + [
        _load_capture_series(repo, ref, "active", window_ms) for ref in active_refs
    ]
    baseline = [capture for capture in captures if capture["role"] == "baseline"]
    active = [capture for capture in captures if capture["role"] == "active"]
    rates = np.asarray([capture["sample_rate_hz_derived"] for capture in captures])
    if float(np.max(rates) - np.min(rates)) > 0.02 * float(np.median(rates)):
        raise ValueError("E4 sample rates vary by more than 2%; compare captures separately")
    pooled_baseline_bins = np.concatenate([capture["window_mean_raw_u32"] for capture in baseline])
    baseline_threshold = float(np.percentile(pooled_baseline_bins, baseline_percentile))
    conservative_threshold = baseline_threshold * conservative_multiplier

    output_captures = []
    for capture in captures:
        bins = capture.pop("window_mean_raw_u32")
        window_s = capture["window_duration_s"]
        threshold_segments = _segments(bins, baseline_threshold, window_s)
        conservative_segments = _segments(bins, conservative_threshold, window_s)
        long_segments = [segment for segment in threshold_segments
                         if segment["duration_s"] >= 0.005]
        output_captures.append({
            **capture,
            "segments_above_baseline_percentile": threshold_segments,
            "segments_5ms_or_longer_above_baseline_percentile": long_segments,
            "segments_above_conservative_threshold": conservative_segments,
            "windows_above_baseline_percentile": int(np.count_nonzero(bins > baseline_threshold)),
            "windows_above_conservative_threshold": int(np.count_nonzero(bins > conservative_threshold)),
        })
    active_medians = np.asarray([capture["raw_median_u32"] for capture in active])
    baseline_medians = np.asarray([capture["raw_median_u32"] for capture in baseline])
    active_long_segments = [capture["segments_5ms_or_longer_above_baseline_percentile"]
                            for capture in output_captures if capture["role"] == "active"]
    long_counts = [len(segments) for segments in active_long_segments]
    long_durations_ms = [
        [segment["duration_s"] * 1000.0 for segment in segments]
        for segments in active_long_segments
    ]
    if all(count == 4 for count in long_counts):
        waveform_disposition = "INCONCLUSIVE: four segments were counted but RF timing is not calibrated"
    else:
        waveform_disposition = (
            "INCONCLUSIVE: the raw E4 series did not resolve four separate 10 ms on-gates "
            "with intervening 10 ms gaps"
        )
    return {
        "schema": "sdr8266-tx-e4-envelope-analysis-v1",
        "claim_class": "DERIVED",
        "result": "PASS",
        "comparison_file": comparison_path.name,
        "comparison_sha256": hashlib.sha256(comparison_bytes).hexdigest(),
        "method": (
            "Non-overlapping raw-u32 E4 means; each requested window is rounded "
            "to the nearest whole E4 sample count. The shared threshold is the "
            "pooled radio-off baseline percentile."
        ),
        "window_ms_requested": window_ms,
        "baseline_percentile": baseline_percentile,
        "conservative_threshold_multiplier": conservative_multiplier,
        "thresholds_raw_u32_window_mean": {
            "pooled_baseline_percentile": baseline_threshold,
            "conservative_multiple": conservative_threshold,
        },
        "summary": {
            "baseline_capture_count": len(baseline),
            "active_capture_count": len(active),
            "baseline_window_count": int(pooled_baseline_bins.size),
            "baseline_windows_above_percentile_threshold": int(np.count_nonzero(pooled_baseline_bins > baseline_threshold)),
            "active_windows_above_conservative_threshold": int(sum(
                capture["windows_above_conservative_threshold"]
                for capture in output_captures if capture["role"] == "active"
            )),
            "baseline_raw_median_u32_median": float(np.median(baseline_medians)),
            "active_raw_median_u32_median": float(np.median(active_medians)),
            "active_to_baseline_raw_median_ratio": float(
                np.median(active_medians) / max(float(np.median(baseline_medians)), 1e-20)
            ),
            "active_long_segment_counts": long_counts,
            "active_long_segment_durations_ms": long_durations_ms,
            "waveform_disposition": waveform_disposition,
        },
        "captures": output_captures,
        "limitations": [
            "E4 values are raw undocumented register codes, not calibrated energy, RSSI, voltage, amplitude, or RF power.",
            "A baseline threshold and relative response do not identify a received RF waveform or prove radiated gate timing.",
            "The peer receiver and internal estimator are not a spectrum analyzer; absolute output, occupied bandwidth, and compliance remain unmeasured.",
        ],
    }
