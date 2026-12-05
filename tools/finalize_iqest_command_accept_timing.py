#!/usr/bin/env python3
"""Finalize command-accept evidence after verified Board C restoration."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.e4_board_c_v2_identity import RECEIPT_SCHEMA as RESTORED_STATE_SCHEMA  # noqa: E402
from sdr8266.txcontrol import _safe_shutdown  # noqa: E402
from tools import (qualify_iqest_command_accept_timing as qualification,
                   restore_iqest_raw_candidate_v2 as restore_tool)  # noqa: E402

RESTORE_SCHEMA = "sdr8266-iqest-rawreg-restoration-v2"
PORT_RE = re.compile(r"COM[1-9][0-9]*\Z", re.IGNORECASE)
RESTORED_STATE_MAX_AGE = timedelta(minutes=10)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _sha256_matches(path: Path, expected: Any) -> bool:
    return (isinstance(expected, str)
            and re.fullmatch(r"[0-9a-fA-F]{64}", expected) is not None
            and _sha256(path).casefold() == expected.casefold())


def _load_object(path: Path, label: str) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a JSON object")
    return value


def _repo_file(path: Path, label: str) -> Path:
    path = path.resolve()
    if not path.is_relative_to(ROOT) or not path.is_file():
        raise ValueError(f"{label} must be an existing file inside the repository")
    return path


def _safe_child(parent: Path, name: Any, label: str) -> Path:
    if not isinstance(name, str) or Path(name).name != name:
        raise ValueError(f"{label} is not a safe artifact filename")
    result = (parent / name).resolve()
    if result.parent != parent.resolve() or not result.is_file():
        raise ValueError(f"{label} is missing from its session directory")
    return result


def _parse_timestamp(value: Any, label: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError(f"{label} lacks a UTC timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{label} has an invalid UTC timestamp") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"{label} timestamp has no timezone")
    return parsed.astimezone(timezone.utc)


def _check_restored_state(state: dict[str, Any], ports: dict[str, str],
                          restoration: dict[str, Any],
                          now: datetime | None = None) -> list[str]:
    problems: list[str] = []
    if (state.get("schema") != RESTORED_STATE_SCHEMA
            or state.get("result") != "PASS"
            or state.get("ports_by_board") != ports
            or state.get("serial_accessed") is not True):
        return ["fresh all-board restored-state preflight did not PASS for the session port map"]
    try:
        restored_at = _parse_timestamp(restoration.get("completed_utc"), "restoration receipt")
        checked_at = _parse_timestamp(state.get("completed_utc"), "final all-board state receipt")
    except ValueError as exc:
        return [str(exc)]
    current = now or datetime.now(timezone.utc)
    age = current.astimezone(timezone.utc) - checked_at
    if checked_at < restored_at or age < timedelta(seconds=-60) or age > RESTORED_STATE_MAX_AGE:
        problems.append("final all-board state check is not fresh and later than restoration")
    devices = state.get("devices_by_board")
    if not isinstance(devices, dict):
        return ["fresh restored-state preflight lacks device records"]
    profiles = {
        "Board A": ("sdr8266-rawburst", "0.1.3", 80, 115200),
        "Board B": ("sdr8266-tx-fixed-2412", "0.1.18", 80, 115200),
        "Board C": ("sdr8266-rawburst", "0.1.5", 160, 460800),
    }
    for board, (firmware, version, cpu_mhz, baud) in profiles.items():
        device = devices.get(board)
        status = device.get("firmware_status") if isinstance(device, dict) else None
        if (not isinstance(device, dict) or not isinstance(status, dict)
                or device.get("port_locator") != ports.get(board)
                or device.get("status_result") != "PASS"
                or device.get("radio_off_verified") is not True
                or status.get("chip") != "ESP8266EX"
                or status.get("flash_bytes") != 4 * 1024 * 1024
                or status.get("firmware") != firmware
                or status.get("version") != version
                or status.get("cpu_mhz") != cpu_mhz
                or device.get("host_baud") != baud
                or status.get("serial_baud") not in (None, baud)
                or status.get("radio") != "off"):
            problems.append(f"{board} lacks its exact restored identity/profile/radio-off status")
    board_b = devices.get("Board B", {})
    board_b_info = board_b.get("firmware_status", {}) if isinstance(board_b, dict) else {}
    if (not isinstance(board_b_info, dict)
            or type(board_b_info.get("tx_window_ms")) is not int
            or board_b_info.get("tx_window_ms") != 0
            or not _safe_shutdown(board_b_info)):
        problems.append("Board B shutdown/window state is not independently verified safe-off")
    return problems


def _check_restore_source_off(restore: dict[str, Any], ports: dict[str, str]) -> list[str]:
    check = restore.get("prewrite_source_off_check")
    if not isinstance(check, dict) or check.get("result") != "PASS":
        return ["fresh Board A/B pre-write source-off check did not PASS"]
    if check.get("ports_by_board") != ports:
        return ["restoration source-off check used a different Board A/B/C port map"]
    devices = check.get("devices_by_board")
    if not isinstance(devices, dict):
        return ["restoration source-off check lacks device identities"]
    expected = {
        "Board A": ("sdr8266-rawburst", "0.1.3", 80),
        "Board B": ("sdr8266-tx-fixed-2412", "0.1.18", 80),
    }
    problems: list[str] = []
    for board, (firmware, version, cpu_mhz) in expected.items():
        info = devices.get(board)
        if (not isinstance(info, dict)
                or info.get("firmware") != firmware
                or info.get("version") != version
                or info.get("cpu_mhz") != cpu_mhz
                or info.get("chip") != "ESP8266EX"
                or info.get("flash_bytes") != 4 * 1024 * 1024
                or info.get("radio") != "off"):
            problems.append(f"{board} was not positively identified in its safe-off restoration check")
    board_b = devices.get("Board B", {})
    if (check.get("board_b_gate_response") != "TG 0 0 0 0"
            or not isinstance(board_b, dict) or not _safe_shutdown(board_b)):
        problems.append("Board B TX gate/shutdown was not verified safe-off before restoration")
    return problems


def _check_restoration_identity(restore: dict[str, Any], session: dict[str, Any],
                                ports: dict[str, str], flash: dict[str, Any],
                                restoration_context: dict[str, Any]) -> list[str]:
    if (restore.get("schema") != RESTORE_SCHEMA or restore.get("result") != "PASS"
            or restore.get("radio_off_verified") is not True
            or restore.get("restore_firmware") != "sdr8266-rawburst 0.1.5"
            or restore.get("restore_cpu_mhz") != 160
            or restore.get("restore_serial_baud") != 460800
            or restore.get("restore_flash_bytes") != 4 * 1024 * 1024
            or restore.get("write_flash_result") != "PASS"
            or restore.get("readback_result") != "PASS"
            or restore.get("restore_image_bytes") != restore_tool.RESTORE_BYTES
            or restore.get("restore_image_sha256") != restore_tool.RESTORE_SHA256
            or restore.get("readback_sha256") != restore_tool.RESTORE_SHA256
            or restore.get("rom_identity_match") != "PASS"
            or restore.get("port") != ports.get("Board C")
            or restore.get("board") != "Board C/right Wemos D1 mini"
            or restore.get("candidate_image_sha256") != session.get("candidate_image_sha256")):
        return ["Board C restoration receipt does not prove the exact pinned image/profile/off state"]
    if (restore.get("candidate_flash_receipt_sha256")
            != session.get("candidate_flash_receipt_sha256")
            or restore.get("candidate_build_receipt_sha256")
            != session.get("build_receipt_sha256")
            or restore.get("candidate_role_preflight_sha256")
            != restoration_context.get("candidate_role_preflight_sha256")
            or restore.get("preflight_sha256")
            != flash.get("identity_preflight_sha256")):
        return ["restoration receipt is not bound to this build, session and candidate preflight"]
    return []


def _validate_candidate_role_preflight(path: Path, restore: dict[str, Any],
                                       session: dict[str, Any],
                                       ports: dict[str, str]) -> tuple[dict[str, Any], str]:
    path = _repo_file(path, "candidate-role pre-restore preflight")
    digest = _sha256(path)
    if (path.name != restore.get("candidate_role_preflight_file")
            or not _sha256_matches(path, restore.get("candidate_role_preflight_sha256"))):
        raise ValueError("candidate-role pre-restore preflight is not bound to the restoration receipt")
    preflight = _load_object(path, "candidate-role pre-restore preflight")
    if (preflight.get("result") != "PASS"
            or preflight.get("ports_by_board") != ports
            or preflight.get("problems")
            or qualification._check_preflight(preflight, ports)):
        raise ValueError("candidate-role pre-restore identity/off preflight did not PASS")
    checked_at = _parse_timestamp(preflight.get("completed_utc"), "candidate-role pre-restore preflight")
    session_at = _parse_timestamp(session.get("updated_utc"), "capture session")
    restore_at = _parse_timestamp(restore.get("completed_utc"), "restoration receipt")
    if (checked_at < session_at or checked_at > restore_at
            or restore_at - checked_at > RESTORED_STATE_MAX_AGE):
        raise ValueError("candidate-role pre-restore preflight does not bracket session and restoration")
    return preflight, digest


def finalize(session_path: Path, restoration_path: Path, restored_state_path: Path,
             candidate_role_preflight_path: Path,
             output_path: Path) -> dict[str, Any]:
    session_path = _repo_file(session_path, "capture session receipt")
    restoration_path = _repo_file(restoration_path, "Board C restoration receipt")
    restored_state_path = _repo_file(restored_state_path, "final all-board state receipt")
    output_path = output_path.resolve()
    if output_path.parent != session_path.parent:
        raise ValueError("final result must be saved beside the session receipt")
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite {output_path}")

    session = _load_object(session_path, "session receipt")
    plan, plan_hash = qualification._validate_plan()
    if (session.get("schema") != qualification.SESSION_SCHEMA
            or session.get("experiment") != plan.get("experiment")
            or session.get("plan_sha256") != plan_hash
            or session.get("capture_gate_result") != "PASS"
            or session.get("restoration_result") != "REQUIRED"
            or session.get("result") != "IN_PROGRESS"):
        raise ValueError("session is not an unfinalized PASS capture batch for the frozen plan")
    ports = session.get("ports_by_board")
    if (not isinstance(ports, dict) or set(ports) != {"Board A", "Board B", "Board C"}
            or len(set(ports.values())) != 3
            or any(not isinstance(value, str) or PORT_RE.fullmatch(value) is None
                   for value in ports.values())):
        raise ValueError("session does not contain an explicit Board A/B/C port map")
    if not isinstance(session.get("controlled_tx_commanded"), bool) or session["controlled_tx_commanded"]:
        raise ValueError("source-off session receipt claims that controlled TX was commanded")

    flash_copy_record = session.get("candidate_flash_receipt_copy")
    if not isinstance(flash_copy_record, dict):
        raise ValueError("session lacks its saved candidate flash-receipt artifact record")
    captured_flash = _safe_child(session_path.parent,
                                 flash_copy_record.get("file"),
                                 "session flash-receipt copy")
    if (_sha256(captured_flash) != session.get("candidate_flash_receipt_sha256")
            or flash_copy_record.get("sha256")
            != session["candidate_flash_receipt_sha256"]):
        raise ValueError("saved candidate flash receipt copy differs from the session identity")
    flash = _load_object(captured_flash, "candidate flash receipt copy")
    build_name = session.get("build_receipt_file")
    if not isinstance(build_name, str) or Path(build_name).is_absolute():
        raise ValueError("session candidate build receipt path is not repository-relative")
    build_path = _repo_file(ROOT / build_name, "candidate build receipt")
    build = _load_object(build_path, "candidate build receipt")
    image = build.get("image")
    if (not isinstance(image, dict)
            or _sha256(build_path) != session.get("build_receipt_sha256")
            or build.get("schema") != "sdr8266-iqest-raw-register-build-v1"
            or build.get("result") != "PASS"
            or build.get("environment") != "rxrawreg160accept"
            or build.get("cpu_mhz") != 160
            or build.get("firmware_version") != "0.2.2-rawreg"
            or image.get("sha256") != session.get("candidate_image_sha256")
            or image.get("bytes") != session.get("candidate_image_bytes")):
        raise ValueError("saved candidate build receipt does not match the session hash/profile/image")
    if (flash.get("result") != "PASS"
            or flash.get("firmware_version") != "0.2.2-rawreg"
            or flash.get("image_sha256") != session.get("candidate_image_sha256")
            or flash.get("image_bytes") != session.get("candidate_image_bytes")
            or flash.get("build_receipt_sha256") != session.get("build_receipt_sha256")
            or flash.get("readback_sha256") != flash.get("image_sha256")
            or flash.get("port") != ports["Board C"]):
        raise ValueError("candidate flash receipt does not match the qualified receiver image")

    pre = session.get("pre_capture_preflight", {})
    pre_path = _safe_child(session_path.parent, pre.get("file"), "pre-capture preflight")
    pre_value = _load_object(pre_path, "pre-capture preflight")
    pre_problems = qualification._check_preflight(pre_value, ports)
    if (_sha256(pre_path) != pre.get("sha256") or pre.get("result") != "PASS"
            or pre.get("problems") or pre_problems):
        raise ValueError("pre-capture three-board identity/off gate is not hash-valid PASS")

    finalization = session.get("finalization", {})
    post_name = finalization.get("candidate_preflight_file")
    post_path = _safe_child(session_path.parent, post_name, "post-capture candidate preflight")
    post_value = _load_object(post_path, "post-capture candidate preflight")
    post_problems = qualification._check_preflight(post_value, ports)
    if (finalization.get("candidate_preflight") != "PASS"
            or finalization.get("receiver_disarm") != "PASS"
            or finalization.get("receiver_disarm_radio_off") is not True
            or _sha256(post_path) != finalization.get("candidate_preflight_sha256")
            or finalization.get("candidate_preflight_problems") or post_problems):
        raise ValueError("post-capture receiver DISARM/all-board-off verification is not hash-valid PASS")

    rows = session.get("captures")
    if not isinstance(rows, list) or len(rows) != 12:
        raise ValueError("session does not contain exactly twelve capture rows")
    checked_rows: list[dict[str, Any]] = []
    for index, row in enumerate(rows, start=1):
        capture_artifact = row.get("capture_artifact", {})
        replay_artifact = row.get("replay_artifact", {})
        capture_path = _safe_child(session_path.parent, capture_artifact.get("file"),
                                   f"capture {index} receipt")
        replay_path = _safe_child(session_path.parent, replay_artifact.get("file"),
                                  f"capture {index} replay")
        if (row.get("capture_id") != f"capture-{index:02d}"
                or row.get("result") != "PASS"
                or _sha256(capture_path) != capture_artifact.get("sha256")
                or _sha256(replay_path) != replay_artifact.get("sha256")):
            raise ValueError(f"capture {index} row/result/artifact hash is invalid")
        capture = _load_object(capture_path, f"capture {index} receipt")
        replay = _load_object(replay_path, f"capture {index} replay")
        problems = qualification._capture_gate_problems(capture, replay)
        if problems:
            raise ValueError(f"capture {index} replayed fixed gates fail: {problems}")
        wire_name = capture.get("raw_wire_file")
        wire_path = _safe_child(session_path.parent, wire_name, f"capture {index} raw wire")
        if not _sha256_matches(wire_path, capture.get("raw_wire_sha256")):
            raise ValueError(f"capture {index} raw wire hash differs from its capture receipt")
        checked_rows.append({
            "capture_id": row["capture_id"],
            "capture_receipt_sha256": _sha256(capture_path),
            "replay_receipt_sha256": _sha256(replay_path),
            "raw_wire_sha256": _sha256(wire_path),
            "result": "PASS",
        })

    restore = _load_object(restoration_path, "Board C restoration receipt")
    _, candidate_role_preflight_hash = _validate_candidate_role_preflight(
        candidate_role_preflight_path, restore, session, ports)
    restoration_context = {
        "candidate_role_preflight_sha256": candidate_role_preflight_hash,
    }
    restore_problems = _check_restoration_identity(
        restore, session, ports, flash, restoration_context)
    if restore_problems:
        raise ValueError(f"Board C restoration gate failed: {restore_problems}")
    restore_off_problems = _check_restore_source_off(restore, ports)
    if restore_off_problems:
        raise ValueError(f"restoration pre-write source-off gate failed: {restore_off_problems}")

    restored_state = _load_object(restored_state_path, "final all-board state receipt")
    state_problems = _check_restored_state(restored_state, ports, restore)
    if state_problems:
        raise ValueError(f"final A/B/C identity/off verification failed: {state_problems}")

    result = {
        "schema": "sdr8266-iqest-command-accept-timing-result-v1",
        "claim_class": "PHYSICAL-COMMAND-ACCEPT-AND-FINITE-CAPTURE-QUALIFICATION",
        "experiment": session["experiment"],
        "result": "PASS",
        "created_utc": datetime.now(timezone.utc).isoformat(
            timespec="milliseconds").replace("+00:00", "Z"),
        "session_file": session_path.name,
        "session_sha256": _sha256(session_path),
        "plan_file": session["plan_file"],
        "plan_sha256": plan_hash,
        "candidate_build_receipt_file": session["build_receipt_file"],
        "candidate_build_receipt_sha256": session["build_receipt_sha256"],
        "candidate_image_sha256": session["candidate_image_sha256"],
        "captures": checked_rows,
        "capture_count": 12,
        "controlled_tx_commanded": False,
        "restoration_receipt_file": restoration_path.relative_to(ROOT).as_posix(),
        "restoration_receipt_sha256": _sha256(restoration_path),
        "candidate_role_preflight_file": candidate_role_preflight_path.resolve().relative_to(ROOT).as_posix(),
        "candidate_role_preflight_sha256": candidate_role_preflight_hash,
        "final_all_board_state_file": restored_state_path.relative_to(ROOT).as_posix(),
        "final_all_board_state_sha256": _sha256(restored_state_path),
        "final_state": "Board A .13/off; Board B TX .18/gate-off/radio-off; Board C rawburst .15/off",
        "interpretation": (
            "Twelve fixed-profile source-off captures passed the predeclared host ACK, "
            "wire/CCOUNT, acquisition integrity, transform replay, independent replay, "
            "transfer and restoration gates. This establishes protocol/capture conformance "
            "for this setup only; it establishes no controlled-source association, RF or "
            "sample-clock calibration, absolute RF interpretation, or causal geometry effect."
        ),
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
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
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
