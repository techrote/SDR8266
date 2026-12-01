#!/usr/bin/env python3
"""Independently audit TX022 raw hashes and fixed q decisions with stdlib math."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

import analyze_tx022_matched_receivers as analyzer  # noqa: E402
from preregister_tx022_matched_receivers import (  # noqa: E402
    RUN_SCHEMA,
    validate_plan,
)
from preregister_tx021_source_attribution import _read_json, _sha256  # noqa: E402
from sdr8266.tx021_reference import analyze_raw32_bytes  # noqa: E402
from sdr8266.tx021analysis import (  # noqa: E402
    CONDITIONS,
    Q_THRESHOLD,
    _control_evidence_missing,
    _validate_source_condition,
    read_tx021_raw32,
)

SCHEDULE_HASH_KEYS = (
    "sequence", "block", "permutation", "position_in_block",
    "condition_position_in_receiver_block", "receiver_order_position",
    "receiver_alias", "receiver_identity_sha256", "condition", "prefill",
    "nonce", "payload", "channel", "sample_count",
    "sample_rate_hz_user_supplied", "source_alias", "source_identity_sha256",
)


def _sha_schedule_row(row: dict[str, Any]) -> str:
    value = {key: row[key] for key in SCHEDULE_HASH_KEYS if key in row}
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest().upper()


def _source_state_result(sidecar: dict[str, Any], condition: str) -> str:
    try:
        _validate_source_condition(sidecar, condition)
        return "PASS"
    except (KeyError, TypeError, ValueError):
        return "NOT-RUN" if _control_evidence_missing(sidecar, condition) else "FAIL"


def _integrity_result(expected_sequences: set[int], verified_rows: list[dict[str, Any]],
                      row_failures: list[dict[str, Any]]) -> str:
    valid = {int(row["sequence"]) for row in verified_rows}
    failed = {int(row["sequence"]) for row in row_failures
              if row.get("sequence") in expected_sequences}
    not_run = expected_sequences - valid - failed
    if failed:
        return "FAIL"
    if valid == expected_sequences:
        return "PASS"
    if not valid and not_run == expected_sequences:
        return "NOT-RUN"
    return "INCONCLUSIVE"


def _source_result(expected_sequences: set[int],
                   result_by_sequence: dict[int, str]) -> str:
    results = [result_by_sequence.get(sequence, "NOT-RUN")
               for sequence in expected_sequences]
    if "FAIL" in results:
        return "FAIL"
    if all(result == "PASS" for result in results):
        return "PASS"
    if all(result == "NOT-RUN" for result in results):
        return "NOT-RUN"
    return "INCONCLUSIVE"


def _report_gate_labels_match(analysis: dict[str, Any], alias: str,
                              acquisition_result: str,
                              source_state_result: str) -> bool:
    receiver = analysis.get("receivers", {}).get(alias, {})
    return (
        analysis.get("acquisition_integrity_by_receiver", {}).get(alias) == acquisition_result and
        analysis.get("source_state_validation_by_receiver", {}).get(alias) == source_state_result and
        receiver.get("acquisition_integrity") == acquisition_result and
        receiver.get("source_state_validation") == source_state_result
    )


def _independent_rows(plan: dict[str, Any], run: dict[str, Any],
                      analysis: dict[str, Any], root: Path,
                      plan_sha: str) -> tuple[
                          dict[str, list[dict[str, Any]]], list[dict[str, Any]],
                          dict[str, dict[int, str]]]:
    records = run.get("captures", [])
    by_sequence = {row.get("sequence"): row for row in records if isinstance(row, dict)}
    if len(by_sequence) != len(records):
        raise ValueError("run-order capture sequence values are missing or duplicated")
    scheduled_sequences = {row["sequence"] for row in plan["schedule"]}
    if set(by_sequence) - scheduled_sequences:
        raise ValueError("run-order contains a capture outside the frozen schedule")
    report_metrics = {
        alias: {int(row["sequence"]): row
                for row in analysis["receivers"][alias]["metrics"]}
        for alias in "AC"
    }
    verified: dict[str, list[dict[str, Any]]] = {"A": [], "C": []}
    source_results: dict[str, dict[int, str]] = {"A": {}, "C": {}}
    failures: list[dict[str, Any]] = []
    identities = plan["device_scope"]["usb_identity_sha256_by_alias"]
    campaign_root = Path(plan["outputs"]["root"])
    scheduled_rows = {
        alias: {row["sequence"]: row for row in analyzer._scheduled_rows(
            plan, run, root, plan_sha, alias)} for alias in "AC"}

    for scheduled in plan["schedule"]:
        sequence = scheduled["sequence"]
        alias = scheduled["receiver_alias"]
        record = by_sequence.get(sequence)
        if not isinstance(record, dict):
            source_results[alias][sequence] = "NOT-RUN"
            continue
        if record.get("result") != "PASS":
            try:
                attempt = analyzer.tx021_analyzer._failed_capture_attempt(
                    scheduled_rows[alias][sequence], record)
            except (Exception, KeyError, TypeError):
                source_results[alias][sequence] = "FAIL"
            else:
                source_results[alias][sequence] = (
                    "NOT-RUN" if attempt is None else
                    _source_state_result(attempt, scheduled["condition"]))
            continue
        expected_rel = (campaign_root / scheduled["payload"]).as_posix()
        if record.get("payload") != expected_rel:
            failures.append({"sequence": sequence, "error": "run-order payload path differs from frozen row"})
            continue
        payload_path = (ROOT / expected_rel).resolve()
        sidecar_path = Path(f"{payload_path}.capture.json")
        if not payload_path.is_file() or not sidecar_path.is_file():
            source_results[alias][sequence] = "NOT-RUN"
            failures.append({"sequence": sequence, "error": "PASS row payload or sidecar is missing"})
            continue
        payload = payload_path.read_bytes()
        try:
            sidecar = _read_json(sidecar_path)
        except (OSError, TypeError, ValueError):
            source_results[alias][sequence] = "NOT-RUN"
            failures.append({"sequence": sequence, "error": "PASS row capture sidecar is unreadable"})
            continue
        try:
            analyzer.tx021_analyzer._validate_campaign_binding(
                scheduled_rows[alias][sequence], sidecar, payload_path, record,
                verify_payload_hash=False)
            source_results[alias][sequence] = _source_state_result(
                sidecar, scheduled["condition"])
            if (record.get("payload_sha256") != _sha256(payload_path) or
                    record.get("capture_sidecar_sha256") != _sha256(sidecar_path)):
                raise ValueError("run-order payload/sidecar hashes differ")
            if sidecar.get("result") != "PASS":
                raise ValueError("capture sidecar is not PASS")
            binding = sidecar.get("campaign_row_binding")
            if not isinstance(binding, dict):
                raise ValueError("capture sidecar omits its campaign row binding")
            expected_binding = {
                "preregistration_sha256": plan_sha,
                "global_sequence": sequence,
                "block": scheduled["block"],
                "permutation": scheduled["permutation"],
                "position_in_block": scheduled["position_in_block"],
                "receiver_order_position": scheduled["receiver_order_position"],
                "receiver_alias": alias,
                "receiver_identity_sha256": identities[alias],
                "source_identity_sha256": identities["B"],
                "condition": scheduled["condition"],
                "prefill": scheduled["prefill"],
                "planned_host_nonce": scheduled["nonce"],
                "payload_path": expected_rel,
                "payload_sha256": _sha256(payload_path),
                "planned_schedule_row_sha256": _sha_schedule_row(scheduled),
            }
            for key, value in expected_binding.items():
                if binding.get(key) != value:
                    raise ValueError(f"campaign binding field differs: {key}")
            if record.get("planned_schedule_row_sha256") != _sha_schedule_row(scheduled):
                raise ValueError("run-order planned-row digest differs")
            production_iq, production = read_tx021_raw32(
                payload_path,
                expected_condition=scheduled["condition"],
                expected_source_identity=identities["B"],
                expected_receiver_identity=identities[alias],
                expected_nonce=scheduled["nonce"],
                expected_prefill=scheduled["prefill"],
            )
            reference = analyze_raw32_bytes(payload, sample_count=scheduled["sample_count"])
            if (len(production_iq) != scheduled["sample_count"] or
                    reference["payload_sha256"] != record.get("payload_sha256") or
                    reference["payload_crc32"] != production["metrics"]["payload_crc32"] or
                    not math.isclose(reference["q_rms"], production["metrics"]["q_rms"],
                                     rel_tol=1e-12, abs_tol=1e-15)):
                raise ValueError("independent stdlib RAW32 hash/CRC/q differs from capture analysis")
            report_row = report_metrics[alias].get(sequence)
            if not isinstance(report_row, dict):
                raise ValueError("primary analysis omits an independently valid payload row")
            if (report_row.get("payload_sha256") != reference["payload_sha256"] or
                    report_row.get("payload_crc32") != reference["payload_crc32"] or
                    not math.isclose(float(report_row.get("q_rms")), reference["q_rms"],
                                     rel_tol=1e-12, abs_tol=1e-15)):
                raise ValueError("primary report differs from independent stdlib RAW32 metrics")
            source_valid = source_results[alias][sequence] == "PASS"
            observed_class = ("above-threshold" if reference["q_rms"] > Q_THRESHOLD
                              else "at-or-below-threshold")
            expected_class = ("at-or-below-threshold"
                              if scheduled["condition"] in {"source-off", "arm-only"}
                              else "above-threshold")
            verified[alias].append({
                "sequence": sequence,
                "block": scheduled["block"],
                "condition": scheduled["condition"],
                "q_rms": reference["q_rms"],
                "payload_sha256": reference["payload_sha256"],
                "payload_crc32": reference["payload_crc32"],
                "source_state_valid": source_valid,
                "observed_class": observed_class,
                "expected_class": expected_class,
                "threshold_pass": observed_class == expected_class,
            })
        except (KeyError, OSError, TypeError, ValueError) as exc:
            if sequence not in source_results[alias]:
                source_results[alias][sequence] = "FAIL"
            failures.append({"sequence": sequence,
                             "error": f"{type(exc).__name__}: {exc}"})
    return verified, failures, source_results


def _per_receiver(rows: list[dict[str, Any]], *, acquisition_integrity: str,
                  source_state_validation: str) -> dict[str, Any]:
    eligible = [row for row in rows if row["source_state_valid"]]
    counterexamples = [row for row in eligible if not row["threshold_pass"]]
    counts = {condition: sum(row["condition"] == condition for row in eligible)
              for condition in CONDITIONS}
    complete = (
        len(rows) == 12 and len(eligible) == 12 and
        all(counts[condition] == 4 for condition in CONDITIONS) and
        len({row["block"] for row in eligible}) == 4)
    return {
        "result": "FAIL" if counterexamples else "PASS" if complete else "INCONCLUSIVE",
        "acquisition_integrity": acquisition_integrity,
        "source_state_validation": source_state_validation,
        "verified_integrity_rows": len(rows),
        "source_control_valid_rows": len(eligible),
        "valid_threshold_counterexamples": counterexamples,
        "classification_counts": counts,
    }


def verify(run_order_path: Path, analysis_path: Path, *,
           output_path: Path | None = None) -> dict[str, Any]:
    run_path = Path(run_order_path).resolve()
    analysis_file = Path(analysis_path).resolve()
    run = _read_json(run_path)
    if run.get("schema") != RUN_SCHEMA:
        raise ValueError("unsupported TX022 run-order schema")
    plan_path = (ROOT / run["preregistration_file"]).resolve()
    plan = _read_json(plan_path)
    validate_plan(plan_path, plan)
    plan_sha = _sha256(plan_path)
    if run_path != (ROOT / plan["outputs"]["run_order"]).resolve():
        raise ValueError("run-order path differs from the frozen output path")
    tx021_identity_validator = analyzer.tx021_analyzer
    tx021_identity_validator._validate_current_identity_mapping(run, plan, plan_sha)
    claim_validation = analyzer._validate_execution_claim(run, plan, plan_sha)
    restoration = analyzer._validate_restoration_receipt(run, plan, plan_sha)
    if analysis_file != (ROOT / plan["outputs"]["analysis"]).resolve():
        raise ValueError("analysis path differs from frozen plan output")
    analysis = _read_json(analysis_file)
    if (analysis.get("preregistration_sha256") != plan_sha or
            analysis.get("run_order_sha256") != _sha256(run_path)):
        raise ValueError("analysis does not bind the exact frozen plan and run-order")
    verified, row_failures, source_results = _independent_rows(
        plan, run, analysis, (ROOT / plan["outputs"]["root"]).resolve(), plan_sha)
    expected_sequences_by_receiver = {
        alias: {row["sequence"] for row in plan["schedule"]
                if row["receiver_alias"] == alias} for alias in "AC"}
    acquisition_results = {
        alias: _integrity_result(expected_sequences_by_receiver[alias], verified[alias],
                                 row_failures) for alias in "AC"}
    source_gate_results = {
        alias: _source_result(expected_sequences_by_receiver[alias], source_results[alias])
        for alias in "AC"}
    receiver_results = {
        alias: _per_receiver(verified[alias],
                             acquisition_integrity=acquisition_results[alias],
                             source_state_validation=source_gate_results[alias])
        for alias in "AC"}
    if any(receiver_results[alias]["result"] == "FAIL" for alias in "AC"):
        sample_result = "FAIL"
    elif all(receiver_results[alias]["result"] == "PASS" for alias in "AC"):
        sample_result = "PASS"
    else:
        sample_result = "INCONCLUSIVE"
    mismatches = []
    paired_rows = []
    rows_a = {(row["block"], row["condition"]): row for row in verified["A"]
              if row["source_state_valid"]}
    rows_c = {(row["block"], row["condition"]): row for row in verified["C"]
              if row["source_state_valid"]}
    for block in range(1, 5):
        for condition in CONDITIONS:
            key = (block, condition)
            if key not in rows_a or key not in rows_c:
                continue
            a, c = rows_a[key], rows_c[key]
            paired = {
                "pair_block": key[0],
                "condition": key[1],
                "q_A": a["q_rms"],
                "q_C": c["q_rms"],
                "q_A_minus_C": a["q_rms"] - c["q_rms"],
                "observed_class_A": a["observed_class"],
                "observed_class_C": c["observed_class"],
                "classification_agrees": a["observed_class"] == c["observed_class"],
            }
            paired_rows.append(paired)
            if not paired["classification_agrees"]:
                mismatches.append(paired)
    paired_count = len(set(rows_a) & set(rows_c))
    comparison_result = "FAIL" if mismatches else "PASS" if paired_count == 12 else "INCONCLUSIVE"
    expected_campaign = (
        "FAIL" if run.get("result") != "PASS" or restoration.get("result") == "FAIL" else
        sample_result if restoration.get("result") == "PASS" else
        "INCONCLUSIVE" if sample_result == "PASS" else sample_result)
    receiver_report_matches = True
    for alias in "AC":
        primary_receiver = analysis.get("receivers", {}).get(alias, {})
        primary_detector = primary_receiver.get("primary_detector", {})
        reference_counterexamples = receiver_results[alias]["valid_threshold_counterexamples"]
        primary_counterexamples = primary_detector.get("counterexamples", [])
        by_primary_sequence = {item.get("sequence"): item for item in primary_counterexamples}
        if (analysis.get("receiver_dispositions", {}).get(alias) != receiver_results[alias]["result"] or
                primary_receiver.get("result") != receiver_results[alias]["result"] or
                not _report_gate_labels_match(
                    analysis, alias, acquisition_results[alias], source_gate_results[alias]) or
                primary_receiver.get("integrity_valid_row_count") !=
                receiver_results[alias]["verified_integrity_rows"] or
                primary_detector.get("classification_counts") !=
                receiver_results[alias]["classification_counts"] or
                set(by_primary_sequence) != {item["sequence"] for item in reference_counterexamples}):
            receiver_report_matches = False
            continue
        for item in reference_counterexamples:
            reported = by_primary_sequence[item["sequence"]]
            if (reported.get("condition") != item["condition"] or
                    reported.get("block") != item["block"] or
                    not math.isclose(float(reported.get("q_rms")), item["q_rms"],
                                     rel_tol=1e-12, abs_tol=1e-15)):
                receiver_report_matches = False

    comparison_report = analysis.get("receiver_comparison", {})
    report_paired_rows = comparison_report.get("paired_metrics", [])
    paired_metrics_match = len(report_paired_rows) == len(paired_rows)
    for reported, reference in zip(report_paired_rows, paired_rows):
        if (reported.get("pair_block") != reference["pair_block"] or
                reported.get("condition") != reference["condition"] or
                reported.get("observed_class_A") != reference["observed_class_A"] or
                reported.get("observed_class_C") != reference["observed_class_C"] or
                reported.get("classification_agrees") != reference["classification_agrees"] or
                any(not math.isclose(float(reported.get(field)), reference[field],
                                      rel_tol=1e-12, abs_tol=1e-15)
                    for field in ("q_A", "q_C", "q_A_minus_C"))):
            paired_metrics_match = False
    report_mismatches = comparison_report.get("classification_mismatches", [])
    mismatch_rows_match = len(report_mismatches) == len(mismatches)
    for reported, reference in zip(report_mismatches, mismatches):
        if any(reported.get(field) != reference[field] for field in (
                "pair_block", "condition", "observed_class_A", "observed_class_C",
                "classification_agrees")):
            mismatch_rows_match = False

    report_matches = (
        receiver_report_matches and
        analysis.get("execution_claim_validation") == claim_validation and
        analysis.get("sample_domain_disposition") == sample_result and
        comparison_report.get("result") == comparison_result and
        comparison_report.get("matched_condition_rows") == paired_count and
        mismatch_rows_match and
        paired_metrics_match and
        analysis.get("result") == expected_campaign)
    result = "PASS" if report_matches and not row_failures else "FAIL"
    verification: dict[str, Any] = {
        "schema": "sdr8266-tx022-independent-verification/1",
        "result": result,
        "campaign_result": analysis.get("result"),
        "independently_recomputed_sample_domain_disposition": sample_result,
        "execution_claim_validation": claim_validation,
        "receiver_results": receiver_results,
        "recomputed_receiver_gate_dispositions": {
            alias: {
                "acquisition_integrity": acquisition_results[alias],
                "source_state_validation": source_gate_results[alias],
            } for alias in "AC"},
        "validator_provenance": {
            "raw32_metric_reference": (
                "independent standard-library signed-10 extraction, integer squares, and math.fsum"),
            "source_state_validation": (
                "reuses TX021 _validate_source_condition and _control_evidence_missing; "
                "not an independent source-gate implementation"),
            "campaign_binding_and_restoration": (
                "reuses the TX021 campaign-binding, failure-receipt, identity, and "
                "restoration validators"),
        },
        "receiver_classification_comparison": {
            "result": comparison_result,
            "matched_condition_rows": paired_count,
            "mismatches": mismatches,
        },
        "verified_integrity_capture_count": sum(len(verified[alias]) for alias in "AC"),
        "independent_q_reference": "stdlib struct.iter_unpack('<I'), signed-10 extraction, integer squares and math.fsum",
        "production_vs_reference_tolerance": {"rel_tol": 1e-12, "abs_tol": 1e-15},
        "row_failures": row_failures,
        "restoration_validation": restoration,
        "preregistration_file": plan_path.relative_to(ROOT).as_posix(),
        "preregistration_sha256": plan_sha,
        "run_order_file": run_path.relative_to(ROOT).as_posix(),
        "run_order_sha256": _sha256(run_path),
        "analysis_file": analysis_file.relative_to(ROOT).as_posix(),
        "analysis_sha256": _sha256(analysis_file),
        "report_dispositions_match_independent_reference": report_matches,
        "hardware_io": False,
    }
    if output_path is None:
        output_path = ROOT / plan["outputs"]["verification"]
    output_path = Path(output_path).resolve()
    if output_path != (ROOT / plan["outputs"]["verification"]).resolve():
        raise ValueError("verification output path differs from frozen plan")
    try:
        output_path.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ValueError("verification output escapes repository") from exc
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite verification receipt: {output_path}")
    verification["verification_file"] = output_path.relative_to(ROOT).as_posix()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(verification, indent=2, sort_keys=True,
                                     allow_nan=False) + "\n",
                           encoding="utf-8", newline="\n")
    return verification


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-order", type=Path, required=True)
    parser.add_argument("--analysis", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        result = verify(args.run_order, args.analysis, output_path=args.output)
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "result": result["result"],
        "campaign_result": result["campaign_result"],
        "independently_recomputed_sample_domain_disposition": result[
            "independently_recomputed_sample_domain_disposition"],
        "receiver_results": result["receiver_results"],
        "receiver_classification_comparison": result["receiver_classification_comparison"],
        "verified_integrity_capture_count": result["verified_integrity_capture_count"],
        "verification_file": result["verification_file"],
    }, indent=2, sort_keys=True))
    return 0 if result["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
