#!/usr/bin/env python3
"""Apply the frozen per-bank detector and balanced A/C campaign gates."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import raw32_longcode_bank as method  # noqa: E402
from preregister_raw32_longcode_pilot import (  # noqa: E402
    CONDITIONS,
    PLAN_SCHEMA,
    RECEIVERS,
    IMPLEMENTATION_FILES,
    _read_json,
    _relative,
    _repo_path,
    _sha256,
    _source_sha256,
    expected_schedule,
)

ANALYSIS_SCHEMA = "sdr8266-raw32-longcode-pilot-campaign-analysis/1"
REFERENCE_TOOL = ROOT / "tools" / "verify_raw32_longcode_pilot_reference.py"


def _restoration_pass(restoration: dict[str, Any], plan: dict[str, Any],
                     plan_hash: str, run: dict[str, Any]) -> bool:
    identities = plan.get("usb_identity_sha256_by_alias", {})
    if (restoration.get("schema") != "sdr8266-raw32-longcode-pilot-restoration/1" or
            restoration.get("preregistration_sha256") != plan_hash or
            restoration.get("usb_identity_sha256_by_alias") != identities or
            restoration.get("result") != "PASS" or
            restoration.get("all_restored") is not True or
            restoration.get("all_board_radio_off") is not True or
            run.get("restoration_result") != "PASS" or
            run.get("all_restored") is not True or
            run.get("all_restored_radios_off") is not True):
        return False
    restored = restoration.get("restored", {})
    final = restoration.get("final_safe_off", {})
    artifacts = plan.get("artifacts", {})
    if set(restored) != set("ABC") or set(final) != set("ABC"):
        return False
    for alias in "ABC":
        target = artifacts.get(f"restore_{alias}", {})
        item = restored.get(alias, {})
        flash = item.get("flash", {})
        readback = flash.get("readback", {})
        if (item.get("result") != "PASS" or
                flash.get("image_sha256") != target.get("image_sha256") or
                flash.get("readback_sha256_check") != "PASS" or
                readback.get("readback_sha256") != target.get("image_sha256") or
                readback.get("readback_bytes") != target.get("image_bytes")):
            return False
        final_item = final.get(alias, {})
        status = final_item.get("status", {})
        if final_item.get("result") != "PASS":
            return False
        if alias in "AC":
            expected_version = "0.1.3" if alias == "A" else "0.1.5"
            info = status.get("firmware", {})
            if (status.get("radio_off_verified") is not True or
                    info.get("firmware") != "sdr8266-rawburst" or
                    info.get("version") != expected_version or info.get("radio") != "off"):
                return False
        else:
            info = status.get("firmware", {})
            if (status.get("radio_off_verified") is not True or
                    status.get("shutdown_checks_passed") is not True or
                    info.get("firmware") != "sdr8266-tx-fixed-2412" or
                    info.get("version") != "0.1.18" or info.get("radio") != "off"):
                return False
    return True


def _cell_summary(rows: list[dict[str, Any]], condition: str,
                  threshold: float) -> dict[str, Any]:
    values = [row for row in rows if row["condition"] == condition]
    scores = [row.get("absolute_correlation") for row in values]
    return {
        "condition": condition,
        "count": len(values),
        "scores_absolute_correlation": scores,
        "all_above_or_equal_threshold": (
            len(values) == 4 and all(isinstance(score, (int, float)) and score >= threshold
                                    for score in scores)),
        "all_below_threshold": (
            len(values) == 4 and all(isinstance(score, (int, float)) and score < threshold
                                    for score in scores)),
    }


def analyze(plan_path: Path, run_path: Path, *, output_path: Path | None = None
            ) -> dict[str, Any]:
    """Generate the production analysis core.

    The command-line entry point below always follows this core with a separate
    standard-library reference replay before presenting an accepted result.
    """
    plan_path = _repo_path(plan_path, "long-code pilot preregistration")
    run_path = _repo_path(run_path, "long-code pilot run receipt")
    plan = _read_json(plan_path, "long-code pilot preregistration")
    run = _read_json(run_path, "long-code pilot run receipt")
    if plan.get("schema") != PLAN_SCHEMA or plan.get("result") != "NOT-RUN":
        raise ValueError("campaign analysis requires the frozen long-code pilot plan")
    seed = plan.get("schedule_seed")
    if not isinstance(seed, str) or len(seed) != 16:
        raise ValueError("frozen schedule seed is missing")
    schedule = expected_schedule(int(seed, 16))
    if plan.get("schedule") != schedule:
        raise ValueError("plan schedule differs from its frozen randomization seed")
    implementation = plan.get("implementation_file_sha256_normalized_lf")
    if (not isinstance(implementation, dict) or
            set(implementation) != set(IMPLEMENTATION_FILES)):
        raise ValueError("frozen implementation source closure differs from the analyzer")
    for relative, expected_hash in implementation.items():
        source = _repo_path(relative, "frozen implementation source")
        if not source.is_file() or _source_sha256(source) != expected_hash:
            raise ValueError(f"implementation source changed after preregistration: {relative}")
    plan_hash = _sha256(plan_path)
    if (run.get("schema") != "sdr8266-raw32-longcode-pilot-run/1" or
            run.get("preregistration_sha256") != plan_hash or
            run.get("schedule") != schedule):
        raise ValueError("run receipt does not bind the exact plan and schedule")
    threshold = float(plan.get("analysis", {}).get("threshold", -1))
    if threshold != method.CORRELATION_THRESHOLD:
        raise ValueError("frozen |r| threshold differs from the fixed bank scorer")

    run_dir = run_path.parent
    recovery_ref = run.get("restoration_recovery_receipt")
    if isinstance(recovery_ref, str) and recovery_ref:
        restoration_path = _repo_path(recovery_ref, "campaign recovery receipt")
    else:
        restoration_path = _repo_path(run_dir / str(run.get("restoration_receipt", "")),
                                      "campaign restoration receipt")
    restoration: dict[str, Any] = {}
    restoration_valid = False
    try:
        restoration = _read_json(restoration_path, "campaign restoration receipt")
        restoration_valid = _restoration_pass(restoration, plan, plan_hash, run)
    except (OSError, ValueError):
        restoration = {}
    captured = run.get("banks", [])
    per_capture: list[dict[str, Any]] = []
    for index, expected in enumerate(schedule):
        record = captured[index] if index < len(captured) else None
        item: dict[str, Any] = {**expected, "result": "NOT-RUN"}
        if not isinstance(record, dict):
            per_capture.append(item)
            continue
        key_fields = ("sequence", "block", "receiver_alias", "condition", "capture_id")
        if any(record.get(key) != expected[key] for key in key_fields):
            item.update({"result": "FAIL", "error": "run event/control row differs from frozen schedule"})
            per_capture.append(item)
            continue
        runner_row_pass = (
            record.get("result") == "PASS" and
            record.get("capture_result") == "PASS" and
            record.get("source_state_result") == "PASS")
        source_path = _repo_path(run_dir / str(record.get("source_state_file", "")),
                                 "per-capture source-state receipt")
        payload_path = _repo_path(run_dir / str(record.get("payload_file", "")),
                                  "per-capture RAW32 payload")
        metadata_path = _repo_path(run_dir / str(record.get("metadata_file", "")),
                                   "per-capture RAW32 metadata")
        bank_path = _repo_path(run_dir / str(record.get("bank_receipt_file", "")),
                               "per-capture bank receipt")
        source_state: dict[str, Any] | None = None
        bank_receipt: dict[str, Any] | None = None
        acquisition: dict[str, Any] | None = None
        metric: dict[str, Any] | None = None
        acquisition_error: dict[str, str] | None = None
        source_error: dict[str, str] | None = None
        try:
            source_state = _read_json(source_path, "per-capture source-state receipt")
            if (source_state.get("capture_id") != expected["capture_id"] or
                    source_state.get("sequence") != expected["sequence"] or
                    source_state.get("block") != expected["block"] or
                    source_state.get("receiver_alias") != expected["receiver_alias"] or
                    source_state.get("condition") != expected["condition"] or
                    source_state.get("schedule_condition") != expected["condition"]):
                raise ValueError("source event/control identity differs from this frozen capture")
        except (OSError, ValueError, RuntimeError, KeyError) as exc:
            source_error = {"type": type(exc).__name__, "message": str(exc)}
        try:
            bank_receipt = _read_json(bank_path, "per-capture bank receipt")
            acquisition = method._validate_bank_capture(payload_path, metadata_path, bank_path)
            metric = method.matched_code_correlation(
                method.row_q_values(acquisition["payload"]))
        except (OSError, ValueError, RuntimeError, KeyError) as exc:
            acquisition_error = {"type": type(exc).__name__, "message": str(exc)}

        eligibility: dict[str, Any] | None = None
        if source_error is None and source_state is not None and bank_receipt is not None:
            try:
                eligibility = method.source_state_eligibility(
                    source_state, expected["condition"], bank_receipt)
            except (ValueError, RuntimeError, KeyError) as exc:
                source_error = {"type": type(exc).__name__, "message": str(exc)}
        acquisition_pass = acquisition is not None and metric is not None
        source_pass = eligibility is not None and eligibility.get("result") == "PASS"
        score = metric.get("absolute_correlation") if metric is not None else None
        item.update({
            "result": "PASS" if acquisition_pass and source_pass else "FAIL",
            "runner_row_result": "PASS" if runner_row_pass else "FAIL",
            "absolute_correlation": score,
            "signed_correlation": metric.get("signed_correlation") if metric else None,
            "above_fixed_threshold": (
                isinstance(score, (int, float)) and score >= threshold),
            "acquisition_integrity": "PASS" if acquisition_pass else "FAIL",
            "source_event_eligibility": "PASS" if source_pass else "FAIL",
            "source_state_sha256": _sha256(source_path) if source_path.is_file() else None,
            "bank_receipt_sha256": _sha256(bank_path) if bank_path.is_file() else None,
            "payload_sha256": _sha256(payload_path) if payload_path.is_file() else None,
            "metadata_sha256": _sha256(metadata_path) if metadata_path.is_file() else None,
            "metric": metric,
            "source_state_eligibility_receipt": eligibility,
        })
        if acquisition_error is not None:
            item["acquisition_error"] = acquisition_error
        if source_error is not None:
            item["source_event_error"] = source_error
        per_capture.append(item)

    receiver_results: dict[str, Any] = {}
    acquisition_complete = (len(captured) == 24 and
                            all(row.get("acquisition_integrity") == "PASS" and
                                row.get("runner_row_result") == "PASS"
                                for row in per_capture))
    source_events_complete = (len(captured) == 24 and
                              all(row.get("source_event_eligibility") == "PASS" and
                                  row.get("runner_row_result") == "PASS"
                                  for row in per_capture))
    complete = acquisition_complete and source_events_complete
    for receiver in RECEIVERS:
        rows = [row for row in per_capture if row["receiver_alias"] == receiver]
        cells = {condition: _cell_summary(rows, condition, threshold)
                 for condition in CONDITIONS}
        active = cells["bounded-active"]["all_above_or_equal_threshold"]
        controls = (cells["source-off"]["all_below_threshold"] and
                    cells["arm-only"]["all_below_threshold"])
        receiver_pass = complete and active and controls
        if not complete:
            disposition = "INCONCLUSIVE"
        elif receiver_pass:
            disposition = "PASS"
        else:
            disposition = "FAIL"
        receiver_results[receiver] = {
            "result": disposition,
            "bank_count": len(rows),
            "condition_cells": cells,
            "bounded_active_all_detected": active,
            "source_off_and_arm_only_all_below_threshold": controls,
            "pooled_with_other_receiver": False,
        }

    score_gate = "INCONCLUSIVE" if not complete else (
        "PASS" if all(value["result"] == "PASS" for value in receiver_results.values())
        else "FAIL")
    if not complete:
        campaign_result = "FAIL" if not restoration_valid else "INCONCLUSIVE"
        source_association = "INCONCLUSIVE"
    else:
        source_association = score_gate
        campaign_result = ("PASS" if score_gate == "PASS" and restoration_valid else "FAIL")
    analysis: dict[str, Any] = {
        "schema": ANALYSIS_SCHEMA,
        "result": campaign_result,
        "claim_class": "DERIVED-PHYSICAL-RELATIVE-CODE-DOMAIN-CAMPAIGN",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "preregistration_file": _relative(plan_path),
        "preregistration_sha256": plan_hash,
        "run_file": _relative(run_path),
        "run_sha256": _sha256(run_path),
        "threshold": threshold,
        "fixed_detector": {
            "statistic": "absolute Pearson correlation",
            "rows_scored": "0..30",
            "row_mapping": "row 0 to chip 0; no alignment search",
            "row_31": "guard only; excluded",
            "same_detector_all_conditions": True,
        },
        "acquisition_integrity": (
            "PASS" if acquisition_complete else
            "INCOMPLETE" if len(captured) < 24 else "FAIL"),
        "source_event_eligibility": (
            "PASS" if source_events_complete else
            "INCOMPLETE" if len(captured) < 24 else "FAIL"),
        "source_association": source_association,
        "scientific_score_gate": score_gate,
        "restoration_gate": "PASS" if restoration_valid else "FAIL",
        "restoration_file": _relative(restoration_path),
        "restoration_sha256": _sha256(restoration_path) if restoration_path.is_file() else None,
        "restoration": restoration,
        "receiver_results": receiver_results,
        "per_capture": per_capture,
        "interpretation_limits": [
            "A PASS is relative association of the fixed code-domain metric on each receiver.",
            "The threshold is a synthetic-method gate, not a calibrated physical false-alarm rate.",
            "A failed detector gate does not prove that no RF emission occurred.",
            "Host command timing does not establish a shared RF/sample clock or calibrated chip edge.",
            "No absolute RF power, frequency accuracy, receiver sample rate, or generic I/Q claim is made.",
        ],
    }
    target = (_repo_path(output_path, "campaign analysis output") if output_path is not None
              else run_dir / "analysis.json")
    if target.exists():
        raise FileExistsError(f"refusing to overwrite campaign analysis: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(analysis, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return analysis


def _run_reference_replay(plan_path: Path, run_path: Path,
                          analysis_path: Path) -> dict[str, Any]:
    """Run the independent verifier in a separate interpreter process."""
    command = [
        sys.executable, str(REFERENCE_TOOL), "--plan", str(plan_path),
        "--run", str(run_path), "--analysis", str(analysis_path),
    ]
    try:
        completed = subprocess.run(
            command, cwd=ROOT, capture_output=True, text=True,
            check=False, timeout=180,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"schema": "sdr8266-raw32-longcode-pilot-reference-replay/1",
                "result": "FAIL", "errors": [{"type": type(exc).__name__,
                                                   "error": str(exc)}]}
    try:
        report = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        return {"schema": "sdr8266-raw32-longcode-pilot-reference-replay/1",
                "result": "FAIL", "errors": [{
                    "type": "ReferenceOutputError",
                    "error": f"verifier emitted invalid JSON: {exc}; "
                             f"stderr={completed.stderr[-2000:]!r}",
                }]}
    if not isinstance(report, dict):
        return {"schema": "sdr8266-raw32-longcode-pilot-reference-replay/1",
                "result": "FAIL", "errors": [{
                    "type": "ReferenceOutputError",
                    "error": "verifier output is not a JSON object",
                }]}
    if completed.returncode != 0 and report.get("result") == "PASS":
        report = {**report, "result": "FAIL", "errors": [{
            "type": "ReferenceExitError",
            "error": f"reference verifier exited {completed.returncode} despite PASS output",
        }]}
    return report


def _reference_summary(report: dict[str, Any]) -> dict[str, Any]:
    capture_scores = [
        {key: row.get(key) for key in (
            "capture_id", "receiver_alias", "condition", "payload_sha256",
            "absolute_correlation", "signed_correlation", "above_fixed_threshold",
        )}
        for row in report.get("capture_references", [])
    ]
    return {
        key: report[key] for key in (
            "schema", "result", "verification_scope",
            "not_revalidated_by_this_verifier", "campaign_gate_relationship",
            "reference_method", "code_bits", "threshold",
            "score_tolerance", "verifier_source_sha256", "plan_sha256", "run_sha256",
            "analysis_core_sha256",
            "capture_count_in_run", "captures_replayed", "captures_missing_or_unrun",
            "errors",
        ) if key in report
    } | {"capture_reference_scores": capture_scores}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = analyze(args.plan, args.run, output_path=args.output)
    plan_path = _repo_path(args.plan, "long-code pilot preregistration")
    run_path = _repo_path(args.run, "long-code pilot run receipt")
    analysis_path = (_repo_path(args.output, "campaign analysis output")
                     if args.output is not None else run_path.parent / "analysis.json")
    reference = _run_reference_replay(plan_path, run_path, analysis_path)
    result["independent_reference_replay"] = _reference_summary(reference)
    if reference.get("result") != "PASS":
        if reference.get("result") == "FAIL":
            result["result"] = "FAIL"
        elif result.get("result") == "PASS":
            result["result"] = "INCONCLUSIVE"
        if result.get("source_association") == "PASS":
            result["source_association"] = "INCONCLUSIVE"
    analysis_path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                             encoding="utf-8", newline="\n")
    print(json.dumps({"result": result["result"],
                      "source_association": result["source_association"],
                      "independent_reference_replay": result[
                          "independent_reference_replay"]["result"],
                      "independent_reference_scope": result[
                          "independent_reference_replay"]["verification_scope"],
                      "receivers": result["receiver_results"]}, indent=2, sort_keys=True))
    return 0 if result["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
