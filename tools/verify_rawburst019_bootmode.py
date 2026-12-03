#!/usr/bin/env python3
"""Independently validate the boot-mode crossover and restoration receipts."""

from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

from preregister_rawburst019_bootmode import (  # noqa: E402
    SCHEMA as PLAN_SCHEMA,
    expected_schedule,
    validate_plan as validate_frozen_plan,
)
from rawburst019_bootmode_common import (  # noqa: E402
    ANALYSIS_SCHEMA,
    INSTALL_SCHEMA,
    RESTORE_SCHEMA,
    RUN_SCHEMA,
    VERIFY_SCHEMA,
    read_json,
    repo_file,
    run_file,
    sha256,
    write_checkpoint,
)
from sdr8266.rawburst_replay import read_raw32  # noqa: E402


def _equal(observed: Any, expected: Any, label: str) -> None:
    if observed != expected:
        raise ValueError(f"{label} differs: observed={observed!r}, expected={expected!r}")


def _active_source_passes(sidecar: dict[str, Any]) -> bool:
    control = sidecar.get("source_control", {})
    start = control.get("start", {})
    gate = control.get("capture_gate_check", {})
    admission = control.get("capture_gate_go_admission", {})
    finish = control.get("finish", {})
    ack = start.get("start_ack", "")
    stop = finish.get("stop_ack", "")
    estimate = admission.get("estimated_remaining_after_go_line_us")
    required = admission.get("required_remaining_after_go_line_us")
    return (
        "TX_STARTING mode=rawburst-window" in ack and
        "pulse_ms=30" in ack and "sdk_timer_gate_deadline_ms=100" in ack and
        "channel=1" in ack and "center_mhz=2412" in ack and
        "tone_k=0" in ack and "ask=63" in ack and "apwr_code=32" in ack and
        "measured_rf_power=false" in ack and
        start.get("source_pll_offset_units_requested") == 0 and
        gate.get("pulse_duration_ms") == 30 and
        gate.get("tx_active_readback") is True and
        gate.get("tone_gate_register_readback") is True and
        admission.get("result") == "PASS" and
        isinstance(estimate, int) and not isinstance(estimate, bool) and
        isinstance(required, int) and not isinstance(required, bool) and
        required == 10_000 and estimate >= required and
        finish.get("shutdown_checks_passed") is True and
        finish.get("pll_offset_center_restore_verified") is True and
        "TX_STOPPED" in stop and "reason=rawburst-window-complete" in stop and
        finish.get("final_firmware", {}).get("radio") == "off" and
        finish.get("final_firmware", {}).get("shutdown_checks_passed") is True
    )


def _off_source_passes(sidecar: dict[str, Any]) -> bool:
    status = sidecar.get("source_off_status", {})
    return (
        sidecar.get("source_state_gate", {}).get("result") == "PASS" and
        status.get("radio_off_verified") is True and
        status.get("before_receiver_init", {}).get("radio") == "off" and
        status.get("after_receiver_prepare", {}).get("radio") == "off" and
        status.get("after_capture", {}).get("radio_off_verified") is True
    )


def _sequence_manipulation(rows: list[dict[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for mode in ("fresh-open-per-capture", "persistent-open-session"):
        selected = [row for row in rows if row["receiver_connection_mode"] == mode]
        sessions = {row["receiver_connection_session_id"] for row in selected}
        sequences = [row["receiver_protocol_sequence"] for row in selected]
        if mode == "fresh-open-per-capture":
            passed = (len(selected) == 4 and len(sessions) == 4 and
                      sequences == [1, 1, 1, 1])
        else:
            passed = (len(selected) == 4 and len(sessions) == 1 and
                      all(isinstance(value, int) and not isinstance(value, bool)
                          for value in sequences) and
                      all(right == left + 1 for left, right in zip(
                          sequences, sequences[1:])))
        result[mode] = {
            "rows": len(selected),
            "distinct_session_count": len(sessions),
            "protocol_sequences": sequences,
            "result": "PASS" if passed else "INCONCLUSIVE",
        }
    result["overall_result"] = (
        "PASS" if all(result[mode]["result"] == "PASS" for mode in result)
        else "INCONCLUSIVE")
    return result


def verify(preregistration: Path, installation_checkpoint: Path,
           run_order_path: Path, restoration_checkpoint: Path,
           output: Path) -> dict[str, Any]:
    preregistration, installation_checkpoint, run_order_path, restoration_checkpoint, output = (
        path.resolve() for path in (
            preregistration, installation_checkpoint, run_order_path,
            restoration_checkpoint, output))
    plan = read_json(preregistration)
    if plan.get("schema") != PLAN_SCHEMA:
        raise ValueError("independent verifier requires a boot-mode preregistration")
    ports, identities = validate_frozen_plan(preregistration, plan)
    outputs = plan["outputs"]
    expected_paths = {
        "installation": (ROOT / outputs["installation_checkpoint"]).resolve(),
        "run order": (ROOT / outputs["run_order"]).resolve(),
        "restoration": (ROOT / outputs["restoration_checkpoint"]).resolve(),
        "verification": (ROOT / outputs["independent_verification"]).resolve(),
    }
    if (installation_checkpoint != expected_paths["installation"] or
            run_order_path != expected_paths["run order"] or
            restoration_checkpoint != expected_paths["restoration"] or
            output != expected_paths["verification"]):
        raise ValueError("one or more verification input/output paths differ from the frozen plan")

    installation = read_json(installation_checkpoint)
    run = read_json(run_order_path)
    restoration = read_json(restoration_checkpoint)
    plan_hash = sha256(preregistration)
    install_hash = sha256(installation_checkpoint)
    run_hash = sha256(run_order_path)
    restore_hash = sha256(restoration_checkpoint)
    schedule = expected_schedule(plan["randomization"]["seed_hex"])

    if (installation.get("schema") != INSTALL_SCHEMA or
            installation.get("result") != "PASS" or
            installation.get("preregistration_sha256") != plan_hash or
            installation.get("target_image_sha256") != plan["artifacts"]["rawburst019_target"]["image_sha256"] or
            installation.get("ports") != ports or
            installation.get("usb_identity_sha256_by_alias") != identities or
            [step.get("board_alias") for step in installation.get("steps", [])] != ["C"] or
            installation.get("installed_profiles_verified") is not True or
            installation.get("all_devices_radio_off_verified") is not True):
        raise ValueError("installation receipt does not prove exact C target and safe-off state")
    install_flash = installation["steps"][0].get("flash", {})
    _equal(install_flash.get("image_sha256"),
           plan["artifacts"]["rawburst019_target"]["image_sha256"],
           "installed target image hash")
    _equal(install_flash.get("readback_sha256"),
           plan["artifacts"]["rawburst019_target"]["image_sha256"],
           "installed target readback hash")
    if (install_flash.get("write_verify") != "PASS" or
            install_flash.get("readback_sha256_check") != "PASS"):
        raise ValueError("installation flash write/readback verification did not pass")

    if (run.get("schema") != RUN_SCHEMA or
            run.get("preregistration_sha256") != plan_hash or
            run.get("installation_checkpoint_sha256") != install_hash or
            run.get("ports") != ports or
            run.get("usb_identity_sha256_by_alias") != identities or
            run.get("expected_schedule") != schedule or
            run.get("connection_block_order") != plan["randomization"]["block_order"] or
            run.get("result") != "PASS" or
            run.get("completed_sequence_count") != len(schedule) or
            run.get("all_devices_radio_off_verified_before_restoration") is not True):
        raise ValueError("run order is incomplete or differs from the frozen design/off-state gate")
    captures = run.get("captures")
    if not isinstance(captures, list) or len(captures) != len(schedule):
        raise ValueError("run order must retain all eight capture rows")
    if not isinstance(run.get("created_utc"), str):
        raise ValueError("run order lacks a creation timestamp")
    datetime.fromisoformat(run["created_utc"].replace("Z", "+00:00"))
    if run.get("protocol_safety_probes", {}).get("result") != "PASS" or \
            run.get("protocol_safety_probes", {}).get("valid_go_sent") is not False:
        raise ValueError("negative token/lease probes did not pass without a valid GO")
    initial_status = run.get("initial_status", {})
    if set(initial_status) != set("ABC") or any(
            initial_status[alias].get("result") != "PASS" or
            initial_status[alias].get("radio_off_verified") is not True
            for alias in "ABC"):
        raise ValueError("run did not retain a passing all-board pre-capture off check")

    run_dir = run_order_path.parent
    observed_rows: list[dict[str, Any]] = []
    source_gate_results: list[str] = []
    nonces: set[str] = set()
    for index, (expected, row) in enumerate(zip(schedule, captures), start=1):
        if not isinstance(row, dict):
            raise ValueError(f"capture {index} row must be an object")
        for key, value in expected.items():
            _equal(row.get(key), value, f"capture {index} {key}")
        _equal(row.get("result"), "PASS", f"capture {index} result")
        _equal(row.get("sequence"), index, f"capture {index} run-order sequence")
        session_id = row.get("receiver_connection_session_id")
        if not isinstance(session_id, str) or len(session_id) != 16 or any(
                char not in "0123456789ABCDEF" for char in session_id):
            raise ValueError(f"capture {index} connection session identifier is malformed")
        if row.get("receiver_reinitialized_before_capture") is not True:
            raise ValueError(f"capture {index} lacks a per-row receiver INIT record")

        payload_path = run_file(row.get("payload_file"), run_dir=run_dir,
                                label=f"capture {index} RAW32 payload")
        sidecar_path = run_file(row.get("capture_receipt_file"), run_dir=run_dir,
                                label=f"capture {index} capture receipt")
        _equal(sidecar_path.resolve(), Path(f"{payload_path}.capture.json").resolve(),
               f"capture {index} adjacent sidecar")
        payload_hash = sha256(payload_path)
        sidecar_hash = sha256(sidecar_path)
        _equal(row.get("payload_sha256"), payload_hash, f"capture {index} payload SHA-256")
        _equal(row.get("capture_receipt_sha256"), sidecar_hash,
               f"capture {index} sidecar SHA-256")
        sidecar = read_json(sidecar_path)
        _equal(row.get("capture_result"), sidecar, f"capture {index} embedded sidecar")
        _equal(sidecar.get("payload_file"), payload_path.name,
               f"capture {index} sidecar payload name")
        _equal(sidecar.get("payload_sha256"), payload_hash,
               f"capture {index} sidecar payload hash")
        _equal(sidecar.get("result"), "PASS", f"capture {index} capture receipt result")
        _equal(sidecar.get("capture_port_usb_identity_sha256"), identities["C"],
               f"capture {index} receiver fingerprint")
        _equal(sidecar.get("source_port_usb_identity_sha256"), identities["B"],
               f"capture {index} source fingerprint")
        _equal(sidecar.get("sample_count"), plan["fixed_analysis"]["acquisition_integrity"][
            "required_sample_count_each"], f"capture {index} sample count")
        _equal(sidecar.get("channel"), 1, f"capture {index} channel")
        _equal(sidecar.get("device", {}).get("version"), "0.1.9",
               f"capture {index} receiver firmware")
        _equal(sidecar.get("receiver_preparation", {}).get("prefill"), "5AA",
               f"capture {index} prefill")
        _equal(sidecar.get("receiver_pll_offset_units_requested"), 0,
               f"capture {index} receiver PLL request")
        _equal(sidecar.get("source_pll_offset_units_requested"), 0,
               f"capture {index} source PLL request")
        _equal(sidecar.get("source_off_control"), expected["source_mode"] == "source-off",
               f"capture {index} source-off flag")
        protocol = sidecar.get("raw32_prepare_go", {})
        ready = protocol.get("ready_wire_fields", {})
        trailer = protocol.get("end_wire_fields", {})
        _equal(row.get("receiver_protocol_sequence"), sidecar.get("capture_sequence"),
               f"capture {index} protocol sequence link")
        _equal(ready.get("seq"), trailer.get("seq"), f"capture {index} READY/END sequence")
        nonce = ready.get("nonce")
        _equal(nonce, trailer.get("nonce"), f"capture {index} READY/END nonce")
        if not isinstance(nonce, str) or nonce in nonces:
            raise ValueError(f"capture {index} nonce is missing or repeated")
        nonces.add(nonce)
        iq, metadata = read_raw32(payload_path)
        _equal(int(iq.size), plan["fixed_analysis"]["acquisition_integrity"][
            "required_sample_count_each"], f"capture {index} strict replay count")
        _equal(metadata.get("source_capture_receipt"), sidecar,
               f"capture {index} strict replay receipt binding")
        if expected["source_mode"] == "bounded-active":
            if not _active_source_passes(sidecar):
                raise ValueError(f"capture {index} active source/GO/stop gate did not pass")
            source_gate_results.append("PASS")
        else:
            if not _off_source_passes(sidecar):
                raise ValueError(f"capture {index} source-off control did not pass")
            source_gate_results.append("PASS")
        observed_rows.append(row)

    session_records = run.get("connection_sessions")
    if not isinstance(session_records, list) or len(session_records) != 5:
        raise ValueError("run order must record one persistent open and four fresh opens")
    by_id = {row.get("receiver_connection_session_id"): row for row in session_records}
    if len(by_id) != len(session_records):
        raise ValueError("connection session IDs must be unique in the session ledger")
    for row in observed_rows:
        session = by_id.get(row["receiver_connection_session_id"])
        if not isinstance(session, dict):
            raise ValueError("capture row does not bind to a connection session ledger entry")
        _equal(session.get("receiver_connection_mode"), row["receiver_connection_mode"],
               "connection session mode")
        _equal(session.get("port"), ports["C"], "connection session port")
        _equal(session.get("baud"), 115200, "connection session baud")
        _equal(row.get("receiver_connection_open_count"), session.get("open_count_for_block"),
               "connection session open count")
    manipulation = _sequence_manipulation(observed_rows)
    _equal(run.get("connection_manipulation_check"), manipulation,
           "receiver boot/session manipulation check")

    restore_plan = plan["artifacts"]["restore_C"]
    restore_step = restoration.get("restoration_step", {})
    if (restoration.get("schema") != RESTORE_SCHEMA or
            restoration.get("result") != "PASS" or
            restoration.get("preregistration_sha256") != plan_hash or
            restoration.get("installation_checkpoint_sha256") != install_hash or
            restoration.get("run_order_sha256") != run_hash or
            restoration.get("ports") != ports or
            restoration.get("usb_identity_sha256_by_alias") != identities or
            restoration.get("restored_profile_verified_by_alias") != {"C": True} or
            restoration.get("all_devices_radio_off_verified") is not True or
            restore_step.get("image_sha256") != restore_plan["image_sha256"] or
            restore_step.get("post_restore_status", {}).get("radio_off_verified") is not True or
            restore_step.get("post_restore_status", {}).get("firmware", {}).get("version") != "0.1.5"):
        raise ValueError("restoration receipt does not prove exact C restoration and all-board off state")
    restore_flash = restore_step.get("flash", {})
    _equal(restore_flash.get("image_sha256"), restore_plan["image_sha256"],
           "restored C image hash")
    _equal(restore_flash.get("readback_sha256"), restore_plan["image_sha256"],
           "restored C readback hash")
    if (restore_flash.get("write_verify") != "PASS" or
            restore_flash.get("readback_sha256_check") != "PASS"):
        raise ValueError("C restoration write/readback verification did not pass")
    final_off = restoration.get("final_safe_off_status", {})
    if set(final_off) != set("ABC") or any(
            final_off[alias].get("result") != "PASS" or
            final_off[alias].get("radio_off_verified") is not True or
            final_off[alias].get("usb_identity_sha256") != identities[alias]
            for alias in "ABC"):
        raise ValueError("restoration lacks final fingerprint-bound A/B/C radio-off status")

    report = {
        "schema": VERIFY_SCHEMA,
        "result": "PASS",
        "verification_result": "PASS",
        "acquisition_integrity_result": "PASS",
        "source_state_validation_result": "PASS" if all(
            value == "PASS" for value in source_gate_results) else "FAIL",
        "restoration_result": "PASS",
        "connection_manipulation_check": manipulation,
        "preregistration_file": preregistration.relative_to(ROOT).as_posix(),
        "preregistration_sha256": plan_hash,
        "installation_checkpoint_file": installation_checkpoint.relative_to(ROOT).as_posix(),
        "installation_checkpoint_sha256": install_hash,
        "run_order_file": run_order_path.relative_to(ROOT).as_posix(),
        "run_order_sha256": run_hash,
        "restoration_checkpoint_file": restoration_checkpoint.relative_to(ROOT).as_posix(),
        "restoration_checkpoint_sha256": restore_hash,
        "capture_count": len(observed_rows),
        "payload_and_sidecar_hashes_verified": True,
        "raw32_replay_count": len(observed_rows),
        "unique_ready_nonces": len(nonces),
        "no_rf_calibration_claim": True,
        "interpretation_boundary": (
            "PASS verifies the frozen plan, all finite RAW32 records, commanded source-state "
            "and off controls, connection-session ledger, and exact C app-image restoration. "
            "The connection sequence is a host/session manipulation check; it does not prove "
            "a physical DTR edge, RF output, exact RF/capture overlap, calibrated sample rate, "
            "generic complex-I/Q semantics, or ambient-RF absence."),
    }
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--installation-checkpoint", type=Path, required=True)
    parser.add_argument("--run-order", type=Path, required=True)
    parser.add_argument("--restoration-checkpoint", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = verify(args.preregistration, args.installation_checkpoint,
                        args.run_order, args.restoration_checkpoint, args.output)
        if args.output.exists():
            raise FileExistsError("refusing to overwrite independent verification receipt")
        write_checkpoint(args.output, report)
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "result": report["result"],
        "captures": report["capture_count"],
        "acquisition_integrity": report["acquisition_integrity_result"],
        "source_state_validation": report["source_state_validation_result"],
        "restoration": report["restoration_result"],
        "connection_manipulation_check": report["connection_manipulation_check"]["overall_result"],
        "output": args.output.resolve().as_posix(),
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
