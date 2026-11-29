#!/usr/bin/env python3
"""Hash-check and analyze the preregistered fixed-OOK CAP20 gate pairs."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst_offset import _load_capture
from tools.run_rawburst_ook_correlation import (
    BLOCK_COUNT, CONDITION_BY_ID, CONDITIONS, EXPERIMENT, SAMPLE_COUNT,
    SAMPLE_RATE_ASSUMPTION_HZ, validate_preregistration,
)


def _resolve(path_value: str) -> Path:
    path = Path(path_value)
    return path if path.is_absolute() else ROOT / path


def _portable(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def _metric(iq: Any) -> dict[str, float]:
    values = iq.astype("complex128", copy=False)
    mean = values.mean()
    centered = values - mean
    return {
        "centered_rms_relative": float((abs(centered) ** 2).mean() ** 0.5),
        "raw_rms_squared_relative": float((abs(values) ** 2).mean()),
        "raw_rms_relative": float((abs(values) ** 2).mean() ** 0.5),
        "dc_magnitude_relative": float(abs(mean)),
    }


def _validate_capture(row: dict[str, Any], plan_row: dict[str, Any],
                      receipt_path: Path) -> tuple[dict[str, Any], dict[str, float]]:
    loaded, _identity = _load_capture(receipt_path)
    receipt = loaded["receipt"]
    if receipt.get("sample_count") != SAMPLE_COUNT:
        raise ValueError(f"capture sample count is not {SAMPLE_COUNT}: {receipt_path.name}")
    if (receipt.get("receiver_pll_offset_hardware_readback") is not False or
            receipt.get("radio_state_after_capture") != "off"):
        raise ValueError(f"receiver status is incomplete: {receipt_path.name}")
    condition = CONDITION_BY_ID[str(plan_row["condition_id"])]
    tx = int(condition["tx"])
    rx = int(condition["rx"])
    symbol = int(plan_row["source_symbol_index"])
    gate_expected = int(plan_row["source_gate_expected"])
    if (loaded["offset"] != tx or loaded["receiver_offset"] != rx or
            row.get("source_pll_offset_units_requested") != tx or
            row.get("receiver_pll_offset_units_requested") != rx):
        raise ValueError(f"TX/RX requested settings differ from preregistration: {receipt_path.name}")

    source = receipt.get("source_control") or {}
    start = source.get("start") or {}
    initial = start.get("initial_firmware") or {}
    start_ack = str(start.get("start_ack", ""))
    gate = source.get("capture_gate_check") or {}
    timing = source.get("capture_timing") or {}
    finish = source.get("finish") or {}
    stop_ack = str(finish.get("stop_ack", ""))
    final = finish.get("final_firmware") or {}
    if (initial.get("version") != "0.1.19" or
            start.get("target_symbol_index") != symbol or
            start.get("target_symbol_gate_expected") != gate_expected or
            start.get("source_pll_offset_units_requested") != tx or
            "mode=fixed-ook-frame frame_profile_id=0" not in start_ack or
            "frame_hex=55d301a5f5" not in start_ack):
        raise ValueError(f"fixed OOK source start receipt does not match plan: {receipt_path.name}")
    if (gate.get("tx_active_readback") is not True or
            gate.get("tone_gate_register_readback") is not True or
            gate.get("pattern_mode") != "fixed-ook-frame" or
            gate.get("pattern_symbol_index") != symbol or
            gate.get("pattern_gate_expected") != gate_expected or
            gate.get("ask_code_readback") != 63 or
            gate.get("remaining_us_lower_bound_at_host_reply", 0) < 2500):
        raise ValueError(f"live source gate/symbol readback failed: {receipt_path.name}")
    stop_fields = dict(token.split("=", 1) for token in stop_ack.split() if "=" in token)
    try:
        bits_started = int(stop_fields.get("frame_bits_started", "0"))
    except ValueError:
        bits_started = 0
    if (timing.get("source_finish_after_data_header") is not True or
            not isinstance(timing.get("data_header_to_source_stop_complete_ms"), (int, float)) or
            timing["data_header_to_source_stop_complete_ms"] < 0 or
            stop_fields.get("reason") != "operator-stop" or
            stop_fields.get("tx_mode") != "fixed-ook-frame" or
            stop_fields.get("previous_active") != "1" or
            bits_started < symbol + 1 or
            finish.get("shutdown_checks_passed") is not True or
            finish.get("pll_offset_center_restore_verified") is not True or
            final.get("radio") != "off" or final.get("tx_pll_offset_units") != 0):
        raise ValueError(f"source stop, safe shutdown, or center restore failed: {receipt_path.name}")
    if row.get("payload_sha256") != receipt.get("payload_sha256"):
        raise ValueError(f"run/payload SHA-256 mismatch: {receipt_path.name}")
    metrics = _metric(loaded["iq"])
    return {
        "capture_index": row["capture_index"],
        "block_index": row["block_index"],
        "pair_id": row["pair_id"],
        "condition_id": row["condition_id"],
        "source_symbol_index": symbol,
        "source_gate_expected": gate_expected,
        "receipt_file": _portable(receipt_path),
        "payload_file": _portable(loaded["payload_path"]),
        "payload_sha256": receipt["payload_sha256"],
        "data_header_to_source_stop_complete_ms": float(
            timing["data_header_to_source_stop_complete_ms"]),
        "data_header_to_source_stop_ack_received_ms": timing.get(
            "data_header_to_source_stop_ack_received_ms"),
        "data_header_to_source_finish_callback_complete_ms": timing.get(
            "data_header_to_source_finish_callback_complete_ms",
            timing.get("data_header_to_source_stop_complete_ms")),
        "gate_margin_lower_bound_us": gate["remaining_us_lower_bound_at_host_reply"],
        **metrics,
    }, metrics


def qualify(run_path: Path, output_path: Path) -> dict[str, Any]:
    run_path = Path(run_path).resolve()
    output_path = Path(output_path).resolve()
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite analysis receipt: {output_path}")
    run = json.loads(run_path.read_text(encoding="utf-8"))
    if (run.get("claim_class") != "PHYSICAL" or run.get("experiment") != EXPERIMENT or
            run.get("result") != "CAPTURES_COMPLETE_PENDING_ANALYSIS"):
        raise ValueError("run receipt is incomplete or identifies a different experiment")
    prereg_value = run.get("preregistration_file")
    if not isinstance(prereg_value, str):
        raise ValueError("run receipt has no preregistration reference")
    plan_path = _resolve(prereg_value).resolve()
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    validate_preregistration(plan)
    sequence = plan["sequence"]
    rows = run.get("sequence")
    if not isinstance(rows, list) or len(rows) != len(sequence) or len(rows) != 96:
        raise ValueError("run does not contain the preregistered 96 ordered captures")
    fields = ("capture_index", "block_index", "position_in_block", "pair_id",
              "condition_id", "source_symbol_index", "source_gate_expected")
    if [{key: row.get(key) for key in fields} for row in rows] != [
            {key: row.get(key) for key in fields} for row in sequence]:
        raise ValueError("run capture ordering differs from preregistered sequence")
    if (run.get("sample_count") != SAMPLE_COUNT or
            run.get("sample_rate_hz_user_supplied") != SAMPLE_RATE_ASSUMPTION_HZ or
            run.get("sample_rate_is_physical_measurement") is not False or
            run.get("capture_count") != 96):
        raise ValueError("run sample configuration or count differs from preregistration")
    if any(row.get("capture_result") != "PASS" for row in rows):
        raise ValueError("all captures must pass before paired analysis")

    captures: list[dict[str, Any]] = []
    pairs: dict[str, dict[str, dict[str, Any]]] = {}
    for row, plan_row in zip(rows, sequence):
        receipt_name = row.get("capture_receipt_file")
        if not isinstance(receipt_name, str):
            raise ValueError("run row has no capture sidecar path")
        receipt_path = _resolve(receipt_name).resolve()
        capture, metrics = _validate_capture(row, plan_row, receipt_path)
        captures.append(capture)
        pair = pairs.setdefault(str(row["pair_id"]), {})
        symbol = str(capture["source_symbol_index"])
        if symbol in pair:
            raise ValueError(f"duplicate OOK symbol in pair {row['pair_id']}")
        pair[symbol] = {"capture": capture, "metrics": metrics}

    by_condition: dict[str, list[dict[str, Any]]] = {key: [] for key in CONDITION_BY_ID}
    for pair_id, states in pairs.items():
        if set(states) != {"0", "1"}:
            raise ValueError(f"paired source states are incomplete for {pair_id}")
        off = states["0"]["metrics"]
        on = states["1"]["metrics"]
        pair_row = {
            "pair_id": pair_id,
            "block_index": states["0"]["capture"]["block_index"],
            "condition_id": states["0"]["capture"]["condition_id"],
            "gate_off_capture_index": states["0"]["capture"]["capture_index"],
            "gate_on_capture_index": states["1"]["capture"]["capture_index"],
            "gate_on_minus_off_centered_rms_relative": (
                on["centered_rms_relative"] - off["centered_rms_relative"]),
            "gate_on_minus_off_raw_rms_squared_relative": (
                on["raw_rms_squared_relative"] - off["raw_rms_squared_relative"]),
            "gate_on_minus_off_dc_magnitude_relative": (
                on["dc_magnitude_relative"] - off["dc_magnitude_relative"]),
        }
        by_condition[pair_row["condition_id"]].append(pair_row)

    groups: dict[str, dict[str, Any]] = {}
    for condition_id, pair_rows in by_condition.items():
        if len(pair_rows) != BLOCK_COUNT:
            raise ValueError(f"condition {condition_id} does not have {BLOCK_COUNT} pairs")
        deltas = [row["gate_on_minus_off_centered_rms_relative"] for row in pair_rows]
        positive = sum(delta > 0 for delta in deltas)
        median_delta = float(median(deltas))
        groups[condition_id] = {
            "role": CONDITION_BY_ID[condition_id]["role"],
            "pair_count": len(pair_rows),
            "positive_centered_rms_delta_pairs": positive,
            "positive_fraction": positive / len(pair_rows),
            "median_gate_on_minus_off_centered_rms_relative": median_delta,
            "mean_gate_on_minus_off_centered_rms_relative": float(sum(deltas) / len(deltas)),
            "median_gate_on_minus_off_raw_rms_squared_relative": float(median(
                row["gate_on_minus_off_raw_rms_squared_relative"] for row in pair_rows)),
            "median_gate_on_minus_off_dc_magnitude_relative": float(median(
                row["gate_on_minus_off_dc_magnitude_relative"] for row in pair_rows)),
            "pairs": pair_rows,
            "source_correlated_response": (
                "PASS" if positive >= 10 and median_delta > 0 else "NOT_OBSERVED_BY_PRIMARY_METRIC"
            ),
        }

    plus_ids = ("plus6_tx6_rx0", "plus6_tx12_rx6")
    control_ids = ("minus6_tx6_rx12", "far18_tx6_rxminus12")
    plus_support = all(groups[key]["source_correlated_response"] == "PASS" for key in plus_ids)
    controls_quiet = all(
        groups[key]["positive_centered_rms_delta_pairs"] <= 7 and
        groups[key]["median_gate_on_minus_off_centered_rms_relative"] <= 0
        for key in control_ids
    )
    if plus_support and controls_quiet:
        specificity = "PASS_SOURCE_CORRELATED_PLUS6_PATTERN_SPECIFICITY_IN_CODE_DOMAIN"
    elif not plus_support:
        specificity = "NOT_OBSERVED_AT_BOTH_PLUS6_SETTINGS"
    else:
        specificity = "INCONCLUSIVE_CONTROLS_ALSO_RESPOND"

    report = {
        "mission": "SDR8266-RX-001",
        "experiment": EXPERIMENT,
        "claim_class": "DERIVED-DESCRIPTIVE",
        "input_claim_class": "PHYSICAL",
        "result": "PASS" if plus_support else "INCONCLUSIVE",
        "capture_integrity_result": "PASS",
        "source_correlated_plus6_response": "PASS" if plus_support else "NOT_ESTABLISHED",
        "relative_setting_specificity": specificity,
        "source_pattern_interpretation": (
            "Paired centered-RMS gate-on/off association in signed-10-bit code space only; "
            "not calibrated RF amplitude or a general receiver sensitivity result."
        ),
        "conditions": groups,
        "captures": captures,
        "capture_count": len(captures),
        "pair_count": len(pairs),
        "thresholds": plan["decision_rules"],
        "sample_rate_hz_user_supplied": SAMPLE_RATE_ASSUMPTION_HZ,
        "sample_rate_is_physical_measurement": False,
        "scope": plan["scope"],
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "run_receipt_file": _portable(run_path),
        "preregistration_file": _portable(plan_path),
        "receipt_file": _portable(output_path),
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-receipt", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = qualify(_resolve(str(args.run_receipt)), _resolve(str(args.output)))
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
