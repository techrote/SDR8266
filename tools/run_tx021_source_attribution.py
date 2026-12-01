#!/usr/bin/env python3
"""Run one frozen TX 0.1.21 source-state campaign and always recover B/C."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

from install_raw32_matched_receivers import (  # noqa: E402
    _install_image,
    _source_status,
)
from install_rawburst019_prepare_go_receivers import (  # noqa: E402
    _receiver_status as receiver019_status,
)
from preregister_tx021_source_attribution import (  # noqa: E402
    CONDITIONS,
    SCHEMA as PLAN_SCHEMA,
    _read_json,
    _sha256,
    validate_plan,
)
from sdr8266.rawburst_capture import (  # noqa: E402
    emergency_rawburst_off,
    identify_rawburst_port,
)
from sdr8266.rawburst019 import (  # noqa: E402
    emergency_rawburst019_off,
    identify_rawburst019_port,
)
from sdr8266.serialbench import (  # noqa: E402
    candidates as serial_candidates,
    hardware_id_fingerprint,
    validate_candidate_fingerprint,
)
from sdr8266.tx021capture import (  # noqa: E402
    TX021Peer,
    _public_info,
    capture_tx021_condition,
)

RUN_SCHEMA = "sdr8266-tx021-source-state-run-order/1"
INSTALL_SCHEMA = "sdr8266-tx021-source-state-installation/1"
RESTORE_SCHEMA = "sdr8266-tx021-source-state-restoration/1"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _checkpoint(path: Path, value: dict[str, Any]) -> None:
    """Atomically replace a JSON checkpoint and fsync it before continuing."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")
    fd, temp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    temp_path = Path(temp_name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_path, path)
    finally:
        if temp_path.exists():
            temp_path.unlink()


def _claim_campaign(root: Path, plan_path: Path, plan: dict[str, Any],
                    plan_sha256: str) -> tuple[Path, str]:
    """Atomically reserve this one-shot campaign before any device operation.

    The claim remains after success or a crash, so a frozen TX schedule cannot
    be replayed implicitly. Recovery from an abandoned claim requires review and
    a newly frozen plan with a new output root.
    """
    claim_path = root / ".execution-claim.json"
    root.mkdir(parents=True, exist_ok=True)
    claim = {
        "schema": "sdr8266-physical-campaign-exclusive-claim/1",
        "mission": plan["mission"],
        "preregistration_file": plan_path.relative_to(ROOT).as_posix(),
        "preregistration_sha256": plan_sha256,
        "claimed_utc": _now(),
        "replay_policy": "persistent claim; inspect evidence and freeze a new plan to retry",
    }
    data = (json.dumps(claim, indent=2, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")
    try:
        with claim_path.open("xb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
    except FileExistsError as exc:
        raise FileExistsError(
            f"campaign already has a persistent execution claim: {claim_path}; "
            "inspect its receipts and freeze a new plan rather than replaying it") from exc
    return claim_path, hashlib.sha256(data).hexdigest().upper()


def _repo_path(relative: str) -> Path:
    candidate = Path(relative)
    if candidate.is_absolute() or ".." in candidate.parts:
        raise ValueError(f"planned repository path is not relative: {relative}")
    path = (ROOT / candidate).resolve()
    try:
        path.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ValueError(f"planned path escapes the repository: {relative}") from exc
    return path


def _age_check(plan: dict[str, Any]) -> None:
    created = datetime.fromisoformat(
        str(plan["preflight_collection"]["created_utc"]).replace("Z", "+00:00"))
    age = datetime.now(timezone.utc) - created.astimezone(timezone.utc)
    if age.total_seconds() < -300:
        raise ValueError("preflight timestamp is more than five minutes in the future")
    if age.total_seconds() > 30 * 60:
        raise ValueError("fresh A/B/C preflight is older than 30 minutes; collect a new status-only preflight")


@dataclass
class CampaignOperations:
    """Injection points for offline mocked scheduling and hardware-free tests."""

    fingerprint: Callable[[dict[str, Any], str], Any]
    initial_status: Callable[[dict[str, Any], str], dict[str, Any]]
    install_target: Callable[[dict[str, Any], str], dict[str, Any]]
    verify_target: Callable[[dict[str, Any], str], dict[str, Any]]
    capture: Callable[[dict[str, Any], Path], dict[str, Any]]
    safe_off: Callable[[dict[str, Any], str], dict[str, Any]]
    restore: Callable[[dict[str, Any], str], dict[str, Any]]
    verify_restored: Callable[[dict[str, Any], str], dict[str, Any]]
    enumerate_candidates: Callable[[], list[dict[str, Any]]] | None = None


def _current_ch340_enumeration() -> list[dict[str, Any]]:
    """Read the current bridge inventory without opening any serial port."""
    result = []
    for item in serial_candidates():
        result.append({
            "port": str(item["port"]),
            "identity_sha256": hardware_id_fingerprint(item.get("hardware_id")),
            "description": item.get("description"),
        })
    return result


def _port_identity(plan: dict[str, Any], alias: str) -> tuple[str, str]:
    ports = plan["device_scope"]["selected_ports"]
    identities = plan["device_scope"]["usb_identity_sha256_by_alias"]
    return str(ports[alias]), str(identities[alias])


def _read_tx021_off(port: str, identity: str) -> dict[str, Any]:
    validate_candidate_fingerprint(port, identity)
    from sdr8266.rawburst_capture import _connect

    with _connect(port, 115200, timeout=0.2) as ser:
        peer = TX021Peer(ser)
        try:
            info = peer.preflight()
        except Exception:
            if not peer.device_identity_verified:
                return {"result": "FAIL", "radio_off_verified": False,
                        "identity_verified": False,
                        "firmware": _public_info(peer.last_info) if peer.last_info else None}
            recovery = peer.abort()
            return {"result": "PASS" if recovery.get("radio_off_verified") is True else "FAIL",
                    "radio_off_verified": recovery.get("radio_off_verified") is True,
                    "recovery": recovery, "firmware": recovery.get("final_firmware")}
    return {"result": "PASS", "radio_off_verified": True, "firmware": info}


def _positive_b_off(port: str, identity: str) -> dict[str, Any]:
    """Safely stop only the exact authorized TX 0.1.18 or TX 0.1.21 profile."""
    status021 = _read_tx021_off(port, identity)
    if status021.get("firmware", {}).get("version") == "0.1.21":
        validate_candidate_fingerprint(port, identity)
        from sdr8266.rawburst_capture import _connect

        with _connect(port, 115200, timeout=0.2) as ser:
            peer = TX021Peer(ser)
            try:
                peer.preflight()
            except Exception:
                if not peer.device_identity_verified:
                    raise
                off = peer.abort()
            else:
                off = peer.finish()
        if off.get("radio_off_verified") is not True:
            raise RuntimeError("Board B TX 0.1.21 ESTOP did not verify radio-off")
        return {"result": "PASS", **off}
    if status021.get("firmware", {}).get("version") == "0.1.18":
        status = _source_status(port, action="estop", identity_sha256=identity)
        if status.get("radio_off_verified") is not True:
            raise RuntimeError("Board B TX 0.1.18 ESTOP did not verify radio-off")
        return status
    raise RuntimeError("Board B status does not positively identify TX 0.1.18 or 0.1.21")


def _physical_operations() -> CampaignOperations:
    def fingerprint(plan: dict[str, Any], alias: str) -> None:
        port, identity = _port_identity(plan, alias)
        validate_candidate_fingerprint(port, identity)

    def initial_status(plan: dict[str, Any], alias: str) -> dict[str, Any]:
        port, identity = _port_identity(plan, alias)
        validate_candidate_fingerprint(port, identity)
        if alias == "B":
            result = _source_status(port, action="status", identity_sha256=identity)
            if (result.get("firmware", {}).get("version") != "0.1.18" or
                    result.get("radio_off_verified") is not True):
                raise RuntimeError("Board B must freshly identify as stopped TX 0.1.18")
            return result
        baud, version = (115200, "0.1.3") if alias == "A" else (460800, "0.1.5")
        info = identify_rawburst_port(port, baud=baud)
        if (info.get("firmware") != "sdr8266-rawburst" or info.get("version") != version or
                info.get("chip") != "ESP8266EX" or info.get("flash_bytes") != 4_194_304 or
                info.get("radio") != "off" or info.get("channel") != 0 or
                info.get("rx_pll_offset_units") != 0):
            raise RuntimeError(f"Board {alias} failed its expected pre-install firmware/off profile")
        return {"result": "PASS", "firmware": info, "host_baud": baud,
                "radio_off_verified": True, "usb_identity_sha256": identity}

    def install_target(plan: dict[str, Any], alias: str) -> dict[str, Any]:
        if alias not in {"A", "B", "C"}:
            raise ValueError("target image alias must be one of Boards A/B/C")
        port, identity = _port_identity(plan, alias)
        artifact = plan["artifacts"][f"target_{alias}"]
        validate_candidate_fingerprint(port, identity)
        return _install_image(port, artifact, identity)

    def verify_target(plan: dict[str, Any], alias: str) -> dict[str, Any]:
        port, identity = _port_identity(plan, alias)
        validate_candidate_fingerprint(port, identity)
        if alias == "B":
            status = _read_tx021_off(port, identity)
            if status.get("recovery") is not None:
                status["result"] = "FAIL"
            return status
        return receiver019_status(alias, port, identity, version="0.1.9", baud=115200)

    def capture(plan: dict[str, Any], row: dict[str, Any], output: Path) -> dict[str, Any]:
        source_port, source_id = _port_identity(plan, "B")
        receiver_alias = row.get("receiver_alias", "C")
        if receiver_alias not in {"A", "C"}:
            raise ValueError("planned receiver alias must be Board A or Board C")
        receiver_port, receiver_id = _port_identity(plan, receiver_alias)
        return capture_tx021_condition(
            source_port=source_port, receiver_port=receiver_port,
            source_usb_identity_sha256=source_id,
            receiver_usb_identity_sha256=receiver_id,
            condition=row["condition"], output_path=output,
            source_alias="B", receiver_alias=receiver_alias,
            source_label="Board B fixed TX 0.1.21 channel-1 source-state comparison",
            channel=1, sample_count=2048,
            sample_rate_hz=float(row["sample_rate_hz_user_supplied"]),
            prefill=int(row["prefill"], 16), nonce=row["nonce"], encoding="raw32")

    def safe_off(plan: dict[str, Any], alias: str) -> dict[str, Any]:
        port, identity = _port_identity(plan, alias)
        validate_candidate_fingerprint(port, identity)
        if alias == "B":
            return _positive_b_off(port, identity)
        if alias == "A":
            attempts = []
            try:
                off = emergency_rawburst019_off(
                    port, baud=115200, expected_usb_identity_sha256=identity)
            except Exception as error019:
                attempts.append({"baud": 115200, "profile": "0.1.9", "error": str(error019)})
                validate_candidate_fingerprint(port, identity)
                off = emergency_rawburst_off(port, baud=115200)
            return {"result": "PASS" if off.get("radio_off_verified") is True else "FAIL",
                    "radio_off_verified": off.get("radio_off_verified") is True,
                    "firmware": off.get("firmware"), "off_command": off,
                    "attempts": attempts}
        attempts = []
        for baud in (115200, 460800):
            validate_candidate_fingerprint(port, identity)
            try:
                off = emergency_rawburst019_off(
                    port, baud=baud, expected_usb_identity_sha256=identity)
            except Exception as error019:
                attempts.append({"baud": baud, "profile": "0.1.9", "error": str(error019)})
                validate_candidate_fingerprint(port, identity)
                off = emergency_rawburst_off(port, baud=baud)
            if off.get("radio_off_verified") is True:
                return {"result": "PASS", "radio_off_verified": True,
                        "firmware": off.get("firmware"), "off_command": off,
                        "attempts": attempts}
            attempts.append({"baud": baud, "error": "radio-off readback failed"})
        raise RuntimeError(f"Board {alias} safe-off failed: {attempts}")

    def restore(plan: dict[str, Any], alias: str) -> dict[str, Any]:
        if alias not in {"A", "B", "C"}:
            raise ValueError("restore alias must be one of Boards A/B/C")
        port, identity = _port_identity(plan, alias)
        # Preserve failed safe-off/profile evidence but still attempt exact
        # application-image recovery after rechecking the stable bridge ID.
        try:
            pre_restore_off = safe_off(plan, alias)
        except (Exception, KeyboardInterrupt) as exc:
            pre_restore_off = {
                "result": "FAIL", "radio_off_verified": False,
                "error": {"type": type(exc).__name__, "message": str(exc)},
                "recovery_action": "continue exact image restore after fresh USB fingerprint match",
            }
        validate_candidate_fingerprint(port, identity)
        artifact = plan["artifacts"][f"restore_{alias}"]
        flash = _install_image(port, artifact, identity)
        status = verify_restored(plan, alias)
        if (flash.get("readback_sha256") != artifact["image_sha256"] or
                flash.get("readback_bytes") != artifact["bytes"] or
                status.get("radio_off_verified") is not True):
            raise RuntimeError(f"Board {alias} exact image readback/profile/off verification failed")
        return {"result": "PASS", "board_alias": alias, "image_file": artifact["image_file"],
                "expected_image_sha256": artifact["image_sha256"],
                "flash_readback": flash, "pre_restore_safe_off": pre_restore_off,
                "restored_status": status, "radio_off_verified": True,
                "restoration_scope": "exact application image readback; not full-flash restoration"}

    def verify_restored(plan: dict[str, Any], alias: str) -> dict[str, Any]:
        port, identity = _port_identity(plan, alias)
        validate_candidate_fingerprint(port, identity)
        if alias == "A":
            info = identify_rawburst_port(port, baud=115200)
            good = (info.get("firmware") == "sdr8266-rawburst" and
                    info.get("version") == "0.1.3" and info.get("cpu_mhz") == 80 and
                    info.get("radio") == "off" and info.get("channel") == 0 and
                    info.get("rx_pll_offset_units") == 0)
            return {"result": "PASS" if good else "FAIL", "radio_off_verified": good,
                    "host_baud": 115200, "firmware": info,
                    "usb_identity_sha256": identity}
        if alias == "B":
            status = _source_status(port, action="status", identity_sha256=identity)
            good = status.get("firmware", {}).get("version") == "0.1.18" and \
                status.get("radio_off_verified") is True and \
                status.get("shutdown_checks_passed") is True
        else:
            status = {"firmware": identify_rawburst_port(port, baud=460800),
                      "host_baud": 460800}
            info = status["firmware"]
            good = (info.get("firmware") == "sdr8266-rawburst" and
                    info.get("version") == "0.1.5" and info.get("cpu_mhz") == 160 and
                    info.get("radio") == "off" and info.get("channel") == 0 and
                    info.get("rx_pll_offset_units") == 0)
        return {**status, "result": "PASS" if good else "FAIL",
                "radio_off_verified": bool(good), "usb_identity_sha256": identity}

    return CampaignOperations(fingerprint=fingerprint, initial_status=initial_status,
                              install_target=install_target, verify_target=verify_target,
                              capture=capture, safe_off=safe_off, restore=restore,
                              verify_restored=verify_restored,
                              enumerate_candidates=_current_ch340_enumeration)


def _expected_output(plan: dict[str, Any], key: str) -> Path:
    return _repo_path(plan["outputs"][key])


def _capture_output(root: Path, row: dict[str, Any]) -> Path:
    relative = Path(row["payload"])
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("planned capture payload must remain under the campaign root")
    path = (root / relative).resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError as exc:
        raise ValueError("capture payload escapes campaign root") from exc
    return path


def _preflight_capture_paths(root: Path, schedule: list[dict[str, Any]]) -> None:
    """Check every payload and adjacent receipt/failure name before touching hardware."""
    claimed: set[Path] = set()
    for row in schedule:
        payload = _capture_output(root, row)
        sidecar = Path(f"{payload}.capture.json")
        failure = payload.with_suffix(payload.suffix + ".failure.json")
        for path in (payload, sidecar, failure):
            normalized = path.resolve()
            if normalized in claimed:
                raise ValueError(f"schedule reuses a payload/receipt path: {path}")
            claimed.add(normalized)
            if path.exists():
                raise FileExistsError(f"refusing to overwrite pre-existing campaign output: {path}")


def _resolve_runtime_ports(plan: dict[str, Any],
                           enumeration: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
    expected = plan["device_scope"]["usb_identity_sha256_by_alias"]
    ports_seen: set[str] = set()
    for item in enumeration:
        port = str(item.get("port", ""))
        if not port or port.casefold() in ports_seen:
            raise RuntimeError("fresh CH340 enumeration contains a missing or duplicate port name")
        ports_seen.add(port.casefold())
    resolved: dict[str, str] = {}
    matched: dict[str, str] = {}
    for alias in "ABC":
        identity = expected[alias]
        hits = [item for item in enumeration if item.get("identity_sha256") == identity]
        if len(hits) != 1:
            raise RuntimeError(
                f"fresh enumeration must contain exactly one bridge matching Board {alias}'s archived fingerprint")
        resolved[alias] = str(hits[0]["port"])
        matched[alias] = identity
    if len({port.casefold() for port in resolved.values()}) != 3:
        raise RuntimeError("fresh fingerprint mapping aliases more than one board to the same port")
    selected = {port.casefold() for port in resolved.values()}
    unmatched = [dict(item) for item in enumeration
                 if str(item["port"]).casefold() not in selected]
    runtime_plan = copy.deepcopy(plan)
    runtime_plan["device_scope"]["selected_ports"] = resolved
    aliases_by_port = {port.casefold(): alias for alias, port in resolved.items()}
    candidate_log: list[dict[str, Any]] = []
    unmatched_log: list[dict[str, Any]] = []
    for item in enumeration:
        port = str(item["port"])
        alias = aliases_by_port.get(port.casefold())
        if alias is None:
            candidate_log.append({"port": port, "matched_alias": None, "opened": False})
            unmatched_log.append({"port": port, "opened": False,
                                  "status": "unmatched; left unopened"})
        else:
            candidate_log.append({
                "port": port, "matched_alias": alias,
                "identity_sha256": expected[alias],
            })
    receipt = {
        "result": "PASS",
        "candidates": candidate_log,
        "matched_ports_by_alias": resolved,
        "matched_identity_sha256_by_alias": matched,
        "unopened_unmatched_candidates": unmatched_log,
        "mapping_basis": "archived USB fingerprint; COM port strings are current locators only",
    }
    return runtime_plan, receipt


def _bind_campaign_row(plan: dict[str, Any], row: dict[str, Any], output: Path,
                       plan_sha: str) -> tuple[dict[str, Any], str, str]:
    sidecar = Path(f"{output}.capture.json")
    receipt = _read_json(sidecar)
    payload_sha = _sha256(output)
    schedule_row = {
        key: row[key] for key in (
            "sequence", "block", "permutation", "position_in_block",
            "condition_position_in_receiver_block", "receiver_order_position",
            "receiver_alias", "receiver_identity_sha256", "condition", "prefill",
            "nonce", "payload", "channel", "sample_count",
        "sample_rate_hz_user_supplied", "source_alias", "source_identity_sha256")
        if key in row
    }
    schedule_sha = hashlib.sha256(json.dumps(
        schedule_row, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")).hexdigest().upper()
    binding = {
        "schema": "sdr8266-tx021-capture-row-binding/1",
        "preregistration_sha256": plan_sha,
        "global_sequence": row["sequence"],
        "block": row["block"],
        "permutation": row.get("permutation"),
        "position_in_block": row["position_in_block"],
        "receiver_order_position": row.get("receiver_order_position"),
        "receiver_alias": row.get("receiver_alias", "C"),
        "receiver_identity_sha256": row.get("receiver_identity_sha256"),
        "source_identity_sha256": row.get("source_identity_sha256"),
        "condition": row["condition"],
        "prefill": row["prefill"],
        "planned_host_nonce": row["nonce"],
        "payload_path": output.relative_to(ROOT).as_posix(),
        "payload_sha256": payload_sha,
        "planned_schedule_row_sha256": schedule_sha,
        "firmware_capture_sequence": receipt.get("capture_sequence"),
        "firmware_sequence_is_separate_from_global_sequence": True,
    }
    receipt["campaign_row_binding"] = binding
    _checkpoint(sidecar, receipt)
    return binding, payload_sha, _sha256(sidecar)


def run_campaign(preregistration_path: Path, *, allow_bounded_active: bool = False,
                 operations: CampaignOperations | None = None) -> dict[str, Any]:
    """Execute the plan once; first row failure stops, and cleanup always runs."""
    # This is intentionally the first branch: no plan-dependent device open,
    # install, or command is reachable unless the operator supplied this flag.
    if allow_bounded_active is not True:
        raise PermissionError("physical campaign requires explicit --allow-bounded-active opt-in")
    plan_path = Path(preregistration_path).resolve()
    plan = _read_json(plan_path)
    validate_plan(plan_path, plan)
    _age_check(plan)
    root = _repo_path(plan["outputs"]["root"])
    claim_path = root / ".execution-claim.json"
    if claim_path.exists():
        raise FileExistsError(
            f"campaign already has a persistent execution claim: {claim_path}; "
            "inspect its receipts and freeze a new plan rather than replaying it")
    if root.exists():
        plan_file = plan_path.resolve()
        existing = [path for path in root.rglob("*") if path.is_file() and
                    path.resolve() != plan_file]
        if existing:
            raise FileExistsError(f"campaign outputs already exist: {existing[0]}")
    install_path = _expected_output(plan, "installation")
    run_path = _expected_output(plan, "run_order")
    restore_path = _expected_output(plan, "restoration")
    analysis_path = _expected_output(plan, "analysis")
    for output in (install_path, run_path, restore_path, analysis_path):
        if output.exists():
            raise FileExistsError(f"refusing to overwrite campaign receipt: {output}")
    schedule = plan.get("schedule")
    if not isinstance(schedule, list) or not schedule:
        raise ValueError("frozen plan has no capture schedule")
    # Check every planned destination before the first identity or status
    # operation.  A stale late-row file must never be discovered mid-session.
    _preflight_capture_paths(root, schedule)

    plan_sha = _sha256(plan_path)
    claim_path, claim_sha = _claim_campaign(root, plan_path, plan, plan_sha)
    # Recheck after the exclusive claim so no output created by a racing process
    # can be overwritten after this process wins the campaign reservation.
    for output in (install_path, run_path, restore_path, analysis_path):
        if output.exists():
            raise FileExistsError(f"refusing to overwrite campaign receipt after claim: {output}")
    _preflight_capture_paths(root, schedule)

    implementation = operations or _physical_operations()
    ports = dict(plan["device_scope"]["selected_ports"])
    identities = dict(plan["device_scope"]["usb_identity_sha256_by_alias"])
    run_order: dict[str, Any] = {
        "schema": RUN_SCHEMA, "mission": plan["mission"], "result": "RUNNING",
        "created_utc": _now(), "preregistration_file": plan_path.relative_to(ROOT).as_posix(),
        "preregistration_sha256": plan_sha, "ports": ports,
        "usb_identity_sha256_by_alias": identities,
        "custom_tx_operator_opt_in": "--allow-bounded-active supplied",
        "execution_claim_file": claim_path.relative_to(ROOT).as_posix(),
        "execution_claim_sha256": claim_sha,
        "planned_port_locators": ports,
        "fresh_enumeration": None,
        "preflight_status": {}, "installation_file": install_path.relative_to(ROOT).as_posix(),
        "installation_attempted_aliases": [],
        "captures": [], "completed_sequence_count": 0,
        "failure": None, "first_failed_sequence": None,
        "capture_retry_count": 0,
        "stop_rule": "first failed row; no retries or replacement rows",
        "all_devices_radio_off_verified": False,
        "restoration_file": restore_path.relative_to(ROOT).as_posix(),
        "calibrated_interpretation": "NOT-CALIBRATED",
    }
    installation: dict[str, Any] = {
        "schema": INSTALL_SCHEMA, "result": "RUNNING", "created_utc": _now(),
        "preregistration_sha256": plan_sha, "ports": ports,
        "usb_identity_sha256_by_alias": identities,
        "steps": [], "attempted_target_aliases": [], "target_profiles_verified": False,
    }
    restoration: dict[str, Any] = {
        "schema": RESTORE_SCHEMA, "result": "NOT-RUN", "created_utc": _now(),
        "preregistration_sha256": plan_sha,
        "exact_application_image_readback_required": True,
        "safe_off": {}, "restored_profiles": {}, "final_status": {},
        "all_devices_radio_off_verified": False,
        "full_flash_restoration": False,
        "checkpoint_errors": [],
    }
    root.mkdir(parents=True, exist_ok=True)
    (root / "captures").mkdir(parents=True, exist_ok=True)
    _checkpoint(run_path, run_order)
    _checkpoint(install_path, installation)
    identities_verified = False
    restoration_receipt_written = False
    restoration_receipt_sha256: str | None = None
    failure: dict[str, Any] | None = None
    runtime_plan = plan
    try:
        # Enumerate bridge metadata without opening any serial port.  Map all
        # three boards by the archived fingerprint; unmatched candidates are
        # retained in the receipt and are never used by this runner.
        enumerate_candidates = (implementation.enumerate_candidates or
                                _current_ch340_enumeration)
        enumeration = enumerate_candidates()
        runtime_plan, enumeration_receipt = _resolve_runtime_ports(plan, enumeration)
        run_order["fresh_enumeration"] = enumeration_receipt
        ports = dict(runtime_plan["device_scope"]["selected_ports"])
        run_order["ports"] = ports
        installation["ports"] = ports
        _checkpoint(run_path, run_order)
        _checkpoint(install_path, installation)
        # Fingerprint match every board immediately before the first serial
        # status open.  The current port names are only locators.
        for alias in "ABC":
            implementation.fingerprint(runtime_plan, alias)
        identities_verified = True
        for alias in "ABC":
            status = implementation.initial_status(runtime_plan, alias)
            if status.get("radio_off_verified") is not True:
                raise RuntimeError(f"Board {alias} did not pass fresh radio-off preflight")
            run_order["preflight_status"][alias] = status
            _checkpoint(run_path, run_order)

        installation_order = plan.get("installation_order", ["B", "C"])
        if (not isinstance(installation_order, list) or
                any(alias not in {"A", "B", "C"} for alias in installation_order) or
                len(set(installation_order)) != len(installation_order)):
            raise ValueError("plan installation_order must contain distinct Boards A/B/C")
        for alias in installation_order:
            step: dict[str, Any] = {"board_alias": alias, "target": plan["artifacts"][f"target_{alias}"]}
            installation["attempted_target_aliases"].append(alias)
            run_order["installation_attempted_aliases"] = list(
                installation["attempted_target_aliases"])
            installation["in_progress_board"] = alias
            _checkpoint(install_path, installation)
            _checkpoint(run_path, run_order)
            try:
                flash = implementation.install_target(runtime_plan, alias)
                profile = implementation.verify_target(runtime_plan, alias)
                if (profile.get("result") != "PASS" or
                        profile.get("radio_off_verified") is not True):
                    raise RuntimeError(f"Board {alias} target profile did not verify radio-off")
                step.update({"result": "PASS", "flash": flash, "post_install_status": profile})
            except (Exception, KeyboardInterrupt) as exc:
                step.update({"result": "FAIL", "error": {
                    "type": type(exc).__name__, "message": str(exc)}})
                installation["steps"].append(step)
                installation["result"] = "FAIL"
                installation["in_progress_board"] = None
                _checkpoint(install_path, installation)
                raise
            installation["steps"].append(step)
            installation["in_progress_board"] = None
            _checkpoint(install_path, installation)
        installation["result"] = "PASS"
        installation["target_profiles_verified"] = True
        _checkpoint(install_path, installation)
        run_order["installation_result"] = "PASS"
        _checkpoint(run_path, run_order)

        for row in schedule:
            output = _capture_output(root, row)
            record = {key: row[key] for key in (
                "sequence", "block", "permutation", "position_in_block", "condition",
                "prefill", "nonce", "receiver_alias", "receiver_identity_sha256",
                "source_identity_sha256",
                "condition_position_in_receiver_block", "receiver_order_position")
                      if key in row}
            record.update({"result": "RUNNING", "payload": output.relative_to(ROOT).as_posix()})
            run_order["captures"].append(record)
            _checkpoint(run_path, run_order)
            try:
                capture_receipt = implementation.capture(runtime_plan, row, output)
                if (capture_receipt.get("result") != "PASS" or
                        capture_receipt.get("overall_condition_result") != "PASS"):
                    raise RuntimeError("capture helper returned without a complete PASS condition receipt")
                sidecar = Path(f"{output}.capture.json")
                if not sidecar.is_file():
                    raise RuntimeError("capture helper did not preserve its adjacent sidecar")
                binding, payload_hash, sidecar_hash = _bind_campaign_row(
                    runtime_plan, row, output, plan_sha)
                record.update({"result": "PASS", "capture_sidecar": sidecar.relative_to(ROOT).as_posix(),
                               "capture_sidecar_sha256": sidecar_hash,
                               "payload_sha256": payload_hash,
                               "planned_schedule_row_sha256": binding["planned_schedule_row_sha256"]})
            except (Exception, KeyboardInterrupt) as exc:
                failure_path = output.with_suffix(output.suffix + ".failure.json")
                capture_sidecar = Path(f"{output}.capture.json")
                capture_attempt = None
                try:
                    if capture_sidecar.is_file():
                        capture_attempt = _read_json(capture_sidecar)
                    elif failure_path.is_file():
                        capture_attempt = _read_json(failure_path)
                except (Exception, KeyboardInterrupt) as attempt_error:
                    capture_attempt = {
                        "error": {"type": type(attempt_error).__name__,
                                  "message": str(attempt_error)},
                        "evidence_read": "FAIL",
                    }
                schedule_fields = (
                    "sequence", "block", "permutation", "position_in_block",
                    "condition_position_in_receiver_block", "receiver_order_position",
                    "receiver_alias", "receiver_identity_sha256", "condition", "prefill",
                    "nonce", "payload", "channel", "sample_count",
                    "sample_rate_hz_user_supplied", "source_alias", "source_identity_sha256")
                planned_row = {key: row[key] for key in schedule_fields if key in row}
                schedule_sha = hashlib.sha256(json.dumps(
                    planned_row, sort_keys=True, separators=(",", ":"), allow_nan=False
                ).encode("utf-8")).hexdigest().upper()
                failure_receipt = {
                    "schema": "sdr8266-tx021-row-failure/1",
                    "result": "FAIL",
                    "preregistration_sha256": plan_sha,
                    "global_sequence": row["sequence"],
                    "planned_row": planned_row,
                    "planned_schedule_row_sha256": schedule_sha,
                    "capture_attempt": capture_attempt,
                    "capture_sidecar": (capture_sidecar.relative_to(ROOT).as_posix()
                                        if capture_sidecar.is_file() else None),
                    "capture_sidecar_sha256": (_sha256(capture_sidecar)
                                               if capture_sidecar.is_file() else None),
                    "error": {"type": type(exc).__name__, "message": str(exc)},
                    "completed_utc": _now(),
                }
                record["planned_schedule_row_sha256"] = schedule_sha
                record["capture_sidecar"] = failure_receipt["capture_sidecar"]
                record["capture_sidecar_sha256"] = failure_receipt["capture_sidecar_sha256"]
                record["failure_sidecar"] = failure_path.relative_to(ROOT).as_posix()
                try:
                    _checkpoint(failure_path, failure_receipt)
                    record["failure_sidecar_sha256"] = _sha256(failure_path)
                except (Exception, KeyboardInterrupt) as receipt_error:
                    record["failure_receipt_error"] = {
                        "type": type(receipt_error).__name__,
                        "message": str(receipt_error),
                    }
                record.update({"result": "FAIL", "error": {
                    "type": type(exc).__name__, "message": str(exc)},
                    "failure_sidecar": Path(f"{output.with_suffix(output.suffix + '.failure.json')}")
                    .relative_to(ROOT).as_posix()})
                failure = record["error"]
                run_order["first_failed_sequence"] = row["sequence"]
                run_order["failure"] = failure
                run_order["captures"][-1].update(record)
                _checkpoint(run_path, run_order)
                break
            run_order["captures"][-1].update(record)
            run_order["completed_sequence_count"] += 1
            _checkpoint(run_path, run_order)
    except (Exception, KeyboardInterrupt) as exc:
        if failure is None:
            failure = {"type": type(exc).__name__, "message": str(exc)}
            run_order["failure"] = failure
        _checkpoint(run_path, run_order)
    finally:
        if identities_verified:
            restore_aliases = plan.get("restoration", {}).get(
                "restore_aliases", ["B", "C"])
            if (not isinstance(restore_aliases, list) or
                    any(alias not in {"A", "B", "C"} for alias in restore_aliases) or
                    len(set(restore_aliases)) != len(restore_aliases)):
                restore_aliases = ["B", "C"]
                restoration["restore_alias_plan_error"] = True
            attempted_targets = list(installation["attempted_target_aliases"])
            restore_due = [alias for alias in restore_aliases if alias in attempted_targets]
            restoration["target_install_attempts"] = attempted_targets
            restoration["restore_due_aliases"] = restore_due
            restoration["not_rewritten_aliases"] = [
                alias for alias in restore_aliases if alias not in attempted_targets]
            restoration["result"] = "RUNNING"
            restoration["started_utc"] = _now()
            try:
                _checkpoint(restore_path, restoration)
            except (Exception, KeyboardInterrupt) as exc:
                restoration["checkpoint_errors"].append(
                    {"type": type(exc).__name__, "message": str(exc),
                     "phase": "before-safe-off"})
            # Safe-off is independent per board: one failed path never skips
            # the remaining Board A/B/C safe-state attempts.
            for alias in "ABC":
                try:
                    safe = implementation.safe_off(runtime_plan, alias)
                    restoration["safe_off"][alias] = safe
                except (Exception, KeyboardInterrupt) as exc:
                    restoration["safe_off"][alias] = {
                        "result": "FAIL", "radio_off_verified": False,
                        "error": {"type": type(exc).__name__, "message": str(exc)}}
                try:
                    _checkpoint(restore_path, restoration)
                except (Exception, KeyboardInterrupt) as exc:
                    restoration["checkpoint_errors"].append(
                        {"type": type(exc).__name__, "message": str(exc),
                         "phase": f"safe-off-{alias}"})
            # Restore only boards whose target write was attempted.  A
            # preflight-only failure never rewrites any firmware image.
            # Reflash each attempted target even if the preceding safe-off
            # probe failed; preserve both outcomes separately.
            for alias in restore_due:
                try:
                    restored = implementation.restore(runtime_plan, alias)
                    if (restored.get("result") != "PASS" or
                            restored.get("radio_off_verified") is not True):
                        raise RuntimeError(f"Board {alias} restoration returned no exact verified PASS")
                    restoration["restored_profiles"][alias] = restored
                except (Exception, KeyboardInterrupt) as exc:
                    restoration["restored_profiles"][alias] = {
                        "result": "FAIL", "radio_off_verified": False,
                        "error": {"type": type(exc).__name__, "message": str(exc)}}
                try:
                    _checkpoint(restore_path, restoration)
                except (Exception, KeyboardInterrupt) as exc:
                    restoration["checkpoint_errors"].append(
                        {"type": type(exc).__name__, "message": str(exc),
                         "phase": f"restore-{alias}"})
            for alias in "ABC":
                try:
                    final = implementation.verify_restored(runtime_plan, alias)
                    restoration["final_status"][alias] = final
                except (Exception, KeyboardInterrupt) as exc:
                    restoration["final_status"][alias] = {
                        "result": "FAIL", "radio_off_verified": False,
                        "error": {"type": type(exc).__name__, "message": str(exc)}}
                try:
                    _checkpoint(restore_path, restoration)
                except (Exception, KeyboardInterrupt) as exc:
                    restoration["checkpoint_errors"].append(
                        {"type": type(exc).__name__, "message": str(exc),
                         "phase": f"final-status-{alias}"})
            all_off = all(restoration["final_status"].get(alias, {}).get(
                "radio_off_verified") is True for alias in "ABC")
            restores_pass = all(restoration["restored_profiles"].get(alias, {}).get(
                "result") == "PASS" and
                restoration["restored_profiles"][alias].get("radio_off_verified") is True
                for alias in restore_due)
            restoration.update({
                "all_devices_radio_off_verified": all_off,
                "restored_profiles_verified": restores_pass,
                "result": "PASS" if all_off and restores_pass else "FAIL",
                "completed_utc": _now(),
                "scope": "exact application-image readback for attempted targets; fresh A/B/C status; not a full-flash restore",
            })
            try:
                _checkpoint(restore_path, restoration)
            except (Exception, KeyboardInterrupt) as exc:
                restoration["checkpoint_errors"].append(
                    {"type": type(exc).__name__, "message": str(exc),
                     "phase": "terminal-restoration"})
                # A failed terminal checkpoint can never support a PASS claim.
                restoration["result"] = "FAIL"
                try:
                    _checkpoint(restore_path, restoration)
                    restoration_receipt_written = True
                    restoration_receipt_sha256 = _sha256(restore_path)
                except (Exception, KeyboardInterrupt) as retry_exc:
                    restoration["checkpoint_errors"].append(
                        {"type": type(retry_exc).__name__, "message": str(retry_exc),
                         "phase": "terminal-restoration-failure-receipt"})
            else:
                restoration_receipt_written = True
                restoration_receipt_sha256 = _sha256(restore_path)
            run_order["restoration_result"] = (
                restoration["result"] if restoration_receipt_written else "FAIL")
            run_order["all_devices_radio_off_verified"] = (
                all_off and restoration_receipt_written)
        else:
            restoration.update({"result": "NOT-RUN", "reason": (
                "all three USB fingerprints were not verified before any device operation")})
            try:
                _checkpoint(restore_path, restoration)
                restoration_receipt_written = True
                restoration_receipt_sha256 = _sha256(restore_path)
            except (Exception, KeyboardInterrupt) as exc:
                restoration["result"] = "FAIL"
                restoration["checkpoint_errors"].append(
                    {"type": type(exc).__name__, "message": str(exc),
                     "phase": "preflight-only-restoration-receipt"})
        expected_row_count = len(schedule)
        complete = (failure is None and
                    run_order["completed_sequence_count"] == expected_row_count and
                    len(run_order["captures"]) == expected_row_count and
                    installation.get("result") == "PASS" and
                    restoration.get("result") == "PASS")
        run_order["result"] = "PASS" if complete else "FAIL"
        run_order["failure"] = failure
        run_order["completed_utc"] = _now()
        run_order["capture_retry_count"] = 0
        run_order["restoration_result"] = (
            restoration.get("result") if restoration_receipt_written else "FAIL")
        run_order["restoration_receipt_file"] = restore_path.relative_to(ROOT).as_posix()
        run_order["restoration_receipt_written"] = restoration_receipt_written
        run_order["restoration_receipt_sha256"] = restoration_receipt_sha256
        run_order["all_devices_radio_off_verified"] = (
            restoration_receipt_written and
            restoration.get("all_devices_radio_off_verified") is True)
        try:
            _checkpoint(run_path, run_order)
        except (Exception, KeyboardInterrupt) as exc:
            run_order["result"] = "FAIL"
            run_order["failure"] = run_order.get("failure") or {
                "type": type(exc).__name__, "message": str(exc),
                "phase": "terminal-run-order-checkpoint"}
    return run_order


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument(
        "--allow-bounded-active", action="store_true", default=False,
        help="explicitly authorize the six frozen 30 ms channel-1 source windows")
    args = parser.parse_args()
    try:
        receipt = run_campaign(args.preregistration,
                               allow_bounded_active=args.allow_bounded_active)
    except (OSError, KeyError, TypeError, ValueError, PermissionError) as exc:
        parser.error(str(exc))
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt.get("result") == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
