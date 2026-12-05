#!/usr/bin/env python3
"""Finalize the one-capture buffered-reader smoke after exact .15 restoration."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "python"))

from tools import (  # noqa: E402
    finalize_iqest_command_accept_timing as parent_finalizer,
    freeze_iqest_source_association_002 as protocol_freeze,
    qualify_iqest_reader_smoke_002 as smoke,
    restore_iqest_raw_candidate_v2 as restore_tool,
)


RESULT_SCHEMA = smoke.RESULT_SCHEMA
RESTORE_SCHEMA = restore_tool.RESTORE_SCHEMA


def _sha256(path: Path) -> str:
    return smoke._sha256(path)


def _load_object(path: Path, label: str) -> dict[str, Any]:
    return smoke._load_object(path, label)


def _repo_file(path: Path, label: str) -> Path:
    resolved = path.resolve()
    if not resolved.is_relative_to(ROOT) or not resolved.is_file():
        raise ValueError(f"{label} must be an existing file inside this repository")
    return resolved


def _safe_child(parent: Path, name: Any, label: str) -> Path:
    if not isinstance(name, str) or Path(name).is_absolute() or ".." in Path(name).parts:
        raise ValueError(f"{label} path is unsafe")
    path = (parent / name).resolve()
    if path.parent != parent.resolve() or not path.is_file():
        raise ValueError(f"{label} is missing or escapes the session directory")
    return path


def _validate_session_envelope(session: dict[str, Any], plan_hash: str) -> None:
    if (session.get("schema") != smoke.SESSION_SCHEMA
            or session.get("experiment") != smoke.EXPERIMENT
            or session.get("plan_file") != smoke.PLAN_PATH.as_posix()
            or session.get("plan_sha256") != plan_hash
            or session.get("result") != "PENDING_RESTORATION"
            or session.get("capture_gate_result") != "PASS"
            or session.get("restoration_result") != "REQUIRED"):
        raise ValueError("session is not a passing one-shot capture awaiting restoration")
    ports = session.get("ports_by_board")
    if (not isinstance(ports, dict) or set(ports) != {"Board A", "Board B", "Board C"}
            or len(set(ports.values())) != 3):
        raise ValueError("session does not contain the exact three-board role map")
    if (session.get("controlled_tx_commanded") is not False
            or session.get("controlled_tx_command_count") != 0
            or session.get("active_tx_start_to_capture_return_gate")
            != "NOT-TESTED; no TX START was issued"):
        raise ValueError("source-off smoke must record no source TX and active 2 s gate NOT-TESTED")
    if session.get("capture_attempt_count") != 1:
        raise ValueError("one-shot smoke must contain exactly one capture attempt")
    rows = session.get("captures")
    if (not isinstance(rows, list) or len(rows) != 1
            or not isinstance(rows[0], dict)
            or rows[0].get("capture_id") != "capture-01"
            or rows[0].get("result") != "PASS"):
        raise ValueError("source-off smoke must contain one PASS capture row and no retries")


def _validate_session(session_path: Path) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    session_path = _repo_file(session_path, "smoke session")
    session = _load_object(session_path, "smoke session")
    plan, plan_hash = smoke._validate_plan()
    smoke._require_committed_freeze()
    _validate_session_envelope(session, plan_hash)
    ports = session.get("ports_by_board")
    if (not isinstance(ports, dict) or set(ports) != {"Board A", "Board B", "Board C"}
            or len(set(ports.values())) != 3):
        raise ValueError("session does not contain the exact three-board role map")
    if (session.get("controlled_tx_commanded") is not False
            or session.get("controlled_tx_command_count") != 0
            or session.get("active_tx_start_to_capture_return_gate")
            != "NOT-TESTED; no TX START was issued"):
        raise ValueError("source-off smoke must record no source TX and active 2 s gate NOT-TESTED")
    if session.get("capture_attempt_count") != 1:
        raise ValueError("one-shot smoke must contain exactly one capture attempt")

    build_path = _repo_file(ROOT / smoke.BUILD_RECEIPT_PATH, "pinned refreshed .2.2 build receipt")
    if (session.get("candidate_build_receipt_file") != smoke.BUILD_RECEIPT_PATH.as_posix()
            or session.get("candidate_build_receipt_sha256") != smoke.BUILD_RECEIPT_SHA256
            or _sha256(build_path) != smoke.BUILD_RECEIPT_SHA256
            or session.get("candidate_image_sha256") != smoke.IMAGE_SHA256
            or session.get("candidate_image_bytes") != 294304):
        raise ValueError("session does not bind the refreshed .2.2 build/image receipt")
    build = protocol_freeze.validate_candidate_build(ROOT)
    if build.get("image_sha256") != smoke.IMAGE_SHA256:
        raise ValueError("source-bound candidate build validation did not pass")

    parent = session_path.parent
    flash_copy = _safe_child(parent, session.get("candidate_flash_receipt_file"), "flash receipt copy")
    baseline_copy = _safe_child(parent, session.get("preflash_baseline_file"), "preflash baseline copy")
    rom_copy = _safe_child(parent, session.get("preflash_rom_identity_file"), "ROM identity copy")
    for path, key in ((flash_copy, "candidate_flash_receipt_sha256"),
                      (baseline_copy, "preflash_baseline_sha256"),
                      (rom_copy, "preflash_rom_identity_sha256")):
        if _sha256(path) != session.get(key):
            raise ValueError(f"saved {key} artifact hash differs from the session")
    chain = smoke._validate_flash_chain(
        ports["Board C"], None, build_path, baseline_copy, rom_copy, flash_copy,
        ports,
    )

    pre_record = session.get("pre_capture_preflight")
    if not isinstance(pre_record, dict):
        raise ValueError("session lacks a pre-capture candidate identity/off receipt")
    pre_path = _safe_child(parent, pre_record.get("file"), "pre-capture candidate preflight")
    pre = _load_object(pre_path, "pre-capture candidate preflight")
    pre_problems = smoke._check_candidate_preflight_018(pre, ports)
    if (_sha256(pre_path) != pre_record.get("sha256")
            or pre.get("result") != "PASS"
            or pre_record.get("result") != "PASS"
            or pre_record.get("problems") or pre_problems
            or session.get("pre_capture_source_off_verified") is not True):
        raise ValueError("pre-capture candidate identity/source-off receipt is not a hash-valid PASS")

    post_record = session.get("post_capture_preflight")
    if not isinstance(post_record, dict):
        raise ValueError("session lacks a post-capture all-board identity/off receipt")
    post_path = _safe_child(parent, post_record.get("file"), "post-capture candidate preflight")
    post = _load_object(post_path, "post-capture candidate preflight")
    post_problems = smoke._check_candidate_preflight_018(post, ports)
    disarm = session.get("receiver_disarm")
    if (_sha256(post_path) != post_record.get("sha256")
            or post.get("result") != "PASS"
            or post_record.get("result") != "PASS"
            or post_record.get("problems") or post_problems
            or not isinstance(disarm, dict)
            or disarm.get("result") != "PASS"
            or disarm.get("sdk_opmode_readback") != "off"):
        raise ValueError("post-capture receiver DISARM and all-board off receipt did not PASS")
    _validate_lifecycle_order(session, chain, pre, post)

    rows = session["captures"]
    row = rows[0]
    if row.get("capture_id") != "capture-01" or row.get("result") != "PASS":
        raise ValueError("the sole source-off capture row did not PASS")
    capture_record = row.get("capture_artifact")
    replay_record = row.get("replay_artifact")
    if not isinstance(capture_record, dict) or not isinstance(replay_record, dict):
        raise ValueError("the sole capture row lacks capture/replay artifact records")
    capture_path = _safe_child(parent, capture_record.get("file"), "capture receipt")
    replay_path = _safe_child(parent, replay_record.get("file"), "independent replay receipt")
    if (_sha256(capture_path) != capture_record.get("sha256")
            or _sha256(replay_path) != replay_record.get("sha256")):
        raise ValueError("capture or independent replay receipt hash differs from the session")
    capture = _load_object(capture_path, "capture receipt")
    replay = _load_object(replay_path, "independent replay receipt")
    timing_gates, capture_problems = smoke._capture_contract_problems(capture, replay)
    if capture_problems or row.get("timing_gates") != timing_gates or row.get("problems"):
        raise ValueError(f"one-shot capture, timing, integrity or replay gate failed: {capture_problems}")
    wire_name = capture.get("raw_wire_file")
    wire_path = _safe_child(parent, wire_name, "raw S26B wire capture")
    if (_sha256(wire_path) != capture.get("raw_wire_sha256")
            or row.get("raw_wire_sha256") != capture.get("raw_wire_sha256")
            or row.get("raw_wire_file") != wire_name):
        raise ValueError("raw wire path or SHA-256 differs across the capture and session records")
    if (replay.get("capture_receipt_sha256") != _sha256(capture_path)
            or replay.get("raw_wire_file") != wire_name
            or replay.get("result") != "PASS"):
        raise ValueError("independent replay is not bound to the exact capture and wire artifact")

    return session, chain["flash"], [{
        "capture_id": "capture-01",
        "capture_receipt_sha256": _sha256(capture_path),
        "replay_receipt_sha256": _sha256(replay_path),
        "raw_wire_sha256": _sha256(wire_path),
        "result": "PASS",
        "timing_gates": timing_gates,
    }]


def _validate_restoration_proof(restore: dict[str, Any], final_state: dict[str, Any],
                                session: dict[str, Any], flash: dict[str, Any],
                                ports: dict[str, str], role_preflight_sha256: str,
                                now: datetime | None = None) -> None:
    context = {"candidate_role_preflight_sha256": role_preflight_sha256}
    restore_problems = parent_finalizer._check_restoration_identity(
        restore, session, ports, flash, context,
    )
    if restore_problems:
        raise ValueError(f"exact Board C .15 restoration proof failed: {restore_problems}")
    off_problems = parent_finalizer._check_restore_source_off(restore, ports)
    if off_problems:
        raise ValueError(f"pre-restoration Board A/B source-off proof failed: {off_problems}")
    state_problems = parent_finalizer._check_restored_state(final_state, ports, restore, now=now)
    if state_problems:
        raise ValueError(f"final A/B/C identity/radio-off proof failed: {state_problems}")


def _validate_rom_continuity(restore: dict[str, Any], session: dict[str, Any],
                             preflash_rom: dict[str, Any]) -> None:
    expected_id = preflash_rom.get("rom_chip_id_sha256")
    if (not isinstance(expected_id, str)
            or restore.get("rom_identity_receipt_sha256")
            != session.get("preflash_rom_identity_sha256")
            or restore.get("rom_chip_id_sha256_expected") != expected_id
            or restore.get("rom_chip_id_sha256_observed") != expected_id
            or restore.get("rom_identity_match") != "PASS"):
        raise ValueError("restoration ROM identity does not match the specimen's preflash ROM receipt")


def _validate_lifecycle_order(session: dict[str, Any], chain: dict[str, Any],
                              candidate_preflight: dict[str, Any],
                              post_capture_preflight: dict[str, Any]) -> None:
    events = [
        ("preflash baseline", chain["baseline"].get("completed_utc")),
        ("Board C ROM identity", chain["rom"].get("completed_utc")),
        ("candidate flash creation", chain["flash"].get("created_utc")),
        ("candidate flash/readback completion", chain["flash"].get("completed_utc")),
        ("post-flash candidate preflight", candidate_preflight.get("completed_utc")),
        ("capture start", session.get("capture_started_utc")),
        ("capture return", session.get("capture_return_utc")),
        ("receiver DISARM completion", session.get("receiver_disarm_completed_utc")),
        ("post-capture all-board preflight", post_capture_preflight.get("completed_utc")),
        ("session completion", session.get("completed_utc")),
    ]
    parsed = [(label, smoke._parse_utc(value, label)) for label, value in events]
    for (left_label, left), (right_label, right) in zip(parsed, parsed[1:]):
        if right < left:
            raise ValueError(f"hash-bound receipt chronology is reversed: {left_label} after {right_label}")
    if (parsed[8][1] - parsed[7][1]).total_seconds() > 300:
        raise ValueError("post-capture all-board off preflight is stale by more than five minutes")


def finalize(session_path: Path, restoration_path: Path, final_state_path: Path,
             candidate_role_preflight_path: Path,
             output_path: Path) -> dict[str, Any]:
    session_path = _repo_file(session_path, "smoke session")
    restoration_path = _repo_file(restoration_path, "Board C restoration receipt")
    final_state_path = _repo_file(final_state_path, "final all-board state receipt")
    candidate_role_preflight_path = _repo_file(candidate_role_preflight_path,
                                                "candidate-role pre-restore preflight")
    output_path = output_path.resolve()
    if output_path.parent != session_path.parent:
        raise ValueError("finalization receipt must be saved beside the smoke session")
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite {output_path}")

    session, flash, checked_rows = _validate_session(session_path)
    ports = session["ports_by_board"]
    restore = _load_object(restoration_path, "Board C restoration receipt")
    _, role_preflight_sha = parent_finalizer._validate_candidate_role_preflight(
        candidate_role_preflight_path, restore, session, ports,
    )
    rom_path = _safe_child(session_path.parent, session.get("preflash_rom_identity_file"),
                           "preflash ROM identity receipt")
    preflash_rom = _load_object(rom_path, "preflash ROM identity receipt")
    if _sha256(rom_path) != session.get("preflash_rom_identity_sha256"):
        raise ValueError("saved preflash ROM identity receipt hash differs from the session")
    _validate_rom_continuity(restore, session, preflash_rom)
    final_state = _load_object(final_state_path, "final all-board state receipt")
    _validate_restoration_proof(restore, final_state, session, flash, ports,
                                role_preflight_sha)

    result = {
        "schema": RESULT_SCHEMA,
        "claim_class": "SOURCE-OFF-BUFFERED-READER-ONE-CAPTURE-AND-RESTORATION",
        "experiment": smoke.EXPERIMENT,
        "result": "PASS",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "session_file": session_path.name,
        "session_sha256": _sha256(session_path),
        "plan_file": session["plan_file"],
        "plan_sha256": session["plan_sha256"],
        "candidate_build_receipt_file": session["candidate_build_receipt_file"],
        "candidate_build_receipt_sha256": session["candidate_build_receipt_sha256"],
        "candidate_image_sha256": session["candidate_image_sha256"],
        "captures": checked_rows,
        "capture_count": 1,
        "controlled_tx_commanded": False,
        "active_tx_start_to_capture_return_gate": "NOT-TESTED; no TX START was issued",
        "host_timing_clock_domain": "time.perf_counter_ns host API/read observations; not UART wire timestamps",
        "restoration_receipt_file": restoration_path.relative_to(ROOT).as_posix(),
        "restoration_receipt_sha256": _sha256(restoration_path),
        "candidate_role_preflight_file": candidate_role_preflight_path.relative_to(ROOT).as_posix(),
        "candidate_role_preflight_sha256": role_preflight_sha,
        "final_all_board_state_file": final_state_path.relative_to(ROOT).as_posix(),
        "final_all_board_state_sha256": _sha256(final_state_path),
        "final_state": "Board A rawburst 0.1.3/off; Board B TX fixed 0.1.18/gate-off/radio-off; Board C rawburst 0.1.5/off",
        "interpretation": (
            "One source-off capture passed the separately measured RX_ACCEPT and unchanged R5 RX_BEGIN host endpoints, finite acquisition-integrity checks, independent replay, receiver disarm, exact .15 flash readback restoration, and final A/B/C identity/off checks. This does not test the active TX START-to-capture-return 2 s gate and establishes no controlled-source association, shared RF/sample clock, calibrated RF interpretation, or causal geometry effect."
        ),
    }
    output_path.write_bytes(smoke._json_bytes(result))
    return result


def _write_blocked_receipt(output_path: Path, error: Exception) -> dict[str, Any] | None:
    output_path = output_path.resolve()
    if (not output_path.parent.is_dir() or output_path.exists()
            or not output_path.is_relative_to(smoke.EVIDENCE_ROOT.resolve())):
        return None
    result = {
        "schema": RESULT_SCHEMA,
        "claim_class": "SOURCE-OFF-BUFFERED-READER-ONE-CAPTURE-AND-RESTORATION",
        "result": "BLOCKED",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "restoration_result": "NOT-PROVEN; restoration remains required",
        "active_tx_start_to_capture_return_gate": "NOT-TESTED; no TX START was issued",
        "failure": f"{type(error).__name__}: {error}",
        "scope": "No PASS is issued because the one-shot capture and/or exact restoration evidence failed validation.",
    }
    output_path.write_bytes(smoke._json_bytes(result))
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", type=Path, required=True)
    parser.add_argument("--restoration", type=Path, required=True)
    parser.add_argument("--final-state", type=Path, required=True)
    parser.add_argument("--candidate-role-preflight", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = finalize(args.session, args.restoration, args.final_state,
                          args.candidate_role_preflight, args.output)
    except Exception as exc:
        result = _write_blocked_receipt(args.output, exc)
        if result is None:
            parser.error(f"finalization blocked: {type(exc).__name__}: {exc}")
        print(json.dumps(result, indent=2, sort_keys=True))
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
