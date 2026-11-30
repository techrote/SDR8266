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


def _load_capture(receipt_path: Path, *,
                  allow_source_off_control: bool = False
                  ) -> tuple[dict[str, Any], dict[str, Any]]:
    receipt_path = receipt_path.resolve()
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    if receipt.get("result") != "PASS" or receipt.get("claim_class") != "PHYSICAL-FINITE-RAWBURST":
        raise ValueError(f"not a passing physical rawburst receipt: {receipt_path.name}")
    device = receipt.get("device") or {}
    if (device.get("firmware") != "sdr8266-rawburst" or
            device.get("version") not in {"0.1.0", "0.1.1", "0.1.3", "0.1.5"} or
            device.get("chip") != "ESP8266EX"):
        raise ValueError(f"unexpected rawburst target identity in {receipt_path.name}")
    # Early zero-offset CAP20 receipts predate the optional TX offset field;
    # their fixed source arm/start acknowledgments did not carry an offset.
    offset = receipt.get("source_pll_offset_units_requested", 0)
    if (not isinstance(offset, int) or isinstance(offset, bool)
            or abs(offset) > MAX_RX_PLL_OFFSET_UNITS):
        raise ValueError(f"capture receipt has invalid source offset: {receipt_path.name}")
    receiver_offset = receipt.get("receiver_pll_offset_units_requested", 0)
    if (not isinstance(receiver_offset, int) or isinstance(receiver_offset, bool)
            or abs(receiver_offset) > MAX_RX_PLL_OFFSET_UNITS):
        raise ValueError(f"capture receipt has invalid receiver offset: {receipt_path.name}")
    if receiver_offset:
        init_ack = str(receipt.get("receiver_pll_offset_init_ack", ""))
        if (f"rx_pll_offset_units={receiver_offset}" not in init_ack or
                "pll_offset_readback=false" not in init_ack or
                receipt.get("receiver_pll_offset_hardware_readback") is not False or
                receipt.get("receiver_pll_center_restore_issued") is not True):
            raise ValueError(f"receiver PLL offset or center-restore status is incomplete in {receipt_path.name}")
    source = receipt.get("source_control") or {}
    start = source.get("start") or {}
    finish = source.get("finish") or {}
    source_off_control = receipt.get("source_off_control") is True
    if source_off_control:
        if not allow_source_off_control:
            raise ValueError(f"source-off control is not valid input to an active TX-offset scan: {receipt_path.name}")
        if (offset != 0 or source or
                receipt.get("source_rf_stimulus_commanded_by_capture_host") is not False):
            raise ValueError(f"source-off control contains source activity metadata: {receipt_path.name}")
    elif not finish.get("shutdown_checks_passed"):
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
        "receiver_offset": receiver_offset,
        "source_off_control": source_off_control,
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
        "monotonic_decreasing": bool(np.all(np.diff(fit_y) < 0)),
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
            "receiver_pll_offset_units_requested": loaded["receiver_offset"],
            "relative_tx_to_rx_pll_offset_units_requested": offset - loaded["receiver_offset"],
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
    receiver_offsets = {capture["receiver_pll_offset_units_requested"] for capture in captures}
    if len(receiver_offsets) > 1:
        raise ValueError("offset analysis cannot mix receiver PLL settings")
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
        "receiver_pll_offset_units_requested": next(iter(receiver_offsets), 0),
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


def analyze_receiver_lo_offset_scan(
    receipt_paths: Iterable[Path], sample_rate_hz: float, *,
    expected_receiver_offset_units: int, expected_source_offsets_units: Iterable[int],
    minimum_repeats: int = 2, minimum_absolute_relative_offset_units: int = 6,
) -> dict[str, Any]:
    """Qualify a controlled TX-offset scan with the RX LO kept away from DC."""
    if not math.isfinite(sample_rate_hz) or sample_rate_hz <= 0:
        raise ValueError("sample_rate_hz must be finite and positive")
    if (not isinstance(expected_receiver_offset_units, int) or
            isinstance(expected_receiver_offset_units, bool) or
            abs(expected_receiver_offset_units) > MAX_RX_PLL_OFFSET_UNITS):
        raise ValueError("expected receiver PLL offset must be within -12..12 units")
    if (not isinstance(minimum_repeats, int) or isinstance(minimum_repeats, bool)
            or minimum_repeats < 1):
        raise ValueError("minimum_repeats must be a positive integer")
    if (not isinstance(minimum_absolute_relative_offset_units, int) or
            isinstance(minimum_absolute_relative_offset_units, bool) or
            minimum_absolute_relative_offset_units < 1):
        raise ValueError("minimum absolute relative offset must be a positive integer")
    offsets = list(expected_source_offsets_units)
    if (len(offsets) < 3 or len(set(offsets)) != len(offsets) or
            any(not isinstance(value, int) or isinstance(value, bool) or
                abs(value) > MAX_RX_PLL_OFFSET_UNITS for value in offsets)):
        raise ValueError("at least three unique source PLL settings within -12..12 are required")
    relative_units = [value - expected_receiver_offset_units for value in offsets]
    if min(abs(value) for value in relative_units) < minimum_absolute_relative_offset_units:
        raise ValueError("requested TX/RX offsets approach DC more closely than the preregistered limit")

    captures: list[dict[str, Any]] = []
    by_offset: dict[int, list[dict[str, Any]]] = {}
    seen_receipt_paths: set[Path] = set()
    for path in receipt_paths:
        receipt_path = Path(path).resolve()
        if receipt_path in seen_receipt_paths:
            raise ValueError(f"duplicate capture receipt supplied: {receipt_path.name}")
        seen_receipt_paths.add(receipt_path)
        loaded, _identity = _load_capture(receipt_path)
        receipt = loaded["receipt"]
        if loaded["receiver_offset"] != expected_receiver_offset_units:
            raise ValueError(f"unexpected receiver PLL setting in {Path(path).name}")
        offset = int(loaded["offset"])
        if offset not in offsets:
            raise ValueError(f"unexpected source PLL setting in {Path(path).name}")
        estimate = estimate_phase_slope(loaded["iq"])
        relative = offset - expected_receiver_offset_units
        row = {
            "receipt_file": _portable_path(loaded["receipt_path"]),
            "payload_file": _portable_path(loaded["payload_path"]),
            "payload_sha256": receipt["payload_sha256"],
            "sample_count": estimate["sample_count"],
            "source_pll_offset_units_requested": offset,
            "receiver_pll_offset_units_requested": expected_receiver_offset_units,
            "relative_tx_to_rx_pll_offset_units_requested": relative,
            "relative_offset_hz_at_nominal_unit_scale": relative * RX_PLL_OFFSET_UNIT_HZ,
            "relative_offset_hz_is_calibrated": False,
            "phase_slope_cycles_per_sample": estimate["phase_slope_cycles_per_sample"],
            "phase_cycles_across_capture_at_user_rate": (
                estimate["phase_slope_cycles_per_sample"] * estimate["sample_count"]
            ),
            "phase_slope_hz_at_user_rate": estimate["phase_slope_cycles_per_sample"] * sample_rate_hz,
            "lag1_coherence": estimate["lag1_coherence"],
        }
        captures.append(row)
        by_offset.setdefault(offset, []).append(row)

    ordered_offsets = sorted(offsets)
    groups: dict[str, dict[str, Any]] = {}
    for offset in ordered_offsets:
        rows = by_offset.get(offset, [])
        slopes = np.asarray([row["phase_slope_cycles_per_sample"] for row in rows], dtype=np.float64)
        coherences = np.asarray([row["lag1_coherence"] for row in rows], dtype=np.float64)
        groups[str(offset)] = {
            "capture_count": len(rows),
            "relative_tx_to_rx_pll_offset_units_requested": offset - expected_receiver_offset_units,
            "median_phase_slope_cycles_per_sample": float(np.median(slopes)) if len(slopes) else None,
            "minimum_lag1_coherence": float(np.min(coherences)) if len(coherences) else None,
        }

    fit = _fit_group_medians(by_offset, ordered_offsets, sample_rate_hz)
    complete = all(len(by_offset.get(offset, [])) >= minimum_repeats for offset in ordered_offsets)
    coherent = bool(captures) and all(row["lag1_coherence"] >= _MIN_LAG1_COHERENCE for row in captures)
    monotonic = bool(fit and (fit["monotonic_increasing"] or fit["monotonic_decreasing"]))
    r_squared = fit.get("r_squared") if fit else None
    result = (
        "INCONCLUSIVE" if not complete else
        "PASS" if coherent and monotonic and r_squared is not None and r_squared >= 0.95 else
        "FAIL"
    )
    minimum_sample_count = min((row["sample_count"] for row in captures), default=0)
    minimum_expected_cycles = (
        min(abs(value) for value in relative_units) * RX_PLL_OFFSET_UNIT_HZ *
        minimum_sample_count / sample_rate_hz
    )
    return {
        "mission": "SDR8266-RX-001",
        "claim_class": "NATIVE-EXECUTED",
        "input_claim_class": "PHYSICAL",
        "result": result,
        "analysis": "controlled TX PLL scan with a fixed nonzero RX PLL offset; mean-removed lag-one phase",
        "receiver_pll_offset_units_requested": expected_receiver_offset_units,
        "source_pll_offset_units_required": ordered_offsets,
        "relative_tx_to_rx_pll_offset_units_requested": {
            str(offset): offset - expected_receiver_offset_units for offset in ordered_offsets
        },
        "minimum_repeats_per_source_offset": minimum_repeats,
        "offset_fit": fit,
        "groups": groups,
        "captures": captures,
        "minimum_lag1_coherence": min((row["lag1_coherence"] for row in captures), default=None),
        "minimum_expected_phase_cycles_across_capture_at_user_rate": minimum_expected_cycles,
        "sample_rate_hz_user_supplied": float(sample_rate_hz),
        "sample_rate_is_physical_measurement": False,
        "thresholds": {
            "minimum_lag1_coherence": _MIN_LAG1_COHERENCE,
            "monotonic_in_either_orientation": True,
            "minimum_offset_fit_r_squared": 0.95,
            "minimum_absolute_relative_pll_offset_units": minimum_absolute_relative_offset_units,
            "minimum_repeats_per_source_offset": minimum_repeats,
        },
        "scope": (
            "Relative sample-domain response to requested TX/RX PLL settings only. RX PLL firmware control has no "
            "hardware readback; PLL units and replay rate are uncalibrated. This is not absolute frequency, RF power, "
            "sensitivity, bandwidth, continuous-capture or compliance evidence."
        ),
    }


def analyze_fixed_tx_receiver_lo_scan(
    receipt_paths: Iterable[Path], sample_rate_hz: float, *,
    expected_source_offset_units: int,
    expected_receiver_offsets_units: Iterable[int],
    receiver_offset_sequence: Iterable[int],
    minimum_repeats: int = 12,
) -> dict[str, Any]:
    """Compare CAP20 phase-slope spread at fixed TX and interleaved RX offsets.

    This is a diagnostic of the near-DC hypothesis, not a calibrated tuning
    result. The expected plan has two symmetric near-DC conditions and one
    farther condition, with one capture at each condition per balanced block.
    """
    if not math.isfinite(sample_rate_hz) or sample_rate_hz <= 0:
        raise ValueError("sample_rate_hz must be finite and positive")
    if (not isinstance(expected_source_offset_units, int) or
            isinstance(expected_source_offset_units, bool) or
            abs(expected_source_offset_units) > MAX_RX_PLL_OFFSET_UNITS):
        raise ValueError("fixed source PLL offset must be within -12..12 units")
    if (not isinstance(minimum_repeats, int) or isinstance(minimum_repeats, bool)
            or minimum_repeats < 2):
        raise ValueError("minimum_repeats must be an integer of at least two")
    paths = list(receipt_paths)

    receiver_offsets = list(expected_receiver_offsets_units)
    sequence = list(receiver_offset_sequence)
    if (len(receiver_offsets) != 3 or len(set(receiver_offsets)) != 3 or
            any(not isinstance(value, int) or isinstance(value, bool) or
                abs(value) > MAX_RX_PLL_OFFSET_UNITS for value in receiver_offsets)):
        raise ValueError("exactly three unique RX PLL settings within -12..12 are required")
    relative_units = {
        value: expected_source_offset_units - value for value in receiver_offsets
    }


    distances = sorted(abs(value) for value in relative_units.values())
    if distances[0] == 0 or distances[0] != distances[1] or distances[2] <= distances[1]:
        raise ValueError("RX settings must define two symmetric near offsets and one farther control")
    if (not sequence or any(not isinstance(value, int) or isinstance(value, bool)
                            or value not in receiver_offsets for value in sequence)):
        raise ValueError("receiver offset sequence contains an unexpected setting")
    if len(sequence) != len(paths):
        raise ValueError("receiver offset sequence length must match the capture receipt count")
    if len(sequence) % len(receiver_offsets):
        raise ValueError("receiver offset sequence must contain complete balanced blocks")
    for index in range(0, len(sequence), len(receiver_offsets)):
        if set(sequence[index:index + len(receiver_offsets)]) != set(receiver_offsets):
            raise ValueError("each interleaved block must contain every RX setting exactly once")
    if len(sequence) // len(receiver_offsets) < minimum_repeats:
        raise ValueError("receiver offset sequence has fewer than the required repeats")

    captures: list[dict[str, Any]] = []
    by_receiver: dict[int, list[dict[str, Any]]] = {value: [] for value in receiver_offsets}
    seen_receipt_paths: set[Path] = set()
    for index, (path, expected_rx_offset) in enumerate(zip(paths, sequence), start=1):
        receipt_path = Path(path).resolve()
        if receipt_path in seen_receipt_paths:
            raise ValueError(f"duplicate capture receipt supplied: {receipt_path.name}")
        seen_receipt_paths.add(receipt_path)
        loaded, _identity = _load_capture(receipt_path)
        if loaded["offset"] != expected_source_offset_units:
            raise ValueError(f"unexpected TX setting in {receipt_path.name}")
        if loaded["receiver_offset"] != expected_rx_offset:
            raise ValueError(f"unexpected RX setting in ordered capture {index}: {receipt_path.name}")
        estimate = estimate_phase_slope(loaded["iq"])
        relative = expected_source_offset_units - expected_rx_offset
        row = {
            "sequence_index": index,
            "receipt_file": _portable_path(loaded["receipt_path"]),
            "payload_file": _portable_path(loaded["payload_path"]),
            "payload_sha256": loaded["receipt"]["payload_sha256"],
            "sample_count": estimate["sample_count"],
            "source_pll_offset_units_requested": expected_source_offset_units,
            "receiver_pll_offset_units_requested": expected_rx_offset,
            "relative_tx_to_rx_pll_offset_units_requested": relative,
            "relative_offset_hz_at_nominal_unit_scale": relative * RX_PLL_OFFSET_UNIT_HZ,
            "relative_offset_hz_is_calibrated": False,
            "phase_slope_cycles_per_sample": estimate["phase_slope_cycles_per_sample"],
            "phase_cycles_across_capture_at_user_rate": (
                estimate["phase_slope_cycles_per_sample"] * estimate["sample_count"]
            ),
            "phase_slope_hz_at_user_rate": (
                estimate["phase_slope_cycles_per_sample"] * sample_rate_hz
            ),
            "lag1_coherence": estimate["lag1_coherence"],
            "dc_magnitude_relative": estimate["dc_magnitude_relative"],
            "centered_rms_relative": estimate["centered_rms_relative"],
        }
        captures.append(row)
        by_receiver[expected_rx_offset].append(row)

    groups: dict[str, dict[str, Any]] = {}
    medians: dict[int, float] = {}
    deviations: dict[int, np.ndarray] = {}
    for receiver_offset in receiver_offsets:
        rows = by_receiver[receiver_offset]
        slopes = np.asarray([row["phase_slope_cycles_per_sample"] for row in rows],
                            dtype=np.float64)
        coherences = np.asarray([row["lag1_coherence"] for row in rows], dtype=np.float64)
        median_slope = float(np.median(slopes))
        mad = float(np.median(np.abs(slopes - median_slope)))
        signs = np.sign(slopes).astype(int)
        median_sign = int(np.sign(median_slope))
        sign_reversals = (int(np.count_nonzero(signs != median_sign))
                          if median_sign else int(np.count_nonzero(signs)))
        sign_consistency = (float(max(np.count_nonzero(signs > 0),
                                      np.count_nonzero(signs < 0)) / len(signs))
                            if len(signs) else 0.0)
        medians[receiver_offset] = median_slope
        deviations[receiver_offset] = np.abs(slopes - median_slope)
        groups[str(receiver_offset)] = {
            "capture_count": len(rows),
            "relative_tx_to_rx_pll_offset_units_requested": relative_units[receiver_offset],
            "median_phase_slope_cycles_per_sample": median_slope,
            "median_phase_cycles_across_capture_at_user_rate": float(
                np.median([row["phase_cycles_across_capture_at_user_rate"] for row in rows])
            ),
            "minimum_phase_slope_cycles_per_sample": float(np.min(slopes)),
            "maximum_phase_slope_cycles_per_sample": float(np.max(slopes)),
            "median_absolute_deviation_cycles_per_sample": mad,
            "sign_reversals_from_group_median": sign_reversals,
            "dominant_sign_fraction": sign_consistency,
            "minimum_lag1_coherence": float(np.min(coherences)),
            "median_lag1_coherence": float(np.median(coherences)),
        }

    closest_distance = distances[0]
    near_offsets = [value for value in receiver_offsets
                    if abs(relative_units[value]) == closest_distance]
    far_offset = next(value for value in receiver_offsets
                      if abs(relative_units[value]) == distances[2])
    far_mad = groups[str(far_offset)]["median_absolute_deviation_cycles_per_sample"]
    spread_comparisons: dict[str, dict[str, Any]] = {}
    block_count = len(sequence) // len(receiver_offsets)
    for receiver_offset in near_offsets:
        near_mad = groups[str(receiver_offset)]["median_absolute_deviation_cycles_per_sample"]
        ratio = (float(near_mad / far_mad) if far_mad > 0.0 else
                 (1.0 if near_mad == 0.0 else None))
        block_wins = 0
        for block_index in range(block_count):
            absolute_index = block_index * len(receiver_offsets)
            block_offsets = sequence[absolute_index:absolute_index + len(receiver_offsets)]
            block_wins += (deviations[receiver_offset][block_index] >
                           deviations[far_offset][block_index])
        spread_comparisons[str(receiver_offset)] = {
            "relative_offset_units_requested": relative_units[receiver_offset],
            "mad_to_far_control_ratio": ratio,
            "near_mad_exceeds_far_mad": near_mad > far_mad,
            "blocks_with_greater_absolute_deviation_than_far": int(block_wins),
            "fraction_of_balanced_blocks_with_greater_deviation": float(block_wins / block_count),
        }

    complete = all(len(by_receiver[value]) >= minimum_repeats for value in receiver_offsets)
    coherent = bool(captures) and all(row["lag1_coherence"] >= _MIN_LAG1_COHERENCE
                                      for row in captures)
    far_sign_threshold = (minimum_repeats - 1.0) / minimum_repeats
    far_stable = groups[str(far_offset)]["dominant_sign_fraction"] >= far_sign_threshold
    supported = (complete and coherent and far_stable and all(
        (comparison["mad_to_far_control_ratio"] is None or
         comparison["mad_to_far_control_ratio"] >= 3.0) and
        comparison["fraction_of_balanced_blocks_with_greater_deviation"] >= (2.0 / 3.0)
        for comparison in spread_comparisons.values()))
    not_observed = (complete and coherent and far_stable and all(
        comparison["mad_to_far_control_ratio"] is not None and
        comparison["mad_to_far_control_ratio"] <= 1.5 and
        groups[receiver]["sign_reversals_from_group_median"] <= 1 and
        comparison["fraction_of_balanced_blocks_with_greater_deviation"] < 0.5
        for receiver, comparison in spread_comparisons.items()))
    hypothesis_result = (
        "SUPPORTED" if supported else
        "NOT_OBSERVED_IN_THIS_TEST" if not_observed else
        "INCONCLUSIVE"
    )
    return {
        "mission": "SDR8266-RX-001",
        "claim_class": "NATIVE-EXECUTED",
        "input_claim_class": "PHYSICAL",
        "result": "INCONCLUSIVE",
        "hypothesis": "near-DC relative offsets increase finite-record phase-slope spread",
        "hypothesis_result": hypothesis_result,
        "analysis": "fixed requested TX offset; interleaved RX-offset groups; mean-removed lag-one phase",
        "source_pll_offset_units_requested": expected_source_offset_units,
        "receiver_pll_offsets_units_requested": receiver_offsets,
        "relative_tx_to_rx_pll_offsets_units_requested": {
            str(value): relative_units[value] for value in receiver_offsets
        },
        "minimum_repeats_per_rx_setting": minimum_repeats,
        "balanced_block_count": block_count,
        "groups": groups,
        "near_dc_spread_comparison": {
            "near_receiver_offsets_units_requested": near_offsets,
            "far_control_receiver_offset_units_requested": far_offset,
            "far_control_dominant_sign_fraction": groups[str(far_offset)]["dominant_sign_fraction"],
            "comparisons": spread_comparisons,
        },
        "captures": captures,
        "minimum_lag1_coherence": min((row["lag1_coherence"] for row in captures), default=None),
        "sample_rate_hz_user_supplied": float(sample_rate_hz),
        "sample_rate_is_physical_measurement": False,
        "thresholds": {
            "minimum_lag1_coherence_for_diagnostic_eligibility": _MIN_LAG1_COHERENCE,
            "minimum_repeats_per_rx_setting": minimum_repeats,
            "far_control_minimum_dominant_sign_fraction": far_sign_threshold,
            "near_to_far_mad_ratio_for_support": 3.0,
            "near_deviation_exceeds_far_fraction_for_support": 2.0 / 3.0,
            "near_to_far_mad_ratio_for_not_observed": 1.5,
        },
        "scope": (
            "Diagnostic evidence about sample-domain phase-slope spread at requested relative TX/RX settings. "
            "RX PLL requests have no synthesizer readback, TX PLL settings are uncalibrated, and the supplied "
            "40 MS/s replay rate is not a physical measurement. This cannot establish absolute frequency, RF "
            "power, sensitivity, bandwidth, continuous capture or compliance."
        ),
    }

def analyze_cross_common_mode_plus6_scan(
    receipt_paths: Iterable[Path], sample_rate_hz: float, *,
    conditions: Iterable[dict[str, Any]],
    sequence: Iterable[dict[str, Any]],
    minimum_repeats: int = 12,
    minimum_lag1_coherence: float = 0.8,
    support_mad_ratio: float = 3.0,
    support_block_fraction: float = 2.0 / 3.0,
    not_observed_mad_ratio: float = 1.5,
    not_observed_max_sign_reversals: int = 1,
    not_observed_max_block_fraction: float = 0.5,
    control_minimum_sign_fraction: float = 11.0 / 12.0,
) -> dict[str, Any]:
    """Compare relative +6 variability at two TX/RX common modes.

    The two +6 cases have matched +18 controls at the same requested TX
    offset. A separate -6 condition checks the opposite near-DC side. Centered
    RMS and DC magnitude are retained as diagnostics; weak-energy records are
    never discarded.
    """
    if not math.isfinite(sample_rate_hz) or sample_rate_hz <= 0:
        raise ValueError("sample_rate_hz must be finite and positive")
    if (not isinstance(minimum_repeats, int) or isinstance(minimum_repeats, bool)
            or minimum_repeats < 2):
        raise ValueError("minimum_repeats must be an integer of at least two")
    if not (0.0 < minimum_lag1_coherence <= 1.0):
        raise ValueError("minimum_lag1_coherence must be within (0, 1]")

    expected = {
        "plus6_tx6_rx0": (6, 0, 6, "positive"),
        "plus6_tx12_rx6": (12, 6, 6, "positive"),
        "minus6_tx6_rx12": (6, 12, -6, "negative"),
        "far18_tx6_rxminus12": (6, -12, 18, "far"),
        "far18_tx12_rxminus6": (12, -6, 18, "far"),
    }
    condition_rows = list(conditions)
    if len(condition_rows) != len(expected):
        raise ValueError("exactly five preregistered common-mode conditions are required")
    condition_map: dict[str, dict[str, Any]] = {}
    for row in condition_rows:
        if not isinstance(row, dict):
            raise ValueError("condition definitions must be JSON objects")
        condition_id = row.get("condition_id")
        if condition_id not in expected or condition_id in condition_map:
            raise ValueError("condition definitions contain an unknown or duplicate setting")
        tx, rx, relative, role = expected[condition_id]
        if (row.get("source_pll_offset_units_requested") != tx or
                row.get("receiver_pll_offset_units_requested") != rx or
                row.get("relative_tx_to_rx_pll_offset_units_requested") != relative):
            raise ValueError(f"condition settings disagree with registered matrix: {condition_id}")
        condition_map[str(condition_id)] = row
    if set(condition_map) != set(expected):
        raise ValueError("condition definitions do not contain the full five-setting matrix")

    schedule = list(sequence)
    paths = [Path(path).resolve() for path in receipt_paths]
    expected_capture_count = len(expected) * minimum_repeats
    if len(schedule) != len(paths):
        raise ValueError("ordered condition sequence length must match capture receipt count")
    if len(schedule) != expected_capture_count:
        raise ValueError("capture set does not contain the registered repeats for all conditions")
    if len(schedule) % len(expected):
        raise ValueError("condition sequence must contain complete balanced blocks")
    block_count = len(schedule) // len(expected)
    for block_index in range(block_count):
        block = schedule[block_index * len(expected):(block_index + 1) * len(expected)]
        if {row.get("condition_id") for row in block} != set(expected):
            raise ValueError("every balanced block must contain each condition exactly once")
        for position, row in enumerate(block, start=1):
            if (row.get("block_index") != block_index + 1 or
                    row.get("position_in_block") != position or
                    row.get("capture_index") != block_index * len(expected) + position):
                raise ValueError("sequence indexes or block positions are invalid")

    captures: list[dict[str, Any]] = []
    by_condition: dict[str, list[dict[str, Any]]] = {key: [] for key in expected}
    seen: set[Path] = set()
    for index, (receipt_path, schedule_row) in enumerate(zip(paths, schedule), start=1):
        if receipt_path in seen:
            raise ValueError(f"duplicate capture receipt supplied: {receipt_path.name}")
        seen.add(receipt_path)
        condition_id = str(schedule_row.get("condition_id"))
        condition = condition_map[condition_id]
        loaded, _identity = _load_capture(receipt_path)
        tx_offset = int(condition["source_pll_offset_units_requested"])
        rx_offset = int(condition["receiver_pll_offset_units_requested"])
        if loaded["offset"] != tx_offset or loaded["receiver_offset"] != rx_offset:
            raise ValueError(f"capture settings disagree with preregistered condition {condition_id}")
        receipt = loaded["receipt"]
        if receipt.get("sample_count") != 2048:
            raise ValueError(f"capture sample count is not the preregistered 2048 in {receipt_path.name}")
        if receipt.get("receiver_pll_offset_hardware_readback") is not False:
            raise ValueError(f"RX hardware readback status is missing or misleading in {receipt_path.name}")
        if receipt.get("radio_state_after_capture") != "off":
            raise ValueError(f"receiver radio-off state is not recorded in {receipt_path.name}")

        source = receipt.get("source_control") or {}
        gate = source.get("capture_gate_check") or {}
        timing = source.get("capture_timing") or {}
        start = source.get("start") or {}
        initial_firmware = start.get("initial_firmware") or {}
        finish = source.get("finish") or {}
        final_firmware = finish.get("final_firmware") or {}
        if (gate.get("tx_active_readback") is not True or
                gate.get("tone_gate_register_readback") is not True or
                gate.get("remaining_us_lower_bound_at_host_reply", 0) < 2500 or
                gate.get("pulse_duration_ms") != 30 or
                initial_firmware.get("version") != "0.1.18"):
            raise ValueError(f"source capture-gate admission is incomplete in {receipt_path.name}")
        if (timing.get("gate_readback_reply_to_cap20_write_ms") is None or
                "mode=rawburst-window" not in str(start.get("start_ack", "")) or
                start.get("source_pll_offset_units_requested") != tx_offset or
                finish.get("shutdown_checks_passed") is not True or
                finish.get("pll_offset_center_restore_verified") is not True or
                final_firmware.get("radio") != "off" or
                final_firmware.get("tx_pll_offset_units") != 0):
            raise ValueError(f"bounded TX window/stop/center restoration is incomplete in {receipt_path.name}")

        estimate = estimate_phase_slope(loaded["iq"])
        row = {
            "capture_index": int(schedule_row["capture_index"]),
            "block_index": int(schedule_row["block_index"]),
            "position_in_block": int(schedule_row["position_in_block"]),
            "condition_id": condition_id,
            "receipt_file": _portable_path(receipt_path),
            "payload_file": _portable_path(loaded["payload_path"]),
            "payload_sha256": receipt["payload_sha256"],
            "sample_count": estimate["sample_count"],
            "source_pll_offset_units_requested": tx_offset,
            "receiver_pll_offset_units_requested": rx_offset,
            "relative_tx_to_rx_pll_offset_units_requested": tx_offset - rx_offset,
            "relative_offset_hz_at_nominal_unit_scale": (
                (tx_offset - rx_offset) * RX_PLL_OFFSET_UNIT_HZ
            ),
            "relative_offset_hz_is_calibrated": False,
            "phase_slope_cycles_per_sample": estimate["phase_slope_cycles_per_sample"],
            "phase_cycles_across_capture_at_user_rate": (
                estimate["phase_slope_cycles_per_sample"] * estimate["sample_count"]
            ),
            "phase_slope_hz_at_user_rate": (
                estimate["phase_slope_cycles_per_sample"] * sample_rate_hz
            ),
            "lag1_coherence": estimate["lag1_coherence"],
            "dc_magnitude_relative": estimate["dc_magnitude_relative"],
            "centered_rms_relative": estimate["centered_rms_relative"],
            "gate_margin_lower_bound_at_host_reply_us": (
                gate["remaining_us_lower_bound_at_host_reply"]
            ),
            "gate_readback_reply_to_cap20_write_ms": (
                timing["gate_readback_reply_to_cap20_write_ms"]
            ),
        }
        captures.append(row)
        by_condition[condition_id].append(row)

    groups: dict[str, dict[str, Any]] = {}
    for condition_id, rows in by_condition.items():
        if len(rows) != minimum_repeats:
            raise ValueError(f"condition {condition_id} does not have exactly {minimum_repeats} records")
        slopes = np.asarray([row["phase_slope_cycles_per_sample"] for row in rows], dtype=np.float64)
        coherences = np.asarray([row["lag1_coherence"] for row in rows], dtype=np.float64)
        median = float(np.median(slopes))
        mad = float(np.median(np.abs(slopes - median)))
        signs = np.sign(slopes).astype(int)
        median_sign = int(np.sign(median))
        reversals = (int(np.count_nonzero(signs != median_sign)) if median_sign
                     else int(np.count_nonzero(signs)))
        dominant_fraction = float(
            max(np.count_nonzero(signs > 0), np.count_nonzero(signs < 0)) / len(signs)
        )
        groups[condition_id] = {
            "capture_count": len(rows),
            "source_pll_offset_units_requested": condition_map[condition_id][
                "source_pll_offset_units_requested"],
            "receiver_pll_offset_units_requested": condition_map[condition_id][
                "receiver_pll_offset_units_requested"],
            "relative_tx_to_rx_pll_offset_units_requested": condition_map[condition_id][
                "relative_tx_to_rx_pll_offset_units_requested"],
            "median_phase_slope_cycles_per_sample": median,
            "median_absolute_deviation_cycles_per_sample": mad,
            "minimum_phase_slope_cycles_per_sample": float(np.min(slopes)),
            "maximum_phase_slope_cycles_per_sample": float(np.max(slopes)),
            "sign_reversals_from_group_median": reversals,
            "dominant_sign_fraction": dominant_fraction,
            "minimum_lag1_coherence": float(np.min(coherences)),
            "median_lag1_coherence": float(np.median(coherences)),
            "median_centered_rms_relative": float(np.median([
                row["centered_rms_relative"] for row in rows
            ])),
            "median_dc_magnitude_relative": float(np.median([
                row["dc_magnitude_relative"] for row in rows
            ])),
        }

    matched_controls = {
        "plus6_tx6_rx0": "far18_tx6_rxminus12",
        "plus6_tx12_rx6": "far18_tx12_rxminus6",
        "minus6_tx6_rx12": "far18_tx6_rxminus12",
    }
    block_deviation_comparisons: dict[str, dict[str, Any]] = {}
    condition_status: dict[str, str] = {}
    for condition_id, control_id in matched_controls.items():
        test_mad = groups[condition_id]["median_absolute_deviation_cycles_per_sample"]
        control_mad = groups[control_id]["median_absolute_deviation_cycles_per_sample"]
        ratio = (float(test_mad / control_mad) if control_mad > 0.0 else
                 (1.0 if test_mad == 0.0 else None))
        wins = 0
        for block_index in range(block_count):
            block_rows = [row for row in captures if row["block_index"] == block_index + 1]
            test_row = next(row for row in block_rows if row["condition_id"] == condition_id)
            control_row = next(row for row in block_rows if row["condition_id"] == control_id)
            test_deviation = abs(
                test_row["phase_slope_cycles_per_sample"] -
                groups[condition_id]["median_phase_slope_cycles_per_sample"]
            )
            control_deviation = abs(
                control_row["phase_slope_cycles_per_sample"] -
                groups[control_id]["median_phase_slope_cycles_per_sample"]
            )
            wins += int(test_deviation > control_deviation)
        fraction = wins / block_count
        elevated = (
            ratio is None and test_mad > 0.0 or
            ratio is not None and ratio >= support_mad_ratio
        ) and fraction >= support_block_fraction
        not_elevated = (
            ratio is not None and ratio <= not_observed_mad_ratio and
            groups[condition_id]["sign_reversals_from_group_median"] <=
            not_observed_max_sign_reversals and
            fraction < not_observed_max_block_fraction
        )
        condition_status[condition_id] = (
            "ELEVATED" if elevated else "NOT_ELEVATED" if not_elevated else "AMBIGUOUS"
        )
        block_deviation_comparisons[condition_id] = {
            "matched_far_control_condition_id": control_id,
            "mad_to_matched_far_control_ratio": ratio,
            "test_mad_exceeds_matched_control": test_mad > control_mad,
            "blocks_with_greater_absolute_deviation_than_control": wins,
            "fraction_of_balanced_blocks_with_greater_deviation": fraction,
            "assessment": condition_status[condition_id],
        }

    all_coherent = bool(captures) and all(
        row["lag1_coherence"] >= minimum_lag1_coherence for row in captures
    )
    controls_stable = all(
        groups[control_id]["dominant_sign_fraction"] >= control_minimum_sign_fraction
        for control_id in ("far18_tx6_rxminus12", "far18_tx12_rxminus6")
    )
    negative_stable = condition_status["minus6_tx6_rx12"] == "NOT_ELEVATED"
    positive_statuses = (
        condition_status["plus6_tx6_rx0"],
        condition_status["plus6_tx12_rx6"],
    )
    eligible = all_coherent and controls_stable
    positive_result = "INCONCLUSIVE"
    if eligible:
        if all(status == "ELEVATED" for status in positive_statuses):
            positive_result = "SUPPORTS_ACROSS_COMMON_MODES"
        elif all(status == "NOT_ELEVATED" for status in positive_statuses):
            positive_result = "NOT_OBSERVED_IN_THIS_TEST"
        elif positive_statuses == ("ELEVATED", "NOT_ELEVATED"):
            positive_result = "RX_ZERO_CONDITION_SPECIFIC"
        elif positive_statuses == ("NOT_ELEVATED", "ELEVATED"):
            positive_result = "ALTERNATE_COMMON_MODE_SPECIFIC"

    symmetry_result = "INCONCLUSIVE"
    if eligible and positive_result == "SUPPORTS_ACROSS_COMMON_MODES":
        symmetry_result = (
            "SUPPORTS_SYMMETRIC_NEAR_DC_SPREAD" if not negative_stable else
            "SUPPORTS_POSITIVE_RELATIVE_ASYMMETRY"
        )
    elif (eligible and positive_result == "NOT_OBSERVED_IN_THIS_TEST" and negative_stable):
        symmetry_result = "NOT_OBSERVED_IN_THIS_TEST"

    return {
        "mission": "SDR8266-RX-001",
        "experiment": "RAWBURST-CROSS-COMMONMODE-PLUS6-001",
        "claim_class": "NATIVE-EXECUTED",
        "input_claim_class": "PHYSICAL",
        "result": "INCONCLUSIVE",
        "capture_integrity_result": "PASS",
        "diagnostic_eligibility": "ELIGIBLE" if eligible else "INCONCLUSIVE",
        "relative_plus6_result": positive_result,
        "near_dc_symmetry_result": symmetry_result,
        "all_captures_meet_coherence_screen": all_coherent,
        "control_signs_meet_threshold": controls_stable,
        "minimum_lag1_coherence": min(row["lag1_coherence"] for row in captures),
        "sample_rate_hz_user_supplied": float(sample_rate_hz),
        "sample_rate_is_physical_measurement": False,
        "minimum_repeats_per_condition": minimum_repeats,
        "balanced_block_count": block_count,
        "groups": groups,
        "matched_control_comparisons": block_deviation_comparisons,
        "captures": captures,
        "thresholds": {
            "minimum_lag_one_coherence_for_diagnostic_eligibility": minimum_lag1_coherence,
            "minimum_repeats_per_condition": minimum_repeats,
            "control_minimum_dominant_sign_fraction": control_minimum_sign_fraction,
            "positive_to_matched_far_mad_ratio_for_support": support_mad_ratio,
            "positive_deviation_exceeds_matched_far_fraction_for_support": support_block_fraction,
            "near_to_matched_far_mad_ratio_for_not_observed": not_observed_mad_ratio,
            "not_observed_max_sign_reversals": not_observed_max_sign_reversals,
            "not_observed_max_block_deviation_fraction": not_observed_max_block_fraction,
        },
        "scope": (
            "Requested TX/RX PLL settings and the supplied 40 MS/s replay rate are uncalibrated. RX PLL "
            "hardware readback is unavailable. Centered RMS and DC magnitude are relative code-domain "
            "diagnostics. This cannot establish absolute RF frequency, amplitude, sensitivity, bandwidth, "
            "continuous acquisition or compliance."
        ),
    }
