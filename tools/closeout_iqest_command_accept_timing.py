#!/usr/bin/env python3
"""Bind a stopped command-accept session to its verified restoration."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import timedelta, datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "python"))

from tools import (finalize_iqest_command_accept_timing as finalizer,
                   qualify_iqest_command_accept_timing as qualification)  # noqa: E402


STOPPED_RESULTS = {"FAIL", "INCONCLUSIVE"}
RESTORE_TO_STATE_MAX_AGE = timedelta(minutes=10)


def _stopped_session_problems(session: dict[str, Any], plan: dict[str, Any],
                              plan_hash: str) -> list[str]:
    problems: list[str] = []
    if (session.get("schema") != qualification.SESSION_SCHEMA
            or session.get("experiment") != plan.get("experiment")
            or session.get("plan_sha256") != plan_hash
            or session.get("result") not in STOPPED_RESULTS
            or session.get("capture_gate_result") != session.get("result")
            or session.get("restoration_result") != "REQUIRED"):
        problems.append("session is not a stopped FAIL/INCONCLUSIVE batch for the frozen plan")
    if session.get("controlled_tx_commanded") is not False:
        problems.append("stopped source-off session does not prove controlled TX was not commanded")
    rows = session.get("captures")
    maximum = plan.get("receiver_profile", {}).get("captures")
    if (not isinstance(rows, list) or not rows or type(maximum) is not int
            or len(rows) > maximum):
        problems.append("stopped session does not contain a valid nonempty partial capture list")
        return problems
    for index, row in enumerate(rows, start=1):
        if not isinstance(row, dict) or row.get("capture_id") != f"capture-{index:02d}":
            problems.append("stopped session capture rows are not sequential")
            break
        expected = "PASS" if index < len(rows) else session.get("result")
        if row.get("result") != expected:
            problems.append("stopped session does not stop immediately after its first non-PASS row")
            break
        if (expected in STOPPED_RESULTS
                and (not isinstance(row.get("error"), str) or not row["error"].strip())):
            problems.append("stopped capture row lacks its original error")
            break
    return problems


def _validate_stopped_rows(session: dict[str, Any], directory: Path) -> list[dict[str, Any]]:
    rows = session["captures"]
    checked: list[dict[str, Any]] = []
    for row in rows:
        capture_artifact = row.get("capture_artifact")
        capture_path: Path | None = None
        capture: dict[str, Any] | None = None
        if capture_artifact is not None:
            if not isinstance(capture_artifact, dict):
                raise ValueError(f"{row['capture_id']} capture artifact record is invalid")
            capture_path = finalizer._safe_child(
                directory, capture_artifact.get("file"), f"{row['capture_id']} capture receipt")
            capture_hash = finalizer._sha256(capture_path)
            if capture_hash != capture_artifact.get("sha256"):
                raise ValueError(f"{row['capture_id']} capture receipt hash is invalid")
            capture = finalizer._load_object(capture_path, f"{row['capture_id']} capture receipt")
        elif row["result"] == "PASS":
            raise ValueError(f"{row['capture_id']} passing row lacks its capture receipt")

        replay_hash: str | None = None
        wire_hash: str | None = None
        if row["result"] == "PASS":
            replay_artifact = row.get("replay_artifact")
            if not isinstance(replay_artifact, dict) or capture is None:
                raise ValueError(f"{row['capture_id']} passing row lacks capture/replay evidence")
            replay_path = finalizer._safe_child(
                directory, replay_artifact.get("file"), f"{row['capture_id']} replay")
            replay_hash = finalizer._sha256(replay_path)
            if replay_hash != replay_artifact.get("sha256"):
                raise ValueError(f"{row['capture_id']} replay receipt hash is invalid")
            replay = finalizer._load_object(replay_path, f"{row['capture_id']} replay")
            gate_problems = qualification._capture_gate_problems(capture, replay)
            if gate_problems:
                raise ValueError(f"{row['capture_id']} fixed gates fail: {gate_problems}")

        if capture is not None and capture.get("raw_wire_file"):
            wire_path = finalizer._safe_child(
                directory, capture.get("raw_wire_file"), f"{row['capture_id']} raw wire")
            wire_hash = finalizer._sha256(wire_path)
            if not finalizer._sha256_matches(wire_path, capture.get("raw_wire_sha256")):
                raise ValueError(f"{row['capture_id']} raw wire hash differs from capture receipt")
        if row["result"] == "PASS" and wire_hash is None:
            raise ValueError(f"{row['capture_id']} passing row lacks saved raw wire")

        record: dict[str, Any] = {
            "capture_id": row["capture_id"],
            "result": row["result"],
            "error": row.get("error"),
            "capture_receipt_sha256": finalizer._sha256(capture_path) if capture_path else None,
            "raw_wire_sha256": wire_hash,
            "replay_receipt_sha256": replay_hash,
        }
        checked.append(record)
    return checked


def closeout(session_path: Path, restoration_path: Path, restored_state_path: Path,
             candidate_role_preflight_path: Path,
             output_path: Path) -> dict[str, Any]:
    session_path = finalizer._repo_file(session_path, "capture session receipt")
    restoration_path = finalizer._repo_file(restoration_path, "Board C restoration receipt")
    restored_state_path = finalizer._repo_file(restored_state_path, "final all-board state receipt")
    output_path = output_path.resolve()
    if output_path.parent != session_path.parent:
        raise ValueError("closeout must be saved beside the session receipt")
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite {output_path}")

    session = finalizer._load_object(session_path, "capture session receipt")
    plan, plan_hash = qualification._validate_plan()
    problems = _stopped_session_problems(session, plan, plan_hash)
    if problems:
        raise ValueError("; ".join(problems))

    ports = session.get("ports_by_board")
    if (not isinstance(ports, dict) or set(ports) != {"Board A", "Board B", "Board C"}
            or len(set(ports.values())) != 3
            or any(not isinstance(value, str) or finalizer.PORT_RE.fullmatch(value) is None
                   for value in ports.values())):
        raise ValueError("session lacks an explicit unique Board A/B/C port map")

    flash_record = session.get("candidate_flash_receipt_copy")
    if not isinstance(flash_record, dict):
        raise ValueError("session lacks its saved candidate flash receipt")
    flash_path = finalizer._safe_child(
        session_path.parent, flash_record.get("file"), "saved candidate flash receipt")
    flash_hash = finalizer._sha256(flash_path)
    if (flash_hash != session.get("candidate_flash_receipt_sha256")
            or flash_hash != flash_record.get("sha256")):
        raise ValueError("saved candidate flash receipt hash does not match the session")
    flash = finalizer._load_object(flash_path, "saved candidate flash receipt")
    restoration = finalizer._load_object(restoration_path, "Board C restoration receipt")

    build_name = session.get("build_receipt_file")
    if not isinstance(build_name, str) or Path(build_name).is_absolute():
        raise ValueError("candidate build receipt path is not repository-relative")
    build_path = finalizer._repo_file(ROOT / build_name, "candidate build receipt")
    build_hash = finalizer._sha256(build_path)
    build = finalizer._load_object(build_path, "candidate build receipt")
    image = build.get("image")
    if (build_hash != session.get("build_receipt_sha256")
            or build.get("schema") != "sdr8266-iqest-raw-register-build-v1"
            or build.get("result") != "PASS"
            or build.get("environment") != "rxrawreg160accept"
            or build.get("cpu_mhz") != 160
            or build.get("firmware_version") != "0.2.2-rawreg"
            or not isinstance(image, dict)
            or image.get("sha256") != session.get("candidate_image_sha256")
            or image.get("bytes") != session.get("candidate_image_bytes")
            or flash.get("result") != "PASS"
            or flash.get("firmware_version") != "0.2.2-rawreg"
            or flash.get("image_sha256") != session.get("candidate_image_sha256")
            or flash.get("image_bytes") != session.get("candidate_image_bytes")
            or flash.get("build_receipt_sha256") != build_hash
            or flash.get("readback_sha256") != flash.get("image_sha256")
            or flash.get("port") != ports["Board C"]):
        raise ValueError("candidate build/flash provenance does not match the stopped session")

    pre = session.get("pre_capture_preflight", {})
    pre_path = finalizer._safe_child(session_path.parent, pre.get("file"), "pre-capture preflight")
    pre_value = finalizer._load_object(pre_path, "pre-capture preflight")
    if (finalizer._sha256(pre_path) != pre.get("sha256") or pre.get("result") != "PASS"
            or pre.get("problems") or qualification._check_preflight(pre_value, ports)):
        raise ValueError("pre-capture A/B/C identity/off receipt is not hash-valid PASS")

    state = session.get("finalization", {})
    post_path = finalizer._safe_child(
        session_path.parent, state.get("candidate_preflight_file"), "post-capture preflight")
    post_value = finalizer._load_object(post_path, "post-capture preflight")
    if (state.get("candidate_preflight") != "PASS"
            or state.get("receiver_disarm") != "PASS"
            or state.get("receiver_disarm_radio_off") is not True
            or finalizer._sha256(post_path) != state.get("candidate_preflight_sha256")
            or state.get("candidate_preflight_problems")
            or qualification._check_preflight(post_value, ports)):
        raise ValueError("post-capture disarm/all-board-off receipt is not hash-valid PASS")

    checked_rows = _validate_stopped_rows(session, session_path.parent)
    _, candidate_role_preflight_hash = finalizer._validate_candidate_role_preflight(
        candidate_role_preflight_path, restoration, session, ports)
    restore_problems = finalizer._check_restoration_identity(
        restoration, session, ports, flash,
        {"candidate_role_preflight_sha256": candidate_role_preflight_hash})
    restore_problems.extend(finalizer._check_restore_source_off(restoration, ports))
    if restore_problems:
        raise ValueError(f"Board C restoration/source-off gate failed: {restore_problems}")

    restored_state = finalizer._load_object(restored_state_path, "final all-board state receipt")
    restored_at = finalizer._parse_timestamp(restoration.get("completed_utc"), "restoration receipt")
    observed_at = finalizer._parse_timestamp(restored_state.get("completed_utc"), "final all-board state receipt")
    if (observed_at < restored_at
            or observed_at - restored_at > RESTORE_TO_STATE_MAX_AGE
            or finalizer._check_restored_state(restored_state, ports, restoration, now=observed_at)):
        raise ValueError("final all-board identity/off receipt did not promptly follow restoration")

    created = datetime.now(timezone.utc)
    result = {
        "schema": "sdr8266-iqest-command-accept-timing-closeout-v1",
        "claim_class": "PHYSICAL-STOPPED-SESSION-RESTORATION-CLOSEOUT",
        "experiment": session["experiment"],
        "closeout_result": "PASS",
        "session_result": session["result"],
        "capture_gate_result": session["capture_gate_result"],
        "created_utc": created.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "session_file": session_path.name,
        "session_sha256": finalizer._sha256(session_path),
        "plan_file": session["plan_file"],
        "plan_sha256": plan_hash,
        "candidate_build_receipt_file": build_name,
        "candidate_build_receipt_sha256": build_hash,
        "candidate_image_sha256": session["candidate_image_sha256"],
        "capture_rows": checked_rows,
        "attempted_capture_count": len(checked_rows),
        "controlled_tx_commanded": False,
        "restoration_result": "PASS",
        "restoration_receipt_file": restoration_path.relative_to(ROOT).as_posix(),
        "restoration_receipt_sha256": finalizer._sha256(restoration_path),
        "candidate_role_preflight_file": candidate_role_preflight_path.resolve().relative_to(ROOT).as_posix(),
        "candidate_role_preflight_sha256": candidate_role_preflight_hash,
        "final_all_board_state_file": restored_state_path.relative_to(ROOT).as_posix(),
        "final_all_board_state_sha256": finalizer._sha256(restored_state_path),
        "final_state_observed_utc": restored_state["completed_utc"],
        "current_hardware_state": "NOT_RECHECKED_AFTER_FINAL_RECEIPT",
        "interpretation": (
            "PASS means the stopped session and its restoration/off-state receipts are hash-linked and internally consistent. "
            "It does not change the session outcome to PASS or assert the devices' current state."
        ),
    }
    output_path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", type=Path, required=True)
    parser.add_argument("--restoration", type=Path, required=True)
    parser.add_argument("--restored-state", type=Path, required=True)
    parser.add_argument("--candidate-role-preflight", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = closeout(args.session, args.restoration, args.restored_state,
                          args.candidate_role_preflight, args.output)
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
