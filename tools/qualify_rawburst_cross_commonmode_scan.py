#!/usr/bin/env python3
"""Hash-check and analyze a preregistered cross-common-mode CAP20 scan."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst_offset import analyze_cross_common_mode_plus6_scan
from tools.run_rawburst_cross_commonmode_scan import validate_preregistration


def _resolve(path_value: str) -> Path:
    path = Path(path_value)
    return path if path.is_absolute() else ROOT / path


def _portable(path: Path) -> str:
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def qualify(run_path: Path, output_path: Path) -> dict[str, Any]:
    run_path = Path(run_path).resolve()
    output_path = Path(output_path).resolve()
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite analysis receipt: {output_path}")
    run: dict[str, Any] = json.loads(run_path.read_text(encoding="utf-8"))
    if run.get("claim_class") != "PHYSICAL" or run.get("experiment") != "RAWBURST-CROSS-COMMONMODE-PLUS6-001":
        raise ValueError("run receipt does not identify the physical cross-common-mode experiment")
    plan_value = run.get("preregistration_file")
    if not isinstance(plan_value, str):
        raise ValueError("run receipt has no preregistration path")
    plan_path = _resolve(plan_value).resolve()
    plan: dict[str, Any] = json.loads(plan_path.read_text(encoding="utf-8"))
    validate_preregistration(plan)
    if run.get("result") != "CAPTURES_COMPLETE_PENDING_ANALYSIS":
        raise ValueError("physical run is incomplete; retain it without complete-scan classification")
    rows = run.get("sequence")
    expected_sequence = plan.get("sequence")
    if not isinstance(rows, list) or len(rows) != len(expected_sequence):
        raise ValueError("ordered run sequence does not match preregistered schedule")
    schedule_fields = ("capture_index", "block_index", "position_in_block", "condition_id")
    actual_schedule = [
        {key: row.get(key) for key in schedule_fields}
        for row in rows if isinstance(row, dict)
    ]
    if actual_schedule != expected_sequence:
        raise ValueError("ordered run sequence does not match preregistered schedule")
    if run.get("condition_definitions") != plan.get("conditions"):
        raise ValueError("run condition definitions differ from preregistration")
    if run.get("capture_count") != len(rows) or len(rows) != 60:
        raise ValueError("run capture count is not the preregistered 60")
    if any(row.get("capture_result") != "PASS" for row in rows):
        raise ValueError("all registered captures must pass before complete-scan analysis")
    if run.get("condition_counts") != {condition["condition_id"]: 12 for condition in plan["conditions"]}:
        raise ValueError("run receipt does not have 12 captures for each condition")
    if (run.get("sample_count") != plan.get("sample_count") or
            run.get("sample_rate_hz_user_supplied") != plan.get("sample_rate_hz_user_supplied") or
            run.get("sample_rate_is_physical_measurement") is not False):
        raise ValueError("run sample configuration differs from preregistration")

    receipts = [_resolve(str(row["capture_receipt_file"])) for row in rows]
    analysis_plan = plan["analysis"]
    report = analyze_cross_common_mode_plus6_scan(
        receipts,
        float(run["sample_rate_hz_user_supplied"]),
        conditions=plan["conditions"],
        sequence=plan["sequence"],
        minimum_repeats=int(analysis_plan["minimum_repeats_per_condition"]),
        minimum_lag1_coherence=float(
            analysis_plan["minimum_lag_one_coherence_for_diagnostic_eligibility"]
        ),
        support_mad_ratio=float(
            analysis_plan["positive_to_matched_far_mad_ratio_for_support"]
        ),
        support_block_fraction=float(
            analysis_plan["positive_deviation_exceeds_matched_far_fraction_for_support"]
        ),
        not_observed_mad_ratio=float(
            analysis_plan["near_to_matched_far_mad_ratio_for_not_observed"]
        ),
        not_observed_max_sign_reversals=int(
            analysis_plan["not_observed_max_sign_reversals"]
        ),
        not_observed_max_block_fraction=float(
            analysis_plan["not_observed_max_block_deviation_fraction"]
        ),
        control_minimum_sign_fraction=float(
            analysis_plan["control_minimum_dominant_sign_fraction"]
        ),
    )
    report["created_utc"] = datetime.now(timezone.utc).isoformat()
    report["run_receipt_file"] = _portable(run_path)
    report["preregistration_file"] = _portable(plan_path)
    report["receipt_file"] = _portable(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-receipt", type=Path, required=True,
                        help="ordered physical scan-run.json receipt")
    parser.add_argument("--output", type=Path, required=True,
                        help="new JSON analysis path; existing files are never overwritten")
    args = parser.parse_args()
    try:
        report = qualify(_resolve(str(args.run_receipt)), _resolve(str(args.output)))
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2, sort_keys=True))
    # A scientifically valid INCONCLUSIVE result is still a successful analysis run.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
