#!/usr/bin/env python3
"""Analyze one frozen 48-bank BANK32 receiver-station crossover run."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import raw32_longcode_bank as method  # noqa: E402
from sdr8266.raw32_longcode_crossover import (  # noqa: E402
    ACTIVE_EVENT_COUNT,
    ACTIVE_DURATION_MS,
    BLOCK_COUNT,
    CAPTURE_COUNT,
    COMMAND_DURATION_CAP_MS,
    CONDITIONS,
    POSITIONS,
    RECEIVERS,
    STATION_BUNDLE_SCOPE,
    assignment_for_block,
    confirmation_token,
)
import preregister_raw32_longcode_crossover as crossover_plan  # noqa: E402
import run_raw32_longcode_crossover as crossover_runner  # noqa: E402
import analyze_raw32_longcode_endpoint_occupancy as endpoint_occupancy  # noqa: E402

ANALYSIS_SCHEMA = "sdr8266-raw32-longcode-crossover-analysis/2"
VERIFIER_TOOL = ROOT / "tools" / "verify_raw32_longcode_crossover.py"
SCORE_TOLERANCE = 1e-12


def _read_json(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read {label}: {path}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a JSON object")
    return value


def _write_json(path: Path, value: dict[str, Any], *, exclusive: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n"
    if exclusive:
        with path.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
    else:
        with path.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())


def _direct_file(run_dir: Path, value: Any, label: str) -> Path:
    if not isinstance(value, str) or value == "":
        raise ValueError(f"{label} filename is missing")
    candidate = Path(value)
    if (candidate.is_absolute() or len(candidate.parts) != 1 or candidate.name != value or
            value in {".", ".."}):
        raise ValueError(f"{label} must be a direct filename under the run directory")
    resolved = (run_dir / candidate).resolve()
    try:
        resolved.relative_to(run_dir.resolve())
    except ValueError as exc:
        raise ValueError(f"{label} escapes the run directory") from exc
    return resolved


def _analysis_output_path(plan: dict[str, Any], run_path: Path,
                          output_path: Path | None) -> Path:
    """Require the single analysis artifact bound by the frozen plan."""
    expected = crossover_plan._repo_path(plan["outputs"]["analysis"],
                                         "frozen crossover analysis output")
    if expected.parent != run_path.resolve().parent or expected.name != "analysis.json":
        raise ValueError("frozen analysis path must be analysis.json beside the bound run")
    target = expected if output_path is None else crossover_plan._repo_path(
        output_path, "crossover analysis output")
    if target != expected:
        raise ValueError("analysis output path differs from the frozen plan; refusing an unbound report")
    return target


def _hash_reference(value: Any, label: str) -> tuple[Path, str]:
    if not isinstance(value, dict) or set(value) != {"file", "sha256"}:
        raise ValueError(f"{label} must bind file and SHA-256")
    path = crossover_plan._repo_path(value["file"], label)
    if not path.is_file():
        raise ValueError(f"{label} file is missing")
    digest = crossover_plan._sha256(path.read_bytes())
    if digest != value["sha256"]:
        raise ValueError(f"{label} SHA-256 differs from its bytes")
    return path, digest


def _radio_off_probe_valid(path: Path, expected: dict[str, Any], block: int,
                           phase: str) -> dict[str, Any]:
    probe = _read_json(path, "identity-bound radio-off probe")
    if (probe.get("schema") != crossover_runner.OFF_PROBE_SCHEMA or
            probe.get("result") != "PASS" or probe.get("all_three_radio_off") is not True or
            probe.get("identity_check") != "PASS" or
            probe.get("post_ports_and_identity", {}).get("identity_check") != "PASS" or
            probe.get("block") != block or probe.get("phase") != phase or
            probe.get("usb_identity_sha256_by_alias") != expected["usb_identity_sha256_by_alias"]):
        raise ValueError(f"block {block} {phase} all-board radio-off probe is not valid")
    states = probe.get("safe_off", {})
    if set(states) != set("ABC") or any(
            states[a].get("result") != "PASS" or states[a].get("radio_off_verified") is not True
            for a in "ABC"):
        raise ValueError(f"block {block} {phase} radio-off status differs by board")
    return probe


def _validate_confirmations(plan: dict[str, Any], run: dict[str, Any],
                            plan_path: Path, run_path: Path) -> tuple[dict[int, dict[str, Any]], list[str]]:
    run_dir = run_path.parent
    confirmed: dict[int, dict[str, Any]] = {}
    errors: list[str] = []
    rows = run.get("position_confirmations", [])
    if not isinstance(rows, list):
        return {}, ["run position_confirmations is not a list"]
    for row in rows:
        try:
            if not isinstance(row, dict):
                raise ValueError("position confirmation reference is not an object")
            block = row.get("block")
            if not isinstance(block, int) or isinstance(block, bool) or not 1 <= block <= BLOCK_COUNT:
                raise ValueError("position confirmation block is outside 1..8")
            if block in confirmed:
                raise ValueError(f"duplicate position confirmation for block {block}")
            path, digest = _hash_reference({"file": row.get("file"), "sha256": row.get("sha256")},
                                           f"block {block} position confirmation")
            position = _read_json(path, "position confirmation")
            assignment = assignment_for_block(plan["schedule"], block)
            token = confirmation_token(assignment)
            expected_path = crossover_plan._repo_path(
                plan["outputs"]["position_confirmations"][str(block)], "expected block confirmation")
            if (path != expected_path or position.get("schema") != crossover_runner.POSITION_CONFIRM_SCHEMA or
                    position.get("result") != "PASS" or
                    position.get("plan_sha256") != crossover_plan._sha256(plan_path.read_bytes()) or
                    position.get("block") != block or
                    position.get("position_assignment_id") != assignment["position_assignment_id"] or
                    position.get("receiver_positions") != assignment["receiver_positions"] or
                    position.get("operator_typed_confirmation") != token or
                    position.get("position_geometry_sha256") != plan["position_geometry_sha256"] or
                    position.get("position_geometry") != plan["position_geometry"] or
                    position.get("persisted_before_first_capture") is not True):
                raise ValueError(f"block {block} position confirmation differs from frozen plan")
            if row.get("position_assignment_id") != assignment["position_assignment_id"] or \
                    row.get("receiver_positions") != assignment["receiver_positions"] or \
                    row.get("persisted_before_first_capture") is not True:
                raise ValueError(f"run confirmation index for block {block} differs from plan")
            expected_prior_count = (block - 1) * 6
            if position.get("capture_count_at_persist") != expected_prior_count:
                raise ValueError(f"block {block} confirmation was not persisted before its first capture")
            off_refs = position.get("off_probe_receipts")
            row_off_refs = row.get("off_probe_receipts")
            if not isinstance(off_refs, list) or len(off_refs) != 2 or row_off_refs != off_refs:
                raise ValueError(f"block {block} must bind exactly two before/after off probes")
            for phase, off_ref in zip(("before", "after"), off_refs):
                off_path, _ = _hash_reference(off_ref, f"block {block} {phase} off probe")
                expected_off_path = crossover_plan._repo_path(
                    plan["outputs"]["off_probe_receipts"][f"{block}:{phase}"],
                    "expected off-probe receipt")
                if off_path != expected_off_path:
                    raise ValueError(f"block {block} {phase} off-probe path differs from the plan")
                _radio_off_probe_valid(off_path, plan, block, phase)
            confirmed[block] = {
                # Run-bank references are repository-relative. Keep the same
                # canonical frozen path here so a valid confirmation binds
                # each capture in the same path namespace.
                "file": expected_path.relative_to(crossover_plan.ROOT.resolve()).as_posix(),
                "sha256": digest,
                "position_assignment_id": assignment["position_assignment_id"],
                "receiver_positions": assignment["receiver_positions"],
                "off_probe_receipts": off_refs,
            }
        except (OSError, ValueError, TypeError, KeyError) as exc:
            errors.append(f"position confirmation: {type(exc).__name__}: {exc}")
    bank_rows = run.get("banks", [])
    if not isinstance(bank_rows, list):
        bank_rows = []
        errors.append("run banks is not a list while validating placement order")
    expected_count = max((row.get("block", 0) for row in bank_rows
                          if isinstance(row, dict) and isinstance(row.get("block"), int) and
                          not isinstance(row.get("block"), bool)), default=0)
    for block in range(1, expected_count + 1):
        if block not in confirmed:
            errors.append(f"block {block} has captures without a persisted position confirmation")
    confirmed_order = sorted(confirmed)
    if confirmed_order != list(range(1, len(confirmed_order) + 1)):
        errors.append("position confirmations are not a sequential block prefix")
    maximum_confirmed = min(BLOCK_COUNT, len(bank_rows) // 6 + 1)
    if len(confirmed_order) > maximum_confirmed:
        errors.append("position confirmation is ahead of the next sequential block")
    return confirmed, errors


def _validate_preinstall_off(plan: dict[str, Any], run: dict[str, Any],
                             run_path: Path) -> tuple[bool, str | None]:
    reference = run.get("initial_identity_bound_radio_off")
    try:
        path, _ = _hash_reference(reference, "pre-install radio-off receipt")
        expected = crossover_plan._repo_path(plan["outputs"]["preinstall_radio_off"],
                                             "frozen pre-install radio-off receipt")
        probe = _read_json(path, "pre-install identity/off probe")
        if (path != expected or probe.get("schema") != crossover_runner.OFF_PROBE_SCHEMA or
                probe.get("result") != "PASS" or probe.get("block") is not None or
                probe.get("phase") != "pre-install" or
                probe.get("all_three_radio_off") is not True or
                probe.get("identity_check") != "PASS" or
                probe.get("post_ports_and_identity", {}).get("identity_check") != "PASS" or
                probe.get("usb_identity_sha256_by_alias") !=
                plan["usb_identity_sha256_by_alias"]):
            raise ValueError("pre-install live A/B/C identity/off probe differs from plan")
        states = probe.get("safe_off", {})
        if set(states) != set("ABC") or any(
                states[a].get("result") != "PASS" or
                states[a].get("radio_off_verified") is not True for a in "ABC"):
            raise ValueError("pre-install live radio-off is not verified on all boards")
        return True, None
    except (OSError, ValueError, TypeError, KeyError) as exc:
        return False, f"{type(exc).__name__}: {exc}"


def _restoration_pass(plan: dict[str, Any], plan_path: Path,
                      run_path: Path, run: dict[str, Any]) -> tuple[bool, dict[str, Any], Path]:
    recovery_ref = run.get("restoration_recovery_receipt")
    if isinstance(recovery_ref, str) and recovery_ref:
        restoration_ref = recovery_ref
        expected_hash = run.get("restoration_recovery_sha256")
    else:
        restoration_ref = run.get("restoration_receipt")
        expected_hash = None
    if (not isinstance(restoration_ref, str) or
            (expected_hash is None and restoration_ref != "restoration.json")):
        return False, {}, run_path.parent / "restoration.json"
    path = _direct_file(run_path.parent, restoration_ref, "crossover restoration receipt")
    try:
        if expected_hash is not None and crossover_plan._sha256(path.read_bytes()) != expected_hash:
            return False, {}, path
        wrapper = _read_json(path, "crossover restoration wrapper")
        helper_ref = wrapper.get("helper_receipt")
        helper_path, helper_hash = _hash_reference(helper_ref, "restoration helper receipt")
        helper = _read_json(helper_path, "restoration helper receipt")
        if (wrapper.get("schema") != crossover_runner.RESTORE_SCHEMA or
                wrapper.get("preregistration_sha256") != crossover_plan._sha256(plan_path.read_bytes()) or
                wrapper.get("result") != "PASS" or wrapper.get("all_restored") is not True or
                wrapper.get("all_board_radio_off") is not True or
                helper.get("result") != "PASS" or helper.get("all_restored") is not True or
                helper.get("all_board_radio_off") is not True or
                helper.get("restored") != wrapper.get("restored") or
                helper.get("final_safe_off") != wrapper.get("final_safe_off")):
            return False, wrapper, path
        restored = wrapper.get("restored", {})
        final = wrapper.get("final_safe_off", {})
        if set(restored) != set("ABC") or set(final) != set("ABC"):
            return False, wrapper, path
        for alias in "ABC":
            artifact = plan["artifacts"][f"restore_{alias}"]
            item = restored[alias]
            flash = item.get("flash", {})
            readback = flash.get("readback", {})
            if (item.get("result") != "PASS" or flash.get("readback_sha256_check") != "PASS" or
                    readback.get("readback_sha256") != artifact["image_sha256"] or
                    readback.get("readback_bytes") != artifact["image_bytes"] or
                    flash.get("image_sha256") != artifact["image_sha256"]):
                return False, wrapper, path
            final_item = final[alias]
            state = final_item.get("status", {})
            if final_item.get("result") != "PASS" or state.get("radio_off_verified") is not True:
                return False, wrapper, path
            info = state.get("firmware", {})
            if alias in "AC":
                expected_version = "0.1.3" if alias == "A" else "0.1.5"
                if (info.get("firmware") != "sdr8266-rawburst" or
                        info.get("version") != expected_version or info.get("radio") != "off"):
                    return False, wrapper, path
            elif (info.get("firmware") != "sdr8266-tx-fixed-2412" or
                  info.get("version") != "0.1.18" or info.get("radio") != "off" or
                  state.get("shutdown_checks_passed") is not True):
                return False, wrapper, path
        wrapper["helper_receipt_sha256"] = helper_hash
        return True, wrapper, path
    except (OSError, ValueError, TypeError, KeyError):
        return False, {}, path


def _cell_summary(rows: list[dict[str, Any]], condition: str, threshold: float) -> dict[str, Any]:
    selected = [row for row in rows if row.get("condition") == condition]
    scores = [row.get("absolute_correlation") for row in selected]
    return {
        "condition": condition,
        "count": len(selected),
        "scores_absolute_correlation": scores,
        "all_active_at_or_above_threshold": (
            condition == "bounded-active" and len(selected) == 4 and
            all(isinstance(score, (int, float)) and not isinstance(score, bool) and
                score >= threshold for score in scores)),
        "all_controls_below_threshold": (
            condition != "bounded-active" and len(selected) == 4 and
            all(isinstance(score, (int, float)) and not isinstance(score, bool) and
                score < threshold for score in scores)),
    }


def _score_gate(cell_results: dict[str, Any], complete: bool) -> str:
    if not complete:
        return "INCONCLUSIVE"
    return ("PASS" if all(
        cell_results[f"{receiver}@{position}"]["conditions"]["bounded-active"][
            "all_active_at_or_above_threshold"] and
        cell_results[f"{receiver}@{position}"]["conditions"]["source-off"][
            "all_controls_below_threshold"] and
        cell_results[f"{receiver}@{position}"]["conditions"]["arm-only"][
            "all_controls_below_threshold"]
        for receiver in RECEIVERS for position in POSITIONS) else "FAIL")


def _acquisition_integrity_status(captured_count: int,
                                  per_capture: list[dict[str, Any]]) -> str:
    """Keep corrupted capture evidence distinct from an unrun schedule suffix."""
    statuses = [row.get("acquisition_integrity") for row in per_capture]
    if any(status == "FAIL" for status in statuses):
        return "FAIL"
    if (captured_count < CAPTURE_COUNT or len(statuses) != CAPTURE_COUNT or
            any(status != "PASS" for status in statuses)):
        return "INCOMPLETE"
    if captured_count == CAPTURE_COUNT and all(status == "PASS" for status in statuses):
        return "PASS"
    return "INCOMPLETE"


def _per_capture_gate_status(captured_count: int, per_capture: list[dict[str, Any]],
                             field: str) -> str:
    """Promote explicit per-row failures; keep absent evidence INCOMPLETE."""
    statuses = [row.get(field) for row in per_capture if row.get("result") != "NOT-RUN"]
    if any(status == "FAIL" for status in statuses):
        return "FAIL"
    if (captured_count < CAPTURE_COUNT or len(statuses) != CAPTURE_COUNT or
            any(status != "PASS" for status in statuses)):
        return "INCOMPLETE"
    return "PASS"


def _campaign_disposition(*, acquisition_gate: str, source_gate: str,
                          runner_gate: str,
                          restoration_gate: str, restoration_valid: bool,
                          structural_errors: list[str], confirmation_errors: list[str],
                          preinstall_off_valid: bool, complete: bool,
                          score_gate: str) -> str:
    if (acquisition_gate == "FAIL" or source_gate == "FAIL" or runner_gate == "FAIL" or
            restoration_gate == "FAIL" or structural_errors or confirmation_errors or
            not preinstall_off_valid):
        return "FAIL"
    if not complete:
        return "INCONCLUSIVE"
    if score_gate != "PASS" or not restoration_valid:
        return "FAIL"
    return "PASS"


def _decode_endpoint_descriptive(payload: bytes, capture_id: str
                                 ) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Keep optional boundary counts outside acquisition and score disposition."""
    try:
        return endpoint_occupancy.decode_endpoint_occupancy(payload), None
    except Exception as exc:
        return None, {"capture_id": capture_id, "type": type(exc).__name__,
                      "message": str(exc)}


def _restoration_error_status(run: dict[str, Any], restoration_ok: bool) -> str:
    if restoration_ok:
        return "PASS"
    if run.get("restoration_result") == "NOT-REQUIRED_NO-FLASH":
        return "NOT-REQUIRED_NO-FLASH"
    return "FAIL"


def analyze(plan_path: Path, run_path: Path, *, output_path: Path | None = None) -> dict[str, Any]:
    plan_path = crossover_plan._repo_path(plan_path, "crossover preregistration")
    run_path = crossover_plan._repo_path(run_path, "crossover run receipt")
    plan, plan_hash = crossover_plan.validate_frozen_plan(plan_path, live=False)
    target = _analysis_output_path(plan, run_path, output_path)
    run = _read_json(run_path, "crossover run receipt")
    if (run.get("schema") != crossover_runner.RUN_SCHEMA or
            run.get("preregistration_sha256") != plan_hash or
            run.get("schedule_seed") != plan.get("schedule_seed") or
            run.get("schedule") != plan.get("schedule") or
            run.get("position_geometry_sha256") != plan["position_geometry_sha256"] or
            run.get("source_setup_sha256") != plan["source_setup_sha256"] or
            run.get("position_effect_scope") != STATION_BUNDLE_SCOPE or
            run.get("station_outcomes_are_pure_translation") is not False or
            run.get("interpretation_scope", {}).get("position_effect_scope") != STATION_BUNDLE_SCOPE or
            run_path != crossover_plan._repo_path(plan["outputs"]["run"], "frozen run path")):
        raise ValueError("run receipt does not bind the exact frozen crossover plan and schedule")
    threshold = plan["analysis"]["threshold"]
    if threshold != method.CORRELATION_THRESHOLD:
        raise ValueError("frozen threshold differs from the fixed long-code scorer")
    confirmations, confirmation_errors = _validate_confirmations(
        plan, run, plan_path, run_path)
    preinstall_off_valid, preinstall_off_error = _validate_preinstall_off(plan, run, run_path)
    restoration_valid, restoration, restoration_path = _restoration_pass(
        plan, plan_path, run_path, run)
    captured = run.get("banks", [])
    if not isinstance(captured, list) or len(captured) > CAPTURE_COUNT:
        raise ValueError("run bank list exceeds the frozen 48-row schedule")
    expected_prefix = plan["schedule"][:len(captured)]
    per_capture: list[dict[str, Any]] = []
    structural_errors: list[str] = []
    endpoint_rows: list[dict[str, Any]] = []
    endpoint_errors: list[dict[str, Any]] = []
    actual_active_starts = 0
    for index, expected in enumerate(plan["schedule"]):
        item: dict[str, Any] = {**expected, "result": "NOT-RUN"}
        if index >= len(captured):
            per_capture.append(item)
            continue
        record = captured[index]
        if not isinstance(record, dict) or any(record.get(key) != expected.get(key) for key in (
                "sequence", "block", "receiver_alias", "receiver_position",
                "position_assignment_id", "condition", "capture_id")):
            item.update({"result": "FAIL", "error": "run row differs from deterministic schedule"})
            structural_errors.append(f"run row {index + 1} differs from schedule")
            per_capture.append(item)
            continue
        assignment = assignment_for_block(plan["schedule"], expected["block"])
        confirmation = confirmations.get(expected["block"])
        if confirmation is None:
            item.update({"result": "FAIL", "position_confirmation": "FAIL"})
            structural_errors.append(f"capture {expected['capture_id']} has no valid position confirmation")
            per_capture.append(item)
            continue
        if (record.get("position_confirmation_sha256") != confirmation["sha256"] or
                record.get("position_confirmation_file") != confirmation["file"] or
                expected["receiver_position"] != assignment["receiver_positions"][
                    expected["receiver_alias"]]):
            item.update({"result": "FAIL", "position_confirmation": "FAIL"})
            structural_errors.append(f"capture {expected['capture_id']} position binding differs")
            per_capture.append(item)
            continue
        runner_row_pass = (record.get("result") == "PASS" and
                           record.get("capture_result") == "PASS" and
                           record.get("source_state_result") == "PASS")
        source_path: Path | None = None
        source_state: dict[str, Any] | None = None
        source_hash: str | None = None
        source_error: Exception | None = None
        try:
            source_path = _direct_file(run_path.parent, record.get("source_state_file"),
                                       "source-state receipt")
            source_state = _read_json(source_path, "per-capture source-state receipt")
            for key in ("capture_id", "sequence", "block", "receiver_alias", "condition"):
                if source_state.get(key) != expected.get(key):
                    raise ValueError(f"source-state {key} differs from frozen capture")
            if (source_state.get("receiver_position") != expected["receiver_position"] or
                    source_state.get("position_assignment_id") != expected["position_assignment_id"] or
                    source_state.get("position_confirmation_sha256") != confirmation["sha256"]):
                raise ValueError("source-state placement binding differs from frozen block")
            source_hash = crossover_plan._sha256(source_path.read_bytes())
            source_manifest = record.get("artifacts", {}).get("source_state", {})
            if (source_manifest.get("file") != source_path.name or
                    source_manifest.get("bytes") != source_path.stat().st_size or
                    source_manifest.get("sha256") != source_hash):
                raise ValueError("source-state run artifact hash/size mismatch")
            if (expected["condition"] == "bounded-active" and
                    source_state.get("start_command_attempted") is True):
                actual_active_starts += 1
        except (OSError, ValueError, RuntimeError, TypeError, KeyError) as exc:
            source_error = exc

        payload_path: Path | None = None
        metadata_path: Path | None = None
        bank_path: Path | None = None
        bank_receipt: dict[str, Any] | None = None
        acquisition: dict[str, Any] | None = None
        metric: dict[str, Any] = {}
        score_error: Exception | None = None
        raw_hashes: dict[str, str] = {}
        endpoint_replay: dict[str, Any] | None = None
        endpoint_error: Exception | None = None
        acquisition_error: Exception | None = None
        try:
            payload_path = _direct_file(run_path.parent, record.get("payload_file"), "payload")
            metadata_path = _direct_file(run_path.parent, record.get("metadata_file"), "metadata")
            bank_path = _direct_file(run_path.parent, record.get("bank_receipt_file"), "bank receipt")
            bank_receipt = method._read_json(bank_path, "per-capture bank receipt")
            acquisition = method._validate_bank_capture(payload_path, metadata_path, bank_path)
            raw_hashes = {
                "payload": crossover_plan._sha256(payload_path.read_bytes()),
                "metadata": crossover_plan._sha256(metadata_path.read_bytes()),
                "bank_receipt": crossover_plan._sha256(bank_path.read_bytes()),
            }
            for key, path in (("payload", payload_path), ("metadata", metadata_path),
                              ("bank_receipt", bank_path)):
                manifest = record.get("artifacts", {}).get(key, {})
                if (manifest.get("file") != path.name or manifest.get("bytes") != path.stat().st_size or
                        manifest.get("sha256") != raw_hashes[key]):
                    raise ValueError(f"{expected['capture_id']} run artifact hash/size mismatch: {key}")
            if record.get("capture_result") != "PASS":
                raise ValueError("runner did not record capture_result PASS")
        except (OSError, ValueError, RuntimeError, TypeError, KeyError) as exc:
            acquisition_error = exc

        if acquisition is not None and acquisition_error is None:
            try:
                metric = method.matched_code_correlation(
                    method.row_q_values(acquisition["payload"]))
            except Exception as exc:
                score_error = exc
            endpoint_replay, endpoint_error_record = _decode_endpoint_descriptive(
                acquisition["payload"], expected["capture_id"])
            if endpoint_error_record is not None:
                endpoint_errors.append(endpoint_error_record)
                endpoint_error = RuntimeError(endpoint_error_record["message"])

        eligibility: dict[str, Any]
        if source_error is not None:
            eligibility = {"result": "FAIL", "error": {
                "type": type(source_error).__name__, "message": str(source_error)}}
        elif bank_receipt is None or source_state is None:
            eligibility = {"result": "FAIL", "error": {
                "type": "ValueError", "message": "source or BANK receipt is unavailable"}}
        else:
            try:
                eligibility = method.source_state_eligibility(
                    source_state, expected["condition"], bank_receipt)
                if record.get("source_state_result") != "PASS":
                    eligibility = {**eligibility, "result": "FAIL",
                                   "runner_recorded_source_state_result": record.get("source_state_result")}
            except (OSError, ValueError, RuntimeError, TypeError, KeyError) as exc:
                eligibility = {"result": "FAIL", "error": {
                    "type": type(exc).__name__, "message": str(exc)}}

        if acquisition is not None and acquisition_error is None:
            item.update({
                "absolute_correlation": metric.get("absolute_correlation"),
                "signed_correlation": metric.get("signed_correlation"),
                "above_fixed_threshold": (
                    isinstance(metric.get("absolute_correlation"), (int, float)) and
                    not isinstance(metric.get("absolute_correlation"), bool) and
                    metric["absolute_correlation"] >= threshold),
                "metric": metric,
                "payload_sha256": raw_hashes["payload"],
                "metadata_sha256": raw_hashes["metadata"],
                "bank_receipt_sha256": raw_hashes["bank_receipt"],
            })
        if source_hash is not None:
            item["source_state_sha256"] = source_hash
        item.update({
            "result": "PASS" if acquisition_error is None and score_error is None and
                     eligibility.get("result") == "PASS" and runner_row_pass else "FAIL",
            "runner_row_result": "PASS" if runner_row_pass else "FAIL",
            "acquisition_integrity": "PASS" if acquisition_error is None else "FAIL",
            "source_event_eligibility": eligibility.get("result"),
            "source_state_result": record.get("source_state_result"),
            "source_state_eligibility_receipt": eligibility,
            "position_confirmation": "PASS",
            "position_assignment_id": expected["position_assignment_id"],
            "receiver_position": expected["receiver_position"],
        })
        if acquisition_error is not None:
            item["acquisition_error"] = {"type": type(acquisition_error).__name__,
                                         "message": str(acquisition_error)}
        if score_error is not None:
            item["score_error"] = {"type": type(score_error).__name__,
                                   "message": str(score_error)}
        if source_error is not None:
            item["source_state_error"] = {"type": type(source_error).__name__,
                                          "message": str(source_error)}
        if endpoint_error is not None:
            item["endpoint_occupancy_descriptive_error"] = {
                "type": type(endpoint_error).__name__, "message": str(endpoint_error)}
        if endpoint_replay is not None:
            try:
                endpoint_row = {
                    "disposition": "SIGNED9-RANGE-BOUNDARY-ONLY-DESCRIPTIVE",
                    "capture_id": expected["capture_id"],
                    "sequence": expected["sequence"],
                    "block": expected["block"],
                    "receiver_alias": expected["receiver_alias"],
                    "receiver_position": expected["receiver_position"],
                    "condition": expected["condition"],
                    "rows_scored": endpoint_replay["rows_scored"],
                    "samples_per_row": endpoint_replay["samples_per_row"],
                    "raw_endpoint_counts": endpoint_replay["raw_endpoint_counts"],
                }
                if expected["condition"] == "bounded-active":
                    endpoint_row["endpoint_counts_by_code_bit"] = endpoint_replay["by_code_bit"]
                else:
                    endpoint_row["control_scope"] = (
                        "pooled across rows 0..30; no code-bit grouping because no pilot was sent")
                endpoint_rows.append(endpoint_row)
            except Exception as exc:
                endpoint_errors.append({"capture_id": expected["capture_id"],
                                        "type": type(exc).__name__, "message": str(exc)})
                item["endpoint_occupancy_descriptive_error"] = {
                    "type": type(exc).__name__, "message": str(exc)}
        per_capture.append(item)

    # The run is sequential. A missing capture suffix is a stopped/incomplete
    # campaign; holes or reordering are structural failure.
    if len(captured) > len(expected_prefix):
        structural_errors.append("run contains rows beyond the frozen schedule")
    if run.get("active_event_count_reserved", 0) > ACTIVE_EVENT_COUNT or \
            run.get("commanded_duration_ms_reserved", 0) > COMMAND_DURATION_CAP_MS:
        structural_errors.append("run resource accounting exceeds the frozen 16/49.6 s cap")
    if (run.get("active_event_count_reserved", 0) != sum(
            row.get("condition") == "bounded-active" for row in captured) or
            run.get("commanded_duration_ms_reserved", 0) !=
            ACTIVE_DURATION_MS * sum(row.get("condition") == "bounded-active" for row in captured)):
        structural_errors.append("run active-event reservation differs from the visited schedule prefix")
    if actual_active_starts > ACTIVE_EVENT_COUNT:
        structural_errors.append("observed START attempt count exceeds the frozen cap")

    cell_results: dict[str, Any] = {}
    for receiver in RECEIVERS:
        for position in POSITIONS:
            selected = [row for row in per_capture
                        if row.get("receiver_alias") == receiver and
                        row.get("receiver_position") == position and row.get("result") != "NOT-RUN"]
            conditions = {condition: _cell_summary(selected, condition, threshold)
                          for condition in CONDITIONS}
            active = conditions["bounded-active"]["all_active_at_or_above_threshold"]
            controls = (conditions["source-off"]["all_controls_below_threshold"] and
                        conditions["arm-only"]["all_controls_below_threshold"])
            cell_results[f"{receiver}@{position}"] = {
                "receiver_alias": receiver,
                "receiver_position": position,
                "result": "PASS" if active and controls else "FAIL",
                "conditions": conditions,
                "all_four_active_detected": active,
                "all_eight_controls_below_threshold": controls,
                "pooled": False,
            }

    acquisition_integrity_gate = _acquisition_integrity_status(len(captured), per_capture)
    acquisition_complete = (acquisition_integrity_gate == "PASS" and not structural_errors)
    source_event_gate = _per_capture_gate_status(
        len(captured), per_capture, "source_event_eligibility")
    runner_execution_gate = _per_capture_gate_status(
        len(captured), per_capture, "runner_row_result")
    source_events_complete = source_event_gate == "PASS"
    runner_rows_complete = runner_execution_gate == "PASS"
    confirmation_complete = (len(confirmations) == BLOCK_COUNT and not confirmation_errors and
                             all(row.get("position_confirmation") == "PASS" for row in per_capture
                                 if row.get("result") != "NOT-RUN"))
    resource_complete = (not structural_errors and
                         run.get("active_event_count_reserved", 0) <= ACTIVE_EVENT_COUNT and
                         run.get("commanded_duration_ms_reserved", 0) <= COMMAND_DURATION_CAP_MS)
    complete = (preinstall_off_valid and acquisition_complete and source_events_complete and
                runner_rows_complete and
                confirmation_complete and resource_complete)
    score_gate = _score_gate(cell_results, complete)
    restoration_gate = _restoration_error_status(run, restoration_valid)
    if not restoration_valid and run.get("restoration_result") == "NOT-REQUIRED_NO-FLASH":
        restoration_gate = "NOT-REQUIRED_NO-FLASH"
    source_association = score_gate if complete else "INCONCLUSIVE"
    campaign_result = _campaign_disposition(
        acquisition_gate=acquisition_integrity_gate,
        source_gate=source_event_gate,
        runner_gate=runner_execution_gate,
        restoration_gate=restoration_gate,
        restoration_valid=restoration_valid,
        structural_errors=structural_errors,
        confirmation_errors=confirmation_errors,
        preinstall_off_valid=preinstall_off_valid,
        complete=complete,
        score_gate=score_gate)

    position_cell_capture_counts = {
        f"{receiver}@{position}": {
            "capture_count": sum(row.get("receiver_alias") == receiver and
                                 row.get("receiver_position") == position and
                                 row.get("result") != "NOT-RUN" for row in per_capture),
            "condition_counts": {
                condition: sum(row.get("receiver_alias") == receiver and
                               row.get("receiver_position") == position and
                               row.get("condition") == condition and
                               row.get("result") != "NOT-RUN" for row in per_capture)
                for condition in CONDITIONS},
            "active_threshold_hits": sum(
                row.get("receiver_alias") == receiver and row.get("receiver_position") == position and
                row.get("condition") == "bounded-active" and row.get("above_fixed_threshold") is True
                for row in per_capture),
        }
        for receiver in RECEIVERS for position in POSITIONS
    }
    analysis: dict[str, Any] = {
        "schema": ANALYSIS_SCHEMA,
        "result": campaign_result,
        "claim_class": "DERIVED-PHYSICAL-RELATIVE-CODE-DOMAIN-CROSSOVER",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "preregistration_file": crossover_plan._relative(plan_path),
        "preregistration_sha256": plan_hash,
        "position_geometry_sha256": plan["position_geometry_sha256"],
        "source_setup_sha256": plan["source_setup_sha256"],
        "position_effect_scope": STATION_BUNDLE_SCOPE,
        "station_outcomes_are_pure_translation": False,
        "run_file": crossover_plan._relative(run_path),
        "run_sha256": crossover_plan._sha256(run_path.read_bytes()),
        "fixed_threshold": threshold,
        "fixed_detector": {
            "statistic": "absolute Pearson correlation",
            "rows_scored": "0..30",
            "row_mapping": "row 0 to chip 0; no alignment search",
            "row_31": "guard only; excluded",
            "same_detector_all_conditions": True,
            "threshold_changed": False,
        },
        "acquisition_integrity": acquisition_integrity_gate,
        "source_event_eligibility": source_event_gate,
        "runner_execution_gate": runner_execution_gate,
        "position_confirmation_gate": "PASS" if confirmation_complete else (
            "FAIL" if confirmation_errors else "INCOMPLETE"),
        "preinstall_identity_off_gate": "PASS" if preinstall_off_valid else "FAIL",
        "resource_gate": "PASS" if resource_complete else "FAIL",
        "scientific_score_gate": score_gate,
        "source_association": source_association,
        "restoration_gate": restoration_gate,
        "restoration_file": crossover_plan._relative(restoration_path),
        "restoration_sha256": crossover_plan._sha256(restoration_path.read_bytes())
        if restoration_path.is_file() else None,
        "restoration": restoration,
        "actual_start_attempts_from_source_state": actual_active_starts,
        "cell_results": cell_results,
        "position_cell_capture_counts_descriptive_only": position_cell_capture_counts,
        "endpoint_occupancy_descriptive_only": {
            "disposition": "SIGNED9-RANGE-BOUNDARY-ONLY-DESCRIPTIVE",
            "decoder_api": "decode_endpoint_occupancy",
            "endpoint_values": [-256, 255],
            "decode_interpretation": (
                "signed-10 two's-complement byte decoder; -256/+255 are signed-9-range "
                "boundaries under this decode, not physical estimator extrema"),
            "physical_scale": "UNRESOLVED",
            "changes_fixed_score_or_campaign_disposition": False,
            "errors": endpoint_errors,
            "per_capture": endpoint_rows,
        },
        "per_capture": per_capture,
        "errors": {
            "preinstall_identity_off": [preinstall_off_error] if preinstall_off_error else [],
            "position_confirmation": confirmation_errors,
            "structure_or_resource": structural_errors,
        },
        "interpretation_limits": [
            "A PASS is fixed code-domain association for these two receiver units and two station bundles only; station effects combine location/bearing, receiver orientation, receiver cable route/fixation, and local environment, not pure translation.",
            "Endpoint counts at signed-9-range boundaries are descriptive and never enter the score gate.",
            "The signed-10 decoder's -256/+255 values identify signed-9-range boundaries; their physical estimator scale is unresolved.",
            "The 0.80 detector threshold is a synthetic-method gate, not a physical false-alarm calibration.",
            "The run does not measure absolute RF power, RF frequency accuracy, RF edges, or sample rate.",
            "Host command timing does not establish a shared RF/sample clock.",
        ],
    }
    _write_json(target, analysis, exclusive=True)
    return analysis


def _reference_replay(plan_path: Path, run_path: Path,
                      analysis_path: Path) -> dict[str, Any]:
    command = [sys.executable, str(VERIFIER_TOOL), "--plan", str(plan_path),
               "--run", str(run_path), "--analysis", str(analysis_path)]
    try:
        completed = subprocess.run(command, cwd=ROOT, capture_output=True,
                                   text=True, timeout=180, check=False)
        report = json.loads(completed.stdout)
        if not isinstance(report, dict):
            raise ValueError("independent verifier output is not a JSON object")
        if completed.returncode != 0 and report.get("result") == "PASS":
            report["result"] = "FAIL"
            report.setdefault("errors", []).append("verifier exit status disagrees with report")
        return report
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError, ValueError) as exc:
        return {"schema": "sdr8266-raw32-longcode-crossover-score-replay/2",
                "result": "FAIL", "errors": [{"type": type(exc).__name__, "message": str(exc)}]}


def _reference_summary(report: dict[str, Any]) -> dict[str, Any]:
    keys = ("schema", "result", "verification_scope", "position_effect_scope",
            "position_geometry_sha256", "source_setup_sha256",
            "station_outcomes_are_pure_translation", "not_revalidated_by_this_verifier",
            "campaign_gate_relationship", "plan_sha256", "run_sha256", "analysis_sha256",
            "captures_replayed", "captures_missing_or_unrun", "errors", "verifier_source_sha256")
    return {key: report.get(key) for key in keys if key in report}


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = analyze(args.plan, args.run, output_path=args.output)
    plan_path = crossover_plan._repo_path(args.plan, "crossover preregistration")
    run_path = crossover_plan._repo_path(args.run, "crossover run receipt")
    analysis_path = (crossover_plan._repo_path(args.output, "crossover analysis output")
                     if args.output else run_path.parent / "analysis.json")
    reference = _reference_replay(plan_path, run_path, analysis_path)
    result["independent_reference_replay"] = _reference_summary(reference)
    if reference.get("result") != "PASS":
        if reference.get("result") == "FAIL":
            result["result"] = "FAIL"
        elif result.get("result") == "PASS":
            result["result"] = "INCONCLUSIVE"
        if result.get("source_association") == "PASS":
            result["source_association"] = "INCONCLUSIVE"
    with analysis_path.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(result, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print(json.dumps({"result": result["result"],
                      "scientific_score_gate": result["scientific_score_gate"],
                      "independent_reference_replay": result[
                          "independent_reference_replay"]["result"],
                      "cell_results": result["cell_results"]}, indent=2, sort_keys=True))
    return 0 if result["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
