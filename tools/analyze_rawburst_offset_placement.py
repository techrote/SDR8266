#!/usr/bin/env python3
"""Validate and analyze one complete frozen Board A/B placement run."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import zlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(1, str(ROOT / "tools"))

from sdr8266.rawburst import decode_raw_burst  # noqa: E402
from sdr8266.rawburst_offset import estimate_phase_slope  # noqa: E402
from sdr8266.rawburst_gates import (  # noqa: E402
    MIN_SOURCE_GATE_MARGIN_AT_CAP20_WRITE_US,
)
from sdr8266.rawburst_placement import (  # noqa: E402
    SAMPLE_RATE_REPLAY_ASSUMPTION_HZ, SAMPLES, analyze_metrics, validate_schedule,
)
from run_rawburst_offset_placement import (  # noqa: E402
    RUN_SCHEMA, _hash_file, _repo_path, _verify_plan_inputs,
)

ANALYSIS_SCHEMA = "sdr8266-rawburst-offset-placement-analysis/1"


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _read_reference(reference: dict[str, Any], label: str) -> tuple[dict[str, Any], str]:
    relative = reference.get("path")
    digest = reference.get("sha256")
    _require(isinstance(relative, str) and relative, f"{label} has no path")
    path = _repo_path(relative)
    actual = _hash_file(path)
    _require(actual == digest, f"{label} hash mismatch")
    value = json.loads(path.read_text(encoding="utf-8"))
    _require(isinstance(value, dict), f"{label} is not a JSON object")
    return value, actual


def _verify_status_ref(reference: dict[str, Any], label: str, *, source: bool) -> dict[str, Any]:
    value, _digest = _read_reference(reference, label)
    if source:
        firmware = value.get("firmware") or {}
        _require(value.get("radio_off_verified") is True and
                 value.get("shutdown_checks_passed") is True and
                 firmware.get("firmware") == "sdr8266-tx-fixed-2412" and
                 firmware.get("chip") == "ESP8266EX",
                 f"{label} did not verify the source radio off")
    else:
        firmware = value.get("firmware") or {}
        _require(value.get("radio_off_verified", firmware.get("radio") == "off") is True and
                 firmware.get("firmware") == "sdr8266-rawburst" and
                 firmware.get("chip") == "ESP8266EX" and
                 firmware.get("radio") == "off",
                 f"{label} did not verify an ESP8266 receiver radio-off state")
    return value


def _validate_final_states(run_order: dict[str, Any], plan: dict[str, Any]) -> None:
    postflight = run_order.get("postflight") or {}
    receiver = postflight.get("receiver_experimental_profile_off") or {}
    source = postflight.get("source_experimental_profile_estop") or {}
    _require(run_order.get("result") == "PASS", "physical run is not marked PASS")
    _require(receiver.get("radio_off_verified") is True and
             receiver.get("receiver_centered") is True,
             "experimental receiver did not end radio-off and centered")
    _require(source.get("radio_off_verified") is True and
             source.get("shutdown_checks_passed") is True,
             "experimental source did not end after verified ESTOP")
    restore = postflight.get("restoration") or {}
    for role in ("receiver", "source"):
        record = restore.get(role) or {}
        artifact = (plan.get("restoration", {}).get("artifacts") or {}).get(role) or {}
        _require(record.get("result") == "PASS" and record.get("radio_off_verified") is True,
                 f"{role} firmware restoration was not verified")
        _require(record.get("image_sha256") == artifact.get("image_sha256") and
                 record.get("readback_sha256") == artifact.get("image_sha256"),
                 f"{role} restored flash readback does not match the frozen image")
        status = record.get("firmware_status") or {}
        info = status.get("firmware") or status
        expected_version = artifact.get("version")
        _require(info.get("version") == expected_version and info.get("chip") == "ESP8266EX",
                 f"{role} restored firmware identity mismatch")
    if plan.get("preflight_status_files", {}).get("board_c"):
        board_c = postflight.get("board_c_status_only") or {}
        _require(board_c.get("radio_off_verified") is True and
                 board_c.get("capture_started") is False and
                 board_c.get("rf_stimulus_used") is False,
                 "Board C status-only postflight failed")


def _capture_metric(entry: dict[str, Any], expected: dict[str, Any],
                    run_directory: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    for key in (
            "sequence_index", "block", "pair_id", "cell_id", "condition", "active",
            "source_pll_offset_units_requested", "receiver_pll_offset_units_requested",
            "relative_tx_to_rx_pll_offset_units_requested"):
        _require(entry.get(key) == expected.get(key),
                 f"run-order entry {key} differs from registered sequence {expected['sequence_index']}")
    payload_rel = entry.get("payload_file")
    receipt_rel = entry.get("capture_receipt_file")
    _require(isinstance(payload_rel, str) and isinstance(receipt_rel, str),
             "capture entry has no payload or receipt path")
    payload_path = _repo_path(payload_rel)
    receipt_path = _repo_path(receipt_rel)
    _require(payload_path.is_relative_to(run_directory) and
             receipt_path.is_relative_to(run_directory),
             "capture payload or receipt escaped the run directory")
    payload_sha = _hash_file(payload_path)
    receipt_sha = _hash_file(receipt_path)
    _require(payload_sha == entry.get("payload_sha256"), "capture payload hash mismatch")
    _require(receipt_sha == entry.get("capture_receipt_sha256"), "capture receipt hash mismatch")
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    _require(receipt.get("result") == "PASS" and
             receipt.get("claim_class") == "PHYSICAL-FINITE-RAWBURST",
             "capture receipt is not a passing physical rawburst record")
    device = receipt.get("device") or {}
    expected_device = {
        "firmware": "sdr8266-rawburst", "version": "0.1.6", "chip": "ESP8266EX",
        "cpu_mhz": 80, "flash_bytes": 4_194_304, "capture_map_safe": True,
    }
    for key, value in expected_device.items():
        _require(device.get(key) == value, f"capture receiver identity mismatch at {key}")
    _require(receipt.get("sample_count") == SAMPLES and receipt.get("channel") == 1 and
             receipt.get("encoding") == "cap20-lsb-first-signed-10-bit-A-B" and
             receipt.get("payload_sha256") == payload_sha,
             "capture encoding or fixed acquisition parameters changed")
    gates = receipt.get("capture_integrity_gates") or {}
    for gate in (
            "firmware_success_path", "crc32_match", "exact_sample_count",
            "outside_buffer_zero", "guard_zero", "target_unwritten_and_overrun_error_gates_passed",
            "radio_off"):
        _require(gates.get(gate) is True, f"capture integrity gate failed: {gate}")
    end = receipt.get("capture_end_checks") or {}
    _require(end.get("changed") == SAMPLES and end.get("outside") == 0 and
             end.get("guard") == 0 and end.get("radio_off") == 1,
             "CAP20 end-of-capture sentinel/radio-off check failed")
    payload = payload_path.read_bytes()
    _require(len(payload) == (SAMPLES * 20 + 7) // 8 == receipt.get("payload_bytes"),
             "CAP20 byte length is not exact")
    expected_crc = receipt.get("payload_crc32_expected")
    actual_crc = f"{zlib.crc32(payload) & 0xFFFFFFFF:08X}"
    _require(actual_crc == expected_crc == receipt.get("payload_crc32_actual"),
             "CAP20 payload CRC-32 mismatch")
    samples, decoding = decode_raw_burst(payload, SAMPLES, "cap20")
    _require(decoding.get("padding_bits") == 0, "2048-sample CAP20 must have no padding bits")
    sample_metrics = estimate_phase_slope(samples)

    source_offset = int(expected["source_pll_offset_units_requested"])
    receiver_offset = int(expected["receiver_pll_offset_units_requested"])
    _require(receipt.get("source_pll_offset_units_requested") == source_offset and
             receipt.get("receiver_pll_offset_units_requested") == receiver_offset and
             receipt.get("receiver_requested_offset_helper_called") is (receiver_offset != 0) and
             receipt.get("receiver_phy_xtal_selector_sampled") in {0, 1, 2},
             "receiver offset request/helper/selector record is inconsistent")
    active = expected["condition"] == "active"
    source_control = receipt.get("source_control")
    source_selector = None
    source_helper = None
    if active:
        _require(receipt.get("source_off_control") is False and
                 receipt.get("source_rf_stimulus_commanded_by_capture_host") is True and
                 isinstance(source_control, dict),
                 "active capture lacks its controlled source receipt")
        start = source_control.get("start") or {}
        finish = source_control.get("finish") or {}
        gate = source_control.get("capture_gate_check") or {}
        timing = source_control.get("capture_timing") or {}
        source_selector = start.get("phy_xtal_selector_sampled")
        source_helper = start.get("requested_offset_helper_called")
        _require(start.get("source_pll_offset_units_requested") == source_offset and
                 source_selector in {0, 1, 2} and source_helper is (source_offset != 0),
                 "source ARM helper/selector telemetry is inconsistent")
        _require(finish.get("shutdown_checks_passed") is True and
                 finish.get("pll_offset_center_restore_verified") is True,
                 "source stop or offset restore was not verified")
        remaining = gate.get("remaining_us_lower_bound_at_host_reply")
        delay_ms = timing.get("gate_readback_reply_to_cap20_write_ms")
        _require(gate.get("tx_active_readback") is True and
                 gate.get("tone_gate_register_readback") is True and
                 isinstance(remaining, (int, float)) and isinstance(delay_ms, (int, float)) and
                 float(remaining) - float(delay_ms) * 1000 >=
                 MIN_SOURCE_GATE_MARGIN_AT_CAP20_WRITE_US,
                 "source gate lacked the registered lower-bound margin at CAP20 request")
    else:
        _require(receipt.get("source_off_control") is True and
                 receipt.get("source_rf_stimulus_commanded_by_capture_host") is False and
                 source_control is None and source_offset == 0,
                 "source-off control contains source activity")

    for label in ("source_status_before", "source_status_after"):
        status_ref = entry.get(label) or {}
        status = _verify_status_ref(status_ref, f"capture {expected['sequence_index']} {label}",
                                    source=True)
        _require(status.get("firmware", {}).get("version") == "0.1.20",
                 f"capture {expected['sequence_index']} source status used the wrong firmware")

    metric = {
        "sequence_index": int(expected["sequence_index"]),
        "block": int(expected["block"]),
        "pair_id": expected["pair_id"],
        "cell_id": expected["cell_id"],
        "condition": expected["condition"],
        "active": bool(expected["active"]),
        "source_off_control": bool(expected["source_off_control"]),
        "source_pll_offset_units_requested": source_offset,
        "receiver_pll_offset_units_requested": receiver_offset,
        "relative_tx_to_rx_pll_offset_units_requested": int(
            expected["relative_tx_to_rx_pll_offset_units_requested"]),
        "sample_count": SAMPLES,
        "payload_sha256": payload_sha,
        "capture_receipt_sha256": receipt_sha,
        "payload_crc32": actual_crc,
        "lag1_coherence": sample_metrics["lag1_coherence"],
        "phase_slope_cycles_per_sample": sample_metrics["phase_slope_cycles_per_sample"],
        "dc_i_relative": sample_metrics["dc_i_relative"],
        "dc_q_relative": sample_metrics["dc_q_relative"],
        "centered_rms_relative": sample_metrics["centered_rms_relative"],
        "receiver_requested_offset_helper_called": receipt["receiver_requested_offset_helper_called"],
        "receiver_phy_xtal_selector_sampled": receipt["receiver_phy_xtal_selector_sampled"],
        "source_requested_offset_helper_called": source_helper,
        "source_phy_xtal_selector_sampled": source_selector,
        "source_association": "ACTIVE" if active else "SOURCE-OFF-CONTROL",
    }
    return metric, receipt


def analyze_run(run_directory: Path) -> dict[str, Any]:
    run_directory = _repo_path(run_directory)
    run_order_path = run_directory / "run-order.json"
    run_order = json.loads(run_order_path.read_text(encoding="utf-8"))
    _require(run_order.get("schema") == RUN_SCHEMA, "unrecognized run-order schema")
    plan_path = _repo_path(run_order["preregistration_file"])
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    plan_sha = _verify_plan_inputs(plan, plan_path, require_clean=False)
    _require(plan_sha == run_order.get("preregistration_sha256"),
             "run order refers to a different preregistration")
    frozen_commit = run_order.get("preregistration_commit")
    _require(isinstance(frozen_commit, str) and frozen_commit,
             "run order does not identify the commit containing the frozen preregistration")
    subprocess.run(["git", "merge-base", "--is-ancestor", frozen_commit, "HEAD"],
                   cwd=ROOT, check=True, capture_output=True)
    committed_plan = subprocess.check_output(
        ["git", "show", f"{frozen_commit}:{plan_path.relative_to(ROOT).as_posix()}"],
        cwd=ROOT,
    )
    _require(hashlib.sha256(committed_plan).hexdigest().upper() == plan_sha,
             "recorded preregistration commit does not contain the exact frozen plan")
    _require(run_order.get("source_commit") == plan.get("source_commit"),
             "run order source commit differs from the frozen preregistration")
    validate_schedule(plan["schedule"])

    preflight = run_order.get("preflight") or {}
    receiver_preflight = _verify_status_ref(
        preflight.get("receiver") or {}, "fresh Board A preflight", source=False)
    source_preflight = _verify_status_ref(
        preflight.get("source") or {}, "fresh Board B preflight", source=True)
    _require(receiver_preflight.get("firmware", {}).get("version") == "0.1.6" and
             receiver_preflight.get("firmware", {}).get("cpu_mhz") == 80,
             "fresh Board A preflight has the wrong firmware profile")
    _require(source_preflight.get("firmware", {}).get("version") == "0.1.20" and
             source_preflight.get("firmware", {}).get("cpu_mhz") == 80,
             "fresh Board B preflight has the wrong firmware profile")
    if plan.get("preflight_status_files", {}).get("board_c"):
        _verify_status_ref(preflight.get("board_c_status_only") or {},
                           "fresh Board C status-only preflight", source=False)

    _validate_final_states(run_order, plan)

    capture_entries = run_order.get("captures") or []
    schedule = plan["schedule"]
    _require(len(capture_entries) == len(schedule) == 32,
             "run is incomplete: expected all 32 registered captures")
    metrics: list[dict[str, Any]] = []
    for entry, expected in zip(capture_entries, schedule):
        metric, _receipt = _capture_metric(entry, expected, run_directory)
        metrics.append(metric)

    run_summary_path = run_directory / "run-summary.json"
    run_summary = json.loads(run_summary_path.read_text(encoding="utf-8"))
    _require(run_summary.get("result") == "PASS" and
             run_summary.get("capture_count") == 32 and
             run_summary.get("active_capture_count") == 16 and
             run_summary.get("source_off_control_count") == 16 and
             run_summary.get("run_order_sha256") == _hash_file(run_order_path),
             "run summary does not match the complete hash-linked run order")

    analysis = analyze_metrics(metrics, schedule=schedule,
                               integrity_pass=True, final_safe_off=True)
    return {
        "schema": ANALYSIS_SCHEMA,
        "mission": "SDR8266-RX-001",
        "claim_class": "PHYSICAL-FINITE-RAWBURST-ANALYSIS",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "result": analysis["result"],
        "run_order_file": run_order_path.relative_to(ROOT).as_posix(),
        "run_order_sha256": _hash_file(run_order_path),
        "preregistration_file": plan_path.relative_to(ROOT).as_posix(),
        "preregistration_sha256": plan_sha,
        "capture_count": len(metrics),
        "integrity_gate": "PASS",
        "tx_shutdown_and_firmware_restoration_gate": "PASS",
        "analysis": analysis,
        "captures": metrics,
        "method": {
            "encoding": "CAP20-LSB20-S10",
            "sample_rate_replay_assumption_hz": SAMPLE_RATE_REPLAY_ASSUMPTION_HZ,
            "sample_rate_is_calibrated": False,
            "requested_offsets_are_calibrated": False,
            "phase_slope_method": "lag-one phase advance after per-record complex mean removal",
        },
        "scope": (
            "Acquisition integrity, source association and sample-domain phase comparison "
            "are independent gates. No absolute frequency, sample clock, RF power, spectrum, "
            "sensitivity or compliance measurement is made."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path,
                        help="analysis JSON path; defaults to <run-dir>/analysis.json")
    args = parser.parse_args()
    run_directory = _repo_path(args.run_dir)
    output_path = _repo_path(args.output) if args.output else run_directory / "analysis.json"
    if output_path.exists():
        parser.error(f"analysis output already exists: {output_path}")
    try:
        analysis = analyze_run(run_directory)
        with output_path.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(analysis, indent=2, sort_keys=True) + "\n")
    except (OSError, RuntimeError, ValueError, KeyError) as exc:
        parser.error(str(exc))
    print(json.dumps({"result": analysis["result"], "capture_count": 32,
                      "analysis_file": output_path.relative_to(ROOT).as_posix()}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
