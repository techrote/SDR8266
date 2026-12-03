#!/usr/bin/env python3
"""Verify and analyze a frozen Board A fixed-TX RX-LO screen with sham controls."""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
from datetime import datetime, timezone
from pathlib import Path
import sys
from typing import Any
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst_offset import (
    _load_capture,
    analyze_fixed_tx_receiver_lo_scan,
    estimate_phase_slope,
)
from run_rawburst_rxlo_controlled_scan import (
    EXPECTED_RX_OFFSETS,
    EXPECTED_SAMPLES,
    MIN_ACTIVE_HIGHER_PAIRS,
    MIN_COHERENCE,
    MIN_MEDIAN_COHERENCE_CONTRAST,
    validate_source_capture_timing,
    PREREG_SCHEMA,
    RUN_SCHEMA,
    _validate_source,
    _sha256_file,
    validate_preregistration,
)


def _resolve(path_value: str | Path, repo_root: Path = ROOT) -> Path:
    path = Path(path_value)
    return path.resolve() if path.is_absolute() else (repo_root / path).resolve()


def _portable(path: Path, repo_root: Path = ROOT) -> str:
    """Use a repository-relative evidence path when possible, otherwise an absolute path."""
    resolved = Path(path).resolve()
    try:
        return resolved.relative_to(Path(repo_root).resolve()).as_posix()
    except ValueError:
        return resolved.as_posix()


def _wrapped_phase_delta(active: float, control: float) -> float:
    """Wrap a lag-one phase difference to half a cycle in cycles/sample."""
    return ((active - control + 0.5) % 1.0) - 0.5


def summarize_source_pairs(pairs: dict[str, dict[str, dict[str, Any]]]
                           ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Score paired coherence contrast; subtract phase only above the sham floor."""
    pair_results: list[dict[str, Any]] = []
    valid_phase_pairs = 0
    for pair_id, pair in sorted(pairs.items()):
        if set(pair) != {"source_on", "source_off"}:
            raise ValueError(f"source pair {pair_id} is incomplete")
        active = pair["source_on"]
        off = pair["source_off"]
        coherence_delta = active["lag1_coherence"] - off["lag1_coherence"]
        phase_valid = (active["lag1_coherence"] >= MIN_COHERENCE and
                       off["lag1_coherence"] >= MIN_COHERENCE)
        phase_delta = (_wrapped_phase_delta(active["phase_slope_cycles_per_sample"],
                                            off["phase_slope_cycles_per_sample"])
                       if phase_valid else None)
        valid_phase_pairs += int(phase_valid)
        pair_results.append({
            "pair_id": pair_id,
            "receiver_pll_offset_units_requested": active["receiver_pll_offset_units_requested"],
            "active_lag1_coherence": active["lag1_coherence"],
            "source_off_lag1_coherence": off["lag1_coherence"],
            "active_minus_off_lag1_coherence": coherence_delta,
            "active_coherence_greater_than_off": coherence_delta > 0.0,
            "phase_delta_valid": phase_valid,
            "active_minus_off_phase_slope_cycles_per_sample": phase_delta,
        })
    deltas = [row["active_minus_off_lag1_coherence"] for row in pair_results]
    higher_count = sum(row["active_coherence_greater_than_off"] for row in pair_results)
    median_contrast = float(statistics.median(deltas)) if deltas else None
    passed = (len(pair_results) == 12 and higher_count >= MIN_ACTIVE_HIGHER_PAIRS and
              median_contrast is not None and
              median_contrast >= MIN_MEDIAN_COHERENCE_CONTRAST)
    return pair_results, {
        "result": "PASS" if passed else "FAIL",
        "paired_capture_count": len(pair_results),
        "active_coherence_greater_than_off_count": higher_count,
        "median_active_minus_off_lag1_coherence": median_contrast,
        "minimum_active_higher_pairs": MIN_ACTIVE_HIGHER_PAIRS,
        "minimum_median_coherence_contrast": MIN_MEDIAN_COHERENCE_CONTRAST,
        "phase_valid_pair_count": valid_phase_pairs,
        "phase_floor_lag1_coherence": MIN_COHERENCE,
    }


def analyze_run(run_order_path: Path, run_summary_path: Path,
                preregistration_path: Path, *,
                repo_root: Path = ROOT) -> dict[str, Any]:
    """Recheck every capture/status hash and emit independent source/offset gates."""
    repo_root = Path(repo_root).resolve()
    run_order_path = Path(run_order_path).resolve()
    run_summary_path = Path(run_summary_path).resolve()
    preregistration_path = Path(preregistration_path).resolve()
    run_dir = run_order_path.parent
    plan = json.loads(preregistration_path.read_text(encoding="utf-8"))
    run_order = json.loads(run_order_path.read_text(encoding="utf-8"))
    run_summary = json.loads(run_summary_path.read_text(encoding="utf-8"))
    schedule = validate_preregistration(plan, repo_root=repo_root)
    if plan.get("schema") != PREREG_SCHEMA:
        raise ValueError("unsupported preregistration schema")
    if (run_order.get("schema") != RUN_SCHEMA or
            run_order.get("preregistration_sha256") != _sha256_file(preregistration_path)):
        raise ValueError("run order is not bound to the supplied preregistration")
    if (run_summary.get("result") != "CAPTURES_COMPLETE_PENDING_ANALYSIS" or
            run_summary.get("final_safe_off_verified") is not True or
            run_order.get("result") != "CAPTURES_COMPLETE_PENDING_ANALYSIS"):
        raise ValueError("run did not complete every capture with verified final safe-off")
    if run_order.get("schedule") != schedule:
        raise ValueError("run order's registered schedule differs from the preregistration")
    if len(run_order.get("captures") or []) != len(schedule):
        raise ValueError("run order does not contain the complete frozen capture schedule")
    postflight_path = _resolve(run_order.get("postflight", ""), repo_root)
    if (not postflight_path.is_file() or
            _sha256_file(postflight_path) != run_order.get("postflight_sha256")):
        raise ValueError("final safe-off postflight receipt is missing or changed")
    postflight = json.loads(postflight_path.read_text(encoding="utf-8"))
    if (not (postflight.get("receiver") or {}).get("radio_off_verified") or
            (postflight.get("receiver") or {}).get("matched_profile") is not True):
        raise ValueError("Board A final status does not show the registered profile radio-off")
    final_source = (postflight.get("source") or {}).get("status_receipt")
    if not isinstance(final_source, dict):
        raise ValueError("final Board B status receipt is missing from postflight")
    _validate_source(final_source)
    identity_path = _resolve(run_order.get("identity_preflight", ""), repo_root)
    if (not identity_path.is_file() or
            _sha256_file(identity_path) != run_order.get("identity_preflight_sha256")):
        raise ValueError("identity preflight receipt is missing or changed")
    identity = json.loads(identity_path.read_text(encoding="utf-8"))
    if (not (identity.get("receiver") or {}).get("radio_off_verified") or
            not (identity.get("source") or {}).get("radio_off_verified")):
        raise ValueError("initial receiver/source radio-off identity gate did not pass")

    per_capture: list[dict[str, Any]] = []
    active_receipts: list[Path] = []
    active_offsets: list[int] = []
    pairs: dict[str, dict[str, dict[str, Any]]] = {}
    control_status_checks = 0
    source_on_safety_checks = 0
    source_gate_timing_checks = 0
    for index, (planned, entry) in enumerate(zip(schedule, run_order["captures"]), start=1):
        for key in ("sequence_index", "block", "pair_id", "pair_position", "condition",
                    "source_pll_offset_units_requested", "receiver_pll_offset_units_requested",
                    "relative_tx_to_rx_pll_offset_units_requested"):
            if entry.get(key) != planned.get(key):
                raise ValueError(f"capture {index} differs from the frozen schedule at {key}")
        if entry.get("sequence_index") != index or entry.get("result") != "PASS":
            raise ValueError(f"capture {index} is incomplete, failed or out of sequence")
        condition = planned["condition"]
        rx_offset = planned["receiver_pll_offset_units_requested"]
        receipt_path = _resolve(entry.get("capture_receipt_file", ""), repo_root)
        payload_path = _resolve(entry.get("payload_file", ""), repo_root)
        if not receipt_path.is_file() or _sha256_file(receipt_path) != entry.get("capture_receipt_sha256"):
            raise ValueError(f"capture {index} sidecar is missing or changed")
        if not payload_path.is_file() or _sha256_file(payload_path) != entry.get("payload_sha256"):
            raise ValueError(f"capture {index} CAP20 payload is missing or changed")
        receipt_bytes = receipt_path.read_bytes()
        receipt = json.loads(receipt_bytes.decode("utf-8"))
        payload = payload_path.read_bytes()
        if (receipt.get("payload_sha256") != entry.get("payload_sha256") or
                receipt.get("payload_file") is None or
                _resolve(receipt["payload_file"], repo_root) != payload_path):
            raise ValueError(f"capture {index} sidecar points at different payload bytes")
        if (len(payload) != EXPECTED_SAMPLES * 20 // 8 or
                receipt.get("payload_bytes") != len(payload) or
                receipt.get("sample_count") != EXPECTED_SAMPLES or
                receipt.get("received_sample_count") != EXPECTED_SAMPLES):
            raise ValueError(f"capture {index} CAP20 size or sample count is invalid")
        crc = f"{zlib.crc32(payload) & 0xffffffff:08X}"
        if (receipt.get("payload_crc32_actual") != crc or
                receipt.get("payload_crc32_expected") != crc):
            raise ValueError(f"capture {index} CAP20 CRC mismatch")
        if (receipt.get("result") != "PASS" or
                receipt.get("claim_class") != "PHYSICAL-FINITE-RAWBURST" or
                (receipt.get("device") or {}).get("version") != "0.1.3" or
                (receipt.get("device") or {}).get("chip") != "ESP8266EX" or
                receipt.get("receiver_pll_offset_units_requested") != rx_offset or
                receipt.get("receiver_pll_offset_hardware_readback") is not False or
                receipt.get("receiver_pll_center_restore_issued") is not True or
                receipt.get("radio_state_after_capture") != "off"):
            raise ValueError(f"capture {index} profile/receiver teardown metadata is invalid")
        integrity = receipt.get("capture_integrity_gates") or {}
        end_checks = receipt.get("capture_end_checks") or {}
        if (integrity.get("crc32_match") is not True or
                integrity.get("exact_sample_count") is not True or
                integrity.get("guard_zero") is not True or
                integrity.get("outside_buffer_zero") is not True or
                integrity.get("target_unwritten_and_overrun_error_gates_passed") is not True or
                integrity.get("radio_off") is not True or
                end_checks.get("changed") != EXPECTED_SAMPLES or
                end_checks.get("guard") != 0 or end_checks.get("outside") != 0 or
                end_checks.get("radio_off") != 1):
            raise ValueError(f"capture {index} target integrity/guard/radio-off gates failed")
        loaded, _identity = _load_capture(
            receipt_path, allow_source_off_control=(condition == "source_off"))
        estimate = estimate_phase_slope(loaded["iq"])
        if (estimate["sample_count"] != EXPECTED_SAMPLES or
                receipt.get("source_pll_offset_units_requested") != 0):
            raise ValueError(f"capture {index} sample-domain inputs differ from the frozen method")
        if condition == "source_off":
            if (receipt.get("source_off_control") is not True or
                    receipt.get("source_rf_stimulus_commanded_by_capture_host") is not False or
                    receipt.get("source_control")):
                raise ValueError(f"capture {index} source-off sidecar contains stimulus metadata")
        else:
            control = receipt.get("source_control") or {}
            gate = control.get("capture_gate_check") or {}
            start = control.get("start") or {}
            finish = control.get("finish") or {}
            start_ack = str(start.get("start_ack", ""))
            stop_ack = str(finish.get("stop_ack", ""))
            if (receipt.get("source_off_control") is not False or
                    receipt.get("source_rf_stimulus_commanded_by_capture_host") is not True or
                    gate.get("tx_active_readback") is not True or
                    gate.get("tone_gate_register_readback") is not True or
                    gate.get("pulse_duration_ms") != 30 or
                    gate.get("remaining_us_lower_bound_at_host_reply", 0) < 2500 or
                    "sdk_timer_gate_deadline_ms=100" not in start_ack or
                    finish.get("shutdown_checks_passed") is not True or
                    finish.get("pll_offset_center_restore_verified") is not True or
                    "previous_active=1" not in stop_ack or "previous_gate_active=1" not in stop_ack):
                raise ValueError(f"capture {index} bounded source-start/stop checks failed")
            source_timing = validate_source_capture_timing(receipt)
            if entry.get("source_capture_timing") != source_timing:
                raise ValueError(f"capture {index} run-order source gate timing differs from its sidecar")
            source_gate_timing_checks += 1
            source_on_safety_checks += 1
            active_receipts.append(receipt_path)
            active_offsets.append(rx_offset)
        if condition == "source_off":
            source_timing = None

        source_status_hashes: dict[str, str] = {}
        for status_key in ("source_status_preflight", "source_status_postflight"):
            status_path = _resolve(entry.get(status_key, ""), repo_root)
            expected_hash = entry.get(status_key + "_sha256")
            if not status_path.is_file() or _sha256_file(status_path) != expected_hash:
                raise ValueError(f"capture {index} source status receipt is missing or changed")
            status = json.loads(status_path.read_text(encoding="utf-8"))
            _validate_source(status)
            source_status_hashes[status_key] = expected_hash
            control_status_checks += 1

        row = {
            "sequence_index": index, "block": planned["block"],
            "pair_id": planned["pair_id"], "condition": condition,
            "receiver_pll_offset_units_requested": rx_offset,
            "relative_tx_to_rx_pll_offset_units_requested": -rx_offset,
            "payload_file": _portable(payload_path, repo_root),
            "payload_sha256": entry["payload_sha256"],
            "capture_receipt_file": _portable(receipt_path, repo_root),
            "capture_receipt_sha256": entry["capture_receipt_sha256"],
            "sample_count": estimate["sample_count"],
            "phase_slope_cycles_per_sample": estimate["phase_slope_cycles_per_sample"],
            "lag1_coherence": estimate["lag1_coherence"],
            "centered_rms_relative": estimate["centered_rms_relative"],
            "source_status_receipt_sha256": source_status_hashes,
            "source_capture_timing": source_timing,
        }
        per_capture.append(row)
        pairs.setdefault(planned["pair_id"], {})[condition] = row

    if control_status_checks != 48 or source_on_safety_checks != 12 or source_gate_timing_checks != 12:
        raise ValueError("run does not have 24 source-status pairs and 12 bounded source events")
    if len(pairs) != 12 or any(set(pair) != {"source_on", "source_off"} for pair in pairs.values()):
        raise ValueError("run does not contain exactly 12 complete active/off capture pairs")

    pair_results, source_association = summarize_source_pairs(pairs)
    association_gate = source_association["result"]

    active_analysis = analyze_fixed_tx_receiver_lo_scan(
        active_receipts, 40_000_000.0,
        expected_source_offset_units=0,
        expected_receiver_offsets_units=EXPECTED_RX_OFFSETS,
        receiver_offset_sequence=active_offsets,
        minimum_repeats=4,
    )
    off_by_offset: dict[str, dict[str, Any]] = {}
    for offset in EXPECTED_RX_OFFSETS:
        active_rows = [row for row in per_capture
                       if row["condition"] == "source_on" and
                       row["receiver_pll_offset_units_requested"] == offset]
        off_rows = [row for row in per_capture
                    if row["condition"] == "source_off" and
                    row["receiver_pll_offset_units_requested"] == offset]
        off_by_offset[str(offset)] = {
            "relative_tx_to_rx_pll_offset_units_requested": -offset,
            "source_on_capture_count": len(active_rows),
            "source_off_capture_count": len(off_rows),
            "source_on_median_phase_slope_cycles_per_sample": float(statistics.median(
                row["phase_slope_cycles_per_sample"] for row in active_rows)),
            "source_on_minimum_lag1_coherence": min(row["lag1_coherence"] for row in active_rows),
            "source_off_median_lag1_coherence": float(statistics.median(
                row["lag1_coherence"] for row in off_rows)),
            "source_off_phase_valid_count": sum(row["lag1_coherence"] >= MIN_COHERENCE
                                                 for row in off_rows),
        }

    return {
        "schema": "sdr8266-fixedtx-rxlo-source-control-analysis/1",
        "claim_class": "PHYSICAL-DERIVED",
        "result": "INCONCLUSIVE",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "experiment_screen_disposition": active_analysis["hypothesis_result"],
        "gates": {
            "acquisition_integrity": "PASS",
            "bounded_tx_gate_start_stop_and_shutdown": "PASS" if source_on_safety_checks == 12 else "FAIL",
            "source_gate_admission_timing_margin": "PASS" if source_gate_timing_checks == 12 else "FAIL",
            "source_off_control_markers_and_status": "PASS" if control_status_checks == 48 else "FAIL",
            "paired_source_association_coherence": association_gate,
            "near_dc_spread_screen": active_analysis["hypothesis_result"],
            "calibrated_rf_interpretation": "NOT-RUN",
        },
        "method": {
            "capture_count": len(per_capture), "source_on_pulses": source_on_safety_checks,
            "source_off_controls": len(per_capture) - source_on_safety_checks,
            "receiver_pll_offsets_units_requested": list(EXPECTED_RX_OFFSETS),
            "relative_tx_to_rx_offsets_units_requested": [-6, 6, -12],
            "source_pll_offset_units_requested": 0,
            "sample_count": EXPECTED_SAMPLES,
            "sample_rate_hz_replay_assumption": 40_000_000,
            "sample_rate_is_physical_measurement": False,
            "block_count": 4,
            "screen_not_full_qualification": True,
        },
        "source_association": {
            **source_association,
            "pair_results": pair_results,
            "coherence_is_not_an_rf_power_measurement": True,
            "internal_rf_acquisition_trigger_overlap_observed": False,
        },
        "near_dc_active_only_analysis": active_analysis,
        "groups_by_rx_offset_units": off_by_offset,
        "captures": per_capture,
        "inputs": {
            "run_order_file": _portable(run_order_path, repo_root),
            "run_order_sha256": _sha256_file(run_order_path),
            "run_summary_file": _portable(run_summary_path, repo_root),
            "run_summary_sha256": _sha256_file(run_summary_path),
            "preregistration_file": _portable(preregistration_path, repo_root),
            "preregistration_sha256": _sha256_file(preregistration_path),
            "final_safe_off_receipt": _portable(postflight_path, repo_root),
            "final_safe_off_receipt_sha256": _sha256_file(postflight_path),
        },
        "limits": [
            "Four blocks form a bounded screen, not a 12-block qualification.",
            "Source-off estimates below lag-one coherence 0.8 are not valid for phase subtraction.",
            "The source gate readback and host CAP20-write timing do not provide a shared RF/sample clock or prove exact internal acquisition-trigger overlap.",
            "Requested PLL offsets and the replay sample rate are uncalibrated.",
            "No absolute RF output, frequency, spectrum, sensitivity, bandwidth or compliance measurement was made.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-order", type=Path, required=True)
    parser.add_argument("--run-summary", type=Path, required=True)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True,
                        help="new analysis JSON file; existing files are never overwritten")
    args = parser.parse_args()
    output = args.output if args.output.is_absolute() else ROOT / args.output
    output = output.resolve()
    if output.exists():
        parser.error(f"refusing to overwrite analysis: {output}")
    try:
        report = analyze_run(args.run_order, args.run_summary,
                             args.preregistration)
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                      encoding="utf-8", newline="\n")
    print(json.dumps({"result": report["result"],
                      "experiment_screen_disposition": report["experiment_screen_disposition"],
                      "output": output.as_posix()}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
