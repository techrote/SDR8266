"""Relative phase-slope analysis for controlled ESP8266 raw-I/Q offset captures."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any, Iterable

import numpy as np

from .rawburst import decode_raw_burst
from .rxwire import MAX_RX_PLL_OFFSET_UNITS, RX_PLL_OFFSET_UNIT_HZ

_REPO_ROOT = Path(__file__).resolve().parents[2]
_MIN_OFFSET_RESPONSE_CYCLES_PER_SAMPLE = 1.0e-4
_MIN_LAG1_COHERENCE = 0.8


def estimate_phase_slope(iq: np.ndarray) -> dict[str, float | int]:
    """Estimate complex phase advance per sample after removing the record mean.

    The lag-one product avoids an FFT-bin quantization limit. Mean removal
    suppresses a constant receiver offset; this also makes an exactly centered
    carrier indistinguishable from DC, so a zero-offset record is not used as
    a tone-frequency estimate.
    """
    values = np.asarray(iq, dtype=np.complex128)
    if values.ndim != 1 or values.size < 3:
        raise ValueError("phase-slope input must be a one-dimensional record of at least 3 samples")
    if not np.all(np.isfinite(values.real)) or not np.all(np.isfinite(values.imag)):
        raise ValueError("phase-slope input contains non-finite values")

    dc = np.mean(values)
    centered = values - dc
    left = centered[:-1]
    right = centered[1:]
    left_energy = float(np.vdot(left, left).real)
    right_energy = float(np.vdot(right, right).real)
    lag = np.vdot(left, right)
    scale = math.sqrt(left_energy * right_energy)
    coherence = min(1.0, float(abs(lag) / scale)) if scale > 0 else 0.0
    cycles_per_sample = float(np.angle(lag) / (2.0 * np.pi)) if abs(lag) > 0 else 0.0
    return {
        "sample_count": int(values.size),
        "dc_i_relative": float(dc.real),
        "dc_q_relative": float(dc.imag),
        "dc_magnitude_relative": float(abs(dc)),
        "centered_rms_relative": float(np.sqrt(np.mean(np.abs(centered) ** 2))),
        "phase_slope_cycles_per_sample": cycles_per_sample,
        "lag1_coherence": coherence,
    }


def _resolve_payload(receipt_path: Path, payload_name: str) -> Path:
    payload_path = Path(payload_name)
    if payload_path.is_absolute():
        return payload_path
    candidate = _REPO_ROOT / payload_path
    if candidate.is_file():
        return candidate
    return receipt_path.parent / payload_path


def _portable_path(path: Path) -> str:
    """Represent repository evidence with a checkout-relative POSIX path."""
    resolved = path.resolve()
    try:
        return resolved.relative_to(_REPO_ROOT).as_posix()
    except ValueError:
        # External input files cannot be made checkout-relative. Keep an
        # explicit path so the receipt still identifies what was analyzed.
        return resolved.as_posix()


def _load_capture(receipt_path: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    receipt_path = receipt_path.resolve()
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    if receipt.get("result") != "PASS" or receipt.get("claim_class") != "PHYSICAL-FINITE-RAWBURST":
        raise ValueError(f"not a passing physical rawburst receipt: {receipt_path.name}")
    device = receipt.get("device") or {}
    if (device.get("firmware") != "sdr8266-rawburst" or
            device.get("version") != "0.1.0" or device.get("chip") != "ESP8266EX"):
        raise ValueError(f"unexpected rawburst target identity in {receipt_path.name}")
    # Early zero-offset CAP20 receipts predate the optional TX offset field;
    # their fixed source arm/start acknowledgments did not carry an offset.
    offset = receipt.get("source_pll_offset_units_requested", 0)
    if (not isinstance(offset, int) or isinstance(offset, bool)
            or abs(offset) > MAX_RX_PLL_OFFSET_UNITS):
        raise ValueError(f"capture receipt has invalid source offset: {receipt_path.name}")
    source = receipt.get("source_control") or {}
    start = source.get("start") or {}
    finish = source.get("finish") or {}
    if not finish.get("shutdown_checks_passed"):
        raise ValueError(f"TX shutdown was not verified in {receipt_path.name}")
    if offset:
        start_ack = str(start.get("start_ack", ""))
        stop_ack = str(finish.get("stop_ack", ""))
        if (start.get("source_pll_offset_units_requested") != offset or
                f"pll_offset_units={offset}" not in start_ack or
                f"previous_pll_offset_units={offset}" not in stop_ack or
                not finish.get("pll_offset_center_restore_verified") or
                (finish.get("final_firmware") or {}).get("tx_pll_offset_units") != 0):
            raise ValueError(f"TX offset or center restoration was not verified in {receipt_path.name}")

    payload_path = _resolve_payload(receipt_path, str(receipt.get("payload_file", "")))
    payload = payload_path.read_bytes()
    digest = hashlib.sha256(payload).hexdigest().upper()
    if digest != receipt.get("payload_sha256"):
        raise ValueError(f"payload hash mismatch for {receipt_path.name}")
    count = int(receipt.get("sample_count", 0))
    iq, decoder = decode_raw_burst(payload, count, "cap20")
    return {
        "receipt_path": receipt_path,
        "receipt": receipt,
        "offset": offset,
        "payload_path": payload_path,
        "iq": iq,
        "decoder": decoder,
    }, {"sample_count": count, "payload_sha256": digest}


def _fit_group_medians(by_offset: dict[int, list[dict[str, Any]]], offsets: list[int],
                       sample_rate_hz: float) -> dict[str, Any] | None:
    if len(offsets) < 3:
        return None
    fit_x = np.asarray(offsets, dtype=np.float64)
    fit_y = np.asarray([
        float(np.median([
            row["phase_slope_cycles_per_sample"]
            for row in by_offset[offset]
        ]))
        for offset in offsets
    ], dtype=np.float64)
    fit_slope, fit_intercept = np.polyfit(fit_x, fit_y, 1)
    fit_residual = fit_y - (fit_slope * fit_x + fit_intercept)
    total_sum_squares = float(np.sum((fit_y - np.mean(fit_y)) ** 2))
    r_squared = (
        1.0 - float(np.sum(fit_residual ** 2)) / total_sum_squares
        if total_sum_squares > 0 else None
    )
    return {
        "offset_units": offsets,
        "group_median_phase_slope_cycles_per_sample": fit_y.tolist(),
        "slope_cycles_per_sample_per_unit": float(fit_slope),
        "intercept_cycles_per_sample": float(fit_intercept),
        "r_squared": r_squared,
        "monotonic_increasing": bool(np.all(np.diff(fit_y) > 0)),
        "slope_hz_per_unit_at_user_rate": float(fit_slope * sample_rate_hz),
        "user_sample_rate_hz": float(sample_rate_hz),
        "frequency_interpretation_is_calibrated": False,
    }


def analyze_offset_receipts(receipt_paths: Iterable[Path], sample_rate_hz: float,
                            minimum_repeats: int = 2) -> dict[str, Any]:
    """Check an interleaved ±12-unit TX-offset scan against physical CAP20 receipts."""
    if not math.isfinite(sample_rate_hz) or sample_rate_hz <= 0:
        raise ValueError("sample_rate_hz must be finite and positive")
    if (not isinstance(minimum_repeats, int) or isinstance(minimum_repeats, bool)
            or minimum_repeats < 1):
        raise ValueError("minimum_repeats must be a positive integer")

    captures = []
    for path in receipt_paths:
        loaded, _identity = _load_capture(Path(path))
        estimate = estimate_phase_slope(loaded["iq"])
        offset = loaded["offset"]
        captures.append({
            "receipt_file": _portable_path(loaded["receipt_path"]),
            "payload_file": _portable_path(loaded["payload_path"]),
            "payload_sha256": loaded["receipt"]["payload_sha256"],
            "sample_count": estimate["sample_count"],
            "source_pll_offset_units_requested": offset,
            "source_pll_offset_hz_requested": offset * RX_PLL_OFFSET_UNIT_HZ,
            "phase_slope_cycles_per_sample": estimate["phase_slope_cycles_per_sample"],
            "phase_cycles_across_capture": (
                estimate["phase_slope_cycles_per_sample"] * estimate["sample_count"]
            ),
            "phase_slope_hz_at_user_rate": estimate["phase_slope_cycles_per_sample"] * sample_rate_hz,
            "lag1_coherence": estimate["lag1_coherence"],
            "dc_magnitude_relative": estimate["dc_magnitude_relative"],
            "centered_rms_relative": estimate["centered_rms_relative"],
        })

    by_offset: dict[int, list[dict[str, Any]]] = {}
    for capture in captures:
        by_offset.setdefault(capture["source_pll_offset_units_requested"], []).append(capture)
    groups: dict[str, dict[str, Any]] = {}
    for offset, values in sorted(by_offset.items()):
        slopes = np.asarray([value["phase_slope_cycles_per_sample"] for value in values], dtype=np.float64)
        coherences = np.asarray([value["lag1_coherence"] for value in values], dtype=np.float64)
        groups[str(offset)] = {
            "capture_count": len(values),
            "median_phase_slope_cycles_per_sample": float(np.median(slopes)),
            "phase_slope_min_cycles_per_sample": float(np.min(slopes)),
            "phase_slope_max_cycles_per_sample": float(np.max(slopes)),
            "median_phase_slope_hz_at_user_rate": float(np.median(slopes) * sample_rate_hz),
            "median_lag1_coherence": float(np.median(coherences)),
            "minimum_lag1_coherence": float(np.min(coherences)),
        }

    positive = by_offset.get(MAX_RX_PLL_OFFSET_UNITS, [])
    negative = by_offset.get(-MAX_RX_PLL_OFFSET_UNITS, [])
    repeated = len(positive) >= minimum_repeats and len(negative) >= minimum_repeats
    relative_delta = None
    expected_delta = (2 * MAX_RX_PLL_OFFSET_UNITS * RX_PLL_OFFSET_UNIT_HZ) / sample_rate_hz
    coherent = False
    if positive and negative:
        plus_median = float(np.median([row["phase_slope_cycles_per_sample"] for row in positive]))
        minus_median = float(np.median([row["phase_slope_cycles_per_sample"] for row in negative]))
        relative_delta = plus_median - minus_median
        coherent = all(row["lag1_coherence"] >= _MIN_LAG1_COHERENCE
                       for row in positive + negative)
    source_correlated = bool(
        repeated and coherent and relative_delta is not None and
        abs(relative_delta) >= _MIN_OFFSET_RESPONSE_CYCLES_PER_SAMPLE
    )
    expected_ratio = (
        abs(relative_delta) / expected_delta
        if relative_delta is not None and expected_delta > 0 else None
    )
    ordered_offsets = sorted(by_offset)
    offset_fit = _fit_group_medians(by_offset, ordered_offsets, sample_rate_hz)
    offset_fit_is_monotonic = bool(offset_fit and offset_fit["monotonic_increasing"])
    offset_fit_r_squared = offset_fit.get("r_squared") if offset_fit else None
    sideband_offset_fits = {
        "negative_and_center": _fit_group_medians(
            by_offset, [offset for offset in ordered_offsets if offset <= 0], sample_rate_hz),
        "center_and_positive": _fit_group_medians(
            by_offset, [offset for offset in ordered_offsets if offset >= 0], sample_rate_hz),
    }
    required_multilevel_offsets = {-12, -9, -6, -3, 0, 3, 6, 9, 12}
    multilevel_repeats_present = all(
        len(by_offset.get(offset, [])) >= 2
        for offset in required_multilevel_offsets
    )
    multilevel_coherent = all(
        row["lag1_coherence"] >= _MIN_LAG1_COHERENCE
        for offset in required_multilevel_offsets
        for row in by_offset.get(offset, [])
    )
    if not multilevel_repeats_present or offset_fit_r_squared is None:
        multilevel_scan_result = "INCONCLUSIVE"
    elif (multilevel_coherent and offset_fit_is_monotonic
          and offset_fit_r_squared >= 0.95):
        multilevel_scan_result = "PASS"
    else:
        multilevel_scan_result = "FAIL"
    return {
        "mission": "SDR8266-RX-001",
        "claim_class": "NATIVE-EXECUTED",
        "input_claim_class": "PHYSICAL",
        "result": "PASS" if source_correlated else "INCONCLUSIVE",
        "analysis": "relative TX PLL offset response using mean-removed lag-one complex phase",
        "minimum_repeats_each_offset": minimum_repeats,
        "offset_units_tested": sorted(by_offset),
        "captures": captures,
        "groups": groups,
        "plus_minus_delta_cycles_per_sample": relative_delta,
        "expected_plus_minus_delta_cycles_per_sample_at_user_rate": expected_delta,
        "observed_to_expected_delta_magnitude_ratio": expected_ratio,
        "relative_offset_fit": offset_fit,
        "sideband_offset_fits": sideband_offset_fits,
        "multilevel_scan_result": multilevel_scan_result,
        "sample_rate_hz_user_supplied": float(sample_rate_hz),
        "sample_rate_is_physical_measurement": False,
        "thresholds": {
            "minimum_lag1_coherence": _MIN_LAG1_COHERENCE,
            "minimum_absolute_plus_minus_delta_cycles_per_sample": _MIN_OFFSET_RESPONSE_CYCLES_PER_SAMPLE,
            "required_multilevel_offsets_units": [-12, -9, -6, -3, 0, 3, 6, 9, 12],
            "minimum_repeats_per_multilevel_offset": 2,
            "minimum_multilevel_fit_r_squared": 0.95,
        },
        "source_correlated_phase_slope": source_correlated,
        "scope": (
            "Relative sample-domain phase-slope change only. Requested TX PLL units and replay sample rate are uncalibrated; "
            "this is not absolute carrier frequency, RF power, sensitivity, bandwidth, or compliance evidence."
        ),
    }
