#!/usr/bin/env python3
"""Run one frozen BANK32 A/C receiver-station crossover campaign.

This runner has an independent plan/run schema. It reuses the earlier pilot's
identity-bound capture, bounded source, exact-image restoration and safe-off
primitives, but never invokes that pilot's 24-bank validator or run function.
An interrupted run can only be restored; it can never be resumed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.raw32_longcode_crossover import (  # noqa: E402
    ACTIVE_DURATION_MS,
    ACTIVE_EVENT_COUNT,
    BLOCK_COUNT,
    CAPTURE_COUNT,
    COMMAND_DURATION_CAP_MS,
    PositionConfirmationSequence,
    assignment_for_block,
    confirmation_token,
)
from sdr8266.serialbench import validate_candidate_fingerprint  # noqa: E402
import preregister_raw32_longcode_crossover as crossover_plan  # noqa: E402
import run_raw32_longcode_pilot as pilot_runner  # noqa: E402

RUN_SCHEMA = "sdr8266-raw32-longcode-crossover-run/2"
INSTALL_SCHEMA = "sdr8266-raw32-longcode-crossover-installation/1"
RESTORE_SCHEMA = "sdr8266-raw32-longcode-crossover-restoration/1"
OFF_PROBE_SCHEMA = "sdr8266-raw32-longcode-crossover-radio-off-probe/1"
POSITION_CONFIRM_SCHEMA = "sdr8266-raw32-longcode-crossover-position-confirmation/2"
OPERATOR_CONFIRMATION = "RUN-BOUNDED-2412-LONGCODE-CROSSOVER"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _relative(path: Path) -> str:
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def _read_json(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read {label}: {path}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a JSON object")
    return value


def _write_json(path: Path, value: dict[str, Any], *, exclusive: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(value, indent=2, sort_keys=True) + "\n"
    if exclusive:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        return
    temp: str | None = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="\n",
                                         dir=path.parent, prefix=path.name + ".",
                                         suffix=".tmp", delete=False) as handle:
            temp = handle.name
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
        temp = None
    finally:
        if temp is not None:
            try:
                Path(temp).unlink()
            except OSError:
                pass


class ActiveCommandBudget:
    """Conservatively reserve the full command duration before each TX attempt."""

    def __init__(self) -> None:
        self.attempts_reserved = 0
        self.duration_ms_reserved = 0

    def reserve_active_attempt(self) -> None:
        if (self.attempts_reserved >= ACTIVE_EVENT_COUNT or
                self.duration_ms_reserved + ACTIVE_DURATION_MS > COMMAND_DURATION_CAP_MS):
            raise RuntimeError("active START attempt would exceed 16 events / 49.6 s cap")
        self.attempts_reserved += 1
        self.duration_ms_reserved += ACTIVE_DURATION_MS


def _verify_plan(plan_path: Path, *, live: bool) -> tuple[dict[str, Any], str]:
    plan, plan_hash = crossover_plan.validate_frozen_plan(plan_path, live=live)
    return plan, plan_hash


def _verify_recovery_plan(plan_path: Path) -> tuple[dict[str, Any], str]:
    """Validate the frozen plan and restore artifacts without source-code gating."""
    return crossover_plan.validate_recovery_plan(plan_path)


def _resolve_ports(plan: dict[str, Any], overrides: dict[str, str | None]) -> dict[str, str]:
    return pilot_runner._resolve_ports(plan, overrides)


def _ports_and_identity_receipt(ports: dict[str, str], plan: dict[str, Any],
                                phase: str) -> dict[str, Any]:
    identities = plan["usb_identity_sha256_by_alias"]
    failures = pilot_runner._refresh_ports(ports, identities, require_all=True)
    for alias in "ABC":
        validate_candidate_fingerprint(ports[alias], identities[alias])
    return {
        "phase": phase,
        "ports": dict(ports),
        "usb_identity_sha256_by_alias": dict(identities),
        "identity_check": "PASS",
        "refresh_failures": failures,
    }


def identity_bound_radio_off_probe(ports: dict[str, str], plan: dict[str, Any],
                                   *, block: int | None, phase: str,
                                   probe_path: Path | None = None) -> dict[str, Any]:
    """Obtain a live identity-bound OFF proof on A/B/C and optionally persist it."""
    started = _utc_now()
    record: dict[str, Any] = {
        "schema": OFF_PROBE_SCHEMA,
        "result": "IN-PROGRESS",
        "created_utc": started,
        "block": block,
        "phase": phase,
        "claim_class": "PHYSICAL-LIVE-IDENTITY-BOUND-SAFE-OFF",
        "other_endpoints_opened": [],
    }
    try:
        record.update(_ports_and_identity_receipt(ports, plan, phase))
        safe_off = pilot_runner._target_safe_off(ports, plan)
        record["safe_off"] = safe_off
        all_off = safe_off.get("all_off") is True
        for alias in "ABC":
            item = safe_off.get(alias, {})
            if item.get("radio_off_verified") is not True or item.get("result") != "PASS":
                all_off = False
        record["result"] = "PASS" if all_off else "FAIL"
        record["all_three_radio_off"] = all_off
        record["post_ports_and_identity"] = _ports_and_identity_receipt(
            ports, plan, phase + "-post")
        record["completed_utc"] = _utc_now()
        if not all_off:
            record["error"] = "one or more identity-matched boards did not verify radio-off"
    except BaseException as exc:
        record["result"] = "FAIL"
        record["all_three_radio_off"] = False
        record["error"] = {"type": type(exc).__name__, "message": str(exc)}
        record["completed_utc"] = _utc_now()
    if probe_path is not None:
        _write_json(probe_path, record, exclusive=True)
    return record


def _probe_reference(path: Path) -> dict[str, Any]:
    return {"file": _relative(path), "sha256": _sha256(path)}


def _require_probe_pass(probe: dict[str, Any]) -> bool:
    return (probe.get("schema") == OFF_PROBE_SCHEMA and probe.get("result") == "PASS" and
            probe.get("all_three_radio_off") is True and
            probe.get("identity_check") == "PASS" and
            probe.get("post_ports_and_identity", {}).get("identity_check") == "PASS")


def _persist_position_confirmation(plan_path: Path, run_path: Path,
                                   run_receipt: dict[str, Any],
                                   sequence: PositionConfirmationSequence,
                                   ports: dict[str, str], plan: dict[str, Any],
                                   block: int, input_fn: Callable[[str], str],
                                   probe_fn: Callable[..., dict[str, Any]] | None = None
                                   ) -> dict[str, Any]:
    output_dir = plan_path.parent
    base = plan["outputs"]["off_probe_receipts"]
    confirmation_paths = plan["outputs"]["position_confirmations"]
    probe_refs: list[dict[str, Any]] = []
    probe_results: list[dict[str, Any]] = []
    phases = iter(("before", "after"))

    def all_off() -> bool:
        phase = next(phases)
        path = crossover_plan._repo_path(base[f"{block}:{phase}"], "block radio-off probe")
        probe = (probe_fn(ports, plan, block=block, phase=phase, probe_path=path)
                 if probe_fn is not None else
                 identity_bound_radio_off_probe(ports, plan, block=block, phase=phase,
                                                probe_path=path))
        if not path.is_file():
            _write_json(path, probe, exclusive=True)
        probe_results.append(probe)
        if path.is_file():
            probe_refs.append(_probe_reference(path))
        return _require_probe_pass(probe)

    try:
        position = sequence.confirm_next_block(block, all_radios_off=all_off,
                                                input_fn=input_fn)
    except BaseException:
        # Any probe that completed before an operator/type/off failure has
        # already been flushed to its exclusive receipt path.
        raise
    expected_assignment = assignment_for_block(plan["schedule"], block)
    if (position.get("block") != block or
            position.get("position_assignment_id") != expected_assignment["position_assignment_id"] or
            position.get("receiver_positions") != expected_assignment["receiver_positions"] or
            len(probe_refs) != 2 or len(probe_results) != 2 or
            any(not _require_probe_pass(item) for item in probe_results)):
        raise RuntimeError("block placement confirmation or before/after identity/off probes are incomplete")
    confirmation_path = crossover_plan._repo_path(
        confirmation_paths[str(block)], "block position confirmation")
    confirmation = {
        "schema": POSITION_CONFIRM_SCHEMA,
        "result": "PASS",
        "plan_sha256": _sha256(plan_path),
        "block": block,
        "position_assignment_id": expected_assignment["position_assignment_id"],
        "receiver_positions": expected_assignment["receiver_positions"],
        "operator_typed_confirmation": position["operator_typed_confirmation"],
        "position_geometry_sha256": plan["position_geometry_sha256"],
        "position_geometry": plan["position_geometry"],
        "off_probe_receipts": probe_refs,
        "off_probe_results": [item["result"] for item in probe_results],
        "created_utc": _utc_now(),
        "persisted_before_first_capture": True,
        "capture_count_at_persist": len(run_receipt["banks"]),
    }
    _write_json(confirmation_path, confirmation, exclusive=True)
    run_receipt["position_confirmations"].append({
        "block": block,
        **_probe_reference(confirmation_path),
        "position_assignment_id": expected_assignment["position_assignment_id"],
        "receiver_positions": expected_assignment["receiver_positions"],
        "off_probe_receipts": probe_refs,
        "persisted_before_first_capture": True,
    })
    run_receipt["last_confirmed_block"] = block
    _write_json(run_path, run_receipt)
    return confirmation


def _restoration_wrapper(plan: dict[str, Any], plan_hash: str,
                         helper_path: Path, wrapper_path: Path,
                         helper: dict[str, Any]) -> dict[str, Any]:
    helper_ref = {"file": _relative(helper_path), "sha256": _sha256(helper_path)}
    wrapper = {
        "schema": RESTORE_SCHEMA,
        "result": helper.get("result", "FAIL"),
        "created_utc": helper.get("created_utc", _utc_now()),
        "completed_utc": helper.get("completed_utc", _utc_now()),
        "preregistration_sha256": plan_hash,
        "helper_receipt": helper_ref,
        "restore_order": ["B", "A", "C"],
        "restored": helper.get("restored", {}),
        "final_safe_off": helper.get("final_safe_off", {}),
        "all_restored": helper.get("all_restored") is True,
        "all_board_radio_off": helper.get("all_board_radio_off") is True,
        "pre_restore_safe_off": helper.get("pre_restore_safe_off"),
        "recovery_checkpoint": helper.get("recovery_checkpoint"),
        "failures": helper.get("failures", []),
    }
    wrapper["result"] = ("PASS" if wrapper["all_restored"] and wrapper["all_board_radio_off"]
                         else "FAIL")
    _write_json(wrapper_path, wrapper)
    return wrapper


def _restore(plan: dict[str, Any], plan_hash: str, ports: dict[str, str],
             output_dir: Path, *, recovery_checkpoint: dict[str, Any] | None = None
             ) -> dict[str, Any]:
    helper_path = output_dir / "restoration-helper.json"
    wrapper_path = output_dir / "restoration.json"
    helper = pilot_runner._restore_all(
        ports, plan, helper_path, plan_hash=plan_hash,
        recovery_checkpoint=recovery_checkpoint)
    return _restoration_wrapper(plan, plan_hash, helper_path, wrapper_path, helper)


def _execute(plan_path: Path, plan: dict[str, Any], plan_hash: str,
             ports: dict[str, str], *, operator_confirmation: str,
             input_fn: Callable[[str], str] = input,
             probe_fn: Callable[..., dict[str, Any]] | None = None,
             capture_fn: Callable[..., dict[str, Any]] | None = None,
             install_fn: Callable[..., bool] | None = None,
             restore_fn: Callable[..., dict[str, Any]] | None = None,
             initial_probe_fn: Callable[..., dict[str, Any]] | None = None) -> dict[str, Any]:
    """Execute tested orchestration; low-level operations are injectable for mocks."""
    if operator_confirmation != OPERATOR_CONFIRMATION:
        raise PermissionError(f"explicit bounded-TX confirmation required: {OPERATOR_CONFIRMATION}")
    output_dir = plan_path.parent
    expected_existing = {crossover_plan._repo_path(plan["outputs"]["preregistration"],
                                                    "frozen crossover plan")}
    if set(output_dir.iterdir()) != expected_existing:
        raise FileExistsError("crossover plan output directory is not pristine; runs never resume")

    install_path = crossover_plan._repo_path(plan["outputs"]["installation"], "installation receipt")
    run_path = crossover_plan._repo_path(plan["outputs"]["run"], "run receipt")
    installation: dict[str, Any] = {
        "schema": INSTALL_SCHEMA,
        "result": "IN-PROGRESS",
        "created_utc": _utc_now(),
        "preregistration_file": _relative(plan_path),
        "preregistration_sha256": plan_hash,
        "ports": dict(ports),
        "usb_identity_sha256_by_alias": plan["usb_identity_sha256_by_alias"],
        "target_flash_attempted": False,
        "flash_attempted_any": False,
        "boards": {},
        "current_image_readback": None,
    }
    run_receipt: dict[str, Any] = {
        "schema": RUN_SCHEMA,
        "result": "NOT-RUN",
        "created_utc": _utc_now(),
        "preregistration_file": _relative(plan_path),
        "preregistration_sha256": plan_hash,
        "ports": dict(ports),
        "usb_identity_sha256_by_alias": plan["usb_identity_sha256_by_alias"],
        "schedule_seed": plan["schedule_seed"],
        "schedule": plan["schedule"],
        "position_geometry_sha256": plan["position_geometry_sha256"],
        "source_setup_sha256": plan["source_setup_sha256"],
        "position_effect_scope": plan["position_effect_scope"],
        "station_outcomes_are_pure_translation": False,
        "banks": [],
        "position_confirmations": [],
        "active_start_attempts": 0,
        "command_limits": {
            "max_active_events": ACTIVE_EVENT_COUNT,
            "max_commanded_duration_ms": COMMAND_DURATION_CAP_MS,
            "commanded_duration_per_event_ms": ACTIVE_DURATION_MS,
            "accounting": "reserve 3,100 ms per bounded-active capture before invoking its source-event path; command bound, not RF gate-time measurement",
            "active_operator_confirmation": OPERATOR_CONFIRMATION,
            "event_actual_rf_power_measured": False,
        },
        "interpretation_scope": {
            "host_timing_is_shared_rf_or_sample_clock": False,
            "absolute_rf_frequency_or_power_calibrated": False,
            "position_occupancy_changes_score": False,
            "position_effect_scope": plan["position_effect_scope"],
            "station_outcomes_are_pure_translation": False,
        },
        "restoration_receipt": "restoration.json",
    }
    _write_json(install_path, installation, exclusive=True)
    _write_json(run_path, run_receipt, exclusive=True)
    failure: str | None = None
    result: dict[str, Any] = run_receipt
    budget = ActiveCommandBudget()
    sequence = PositionConfirmationSequence(
        plan["schedule"], int(plan["schedule_seed"], 16), plan["position_geometry"])
    try:
        initial_probe_path = crossover_plan._repo_path(
            plan["outputs"]["preinstall_radio_off"], "pre-install radio-off receipt")
        initial_probe = (initial_probe_fn(ports, plan, block=None, phase="pre-install",
                                          probe_path=initial_probe_path)
                         if initial_probe_fn is not None else
                         identity_bound_radio_off_probe(ports, plan, block=None,
                                                        phase="pre-install",
                                                        probe_path=initial_probe_path))
        if not initial_probe_path.is_file():
            _write_json(initial_probe_path, initial_probe, exclusive=True)
        run_receipt["initial_identity_bound_radio_off"] = _probe_reference(initial_probe_path)
        if not _require_probe_pass(initial_probe):
            raise RuntimeError("fresh pre-install A/B/C identity-bound radio-off check failed")
        installation["initial_restore_profiles"] = pilot_runner.restore_helpers._live_restore_profiles(
            ports, plan) if install_fn is None else {"mocked": True}
        installation["current_image_readback"] = pilot_runner._validate_original_applications(ports, plan) \
            if install_fn is None else {"mocked": True}
        _write_json(install_path, installation)
        installation["target_flash_attempted"] = True
        installation["flash_attempted_any"] = True
        _write_json(install_path, installation)
        target_install = install_fn or pilot_runner._install_targets
        installed = target_install(ports, plan, installation, install_path)
        if not installed:
            run_receipt["result"] = "NOT-RUN_INSTALL-FAIL"
            failure = "target firmware installation failed; restoration follows"
        else:
            target_status: dict[str, Any] = {}
            for alias in "ABC":
                target_status[alias] = (
                    pilot_runner._verify_receiver_target(ports[alias], plan["usb_identity_sha256_by_alias"][alias])
                    if alias in "AC" else
                    pilot_runner._verify_target_tx(ports[alias], plan["usb_identity_sha256_by_alias"][alias])) \
                    if capture_fn is None else {"result": "PASS", "radio_off_verified": True,
                                                "mocked": True}
            run_receipt["target_status_before_run"] = target_status
            run_receipt["result"] = "IN-PROGRESS"
            _write_json(run_path, run_receipt)

            for block in range(1, BLOCK_COUNT + 1):
                confirmation = _persist_position_confirmation(
                    plan_path, run_path, run_receipt, sequence, ports, plan, block,
                    input_fn, probe_fn=probe_fn)
                confirmation_path = crossover_plan._repo_path(
                    plan["outputs"]["position_confirmations"][str(block)],
                    "block position confirmation")
                confirmation_ref = _probe_reference(confirmation_path)
                specs = [row for row in plan["schedule"] if row["block"] == block]
                for spec in specs:
                    pilot_runner._refresh_ports(
                        ports, plan["usb_identity_sha256_by_alias"], require_all=True)
                    run_receipt["ports"] = dict(ports)
                    if spec["condition"] == "bounded-active":
                        budget.reserve_active_attempt()
                    payload_path = output_dir / f"bank-{int(spec['sequence']):02d}.raw32"
                    source_state_path = payload_path.with_suffix(".source.json")
                    record: dict[str, Any] = {
                        **spec,
                        "result": "IN-PROGRESS",
                        "payload_file": payload_path.name,
                        "metadata_file": payload_path.with_suffix(".metadata.bin").name,
                        "bank_receipt_file": payload_path.with_suffix(".bank.json").name,
                        "source_state_file": source_state_path.name,
                        "position_confirmation_sha256": confirmation_ref["sha256"],
                        "position_confirmation_file": confirmation_ref["file"],
                        "started_utc": _utc_now(),
                    }
                    run_receipt["banks"].append(record)
                    _write_json(run_path, run_receipt)
                    capture = (capture_fn or pilot_runner._capture_one)(
                        spec, plan, ports, payload_path)
                    source_state = dict(capture.get("source_state") or {})
                    source_state["receiver_position"] = spec["receiver_position"]
                    source_state["position_assignment_id"] = spec["position_assignment_id"]
                    source_state["position_confirmation_sha256"] = confirmation_ref["sha256"]
                    _write_json(source_state_path, source_state, exclusive=True)
                    if (spec["condition"] == "bounded-active" and
                            source_state.get("start_command_attempted") is True):
                        run_receipt.setdefault("active_start_attempts", 0)
                        run_receipt["active_start_attempts"] += 1
                    bank_path = payload_path.with_suffix(".bank.json")
                    record.update({
                        "capture_result": "PASS" if capture.get("bank") else "FAIL",
                        "source_state_result": source_state.get("result"),
                        "source_event_attempted": bool(source_state.get("arm_command_attempted") or
                                                        source_state.get("start_command_attempted")),
                        "result": "PASS" if capture.get("result") == "PASS" else "FAIL",
                        "completed_utc": _utc_now(),
                        "artifacts": {
                            name: {"file": path.name, "bytes": path.stat().st_size,
                                   "sha256": _sha256(path)}
                            for name, path in {
                                "payload": payload_path,
                                "metadata": payload_path.with_suffix(".metadata.bin"),
                                "bank_receipt": bank_path,
                                "source_state": source_state_path,
                            }.items() if path.is_file()
                        },
                    })
                    if capture.get("failure"):
                        record["failure"] = capture["failure"]
                        failure = (f"capture {spec['capture_id']} stopped at first failure: "
                                   f"{capture['failure'].get('type')}: "
                                   f"{capture['failure'].get('message')}")
                    _write_json(run_path, run_receipt)
                    if record["result"] != "PASS" or record["source_state_result"] != "PASS":
                        failure = failure or f"capture {spec['capture_id']} failed its fixed event gate"
                        run_receipt["result"] = "STOPPED_FIRST_FAILURE"
                        break
                if failure is not None:
                    break
            run_receipt["active_event_count_reserved"] = budget.attempts_reserved
            run_receipt["commanded_duration_ms_reserved"] = budget.duration_ms_reserved
            if failure is None and len(run_receipt["banks"]) == CAPTURE_COUNT:
                run_receipt["result"] = "CAPTURED_ALL_48"
            else:
                run_receipt["result"] = "STOPPED_FIRST_FAILURE"
    except KeyboardInterrupt:
        failure = failure or "operator interrupted campaign; do not resume; source-off and restore are mandatory"
        run_receipt["result"] = "INTERRUPTED"
    except BaseException as exc:
        failure = failure or f"runner: {type(exc).__name__}: {exc}"
        run_receipt["runner_error"] = {"type": type(exc).__name__, "message": str(exc)}
        if run_receipt.get("result") == "NOT-RUN":
            run_receipt["result"] = "SETUP-FAIL"
        elif run_receipt.get("result") == "IN-PROGRESS":
            run_receipt["result"] = "STOPPED_FIRST_FAILURE"
    finally:
        run_receipt["active_event_count_reserved"] = budget.attempts_reserved
        run_receipt["commanded_duration_ms_reserved"] = budget.duration_ms_reserved
        if installation.get("flash_attempted_any") is True:
            try:
                restore = restore_fn or _restore
                restoration = restore(plan, plan_hash, ports, output_dir)
            except BaseException as exc:
                restoration = {
                    "schema": RESTORE_SCHEMA,
                    "result": "FAIL",
                    "all_restored": False,
                    "all_board_radio_off": False,
                    "unexpected_error": {"type": type(exc).__name__, "message": str(exc)},
                }
                try:
                    _write_json(output_dir / "restoration.json", restoration)
                except BaseException:
                    pass
        else:
            try:
                safe = pilot_runner._target_safe_off(ports, plan) if probe_fn is None else {
                    "all_off": False, "note": "mock fixture does not perform restoration"}
            except BaseException as exc:
                safe = {"all_off": False, "error": {"type": type(exc).__name__,
                                                       "message": str(exc)}}
            restoration = {
                "schema": RESTORE_SCHEMA,
                "result": "NOT-REQUIRED_NO-FLASH",
                "created_utc": _utc_now(),
                "final_safe_off": safe,
                "all_board_radio_off": safe.get("all_off") is True,
                "all_restored": False,
            }
            _write_json(output_dir / "restoration.json", restoration)
        run_receipt["restoration_result"] = restoration.get("result")
        run_receipt["all_restored"] = restoration.get("all_restored")
        run_receipt["all_restored_radios_off"] = restoration.get("all_board_radio_off")
        run_receipt["failure"] = failure
        run_receipt["completed_utc"] = _utc_now()
        if run_receipt.get("result") == "CAPTURED_ALL_48":
            run_receipt["result"] = "PASS" if restoration.get("result") == "PASS" else "FAIL_RESTORATION"
        try:
            _write_json(run_path, run_receipt)
        except BaseException as exc:
            run_receipt["final_receipt_write_error"] = f"{type(exc).__name__}: {exc}"
    return result


def run(plan_path: Path, *, operator_confirmation: str | None = None,
        port_a: str | None = None, port_b: str | None = None,
        port_c: str | None = None, input_fn: Callable[[str], str] = input,
        probe_fn: Callable[..., dict[str, Any]] | None = None,
        capture_fn: Callable[..., dict[str, Any]] | None = None,
        install_fn: Callable[..., bool] | None = None,
        restore_fn: Callable[..., dict[str, Any]] | None = None) -> dict[str, Any]:
    plan, plan_hash = _verify_plan(plan_path, live=True)
    if operator_confirmation != OPERATOR_CONFIRMATION:
        raise PermissionError(f"explicit bounded-TX confirmation required: {OPERATOR_CONFIRMATION}")
    ports = _resolve_ports(plan, {"A": port_a, "B": port_b, "C": port_c})
    return _execute(plan_path, plan, plan_hash, ports,
                    operator_confirmation=operator_confirmation,
                    input_fn=input_fn, probe_fn=probe_fn, capture_fn=capture_fn,
                    install_fn=install_fn, restore_fn=restore_fn)


def restore_only(plan_path: Path, checkpoint_path: Path, *,
                 port_a: str | None = None, port_b: str | None = None,
                 port_c: str | None = None) -> dict[str, Any]:
    """Recover exact images after interruption without restarting any capture."""
    plan, plan_hash = _verify_recovery_plan(plan_path)
    checkpoint_path = crossover_plan._repo_path(checkpoint_path, "installation checkpoint")
    expected_checkpoint = crossover_plan._repo_path(plan["outputs"]["installation"],
                                                   "frozen installation checkpoint")
    checkpoint = _read_json(checkpoint_path, "installation checkpoint")
    identities = plan["usb_identity_sha256_by_alias"]
    if (checkpoint_path != expected_checkpoint or checkpoint.get("schema") != INSTALL_SCHEMA or
            checkpoint.get("preregistration_sha256") != plan_hash or
            checkpoint.get("usb_identity_sha256_by_alias") != identities or
            checkpoint.get("flash_attempted_any") is not True):
        raise ValueError("restore-only requires this plan's exact installation checkpoint after a flash attempt")
    ports = _resolve_ports(plan, {"A": port_a, "B": port_b, "C": port_c})
    checkpoint_ref = {"file": _relative(checkpoint_path), "sha256": _sha256(checkpoint_path)}
    output_dir = plan_path.parent
    recovery_base = crossover_plan._repo_path(plan["outputs"]["restoration_recovery"],
                                              "restoration recovery output")
    prior = sorted(output_dir.glob("restoration-recovery*.json"))
    for path in prior:
        receipt = _read_json(path, "prior restoration recovery")
        if (receipt.get("preregistration_sha256") == plan_hash and
                receipt.get("recovery_checkpoint") == checkpoint_ref and
                receipt.get("result") == "PASS" and receipt.get("all_restored") is True and
                receipt.get("all_board_radio_off") is True):
            return receipt
    recovery_path = recovery_base if not prior else recovery_base.with_name(
        f"{recovery_base.stem}-{len(prior) + 1:02d}{recovery_base.suffix}")
    source_off: dict[str, Any]
    try:
        source_off = pilot_runner._force_source_off_for_recovery(
            ports["B"], identities["B"])
    except BaseException as exc:
        source_off = {"result": "FAIL", "radio_off_verified": False,
                      "error": {"type": type(exc).__name__, "message": str(exc)}}
    try:
        receiver_off = pilot_runner._target_safe_off(ports, plan)
    except BaseException as exc:
        receiver_off = {"all_off": False,
                        "error": {"type": type(exc).__name__, "message": str(exc)}}
    helper_candidates = sorted(output_dir.glob("restoration-helper-recovery*.json"))
    helper_path = (output_dir / "restoration-helper-recovery.json" if not helper_candidates else
                   output_dir / f"restoration-helper-recovery-{len(helper_candidates) + 1:02d}.json")
    helper = pilot_runner._restore_all(
        ports, plan, helper_path,
        plan_hash=plan_hash, recovery_checkpoint=checkpoint_ref)
    wrapper = _restoration_wrapper(
        plan, plan_hash, helper_path, recovery_path, helper)
    wrapper["schema"] = RESTORE_SCHEMA
    wrapper["recovery_checkpoint"] = checkpoint_ref
    wrapper["pre_recovery_source_estop"] = source_off
    wrapper["pre_recovery_receiver_safe_off"] = receiver_off
    _write_json(recovery_path, wrapper)
    run_path = crossover_plan._repo_path(plan["outputs"]["run"], "run receipt for recovery")
    if run_path.is_file():
        run_receipt = _read_json(run_path, "run receipt for recovery")
        if run_receipt.get("preregistration_sha256") != plan_hash:
            raise ValueError("existing run receipt does not bind the recovery plan")
        run_receipt["restoration_recovery_receipt"] = _relative(recovery_path)
        run_receipt["restoration_recovery_sha256"] = _sha256(recovery_path)
        run_receipt["restoration_recovery_helper"] = _relative(helper_path)
        run_receipt["restoration_recovery_helper_sha256"] = _sha256(helper_path)
        run_receipt["restoration_result"] = wrapper["result"]
        run_receipt["all_restored"] = wrapper["all_restored"]
        run_receipt["all_restored_radios_off"] = wrapper["all_board_radio_off"]
        run_receipt["updated_utc"] = _utc_now()
        _write_json(run_path, run_receipt)
    return wrapper


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--operator-confirmation",
                        help=f"required for campaign run: {OPERATOR_CONFIRMATION}")
    parser.add_argument("--restore-only", action="store_true",
                        help="restore exact A/B/C images from interrupted run; never resumes capture")
    parser.add_argument("--installation-checkpoint", type=Path)
    parser.add_argument("--port-a")
    parser.add_argument("--port-b")
    parser.add_argument("--port-c")
    args = parser.parse_args()
    if args.restore_only:
        if args.installation_checkpoint is None:
            parser.error("--restore-only requires --installation-checkpoint")
        result = restore_only(args.plan, args.installation_checkpoint,
                              port_a=args.port_a, port_b=args.port_b, port_c=args.port_c)
    else:
        if args.installation_checkpoint is not None:
            parser.error("--installation-checkpoint requires --restore-only")
        result = run(args.plan, operator_confirmation=args.operator_confirmation,
                     port_a=args.port_a, port_b=args.port_b, port_c=args.port_c)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("result") == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
