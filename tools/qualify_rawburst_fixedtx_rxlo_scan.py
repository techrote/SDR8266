#!/usr/bin/env python3
"""Analyze a preregistered fixed-TX / interleaved RX-LO CAP20 scan."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst_offset import analyze_fixed_tx_receiver_lo_scan


def _resolve(path_value: str) -> Path:
    path = Path(path_value)
    return path if path.is_absolute() else ROOT / path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-receipt", type=Path, required=True,
                        help="ordered physical scan-run.json receipt")
    parser.add_argument("--output", type=Path, required=True,
                        help="new JSON analysis receipt; existing files are not overwritten")
    args = parser.parse_args()
    run_path = _resolve(str(args.run_receipt)).resolve()
    output_path = _resolve(str(args.output)).resolve()
    if output_path.exists():
        parser.error(f"refusing to overwrite receipt: {output_path}")
    try:
        run: dict[str, Any] = json.loads(run_path.read_text(encoding="utf-8"))
        if run.get("claim_class") != "PHYSICAL":
            raise ValueError("run receipt claim class is not PHYSICAL")
        plan_value = run.get("preregistration_file")
        if not isinstance(plan_value, str):
            raise ValueError("run receipt does not identify its preregistration")
        plan_path = _resolve(plan_value)
        plan: dict[str, Any] = json.loads(plan_path.read_text(encoding="utf-8"))
        if plan.get("claim_class") != "PREREGISTRATION" or plan.get("result") != "RECORDED_BEFORE_SCAN":
            raise ValueError("identified plan is not a preregistration recorded before capture")
        captures = run.get("captures")
        if not isinstance(captures, list) or not captures:
            raise ValueError("run receipt has no ordered capture list")
        if any(row.get("capture_result") != "PASS" for row in captures):
            raise ValueError("all scheduled CAP20 captures must pass before response analysis")
        receipt_paths = [
            _resolve(str(row["capture_receipt_file"])) for row in captures
        ]
        rx_sequence = [int(row["receiver_pll_offset_units_requested"]) for row in captures]
        expected_sequence = run.get("receiver_pll_offset_units_sequence")
        if rx_sequence != expected_sequence:
            raise ValueError("ordered RX offsets disagree with the run summary")
        if (run.get("source_pll_offset_units_requested") !=
                plan.get("source_pll_offset_units_requested") or
                rx_sequence != plan.get("receiver_pll_offset_units_sequence") or
                run.get("receiver_offset_settings_units") != plan.get("receiver_offset_settings_units") or
                run.get("sample_count") != plan.get("sample_count") or
                run.get("sample_rate_hz_user_supplied") != plan.get("sample_rate_hz_user_supplied")):
            raise ValueError("run settings do not match the preregistered plan")
        analysis = analyze_fixed_tx_receiver_lo_scan(
            receipt_paths,
            float(run["sample_rate_hz_user_supplied"]),
            expected_source_offset_units=int(run["source_pll_offset_units_requested"]),
            expected_receiver_offsets_units=run["receiver_offset_settings_units"],
            receiver_offset_sequence=rx_sequence,
            minimum_repeats=int(run["minimum_repeats_per_receiver_setting"]),
        )
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    analysis["created_utc"] = datetime.now(timezone.utc).isoformat()
    try:
        analysis["run_receipt_file"] = run_path.relative_to(ROOT).as_posix()
        analysis["preregistration_file"] = plan_path.relative_to(ROOT).as_posix()
    except ValueError:
        analysis["run_receipt_file"] = run_path.as_posix()
        analysis["preregistration_file"] = plan_path.as_posix()
    try:
        analysis["receipt_file"] = output_path.relative_to(ROOT).as_posix()
    except ValueError:
        analysis["receipt_file"] = output_path.as_posix()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(analysis, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    print(json.dumps(analysis, indent=2, sort_keys=True))
    return 0 if analysis["hypothesis_result"] in {
        "SUPPORTED", "NOT_OBSERVED_IN_THIS_TEST"
    } else 2


if __name__ == "__main__":
    raise SystemExit(main())
