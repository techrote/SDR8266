#!/usr/bin/env python3
"""Verify and analyze a preregistered finite ESP8266 CAP20 timing scan."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "python"))

from run_rawburst_cadence_scan import (  # noqa: E402
    PREREGISTRATION, load_preregistration,
)


def _json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object in {path.name}")
    return value


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _safe_member(directory: Path, name: str) -> Path:
    if not name or Path(name).name != name or name in {".", ".."}:
        raise ValueError(f"artifact manifest contains a non-local filename: {name!r}")
    path = directory / name
    if not path.is_file():
        raise ValueError(f"missing run artifact: {name}")
    return path


def _verify_artifact_hashes(directory: Path, run_path: Path) -> dict[str, str]:
    manifest_path = directory / "artifact-hashes.json"
    hashes = _json(manifest_path)
    expected_run_hash = hashes.get(run_path.name)
    if not isinstance(expected_run_hash, str):
        raise ValueError("artifact manifest does not hash scan-run.json")
    for name, expected in hashes.items():
        if not isinstance(expected, str) or len(expected) != 64:
            raise ValueError(f"invalid SHA-256 for {name!r}")
        artifact = _safe_member(directory, name)
        actual = _digest(artifact.read_bytes())
        if actual != expected.upper():
            raise ValueError(f"SHA-256 mismatch for {name}")
    if _digest(run_path.read_bytes()) != expected_run_hash.upper():
        raise ValueError("scan-run.json hash does not match artifact manifest")
    return {str(name): str(value).upper() for name, value in hashes.items()}


def linear_fit(xs: list[float], ys: list[float], *, allow_constant_y: bool = False) -> dict[str, Any]:
    if len(xs) != len(ys) or len(xs) < 2:
        raise ValueError("linear fit requires at least two paired values")
    x_mean = math.fsum(xs) / len(xs)
    y_mean = math.fsum(ys) / len(ys)
    ss_x = math.fsum((x - x_mean) ** 2 for x in xs)
    ss_y = math.fsum((y - y_mean) ** 2 for y in ys)
    if ss_x <= 0 or (ss_y <= 0 and not allow_constant_y):
        raise ValueError("linear fit requires varying x and y values")
    slope = math.fsum((x - x_mean) * (y - y_mean)
                      for x, y in zip(xs, ys, strict=True)) / ss_x
    intercept = y_mean - slope * x_mean
    residual_ss = math.fsum((y - (intercept + slope * x)) ** 2
                            for x, y in zip(xs, ys, strict=True))
    slope_standard_error = math.sqrt((residual_ss / (len(xs) - 2)) / ss_x) if len(xs) > 2 else None
    return {
        "slope": slope,
        "intercept": intercept,
        "r_squared": max(0.0, 1.0 - residual_ss / ss_y) if ss_y > 0 else 1.0,
        "slope_standard_error": slope_standard_error,
        "slope_95pct_normal_approx": ([
            slope - 1.96 * slope_standard_error,
            slope + 1.96 * slope_standard_error,
        ] if slope_standard_error is not None else None),
        "residual_sum_squares": residual_ss,
    }


def _capture_budget(receipt: dict[str, Any], sample_count: int, baud: int) -> dict[str, float]:
    source = receipt.get("source_control")
    if not isinstance(source, dict):
        raise ValueError("capture receipt is missing controlled source records")
    gate = source.get("capture_gate_check")
    timing = source.get("capture_timing")
    if not isinstance(gate, dict) or not isinstance(timing, dict):
        raise ValueError("capture receipt lacks live gate or host timing records")
    remaining = gate.get("remaining_us_lower_bound_at_host_reply")
    host_delay_ms = timing.get("gate_readback_reply_to_cap20_write_ms")
    if (not isinstance(remaining, (int, float)) or
            not isinstance(host_delay_ms, (int, float)) or
            not math.isfinite(float(host_delay_ms)) or float(host_delay_ms) < 0):
        raise ValueError("capture receipt contains invalid source gate timing")
    command_cycles = receipt.get("command_recognition_to_capture_counter_start_cpu_cycles")
    capture_cycles = receipt.get("capture_counter_start_to_done_cpu_cycles")
    cpu_mhz = receipt.get("device", {}).get("cpu_mhz")
    if (not isinstance(command_cycles, int) or command_cycles <= 0 or
            not isinstance(capture_cycles, int) or capture_cycles <= 0 or
            not isinstance(cpu_mhz, (int, float)) or cpu_mhz <= 0):
        raise ValueError("capture receipt contains invalid CCOUNT or CPU clock values")
    command_bytes = len(f"CAP20 {sample_count}\n".encode("ascii"))
    uart_wire_us = command_bytes * 10.0 / baud * 1_000_000.0
    ccount_elapsed_us = (command_cycles + capture_cycles) / float(cpu_mhz)
    elapsed_budget_us = float(host_delay_ms) * 1000.0 + uart_wire_us + ccount_elapsed_us
    return {
        "remaining_lower_bound_at_host_reply_us": float(remaining),
        "gate_reply_to_cap20_write_ms": float(host_delay_ms),
        "cap20_line_bytes": float(command_bytes),
        "ideal_uart_8n1_wire_us": uart_wire_us,
        "command_recognition_to_done_cpu_cycles": float(command_cycles + capture_cycles),
        "receiver_cpu_mhz_reported": float(cpu_mhz),
        "ccount_elapsed_us_at_reported_clock": ccount_elapsed_us,
        "nominal_estimated_margin_through_done_us": float(remaining) - elapsed_budget_us,
    }


def analyze_scan(capture_dir: Path, *, preregistration_path: Path = PREREGISTRATION) -> dict[str, Any]:
    capture_dir = capture_dir.resolve()
    run_path = capture_dir / "scan-run.json"
    if not run_path.is_file():
        raise ValueError("capture directory has no scan-run.json")
    plan, plan_hash = load_preregistration(preregistration_path.resolve())
    run = _json(run_path)
    hashes = _verify_artifact_hashes(capture_dir, run_path)
    if (run.get("schema") != "sdr8266-rawburst-cadence-run/1" or
            run.get("claim_class") != "PHYSICAL-FINITE-RAWBURST-TIMING"):
        raise ValueError("unexpected cadence run schema or claim class")
    if (run.get("preregistration_sha256") != plan_hash or
            run.get("preregistration_file") != Path(preregistration_path).resolve().relative_to(ROOT).as_posix()):
        raise ValueError("run receipt does not identify the supplied preregistration")
    method = plan["method"]
    receiver_firmware_version = plan["specimens"]["receiver"]["required_firmware"].split()[-1]
    receiver_cpu_mhz = plan["specimens"]["receiver"].get(
        "cpu_mhz_reported", 160 if receiver_firmware_version == "0.1.4" else 80)
    source_firmware_version = plan["specimens"]["source"]["required_firmware"].split()[-1]
    capture_counter_scope = method.get("capture_counter_start_to_done_scope")
    if not capture_counter_scope:
        if receiver_firmware_version == "0.1.3":
            capture_counter_scope = (
                "Capture-start CCOUNT begins immediately after the armed register read and before the pulse write; "
                "it includes pulse assert/deassert writes and status polling through first observed DONE, and excludes count/arm setup."
            )
        elif receiver_firmware_version == "0.1.2":
            capture_counter_scope = (
                "Capture-start CCOUNT begins before count/arm/pulse register writes and ends when DONE is first observed; "
                "it includes those setup writes and status polling."
            )
        else:
            capture_counter_scope = (
                "Capture-start CCOUNT boundary follows the pinned rawburst firmware implementation; see specimen source and receipt."
            )
    schedule = method["schedule"]
    sample_counts = method["sample_counts"]
    block_count = method["block_count"]
    baud = method["baud"]
    source_gate_minimum_us = method["source_capture_gate_min_remaining_lower_bound_us"]
    if (run.get("schedule") != schedule or
            run.get("sample_counts") != sample_counts or
            run.get("block_count") != block_count or run.get("baud") != baud):
        raise ValueError("run settings differ from the preregistered protocol")
    captures = run.get("captures")
    if not isinstance(captures, list) or len(captures) != len(schedule):
        raise ValueError("run does not contain the complete preregistered capture schedule")
    if run.get("capture_count_completed") != len(schedule):
        raise ValueError("run completion count differs from the preregistered schedule")
    if run.get("result") != "CAPTURES_COMPLETE_PENDING_ANALYSIS":
        raise ValueError("run is incomplete and cannot pass the cadence gate")

    records: list[dict[str, Any]] = []
    budgets: list[dict[str, Any]] = []
    for expected, row in zip(schedule, captures, strict=True):
        if not isinstance(row, dict):
            raise ValueError("run capture rows must be JSON objects")
        if any(row.get(key) != value for key, value in expected.items()):
            raise ValueError("run capture order differs from preregistered schedule")
        if row.get("result") != "PASS":
            raise ValueError(f"capture {expected['capture_index']} did not pass")
        payload_path = _safe_member(capture_dir, str(row.get("payload_file", "")))
        receipt_path = _safe_member(capture_dir, str(row.get("capture_receipt_file", "")))
        if payload_path.name not in hashes or receipt_path.name not in hashes:
            raise ValueError("capture payload or sidecar is absent from artifact hash manifest")
        receipt = _json(receipt_path)
        payload_hash = _digest(payload_path.read_bytes())
        sample_count = expected["sample_count"]
        if (receipt.get("result") != "PASS" or
                receipt.get("device", {}).get("firmware") != "sdr8266-rawburst" or
                receipt.get("device", {}).get("version") != receiver_firmware_version or
                receipt.get("device", {}).get("chip") != "ESP8266EX" or
                receipt.get("device", {}).get("cpu_mhz") != receiver_cpu_mhz or
                receipt.get("channel") != 1 or receipt.get("sample_count") != sample_count or
                receipt.get("payload_bytes") != math.ceil(sample_count * 20 / 8) or
                receipt.get("payload_sha256") != payload_hash or
                row.get("payload_sha256") != payload_hash):
            raise ValueError(f"capture {expected['capture_index']} failed payload or receiver identity checks")
        source = receipt.get("source_control")
        if not isinstance(source, dict):
            raise ValueError(f"capture {expected['capture_index']} has no owned-source record")
        start = source.get("start", {})
        initial_tx = start.get("initial_firmware", {}) if isinstance(start, dict) else {}
        gate = source.get("capture_gate_check", {})
        finish = source.get("finish", {})
        if (initial_tx.get("firmware") != "sdr8266-tx-fixed-2412" or
                initial_tx.get("version") != source_firmware_version or
                gate.get("tx_active_readback") is not True or
                gate.get("tone_gate_register_readback") is not True or
                not isinstance(gate.get("remaining_us_lower_bound_at_host_reply"), (int, float)) or
                gate["remaining_us_lower_bound_at_host_reply"] < source_gate_minimum_us or
                finish.get("shutdown_checks_passed") is not True or
                receipt.get("radio_state_after_capture") != "off"):
            raise ValueError(f"capture {expected['capture_index']} failed TX gate or shutdown checks")
        capture_cycles = receipt.get("capture_counter_start_to_done_cpu_cycles")
        start_cycles = receipt.get("command_recognition_to_capture_counter_start_cpu_cycles")
        if (not isinstance(capture_cycles, int) or capture_cycles <= 0 or
                not isinstance(start_cycles, int) or not 0 < start_cycles < 80_000 or
                row.get("capture_counter_start_to_done_cpu_cycles") != capture_cycles or
                row.get("command_recognition_to_capture_counter_start_cpu_cycles") != start_cycles):
            raise ValueError(f"capture {expected['capture_index']} lacks valid firmware timing counters")
        budget = _capture_budget(receipt, sample_count, baud)
        budget.update({"capture_index": expected["capture_index"],
                       "sample_count": sample_count})
        budgets.append(budget)
        records.append({
            "capture_index": expected["capture_index"],
            "block_index": expected["block_index"],
            "sample_count": sample_count,
            "capture_counter_start_to_done_cpu_cycles": capture_cycles,
            "command_recognition_to_capture_counter_start_cpu_cycles": start_cycles,
            "payload_sha256": payload_hash,
        })

    all_x = [float(record["sample_count"]) for record in records]
    all_y = [float(record["capture_counter_start_to_done_cpu_cycles"]) for record in records]
    fit = linear_fit(all_x, all_y)
    medians: list[dict[str, float]] = []
    for sample_count in sample_counts:
        values = sorted(record["capture_counter_start_to_done_cpu_cycles"] for record in records
                        if record["sample_count"] == sample_count)
        if len(values) != block_count:
            raise ValueError("sample count does not have the preregistered repeat count")
        middle = len(values) // 2
        median = (values[middle - 1] + values[middle]) / 2.0
        medians.append({
            "sample_count": float(sample_count),
            "median_capture_counter_start_to_done_cpu_cycles": float(median),
            "minimum_capture_counter_start_to_done_cpu_cycles": float(values[0]),
            "maximum_capture_counter_start_to_done_cpu_cycles": float(values[-1]),
            "repeat_range_cpu_cycles": float(values[-1] - values[0]),
        })
    medians_increase = all(
        medians[index]["median_capture_counter_start_to_done_cpu_cycles"] <
        medians[index + 1]["median_capture_counter_start_to_done_cpu_cycles"]
        for index in range(len(medians) - 1)
    )
    block_fits = []
    for block_index in range(1, block_count + 1):
        block_records = [record for record in records if record["block_index"] == block_index]
        block_fit = linear_fit(
            [float(record["sample_count"]) for record in block_records],
            [float(record["capture_counter_start_to_done_cpu_cycles"]) for record in block_records],
        )
        block_fits.append({"block_index": block_index, **block_fit})
    block_slopes = [item["slope"] for item in block_fits]
    mean_slope = math.fsum(block_slopes) / len(block_slopes)
    slope_cv = (math.sqrt(math.fsum((slope - mean_slope) ** 2 for slope in block_slopes)
                          / len(block_slopes)) / abs(mean_slope)) if mean_slope else math.inf
    fitted_span = abs(fit["slope"] * (max(sample_counts) - min(sample_counts)))
    median_residuals = [
        item["median_capture_counter_start_to_done_cpu_cycles"] -
        (fit["intercept"] + fit["slope"] * item["sample_count"])
        for item in medians
    ]
    normalized_group_median_residual = (
        max(abs(value) for value in median_residuals) / fitted_span
        if fitted_span > 0 else math.inf
    )
    control_fit = linear_fit(
        all_x,
        [float(record["command_recognition_to_capture_counter_start_cpu_cycles"])
         for record in records],
        allow_constant_y=True,
    )
    thresholds = plan["predeclared_gates"]["relative_cpu_cycle_cadence"]
    integrity_pass = len(records) == len(schedule)
    fit_pass = fit["r_squared"] >= thresholds["minimum_overall_r_squared"]
    curvature_pass = normalized_group_median_residual <= thresholds[
        "maximum_group_median_residual_fraction_of_fitted_span"]
    blocks_positive = all(slope > 0 for slope in block_slopes)
    block_slope_cv_limit = thresholds.get(
        "population_cv_of_block_slopes_max",
        thresholds.get("population_cv_of_four_block_slopes_max"),
    )
    if not isinstance(block_slope_cv_limit, (int, float)):
        raise ValueError("preregistration lacks a valid block-slope CV gate")
    slope_cv_pass = slope_cv <= block_slope_cv_limit
    cadence_pass = (integrity_pass and fit_pass and curvature_pass and medians_increase and
                    blocks_positive and slope_cv_pass)
    source_gate_threshold_us = plan["predeclared_gates"]["source_gate_budget"][
        "minimum_post_budget_margin_us"]
    budget_pass = all(
        item["nominal_estimated_margin_through_done_us"] >= source_gate_threshold_us
        for item in budgets
    )
    source_dispositions = {
        "live_gate_admission": "PASS",
        "nominal_reported_cpu_clock_gate_budget": "PASS_CONDITIONAL" if budget_pass else "FAIL",
        "direct_gate_readback_at_acquisition_instant": "NOT_AVAILABLE",
    }
    result = "PASS" if cadence_pass else "FAIL"
    return {
        "schema": "sdr8266-rawburst-cadence-analysis/1",
        "mission": "SDR8266-RX-001",
        "claim_class": "DERIVED-FROM-PHYSICAL-FINITE-RAWBURST",
        "result": result,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "run_file": "scan-run.json",
        "run_sha256": _digest(run_path.read_bytes()),
        "preregistration_file": Path(preregistration_path).resolve().relative_to(ROOT).as_posix(),
        "preregistration_sha256": plan_hash,
        "artifact_count_hashed": len(hashes),
        "capture_integrity": "PASS" if integrity_pass else "FAIL",
        "relative_cpu_cycle_cadence": {
            "result": "PASS" if cadence_pass else "FAIL",
            "captures": len(records),
            "ordinary_least_squares_cycles_vs_requested_samples": fit,
            "minimum_r_squared": thresholds["minimum_overall_r_squared"],
            "per_count_median_residuals_cpu_cycles": median_residuals,
            "maximum_group_median_residual_fraction_of_fitted_span": normalized_group_median_residual,
            "maximum_allowed_group_median_residual_fraction_of_fitted_span": thresholds[
                "maximum_group_median_residual_fraction_of_fitted_span"],
            "group_median_residual_gate": "PASS" if curvature_pass else "FAIL",
            "median_cycles_by_sample_count": medians,
            "median_cycles_strictly_increasing": medians_increase,
            "per_block_fits": block_fits,
            "per_block_slope_population_cv": slope_cv,
            "maximum_block_slope_cv": block_slope_cv_limit,
            "command_recognition_to_counter_start_control_fit": control_fit,
            "nominal_capture_word_rate_hz_if_cpu_uses_reported_mhz":
                float(receiver_cpu_mhz) * 1_000_000.0 / fit["slope"] if fit["slope"] > 0 else None,
            "scope": f"Finite capture-counter-start-to-DONE CPU-cycle cadence versus requested capture words. {capture_counter_scope} This is not the undocumented RF ADC rate.",
        },
        "source_gate_timing": {
            "dispositions": source_dispositions,
            "per_capture_budget": budgets,
            "minimum_required_post_budget_margin_us": source_gate_threshold_us,
            "scope": f"Live source gate is sampled before CAP20. The derived budget uses host timestamps, ideal 8N1 wire time, and firmware-reported {receiver_cpu_mhz} MHz. It omits unmeasured host/USB queue delay and does not directly read the RF gate at the acquisition instant, so PASS is conditional and is not proof of exact source overlap.",
        },
        "absolute_sample_rate_hz": {
            "result": "INCONCLUSIVE",
            "nominal_sample_rate_replay_assumption": run.get("sample_rate_hz_user_supplied"),
            "physical_measurement": False,
            "reason": "The CPU CCOUNT rate can be calibrated independently, but the rawburst acquisition sample clock remains undocumented and unmeasured; the supplied replay rate is not a physical measurement.",
        },
        "captures": records,
        "limitations": plan["interpretation_limits"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture-dir", required=True, type=Path,
                        help="directory containing a completed physical cadence run")
    parser.add_argument("--preregistration", type=Path, default=PREREGISTRATION,
                        help="the exact preregistration file named by scan-run.json")
    parser.add_argument("--output", required=True, type=Path,
                        help="new analysis JSON receipt; existing files are never overwritten")
    args = parser.parse_args()
    if args.output.exists():
        parser.error(f"refusing to overwrite existing receipt: {args.output}")
    try:
        receipt = analyze_scan(args.capture_dir, preregistration_path=args.preregistration)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    output = args.output.resolve()
    try:
        receipt["receipt_file"] = output.relative_to(ROOT).as_posix()
    except ValueError:
        receipt["receipt_file"] = output.as_posix()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                      encoding="utf-8", newline="\n")
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
