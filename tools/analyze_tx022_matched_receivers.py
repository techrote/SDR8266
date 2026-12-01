#!/usr/bin/env python3
"""Analyze the A/C fixed-q screen with separate receiver dispositions."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

import analyze_tx021_source_attribution as tx021_analyzer  # noqa: E402
from preregister_tx022_matched_receivers import (  # noqa: E402
    RESTORE_SCHEMA,
    RUN_SCHEMA,
    validate_plan,
)
from sdr8266.tx021analysis import CONDITIONS, Q_THRESHOLD, analyze_rows  # noqa: E402
from preregister_tx021_source_attribution import _read_json, _sha256  # noqa: E402


def _validate_restoration_receipt(run: dict[str, Any], plan: dict[str, Any],
                                  plan_sha256: str) -> dict[str, Any]:
    expected_path = plan["outputs"]["restoration"]
    relative = run.get("restoration_receipt_file")
    if (relative != expected_path or run.get("restoration_file") != expected_path or
            run.get("restoration_receipt_written") is not True or
            not isinstance(run.get("restoration_receipt_sha256"), str)):
        return {"result": "FAIL", "reason": "run-order has no durable restoration receipt binding"}
    path = (ROOT / relative).resolve()
    try:
        path.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ValueError("restoration receipt path escapes the repository") from exc
    if not path.is_file() or _sha256(path) != run["restoration_receipt_sha256"]:
        raise ValueError("restoration receipt is missing or its run-order hash differs")
    receipt = _read_json(path)
    if (receipt.get("schema") != RESTORE_SCHEMA or
            receipt.get("preregistration_sha256") != plan_sha256):
        raise ValueError("restoration receipt schema or plan hash differs")
    attempted = run.get("installation_attempted_aliases")
    restore_aliases = plan["restoration"]["restore_aliases"]
    allowed_targets = plan["restoration"]["install_target_aliases"]
    if (not isinstance(attempted, list) or len(attempted) != len(set(attempted)) or
            any(alias not in allowed_targets for alias in attempted)):
        raise ValueError("run-order target-install attempt list is malformed")
    due = [alias for alias in restore_aliases if alias in attempted]
    if (receipt.get("target_install_attempts") != attempted or
            receipt.get("restore_due_aliases") != due or
            run.get("restoration_result") != receipt.get("result") or
            run.get("all_devices_radio_off_verified") !=
            (receipt.get("all_devices_radio_off_verified") is True)):
        raise ValueError("restoration receipt differs from the run-order cleanup summary")
    if receipt.get("result") == "NOT-RUN":
        if attempted or due:
            raise ValueError("NOT-RUN restoration follows a target-install attempt")
        return {"result": "NOT-RUN", "receipt_sha256": _sha256(path)}
    if receipt.get("result") == "PASS":
        frozen_ids = plan["device_scope"]["usb_identity_sha256_by_alias"]
        statuses = receipt.get("final_status")
        if (not isinstance(statuses, dict) or set(statuses) != set("ABC") or
                any(not isinstance(statuses[alias], dict) or
                    statuses[alias].get("result") != "PASS" or
                    statuses[alias].get("radio_off_verified") is not True or
                    statuses[alias].get("usb_identity_sha256") != frozen_ids[alias]
                    for alias in "ABC") or
                receipt.get("all_devices_radio_off_verified") is not True):
            raise ValueError("PASS restoration lacks identity-bound final A/B/C radio-off status")
        restored = receipt.get("restored_profiles")
        if not isinstance(restored, dict) or set(restored) != set(due):
            raise ValueError("restoration receipt does not contain exactly the attempted targets")
        for alias in due:
            profile = restored[alias]
            artifact = plan["artifacts"][f"restore_{alias}"]
            flash = profile.get("flash_readback", {}) if isinstance(profile, dict) else {}
            if (not isinstance(profile, dict) or profile.get("result") != "PASS" or
                    profile.get("radio_off_verified") is not True or
                    flash.get("readback_sha256") != artifact["image_sha256"] or
                    flash.get("readback_bytes") != artifact["bytes"]):
                raise ValueError(f"Board {alias} restoration lacks exact pinned image readback")
    elif receipt.get("result") != "FAIL":
        raise ValueError("restoration receipt has an unsupported disposition")
    return {"result": receipt["result"], "receipt_sha256": _sha256(path)}


def _validate_execution_claim(run: dict[str, Any], plan: dict[str, Any],
                              plan_sha256: str) -> dict[str, Any]:
    expected = (ROOT / plan["outputs"]["root"] / ".execution-claim.json").resolve()
    relative = expected.relative_to(ROOT.resolve()).as_posix()
    if (run.get("execution_claim_file") != relative or
            not isinstance(run.get("execution_claim_sha256"), str)):
        raise ValueError("run-order does not bind the frozen campaign's exclusive claim")
    try:
        expected.relative_to((ROOT / plan["outputs"]["root"]).resolve())
    except ValueError as exc:
        raise ValueError("execution claim escapes its frozen campaign root") from exc
    if not expected.is_file() or _sha256(expected) != run["execution_claim_sha256"]:
        raise ValueError("persistent execution claim is missing or differs from run-order")
    claim = _read_json(expected)
    if (claim.get("schema") != "sdr8266-physical-campaign-exclusive-claim/1" or
            claim.get("mission") != plan["mission"] or
            claim.get("preregistration_file") != plan["outputs"]["preregistration"] or
            claim.get("preregistration_sha256") != plan_sha256):
        raise ValueError("execution claim is not bound to this exact frozen plan")
    return {"result": "PASS", "claim_sha256": _sha256(expected)}


def _receiver_disposition(report: dict[str, Any], *, alias: str,
                          expected_rows: int = 12) -> dict[str, Any]:
    """Recompute the 12-row TX022 completion gate around the shared row analyzer."""
    invalid = report["integrity_invalid_rows"]
    integrity_not_run = report["integrity_not_run_rows"]
    source_failed = report["source_state_failed_rows"]
    source_not_run = report["source_state_not_run_rows"]
    integrity_count = report["integrity_valid_row_count"]
    analysis_count = report["analysis_eligible_row_count"]
    source_pass_count = expected_rows - len(source_failed) - len(source_not_run)
    counts = {
        condition: sum(row.get("condition") == condition
                       for row in report["analysis_eligible_metrics"])
        for condition in CONDITIONS
    }
    counterexamples = report["primary_detector"]["counterexamples"]
    integrity_result = (
        "FAIL" if invalid else
        "PASS" if integrity_count == expected_rows and not integrity_not_run else
        "NOT-RUN" if integrity_count == 0 and len(integrity_not_run) == expected_rows else
        "INCONCLUSIVE")
    source_result = (
        "FAIL" if source_failed else
        "PASS" if source_pass_count == expected_rows else
        "NOT-RUN" if source_pass_count == 0 and len(source_not_run) == expected_rows else
        "INCONCLUSIVE")
    complete = (
        integrity_result == "PASS" and source_result == "PASS" and
        analysis_count == expected_rows and
        all(counts[condition] == expected_rows // 3 for condition in CONDITIONS) and
        report["complete_block_count"] == 4)
    result = "FAIL" if counterexamples else "PASS" if complete else "INCONCLUSIVE"
    report.update({
        "schema": "sdr8266-tx022-receiver-analysis/1",
        "receiver_alias": alias,
        "expected_scheduled_rows": expected_rows,
        "acquisition_integrity": integrity_result,
        "source_state_validation": source_result,
        "analysis_eligible_row_count": analysis_count,
        "complete_block_count": report["complete_block_count"],
        "primary_detector": {
            **report["primary_detector"],
            "threshold": Q_THRESHOLD,
            "result": "FAIL" if counterexamples else "PASS" if complete else "INCONCLUSIVE",
            "classification_counts": counts,
            "scheduled_rows_per_condition": expected_rows // 3,
        },
        "result": result,
        "research_disposition": result,
    })
    return report


def _paired_comparison(receivers: dict[str, dict[str, Any]]) -> dict[str, Any]:
    by_receiver: dict[str, dict[tuple[int, str], dict[str, Any]]] = {}
    for alias in "AC":
        by_receiver[alias] = {
            (int(row["block"]), str(row["condition"])): row
            for row in receivers[alias]["analysis_eligible_metrics"]
        }
    rows: list[dict[str, Any]] = []
    mismatches: list[dict[str, Any]] = []
    for block in range(1, 5):
        for condition in CONDITIONS:
            a = by_receiver["A"].get((block, condition))
            c = by_receiver["C"].get((block, condition))
            if a is None or c is None:
                continue
            a_class = "above-threshold" if a["q_rms"] > Q_THRESHOLD else "at-or-below-threshold"
            c_class = "above-threshold" if c["q_rms"] > Q_THRESHOLD else "at-or-below-threshold"
            row = {
                "pair_block": block,
                "condition": condition,
                "q_A": a["q_rms"],
                "q_C": c["q_rms"],
                "q_A_minus_C": a["q_rms"] - c["q_rms"],
                "observed_class_A": a_class,
                "observed_class_C": c_class,
                "classification_agrees": a_class == c_class,
            }
            rows.append(row)
            if a_class != c_class:
                mismatches.append(row)
    result = "FAIL" if mismatches else "PASS" if len(rows) == 12 else "INCONCLUSIVE"
    return {
        "result": result,
        "matched_condition_rows": len(rows),
        "required_matched_condition_rows": 12,
        "classification_mismatches": mismatches,
        "paired_metrics": rows,
        "interpretation": "per-block q differences are descriptive; no receiver pooling or board-specific threshold fit",
    }


def _sample_domain_disposition(receivers: dict[str, dict[str, Any]]) -> str:
    """Aggregate independent receiver gates; the paired view is descriptive only."""
    if any(receivers[alias]["result"] == "FAIL" for alias in "AC"):
        return "FAIL"
    if all(receivers[alias]["result"] == "PASS" for alias in "AC"):
        return "PASS"
    return "INCONCLUSIVE"


def _scheduled_rows(plan: dict[str, Any], run: dict[str, Any], root: Path,
                    plan_sha256: str, alias: str) -> list[dict[str, Any]]:
    captures = run.get("captures", [])
    recorded = {row.get("sequence"): row for row in captures if isinstance(row, dict)}
    sequences = [row.get("sequence") for row in captures if isinstance(row, dict)]
    if len(sequences) != len(set(sequences)):
        raise ValueError("run-order contains duplicate scheduled global sequences")
    allowed = {row["sequence"] for row in plan["schedule"]}
    if any(sequence not in allowed for sequence in sequences):
        raise ValueError("run-order includes a sequence absent from the frozen schedule")
    rows: list[dict[str, Any]] = []
    for scheduled in plan["schedule"]:
        if scheduled["receiver_alias"] != alias:
            continue
        row = dict(scheduled)
        row["payload_path"] = root / scheduled["payload"]
        row["run_record"] = recorded.get(scheduled["sequence"])
        row["preregistration_sha256"] = plan_sha256
        expected_payload = Path(plan["outputs"]["root"]).joinpath(
            scheduled["payload"]).as_posix()
        row["expected_run_payload_path"] = expected_payload
        row["expected_capture_sidecar_path"] = expected_payload + ".capture.json"
        row["expected_failure_path"] = expected_payload + ".failure.json"
        row["capture_sidecar_path"] = ROOT / row["expected_capture_sidecar_path"]
        row["failure_receipt_path"] = ROOT / row["expected_failure_path"]
        rows.append(row)
    return rows


def analyze(run_order_path: Path, *, output_path: Path | None = None) -> dict[str, Any]:
    run_path = Path(run_order_path).resolve()
    run = _read_json(run_path)
    if run.get("schema") != RUN_SCHEMA:
        raise ValueError("unsupported TX022 run-order schema")
    plan_path = (ROOT / run["preregistration_file"]).resolve()
    plan = _read_json(plan_path)
    validate_plan(plan_path, plan)
    plan_sha = _sha256(plan_path)
    tx021_analyzer._validate_current_identity_mapping(run, plan, plan_sha)
    claim_validation = _validate_execution_claim(run, plan, plan_sha)
    restoration_validation = _validate_restoration_receipt(run, plan, plan_sha)
    root = (ROOT / plan["outputs"]["root"]).resolve()
    if run_path != (ROOT / plan["outputs"]["run_order"]).resolve():
        raise ValueError("run-order path differs from the frozen output path")
    try:
        run_path.relative_to(root)
    except ValueError as exc:
        raise ValueError("run-order is outside the TX022 campaign root") from exc

    identities = plan["device_scope"]["usb_identity_sha256_by_alias"]
    receivers: dict[str, dict[str, Any]] = {}
    for alias in "AC":
        rows = _scheduled_rows(plan, run, root, plan_sha, alias)
        report = analyze_rows(
            rows,
            expected_source_identity=identities["B"],
            expected_receiver_identity=identities[alias],
        )
        receivers[alias] = _receiver_disposition(report, alias=alias)
    comparison = _paired_comparison(receivers)
    sample_result = _sample_domain_disposition(receivers)

    report: dict[str, Any] = {
        "schema": "sdr8266-tx022-matched-receivers-analysis/1",
        "mission": plan["mission"],
        "created_from_run_order": run_path.relative_to(ROOT).as_posix(),
        "run_order_sha256": _sha256(run_path),
        "preregistration_file": plan_path.relative_to(ROOT).as_posix(),
        "preregistration_sha256": plan_sha,
        "run_execution_result": run.get("result"),
        "execution_claim_validation": claim_validation,
        "restoration_result": run.get("restoration_result"),
        "restoration_validation": restoration_validation,
        "all_devices_radio_off_verified": run.get("all_devices_radio_off_verified"),
        "acquisition_integrity_by_receiver": {
            alias: receivers[alias]["acquisition_integrity"] for alias in "AC"},
        "source_state_validation_by_receiver": {
            alias: receivers[alias]["source_state_validation"] for alias in "AC"},
        "receiver_dispositions": {alias: receivers[alias]["result"] for alias in "AC"},
        "receivers": receivers,
        "receiver_comparison": comparison,
        "sample_domain_disposition": sample_result,
        "result": tx021_analyzer._aggregate_campaign_result(
            sample_result, run.get("result", "NOT-RUN"),
            restoration_validation.get("result", "FAIL")),
        "calibrated_interpretation": "NOT-CALIBRATED",
        "interpretation_limits": plan["interpretation_limits"],
    }
    report["research_disposition"] = report["result"]
    if output_path is None:
        output_path = ROOT / plan["outputs"]["analysis"]
    output_path = Path(output_path).resolve()
    try:
        output_path.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ValueError("analysis output must remain inside this repository") from exc
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite analysis: {output_path}")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"
    temporary = output_path.with_name(output_path.name + ".tmp")
    temporary.write_text(data, encoding="utf-8", newline="\n")
    temporary.replace(output_path)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-order", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        result = analyze(args.run_order, output_path=args.output)
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "result": result["result"],
        "sample_domain_disposition": result["sample_domain_disposition"],
        "run_execution_result": result["run_execution_result"],
        "restoration_result": result["restoration_result"],
        "acquisition_integrity_by_receiver": result["acquisition_integrity_by_receiver"],
        "source_state_validation_by_receiver": result["source_state_validation_by_receiver"],
        "receiver_dispositions": result["receiver_dispositions"],
        "receiver_comparison": {
            "result": result["receiver_comparison"]["result"],
            "matched_condition_rows": result["receiver_comparison"]["matched_condition_rows"],
            "classification_mismatches": result["receiver_comparison"]["classification_mismatches"],
        },
    }, indent=2, sort_keys=True))
    return 0 if result["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
