#!/usr/bin/env python3
"""Execute one immutable 24-bank A/C TX021 long-code pilot campaign."""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import serial
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import raw32_longcode_bank as method  # noqa: E402
from sdr8266 import rawburst_capture  # noqa: E402
from sdr8266.rawburst_longcode_bank import (  # noqa: E402
    _validate_info as _validate_bank_info,
    capture_raw32_bank_on_serial,
)
from sdr8266.serialbench import validate_candidate_fingerprint  # noqa: E402
from sdr8266.txcontrol import operate_tx_fixture  # noqa: E402
import run_raw32_longcode_bank_smoke as bank_smoke  # noqa: E402
import run_raw32_pulse_envelope as restore_helpers  # noqa: E402
from preregister_raw32_longcode_pilot import (  # noqa: E402
    ARTIFACT_SPECS,
    CAPTURE_COUNT,
    COMMAND_GATE_ON_CAP_MS,
    IMPLEMENTATION_FILES,
    MAX_ACTIVE_EVENTS,
    MAX_PREFLIGHT_AGE_S,
    PLAN_SCHEMA,
    _artifacts,
    _read_json,
    _repo_path,
    _relative,
    _sha256,
    _source_sha256,
    expected_schedule,
)
from preregister_raw32_q_transfer import _validate_preflight  # noqa: E402

RUN_SCHEMA = "sdr8266-raw32-longcode-pilot-run/1"
INSTALL_SCHEMA = "sdr8266-raw32-longcode-pilot-installation/1"
RESTORE_SCHEMA = "sdr8266-raw32-longcode-pilot-restoration/1"
OPERATOR_CONFIRMATION = "RUN-BOUNDED-2412-LONGCODE-PILOT"
ARM_COMMAND = b"TX ARM LOW_POWER_ISM_2412\n"
START_COMMAND = b"TX START LONG_CODE_PILOT\n"
ESTOP_COMMAND = b"TX ESTOP\n"
SOURCE_BAUD = 115200
RECEIVER_BAUD = 115200
ARM_ACK_TEXT = (
    "TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 arm_ms=5000 "
    "radio=armed tx_clock_disable_issued=1 tx_clock_readback_available=false "
)
ACK_TO_GO_MIN_NS = 10_000_000
ACK_TO_GO_TARGET_NS = 25_000_000
ACK_TO_GO_MAX_NS = 50_000_000
START_TO_GO_MAX_NS = 90_000_000
GO_TO_BANKSTART_MAX_NS = 15_000_000


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _write_json(path: Path, value: dict[str, Any], *, exclusive: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(value, indent=2, sort_keys=True) + "\n"
    if exclusive:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        descriptor = os.open(path, flags, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        return
    temp: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
                "w", encoding="utf-8", newline="\n", dir=path.parent,
                prefix=path.name + ".", suffix=".tmp", delete=False) as handle:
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


def _verify_plan(plan_path: Path, *, live: bool) -> tuple[dict[str, Any], str]:
    plan_path = _repo_path(plan_path, "long-code pilot plan")
    plan = _read_json(plan_path, "long-code pilot plan")
    if plan.get("schema") != PLAN_SCHEMA or plan.get("result") != "NOT-RUN":
        raise ValueError("runner requires an immutable NOT-RUN long-code pilot plan")
    seed = plan.get("schedule_seed")
    if not isinstance(seed, str) or re.fullmatch(r"[0-9A-F]{16}", seed) is None:
        raise ValueError("frozen schedule seed must be 16 uppercase hex digits")
    schedule = expected_schedule(int(seed, 16))
    if plan.get("schedule") != schedule:
        raise ValueError("frozen schedule differs from its deterministic randomized block seed")
    if len(schedule) != CAPTURE_COUNT or sum(
            row["condition"] == "bounded-active" for row in schedule) != MAX_ACTIVE_EVENTS:
        raise ValueError("frozen schedule differs from the 24-bank/eight-active-event limits")
    if plan.get("source_profile") != method._LONG_CODE_TX_PROFILE_021:
        raise ValueError("frozen TX source profile differs from the exact 0.1.21 pilot profile")
    outputs = plan.get("outputs", {})
    expected_outputs = {
        "root": _relative(plan_path.parent),
        "preregistration": _relative(plan_path),
        "installation": _relative(plan_path.parent / "installation.json"),
        "run": _relative(plan_path.parent / "run.json"),
        "analysis": _relative(plan_path.parent / "analysis.json"),
        "restoration": _relative(plan_path.parent / "restoration.json"),
        "restoration_recovery": _relative(plan_path.parent / "restoration-recovery.json"),
    }
    if outputs != expected_outputs:
        raise ValueError("frozen output paths differ from the plan directory")

    implementation = plan.get("implementation_file_sha256_normalized_lf")
    if not isinstance(implementation, dict) or set(implementation) != set(IMPLEMENTATION_FILES):
        raise ValueError("implementation source closure differs from the runner")
    for relative, expected_hash in implementation.items():
        source = _repo_path(relative, "implementation source")
        if not source.is_file() or _source_sha256(source) != expected_hash:
            raise ValueError(f"frozen implementation source changed: {relative}")

    current_artifacts = _artifacts()
    if current_artifacts != plan.get("artifacts"):
        raise ValueError("frozen target or exact restore build artifacts changed")
    boards = plan.get("boards", {})
    identities = plan.get("usb_identity_sha256_by_alias", {})
    ports = plan.get("ports", {})
    if (set(boards) != set("ABC") or set(identities) != set("ABC") or
            set(ports) != set("ABC") or len(set(identities.values())) != 3 or
            any(boards[alias].get("usb_identity_sha256") != identities[alias] or
                boards[alias].get("port_at_preflight") != ports[alias]
                for alias in "ABC")):
        raise ValueError("frozen Board A/B/C port and USB identity map is inconsistent")
    if live:
        preflight_ref = plan.get("preflight", {})
        collection_path = _repo_path(preflight_ref.get("collection", {}).get("file", ""),
                                     "frozen preflight collection")
        if (not collection_path.is_file() or
                _sha256(collection_path) != preflight_ref.get("collection", {}).get("sha256")):
            raise ValueError("frozen fresh preflight collection is missing or changed")
        preflight, bindings = _validate_preflight(
            collection_path, now_utc=datetime.now(timezone.utc))
        if (bindings.get("collection") != preflight_ref.get("collection") or
                bindings.get("boards") != preflight_ref.get("board_receipts") or
                preflight.get("boards") != boards):
            raise ValueError("fresh A/B/C preflight no longer matches frozen identities and profiles")
        age = (datetime.now(timezone.utc) -
               datetime.fromisoformat(preflight["created_utc"].replace("Z", "+00:00"))).total_seconds()
        if age < -5 or age > min(MAX_PREFLIGHT_AGE_S,
                                 int(preflight_ref.get("max_age_seconds_at_run", -1))):
            raise ValueError("frozen A/B/C preflight is stale or future-dated")
    return plan, _sha256(plan_path)


def _resolve_ports(plan: dict[str, Any], overrides: dict[str, str | None]) -> dict[str, str]:
    identities = plan["usb_identity_sha256_by_alias"]
    resolved, failures = bank_smoke._currently_identified_ports(identities)
    result: dict[str, str] = {}
    for alias in "ABC":
        port = overrides.get(alias) or resolved.get(alias)
        if not port:
            raise RuntimeError(f"Board {alias} is not uniquely reidentified: " +
                               failures.get(alias, "missing current port"))
        validate_candidate_fingerprint(port, identities[alias])
        result[alias] = port
    if len({port.casefold() for port in result.values()}) != 3:
        raise RuntimeError("runtime A/B/C port map is not distinct")
    return result


def _refresh_ports(ports: dict[str, str], identities: dict[str, str], *,
                   require_all: bool) -> dict[str, str]:
    """Refresh transient COM locators from current CH340 fingerprints."""
    current, failures = bank_smoke._currently_identified_ports(identities)
    for alias in "ABC":
        if alias in current:
            ports[alias] = current[alias]
        else:
            ports.pop(alias, None)
    if require_all and failures:
        details = "; ".join(f"{alias}: {reason}" for alias, reason in failures.items())
        raise RuntimeError("cannot reidentify the full Board A/B/C set: " + details)
    return failures


def _read_info21(ser: Any, *, timeout_s: float = 2.0) -> dict[str, Any]:
    """Bounded local INFO parser for the pinned 0.1.21 source image.

    txcontrol's generic allowlist intentionally remains unchanged because other
    frozen plans pin it. This local reader returns the same operation envelope
    shape while accepting only the exact Board B 0.1.21 profile.
    """
    last_error = ""
    for _attempt in range(3):
        ser.reset_input_buffer()
        command = b"INFO\n"
        if ser.write(command) != len(command):
            raise IOError("short TX INFO command write")
        ser.flush()
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            raw = ser.readline()
            if not raw:
                continue
            try:
                value = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                last_error = raw.decode("ascii", errors="replace").strip()
                continue
            if not isinstance(value, dict) or value.get("type") not in {"hello", "info"}:
                continue
            if value.get("type") == "hello":
                continue
            required = {
                "firmware": "sdr8266-tx-fixed-2412",
                "version": "0.1.21",
                "protocol": 1,
                "chip": "ESP8266EX",
                "flash_bytes": 4_194_304,
                "cpu_mhz": 80,
            }
            if any(value.get(key) != expected for key, expected in required.items()):
                raise RuntimeError("Board B INFO is not the exact TX 0.1.21 ESP8266 profile")
            capabilities = set(str(value.get("capabilities", "")).split(","))
            if ("fixed-long-code-pilot" not in capabilities or
                    value.get("tx_clock_readback_available") is not False):
                raise RuntimeError("Board B INFO lacks fixed long-code/readback scope capability")
            return value
    raise TimeoutError(f"no valid TX 0.1.21 INFO response: {last_error}")


def _source_safe_off(info: dict[str, Any]) -> bool:
    return all((
        info.get("radio") == "off",
        info.get("channel") == 0,
        info.get("center_mhz") == 0,
        info.get("tx_pll_offset_units") == 0,
        info.get("ask") == 63,
        info.get("apwr_code") == 32,
        info.get("tone_gate_off_readback") is True,
        info.get("pbus_teardown_ok") is True,
        info.get("manual_mode_off_readback") is True,
        info.get("wifi_off_readback") is True,
        info.get("shutdown_checks_passed") is True,
        info.get("tx_clock_disable_issued") is True,
        info.get("tx_clock_readback") is False,
        info.get("tx_clock_readback_available") is False,
    ))


def _public_info(info: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in info.items()
            if key not in {"chip_id", "flash_chip_id", "mac"}}


def _source_status(port: str, identity: str) -> dict[str, Any]:
    validate_candidate_fingerprint(port, identity)
    with serial.Serial(port=port, baudrate=SOURCE_BAUD, timeout=0.05,
                       write_timeout=1.0, rtscts=False, dsrdtr=False) as ser:
        ser.dtr = False
        ser.rts = False
        info = _read_info21(ser)
    if not _source_safe_off(info):
        raise RuntimeError("Board B status does not prove centered TX 0.1.21 source-off")
    # Keep the operate_tx_fixture receipt envelope that the strict source-state
    # analyzer validates. The added reader field makes the 0.1.21 compatibility
    # path explicit; no unsafe operation is hidden in this status wrapper.
    return {
        "result": "PASS",
        "claim_class": "PHYSICAL",
        "device_alias": "Board B",
        "action": "status",
        "firmware": _public_info(info),
        "response": None,
        "radio_off_verified": True,
        "shutdown_checks_passed": True,
        "tx_clock_readback_available": False,
        "scope": "Status/ESTOP only. TX 0.1.21 compatible local INFO wrapper; no start path.",
        "status_reader": "run_raw32_longcode_pilot._source_status/1",
    }


def _read_tx_line(ser: Any, prefix: str, timeout_s: float) -> str:
    deadline = time.monotonic() + timeout_s
    last = ""
    while time.monotonic() < deadline:
        raw = ser.readline()
        if not raw:
            continue
        line = raw.decode("ascii", errors="replace").strip()
        if line.startswith(prefix) or line.startswith("ERR "):
            return line
        last = line
    raise TimeoutError(f"timed out waiting for {prefix}: {last!r}")


def _source_estop(ser: Any) -> str:
    ser.reset_input_buffer()
    if ser.write(ESTOP_COMMAND) != len(ESTOP_COMMAND):
        raise IOError("short TX ESTOP command write")
    ser.flush()
    line = _read_tx_line(ser, "TX_STOPPED ", 2.5)
    if not method._validate_manual_safe_stop_response(line):
        raise RuntimeError(f"TX ESTOP ACK does not prove gate-off: {line!r}")
    return line


def _status_booleans(before: Any, after: Any) -> dict[str, Any]:
    before_info = before.get("firmware", {}) if isinstance(before, dict) else {}
    after_info = after.get("firmware", {}) if isinstance(after, dict) else {}
    both = lambda key: (before_info.get(key) is True and after_info.get(key) is True)
    return {
        "tone_gate_off_readback": both("tone_gate_off_readback"),
        "tx_clock_readback": (False if (before_info.get("tx_clock_readback") is False and
                                          after_info.get("tx_clock_readback") is False) else None),
        "tx_clock_disable_issued": both("tx_clock_disable_issued"),
        "wifi_off_readback": both("wifi_off_readback"),
        "shutdown_checks_passed": bool(
            isinstance(before, dict) and before.get("shutdown_checks_passed") is True and
            isinstance(after, dict) and after.get("shutdown_checks_passed") is True),
        "radio_off_verified": bool(
            isinstance(before, dict) and before.get("radio_off_verified") is True and
            isinstance(after, dict) and after.get("radio_off_verified") is True),
    }


def _verify_receiver_target(port: str, identity: str) -> dict[str, Any]:
    validate_candidate_fingerprint(port, identity)
    with rawburst_capture._connect(port, RECEIVER_BAUD, timeout=0.25) as ser:
        info = rawburst_capture._request_rawburst_info(ser)
    profile = _validate_bank_info(info, baud=RECEIVER_BAUD)
    if (info.get("version") != "BANK32-0.1.2" or
            info.get("cpu_mhz") != 80 or info.get("radio") != "off" or
            info.get("rx_pll_offset_units") != 0 or profile.get("period_us") != 100_000 or
            profile.get("metadata_bytes") != 640 or profile.get("time_sync") is not True):
        raise RuntimeError("receiver did not verify the exact BANK32-0.1.2 off profile")
    return {"result": "PASS", "firmware": info, "radio_off_verified": True}


def _verify_target_tx(port: str, identity: str) -> dict[str, Any]:
    status = _source_status(port, identity)
    return {"result": "PASS", "firmware": status["firmware"],
            "radio_off_verified": True, "status": status}


def _install_targets(ports: dict[str, str], plan: dict[str, Any],
                     installation: dict[str, Any], path: Path) -> bool:
    identities = plan["usb_identity_sha256_by_alias"]
    target_by_alias = {"A": "receiver_target", "C": "receiver_target", "B": "source_target"}
    for alias in ("A", "C", "B"):
        _refresh_ports(ports, identities, require_all=True)
        installation["ports"] = dict(ports)
        artifact_name = target_by_alias[alias]
        record: dict[str, Any] = {
            "result": "IN-PROGRESS",
            "target_artifact": artifact_name,
            "flash_attempted": False,
            "started_utc": _utc_now(),
        }
        installation.setdefault("boards", {})[alias] = record
        installation["flash_attempted_any"] = True
        record["flash_attempted"] = True
        _write_json(path, installation)
        try:
            artifact = plan["artifacts"][artifact_name]
            record["flash"] = restore_helpers._flash_image(
                ports[alias], identities[alias], artifact["image_file"],
                artifact["image_sha256"], artifact["image_bytes"])
            _refresh_ports(ports, identities, require_all=True)
            installation["ports"] = dict(ports)
            record["target_info"] = (
                _verify_receiver_target(ports[alias], identities[alias])
                if alias in "AC" else _verify_target_tx(ports[alias], identities[alias]))
            record["result"] = "PASS"
        except Exception as exc:
            record["result"] = "FAIL"
            record["error"] = {"type": type(exc).__name__, "message": str(exc)}
            installation["failure"] = {"alias": alias, **record["error"]}
            _write_json(path, installation)
            return False
        record["completed_utc"] = _utc_now()
        _write_json(path, installation)
    installation["result"] = "PASS"
    installation["completed_utc"] = _utc_now()
    _write_json(path, installation)
    return True


def _validate_original_applications(ports: dict[str, str],
                                    plan: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    identities = plan["usb_identity_sha256_by_alias"]
    for alias in "ABC":
        _refresh_ports(ports, identities, require_all=True)
        artifact = plan["artifacts"][f"restore_{alias}"]
        readback = restore_helpers._read_flash_hash(
            ports[alias], identities[alias], artifact["image_bytes"])
        passed = (readback.get("readback_bytes") == artifact["image_bytes"] and
                  readback.get("readback_sha256") == artifact["image_sha256"])
        result[alias] = {**readback, "expected_sha256": artifact["image_sha256"],
                         "result": "PASS" if passed else "FAIL"}
        if not passed:
            raise RuntimeError(f"Board {alias} current app image differs from exact frozen restore image")
    return result


def _new_source_state(spec: dict[str, Any], plan: dict[str, Any], port: str,
                      status_before: dict[str, Any] | None) -> dict[str, Any]:
    return {
        "schema": method.SOURCE_STATE_SCHEMA,
        "result": "IN-PROGRESS",
        "condition": spec["condition"],
        "schedule_condition": spec["condition"],
        "capture_id": spec["capture_id"],
        "sequence": spec["sequence"],
        "block": spec["block"],
        "receiver_alias": spec["receiver_alias"],
        "board_alias": "B",
        "port": port,
        "usb_identity_sha256": plan["usb_identity_sha256_by_alias"]["B"],
        "firmware_profile": dict(method._LONG_CODE_TX_PROFILE_021),
        "installed_image_readback_sha256": plan["artifacts"]["source_target"]["image_sha256"],
        "status_before": status_before,
        "status_after": None,
        "arm_command_attempted": False,
        "arm_command": None,
        "arm_ack": None,
        "start_command_attempted": False,
        "start_command": None,
        "start_ack": None,
        "stop_command_attempted": False,
        "stop_command": None,
        "done_ack": None,
        "natural_completion": False,
        "host_timing": {
            "arm_command_write_start_monotonic_ns": None,
            "arm_command_write_complete_monotonic_ns": None,
            "arm_ack_received_monotonic_ns": None,
            "start_command_write_start_monotonic_ns": None,
            "start_command_write_complete_monotonic_ns": None,
            "start_ack_received_monotonic_ns": None,
        },
        **_status_booleans(status_before, None),
    }


def _check_source_event_timing(source_state: dict[str, Any], bank: dict[str, Any]) -> None:
    bank_host = bank.get("host_timing", {})
    go_start = bank_host.get("go_write_start_monotonic_ns")
    go_complete = bank_host.get("go_write_complete_monotonic_ns")
    bankstart = bank_host.get("bankstart_line_received_monotonic_ns")
    if any(not isinstance(value, int) or isinstance(value, bool) or value <= 0
           for value in (go_start, go_complete, bankstart)):
        raise RuntimeError("bank GO/BANKSTART host timing receipt is incomplete")
    if not go_start <= go_complete <= bankstart:
        raise RuntimeError("bank GO/BANKSTART host timing brackets are out of order")
    go_to_bankstart = bankstart - go_start
    if go_to_bankstart > GO_TO_BANKSTART_MAX_NS:
        raise RuntimeError("BANK GO write-to-BANKSTART receipt host interval exceeds 15 ms")
    if source_state.get("condition") != "bounded-active":
        source_state["host_timing"].update({
            "go_write_to_bankstart_ms": go_to_bankstart / 1_000_000.0,
            "timing_scope": "host monotonic serial path only; no shared RF/sample clock",
        })
        return
    host = source_state["host_timing"]
    arm_ack = host.get("arm_ack_received_monotonic_ns")
    start_write = host.get("start_command_write_start_monotonic_ns")
    start_ack = host.get("start_ack_received_monotonic_ns")
    vals = (arm_ack, start_write, start_ack)
    if any(not isinstance(value, int) or isinstance(value, bool) or value <= 0
           for value in vals):
        raise RuntimeError("active source/bank host timing receipts are incomplete")
    if not arm_ack <= start_write <= start_ack <= go_start <= go_complete <= bankstart:
        raise RuntimeError("active source and receiver command brackets are out of order")
    ack_to_go = go_start - start_ack
    start_to_go = go_start - start_write
    go_to_bankstart = bankstart - go_start
    source_state["host_timing"].update({
        "ack_to_go_ms": ack_to_go / 1_000_000.0,
        "start_write_to_go_ms": start_to_go / 1_000_000.0,
        "go_write_to_bankstart_ms": go_to_bankstart / 1_000_000.0,
        "timing_scope": "host monotonic serial path only; no shared RF/sample clock",
    })
    if not ACK_TO_GO_MIN_NS <= ack_to_go <= ACK_TO_GO_MAX_NS:
        raise RuntimeError("TX START ACK-to-BANK GO host interval is outside 10..50 ms")
    if start_to_go > START_TO_GO_MAX_NS:
        raise RuntimeError("TX START write-to-BANK GO host interval exceeds 90 ms")
    if go_to_bankstart > GO_TO_BANKSTART_MAX_NS:
        raise RuntimeError("BANK GO write-to-BANKSTART receipt host interval exceeds 15 ms")


def _capture_one(spec: dict[str, Any], plan: dict[str, Any], ports: dict[str, str],
                 payload_path: Path) -> dict[str, Any]:
    receiver = spec["receiver_alias"]
    source_port = ports["B"]
    source_identity = plan["usb_identity_sha256_by_alias"]["B"]
    status_before: dict[str, Any] | None = None
    status_after: dict[str, Any] | None = None
    source_ser: Any = None
    bank: dict[str, Any] | None = None
    failure: dict[str, str] | None = None
    natural_completion = False
    source_state: dict[str, Any] | None = None
    try:
        status_before = _source_status(source_port, source_identity)
        source_state = _new_source_state(spec, plan, source_port, status_before)
        if spec["condition"] != "source-off":
            validate_candidate_fingerprint(source_port, source_identity)
            source_ser = serial.Serial(port=source_port, baudrate=SOURCE_BAUD, timeout=0.05,
                                       write_timeout=1.0, rtscts=False, dsrdtr=False)
            source_ser.dtr = False
            source_ser.rts = False
            direct_info = _read_info21(source_ser)
            if not _source_safe_off(direct_info):
                raise RuntimeError("Board B direct INFO before event is not source-off")

        def send(command: bytes, prefix: str, timeout_s: float) -> tuple[str, int, int, int]:
            assert source_ser is not None
            source_ser.reset_input_buffer()
            write_start = time.perf_counter_ns()
            written = source_ser.write(command)
            if written != len(command):
                raise IOError(f"short TX command write ({written!r} of {len(command)} bytes)")
            source_ser.flush()
            write_complete = time.perf_counter_ns()
            response = _read_tx_line(source_ser, prefix, timeout_s)
            ack_received = time.perf_counter_ns()
            return response, write_start, write_complete, ack_received

        def before_go(_ready: dict[str, Any], _hook_start_ns: int) -> None:
            if spec["condition"] == "source-off":
                return
            assert source_state is not None
            source_state["arm_command_attempted"] = True
            arm_ack, arm_start, arm_complete, arm_received = send(
                ARM_COMMAND, "TX_ARMED ", 3.0)
            source_state["arm_command"] = "TX ARM LOW_POWER_ISM_2412"
            source_state["arm_ack"] = arm_ack
            source_state["host_timing"].update({
                "arm_command_write_start_monotonic_ns": arm_start,
                "arm_command_write_complete_monotonic_ns": arm_complete,
                "arm_ack_received_monotonic_ns": arm_received,
            })
            if not method._validate_arm_ack(arm_ack):
                raise RuntimeError(f"Board B ARM ACK does not match the exact gate-off proof: {arm_ack!r}")
            if spec["condition"] == "arm-only":
                return

            source_state["start_command_attempted"] = True
            start_ack, start_write, start_complete, start_received = send(
                START_COMMAND, "TX_STARTING ", 2.0)
            source_state["start_command"] = "TX START LONG_CODE_PILOT"
            source_state["start_ack"] = start_ack
            source_state["host_timing"].update({
                "start_command_write_start_monotonic_ns": start_write,
                "start_command_write_complete_monotonic_ns": start_complete,
                "start_ack_received_monotonic_ns": start_received,
            })
            if not method._validate_long_code_start_response(start_ack):
                raise RuntimeError(f"Board B START ACK differs from fixed long-code profile: {start_ack!r}")
            remaining = ACK_TO_GO_TARGET_NS - (time.perf_counter_ns() - start_received)
            if remaining > 0:
                time.sleep(remaining / 1_000_000_000.0)

        def before_go_write(_ready: dict[str, Any], hook_start_ns: int) -> None:
            if spec["condition"] != "bounded-active":
                return
            assert source_state is not None
            host = source_state["host_timing"]
            ack = host["start_ack_received_monotonic_ns"]
            write = host["start_command_write_start_monotonic_ns"]
            if not (ACK_TO_GO_MIN_NS <= hook_start_ns - ack <= ACK_TO_GO_MAX_NS):
                raise RuntimeError("pre-GO check rejected START ACK-to-GO interval outside 10..50 ms")
            if hook_start_ns - write > START_TO_GO_MAX_NS:
                raise RuntimeError("pre-GO check rejected START write-to-GO interval over 90 ms")

        def on_failure(_exc: BaseException) -> None:
            if source_ser is None or source_state is None:
                return
            if source_state.get("arm_command_attempted") is True:
                source_state["stop_command_attempted"] = True
                source_state["stop_command"] = "TX ESTOP"
                source_state["done_ack"] = _source_estop(source_ser)

        validate_candidate_fingerprint(ports[receiver],
                                       plan["usb_identity_sha256_by_alias"][receiver])
        with rawburst_capture._connect(ports[receiver], RECEIVER_BAUD, timeout=0.25) as rx_ser:
            bank = capture_raw32_bank_on_serial(
                rx_ser, payload_path, baud=RECEIVER_BAUD, timeout_s=10.0,
                before_go=before_go, before_go_write=before_go_write,
                on_failure=on_failure)

        assert source_state is not None
        if spec["condition"] == "arm-only":
            source_state["stop_command_attempted"] = True
            source_state["stop_command"] = "TX ESTOP"
            source_state["done_ack"] = _source_estop(source_ser)
        elif spec["condition"] == "bounded-active":
            assert source_ser is not None
            done = _read_tx_line(source_ser, "TX_STOPPED ", 1.0)
            source_state["done_ack"] = done
            if not method._validate_long_code_stop_response(done):
                raise RuntimeError(f"natural long-code DONE did not verify all 31 symbols/off state: {done!r}")
            natural_completion = True
            source_state["natural_completion"] = True

        if source_ser is not None:
            source_ser.close()
            source_ser = None
        status_after = _source_status(source_port, source_identity)
        source_state["status_after"] = status_after
        source_state.update(_status_booleans(status_before, status_after))
        source_state["result"] = "PASS"
        if bank is None:
            raise RuntimeError("bank capture did not return a validated receipt")
        _check_source_event_timing(source_state, bank)
        method.source_state_eligibility(source_state, spec["condition"], bank)
        return {"result": "PASS", "bank": bank, "source_state": source_state}
    except BaseException as exc:
        failure = {"type": type(exc).__name__, "message": str(exc)}
        if source_ser is not None and source_state is not None and source_state.get("arm_command_attempted"):
            try:
                if source_state.get("stop_command_attempted") is not True:
                    source_state["stop_command_attempted"] = True
                    source_state["stop_command"] = "TX ESTOP"
                    source_state["done_ack"] = _source_estop(source_ser)
            except BaseException as stop_exc:
                failure["stop_error"] = f"{type(stop_exc).__name__}: {stop_exc}"
            try:
                source_ser.close()
            except BaseException:
                pass
            source_ser = None
        if source_state is None:
            source_state = _new_source_state(spec, plan, source_port, status_before)
        source_state["status_after"] = status_after
        if status_after is None:
            try:
                status_after = _source_status(source_port, source_identity)
                source_state["status_after"] = status_after
            except BaseException as status_exc:
                failure["status_after_error"] = f"{type(status_exc).__name__}: {status_exc}"
        source_state.update(_status_booleans(status_before, status_after))
        source_state["natural_completion"] = natural_completion
        source_state["result"] = "FAIL"
        source_state["failure"] = failure
        return {"result": "FAIL", "bank": bank, "source_state": source_state,
                "failure": failure}
    finally:
        if source_ser is not None:
            try:
                source_ser.close()
            except BaseException:
                pass


def _target_safe_off(ports: dict[str, str], plan: dict[str, Any]) -> dict[str, Any]:
    identities = plan["usb_identity_sha256_by_alias"]
    failures = _refresh_ports(ports, identities, require_all=False)
    result: dict[str, Any] = {}
    for alias in "AC":
        try:
            if alias not in ports:
                raise RuntimeError("current USB identity mapping is not unique: " +
                                   failures.get(alias, "no current port"))
            try:
                state = bank_smoke.emergency_bank32_off(ports[alias], identities[alias])
            except Exception as bank_off_error:
                # A/B/C preflight and post-restore states use the original
                # application profiles, while a target attempt uses BANK32.
                # Both recovery paths are exact-profile and identity-gated.
                validate_candidate_fingerprint(ports[alias], identities[alias])
                state = rawburst_capture.emergency_rawburst_off(
                    ports[alias], baud=115200 if alias == "A" else 460800)
                info = state.get("firmware", {})
                expected_version, expected_cpu = (
                    ("0.1.3", 80) if alias == "A" else ("0.1.5", 160))
                if (state.get("radio_off_verified") is not True or
                        info.get("firmware") != "sdr8266-rawburst" or
                        info.get("version") != expected_version or
                        info.get("cpu_mhz") != expected_cpu or info.get("radio") != "off"):
                    raise RuntimeError(
                        f"Board {alias} fallback OFF did not verify its exact restore profile")
                state["bank32_off_attempt_error"] = (
                    f"{type(bank_off_error).__name__}: {bank_off_error}")
            result[alias] = {"result": "PASS" if state.get("radio_off_verified") is True else "FAIL",
                             "status": state}
        except BaseException as exc:
            result[alias] = {"result": "FAIL", "radio_off_verified": False,
                             "error": f"{type(exc).__name__}: {exc}"}
    try:
        if "B" not in ports:
            raise RuntimeError("current USB identity mapping is not unique: " +
                               failures.get("B", "no current port"))
        state = _source_status(ports["B"], identities["B"])
        result["B"] = {"result": "PASS", "radio_off_verified": True, "status": state}
    except BaseException as exc:
        try:
            validate_candidate_fingerprint(ports["B"], identities["B"])
            with serial.Serial(port=ports["B"], baudrate=SOURCE_BAUD, timeout=0.05,
                               write_timeout=1.0, rtscts=False, dsrdtr=False) as ser:
                ser.dtr = False
                ser.rts = False
                stop = _source_estop(ser)
            state = _source_status(ports["B"], identities["B"])
            result["B"] = {"result": "PASS", "radio_off_verified": True,
                           "status": state, "recovery_estop": stop,
                           "initial_status_error": f"{type(exc).__name__}: {exc}"}
        except BaseException as stop_exc:
            result["B"] = {"result": "FAIL", "radio_off_verified": False,
                           "error": f"{type(stop_exc).__name__}: {stop_exc}",
                           "initial_status_error": f"{type(exc).__name__}: {exc}"}
    result["all_off"] = all(result.get(alias, {}).get("result") == "PASS"
                            and result[alias].get("radio_off_verified", True) is not False
                            for alias in "ABC")
    return result


def _restore_all(ports: dict[str, str], plan: dict[str, Any],
                 receipt_path: Path, *, plan_hash: str,
                 recovery_checkpoint: dict[str, Any] | None = None) -> dict[str, Any]:
    identities = plan["usb_identity_sha256_by_alias"]
    result: dict[str, Any] = {
        "schema": RESTORE_SCHEMA,
        "result": "IN-PROGRESS",
        "preregistration_sha256": plan_hash,
        "created_utc": _utc_now(),
        "ports": ports,
        "usb_identity_sha256_by_alias": identities,
        "restore_order": ["B", "A", "C"],
        "recovery_checkpoint": recovery_checkpoint,
        "pre_restore_safe_off": _target_safe_off(ports, plan),
        "restored": {},
        "final_safe_off": {},
    }
    _write_json(receipt_path, result)
    failures: list[str] = []
    for alias in ("B", "A", "C"):
        _refresh_ports(ports, identities, require_all=False)
        item: dict[str, Any] = {"result": "IN-PROGRESS"}
        result["restored"][alias] = item
        _write_json(receipt_path, result)
        try:
            if alias not in ports:
                raise RuntimeError("current USB identity mapping is unavailable for restoration")
            artifact = plan["artifacts"][f"restore_{alias}"]
            item["artifact"] = artifact
            item["flash"] = restore_helpers._flash_image(
                ports[alias], identities[alias], artifact["image_file"],
                artifact["image_sha256"], artifact["image_bytes"])
            item["result"] = "PASS"
        except BaseException as exc:
            item["result"] = "FAIL"
            item["error"] = {"type": type(exc).__name__, "message": str(exc)}
            failures.append(f"restore {alias}: {type(exc).__name__}: {exc}")
        item["completed_utc"] = _utc_now()
        _write_json(receipt_path, result)

    for alias in "ABC":
        try:
            _refresh_ports(ports, identities, require_all=False)
            if alias not in ports:
                raise RuntimeError("current USB identity mapping is unavailable for final status")
            validate_candidate_fingerprint(ports[alias], identities[alias])
            if alias in "AC":
                baud = 115200 if alias == "A" else 460800
                status = rawburst_capture.emergency_rawburst_off(ports[alias], baud=baud)
                info = status.get("firmware", {})
                restore = plan["artifacts"][f"restore_{alias}"]
                expected_version = "0.1.3" if alias == "A" else "0.1.5"
                passed = (status.get("radio_off_verified") is True and
                          info.get("firmware") == "sdr8266-rawburst" and
                          info.get("version") == expected_version and
                          info.get("chip") == "ESP8266EX" and info.get("radio") == "off" and
                          _sha256(_repo_path(restore["image_file"], "restore image")) ==
                          restore["image_sha256"])
            else:
                estop = operate_tx_fixture(ports[alias], "Board B", "estop")
                status = operate_tx_fixture(ports[alias], "Board B", "status")
                info = status.get("firmware", {})
                passed = (estop.get("radio_off_verified") is True and
                          status.get("radio_off_verified") is True and
                          status.get("shutdown_checks_passed") is True and
                          info.get("firmware") == "sdr8266-tx-fixed-2412" and
                          info.get("version") == "0.1.18" and info.get("radio") == "off")
            if not passed:
                raise RuntimeError(f"Board {alias} did not verify its exact restored radio-off profile")
            result["final_safe_off"][alias] = {"result": "PASS", "status": status}
        except BaseException as exc:
            result["final_safe_off"][alias] = {
                "result": "FAIL", "radio_off_verified": False,
                "error": {"type": type(exc).__name__, "message": str(exc)},
            }
            failures.append(f"final {alias}: {type(exc).__name__}: {exc}")
        _write_json(receipt_path, result)

    result["all_restored"] = all(item.get("result") == "PASS"
                                  for item in result["restored"].values())
    result["all_board_radio_off"] = all(item.get("result") == "PASS"
                                         for item in result["final_safe_off"].values())
    result["failures"] = failures
    result["result"] = ("PASS" if result["all_restored"] and result["all_board_radio_off"]
                        else "FAIL")
    result["completed_utc"] = _utc_now()
    _write_json(receipt_path, result)
    return result


def _force_source_off_for_recovery(port: str, identity: str) -> dict[str, Any]:
    """ESTOP either the installed TX 0.1.21 target or restored TX 0.1.18 image."""
    validate_candidate_fingerprint(port, identity)
    try:
        with serial.Serial(port=port, baudrate=SOURCE_BAUD, timeout=0.05,
                           write_timeout=1.0, rtscts=False, dsrdtr=False) as ser:
            ser.dtr = False
            ser.rts = False
            info = _read_info21(ser)
            stop = _source_estop(ser)
        status = _source_status(port, identity)
        return {"result": "PASS", "firmware_version": "0.1.21",
                "stop_ack": stop, "status": status,
                "radio_off_verified": True}
    except Exception as tx021_error:
        # A previous restore may have completed on Board B before interruption.
        # In that exact known image, the generic status/ESTOP helper is safe.
        try:
            stopped = operate_tx_fixture(port, "Board B", "estop")
            status = operate_tx_fixture(port, "Board B", "status")
            if (stopped.get("radio_off_verified") is not True or
                    stopped.get("shutdown_checks_passed") is not True or
                    status.get("radio_off_verified") is not True):
                raise RuntimeError("Board B TX 0.1.18 ESTOP did not verify radio-off")
            return {"result": "PASS", "firmware_version": "0.1.18",
                    "stop": stopped, "status": status,
                    "prior_tx021_path_error": f"{type(tx021_error).__name__}: {tx021_error}",
                    "radio_off_verified": True}
        except Exception as legacy_error:
            raise RuntimeError(
                "cannot force Board B source-off using either exact installed/restore profile: "
                f"TX021={type(tx021_error).__name__}: {tx021_error}; "
                f"TX018={type(legacy_error).__name__}: {legacy_error}") from legacy_error


def restore_only(plan_path: Path, checkpoint_path: Path, *,
                 port_a: str | None = None, port_b: str | None = None,
                 port_c: str | None = None) -> dict[str, Any]:
    """Recover after host interruption using a plan-bound install checkpoint."""
    plan_path = _repo_path(plan_path, "recovery preregistration")
    checkpoint_path = _repo_path(checkpoint_path, "installation recovery checkpoint")
    plan = _read_json(plan_path, "recovery preregistration")
    plan_hash = _sha256(plan_path)
    if plan.get("schema") != PLAN_SCHEMA or plan.get("result") != "NOT-RUN":
        raise ValueError("recovery requires the original immutable NOT-RUN plan")
    checkpoint = _read_json(checkpoint_path, "installation recovery checkpoint")
    identities = plan.get("usb_identity_sha256_by_alias", {})
    if (checkpoint.get("schema") != INSTALL_SCHEMA or
            checkpoint.get("preregistration_sha256") != plan_hash or
            checkpoint.get("usb_identity_sha256_by_alias") != identities or
            checkpoint.get("target_flash_attempted") is not True or
            checkpoint.get("flash_attempted_any") is not True):
        raise ValueError("checkpoint does not prove a target flash may have started for this plan")
    expected_checkpoint = _repo_path(plan.get("outputs", {}).get("installation", ""),
                                     "frozen installation checkpoint")
    if checkpoint_path != expected_checkpoint:
        raise ValueError("checkpoint path differs from the frozen recovery path")
    frozen_artifacts = plan.get("artifacts", {})
    for alias in "ABC":
        artifact = frozen_artifacts.get(f"restore_{alias}", {})
        image = _repo_path(artifact.get("image_file", ""), f"Board {alias} frozen restore image")
        receipt = _repo_path(artifact.get("receipt_file", ""),
                             f"Board {alias} frozen restore build receipt")
        if (not image.is_file() or image.stat().st_size != artifact.get("image_bytes") or
                _sha256(image) != artifact.get("image_sha256") or
                not receipt.is_file() or _sha256(receipt) != artifact.get("receipt_sha256")):
            raise ValueError(f"Board {alias} exact restore image/build receipt changed")
    ports = _resolve_ports(plan, {"A": port_a, "B": port_b, "C": port_c})
    recovery_checkpoint = {
        "file": _relative(checkpoint_path),
        "sha256": _sha256(checkpoint_path),
        "flash_attempted_aliases": sorted(
            alias for alias, item in checkpoint.get("boards", {}).items()
            if isinstance(item, dict) and item.get("flash_attempted") is True),
    }
    base_recovery_path = _repo_path(plan["outputs"]["restoration_recovery"],
                                    "recovery restoration receipt")
    prior_receipts = sorted(base_recovery_path.parent.glob("restoration-recovery*.json"))
    for prior_path in prior_receipts:
        prior = _read_json(prior_path, "prior recovery receipt")
        if (prior.get("schema") != RESTORE_SCHEMA or
                prior.get("preregistration_sha256") != plan_hash or
                prior.get("recovery_checkpoint") != recovery_checkpoint):
            raise ValueError("prior recovery receipt is not bound to this exact plan/checkpoint")
        if (prior.get("result") == "PASS" and prior.get("all_restored") is True and
                prior.get("all_board_radio_off") is True):
            return prior
    if not prior_receipts:
        recovery_path = base_recovery_path
    else:
        recovery_path = base_recovery_path.with_name(
            f"{base_recovery_path.stem}-{len(prior_receipts) + 1:02d}{base_recovery_path.suffix}")
    pre_restore_source: dict[str, Any]
    try:
        pre_restore_source = _force_source_off_for_recovery(ports["B"], identities["B"])
    except BaseException as exc:
        # A source which cannot answer status/ESTOP may be interrupted mid-flash.
        # The exact identity-bound ROM flash restore is still the next recovery
        # action; the already bounded firmware hard stop limits the event.
        pre_restore_source = {
            "result": "FAIL", "radio_off_verified": False,
            "error": {"type": type(exc).__name__, "message": str(exc)},
        }
    try:
        pre_restore_receiver = _target_safe_off(ports, plan)
    except BaseException as exc:
        pre_restore_receiver = {
            "all_off": False,
            "error": {"type": type(exc).__name__, "message": str(exc)},
        }
    recovery = _restore_all(ports, plan, recovery_path, plan_hash=plan_hash,
                            recovery_checkpoint=recovery_checkpoint)
    recovery["pre_recovery_source_estop"] = pre_restore_source
    recovery["pre_recovery_target_safe_off"] = pre_restore_receiver
    _write_json(recovery_path, recovery)
    run_path = _repo_path(plan["outputs"]["run"], "run receipt for recovery update")
    if run_path.is_file():
        run_receipt = _read_json(run_path, "run receipt for recovery update")
        if run_receipt.get("preregistration_sha256") != plan_hash:
            raise ValueError("existing run receipt does not bind the recovery plan")
        run_receipt["restoration_recovery_receipt"] = _relative(recovery_path)
        run_receipt["restoration_recovery_sha256"] = _sha256(recovery_path)
        run_receipt["restoration_recovery_result"] = recovery.get("result")
        if recovery.get("result") == "PASS":
            run_receipt["restoration_result"] = "PASS"
            run_receipt["all_restored"] = True
            run_receipt["all_restored_radios_off"] = True
            if run_receipt.get("result") == "CAPTURED_ALL_24":
                run_receipt["result"] = "PASS"
        run_receipt["updated_utc"] = _utc_now()
        _write_json(run_path, run_receipt)
    return recovery


def run(plan_path: Path, *, operator_confirmation: str | None = None,
        port_a: str | None = None, port_b: str | None = None,
        port_c: str | None = None) -> dict[str, Any]:
    plan_path = _repo_path(plan_path, "preregistration")
    plan, plan_hash = _verify_plan(plan_path, live=True)
    if operator_confirmation != OPERATOR_CONFIRMATION:
        raise PermissionError(
            f"bounded 2.412 GHz pilot requires --operator-confirmation {OPERATOR_CONFIRMATION}")
    output_dir = plan_path.parent
    ports = _resolve_ports(plan, {"A": port_a, "B": port_b, "C": port_c})
    expected_outputs = [plan_path, output_dir / "installation.json", output_dir / "run.json",
                        output_dir / "restoration.json"]
    existing = list(output_dir.iterdir())
    if existing != [plan_path] and set(existing) != {plan_path}:
        raise FileExistsError("frozen pilot directory must contain only preregistration before run")

    installation_path = output_dir / "installation.json"
    run_path = output_dir / "run.json"
    restoration_path = output_dir / "restoration.json"
    installation: dict[str, Any] = {
        "schema": INSTALL_SCHEMA,
        "result": "IN-PROGRESS",
        "created_utc": _utc_now(),
        "preregistration_file": _relative(plan_path),
        "preregistration_sha256": plan_hash,
        "ports": ports,
        "usb_identity_sha256_by_alias": plan["usb_identity_sha256_by_alias"],
        "target_flash_attempted": False,
        "flash_attempted_any": False,
        "boards": {},
        "current_image_readback": None,
        "receipt_file_path": str(installation_path),
    }
    run_receipt: dict[str, Any] = {
        "schema": RUN_SCHEMA,
        "result": "NOT-RUN",
        "created_utc": _utc_now(),
        "preregistration_file": _relative(plan_path),
        "preregistration_sha256": plan_hash,
        "ports": ports,
        "usb_identity_sha256_by_alias": plan["usb_identity_sha256_by_alias"],
        "schedule_seed": plan["schedule_seed"],
        "schedule": plan["schedule"],
        "banks": [],
        "command_limits": {
            "max_active_events": MAX_ACTIVE_EVENTS,
            "max_commanded_gate_on_ms": COMMAND_GATE_ON_CAP_MS,
            "commanded_duration_per_event_ms": 3100,
            "gate_on_cap_accounting": (
                "reserve 3100 ms for each attempted TX START command; this is a command-duration "
                "bound, not measured RF gate timing"),
            "active_operator_confirmation": OPERATOR_CONFIRMATION,
            "event_actual_rf_power_measured": False,
        },
        "interpretation_scope": {
            "host_timing_is_shared_rf_or_sample_clock": False,
            "absolute_rf_frequency_or_power_calibrated": False,
            "source_relative_peer_detection_only": True,
        },
        "restoration_receipt": restoration_path.name,
    }
    _write_json(installation_path, installation, exclusive=True)
    _write_json(run_path, run_receipt, exclusive=True)
    failure: str | None = None
    result: dict[str, Any] = run_receipt
    try:
        installation["initial_restore_profiles"] = restore_helpers._live_restore_profiles(ports, plan)
        installation["current_image_readback"] = _validate_original_applications(ports, plan)
        _write_json(installation_path, installation)
        installation["target_flash_attempted"] = True
        installation["flash_attempted_any"] = True
        _write_json(installation_path, installation)
        installed = _install_targets(ports, plan, installation, installation_path)
        if not installed:
            run_receipt["result"] = "NOT-RUN_INSTALL-FAIL"
            failure = "target firmware installation failed; restoration follows"
        else:
            target_status: dict[str, Any] = {}
            for alias in "ABC":
                target_status[alias] = (
                    _verify_receiver_target(ports[alias], plan["usb_identity_sha256_by_alias"][alias])
                    if alias in "AC" else
                    _verify_target_tx(ports[alias], plan["usb_identity_sha256_by_alias"][alias]))
            run_receipt["target_status_before_run"] = target_status
            run_receipt["result"] = "IN-PROGRESS"
            _write_json(run_path, run_receipt)

            commanded_ms = 0
            active_count = 0
            for spec in plan["schedule"]:
                _refresh_ports(ports, plan["usb_identity_sha256_by_alias"], require_all=True)
                run_receipt["ports"] = dict(ports)
                if spec["condition"] == "bounded-active":
                    if active_count >= MAX_ACTIVE_EVENTS or commanded_ms + 3100 > COMMAND_GATE_ON_CAP_MS:
                        raise RuntimeError("bounded active event would exceed the frozen event/duration cap")
                payload_path = output_dir / f"bank-{int(spec['sequence']):02d}.raw32"
                source_state_path = payload_path.with_suffix(".source.json")
                record: dict[str, Any] = {
                    **spec,
                    "result": "IN-PROGRESS",
                    "payload_file": payload_path.name,
                    "metadata_file": payload_path.with_suffix(".metadata.bin").name,
                    "bank_receipt_file": payload_path.with_suffix(".bank.json").name,
                    "source_state_file": source_state_path.name,
                    "started_utc": _utc_now(),
                }
                run_receipt["banks"].append(record)
                _write_json(run_path, run_receipt)
                outcome = _capture_one(spec, plan, ports, payload_path)
                _write_json(source_state_path, outcome["source_state"], exclusive=True)
                if (spec["condition"] == "bounded-active" and
                        outcome["source_state"].get("start_command_attempted") is True):
                    active_count += 1
                    commanded_ms += 3100
                bank_receipt_path = payload_path.with_suffix(".bank.json")
                row_pass = outcome.get("result") == "PASS"
                record.update({
                    "capture_result": "PASS" if outcome.get("bank") else "FAIL",
                    "source_state_result": outcome["source_state"].get("result"),
                    "source_event_attempted": bool(
                        outcome["source_state"].get("arm_command_attempted") or
                        outcome["source_state"].get("start_command_attempted")),
                    "result": "PASS" if row_pass else "FAIL",
                    "completed_utc": _utc_now(),
                    "artifacts": {
                        name: {"file": path.name, "bytes": path.stat().st_size,
                               "sha256": _sha256(path)}
                        for name, path in {
                            "payload": payload_path,
                            "metadata": payload_path.with_suffix(".metadata.bin"),
                            "bank_receipt": bank_receipt_path,
                            "source_state": source_state_path,
                        }.items() if path.is_file()
                    },
                })
                if outcome.get("failure"):
                    record["failure"] = outcome["failure"]
                    failure = (f"capture {spec['capture_id']} stopped at first failure: "
                               f"{outcome['failure'].get('type')}: {outcome['failure'].get('message')}")
                _write_json(run_path, run_receipt)
                if not row_pass:
                    break
            run_receipt["active_event_count"] = active_count
            run_receipt["commanded_gate_on_ms"] = commanded_ms
            if failure is None and len(run_receipt["banks"]) == CAPTURE_COUNT:
                run_receipt["result"] = "CAPTURED_ALL_24"
            else:
                run_receipt["result"] = "STOPPED_FIRST_FAILURE"
    except KeyboardInterrupt:
        failure = failure or "operator interrupted campaign; source-off and restore are mandatory"
        run_receipt["result"] = "INTERRUPTED"
    except BaseException as exc:
        failure = failure or f"runner: {type(exc).__name__}: {exc}"
        run_receipt["runner_error"] = {"type": type(exc).__name__, "message": str(exc)}
        if run_receipt.get("result") == "NOT-RUN":
            run_receipt["result"] = "SETUP-FAIL"
    finally:
        if installation.get("flash_attempted_any") is True:
            try:
                restoration = _restore_all(ports, plan, restoration_path, plan_hash=plan_hash)
            except BaseException as exc:
                restoration = {
                    "schema": RESTORE_SCHEMA, "result": "FAIL",
                    "all_restored": False, "all_board_radio_off": False,
                    "unexpected_error": {"type": type(exc).__name__, "message": str(exc)},
                }
                try:
                    _write_json(restoration_path, restoration)
                except BaseException:
                    pass
        else:
            restoration = {
                "schema": RESTORE_SCHEMA,
                "result": "NOT-REQUIRED_NO-FLASH",
                "created_utc": _utc_now(),
                "all_board_radio_off": _target_safe_off(ports, plan).get("all_off") is True,
            }
            _write_json(restoration_path, restoration)
        run_receipt["restoration_result"] = restoration.get("result")
        run_receipt["all_restored"] = restoration.get("all_restored")
        run_receipt["all_restored_radios_off"] = restoration.get("all_board_radio_off")
        run_receipt["failure"] = failure
        run_receipt["completed_utc"] = _utc_now()
        if run_receipt.get("result") == "CAPTURED_ALL_24":
            run_receipt["result"] = ("PASS" if restoration.get("result") == "PASS"
                                      else "FAIL_RESTORATION")
        try:
            _write_json(run_path, run_receipt)
        except BaseException as exc:
            run_receipt["final_receipt_write_error"] = f"{type(exc).__name__}: {exc}"
    return result


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--operator-confirmation",
                        help=f"required to enable bounded TX: {OPERATOR_CONFIRMATION}")
    parser.add_argument("--restore-only", action="store_true",
                        help="restore A/B/C from a checkpoint after an interrupted run")
    parser.add_argument("--installation-checkpoint", type=Path,
                        help="plan-bound installation.json required with --restore-only")
    parser.add_argument("--port-a")
    parser.add_argument("--port-b")
    parser.add_argument("--port-c")
    args = parser.parse_args()
    if args.restore_only:
        if args.installation_checkpoint is None:
            parser.error("--restore-only requires --installation-checkpoint")
        result = restore_only(args.plan, args.installation_checkpoint,
                              port_a=args.port_a, port_b=args.port_b,
                              port_c=args.port_c)
    else:
        if args.installation_checkpoint is not None:
            parser.error("--installation-checkpoint is only valid with --restore-only")
        result = run(args.plan, operator_confirmation=args.operator_confirmation,
                     port_a=args.port_a, port_b=args.port_b, port_c=args.port_c)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("result") == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
