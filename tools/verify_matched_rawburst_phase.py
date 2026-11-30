#!/usr/bin/env python3
"""Independently recompute phase/coherence summaries from a matched CAP20 run.

This checker shares only the CAP20 sample decoder and receipt format with the
primary analyzer. It implements its own mean removal, lag-one complex product,
median grouping and least-squares fit. It verifies the recorded per-capture
metrics and the full seven-offset active gate; it does not change the recorded
scientific disposition or calibrate PLL units or sample rate.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
from typing import Any, Iterable
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

import numpy as np

from sdr8266.rawburst import decode_raw_burst

OFFSETS = (-12, -9, -6, -3, 0, 3, 6)
EXPECTED_CAPTURES = 56
MINIMUM_COHERENCE = 0.8
MINIMUM_R_SQUARED = 0.95
FLOAT_REL_TOLERANCE = 5e-12
FLOAT_ABS_TOLERANCE = 1e-14


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _resolve(value: str | Path, run_dir: Path, repo_root: Path = ROOT) -> Path:
    path = Path(value)
    if path.is_absolute():
        return path.resolve()
    candidate = (repo_root / path).resolve()
    if candidate.is_file():
        return candidate
    return (run_dir / path).resolve()


def estimate_phase_metrics(iq: np.ndarray) -> dict[str, float | int]:
    """Return independent mean-removed lag-one phase/coherence metrics.

    The cross-product is expanded into scalar real/imaginary terms and summed
    with ``math.fsum`` instead of calling the primary implementation's
    ``np.vdot``/``np.angle`` path.
    """
    values = np.asarray(iq, dtype=np.complex128)
    if values.ndim != 1 or values.size < 3:
        raise ValueError("phase input must be a one-dimensional record of at least 3 samples")
    if not np.all(np.isfinite(values.real)) or not np.all(np.isfinite(values.imag)):
        raise ValueError("phase input contains non-finite values")

    count = int(values.size)
    dc_i = math.fsum(float(value) for value in values.real) / count
    dc_q = math.fsum(float(value) for value in values.imag) / count
    centered_i = [float(value) - dc_i for value in values.real]
    centered_q = [float(value) - dc_q for value in values.imag]
    left_i, right_i = centered_i[:-1], centered_i[1:]
    left_q, right_q = centered_q[:-1], centered_q[1:]

    lag_real = math.fsum(
        li * ri + lq * rq
        for li, lq, ri, rq in zip(left_i, left_q, right_i, right_q)
    )
    lag_imag = math.fsum(
        li * rq - lq * ri
        for li, lq, ri, rq in zip(left_i, left_q, right_i, right_q)
    )
    left_energy = math.fsum(li * li + lq * lq for li, lq in zip(left_i, left_q))
    right_energy = math.fsum(ri * ri + rq * rq for ri, rq in zip(right_i, right_q))
    scale = math.sqrt(left_energy * right_energy)
    lag_magnitude = math.hypot(lag_real, lag_imag)
    coherence = min(1.0, lag_magnitude / scale) if scale > 0.0 else 0.0
    phase = math.atan2(lag_imag, lag_real) / (2.0 * math.pi) if lag_magnitude else 0.0
    centered_rms = math.sqrt(
        math.fsum(i * i + q * q for i, q in zip(centered_i, centered_q)) / count
    )
    return {
        "sample_count": count,
        "dc_i_relative": dc_i,
        "dc_q_relative": dc_q,
        "dc_magnitude_relative": math.hypot(dc_i, dc_q),
        "centered_rms_relative": centered_rms,
        "phase_slope_cycles_per_sample": phase,
        "lag1_coherence": coherence,
    }


def _median(values: Iterable[float]) -> float:
    ordered = sorted(float(value) for value in values)
    if not ordered:
        raise ValueError("median requires at least one value")
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2.0


def fit_group_medians(by_offset: dict[int, list[float]]) -> dict[str, Any] | None:
    """Fit equally weighted offset medians with scalar least-squares math."""
    if set(by_offset) != set(OFFSETS) or any(not by_offset[offset] for offset in OFFSETS):
        return None
    medians = [_median(by_offset[offset]) for offset in OFFSETS]
    mean_x = math.fsum(OFFSETS) / len(OFFSETS)
    mean_y = math.fsum(medians) / len(medians)
    sum_xx = math.fsum((offset - mean_x) ** 2 for offset in OFFSETS)
    sum_xy = math.fsum((offset - mean_x) * (value - mean_y)
                       for offset, value in zip(OFFSETS, medians))
    slope = sum_xy / sum_xx
    intercept = mean_y - slope * mean_x
    residual_sum = math.fsum(
        (value - (slope * offset + intercept)) ** 2
        for offset, value in zip(OFFSETS, medians)
    )
    total_sum = math.fsum((value - mean_y) ** 2 for value in medians)
    r_squared = 1.0 - residual_sum / total_sum if total_sum > 0.0 else None
    differences = [right - left for left, right in zip(medians, medians[1:])]
    return {
        "offset_units": list(OFFSETS),
        "group_median_phase_slope_cycles_per_sample": medians,
        "slope_cycles_per_sample_per_unit": slope,
        "intercept_cycles_per_sample": intercept,
        "r_squared": r_squared,
        "monotonic_increasing": all(value > 0.0 for value in differences),
        "monotonic_decreasing": all(value < 0.0 for value in differences),
    }


def _close(left: Any, right: Any) -> bool:
    if isinstance(left, bool) or isinstance(right, bool):
        return left is right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return math.isclose(float(left), float(right), rel_tol=FLOAT_REL_TOLERANCE,
                            abs_tol=FLOAT_ABS_TOLERANCE)
    return left == right


def _compare_float_fields(actual: dict[str, Any], expected: dict[str, Any],
                          fields: Iterable[str]) -> list[str]:
    failures = []
    for field in fields:
        if field not in actual or field not in expected or not _close(actual[field], expected[field]):
            failures.append(field)
    return failures


def _lists_match(actual: Any, expected: Any) -> bool:
    if not isinstance(actual, list) or not isinstance(expected, list) or len(actual) != len(expected):
        return False
    return all(_close(left, right) for left, right in zip(actual, expected))


def verify_run(run_order_path: Path, analysis_path: Path, *,
               repo_root: Path = ROOT) -> dict[str, Any]:
    """Decode all 56 retained CAP20 payloads and compare against the receipt."""
    run_order_path = Path(run_order_path).resolve()
    analysis_path = Path(analysis_path).resolve()
    run_dir = run_order_path.parent
    run_order = json.loads(run_order_path.read_text(encoding="utf-8"))
    recorded = json.loads(analysis_path.read_text(encoding="utf-8"))
    if run_order.get("schema") != "sdr8266-matched-rawburst-receiver-run-order/1":
        raise ValueError("unsupported run-order schema")
    if recorded.get("schema") != "sdr8266-matched-rawburst-receiver-analysis/1":
        raise ValueError("unsupported recorded-analysis schema")
    entries = run_order.get("captures") or []
    scheduled = run_order.get("scheduled_captures") or []
    if len(entries) != EXPECTED_CAPTURES or len(scheduled) != EXPECTED_CAPTURES:
        raise ValueError("the matched run must contain exactly 56 scheduled and completed captures")

    summaries: dict[str, dict[str, dict[int, list[float]]]] = {
        receiver: {condition: {offset: [] for offset in OFFSETS}
                   for condition in ("source_on", "source_off")}
        for receiver in ("A", "C")
    }
    coherences: dict[str, dict[str, dict[int, list[float]]]] = {
        receiver: {condition: {offset: [] for offset in OFFSETS}
                   for condition in ("source_on", "source_off")}
        for receiver in ("A", "C")
    }
    capture_results: list[dict[str, Any]] = []
    per_receiver: dict[str, list[dict[str, Any]]] = {"A": [], "C": []}
    occurrence: dict[tuple[str, int, int, str], int] = {}
    reference_rows: dict[str, dict[str, dict[str, Any]]] = {}
    for receiver in ("A", "C"):
        reference_rows[receiver] = {
            str(row["capture_receipt_file"]): row
            for row in recorded.get("receivers", {}).get(receiver, {}).get("captures", [])
        }

    for index, (plan, entry) in enumerate(zip(scheduled, entries), start=1):
        for key in ("sequence_index", "replicate", "receiver", "condition",
                    "tx_offset_label_units", "receiver_pll_offset_units_requested"):
            if plan.get(key) != entry.get(key):
                raise ValueError(f"capture {index} differs from its schedule at {key}")
        if entry.get("sequence_index") != index or entry.get("result") != "PASS":
            raise ValueError(f"capture {index} is incomplete or out of sequence")
        receiver = entry.get("receiver")
        condition = entry.get("condition")
        offset = entry.get("tx_offset_label_units")
        replicate = entry.get("replicate")
        if receiver not in ("A", "C") or condition not in ("source_on", "source_off"):
            raise ValueError(f"capture {index} has an invalid receiver or source condition")
        if offset not in OFFSETS or entry.get("receiver_pll_offset_units_requested") != 12:
            raise ValueError(f"capture {index} has an unexpected requested PLL setting")
        key = (receiver, replicate, offset, condition)
        occurrence[key] = occurrence.get(key, 0) + 1
        if occurrence[key] != 1:
            raise ValueError(f"duplicate capture for {key}")

        receipt_path = _resolve(entry["capture_receipt_file"], run_dir, repo_root)
        receipt_bytes = receipt_path.read_bytes()
        if _sha256(receipt_bytes) != entry.get("capture_receipt_sha256"):
            raise ValueError(f"capture receipt hash mismatch: {receipt_path.name}")
        receipt = json.loads(receipt_bytes.decode("utf-8"))
        payload_path = _resolve(entry["payload_file"], run_dir, repo_root)
        payload = payload_path.read_bytes()
        payload_hash = _sha256(payload)
        if payload_hash != entry.get("payload_sha256") or payload_hash != receipt.get("payload_sha256"):
            raise ValueError(f"CAP20 payload hash mismatch: {payload_path.name}")
        if _resolve(receipt.get("payload_file", ""), run_dir, repo_root) != payload_path:
            raise ValueError(f"receipt points at a different CAP20 payload: {receipt_path.name}")
        if (receipt.get("result") != "PASS" or
                receipt.get("claim_class") != "PHYSICAL-FINITE-RAWBURST" or
                receipt.get("sample_count") != 2048 or
                receipt.get("received_sample_count") != 2048 or
                receipt.get("receiver_pll_offset_units_requested") != 12):
            raise ValueError(f"capture receipt has an unexpected profile: {receipt_path.name}")
        source_off = condition == "source_off"
        if (receipt.get("source_off_control") is not source_off or
                receipt.get("source_pll_offset_units_requested") != (0 if source_off else offset)):
            raise ValueError(f"source-condition metadata mismatch: {receipt_path.name}")
        actual_crc = f"{zlib.crc32(payload) & 0xffffffff:08X}"
        if (actual_crc != receipt.get("payload_crc32_actual") or
                actual_crc != receipt.get("payload_crc32_expected")):
            raise ValueError(f"CAP20 CRC mismatch: {payload_path.name}")

        iq, decoder_receipt = decode_raw_burst(payload, 2048, "cap20")
        if decoder_receipt.get("encoding") != "cap20-lsb-first":
            raise ValueError(f"unexpected CAP20 decode result: {payload_path.name}")
        estimate = estimate_phase_metrics(iq)
        row = {
            "sequence_index": index,
            "receiver": receiver,
            "replicate": replicate,
            "condition": condition,
            "tx_offset_label_units": offset,
            "capture_receipt_file": receipt_path.relative_to(repo_root).as_posix()
            if receipt_path.is_relative_to(repo_root) else receipt_path.as_posix(),
            "payload_sha256": payload_hash,
            **estimate,
        }
        capture_results.append(row)
        per_receiver[receiver].append(row)
        summaries[receiver][condition][offset].append(
            float(estimate["phase_slope_cycles_per_sample"]))
        coherences[receiver][condition][offset].append(float(estimate["lag1_coherence"]))

        reference_path = entry["capture_receipt_file"].replace("\\", "/")
        reference = reference_rows[receiver].get(reference_path)
        if reference is None:
            raise ValueError(f"recorded analysis lacks capture {reference_path}")
        row["recorded_metric_mismatches"] = _compare_float_fields(
            estimate, reference,
            ("sample_count", "phase_slope_cycles_per_sample", "lag1_coherence"))
        if (row["recorded_metric_mismatches"] or
                reference.get("payload_sha256") != payload_hash or
                reference.get("condition") != condition or
                reference.get("tx_offset_label_units") != offset):
            row["recorded_metric_mismatches"] = row["recorded_metric_mismatches"] or [
                "payload_sha256/condition/offset"]

    if len(occurrence) != EXPECTED_CAPTURES:
        raise ValueError("capture design has missing or duplicate cells")
    expected_cells = {
        (receiver, replicate, offset, condition)
        for receiver in ("A", "C") for replicate in (1, 2)
        for offset in OFFSETS for condition in ("source_on", "source_off")
    }
    if set(occurrence) != expected_cells:
        raise ValueError("capture schedule does not cover the registered receiver/offset/control cells")

    receiver_summaries: dict[str, Any] = {}
    fit_mismatches: list[str] = []
    for receiver in ("A", "C"):
        active_fit = fit_group_medians(summaries[receiver]["source_on"])
        if active_fit is None:
            raise ValueError(f"incomplete seven-offset source-on series for receiver {receiver}")
        active_coherence = [
            value
            for offset in OFFSETS
            for value in coherences[receiver]["source_on"][offset]
        ]
        complete = all(len(summaries[receiver]["source_on"][offset]) == 2 for offset in OFFSETS)
        active_gate = bool(
            complete and len(active_coherence) == 14 and
            min(active_coherence) >= MINIMUM_COHERENCE and
            (active_fit["monotonic_increasing"] or active_fit["monotonic_decreasing"]) and
            isinstance(active_fit["r_squared"], (int, float)) and
            active_fit["r_squared"] >= MINIMUM_R_SQUARED
        )
        disposition = "PASS" if active_gate else "FAIL"
        receiver_record = recorded.get("receivers", {}).get(receiver, {})
        recorded_fit = (receiver_record.get("active_analysis") or {}).get("offset_fit") or {}
        recorded_disposition = receiver_record.get("active_response_result")
        if recorded_disposition != disposition:
            fit_mismatches.append(f"{receiver}.active_response_result")
        fit_mismatches.extend(
            f"{receiver}.offset_fit.{name}"
            for name in _compare_float_fields(
                active_fit, recorded_fit,
                ("slope_cycles_per_sample_per_unit", "intercept_cycles_per_sample", "r_squared"))
        )
        for name in ("group_median_phase_slope_cycles_per_sample", "offset_units",
                     "monotonic_increasing", "monotonic_decreasing"):
            equal = (_lists_match(active_fit.get(name), recorded_fit.get(name))
                     if name == "group_median_phase_slope_cycles_per_sample"
                     else active_fit.get(name) == recorded_fit.get(name))
            if not equal:
                fit_mismatches.append(f"{receiver}.offset_fit.{name}")

        condition_summaries: dict[str, Any] = {}
        for condition in ("source_on", "source_off"):
            condition_summaries[condition] = {
                "captures": sum(len(summaries[receiver][condition][offset]) for offset in OFFSETS),
                "by_requested_tx_offset_units": {
                    str(offset): {
                        "capture_count": len(summaries[receiver][condition][offset]),
                        "median_phase_slope_cycles_per_sample": _median(
                            summaries[receiver][condition][offset]),
                        "minimum_lag1_coherence": min(coherences[receiver][condition][offset]),
                    }
                    for offset in OFFSETS
                },
            }
        receiver_summaries[receiver] = {
            "alias": "Board " + receiver,
            "active_gate_recomputed": disposition,
            "recorded_active_gate": recorded_disposition,
            "disposition_matches_record": disposition == recorded_disposition,
            "active_minimum_lag1_coherence": min(active_coherence),
            "active_group_median_fit": active_fit,
            "conditions": condition_summaries,
            "phase_units": "cycles/sample",
        }

    all_capture_comparisons_match = all(
        not row.get("recorded_metric_mismatches") for row in capture_results)
    disposition_match = not fit_mismatches
    physical_result = recorded.get("result")
    recorded_experiment_disposition_preserved = physical_result == "INCONCLUSIVE"
    report = {
        "schema": "sdr8266-independent-matched-rawburst-phase-check/1",
        "validator_result": "PASS" if (
            all_capture_comparisons_match and disposition_match and
            recorded_experiment_disposition_preserved) else "FAIL",
        "physical_experiment_result": physical_result,
        "interpretation": "Independent sample-domain reproduction only; this checker does not calibrate RF sample rate or frequency.",
        "method": {
            "captures_recomputed": len(capture_results),
            "estimator": "explicit scalar mean removal and real/imaginary lag-one products with math.fsum",
            "shared_code": "CAP20 decode_raw_burst parser only; no import of the primary estimator or analysis functions",
            "active_gate": {
                "captures_per_offset": 2,
                "minimum_lag1_coherence": MINIMUM_COHERENCE,
                "strict_monotonic_group_medians": True,
                "minimum_group_median_r_squared": MINIMUM_R_SQUARED,
            },
            "sample_rate_hz": None,
            "sample_rate_is_calibrated": False,
        },
        "comparison": {
            "per_capture_metric_mismatches": sum(
                bool(row.get("recorded_metric_mismatches")) for row in capture_results),
            "per_capture_comparison_count": len(capture_results),
            "disposition_matches_record": disposition_match,
            "fit_mismatches": fit_mismatches,
            "recorded_experiment_disposition_preserved": recorded_experiment_disposition_preserved,
        },
        "receivers": receiver_summaries,
        "captures": capture_results,
        "inputs": {
            "run_order": run_order_path.relative_to(repo_root).as_posix()
            if run_order_path.is_relative_to(repo_root) else run_order_path.as_posix(),
            "run_order_sha256": _sha256(run_order_path.read_bytes()),
            "recorded_analysis": analysis_path.relative_to(repo_root).as_posix()
            if analysis_path.is_relative_to(repo_root) else analysis_path.as_posix(),
            "recorded_analysis_sha256": _sha256(analysis_path.read_bytes()),
        },
    }
    return report


def main() -> int:
    default_base = ROOT / "evidence/physical/esp8266-matched-rx-replication-20261130/run-001"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-order", type=Path, default=default_base / "run-order.json")
    parser.add_argument("--analysis", type=Path, default=default_base / "analysis.json")
    parser.add_argument("--output", type=Path, help="write JSON to a new file; refuses overwrite")
    args = parser.parse_args()
    try:
        report = verify_run(args.run_order, args.analysis)
        encoded = json.dumps(report, indent=2, sort_keys=True) + "\n"
        if args.output:
            output = args.output.resolve()
            if output.exists():
                raise FileExistsError(f"refusing to overwrite report: {output}")
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(encoded, encoding="utf-8", newline="\n")
            print(json.dumps({"validator_result": report["validator_result"],
                              "physical_experiment_result": report["physical_experiment_result"],
                              "output": str(output)}, indent=2))
        else:
            print(encoded, end="")
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    return 0 if report["validator_result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
