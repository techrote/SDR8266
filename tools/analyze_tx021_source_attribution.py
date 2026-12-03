#!/usr/bin/env python3
"""Analyze a completed or interrupted TX 0.1.21 campaign without hardware I/O."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

from preregister_tx021_source_attribution import (  # noqa: E402
    _read_json,
    _sha256,
    validate_plan,
)
from sdr8266.tx021analysis import analyze_rows  # noqa: E402


def _validate_current_identity_mapping(run: dict[str, Any], plan: dict[str, Any],
                                       plan_sha256: str) -> None:
    """Accept remapped COM locators only when the enumerated IDs still match."""
    expected_ids = plan["device_scope"]["usb_identity_sha256_by_alias"]
    run_ports = run.get("ports")
    run_ids = run.get("usb_identity_sha256_by_alias")
    enumeration = run.get("fresh_enumeration")
    candidates = enumeration.get("candidates") if isinstance(enumeration, dict) else None
    if (run.get("preregistration_sha256") != plan_sha256 or
            not isinstance(run_ports, dict) or set(run_ports) != set("ABC") or
            any(not isinstance(value, str) or not value for value in run_ports.values()) or
            len({value.casefold() for value in run_ports.values()}) != 3 or
            run_ids != expected_ids or not isinstance(enumeration, dict) or
            enumeration.get("result") != "PASS" or
            enumeration.get("matched_ports_by_alias") != run_ports or
            enumeration.get("matched_identity_sha256_by_alias") != expected_ids or
            not isinstance(candidates, list)):
        raise ValueError("run-order does not bind the frozen plan and identities")
    candidate_ports = [str(item.get("port", "")) for item in candidates
                       if isinstance(item, dict)]
    if (len(candidate_ports) != len(candidates) or any(not port for port in candidate_ports) or
            len({port.casefold() for port in candidate_ports}) != len(candidate_ports)):
        raise ValueError("run-order CH340 enumeration is malformed or has duplicate current locators")
    if {item.get("matched_alias") for item in candidates} - {None} != set("ABC"):
        raise ValueError("run-order candidate inventory does not map each Board A/B/C once")
    for alias in "ABC":
        hits = [item for item in candidates
                if item.get("matched_alias") == alias]
        if (len(hits) != 1 or hits[0].get("identity_sha256") != expected_ids[alias] or
                str(hits[0].get("port", "")) != run_ports[alias]):
            raise ValueError(
                f"run-order current locator for Board {alias} does not resolve its archived fingerprint")
    unmatched_candidates = [item for item in candidates
                            if item.get("matched_alias") is None]
    if any(item.get("opened") is not False or "identity_sha256" in item or
           "description" in item or "hardware_id" in item
           for item in unmatched_candidates):
        raise ValueError("unmatched candidate inventory exposes an ID or lacks unopened status")
    expected_unmatched = [
        {"port": item["port"], "opened": False,
         "status": "unmatched; left unopened"}
        for item in unmatched_candidates
    ]
    unmatched = enumeration.get("unopened_unmatched_candidates")
    if unmatched != expected_unmatched:
        raise ValueError("run-order does not preserve its unopened unmatched candidates")


def _validate_restoration_receipt(run: dict[str, Any], plan: dict[str, Any],
                                  plan_sha256: str) -> dict[str, Any]:
    """Check the durable cleanup receipt against run-order and pinned images."""
    expected_path = plan["outputs"]["restoration"]
    relative = run.get("restoration_receipt_file")
    if (relative != expected_path or
            run.get("restoration_file") != expected_path or
            run.get("restoration_receipt_written") is not True or
            not isinstance(run.get("restoration_receipt_sha256"), str)):
        return {"result": "FAIL", "reason": "run-order has no durable restoration receipt binding"}
    path = (ROOT / relative).resolve()
    try:
        path.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ValueError("restoration receipt path escapes the repository") from exc
    if not path.is_file() or _sha256(path) != run["restoration_receipt_sha256"]:
        raise ValueError("restoration receipt is missing or its run-order hash does not match")
    receipt = _read_json(path)
    expected_schema = "sdr8266-tx021-source-state-restoration/1"
    if (receipt.get("schema") != expected_schema or
            receipt.get("preregistration_sha256") != plan_sha256):
        raise ValueError("restoration receipt schema or frozen-plan hash differs")
    attempted = run.get("installation_attempted_aliases")
    restore_aliases = plan.get("restoration", {}).get("restore_aliases", ["B", "C"])
    allowed_targets = plan.get("restoration", {}).get("install_target_aliases", ["B", "C"])
    if (not isinstance(attempted, list) or len(attempted) != len(set(attempted)) or
            any(alias not in allowed_targets for alias in attempted)):
        raise ValueError("run-order target-install attempt list is malformed")
    due = [alias for alias in restore_aliases if alias in attempted]
    if (receipt.get("target_install_attempts") != attempted or
            receipt.get("restore_due_aliases") != due or
            run.get("restoration_result") != receipt.get("result") or
            run.get("all_devices_radio_off_verified") !=
            (receipt.get("all_devices_radio_off_verified") is True)):
        raise ValueError("restoration receipt does not match run-order cleanup summary")
    if receipt.get("result") == "NOT-RUN":
        if attempted or due:
            raise ValueError("NOT-RUN restoration receipt follows a target installation attempt")
        return {"result": "NOT-RUN", "receipt_sha256": _sha256(path)}

    statuses = receipt.get("final_status")
    if receipt.get("result") == "PASS":
        frozen_ids = plan["device_scope"]["usb_identity_sha256_by_alias"]
        if (not isinstance(statuses, dict) or set(statuses) != set("ABC") or
                any(not isinstance(statuses[alias], dict) or
                    statuses[alias].get("result") != "PASS" or
                    statuses[alias].get("radio_off_verified") is not True or
                    statuses[alias].get("usb_identity_sha256") != frozen_ids[alias]
                    for alias in "ABC") or
                receipt.get("all_devices_radio_off_verified") is not True):
            raise ValueError(
                "PASS restoration receipt lacks identity-bound fresh A/B/C radio-off status")
        restored = receipt.get("restored_profiles")
        if not isinstance(restored, dict) or set(restored) != set(due):
            raise ValueError("PASS restoration receipt does not contain exactly the attempted targets")
        for alias in due:
            profile = restored[alias]
            artifact = plan["artifacts"][f"restore_{alias}"]
            flash = profile.get("flash_readback", {}) if isinstance(profile, dict) else {}
            if (not isinstance(profile, dict) or profile.get("result") != "PASS" or
                    profile.get("radio_off_verified") is not True or
                    flash.get("readback_sha256") != artifact["image_sha256"] or
                    flash.get("readback_bytes") != artifact["bytes"]):
                raise ValueError(f"Board {alias} restoration lacks exact pinned image readback")
    elif receipt.get("result") not in {"FAIL", "NOT-RUN"}:
        raise ValueError("restoration receipt has an unsupported result")
    return {"result": receipt["result"], "receipt_sha256": _sha256(path)}


def _aggregate_campaign_result(sample_result: str, execution_result: str,
                               restoration_result: str) -> str:
    if execution_result != "PASS":
        return "FAIL"
    if restoration_result == "FAIL":
        return "FAIL"
    if restoration_result == "NOT-RUN":
        return "INCONCLUSIVE" if sample_result == "PASS" else sample_result
    if restoration_result == "PASS":
        return sample_result
    return "FAIL"


def analyze(run_order_path: Path, *, output_path: Path | None = None) -> dict[str, Any]:
    run_path = Path(run_order_path).resolve()
    run = _read_json(run_path)
    if run.get("schema") != "sdr8266-tx021-source-state-run-order/1":
        raise ValueError("unsupported TX 0.1.21 run-order schema")
    plan_path = (ROOT / run["preregistration_file"]).resolve()
    plan = _read_json(plan_path)
    validate_plan(plan_path, plan)
    _validate_current_identity_mapping(run, plan, _sha256(plan_path))
    restoration_validation = _validate_restoration_receipt(
        run, plan, _sha256(plan_path))
    root = (ROOT / plan["outputs"]["root"]).resolve()
    try:
        run_path.relative_to(root)
    except ValueError as exc:
        raise ValueError("run-order is outside the campaign root") from exc

    recorded = {row.get("sequence"): row for row in run.get("captures", [])
                if isinstance(row, dict)}
    captures = run.get("captures", [])
    sequences = [row.get("sequence") for row in captures if isinstance(row, dict)]
    if len(sequences) != len(set(sequences)):
        raise ValueError("run-order contains duplicate scheduled global sequences")
    scheduled_sequences = {row["sequence"] for row in plan["schedule"]}
    if any(sequence not in scheduled_sequences for sequence in sequences):
        raise ValueError("run-order includes a sequence absent from the frozen schedule")
    rows: list[dict[str, Any]] = []
    for scheduled in plan["schedule"]:
        row = dict(scheduled)
        row["payload_path"] = root / scheduled["payload"]
        row["run_record"] = recorded.get(scheduled["sequence"])
        row["preregistration_sha256"] = _sha256(plan_path)
        expected_run_payload = Path(plan["outputs"]["root"]).joinpath(
            scheduled["payload"]).as_posix()
        row["expected_run_payload_path"] = expected_run_payload
        row["expected_capture_sidecar_path"] = expected_run_payload + ".capture.json"
        row["expected_failure_path"] = expected_run_payload + ".failure.json"
        row["capture_sidecar_path"] = ROOT / row["expected_capture_sidecar_path"]
        row["failure_receipt_path"] = ROOT / row["expected_failure_path"]
        rows.append(row)
    identities = plan["device_scope"]["usb_identity_sha256_by_alias"]
    report = analyze_rows(
        rows,
        expected_source_identity=identities["B"],
        expected_receiver_identity=identities["C"],
    )
    report.update({
        "created_from_run_order": run_path.relative_to(ROOT).as_posix(),
        "run_order_sha256": _sha256(run_path),
        "preregistration_file": plan_path.relative_to(ROOT).as_posix(),
        "preregistration_sha256": _sha256(plan_path),
        "run_execution_result": run.get("result"),
        "restoration_result": run.get("restoration_result"),
        "restoration_validation": restoration_validation,
        "all_devices_radio_off_verified": run.get("all_devices_radio_off_verified"),
        "calibrated_interpretation": "NOT-CALIBRATED",
    })
    report["sample_domain_disposition"] = report["result"]
    report["result"] = _aggregate_campaign_result(
        report["sample_domain_disposition"], run.get("result", "NOT-RUN"),
        restoration_validation.get("result", "FAIL"))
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
        "restoration_validation": result["restoration_validation"],
        "acquisition_integrity": result["acquisition_integrity"],
        "source_state_validation": result["source_state_validation"],
        "primary_detector": result["primary_detector"],
        "calibrated_interpretation": "NOT-CALIBRATED",
    }, indent=2, sort_keys=True))
    return 0 if result["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
