#!/usr/bin/env python3
"""Independently verify the retained fixed-TX Board A RX-LO CAP20 screen.

This verifier deliberately uses only the Python standard library. It does not
import the production scan analyzer, rawburst decoder, or phase-slope routine.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import sys
import zlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
PREREG_SCHEMA = "sdr8266-fixedtx-rxlo-source-control-preregistration/1"
RUN_SCHEMA = "sdr8266-fixedtx-rxlo-source-control-run/1"
ANALYSIS_SCHEMA = "sdr8266-fixedtx-rxlo-source-control-analysis/1"
RUN_SUMMARY_RESULT = "CAPTURES_COMPLETE_PENDING_ANALYSIS"
EXPECTED_CAPTURE_COUNT = 24
EXPECTED_PAIR_COUNT = 12
EXPECTED_SAMPLE_COUNT = 2048
EXPECTED_RX_OFFSETS = (6, -6, 12)
EXPECTED_RX_PROFILE = ("Board A", "sdr8266-rawburst", "0.1.3")
EXPECTED_TX_PROFILE = ("Board B", "sdr8266-tx-fixed-2412", "0.1.18")
METRIC_ABS_TOLERANCE = 5e-7
METRIC_REL_TOLERANCE = 5e-6


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest().upper()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _read_json(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read {label}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{label} must contain a JSON object")
    return value


def _repo_file(repo_root: Path, value: str, label: str) -> Path:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{label} path is missing")
    candidate = Path(value)
    if candidate.is_absolute():
        raise ValueError(f"{label} path must be repository-relative")
    resolved = (repo_root / candidate).resolve()
    try:
        resolved.relative_to(repo_root)
    except ValueError as exc:
        raise ValueError(f"{label} path escapes the repository") from exc
    if not resolved.is_file():
        raise ValueError(f"{label} file is missing: {value}")
    return resolved


def _repo_name(path: Path, repo_root: Path) -> str:
    try:
        return path.resolve().relative_to(repo_root.resolve()).as_posix()
    except ValueError as exc:
        raise ValueError(f"artifact is outside repository: {path}") from exc


def _check_hash(path: Path, expected: Any, label: str) -> str:
    actual = _sha256_file(path)
    if not isinstance(expected, str) or expected.upper() != actual:
        raise ValueError(f"{label} SHA-256 mismatch")
    return actual


def unpack_cap20(payload: bytes, sample_count: int) -> list[tuple[float, float]]:
    """Unpack LSB-first 20-bit signed-10 I/B words without the production decoder."""
    if (not isinstance(sample_count, int) or isinstance(sample_count, bool)
            or not 1 <= sample_count <= 2048):
        raise ValueError("CAP20 sample count must be an integer in 1..2048")
    expected_length = (sample_count * 20 + 7) // 8
    if len(payload) != expected_length:
        raise ValueError("CAP20 payload length does not match sample count")
    packed = int.from_bytes(payload, byteorder="little", signed=False)
    meaningful_bits = sample_count * 20
    if packed >> meaningful_bits:
        raise ValueError("CAP20 trailing pad bits are nonzero")
    samples: list[tuple[float, float]] = []
    for index in range(sample_count):
        word = (packed >> (20 * index)) & 0xFFFFF
        raw_i = word & 0x3FF
        raw_b = (word >> 10) & 0x3FF
        signed_i = raw_i if raw_i < 0x200 else raw_i - 0x400
        signed_b = raw_b if raw_b < 0x200 else raw_b - 0x400
        samples.append((signed_i / 512.0, -signed_b / 512.0))
    return samples


def recompute_lag1_metrics(samples: list[tuple[float, float]]) -> dict[str, float | int]:
    """Compute mean-removed lag-one metrics with scalar real arithmetic and fsum."""
    count = len(samples)
    if count < 3:
        raise ValueError("lag-one verification needs at least three samples")
    mean_i = math.fsum(sample[0] for sample in samples) / count
    mean_q = math.fsum(sample[1] for sample in samples) / count
    centered = [(i_value - mean_i, q_value - mean_q)
                for i_value, q_value in samples]
    products_real: list[float] = []
    products_imag: list[float] = []
    first_energy: list[float] = []
    next_energy: list[float] = []
    total_energy: list[float] = []
    for (left_i, left_q), (right_i, right_q) in zip(centered[:-1], centered[1:]):
        # conj(left) * right, expanded into real components.
        products_real.append(left_i * right_i + left_q * right_q)
        products_imag.append(left_i * right_q - left_q * right_i)
        first_energy.append(left_i * left_i + left_q * left_q)
        next_energy.append(right_i * right_i + right_q * right_q)
    for i_value, q_value in centered:
        total_energy.append(i_value * i_value + q_value * q_value)
    lag_real = math.fsum(products_real)
    lag_imag = math.fsum(products_imag)
    energy_left = math.fsum(first_energy)
    energy_right = math.fsum(next_energy)
    denominator = math.sqrt(energy_left * energy_right)
    lag_magnitude = math.hypot(lag_real, lag_imag)
    coherence = min(1.0, lag_magnitude / denominator) if denominator > 0 else 0.0
    phase = math.atan2(lag_imag, lag_real) / (2.0 * math.pi) if lag_magnitude > 0 else 0.0
    return {
        "sample_count": count,
        "dc_i_relative": mean_i,
        "dc_q_relative": mean_q,
        "dc_magnitude_relative": math.hypot(mean_i, mean_q),
        "centered_rms_relative": math.sqrt(math.fsum(total_energy) / count),
        "phase_slope_cycles_per_sample": phase,
        "lag1_coherence": coherence,
    }


def verify_payload_chain(payload: bytes, receipt: dict[str, Any], *,
                         entry: dict[str, Any], sample_count: int) -> dict[str, Any]:
    """Recheck byte length, SHA, CRC and the CAP20 trailer independently."""
    expected_bytes = (sample_count * 20 + 7) // 8
    if len(payload) != expected_bytes:
        raise ValueError("CAP20 exact payload length mismatch")
    payload_sha = _sha256_bytes(payload)
    if payload_sha != str(entry.get("payload_sha256", "")).upper():
        raise ValueError("run-order payload SHA-256 mismatch")
    if payload_sha != str(receipt.get("payload_sha256", "")).upper():
        raise ValueError("capture receipt payload SHA-256 mismatch")
    crc = f"{zlib.crc32(payload) & 0xFFFFFFFF:08X}"
    if (crc != str(receipt.get("payload_crc32_actual", "")).upper()
            or crc != str(receipt.get("payload_crc32_expected", "")).upper()):
        raise ValueError("CAP20 CRC-32 mismatch")
    if (receipt.get("payload_bytes") != expected_bytes
            or receipt.get("sample_count") != sample_count
            or receipt.get("received_sample_count") != sample_count):
        raise ValueError("capture receipt sample count or payload length mismatch")
    samples = unpack_cap20(payload, sample_count)
    return {
        "payload_sha256": payload_sha,
        "payload_crc32": crc,
        "payload_bytes": expected_bytes,
        "metrics": recompute_lag1_metrics(samples),
    }


def _equal_number(actual: Any, expected: float, label: str) -> None:
    if isinstance(actual, bool) or not isinstance(actual, (int, float)):
        raise ValueError(f"analysis {label} is not numeric")
    if not math.isfinite(float(actual)) or not math.isclose(
            float(actual), expected, rel_tol=METRIC_REL_TOLERANCE,
            abs_tol=METRIC_ABS_TOLERANCE):
        raise ValueError(f"analysis metric differs from independent recomputation: {label}")


def compare_metric_row(expected: dict[str, Any], recorded: dict[str, Any],
                       label: str) -> None:
    """Fail on any identity/hash/condition or numeric metric drift in a row."""
    exact_fields = (
        "sequence_index", "block", "pair_id", "condition",
        "receiver_pll_offset_units_requested",
        "relative_tx_to_rx_pll_offset_units_requested", "sample_count",
        "payload_file", "payload_sha256", "capture_receipt_file",
        "capture_receipt_sha256", "source_status_receipt_sha256",
        "source_capture_timing",
    )
    for field in exact_fields:
        if recorded.get(field) != expected.get(field):
            raise ValueError(f"analysis {label} differs at {field}")
    for field in ("phase_slope_cycles_per_sample", "lag1_coherence", "centered_rms_relative"):
        _equal_number(recorded.get(field), float(expected[field]), f"{label}.{field}")


def validate_roles_and_schedule(plan: dict[str, Any], run_order: dict[str, Any]) -> list[dict[str, Any]]:
    """Require the frozen 24-slot schedule and Board A RX / Board B TX roles."""
    plan_roles = plan.get("devices") or {}
    rx_plan = plan_roles.get("receiver") or {}
    tx_plan = plan_roles.get("source") or {}
    rx_run = run_order.get("receiver") or {}
    tx_run = run_order.get("source") or {}
    expected_rx = (rx_plan.get("alias"), rx_plan.get("firmware"), rx_plan.get("version"))
    expected_tx = (tx_plan.get("alias"), tx_plan.get("firmware"), tx_plan.get("version"))
    if expected_rx != EXPECTED_RX_PROFILE:
        raise ValueError("frozen plan does not identify Board A rawburst RX 0.1.3")
    if expected_tx != EXPECTED_TX_PROFILE:
        raise ValueError("frozen plan does not identify Board B TX 0.1.18")
    if (rx_run.get("alias"), rx_run.get("firmware"), rx_run.get("version")) != expected_rx:
        raise ValueError("run-order receiver role differs from frozen Board A RX role")
    if (tx_run.get("alias"), tx_run.get("firmware"), tx_run.get("version")) != expected_tx:
        raise ValueError("run-order source role differs from frozen Board B TX role")

    method = plan.get("method") or {}
    if tuple(method.get("receiver_offset_settings_units", ())) != EXPECTED_RX_OFFSETS:
        raise ValueError("frozen RX-offset settings differ from this verifier's registered screen")
    if method.get("sample_count_per_capture") != EXPECTED_SAMPLE_COUNT:
        raise ValueError("frozen CAP20 sample count differs from this verifier's registered screen")
    schedule = method.get("schedule")
    if not isinstance(schedule, list) or len(schedule) != EXPECTED_CAPTURE_COUNT:
        raise ValueError("frozen plan does not contain the complete 24-capture schedule")
    if run_order.get("schedule") != schedule:
        raise ValueError("run-order schedule differs from frozen preregistration")
    entries = run_order.get("captures")
    if not isinstance(entries, list) or len(entries) != EXPECTED_CAPTURE_COUNT:
        raise ValueError("run-order does not contain 24 capture entries")
    schedule_fields = (
        "sequence_index", "block", "pair_id", "pair_position", "condition",
        "source_pll_offset_units_requested", "receiver_pll_offset_units_requested",
        "relative_tx_to_rx_pll_offset_units_requested",
    )
    for position, (planned, entry) in enumerate(zip(schedule, entries), start=1):
        for field in schedule_fields:
            if entry.get(field) != planned.get(field):
                raise ValueError(f"capture {position} source role/schedule drift at {field}")
        if entry.get("sequence_index") != position:
            raise ValueError(f"capture {position} is not in its frozen sequence slot")
    return entries


def _compare_scalar_fields(recorded: dict[str, Any], expected: dict[str, float],
                           prefix: str) -> None:
    for field, value in expected.items():
        _equal_number(recorded.get(field), value, f"{prefix}.{field}")


def _group_metrics(rows: list[dict[str, Any]], sample_rate_hz: float) -> dict[str, Any]:
    if len(rows) != 4 or any(row["condition"] != "source_on" for row in rows):
        raise ValueError("active-only group must contain four source-on captures")
    slopes = [float(row["phase_slope_cycles_per_sample"]) for row in rows]
    coherences = [float(row["lag1_coherence"]) for row in rows]
    rms = [float(row["centered_rms_relative"]) for row in rows]
    median_slope = statistics.median(slopes)
    signs = [0 if value == 0 else (1 if value > 0 else -1) for value in slopes]
    median_sign = 0 if median_slope == 0 else (1 if median_slope > 0 else -1)
    sign_reversals = sum((sign != median_sign) if median_sign else (sign != 0)
                         for sign in signs)
    dominant_fraction = max(sum(sign > 0 for sign in signs), sum(sign < 0 for sign in signs)) / len(signs)
    return {
        "capture_count": len(rows),
        "median_phase_slope_cycles_per_sample": median_slope,
        "median_absolute_deviation_cycles_per_sample": statistics.median(
            abs(value - median_slope) for value in slopes),
        "minimum_phase_slope_cycles_per_sample": min(slopes),
        "maximum_phase_slope_cycles_per_sample": max(slopes),
        "median_phase_cycles_across_capture_at_user_rate": statistics.median(
            value * row["sample_count"] for value, row in zip(slopes, rows)),
        "minimum_lag1_coherence": min(coherences),
        "median_lag1_coherence": statistics.median(coherences),
        "median_centered_rms_relative": statistics.median(rms),
        "dominant_sign_fraction": dominant_fraction,
        "sign_reversals_from_group_median": sign_reversals,
        "relative_tx_to_rx_pll_offset_units_requested": -int(
            rows[0]["receiver_pll_offset_units_requested"]),
        "median_phase_slope_hz_at_user_rate_assumption": median_slope * sample_rate_hz,
    }


def _verify_active_group_rows(analysis: dict[str, Any],
                              groups: dict[str, dict[str, Any]],
                              active_rows: list[dict[str, Any]],
                              sample_rate_hz: float) -> None:
    active_analysis = analysis.get("near_dc_active_only_analysis") or {}
    reported_captures = active_analysis.get("captures")
    if not isinstance(reported_captures, list) or len(reported_captures) != 12:
        raise ValueError("active-only analysis does not contain 12 captures")
    # The reused fixed-TX analyzer numbers its 12 active-only input list from
    # one, so link those rows by payload digest rather than by run sequence.
    by_payload = {row["payload_sha256"]: row for row in active_rows}
    seen_payloads: set[str] = set()
    for recorded in reported_captures:
        digest = recorded.get("payload_sha256")
        expected = by_payload.get(digest)
        if expected is None or digest in seen_payloads:
            raise ValueError("active-only analysis references a non-active capture")
        seen_payloads.add(digest)
        exact_fields = (
            ("payload_file", "payload_file"), ("payload_sha256", "payload_sha256"),
            ("receiver_pll_offset_units_requested", "receiver_pll_offset_units_requested"),
            ("relative_tx_to_rx_pll_offset_units_requested",
             "relative_tx_to_rx_pll_offset_units_requested"),
            ("sample_count", "sample_count"),
        )
        for recorded_key, expected_key in exact_fields:
            if recorded.get(recorded_key) != expected.get(expected_key):
                raise ValueError(f"active-only capture {digest} differs at {recorded_key}")
        slope = float(expected["phase_slope_cycles_per_sample"])
        _compare_scalar_fields(recorded, {
            "phase_slope_cycles_per_sample": slope,
            "phase_cycles_across_capture_at_user_rate": slope * expected["sample_count"],
            "phase_slope_hz_at_user_rate": slope * sample_rate_hz,
            "lag1_coherence": float(expected["lag1_coherence"]),
            "dc_magnitude_relative": float(expected["dc_magnitude_relative"]),
            "centered_rms_relative": float(expected["centered_rms_relative"]),
        }, f"active-only capture {digest}")
    if seen_payloads != set(by_payload):
        raise ValueError("active-only analysis omits one or more source-on captures")

    reported_groups = active_analysis.get("groups") or {}
    if set(reported_groups) != set(groups):
        raise ValueError("active-only RX-offset group set differs from recomputation")
    compare_fields = (
        "capture_count", "median_phase_slope_cycles_per_sample",
        "median_absolute_deviation_cycles_per_sample", "minimum_phase_slope_cycles_per_sample",
        "maximum_phase_slope_cycles_per_sample", "median_phase_cycles_across_capture_at_user_rate",
        "minimum_lag1_coherence", "median_lag1_coherence", "dominant_sign_fraction",
        "sign_reversals_from_group_median", "relative_tx_to_rx_pll_offset_units_requested",
    )
    for offset, expected in groups.items():
        reported = reported_groups[offset]
        for field in compare_fields:
            value = expected[field]
            if isinstance(value, int) and not isinstance(value, bool):
                if reported.get(field) != value:
                    raise ValueError(f"active-only group {offset} differs at {field}")
            else:
                _equal_number(reported.get(field), float(value), f"active-only group {offset}.{field}")


def _validate_source_status(repo_root: Path, entry: dict[str, Any], key: str) -> str:
    path = _repo_file(repo_root, entry.get(key), key)
    digest = _check_hash(path, entry.get(key + "_sha256"), key)
    status = _read_json(path, key)
    firmware = status.get("firmware") or {}
    if (status.get("result") != "PASS" or status.get("device_alias") != "Board B"
            or status.get("radio_off_verified") is not True
            or status.get("shutdown_checks_passed") is not True
            or firmware.get("firmware") != EXPECTED_TX_PROFILE[1]
            or firmware.get("version") != EXPECTED_TX_PROFILE[2]
            or firmware.get("radio") != "off"
            or firmware.get("tone_gate_off_readback") is not True
            or firmware.get("tx_pll_offset_units") != 0):
        raise ValueError(f"{key} does not identify Board B as TX 0.1.18 radio-off")
    return digest


def _validate_source_condition(receipt: dict[str, Any], condition: str,
                               label: str) -> None:
    if condition == "source_off":
        if (receipt.get("source_off_control") is not True
                or receipt.get("source_rf_stimulus_commanded_by_capture_host") is not False
                or receipt.get("source_control")):
            raise ValueError(f"{label} source-off control contains a TX action")
        return
    control = receipt.get("source_control") or {}
    gate = control.get("capture_gate_check") or {}
    start = control.get("start") or {}
    finish = control.get("finish") or {}
    start_ack = str(start.get("start_ack", ""))
    stop_ack = str(finish.get("stop_ack", ""))
    if (receipt.get("source_off_control") is not False
            or receipt.get("source_rf_stimulus_commanded_by_capture_host") is not True
            or gate.get("tx_active_readback") is not True
            or gate.get("tone_gate_register_readback") is not True
            or gate.get("pulse_duration_ms") != 30
            or gate.get("remaining_us_lower_bound_at_host_reply", 0) < 2500
            or "sdk_timer_gate_deadline_ms=100" not in start_ack
            or finish.get("shutdown_checks_passed") is not True
            or finish.get("pll_offset_center_restore_verified") is not True
            or "previous_active=1" not in stop_ack
            or "previous_gate_active=1" not in stop_ack):
        raise ValueError(f"{label} bounded Board B source operation does not pass safe-off markers")


def _expected_analysis_row(entry: dict[str, Any], planned: dict[str, Any],
                           actual_metrics: dict[str, Any],
                           payload_chain: dict[str, Any],
                           payload_path: Path, receipt_path: Path, repo_root: Path,
                           source_status_hashes: dict[str, str]) -> dict[str, Any]:
    return {
        "sequence_index": planned["sequence_index"],
        "block": planned["block"],
        "pair_id": planned["pair_id"],
        "condition": planned["condition"],
        "receiver_pll_offset_units_requested": planned["receiver_pll_offset_units_requested"],
        "relative_tx_to_rx_pll_offset_units_requested": planned[
            "relative_tx_to_rx_pll_offset_units_requested"],
        "payload_file": _repo_name(payload_path, repo_root),
        "payload_sha256": entry["payload_sha256"].upper(),
        "payload_crc32_recomputed": payload_chain["payload_crc32"],
        "payload_bytes_recomputed": payload_chain["payload_bytes"],
        "capture_integrity_recomputed": "PASS",
        "capture_receipt_file": _repo_name(receipt_path, repo_root),
        "capture_receipt_sha256": entry["capture_receipt_sha256"].upper(),
        "source_status_receipt_sha256": source_status_hashes,
        "source_capture_timing": entry.get("source_capture_timing"),
        "sample_count": actual_metrics["sample_count"],
        "phase_slope_cycles_per_sample": actual_metrics["phase_slope_cycles_per_sample"],
        "lag1_coherence": actual_metrics["lag1_coherence"],
        "centered_rms_relative": actual_metrics["centered_rms_relative"],
        "dc_magnitude_relative": actual_metrics["dc_magnitude_relative"],
    }


def _compare_source_association(analysis: dict[str, Any],
                                pairs: dict[str, dict[str, dict[str, Any]]],
                                phase_floor: float) -> dict[str, Any]:
    pair_rows: list[dict[str, Any]] = []
    coherence_deltas: list[float] = []
    greater_count = 0
    for pair_id in sorted(pairs):
        pair = pairs[pair_id]
        if set(pair) != {"source_on", "source_off"}:
            raise ValueError(f"source pair {pair_id} is incomplete")
        active, control = pair["source_on"], pair["source_off"]
        delta = float(active["lag1_coherence"] - control["lag1_coherence"])
        phase_valid = active["lag1_coherence"] >= phase_floor and control["lag1_coherence"] >= phase_floor
        phase_delta: float | None = None
        if phase_valid:
            difference = float(active["phase_slope_cycles_per_sample"]
                               - control["phase_slope_cycles_per_sample"])
            phase_delta = difference - math.floor(difference + 0.5)
        greater = active["lag1_coherence"] > control["lag1_coherence"]
        greater_count += int(greater)
        coherence_deltas.append(delta)
        pair_rows.append({
            "pair_id": pair_id,
            "receiver_pll_offset_units_requested": active["receiver_pll_offset_units_requested"],
            "active_lag1_coherence": active["lag1_coherence"],
            "source_off_lag1_coherence": control["lag1_coherence"],
            "active_minus_off_lag1_coherence": delta,
            "active_coherence_greater_than_off": greater,
            "phase_delta_valid": phase_valid,
            "active_minus_off_phase_slope_cycles_per_sample": phase_delta,
        })
    median_delta = statistics.median(coherence_deltas) if coherence_deltas else None
    recomputed = {
        "paired_capture_count": len(pair_rows),
        "active_coherence_greater_than_off_count": greater_count,
        "median_active_minus_off_lag1_coherence": median_delta,
        "phase_valid_pair_count": sum(bool(row["phase_delta_valid"]) for row in pair_rows),
        "phase_floor_lag1_coherence": phase_floor,
        "pair_results": pair_rows,
    }
    reported = analysis.get("source_association") or {}
    for field in ("paired_capture_count", "active_coherence_greater_than_off_count",
                  "phase_valid_pair_count"):
        if reported.get(field) != recomputed[field]:
            raise ValueError(f"source-association analysis differs at {field}")
    _equal_number(reported.get("median_active_minus_off_lag1_coherence"),
                  float(median_delta), "source_association.median_active_minus_off_lag1_coherence")
    _equal_number(reported.get("phase_floor_lag1_coherence"), phase_floor,
                  "source_association.phase_floor_lag1_coherence")
    recorded_pairs = reported.get("pair_results")
    if not isinstance(recorded_pairs, list) or len(recorded_pairs) != len(pair_rows):
        raise ValueError("source-association pair result count differs")
    pair_numeric = ("active_lag1_coherence", "source_off_lag1_coherence",
                    "active_minus_off_lag1_coherence")
    for index, (recorded, expected) in enumerate(zip(recorded_pairs, pair_rows), start=1):
        for field in ("pair_id", "receiver_pll_offset_units_requested",
                      "active_coherence_greater_than_off", "phase_delta_valid"):
            if recorded.get(field) != expected[field]:
                raise ValueError(f"source-association pair {index} differs at {field}")
        for field in pair_numeric:
            _equal_number(recorded.get(field), float(expected[field]),
                          f"source_association.pair[{index}].{field}")
        expected_phase = expected["active_minus_off_phase_slope_cycles_per_sample"]
        actual_phase = recorded.get("active_minus_off_phase_slope_cycles_per_sample")
        if expected_phase is None:
            if actual_phase is not None:
                raise ValueError(f"source-association pair {index} phase must be unavailable")
        else:
            _equal_number(actual_phase, expected_phase,
                          f"source_association.pair[{index}].phase_delta")
    recomputed["result"] = reported.get("result")
    recomputed["coherence_is_not_an_rf_power_measurement"] = True
    return recomputed


def verify_run(preregistration_path: Path, run_order_path: Path,
               run_summary_path: Path, analysis_path: Path, *,
               repo_root: Path = ROOT) -> dict[str, Any]:
    """Verify one saved experiment directory without opening devices or ports."""
    repo_root = Path(repo_root).resolve()
    preregistration_path = Path(preregistration_path).resolve()
    run_order_path = Path(run_order_path).resolve()
    run_summary_path = Path(run_summary_path).resolve()
    analysis_path = Path(analysis_path).resolve()
    plan = _read_json(preregistration_path, "preregistration")
    run_order = _read_json(run_order_path, "run order")
    run_summary = _read_json(run_summary_path, "run summary")
    analysis = _read_json(analysis_path, "analysis")
    plan_hash = _sha256_file(preregistration_path)
    run_order_hash = _sha256_file(run_order_path)
    run_summary_hash = _sha256_file(run_summary_path)
    analysis_hash = _sha256_file(analysis_path)

    if plan.get("schema") != PREREG_SCHEMA or plan.get("result") != "FROZEN; NOT EXECUTED":
        raise ValueError("unsupported or unfrozen preregistration")
    if run_order.get("schema") != RUN_SCHEMA:
        raise ValueError("unsupported run-order schema")
    if analysis.get("schema") != ANALYSIS_SCHEMA:
        raise ValueError("unsupported analysis schema")
    if run_order.get("preregistration_sha256", "").upper() != plan_hash:
        raise ValueError("run-order preregistration hash does not match the supplied frozen plan")
    if run_order.get("preregistration") != _repo_name(preregistration_path, repo_root):
        raise ValueError("run-order preregistration path does not match supplied plan")
    if run_order.get("result") != RUN_SUMMARY_RESULT:
        raise ValueError("run-order did not finish in the expected capture-complete state")

    input_rows = analysis.get("inputs") or {}
    for file_key, hash_key, file_path, digest in (
        ("run_order_file", "run_order_sha256", run_order_path, run_order_hash),
        ("run_summary_file", "run_summary_sha256", run_summary_path, run_summary_hash),
        ("preregistration_file", "preregistration_sha256", preregistration_path, plan_hash),
    ):
        if input_rows.get(file_key) != _repo_name(file_path, repo_root):
            raise ValueError(f"analysis input path differs at {file_key}")
        if str(input_rows.get(hash_key, "")).upper() != digest:
            raise ValueError(f"analysis input hash differs at {hash_key}")
    if run_summary.get("schema") != RUN_SCHEMA or run_summary.get("result") != RUN_SUMMARY_RESULT:
        raise ValueError("run summary is not the completed registered screen")
    if (run_summary.get("capture_count_planned") != EXPECTED_CAPTURE_COUNT
            or run_summary.get("capture_count_completed") != EXPECTED_CAPTURE_COUNT
            or run_summary.get("source_on_events_planned") != EXPECTED_PAIR_COUNT
            or run_summary.get("source_on_events_completed") != EXPECTED_PAIR_COUNT
            or run_summary.get("final_safe_off_verified") is not True
            or run_summary.get("hardware_accessed") is not True):
        raise ValueError("run summary does not prove complete capture and final safe-off")
    if run_summary.get("run_order") != _repo_name(run_order_path, repo_root):
        raise ValueError("run summary points at a different run-order file")
    if run_summary.get("postflight") != run_order.get("postflight"):
        raise ValueError("run summary and run order point at different postflight receipts")

    entries = validate_roles_and_schedule(plan, run_order)
    method = plan["method"]
    sample_count = method["sample_count_per_capture"]
    sample_rate = float(method["sample_rate_hz_replay_assumption"])
    phase_floor = float(plan["gates"]["paired_phase"][
        "phase_delta_is_reported_only_when_both_active_and_off_coherence_at_least"])
    if method.get("sample_rate_is_physical_measurement") is not False:
        raise ValueError("plan must label the replay sample rate as unmeasured")

    identity_path = _repo_file(repo_root, run_order.get("identity_preflight"), "identity preflight")
    _check_hash(identity_path, run_order.get("identity_preflight_sha256"), "identity preflight")
    identity = _read_json(identity_path, "identity preflight")
    receiver_identity = identity.get("receiver") or {}
    source_identity = identity.get("source") or {}
    if (receiver_identity.get("alias"),
            (receiver_identity.get("profile") or {}).get("firmware"),
            (receiver_identity.get("profile") or {}).get("version")) != EXPECTED_RX_PROFILE:
        raise ValueError("identity preflight does not identify Board A rawburst RX 0.1.3")
    if (source_identity.get("alias"),
            (source_identity.get("firmware") or {}).get("firmware"),
            (source_identity.get("firmware") or {}).get("version")) != EXPECTED_TX_PROFILE:
        raise ValueError("identity preflight does not identify Board B TX 0.1.18")
    if receiver_identity.get("radio_off_verified") is not True or source_identity.get("radio_off_verified") is not True:
        raise ValueError("initial identity preflight is not radio-off")

    postflight_path = _repo_file(repo_root, run_order.get("postflight"), "postflight")
    postflight_hash = _check_hash(postflight_path, run_order.get("postflight_sha256"), "postflight")
    if (input_rows.get("final_safe_off_receipt") != _repo_name(postflight_path, repo_root)
            or str(input_rows.get("final_safe_off_receipt_sha256", "")).upper() != postflight_hash):
        raise ValueError("analysis final safe-off path/hash differs from run-order postflight")
    postflight = _read_json(postflight_path, "postflight")
    final_rx = postflight.get("receiver") or {}
    final_tx = postflight.get("source") or {}
    final_rx_profile = final_rx.get("firmware") or {}
    final_tx_profile = final_tx.get("firmware") or {}
    if (final_rx.get("radio_off_verified") is not True or final_rx.get("matched_profile") is not True
            or final_rx_profile.get("firmware") != EXPECTED_RX_PROFILE[1]
            or final_rx_profile.get("version") != EXPECTED_RX_PROFILE[2]
            or final_rx_profile.get("rx_pll_offset_units") != 0):
        raise ValueError("final receiver postflight is not Board A RX 0.1.3 centered and radio-off")
    if (final_tx.get("alias") != EXPECTED_TX_PROFILE[0]
            or final_tx.get("radio_off_verified") is not True
            or final_tx.get("shutdown_checks_passed") is not True
            or final_tx_profile.get("firmware") != EXPECTED_TX_PROFILE[1]
            or final_tx_profile.get("version") != EXPECTED_TX_PROFILE[2]
            or final_tx_profile.get("tx_pll_offset_units") != 0):
        raise ValueError("final source postflight is not Board B TX 0.1.18 centered and radio-off")

    reported_capture_rows = analysis.get("captures")
    if not isinstance(reported_capture_rows, list) or len(reported_capture_rows) != EXPECTED_CAPTURE_COUNT:
        raise ValueError("analysis does not contain all 24 per-capture records")
    reported_by_sequence = {row.get("sequence_index"): row for row in reported_capture_rows}
    if len(reported_by_sequence) != EXPECTED_CAPTURE_COUNT:
        raise ValueError("analysis has duplicate or missing capture sequence indices")

    recomputed_rows: list[dict[str, Any]] = []
    paired: dict[str, dict[str, dict[str, Any]]] = {}
    active_rows: list[dict[str, Any]] = []
    source_status_checks = 0
    for position, (planned, entry) in enumerate(zip(method["schedule"], entries), start=1):
        if entry.get("result") != "PASS":
            raise ValueError(f"run-order capture {position} is not marked PASS")
        receipt_path = _repo_file(repo_root, entry.get("capture_receipt_file"),
                                  f"capture {position} receipt")
        payload_path = _repo_file(repo_root, entry.get("payload_file"),
                                  f"capture {position} payload")
        receipt_hash = _check_hash(receipt_path, entry.get("capture_receipt_sha256"),
                                   f"capture {position} receipt")
        receipt = _read_json(receipt_path, f"capture {position} sidecar")
        if (_repo_name(payload_path, repo_root) != entry.get("payload_file")
                or _repo_name(receipt_path, repo_root) != entry.get("capture_receipt_file")):
            raise ValueError(f"capture {position} artifact path was rewritten")
        receipt_payload_path = _repo_file(repo_root, receipt.get("payload_file"),
                                          f"capture {position} sidecar payload")
        if receipt_payload_path != payload_path:
            raise ValueError(f"capture {position} sidecar points at another CAP20 file")
        payload = payload_path.read_bytes()
        chain = verify_payload_chain(payload, receipt, entry=entry, sample_count=sample_count)
        metrics = chain["metrics"]

        device = receipt.get("device") or {}
        integrity = receipt.get("capture_integrity_gates") or {}
        end_checks = receipt.get("capture_end_checks") or {}
        if (receipt.get("result") != "PASS"
                or receipt.get("claim_class") != "PHYSICAL-FINITE-RAWBURST"
                or device.get("chip") != "ESP8266EX"
                or device.get("firmware") != EXPECTED_RX_PROFILE[1]
                or device.get("version") != EXPECTED_RX_PROFILE[2]
                or device.get("cpu_mhz") != 80
                or device.get("flash_bytes") != 4_194_304
                or receipt.get("receiver_pll_offset_units_requested")
                != planned["receiver_pll_offset_units_requested"]
                or receipt.get("receiver_pll_offset_hardware_readback") is not False
                or receipt.get("receiver_pll_center_restore_issued") is not True
                or receipt.get("source_pll_offset_units_requested") != 0
                or receipt.get("radio_state_after_capture") != "off"):
            raise ValueError(f"capture {position} receiver/profile/source metadata is invalid")
        if (integrity.get("crc32_match") is not True
                or integrity.get("exact_sample_count") is not True
                or integrity.get("guard_zero") is not True
                or integrity.get("outside_buffer_zero") is not True
                or integrity.get("target_unwritten_and_overrun_error_gates_passed") is not True
                or integrity.get("radio_off") is not True
                or end_checks.get("changed") != sample_count
                or end_checks.get("guard") != 0
                or end_checks.get("outside") != 0
                or end_checks.get("radio_off") != 1):
            raise ValueError(f"capture {position} target integrity/guard/radio-off checks failed")
        _validate_source_condition(receipt, planned["condition"], f"capture {position}")

        status_hashes: dict[str, str] = {}
        for status_key in ("source_status_preflight", "source_status_postflight"):
            status_hashes[status_key] = _validate_source_status(repo_root, entry, status_key)
            source_status_checks += 1

        source_timing = entry.get("source_capture_timing")
        if planned["condition"] == "source_on":
            gate = (receipt.get("source_control") or {}).get("capture_gate_check") or {}
            timing = (receipt.get("source_control") or {}).get("capture_timing") or {}
            remaining_at_gate_reply = gate.get("remaining_us_lower_bound_at_host_reply")
            delay_to_cap20_ms = timing.get("gate_readback_reply_to_cap20_write_ms")
            expected_remaining_at_write = (
                math.floor(remaining_at_gate_reply - delay_to_cap20_ms * 1000.0)
                if isinstance(remaining_at_gate_reply, (int, float))
                and not isinstance(remaining_at_gate_reply, bool)
                and math.isfinite(float(remaining_at_gate_reply))
                and isinstance(delay_to_cap20_ms, (int, float))
                and not isinstance(delay_to_cap20_ms, bool)
                and math.isfinite(float(delay_to_cap20_ms)) else None
            )
            if (not isinstance(source_timing, dict)
                    or not isinstance(remaining_at_gate_reply, (int, float))
                    or isinstance(remaining_at_gate_reply, bool)
                    or not math.isfinite(float(remaining_at_gate_reply))
                    or not isinstance(delay_to_cap20_ms, (int, float))
                    or isinstance(delay_to_cap20_ms, bool)
                    or not math.isfinite(float(delay_to_cap20_ms))
                    or remaining_at_gate_reply < 2500
                    or timing.get("gate_readback_reply_to_cap20_write_ms", 1e9) > 1.0
                    or source_timing is None
                    or source_timing.get("gate_readback_reply_to_cap20_write_ms")
                    != delay_to_cap20_ms
                    or source_timing.get("remaining_lower_bound_at_gate_reply_us")
                    != remaining_at_gate_reply
                    or source_timing.get("remaining_lower_bound_at_cap20_host_write_us")
                    != expected_remaining_at_write
                    or source_timing.get("host_clock_only") is not True
                    or source_timing.get("internal_rf_acquisition_trigger_overlap_observed") is not False):
                raise ValueError(f"capture {position} active-gate host timing metadata is incomplete")
        elif source_timing is not None:
            raise ValueError(f"capture {position} source-off control has active-gate timing")

        source_status_rows = status_hashes
        expected_row = _expected_analysis_row(
            entry, planned, metrics, chain, payload_path, receipt_path, repo_root,
            source_status_rows,
        )
        recorded_row = reported_by_sequence.get(position)
        if recorded_row is None:
            raise ValueError(f"analysis is missing capture {position}")
        compare_metric_row(expected_row, recorded_row, f"capture {position}")
        recomputed_rows.append(expected_row)
        paired.setdefault(planned["pair_id"], {})[planned["condition"]] = expected_row
        if planned["condition"] == "source_on":
            active_rows.append(expected_row)

    if source_status_checks != EXPECTED_CAPTURE_COUNT * 2:
        raise ValueError("source status receipt count differs from the registered screen")
    if len(paired) != EXPECTED_PAIR_COUNT or len(active_rows) != EXPECTED_PAIR_COUNT:
        raise ValueError("the completed screen does not have 12 active/off pairs")

    # Independently recompute all 12 active-only replay rows and the three
    # registered receiver groups. These numbers remain descriptive, not RF units.
    active_analysis = analysis.get("near_dc_active_only_analysis") or {}
    if (active_analysis.get("result") != "INCONCLUSIVE"
            or analysis.get("result") != "INCONCLUSIVE"
            or analysis.get("experiment_screen_disposition") != "INCONCLUSIVE"
            or analysis.get("experiment_screen_disposition")
            != active_analysis.get("hypothesis_result")):
        raise ValueError("recorded experiment disposition was changed or internally inconsistent")
    active_groups: dict[str, dict[str, Any]] = {}
    for rx_offset in EXPECTED_RX_OFFSETS:
        rows = [row for row in active_rows
                if row["receiver_pll_offset_units_requested"] == rx_offset]
        active_groups[str(rx_offset)] = _group_metrics(rows, sample_rate)
    _verify_active_group_rows(analysis, active_groups, active_rows, sample_rate)

    source_association = _compare_source_association(analysis, paired, phase_floor)
    association_spec = plan["gates"]["source_association_screen"]
    recomputed_association_gate = (
        "PASS"
        if source_association["paired_capture_count"]
        >= association_spec["minimum_pair_count"]
        and source_association["active_coherence_greater_than_off_count"]
        >= association_spec["active_coherence_greater_than_paired_off_count"]
        and source_association["median_active_minus_off_lag1_coherence"]
        >= association_spec["minimum_median_active_minus_off_lag1_coherence"]
        else "FAIL"
    )
    if (source_association["result"] != recomputed_association_gate
            or (analysis.get("gates") or {}).get("paired_source_association_coherence")
            != recomputed_association_gate):
        raise ValueError("source-association gate differs from the frozen screen thresholds")
    # Compare the analyzer's separate source-state-by-offset table as a second
    # check that group medians use active samples only and pair controls only.
    analyzer_source_groups = analysis.get("groups_by_rx_offset_units") or {}
    for rx_offset in EXPECTED_RX_OFFSETS:
        active = [row for row in active_rows
                  if row["receiver_pll_offset_units_requested"] == rx_offset]
        controls = [row for pair in paired.values()
                    if pair["source_on"]["receiver_pll_offset_units_requested"] == rx_offset
                    for row in [pair["source_off"]]]
        expected_source_group = {
            "source_on_capture_count": len(active),
            "source_off_capture_count": len(controls),
            "source_on_median_phase_slope_cycles_per_sample": statistics.median(
                row["phase_slope_cycles_per_sample"] for row in active),
            "source_on_minimum_lag1_coherence": min(row["lag1_coherence"] for row in active),
            "source_off_median_lag1_coherence": statistics.median(
                row["lag1_coherence"] for row in controls),
            "source_off_phase_valid_count": sum(
                row["lag1_coherence"] >= phase_floor for row in controls),
            "relative_tx_to_rx_pll_offset_units_requested": -rx_offset,
        }
        recorded = analyzer_source_groups.get(str(rx_offset))
        if not isinstance(recorded, dict):
            raise ValueError(f"analysis is missing source-state group {rx_offset}")
        for field, value in expected_source_group.items():
            if isinstance(value, int):
                if recorded.get(field) != value:
                    raise ValueError(f"source-state group {rx_offset} differs at {field}")
            else:
                _equal_number(recorded.get(field), float(value), f"source-state group {rx_offset}.{field}")

    return {
        "schema": "sdr8266-independent-rxlo-source-control-verification/1",
        "claim_class": "OFFLINE-INDEPENDENT-REANALYSIS",
        "result": "PASS",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "hardware_accessed": False,
        "serial_ports_opened": False,
        "capture_integrity": "PASS",
        "independent_metric_comparisons": {
            "capture_count": len(recomputed_rows),
            "passed": len(recomputed_rows),
            "arithmetic": (
                "CAP20 decoded by scalar 20-bit shifts; I/B signed values converted to real pairs; "
                "mean, lag products and energies accumulated with math.fsum; phase by atan2."
            ),
            "absolute_numeric_tolerance": METRIC_ABS_TOLERANCE,
            "relative_numeric_tolerance": METRIC_REL_TOLERANCE,
        },
        "per_capture_recomputed_metrics": recomputed_rows,
        "source_status_checks": source_status_checks,
        "source_association_recomputed": source_association,
        "active_only_groups_by_receiver_offset": active_groups,
        "recorded_disposition_preserved": {
            "experiment_result": analysis["result"],
            "near_dc_spread_screen": analysis["experiment_screen_disposition"],
            "source_association_gate": (analysis.get("gates") or {}).get(
                "paired_source_association_coherence"),
            "calibrated_rf_interpretation": (analysis.get("gates") or {}).get(
                "calibrated_rf_interpretation"),
        },
        "inputs": {
            "preregistration_file": _repo_name(preregistration_path, repo_root),
            "preregistration_sha256": plan_hash,
            "run_order_file": _repo_name(run_order_path, repo_root),
            "run_order_sha256": run_order_hash,
            "run_summary_file": _repo_name(run_summary_path, repo_root),
            "run_summary_sha256": run_summary_hash,
            "analysis_file": _repo_name(analysis_path, repo_root),
            "analysis_sha256": analysis_hash,
        },
        "limits": [
            "The analysis hash identifies the supplied derived file; source evidence hashes and independent metric comparisons provide the integrity checks.",
            "Lag-one coherence is a sample-domain statistic, not RF power or a calibrated measurement.",
            "The four-block offset result remains INCONCLUSIVE as recorded; this verifier does not reclassify the preregistered science gate.",
            "Requested PLL settings and the 40 MS/s replay scale remain uncalibrated.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--run-order", type=Path, required=True)
    parser.add_argument("--run-summary", type=Path, required=True)
    parser.add_argument("--analysis", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True,
                        help="new JSON verification report; existing files are never overwritten")
    args = parser.parse_args()
    output = args.output if args.output.is_absolute() else ROOT / args.output
    output = output.resolve()
    if output.exists():
        parser.error(f"refusing to overwrite verification report: {output}")
    try:
        report = verify_run(args.preregistration, args.run_order,
                            args.run_summary, args.analysis)
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                      encoding="utf-8", newline="\n")
    print(json.dumps({
        "result": report["result"],
        "per_capture_metrics_compared": report["independent_metric_comparisons"]["passed"],
        "active_coherence_greater_than_off": report["source_association_recomputed"][
            "active_coherence_greater_than_off_count"],
        "preserved_experiment_result": report["recorded_disposition_preserved"]["experiment_result"],
        "output": output.as_posix(),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
