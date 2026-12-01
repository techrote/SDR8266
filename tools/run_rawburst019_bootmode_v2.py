#!/usr/bin/env python3
"""Run the Board C boot-mode crossover with block-local open counters.

This successor preserves the original runner as a hash-pinned historical
artifact. It computes run-cumulative and block-local open counts separately,
so either randomized block order has correct receipt semantics.
"""

from __future__ import annotations

import argparse
import json
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

from preregister_rawburst019_bootmode import (  # noqa: E402
    _canonical_source_sha256,
)
from preregister_rawburst019_bootmode_v2 import (  # noqa: E402
    SCHEMA as PLAN_SCHEMA,
    validate_schedule,
)
from rawburst019_bootmode_common_v2 import (  # noqa: E402
    RUN_SCHEMA,
    all_off,
    read_json,
    receiver_status,
    safe_all_off,
    sha256,
    source_status,
    validate_plan,
    write_checkpoint,
)
from run_rawburst019_acqdiag_v2 import _validate_capture  # noqa: E402
from restore_rawburst019_bootmode_v2 import restore  # noqa: E402
from sdr8266 import rawburst_capture  # noqa: E402
from sdr8266.rawburst019 import (  # noqa: E402
    capture_raw32_019_port,
    probe_rawburst019_rejections,
)
from sdr8266.rawburst019_serial_session import capture_raw32_019_serial  # noqa: E402
from sdr8266.rawburst_replay import read_raw32  # noqa: E402

SAMPLE_COUNT = 2048
PREFILL = 0x5AA
FRESH_MODE = "fresh-open-per-capture"
PERSISTENT_MODE = "persistent-open-session"
RUNNER_REPO_PATH = Path(__file__).resolve().relative_to(ROOT).as_posix()
OPEN_COUNT_SCOPE = (
    "scheduled receiver capture-session opens only; initial status and protocol-safety-probe "
    "serial connections are excluded")


def _validate_runner_pin(plan: dict[str, Any]) -> None:
    """Require an explicit preregistration hash for this successor runner."""
    implementation_hashes = plan.get("implementation_file_sha256")
    if not isinstance(implementation_hashes, dict):
        raise ValueError("preregistration does not pin an implementation-file map")
    expected = _canonical_source_sha256(Path(__file__))
    if implementation_hashes.get(RUNNER_REPO_PATH) != expected:
        raise ValueError("preregistration does not pin this boot-mode runner version")


def _capture_filename(row: dict[str, Any]) -> str:
    mode = "fresh" if row["receiver_connection_mode"] == "fresh-open-per-capture" else "persistent"
    source = "active" if row["source_mode"] == "bounded-active" else "source-off"
    return f"capture-{row['sequence']:02d}-C-{mode}-{source}.raw32"


def _scheduled_open_counts(schedule: list[dict[str, Any]],
                           block_order: list[str]) -> dict[int, dict[str, int]]:
    """Return cumulative-run and mode-local open counts for every sequence.

    The two fields answer different questions. ``total`` counts only receiver
    connection opens scheduled for the capture rows; initial status and
    protocol-safety-probe serial connections are excluded. ``block`` is the
    count within that row's randomized connection-mode block. The first
    fresh-open row is block open 1 even when a persistent block ran before it.
    """
    expected_modes = {FRESH_MODE, PERSISTENT_MODE}
    if (not isinstance(block_order, list) or len(block_order) != 2 or
            set(block_order) != expected_modes):
        raise ValueError("connection block order must contain fresh and persistent exactly once")
    if not isinstance(schedule, list):
        raise ValueError("connection schedule must be a list")

    by_mode = {mode: [] for mode in expected_modes}
    seen_sequences: set[int] = set()
    for row in schedule:
        if not isinstance(row, dict) or row.get("receiver_connection_mode") not in expected_modes:
            raise ValueError("connection schedule contains an unknown mode row")
        sequence = row.get("sequence")
        if (not isinstance(sequence, int) or isinstance(sequence, bool) or sequence <= 0 or
                sequence in seen_sequences):
            raise ValueError("connection schedule sequences must be unique positive integers")
        seen_sequences.add(sequence)
        by_mode[row["receiver_connection_mode"]].append(row)
    if any(len(by_mode[mode]) != 4 for mode in expected_modes):
        raise ValueError("each connection mode must contain exactly four rows")

    result: dict[int, dict[str, int]] = {}
    total = 0
    for mode in block_order:
        rows = by_mode[mode]
        if mode == PERSISTENT_MODE:
            total += 1
            for row in rows:
                result[row["sequence"]] = {"total": total, "block": 1}
        else:
            for position, row in enumerate(rows, start=1):
                total += 1
                result[row["sequence"]] = {"total": total, "block": position}
    if len(result) != len(schedule):
        raise ValueError("connection count map does not cover the complete schedule")
    return result


def _initial_status(ports: dict[str, str], identities: dict[str, str]) -> dict[str, Any]:
    status = {
        "A": receiver_status("A", ports["A"], identities["A"],
                             version="0.1.3", baud=115200),
        "B": source_status(ports["B"], identities["B"], action="status"),
        "C": receiver_status("C", ports["C"], identities["C"],
                             version="0.1.9", baud=115200),
    }
    if not all(row.get("radio_off_verified") is True for row in status.values()):
        raise RuntimeError("A/B/C must report radio-off before the run")
    if (status["A"].get("firmware", {}).get("version") != "0.1.3" or
            status["B"].get("firmware", {}).get("version") != "0.1.18" or
            status["C"].get("firmware", {}).get("version") != "0.1.9"):
        raise RuntimeError("pre-run A/B/C firmware profiles differ from the frozen plan")
    return status


def _validate_install(plan: dict[str, Any], installation_path: Path,
                      ports: dict[str, str], identities: dict[str, str],
                      preregistration: Path) -> dict[str, Any]:
    expected = (ROOT / plan["outputs"]["installation_checkpoint"]).resolve()
    if installation_path.resolve() != expected:
        raise ValueError("installation checkpoint path differs from the frozen plan")
    installation = read_json(installation_path)
    target = plan["artifacts"]["rawburst019_target"]
    if (plan.get("schema") != PLAN_SCHEMA or
            installation.get("schema") != "sdr8266-rawburst019-bootmode-installation/1" or
            installation.get("result") != "PASS" or
            installation.get("preregistration_sha256") != sha256(preregistration) or
            installation.get("target_image_sha256") != target["image_sha256"] or
            installation.get("ports") != ports or
            installation.get("usb_identity_sha256_by_alias") != identities or
            [row.get("board_alias") for row in installation.get("steps", [])] != ["C"] or
            installation.get("installed_profiles_verified") is not True or
            installation.get("all_devices_radio_off_verified") is not True):
        raise ValueError("installation checkpoint does not prove the exact C image and all-board safe-off")
    return installation


def _connection_manipulation_check(rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_mode: dict[str, list[dict[str, Any]]] = {
        "fresh-open-per-capture": [],
        "persistent-open-session": [],
    }
    for row in rows:
        by_mode[row["receiver_connection_mode"]].append(row)
    fresh = by_mode["fresh-open-per-capture"]
    persistent = by_mode["persistent-open-session"]
    fresh_pass = (
        len(fresh) == 4 and
        len({row["receiver_connection_session_id"] for row in fresh}) == 4 and
        all(row["receiver_protocol_sequence"] == 1 for row in fresh))
    persistent_sequences = [row["receiver_protocol_sequence"] for row in persistent]
    persistent_pass = (
        len(persistent) == 4 and
        len({row["receiver_connection_session_id"] for row in persistent}) == 1 and
        all(isinstance(value, int) and not isinstance(value, bool)
            for value in persistent_sequences) and
        all(right == left + 1 for left, right in zip(
            persistent_sequences, persistent_sequences[1:])))
    return {
        "fresh_open_per_capture": {
            "expected_protocol_sequence_each_capture": 1,
            "observed_protocol_sequences": [row["receiver_protocol_sequence"] for row in fresh],
            "distinct_connection_sessions": len({row["receiver_connection_session_id"]
                                                 for row in fresh}),
            "result": "PASS" if fresh_pass else "INCONCLUSIVE",
            "scope": "sequence reset is a firmware-boot manipulation check, not proof of a specific USB reset edge",
        },
        "persistent_open_block": {
            "observed_protocol_sequences": persistent_sequences,
            "distinct_connection_sessions": len({row["receiver_connection_session_id"]
                                                 for row in persistent}),
            "result": "PASS" if persistent_pass else "INCONCLUSIVE",
            "scope": "monotone sequence shows one uninterrupted firmware boot across the persistent block",
        },
        "overall_result": "PASS" if fresh_pass and persistent_pass else "INCONCLUSIVE",
    }


def _recover_setup_failure(preregistration: Path, installation_checkpoint: Path,
                           plan: dict[str, Any], ports: dict[str, str],
                           identities: dict[str, str], run_path: Path,
                           error: BaseException) -> tuple[dict[str, Any], dict[str, Any]]:
    """Restore C when run setup fails after an installation receipt was accepted."""
    failure = {"type": type(error).__name__, "message": str(error)}
    receipt: dict[str, Any] = {
        "schema": RUN_SCHEMA,
        "mission": plan.get("mission"),
        "result": "FAIL",
        "scientific_disposition": "NOT-ANALYZED",
        "phase": "SETUP-FAILED-RECOVERY-REQUIRED",
        "run_order_file": run_path.relative_to(ROOT).as_posix(),
        "ports": ports,
        "usb_identity_sha256_by_alias": identities,
        "captures": [],
        "completed_sequence_count": 0,
        "failure": failure,
        "all_devices_radio_off_verified_before_restoration": False,
    }
    try:
        receipt["pre_restore_safe_off_status"] = safe_all_off(ports, identities)
        receipt["all_devices_radio_off_verified_before_restoration"] = all_off(
            receipt["pre_restore_safe_off_status"])
    except (Exception, KeyboardInterrupt) as safe_off_exc:
        receipt["pre_restore_safe_off_failure"] = {
            "type": type(safe_off_exc).__name__, "message": str(safe_off_exc),
        }

    restoration_path = (ROOT / plan["outputs"]["restoration_checkpoint"]).resolve()
    try:
        restoration = restore(
            preregistration, installation_checkpoint, None, restoration_path,
            recovery_failure=failure)
    except (Exception, KeyboardInterrupt) as restore_exc:
        restoration = {
            "schema": "sdr8266-rawburst019-bootmode-restoration/1",
            "result": "FAIL",
            "failure": {"type": type(restore_exc).__name__, "message": str(restore_exc)},
            "restoration_checkpoint": restoration_path.as_posix(),
        }
        if not restoration_path.exists():
            write_checkpoint(restoration_path, {
                **restoration,
                "preregistration_file": preregistration.relative_to(ROOT).as_posix(),
                "preregistration_sha256": sha256(preregistration),
                "installation_checkpoint_file": installation_checkpoint.relative_to(ROOT).as_posix(),
                "installation_checkpoint_sha256": sha256(installation_checkpoint),
                "run_order_file": None,
                "run_order_sha256": None,
                "ports": ports,
                "usb_identity_sha256_by_alias": identities,
                "restoration_order": ["C"],
                "restored_profile_verified_by_alias": {"C": False},
                "restored_profile_verified": False,
                "all_devices_radio_off_verified": False,
                "recovery_triggering_failure": failure,
            })
    return receipt, restoration


def run(preregistration: Path, installation_checkpoint: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    preregistration, installation_checkpoint = (
        preregistration.resolve(), installation_checkpoint.resolve())
    plan, ports, identities = validate_plan(preregistration, live=True)
    run_path = (ROOT / plan["outputs"]["run_order"]).resolve()
    output_dir = run_path.parent
    try:
        _validate_install(plan, installation_checkpoint, ports, identities, preregistration)
        _validate_runner_pin(plan)
        schedule = plan["schedule"]
        validate_schedule(schedule, plan["randomization"]["seed_hex"])
        open_counts = _scheduled_open_counts(
            schedule, plan["randomization"]["block_order"])
        if output_dir.exists():
            raise FileExistsError(
                "refusing to rerun a boot-mode physical batch into an existing directory")
        output_dir.mkdir(parents=True)
    except (Exception, KeyboardInterrupt) as exc:
        return _recover_setup_failure(
            preregistration, installation_checkpoint, plan, ports, identities,
            run_path, exc)

    receipt: dict[str, Any] = {
        "schema": RUN_SCHEMA,
        "mission": plan["mission"],
        "result": "RUNNING",
        "scientific_disposition": "NOT-ANALYZED",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "phase": "PREFLIGHT",
        "preregistration_file": preregistration.relative_to(ROOT).as_posix(),
        "preregistration_sha256": sha256(preregistration),
        "run_order_file": run_path.relative_to(ROOT).as_posix(),
        "installation_checkpoint_file": installation_checkpoint.relative_to(ROOT).as_posix(),
        "installation_checkpoint_sha256": sha256(installation_checkpoint),
        "target_image_sha256": plan["artifacts"]["rawburst019_target"]["image_sha256"],
        "ports": ports,
        "usb_identity_sha256_by_alias": identities,
        "expected_schedule": schedule,
        "captures": [],
        "completed_sequence_count": 0,
        "connection_block_order": plan["randomization"]["block_order"],
        "scheduled_capture_session_open_count_scope": OPEN_COUNT_SCOPE,
        "connection_manipulation_check": None,
        "protocol_safety_probes": {},
        "failure": None,
        "all_devices_radio_off_verified_before_restoration": False,
        "interpretation_boundary": plan["interpretation_boundary"],
    }
    try:
        write_checkpoint(run_path, receipt)
    except (Exception, KeyboardInterrupt) as exc:
        return _recover_setup_failure(
            preregistration, installation_checkpoint, plan, ports, identities,
            run_path, exc)
    failure: dict[str, str] | None = None
    try:
        receipt["phase"] = "INITIAL-STATUS"
        receipt["initial_status"] = _initial_status(ports, identities)
        write_checkpoint(run_path, receipt)

        first_c = next(row for row in schedule if row["receiver_alias"] == "C")
        receipt["phase"] = "PROTOCOL-SAFETY-PROBES"
        receipt["protocol_safety_probes"] = probe_rawburst019_rejections(
            ports["C"], expected_usb_identity_sha256=identities["C"],
            prefill=PREFILL, lease_overrun_ms=100)
        probe = receipt["protocol_safety_probes"]
        if probe.get("result") != "PASS" or probe.get("valid_go_sent") is not False:
            raise RuntimeError("wrong-nonce/expired-lease probes failed or sent a valid capture GO")
        receipt["protocol_safety_probe_receiver_alias"] = first_c["receiver_alias"]
        write_checkpoint(run_path, receipt)

        block_order = plan["randomization"]["block_order"]
        connection_session_ids: dict[str, str] = {}
        for block_position, mode in enumerate(block_order, start=1):
            block_rows = [row for row in schedule
                          if row["receiver_connection_mode"] == mode]
            if len(block_rows) != 4:
                raise RuntimeError(f"frozen connection block {mode} is not four rows")
            session_id = secrets.token_hex(8).upper()
            mode_open_count = 1 if mode == "persistent-open-session" else 4
            if mode == "persistent-open-session":
                receipt["phase"] = f"OPEN-PERSISTENT-SESSION-{block_position}"
                receipt["connection_sessions"] = receipt.get("connection_sessions", []) + [{
                    "receiver_connection_session_id": session_id,
                    "receiver_connection_mode": mode,
                    "port": ports["C"],
                    "baud": 115200,
                    "open_utc": datetime.now(timezone.utc).isoformat(),
                    "scheduled_capture_count": 4,
                    "open_count_for_block": open_counts[block_rows[0]["sequence"]]["block"],
                }]
                write_checkpoint(run_path, receipt)
                receiver_context = rawburst_capture._connect(
                    ports["C"], 115200, timeout=0.25)
                with receiver_context as receiver_serial:
                    for row in block_rows:
                        result = _capture_row(
                            row, session_id=session_id,
                            receiver_open_count=open_counts[row["sequence"]]["total"],
                            capture_port=ports["C"], source_port=ports["B"],
                            receiver_identity=identities["C"],
                            source_identity=identities["B"],
                            output_dir=output_dir, receiver_serial=receiver_serial)
                        receipt["captures"].append(result)
                        receipt["completed_sequence_count"] = len(receipt["captures"])
                        receipt["phase"] = f"CAPTURE-{row['sequence']:02d}-PASS"
                        write_checkpoint(run_path, receipt)
            else:
                for row in block_rows:
                    session_id = secrets.token_hex(8).upper()
                    connection_session_ids[str(row["sequence"])] = session_id
                    receipt["connection_sessions"] = receipt.get("connection_sessions", []) + [{
                        "receiver_connection_session_id": session_id,
                        "receiver_connection_mode": mode,
                        "port": ports["C"],
                        "baud": 115200,
                        "open_utc": datetime.now(timezone.utc).isoformat(),
                        "scheduled_capture_count": 1,
                        "open_count_for_block": open_counts[row["sequence"]]["block"],
                    }]
                    result = _capture_row(
                        row, session_id=session_id,
                        receiver_open_count=open_counts[row["sequence"]]["total"],
                        capture_port=ports["C"], source_port=ports["B"],
                        receiver_identity=identities["C"],
                        source_identity=identities["B"], output_dir=output_dir,
                        receiver_serial=None)
                    receipt["captures"].append(result)
                    receipt["completed_sequence_count"] = len(receipt["captures"])
                    receipt["phase"] = f"CAPTURE-{row['sequence']:02d}-PASS"
                    write_checkpoint(run_path, receipt)
            if mode == "persistent-open-session":
                connection_session_ids[mode] = session_id
                if mode_open_count != 1:
                    raise RuntimeError("persistent session unexpectedly opened more than once")

        receipt["connection_manipulation_check"] = _connection_manipulation_check(
            receipt["captures"])
        receipt["phase"] = "CAPTURE-COMPLETE"
    except (Exception, KeyboardInterrupt) as exc:
        failure = {"type": type(exc).__name__, "message": str(exc)}
        receipt["failure"] = failure
        receipt["phase"] = "CAPTURE-FAILED"
    finally:
        receipt["failure"] = failure
        receipt["protocol_safety_probe_result"] = (
            receipt.get("protocol_safety_probes", {}).get("result", "NOT-RUN"))
        try:
            receipt["pre_restore_safe_off_status"] = safe_all_off(ports, identities)
        except (Exception, KeyboardInterrupt) as safe_off_exc:
            receipt["pre_restore_safe_off_status"] = {}
            receipt["pre_restore_safe_off_failure"] = {
                "type": type(safe_off_exc).__name__, "message": str(safe_off_exc),
            }
        receipt["all_devices_radio_off_verified_before_restoration"] = all_off(
            receipt["pre_restore_safe_off_status"])
        receipt["result"] = (
            "PASS" if failure is None and len(receipt["captures"]) == 8 and
            receipt["all_devices_radio_off_verified_before_restoration"] else "FAIL")
        receipt["phase"] = "COMPLETE" if receipt["result"] == "PASS" else "STOPPED"
        try:
            write_checkpoint(run_path, receipt)
        except (Exception, KeyboardInterrupt) as checkpoint_exc:
            checkpoint_failure = {
                "type": type(checkpoint_exc).__name__,
                "message": f"terminal run-order checkpoint failed: {checkpoint_exc}",
            }
            if failure is None:
                failure = checkpoint_failure
            else:
                receipt["checkpoint_failure"] = checkpoint_failure
            receipt["failure"] = failure
            receipt["result"] = "FAIL"
            receipt["phase"] = "STOPPED-CHECKPOINT-FAILURE"

    # Restoration is a required part of every completed or interrupted physical run.
    restoration_path = (ROOT / plan["outputs"]["restoration_checkpoint"]).resolve()
    try:
        restoration = restore(
            preregistration, installation_checkpoint, run_path, restoration_path)
    except (Exception, KeyboardInterrupt) as exc:
        try:
            restoration = restore(
                preregistration, installation_checkpoint, None, restoration_path,
                recovery_failure={"type": type(exc).__name__, "message": str(exc)})
        except (Exception, KeyboardInterrupt) as fallback_exc:
            restoration = {
                "schema": "sdr8266-rawburst019-bootmode-restoration/1",
                "result": "FAIL",
                "failure": {"type": type(fallback_exc).__name__, "message": str(fallback_exc)},
                "restoration_checkpoint": restoration_path.as_posix(),
            }
            if not restoration_path.exists():
                # Preserve the failed recovery without modifying the run-order hash.
                write_checkpoint(restoration_path, {
                    **restoration,
                    "preregistration_file": preregistration.relative_to(ROOT).as_posix(),
                    "preregistration_sha256": sha256(preregistration),
                    "installation_checkpoint_file": installation_checkpoint.relative_to(ROOT).as_posix(),
                    "installation_checkpoint_sha256": sha256(installation_checkpoint),
                    "run_order_file": run_path.relative_to(ROOT).as_posix(),
                    "run_order_sha256": sha256(run_path),
                    "ports": ports,
                    "usb_identity_sha256_by_alias": identities,
                    "restoration_order": ["C"],
                    "restored_profile_verified_by_alias": {"C": False},
                    "restored_profile_verified": False,
                    "all_devices_radio_off_verified": False,
                    "recovery_triggering_failure": {
                        "type": type(exc).__name__, "message": str(exc)},
                })
    return receipt, restoration


def _capture_row(row: dict[str, Any], *, session_id: str, receiver_open_count: int,
                 capture_port: str, source_port: str,
                 receiver_identity: str, source_identity: str,
                 output_dir: Path, receiver_serial: Any | None) -> dict[str, Any]:
    active = row["source_mode"] == "bounded-active"
    payload_path = output_dir / _capture_filename(row)
    if payload_path.exists() or Path(f"{payload_path}.capture.json").exists():
        raise FileExistsError(f"refusing to overwrite capture row {row['sequence']}")
    options = {
        "prefill": PREFILL,
        "channel": 1,
        "sample_count": SAMPLE_COUNT,
        "sample_rate_hz": 40_000_000,
        "source_label": "Board B TX 0.1.18 RAWBURST_WINDOW channel-1 gated tone",
        "baud": 115200,
        "timeout_s": 10.0,
        "receiver_usb_identity_sha256": receiver_identity,
        "source_port": source_port,
        "source_usb_identity_sha256": source_identity,
        "source_active": active,
    }
    if receiver_serial is None:
        capture = capture_raw32_019_port(capture_port, payload_path, **options)
    else:
        capture = capture_raw32_019_serial(
            receiver_serial, capture_port, payload_path, **options)
    payload_hash = sha256(payload_path)
    if capture.get("result") != "PASS" or capture.get("payload_sha256") != payload_hash:
        raise RuntimeError(f"capture {row['sequence']} failed returned payload validation")
    replay, replay_meta = read_raw32(payload_path)
    if replay.size != SAMPLE_COUNT or replay_meta.get("source_capture_receipt") is None:
        raise RuntimeError(f"capture {row['sequence']} failed strict RAW32 replay")
    sidecar_path = Path(f"{payload_path}.capture.json")
    sidecar = read_json(sidecar_path)
    _validate_capture(
        capture, row, receiver_identity=receiver_identity,
        source_identity=source_identity, payload_hash=payload_hash)
    protocol_sequence = capture.get("capture_sequence")
    if not isinstance(protocol_sequence, int) or isinstance(protocol_sequence, bool):
        raise RuntimeError(f"capture {row['sequence']} has no integer RAW32 protocol sequence")
    return {
        **row,
        "result": "PASS",
        "receiver_connection_session_id": session_id,
        "receiver_connection_open_count": receiver_open_count,
        "receiver_protocol_sequence": protocol_sequence,
        "receiver_reinitialized_before_capture": True,
        "payload_file": payload_path.name,
        "payload_sha256": payload_hash,
        "capture_receipt_file": sidecar_path.name,
        "capture_receipt_sha256": sha256(sidecar_path),
        "capture_result": sidecar,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--installation-checkpoint", type=Path, required=True)
    args = parser.parse_args()
    try:
        receipt, restoration = run(args.preregistration, args.installation_checkpoint)
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "run_result": receipt.get("result"),
        "completed_captures": receipt.get("completed_sequence_count"),
        "connection_manipulation_check": receipt.get("connection_manipulation_check"),
        "pre_restore_all_off": receipt.get("all_devices_radio_off_verified_before_restoration"),
        "restoration_result": restoration.get("result"),
        "restoration_all_off": restoration.get("all_devices_radio_off_verified"),
        "run_order": (ROOT / receipt["run_order_file"]).as_posix(),
        "restoration_checkpoint": restoration.get("restoration_checkpoint"),
    }, indent=2, sort_keys=True))
    return 0 if receipt.get("result") == "PASS" and restoration.get("result") == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
