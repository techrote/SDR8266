"""Offline verification and fixed scoring of completed source-association sessions."""

from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .iqest_source_association import (
    PLAN_SHA256,
    capture_code_power,
    score_off_on_off_blocks,
    validate_source_control_record,
)
from .iqest_raw_replay import capture_cycle_span_from_wire
from .iqest_source_association_capture import _validate_preflight
from freeze_iqest_source_association_host import FREEZE_PATH, verify_freeze as verify_host_source_freeze


def _hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def _json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path.name} is not a JSON object")
    return value


def _safe_name(value: Any, field: str) -> str:
    if (not isinstance(value, str) or not value or Path(value).name != value
            or "/" in value or "\\" in value):
        raise ValueError(f"{field} must be a safe adjacent filename")
    return value


def _source_freeze_errors(session: dict[str, Any], session_dir: Path) -> list[dict[str, str]]:
    """Check the source-freeze copy and the pre-serial verification record."""
    errors: list[dict[str, str]] = []
    try:
        name = _safe_name(session.get("host_source_freeze_file"), "host source freeze")
        path = session_dir / name
        raw = path.read_bytes()
        digest = _hash(raw)
        if digest != session.get("host_source_freeze_sha256"):
            raise ValueError("copied source-freeze hash differs from the session manifest")
        freeze = json.loads(raw)
        validation = session.get("host_source_freeze_validation")
        if (not isinstance(freeze, dict)
                or freeze.get("schema") != "sdr8266-iqest-source-association-host-freeze-v1"
                or freeze.get("result") != "PASS"):
            raise ValueError("session source-freeze receipt is not a passing R5 freeze")
        if (not isinstance(validation, dict)
                or validation.get("result") != "PASS"
                or validation.get("schema") != freeze.get("schema")
                or validation.get("freeze_sha256") != digest
                or validation.get("source_commit") != freeze.get("source_commit")
                or validation.get("plan_sha256") != PLAN_SHA256
                or validation.get("source_worktree_clean") is not True
                or not isinstance(validation.get("current_commit"), str)
                or not isinstance(validation.get("current_tree"), str)
                or validation.get("qualified_head_verified") is not True
                or validation.get("qualified_head_sha") != validation.get("current_commit")):
            raise ValueError("session lacks a successful source-clean qualified-head source-freeze verification")
        repo_root = Path(__file__).resolve().parents[2]
        current_validation = verify_host_source_freeze(
            repo_root, repo_root / FREEZE_PATH, str(validation["qualified_head_sha"])
        )
        for field in ("freeze_sha256", "source_commit", "current_commit", "current_tree",
                      "qualified_head_sha", "plan_sha256"):
            expected = (digest if field == "freeze_sha256"
                        else validation.get(field))
            if current_validation.get(field) != expected:
                raise ValueError(
                    f"current checkout source-freeze verification differs from the captured record: {field}"
                )
    except Exception as exc:
        errors.append({"error": f"host source freeze integrity failed: {type(exc).__name__}: {exc}"})
    return errors


def _plan_rows(plan: dict[str, Any]) -> list[dict[str, Any]]:
    blocks = plan.get("schedule")
    if not isinstance(blocks, list) or len(blocks) != 24:
        raise ValueError("frozen plan must contain exactly 24 randomized blocks")
    flat: list[dict[str, Any]] = []
    active = 0
    sham = 0
    sequence = 0
    for block in blocks:
        if not isinstance(block, dict):
            raise ValueError("frozen schedule contains a non-object block")
        kind = block.get("kind")
        slots = ["off-before", "on", "off-after"] if kind == "active" else [
            "off-before", "sham-center", "off-after",
        ] if kind == "sham" else []
        if not slots or not isinstance(block.get("captures"), list) or len(block["captures"]) != 3:
            raise ValueError("frozen block lacks its exact three capture slots")
        if kind == "active":
            active += 1
        else:
            sham += 1
        for expected_slot, capture in zip(slots, block["captures"], strict=True):
            sequence += 1
            if (not isinstance(capture, dict)
                    or capture.get("slot") != expected_slot
                    or capture.get("capture_id") != f"{block['block_id']}-{expected_slot}"):
                raise ValueError("frozen capture ID/slot differs from the planned block")
            flat.append({
                "sequence": sequence,
                "capture_id": capture["capture_id"],
                "block_id": block["block_id"],
                "block_kind": kind,
                "slot": expected_slot,
            })
    if (active != 12 or sham != 12 or sequence != 72):
        raise ValueError("frozen plan must contain 12 active, 12 sham and 72 total capture rows")
    return flat


def _session_completion_errors(session: dict[str, Any]) -> list[dict[str, Any]]:
    """Require the session's explicit completion, no-failure and final off gates."""
    errors: list[dict[str, Any]] = []
    postrun = session.get("runtime_postrun")
    if not (isinstance(postrun, dict)
            and postrun.get("Board A_radio_off") is True
            and postrun.get("Board B_radio_off") is True
            and postrun.get("Board C_radio_off") is True):
        errors.append({
            "error": "session lacks positive final radio-off verification for all three boards",
            "runtime_postrun": postrun,
        })
    if session.get("failure") is not None:
        errors.append({"error": "capture session records a failure",
                       "failure": session.get("failure")})
    if session.get("completed_captures") != 72:
        errors.append({
            "error": "session completed_captures does not equal the frozen 72-row plan",
            "observed": session.get("completed_captures"),
        })
    if session.get("result") != "CAPTURE_COMPLETE_REQUIRES_OFFLINE_FINALIZATION_AND_RESTORATION":
        errors.append({
            "error": "capture session does not carry the complete-session disposition",
            "observed": session.get("result"),
        })
    return errors


def _capture_span_matches_control(capture: dict[str, Any], capture_path: Path) -> bool:
    control = capture.get("source_association_control")
    measurements = capture.get("measurements")
    if not isinstance(control, dict) or not isinstance(measurements, dict):
        return False
    try:
        wire_name = _safe_name(capture.get("raw_wire_file"), "raw wire")
        wire = (capture_path.parent / wire_name).read_bytes()
        begin_line = capture.get("rx_begin_line")
        if not isinstance(begin_line, str) or not begin_line.startswith("RX_BEGIN_RAWREG "):
            return False
        derived = capture_cycle_span_from_wire(
            wire,
            begin_line.encode("ascii"),
            str(capture.get("raw_wire_sha256", "")),
            expected_samples=64,
            expected_cpu_mhz=160,
            require_accept_timing=True,
        )
        derived_span = derived["capture_duration_s_from_cycles"]
        measured_span = measurements.get("capture_duration_s_from_cycles")
        control_span = control.get("receiver_capture_span_s_from_cycles")
        spans_match = all(
            not isinstance(value, bool)
            and isinstance(value, (int, float))
            and math.isfinite(value)
            and math.isclose(value, derived_span, rel_tol=0.0, abs_tol=1e-15)
            for value in (measured_span, control_span)
        )
        accept_span = derived["command_accept_to_first_iq_s_from_cycles"]
        accept_spans_match = all(
            not isinstance(value, bool)
            and isinstance(value, (int, float))
            and math.isfinite(value)
            and math.isclose(value, accept_span, rel_tol=0.0, abs_tol=1e-15)
            for value in (
                measurements.get("command_accept_to_first_iq_s_from_cycles"),
                control.get("receiver_command_accept_to_first_iq_s_from_cycles"),
            )
        )
        return (
            spans_match
            and accept_spans_match
            and measurements.get("cycle_counter_cpu_mhz") == derived["cycle_counter_cpu_mhz"]
            and measurements.get("cycle_counter_u32") == derived["cycle_counter_u32"]
            and measurements.get("intervals_invalid") == 0
            and control.get("receiver_capture_cycle_counter_cpu_mhz")
            == derived["cycle_counter_cpu_mhz"]
            and control.get("receiver_capture_cycle_counter_u32")
            == derived["cycle_counter_u32"]
            and control.get("receiver_capture_cycle_interval_count")
            == derived["cycle_interval_count"]
            and control.get("receiver_capture_invalid_cycle_intervals") == 0
            and measurements.get("capture_begin_received_monotonic_ns")
            == control.get("receiver_capture_begin_received_monotonic_ns")
            and measurements.get("command_accept_cycle_counter_u32")
            == derived["command_accept_cycle_counter_u32"]
            and measurements.get("first_iq_cycle_counter_u32")
            == derived["first_iq_cycle_counter_u32"]
            and measurements.get("command_accept_to_first_iq_cycles")
            == derived["command_accept_to_first_iq_cycles"]
            and control.get("receiver_command_accept_cycle_counter_u32")
            == derived["command_accept_cycle_counter_u32"]
            and control.get("receiver_first_iq_cycle_counter_u32")
            == derived["first_iq_cycle_counter_u32"]
            and control.get("receiver_command_accept_to_first_iq_cycles")
            == derived["command_accept_to_first_iq_cycles"]
        )
    except (OSError, UnicodeEncodeError, ValueError, TypeError):
        return False


def finalize_session(session_path: Path, plan_path: Path) -> dict[str, Any]:
    session_path = session_path.resolve()
    session_dir = session_path.parent
    session = _json(session_path)
    plan_raw = plan_path.resolve().read_bytes()
    plan_sha256 = _hash(plan_raw)
    plan = json.loads(plan_raw)
    if (plan_sha256 != PLAN_SHA256
            or session.get("schema") != "sdr8266-iqest-source-association-session-v1"
            or session.get("plan_sha256") != plan_sha256
            or plan.get("schema") != "sdr8266-iqest-source-association-plan-v1"):
        raise ValueError("session or plan does not match the pinned source-association method")
    expected_ports = {str(k): str(v).upper()
                      for k, v in (session.get("ports_by_board") or {}).items()}
    if set(expected_ports) != {"Board A", "Board B", "Board C"}:
        raise ValueError("session lacks the fixed three-board port-role map")
    preflight_name = _safe_name(session.get("runtime_preflight_file"), "runtime preflight")
    preflight_path = session_dir / preflight_name
    _preflight, preflight_sha256 = _validate_preflight(preflight_path, expected_ports)
    if preflight_sha256 != session.get("runtime_preflight_sha256"):
        raise ValueError("runtime preflight receipt hash differs from the capture-session manifest")
    expected_rows = _plan_rows(plan)
    recorded_rows = session.get("rows")
    input_errors: list[dict[str, Any]] = _source_freeze_errors(session, session_dir)
    if not isinstance(recorded_rows, list):
        recorded_rows = []
        input_errors.append({"error": "session rows field is missing"})
    if len(recorded_rows) != len(expected_rows):
        input_errors.append({
            "error": "capture row count differs from the frozen 72-row schedule",
            "observed": len(recorded_rows), "expected": len(expected_rows),
        })

    bound: dict[str, dict[str, Any]] = {}
    acquisition_errors: list[dict[str, Any]] = []
    source_errors: list[dict[str, Any]] = []
    for index, expected in enumerate(expected_rows):
        if index >= len(recorded_rows):
            break
        row = recorded_rows[index]
        label = expected["capture_id"]
        if not isinstance(row, dict):
            input_errors.append({"capture_id": label, "error": "manifest row is not an object"})
            continue
        if any(row.get(key) != expected[key] for key in (
                "sequence", "capture_id", "block_id", "block_kind", "slot")):
            input_errors.append({"capture_id": label, "error": "manifest row order/assignment differs from the plan"})
            continue
        try:
            capture_name = _safe_name(row.get("capture_receipt_file"), "capture receipt")
            replay_name = _safe_name(row.get("independent_replay_file"), "independent replay")
            capture_path = session_dir / capture_name
            replay_path = session_dir / replay_name
            capture_digest = _hash(capture_path.read_bytes())
            replay_digest = _hash(replay_path.read_bytes())
            if capture_digest != row.get("capture_receipt_sha256"):
                raise ValueError("capture receipt hash differs from the session manifest")
            if replay_digest != row.get("independent_replay_sha256"):
                raise ValueError("independent replay hash differs from the session manifest")
            power = capture_code_power(capture_path, replay_path, expected_ports["Board C"])
            capture = _json(capture_path)
            replay = _json(replay_path)
            if (capture.get("result") != "PASS"
                    or capture.get("acquisition_integrity") != "PASS"
                    or replay.get("result") != "PASS"
                    or replay.get("capture_time_offline_agreement") is not True):
                raise ValueError("capture and independent replay gates did not pass")
            if not _capture_span_matches_control(capture, capture_path):
                raise ValueError(
                    "receiver CCOUNT span or endpoints do not match independent saved-wire derivation"
                )
            bound[label] = {
                **expected,
                "power_code2": power["mean_i16_code_power"],
                "capture_receipt_file": capture_name,
                "capture_receipt_sha256": capture_digest,
                "independent_replay_file": replay_name,
                "independent_replay_sha256": replay_digest,
                "raw_wire_sha256": power["raw_wire_sha256"],
                "complex_sha256": power["complex_sha256"],
                "flash_receipt_sha256": power["flash_receipt_sha256"],
            }
        except Exception as exc:
            acquisition_errors.append({
                "capture_id": label,
                "type": type(exc).__name__,
                "error": str(exc),
            })
            capture_path = session_dir / str(row.get("capture_receipt_file", ""))
            capture = None
            if capture_path.is_file():
                try:
                    capture = _json(capture_path)
                except Exception:
                    capture = None

        if isinstance(capture, dict):
            control = capture.get("source_association_control")
            if not isinstance(control, dict):
                source_errors.append({"capture_id": label, "error": "capture lacks source-control record"})
            else:
                validation = validate_source_control_record(
                    control,
                    expected_source_port=expected_ports["Board B"],
                    expected_session_id=str(session.get("session_id", "")),
                    expected_plan_sha256=plan_sha256,
                    expected_preflight_sha256=preflight_sha256,
                    expected_capture_id=expected["capture_id"],
                    expected_block_id=expected["block_id"],
                    expected_block_kind=expected["block_kind"],
                    expected_slot=expected["slot"],
                )
                if validation["result"] != "PASS":
                    source_errors.append({
                        "capture_id": label,
                        "errors": validation["errors"],
                    })

    result_receipt: dict[str, Any] = {
        "schema": "sdr8266-iqest-source-association-result-v1",
        "claim_class": "CONTROLLED-SOURCE-ASSOCIATION-IN-ESTIMATOR-CODE",
        "created_utc": _utc(),
        "result": "INCONCLUSIVE",
        "result_scope": "SCIENTIFIC_GATES_ONLY",
        "scientific_result": "NOT-RUN",
        "experiment_closeout": "PENDING_RESTORATION_AND_FINAL_RADIO_OFF",
        "restoration_integrity": "NOT-RUN",
        "final_radio_off": "NOT-RUN",
        "plan_sha256": plan_sha256,
        "host_source_freeze_file": session.get("host_source_freeze_file"),
        "host_source_freeze_sha256": session.get("host_source_freeze_sha256"),
        "host_source_freeze_validation": session.get("host_source_freeze_validation"),
        "qualified_host_head": (session.get("host_source_freeze_validation") or {}).get(
            "qualified_head_sha"),
        "session_file": session_path.name,
        "session_sha256": _hash(session_path.read_bytes()),
        "session_id": session.get("session_id"),
        "acquisition_integrity": "PASS" if not acquisition_errors and len(bound) == 72 else "FAIL",
        "source_state_integrity": "PASS" if not source_errors and len(bound) == 72 else "FAIL",
        "input_errors": input_errors,
        "acquisition_errors": acquisition_errors,
        "source_state_errors": source_errors,
        "capture_rows": [bound[key] for key in [row["capture_id"] for row in expected_rows]
                         if key in bound],
        "scope": plan.get("scope"),
    }
    input_errors.extend(_session_completion_errors(session))
    # Refresh the receipt fields after adding final session-level gates.
    result_receipt["input_errors"] = input_errors
    if input_errors or acquisition_errors or source_errors or len(bound) != 72:
        result_receipt["reason"] = "Operational evidence is incomplete; the frozen scientific gate was not run."
        return result_receipt

    active_blocks: list[dict[str, float]] = []
    sham_blocks: list[dict[str, float]] = []
    for block in plan["schedule"]:
        captures = {row["slot"]: bound[row["capture_id"]]
                    for row in block["captures"]}
        before = captures["off-before"]["power_code2"]
        after = captures["off-after"]["power_code2"]
        middle_slot = "on" if block["kind"] == "active" else "sham-center"
        middle = captures[middle_slot]["power_code2"]
        target = active_blocks if block["kind"] == "active" else sham_blocks
        target.append({
            "off_before_code_power": before,
            "middle_code_power": middle,
            "off_after_code_power": after,
        })
    score = score_off_on_off_blocks(
        active_blocks,
        sham_blocks=sham_blocks,
        acquisition_integrity="PASS",
        source_state_integrity="PASS",
    )
    result_receipt.update(score)
    result_receipt.update({
        "result_scope": "SCIENTIFIC_GATES_ONLY",
        "experiment_closeout": "PENDING_RESTORATION_AND_FINAL_RADIO_OFF",
        "restoration_integrity": "NOT-RUN",
        "final_radio_off": "NOT-RUN",
    })
    result_receipt["capture_rows"] = [bound[row["capture_id"]] for row in expected_rows]
    result_receipt["active_blocks"] = active_blocks
    result_receipt["sham_blocks"] = sham_blocks
    return result_receipt


def write_final_result(session_path: Path, plan_path: Path, output_path: Path) -> dict[str, Any]:
    output_path = output_path.resolve()
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite existing final result {output_path.name}")
    result = finalize_session(session_path, plan_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    return result
