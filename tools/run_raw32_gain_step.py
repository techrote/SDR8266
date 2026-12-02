#!/usr/bin/env python3
"""Run one immutable 36-bank, source-bounded RAW32 gain-step experiment."""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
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
from sdr8266.raw32_gain_step_analysis import MANIFEST_SCHEMA  # noqa: E402
from sdr8266.rawburst_gain_step_capture import (  # noqa: E402
    GAIN_VERSION,
    _parse_gain_init_fields,
    _read_info as _read_gain_info,
    _validate_info as _validate_gain_info,
    _verify_gain_profile,
    capture_raw32_gain_step_bank_on_serial,
)
from sdr8266.serialbench import (  # noqa: E402
    _connect as _connect_serial,
    validate_candidate_fingerprint,
)
from sdr8266.txcontrol import operate_tx_fixture  # noqa: E402
import preregister_raw32_gain_step as prereg  # noqa: E402
import run_raw32_longcode_bank_smoke as bank_smoke  # noqa: E402
import run_raw32_longcode_pilot as pilot  # noqa: E402

PLAN_SCHEMA = prereg.PLAN_SCHEMA
RUN_SCHEMA = prereg.RUN_SCHEMA
INSTALL_SCHEMA = "sdr8266-raw32-gain-step-installation/1"
RESTORE_SCHEMA = "sdr8266-raw32-gain-step-restoration/1"
RECEIVER_BAUD = 115200
SOURCE_BAUD = 115200
OPERATOR_CONFIRMATION = prereg.OPERATOR_CONFIRMATION
ACTIVE_DURATION_MS = prereg.ACTIVE_DURATION_MS
ACTIVE_EVENTS = prereg.ACTIVE_EVENTS
MAX_PREFLIGHT_AGE_S = prereg.MAX_PREFLIGHT_AGE_S
ARM_COMMAND = b"TX ARM LOW_POWER_ISM_2412\n"
START_COMMAND = b"TX START LONG_CODE_PILOT\n"
ESTOP_COMMAND = b"TX ESTOP\n"
ACK_TO_GO_TARGET_NS = 25_000_000


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _source_sha256(path: Path) -> str:
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(text.encode("utf-8")).hexdigest().upper()


def _connect_source_serial(port: str) -> Any:
    """Use the shared no-reset opener with the TX source's pinned UART profile."""
    return _connect_serial(port, SOURCE_BAUD, timeout=0.05, write_timeout=1.0)


def _repo_path(value: str | Path, label: str) -> Path:
    return prereg._repo_path(value, label)


def _read_json(path: Path, label: str) -> dict[str, Any]:
    return prereg._read_json(path, label)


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


def _verify_artifact_entry(entry: Any, label: str) -> None:
    if not isinstance(entry, dict):
        raise ValueError(f"frozen {label} artifact entry is malformed")
    receipt = _repo_path(entry.get("receipt_file", ""), f"{label} build receipt")
    image = _repo_path(entry.get("image_file", ""), f"{label} image")
    if (not receipt.is_file() or _sha256(receipt) != entry.get("receipt_sha256") or
            not image.is_file() or image.stat().st_size != entry.get("image_bytes") or
            _sha256(image) != entry.get("image_sha256")):
        raise ValueError(f"frozen {label} build receipt or image changed")
    value = _read_json(receipt, f"{label} build receipt")
    if value.get("result") != "PASS" or value.get("specimen") != entry.get("specimen"):
        raise ValueError(f"frozen {label} build receipt no longer identifies the exact passing build")
    if label == "receiver_target":
        map_path = _repo_path(entry.get("map_receipt_file", ""), "receiver target map receipt")
        if not map_path.is_file() or _sha256(map_path) != entry.get("map_receipt_sha256"):
            raise ValueError("frozen gain-step map receipt is missing or changed")
        map_receipt = _read_json(map_path, "receiver target map receipt")
        try:
            prereg._validate_target_map_receipt(
                map_receipt, value.get("target_elf_sha256"))
        except ValueError as exc:
            raise ValueError(f"frozen gain-step map receipt no longer qualifies target ELF: {exc}") from exc


def _validate_plan_layout(plan: dict[str, Any]) -> dict[str, Any]:
    """Recheck the immutable measured geometry before any device operation."""
    try:
        return prereg.validate_fixed_layout_record(plan.get("fixed_layout"))
    except ValueError as exc:
        raise ValueError(f"frozen fixed-layout record is invalid: {exc}") from exc


def _verify_plan(plan_path: Path, *, live: bool) -> tuple[dict[str, Any], str]:
    plan_path = _repo_path(plan_path, "gain-step preregistration")
    plan = _read_json(plan_path, "gain-step preregistration")
    if plan.get("schema") != PLAN_SCHEMA or plan.get("result") != "NOT-RUN":
        raise ValueError("runner requires an immutable NOT-RUN gain-step plan")
    seed = plan.get("schedule_seed")
    if not isinstance(seed, str) or re.fullmatch(r"[0-9A-F]{16}", seed) is None:
        raise ValueError("frozen schedule seed must be 16 uppercase hexadecimal digits")
    schedule = prereg.expected_schedule(int(seed, 16))
    if schedule != plan.get("schedule"):
        raise ValueError("frozen schedule differs from seeded randomized blocks")
    assignments = [
        {"capture_id": row["capture_id"], "gain_index": row["gain_index"],
         "state": row["condition"]}
        for row in schedule
    ]
    if assignments != plan.get("assignments"):
        raise ValueError("frozen analysis assignments differ from the exact run schedule")
    outputs = plan.get("outputs", {})
    output_dir = plan_path.parent
    expected_outputs = {
        "root": prereg._relative(output_dir),
        "preregistration": prereg._relative(plan_path),
        "installation": prereg._relative(output_dir / "installation.json"),
        "run": prereg._relative(output_dir / "run.json"),
        "analysis_manifest": prereg._relative(output_dir / "analysis-manifest.json"),
        "analysis": prereg._relative(output_dir / "analysis.json"),
        "association": prereg._relative(output_dir / "association.json"),
        "restoration": prereg._relative(output_dir / "restoration.json"),
        "restoration_recovery": prereg._relative(output_dir / "restoration-recovery.json"),
    }
    if outputs != expected_outputs:
        raise ValueError("frozen output paths differ from the plan directory")
    _validate_plan_layout(plan)
    implementation = plan.get("implementation_file_sha256_normalized_lf")
    if not isinstance(implementation, dict) or set(implementation) != set(prereg.IMPLEMENTATION_FILES):
        raise ValueError("implementation source closure differs from the gain-step runner")
    for relative, expected_hash in implementation.items():
        source = _repo_path(relative, "implementation source")
        if not source.is_file() or _source_sha256(source) != expected_hash:
            raise ValueError(f"frozen implementation source changed: {relative}")
    artifacts = plan.get("artifacts", {})
    if set(artifacts) != {"receiver_target", "source_target", "restore_A", "restore_B"}:
        raise ValueError("frozen artifact set differs from the fixed A/B flashing plan")
    for name, entry in artifacts.items():
        _verify_artifact_entry(entry, name)
    if (artifacts["receiver_target"].get("firmware_version") != GAIN_VERSION or
            artifacts["source_target"].get("image_sha256") != method._LONG_CODE_TX_PROFILE_021["image_sha256"] or
            artifacts["restore_A"].get("image_sha256") !=
            "9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE"):
        raise ValueError("frozen target/source/restore firmware identities differ from approved profiles")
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
        preflight, bindings = prereg._validate_preflight(
            collection_path, now_utc=datetime.now(timezone.utc))
        if (bindings.get("collection") != preflight_ref.get("collection") or
                bindings.get("boards") != preflight_ref.get("board_receipts") or
                preflight.get("boards") != boards):
            raise ValueError("fresh A/B/C preflight differs from frozen identity and profiles")
        age = (datetime.now(timezone.utc) -
               datetime.fromisoformat(preflight["created_utc"].replace("Z", "+00:00"))).total_seconds()
        if age < -5 or age > min(MAX_PREFLIGHT_AGE_S,
                                 int(preflight_ref.get("max_age_seconds_at_run", -1))):
            raise ValueError("frozen A/B/C preflight is stale or future-dated")
    return plan, _sha256(plan_path)


def _resolve_ports(plan: dict[str, Any], overrides: dict[str, str | None]) -> dict[str, str]:
    identities = plan["usb_identity_sha256_by_alias"]
    current, failures = bank_smoke._currently_identified_ports(identities)
    result: dict[str, str] = {}
    for alias in "ABC":
        port = overrides.get(alias) or current.get(alias)
        if not port:
            raise RuntimeError(f"Board {alias} USB identity is not uniquely enumerated: " +
                               failures.get(alias, "missing fingerprint match"))
        validate_candidate_fingerprint(port, identities[alias])
        result[alias] = port
    if len({value.casefold() for value in result.values()}) != 3:
        raise RuntimeError("runtime A/B/C port map is not distinct")
    return result


def _refresh_ports(ports: dict[str, str], identities: dict[str, str], *,
                   require_all: bool = True) -> dict[str, str]:
    current, failures = bank_smoke._currently_identified_ports(identities)
    for alias in "ABC":
        if alias in current:
            ports[alias] = current[alias]
        else:
            ports.pop(alias, None)
    if require_all and failures:
        detail = "; ".join(f"{alias}: {reason}" for alias, reason in failures.items())
        raise RuntimeError("cannot reidentify all three ESP8266 boards: " + detail)
    return failures


def _receiver_status(port: str, identity: str) -> dict[str, Any]:
    validate_candidate_fingerprint(port, identity)
    with rawburst_capture._connect(port, RECEIVER_BAUD, timeout=0.5) as ser:
        info = _read_gain_info(ser)
    _validate_gain_info(info, baud=RECEIVER_BAUD)
    if (info.get("version") != GAIN_VERSION or info.get("radio") != "off" or
            info.get("channel") != 0 or info.get("rx_pll_offset_units") != 0):
        raise RuntimeError("receiver status does not show exact gain candidate, centered and radio-off")
    return {"result": "PASS", "firmware": info, "radio_off_verified": True}


def _receiver_off(port: str, identity: str) -> dict[str, Any]:
    """Fingerprint-gated candidate-only INFO/OFF/INFO recovery path."""
    validate_candidate_fingerprint(port, identity)
    with rawburst_capture._connect(port, RECEIVER_BAUD, timeout=0.5) as ser:
        before = _read_gain_info(ser)
        _validate_gain_info(before, baud=RECEIVER_BAUD)
        if before.get("version") != GAIN_VERSION:
            raise RuntimeError("refusing candidate OFF on a different firmware profile")
        ser.reset_input_buffer()
        if ser.write(b"OFF\n") != 4:
            raise IOError("short gain-step receiver OFF command write")
        ser.flush()
        ack = rawburst_capture._read_result_line(
            ser, time.monotonic() + 2.0, (b"OFF ", b"ERR ")).decode("ascii")
        if ack != "OFF ok":
            raise RuntimeError(f"gain-step receiver OFF did not acknowledge: {ack!r}")
        after = _read_gain_info(ser)
    _validate_gain_info(after, baud=RECEIVER_BAUD)
    if (after.get("version") != GAIN_VERSION or after.get("radio") != "off" or
            after.get("rx_pll_offset_units") != 0):
        raise RuntimeError("gain-step receiver final INFO did not verify radio-off/center")
    return {"result": "PASS", "off_ack": ack, "before": before,
            "firmware": after, "radio_off_verified": True}


def _verify_gain_target(port: str, identity: str) -> dict[str, Any]:
    state = _receiver_status(port, identity)
    info = state["firmware"]
    if (info.get("chip") != "ESP8266EX" or info.get("flash_bytes") != 4_194_304 or
            info.get("cpu_mhz") != 80 or info.get("serial_baud") != RECEIVER_BAUD or
            info.get("map_safe") is not True or info.get("raw32_gain_steps") is not True or
            info.get("raw32_bank_rows") != 32 or
            info.get("raw32_bank_samples_per_row") != 64 or
            info.get("raw32_bank_period_us") != 100_000 or
            info.get("raw32_bank_longcode_profile") is not True or
            info.get("gain_profile_readback_verified") not in {False, True}):
        raise RuntimeError("receiver INFO does not qualify the exact BANK32 gain-step profile")
    return state


def _verify_target_tx(port: str, identity: str) -> dict[str, Any]:
    status = pilot._source_status(port, identity)
    return {"result": "PASS", "firmware": status["firmware"],
            "radio_off_verified": True, "status": status}


def _smoke_gain_profiles(ports: dict[str, str], identities: dict[str, str]) -> dict[str, Any]:
    """No-source/no-capture readback smoke across all selector indices."""
    source_before = pilot._source_status(ports["B"], identities["B"])
    if not pilot._source_safe_off(source_before.get("firmware", {})):
        raise RuntimeError("Board B must be source-off before receiver gain selector smoke")
    profiles: list[dict[str, Any]] = []
    for gain_index in (0, 1, 2):
        _refresh_ports(ports, identities, require_all=True)
        validate_candidate_fingerprint(ports["A"], identities["A"])
        with rawburst_capture._connect(ports["A"], RECEIVER_BAUD, timeout=0.5) as ser:
            before = _read_gain_info(ser)
            _validate_gain_info(before, baud=RECEIVER_BAUD)
            if (before.get("version") != GAIN_VERSION or before.get("radio") != "off" or
                    before.get("channel") != 0 or before.get("rx_pll_offset_units") != 0):
                raise RuntimeError("gain-selector smoke requires candidate receiver boot/status radio-off")
            command = f"INIT 1 0 {gain_index}\n".encode("ascii")
            ser.reset_input_buffer()
            if ser.write(command) != len(command):
                raise IOError("short gain-selector smoke INIT write")
            ser.flush()
            init_line = rawburst_capture._read_result_line(
                ser, time.monotonic() + 3.0, (b"INIT ", b"ERR "))
            if not init_line.startswith(b"INIT ok "):
                raise RuntimeError("gain-selector smoke INIT failed: " +
                                   init_line.decode("ascii", errors="replace"))
            init_text = init_line.decode("ascii").strip()
            init_fields = _parse_gain_init_fields(init_text)
            _verify_gain_profile(init_fields, gain_index, label="gain-selector smoke INIT")
            if (init_fields.get("channel") != "1" or
                    init_fields.get("rx_pll_offset_units") != "0" or
                    init_fields.get("pll_offset_readback") != "false"):
                raise RuntimeError("gain-selector smoke INIT did not confirm channel 1/center")
            info = _read_gain_info(ser)
            _validate_gain_info(info, baud=RECEIVER_BAUD)
            _verify_gain_profile(info, gain_index, label="gain-selector smoke INFO")
            if ser.write(b"OFF\n") != 4:
                raise IOError("short receiver OFF write during gain-selector smoke")
            ser.flush()
            off_ack = rawburst_capture._read_result_line(
                ser, time.monotonic() + 2.0, (b"OFF ", b"ERR ")).decode("ascii").strip()
            if off_ack != "OFF ok":
                raise RuntimeError(f"gain-selector smoke OFF failed: {off_ack!r}")
            final_info = _read_gain_info(ser)
        _validate_gain_info(final_info, baud=RECEIVER_BAUD)
        _verify_gain_profile(final_info, gain_index, label="gain-selector smoke final INFO")
        if final_info.get("radio") != "off":
            raise RuntimeError("gain-selector smoke did not end radio-off")
        profiles.append({
            "gain_index": gain_index,
            "init": init_text,
            "final_info": final_info,
            "off_ack": off_ack,
            "result": "PASS",
            "capture_started": False,
            "tx_started": False,
        })
    source_after = pilot._source_status(ports["B"], identities["B"])
    if not pilot._source_safe_off(source_after.get("firmware", {})):
        raise RuntimeError("Board B left source-off during receiver selector smoke")
    stable_source_keys = (
        "firmware", "version", "protocol", "chip", "flash_bytes", "cpu_mhz",
        "radio", "channel", "center_mhz", "tx_pll_offset_units", "ask", "apwr_code",
        "capabilities", "tone_gate_off_readback", "tx_clock_readback",
        "wifi_off_readback", "shutdown_checks_passed",
    )
    before_firmware = source_before.get("firmware", {})
    after_firmware = source_after.get("firmware", {})
    if (not isinstance(before_firmware, dict) or not isinstance(after_firmware, dict) or
            any(before_firmware.get(key) != after_firmware.get(key)
                for key in stable_source_keys)):
        raise RuntimeError("Board B source status changed during receiver selector smoke")
    return {"result": "PASS", "profiles": profiles,
            "source_before": source_before, "source_after": source_after,
            "capture_started": False, "tx_started": False,
            "scope": "explicit gain 0/1/2 INIT readback; receiver OFF between profiles; source status-only"}


def _verify_original_apps(ports: dict[str, str], plan: dict[str, Any]) -> dict[str, Any]:
    identities = plan["usb_identity_sha256_by_alias"]
    result: dict[str, Any] = {}
    for alias in ("A", "B"):
        _refresh_ports(ports, identities, require_all=True)
        artifact = plan["artifacts"][f"restore_{alias}"]
        readback = bank_smoke._read_flash_hash(
            ports[alias], identities[alias], artifact["image_bytes"])
        passed = (readback.get("readback_bytes") == artifact["image_bytes"] and
                  readback.get("readback_sha256") == artifact["image_sha256"])
        result[alias] = {**readback, "expected_sha256": artifact["image_sha256"],
                         "result": "PASS" if passed else "FAIL"}
        if not passed:
            raise RuntimeError(f"Board {alias} application differs from the frozen exact restore image")
    return result


def _install_targets(ports: dict[str, str], plan: dict[str, Any],
                     installation: dict[str, Any], path: Path) -> bool:
    identities = plan["usb_identity_sha256_by_alias"]
    target_by_alias = {"A": "receiver_target", "B": "source_target"}
    for alias in ("B", "A"):
        _refresh_ports(ports, identities, require_all=True)
        installation["ports"] = dict(ports)
        artifact_name = target_by_alias[alias]
        record: dict[str, Any] = {
            "result": "IN-PROGRESS",
            "target_artifact": artifact_name,
            "flash_attempted": True,
            "started_utc": _utc_now(),
        }
        installation.setdefault("boards", {})[alias] = record
        installation["target_flash_attempted"] = True
        installation["flash_attempted_any"] = True
        _write_json(path, installation)
        try:
            artifact = plan["artifacts"][artifact_name]
            record["flash"] = bank_smoke._flash_image(
                ports[alias], identities[alias], artifact["image_file"],
                artifact["image_sha256"], artifact["image_bytes"])
            _refresh_ports(ports, identities, require_all=True)
            installation["ports"] = dict(ports)
            record["target_info"] = (
                _verify_gain_target(ports[alias], identities[alias])
                if alias == "A" else _verify_target_tx(ports[alias], identities[alias]))
            record["result"] = "PASS"
            record["completed_utc"] = _utc_now()
        except Exception as exc:
            record["result"] = "FAIL"
            record["error"] = {"type": type(exc).__name__, "message": str(exc)}
            installation["failure"] = {"alias": alias, **record["error"]}
            _write_json(path, installation)
            return False
        _write_json(path, installation)
    installation["result"] = "PASS"
    installation["completed_utc"] = _utc_now()
    _write_json(path, installation)
    return True


def _capture_one(spec: dict[str, Any], plan: dict[str, Any], ports: dict[str, str],
                 payload_path: Path, run_receipt: dict[str, Any]) -> dict[str, Any]:
    receiver_identity = plan["usb_identity_sha256_by_alias"]["A"]
    source_identity = plan["usb_identity_sha256_by_alias"]["B"]
    source_port = ports["B"]
    condition = spec["condition"]
    source_before: dict[str, Any] | None = None
    source_after: dict[str, Any] | None = None
    source_ser: Any = None
    bank: dict[str, Any] | None = None
    source_state: dict[str, Any] = {
        "schema": method.SOURCE_STATE_SCHEMA,
        "result": "IN-PROGRESS",
        "condition": condition,
        "schedule_condition": condition,
        "capture_id": spec["capture_id"],
        "sequence": spec["sequence"],
        "block": spec["block"],
        "gain_index": spec["gain_index"],
        "receiver_alias": "A",
        "board_alias": "B",
        "port": source_port,
        "usb_identity_sha256": source_identity,
        "firmware_profile": dict(method._LONG_CODE_TX_PROFILE_021),
        "installed_image_readback_sha256": plan["artifacts"]["source_target"]["image_sha256"],
        "status_before": None,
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
        "gain_index": spec["gain_index"],
    }
    try:
        before_status = pilot._source_status(source_port, source_identity)
        source_before = before_status
        source_state["status_before"] = before_status
        if condition != "source-off":
            validate_candidate_fingerprint(source_port, source_identity)
            source_ser = _connect_source_serial(source_port)
            direct_info = pilot._read_info21(source_ser)
            if not pilot._source_safe_off(direct_info):
                raise RuntimeError("Board B direct INFO before source event is not source-off")

        def send(command: bytes, prefix: str, timeout_s: float) -> tuple[str, int, int, int]:
            if source_ser is None:
                raise RuntimeError("source command was requested for a source-off condition")
            source_ser.reset_input_buffer()
            write_start = time.perf_counter_ns()
            written = source_ser.write(command)
            if written != len(command):
                raise IOError(f"short TX command write ({written!r} of {len(command)} bytes)")
            source_ser.flush()
            write_complete = time.perf_counter_ns()
            response = pilot._read_tx_line(source_ser, prefix, timeout_s)
            ack_received = time.perf_counter_ns()
            return response, write_start, write_complete, ack_received

        def before_go(_ready: dict[str, Any], _hook_ns: int) -> None:
            if condition == "source-off":
                return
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
                raise RuntimeError("Board B ARM ACK differs from the exact gate-off profile")
            if condition == "arm-only":
                return

            if run_receipt["command_limits"]["active_events_attempted"] >= ACTIVE_EVENTS:
                raise RuntimeError("bounded source-event counter reached its fixed cap")
            run_receipt["command_limits"]["active_events_attempted"] += 1
            run_receipt["command_limits"]["commanded_gate_on_ms_attempted"] += ACTIVE_DURATION_MS
            if run_receipt["command_limits"]["commanded_gate_on_ms_attempted"] > \
                    prereg.COMMAND_GATE_ON_CAP_MS:
                raise RuntimeError("bounded source duration would exceed its frozen cap")
            run_receipt["command_limits"]["last_active_event_attempted"] = spec["capture_id"]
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
                raise RuntimeError("Board B START ACK differs from the fixed long-code pilot")
            remaining = ACK_TO_GO_TARGET_NS - (time.perf_counter_ns() - start_received)
            if remaining > 0:
                time.sleep(remaining / 1_000_000_000.0)

        def before_go_write(_ready: dict[str, Any], hook_ns: int) -> None:
            if condition != "bounded-active":
                return
            host = source_state["host_timing"]
            ack = host["start_ack_received_monotonic_ns"]
            write = host["start_command_write_start_monotonic_ns"]
            if not (pilot.ACK_TO_GO_MIN_NS <= hook_ns - ack <= pilot.ACK_TO_GO_MAX_NS):
                raise RuntimeError("START ACK-to-GO host interval is outside 10..50 ms")
            if hook_ns - write > pilot.START_TO_GO_MAX_NS:
                raise RuntimeError("START write-to-GO host interval exceeds 90 ms")

        def on_failure(_exc: BaseException) -> None:
            if source_ser is not None and source_state.get("arm_command_attempted") is True and \
                    source_state.get("stop_command_attempted") is not True:
                source_state["stop_command_attempted"] = True
                source_state["stop_command"] = "TX ESTOP"
                source_state["done_ack"] = pilot._source_estop(source_ser)

        validate_candidate_fingerprint(ports["A"], receiver_identity)
        with rawburst_capture._connect(ports["A"], RECEIVER_BAUD, timeout=0.25) as rx_ser:
            bank = capture_raw32_gain_step_bank_on_serial(
                rx_ser, payload_path, baud=RECEIVER_BAUD, timeout_s=10.0,
                gain_index=spec["gain_index"], before_go=before_go,
                before_go_write=before_go_write, on_failure=on_failure)

        if condition == "arm-only":
            if source_ser is None:
                raise RuntimeError("ARM-only source serial handle was not opened")
            source_state["stop_command_attempted"] = True
            source_state["stop_command"] = "TX ESTOP"
            source_state["done_ack"] = pilot._source_estop(source_ser)
        elif condition == "bounded-active":
            if source_ser is None:
                raise RuntimeError("active source serial handle was not opened")
            done = pilot._read_tx_line(source_ser, "TX_STOPPED ", 1.0)
            source_state["done_ack"] = done
            if not method._validate_long_code_stop_response(done):
                raise RuntimeError("natural 31-symbol DONE did not prove TX safe-off")
            source_state["natural_completion"] = True
        if source_ser is not None:
            source_ser.close()
            source_ser = None

        source_after = pilot._source_status(source_port, source_identity)
        source_state["status_after"] = source_after
        source_state.update(pilot._status_booleans(source_before, source_after))
        source_state["result"] = "PASS"
        pilot._check_source_event_timing(source_state, bank)
        eligible = method.source_state_eligibility(source_state, condition, bank)
        source_state["source_event_eligibility"] = eligible
        if eligible.get("result") != "PASS":
            raise RuntimeError("source event failed independent condition/timing eligibility")
        return {"result": "PASS", "bank": bank, "source_state": source_state,
                "source_event_eligibility": eligible,
                "acquisition_integrity": "PASS",
                "capture_id": spec["capture_id"], "gain_index": spec["gain_index"],
                "state": condition}
    except BaseException as exc:
        source_state["result"] = "FAIL"
        source_state["failure"] = {"type": type(exc).__name__, "message": str(exc)}
        if source_ser is not None and source_state.get("arm_command_attempted") is True and \
                source_state.get("stop_command_attempted") is not True:
            try:
                source_state["stop_command_attempted"] = True
                source_state["stop_command"] = "TX ESTOP"
                source_state["done_ack"] = pilot._source_estop(source_ser)
            except BaseException as stop_exc:
                source_state["stop_error"] = f"{type(stop_exc).__name__}: {stop_exc}"
        if source_ser is not None:
            try:
                source_ser.close()
            except BaseException:
                pass
        try:
            status_after = pilot._source_status(source_port, source_identity)
            source_state["status_after"] = status_after
            source_state.update(pilot._status_booleans(source_before, status_after))
        except BaseException as status_exc:
            source_state["status_after_error"] = f"{type(status_exc).__name__}: {status_exc}"
        failed: dict[str, Any] = {"result": "FAIL", "capture_id": spec["capture_id"],
                "gain_index": spec["gain_index"], "state": condition,
                "source_state": source_state,
                "failure": {"type": type(exc).__name__, "message": str(exc)}}
        if bank is not None:
            failed["bank"] = bank
        if source_state.get("source_event_eligibility") is not None:
            failed["source_event_eligibility"] = source_state["source_event_eligibility"]
        return failed


def _safe_off_all(ports: dict[str, str], plan: dict[str, Any]) -> dict[str, Any]:
    identities = plan["usb_identity_sha256_by_alias"]
    failures = _refresh_ports(ports, identities, require_all=False)
    result: dict[str, Any] = {}
    if "A" in ports:
        try:
            result["A"] = _receiver_off(ports["A"], identities["A"])
        except BaseException as candidate_error:
            try:
                validate_candidate_fingerprint(ports["A"], identities["A"])
                off = rawburst_capture.emergency_rawburst_off(ports["A"], baud=115200)
                info = off.get("firmware", {})
                if (off.get("radio_off_verified") is not True or
                        info.get("firmware") != "sdr8266-rawburst" or
                        info.get("version") != "0.1.3" or info.get("cpu_mhz") != 80 or
                        info.get("radio") != "off" or info.get("channel") != 0):
                    raise RuntimeError("fallback receiver OFF did not verify exact RAWBURST 0.1.3")
                result["A"] = {
                    "result": "PASS", "status": off, "radio_off_verified": True,
                    "candidate_off_error": f"{type(candidate_error).__name__}: {candidate_error}",
                }
            except BaseException as fallback_error:
                result["A"] = {
                    "result": "FAIL", "radio_off_verified": False,
                    "error": f"candidate={type(candidate_error).__name__}: {candidate_error}; "
                             f"fallback={type(fallback_error).__name__}: {fallback_error}",
                }
    else:
        result["A"] = {"result": "FAIL", "radio_off_verified": False,
                        "error": failures.get("A", "identity unavailable")}
    if "B" in ports:
        try:
            result["B"] = pilot._force_source_off_for_recovery(ports["B"], identities["B"])
        except BaseException as exc:
            result["B"] = {"result": "FAIL", "radio_off_verified": False,
                            "error": f"{type(exc).__name__}: {exc}"}
    else:
        result["B"] = {"result": "FAIL", "radio_off_verified": False,
                        "error": failures.get("B", "identity unavailable")}
    if "C" in ports:
        try:
            validate_candidate_fingerprint(ports["C"], identities["C"])
            off = rawburst_capture.emergency_rawburst_off(ports["C"], baud=460800)
            info = off.get("firmware", {})
            if (info.get("version") != "0.1.5" or info.get("cpu_mhz") != 160 or
                    info.get("radio") != "off"):
                raise RuntimeError("Board C final OFF differs from its untouched 0.1.5 profile")
            result["C"] = {"result": "PASS", "status": off, "radio_off_verified": True}
        except BaseException as exc:
            result["C"] = {"result": "FAIL", "radio_off_verified": False,
                            "error": f"{type(exc).__name__}: {exc}"}
    else:
        result["C"] = {"result": "FAIL", "radio_off_verified": False,
                        "error": failures.get("C", "identity unavailable")}
    result["all_off"] = all(result.get(alias, {}).get("result") == "PASS" and
                            result[alias].get("radio_off_verified") is True for alias in "ABC")
    return result


def _restore_all(ports: dict[str, str], plan: dict[str, Any], receipt_path: Path,
                 *, plan_hash: str, checkpoint: dict[str, Any] | None = None) -> dict[str, Any]:
    identities = plan["usb_identity_sha256_by_alias"]
    result: dict[str, Any] = {
        "schema": RESTORE_SCHEMA,
        "result": "IN-PROGRESS",
        "preregistration_sha256": plan_hash,
        "created_utc": _utc_now(),
        "ports": dict(ports),
        "usb_identity_sha256_by_alias": identities,
        "restore_order": ["B", "A"],
        "pre_restore_safe_off": _safe_off_all(ports, plan),
        "recovery_checkpoint": checkpoint,
        "restored": {},
        "final_safe_off": {},
        "board_C_flashed": False,
    }
    _write_json(receipt_path, result)
    failures: list[str] = []
    for alias in ("B", "A"):
        _refresh_ports(ports, identities, require_all=False)
        entry: dict[str, Any] = {"result": "IN-PROGRESS"}
        result["restored"][alias] = entry
        _write_json(receipt_path, result)
        try:
            if alias not in ports:
                raise RuntimeError("current USB identity map has no unique locator")
            artifact = plan["artifacts"][f"restore_{alias}"]
            entry["flash"] = bank_smoke._flash_image(
                ports[alias], identities[alias], artifact["image_file"],
                artifact["image_sha256"], artifact["image_bytes"])
            entry["readback"] = bank_smoke._read_flash_hash(
                ports[alias], identities[alias], artifact["image_bytes"])
            entry["result"] = (
                "PASS" if entry["readback"].get("readback_bytes") == artifact["image_bytes"] and
                entry["readback"].get("readback_sha256") == artifact["image_sha256"] else "FAIL")
            if entry["result"] != "PASS":
                raise RuntimeError("exact restore image readback mismatch")
        except BaseException as exc:
            entry["result"] = "FAIL"
            entry["error"] = {"type": type(exc).__name__, "message": str(exc)}
            failures.append(f"restore {alias}: {type(exc).__name__}: {exc}")
        _write_json(receipt_path, result)

    _refresh_ports(ports, identities, require_all=False)
    final: dict[str, Any] = {}
    for alias in "ABC":
        try:
            if alias not in ports:
                raise RuntimeError("current USB identity map has no unique locator")
            if alias == "A":
                artifact = plan["artifacts"]["restore_A"]
                readback = bank_smoke._read_flash_hash(
                    ports["A"], identities["A"], artifact["image_bytes"])
                if (readback.get("readback_bytes") != artifact["image_bytes"] or
                        readback.get("readback_sha256") != artifact["image_sha256"]):
                    raise RuntimeError("Board A exact application image readback failed")
                status = rawburst_capture.emergency_rawburst_off(ports["A"], baud=115200)
                info = status.get("firmware", {})
                passed = (status.get("radio_off_verified") is True and
                          info.get("firmware") == "sdr8266-rawburst" and
                          info.get("version") == "0.1.3" and
                          info.get("cpu_mhz") == 80 and info.get("channel") == 0 and
                          info.get("radio") == "off")
                status["exact_readback"] = readback
            elif alias == "B":
                artifact = plan["artifacts"]["restore_B"]
                readback = bank_smoke._read_flash_hash(
                    ports["B"], identities["B"], artifact["image_bytes"])
                if (readback.get("readback_bytes") != artifact["image_bytes"] or
                        readback.get("readback_sha256") != artifact["image_sha256"]):
                    raise RuntimeError("Board B exact application image readback failed")
                estop = operate_tx_fixture(ports["B"], "Board B", "estop")
                status = operate_tx_fixture(ports["B"], "Board B", "status")
                info = status.get("firmware", {})
                passed = (estop.get("radio_off_verified") is True and
                          status.get("radio_off_verified") is True and
                          status.get("shutdown_checks_passed") is True and
                          info.get("version") == "0.1.18" and info.get("radio") == "off")
                status["exact_readback"] = readback
                status["estop"] = estop
            else:
                status = rawburst_capture.emergency_rawburst_off(ports["C"], baud=460800)
                info = status.get("firmware", {})
                passed = (status.get("radio_off_verified") is True and
                          info.get("version") == "0.1.5" and info.get("cpu_mhz") == 160 and
                          info.get("radio") == "off" and info.get("channel") == 0)
            if not passed:
                raise RuntimeError(f"Board {alias} did not verify its final radio-off profile")
            final[alias] = {"result": "PASS", "status": status,
                            "radio_off_verified": True}
        except BaseException as exc:
            final[alias] = {"result": "FAIL", "radio_off_verified": False,
                            "error": {"type": type(exc).__name__, "message": str(exc)}}
            failures.append(f"final {alias}: {type(exc).__name__}: {exc}")
        result["final_safe_off"] = final
        _write_json(receipt_path, result)
    result["all_restored"] = all(result["restored"].get(alias, {}).get("result") == "PASS"
                                  for alias in ("A", "B"))
    result["all_board_radio_off"] = all(
        result["final_safe_off"].get(alias, {}).get("result") == "PASS" and
        result["final_safe_off"][alias].get("radio_off_verified") is True for alias in "ABC")
    result["failures"] = failures
    result["result"] = "PASS" if result["all_restored"] and result["all_board_radio_off"] else "FAIL"
    result["completed_utc"] = _utc_now()
    _write_json(receipt_path, result)
    return result


def _force_source_off(port: str, identity: str) -> dict[str, Any]:
    return pilot._force_source_off_for_recovery(port, identity)


def _make_analysis_manifest(plan: dict[str, Any], run_receipt: dict[str, Any],
                            output_path: Path) -> dict[str, Any]:
    captures = []
    for record in run_receipt.get("captures", []):
        if record.get("result") != "PASS":
            raise ValueError("cannot make complete analysis manifest from failed bank")
        bank = record["bank"]
        source_eligibility = record.get("source_event_eligibility", {})
        captures.append({
            "capture_id": record["capture_id"],
            "gain_index": record["gain_index"],
            "state": record["state"],
            "payload_file": Path(bank["files"]["payload"]).relative_to(output_path.parent).as_posix(),
            "payload_sha256": bank["payload_sha256"],
            "integrity_pass": all(value == "PASS" for value in bank.get("integrity", {}).values()) and
                              bank.get("radio_off_verified") is True,
            "source_event_eligible": source_eligibility.get("result") == "PASS",
        })
    if len(captures) != prereg.CAPTURE_COUNT:
        raise ValueError("analysis manifest requires all 36 frozen captures")
    return {"schema": MANIFEST_SCHEMA,
            "plan": {"assignments": plan["assignments"]},
            "captures": captures}


def _write_analysis(plan: dict[str, Any], run_receipt: dict[str, Any],
                    output_dir: Path) -> dict[str, Any]:
    from sdr8266.raw32_gain_step_analysis import analyze_manifest

    manifest_path = _repo_path(plan["outputs"]["analysis_manifest"], "analysis manifest")
    analysis_path = _repo_path(plan["outputs"]["analysis"], "analysis report")
    association_path = _repo_path(plan["outputs"]["association"], "association report")
    if manifest_path.exists() or analysis_path.exists() or association_path.exists():
        raise FileExistsError("refusing to overwrite existing gain-step analysis evidence")
    manifest = _make_analysis_manifest(plan, run_receipt, manifest_path)
    _write_json(manifest_path, manifest, exclusive=True)
    report = analyze_manifest(manifest_path)
    _write_json(analysis_path, report, exclusive=True)
    assoc = report.get("source_association_gate_by_gain")
    if assoc is not None:
        _write_json(association_path, {
            "schema": "sdr8266-raw32-gain-step-association/1",
            "analysis_report_sha256": _sha256(analysis_path),
            "threshold_kind": "synthetic-method gate only; not a physical false-alarm calibration",
            "source_association_by_gain": assoc,
        }, exclusive=True)
    return report


def restore_only(plan_path: Path, checkpoint_path: Path,
                 *, port_a: str | None = None, port_b: str | None = None,
                 port_c: str | None = None) -> dict[str, Any]:
    plan_path = _repo_path(plan_path, "recovery preregistration")
    checkpoint_path = _repo_path(checkpoint_path, "installation checkpoint")
    plan = _read_json(plan_path, "recovery preregistration")
    plan_hash = _sha256(plan_path)
    if plan.get("schema") != PLAN_SCHEMA or plan.get("result") != "NOT-RUN":
        raise ValueError("restore-only requires the original immutable NOT-RUN plan")
    _validate_plan_layout(plan)
    checkpoint = _read_json(checkpoint_path, "installation checkpoint")
    identities = plan.get("usb_identity_sha256_by_alias", {})
    if (checkpoint.get("schema") != INSTALL_SCHEMA or
            checkpoint.get("preregistration_sha256") != plan_hash or
            checkpoint.get("usb_identity_sha256_by_alias") != identities or
            checkpoint.get("target_flash_attempted") is not True or
            checkpoint.get("flash_attempted_any") is not True or
            checkpoint_path != _repo_path(plan.get("outputs", {}).get("installation", ""),
                                          "frozen installation checkpoint")):
        raise ValueError("installation checkpoint does not prove a target flash may have begun")
    for alias in ("A", "B"):
        artifact = plan["artifacts"][f"restore_{alias}"]
        for path_key, hash_key in (("image_file", "image_sha256"),
                                   ("receipt_file", "receipt_sha256")):
            source = _repo_path(artifact[path_key], f"Board {alias} frozen {path_key}")
            expected = artifact[hash_key]
            if not source.is_file() or _sha256(source) != expected:
                raise ValueError(f"Board {alias} exact restore artifact changed")
    ports = _resolve_ports(plan, {"A": port_a, "B": port_b, "C": port_c})
    base = _repo_path(plan["outputs"]["restoration_recovery"], "recovery output")
    prior = sorted(base.parent.glob("restoration-recovery*.json"))
    if not prior:
        receipt_path = base
    else:
        receipt_path = base.with_name(f"{base.stem}-{len(prior) + 1:02d}{base.suffix}")
    checkpoint_summary = {
        "file": _relative(checkpoint_path), "sha256": _sha256(checkpoint_path),
        "flash_attempted_aliases": sorted(
            alias for alias, row in checkpoint.get("boards", {}).items()
            if isinstance(row, dict) and row.get("flash_attempted") is True),
    }
    recovery = _restore_all(ports, plan, receipt_path, plan_hash=plan_hash,
                            checkpoint=checkpoint_summary)
    run_path = _repo_path(plan["outputs"]["run"], "run receipt")
    if run_path.is_file():
        run_receipt = _read_json(run_path, "run receipt")
        if run_receipt.get("preregistration_sha256") != plan_hash:
            raise ValueError("run receipt does not bind recovery plan")
        run_receipt["restoration_recovery_receipt"] = _relative(receipt_path)
        run_receipt["restoration_recovery_sha256"] = _sha256(receipt_path)
        run_receipt["restoration_result"] = recovery.get("result")
        run_receipt["all_restored"] = recovery.get("all_restored") is True
        run_receipt["all_restored_radios_off"] = (
            recovery.get("all_board_radio_off") is True)
        _write_json(run_path, run_receipt)
    return recovery


def run(plan_path: Path, *, operator_confirmation: str | None = None,
        port_a: str | None = None, port_b: str | None = None,
        port_c: str | None = None) -> dict[str, Any]:
    plan_path = _repo_path(plan_path, "gain-step preregistration")
    plan, plan_hash = _verify_plan(plan_path, live=True)
    if operator_confirmation != OPERATOR_CONFIRMATION:
        raise PermissionError("gain-step source requires explicit --operator-confirmation "
                              + OPERATOR_CONFIRMATION)
    output_dir = plan_path.parent
    if set(output_dir.iterdir()) != {plan_path}:
        raise FileExistsError("frozen gain-step directory must contain only preregistration before run")
    ports = _resolve_ports(plan, {"A": port_a, "B": port_b, "C": port_c})
    identities = plan["usb_identity_sha256_by_alias"]
    installation_path = _repo_path(plan["outputs"]["installation"], "installation checkpoint")
    run_path = _repo_path(plan["outputs"]["run"], "run receipt")
    restoration_path = _repo_path(plan["outputs"]["restoration"], "restoration receipt")
    installation: dict[str, Any] = {
        "schema": INSTALL_SCHEMA,
        "result": "IN-PROGRESS",
        "created_utc": _utc_now(),
        "preregistration_file": _relative(plan_path),
        "preregistration_sha256": plan_hash,
        "ports": dict(ports),
        "usb_identity_sha256_by_alias": identities,
        "target_flash_attempted": False,
        "flash_attempted_any": False,
        "boards": {},
        "original_application_readback": None,
        "receiver_gain_profile_smoke": None,
    }
    run_receipt: dict[str, Any] = {
        "schema": RUN_SCHEMA,
        "result": "NOT-RUN",
        "created_utc": _utc_now(),
        "preregistration_file": _relative(plan_path),
        "preregistration_sha256": plan_hash,
        "ports": dict(ports),
        "usb_identity_sha256_by_alias": identities,
        "schedule_seed": plan["schedule_seed"],
        "schedule": plan["schedule"],
        "assignments": plan["assignments"],
        "captures": [],
        "command_limits": {
            "max_active_events": ACTIVE_EVENTS,
            "max_commanded_gate_on_ms": prereg.COMMAND_GATE_ON_CAP_MS,
            "duration_per_event_ms": ACTIVE_DURATION_MS,
            "active_events_attempted": 0,
            "commanded_gate_on_ms_attempted": 0,
            "last_active_event_attempted": None,
        },
        "acquisition_integrity_gate": "NOT-RUN",
        "source_event_eligibility_gate": "NOT-RUN",
        "receiver_source_association_gate": "NOT-RUN; see fixed scorer report",
        "endpoint_science_gate": "NOT-RUN; see signed-9 analysis report",
        "restoration_result": "NOT-RUN",
        "all_restored_radios_off": False,
    }
    _write_json(installation_path, installation, exclusive=True)
    _write_json(run_path, run_receipt, exclusive=True)
    flash_attempted = False
    completed_all = False
    run_failure: dict[str, str] | None = None
    restoration: dict[str, Any] | None = None
    try:
        installation["original_application_readback"] = _verify_original_apps(ports, plan)
        _write_json(installation_path, installation)
        if not _install_targets(ports, plan, installation, installation_path):
            raise RuntimeError("target installation/readback failed; stopping before capture")
        flash_attempted = installation.get("flash_attempted_any") is True
        _refresh_ports(ports, identities, require_all=True)
        source_before_smoke = pilot._source_status(ports["B"], identities["B"])
        _verify_gain_target(ports["A"], identities["A"])
        smoke = _smoke_gain_profiles(ports, identities)
        installation["receiver_gain_profile_smoke"] = smoke
        installation["receiver_gain_profile_smoke_result"] = "PASS"
        _write_json(installation_path, installation)

        for spec in plan["schedule"]:
            _refresh_ports(ports, identities, require_all=True)
            payload = output_dir / "captures" / f"{spec['capture_id']}.raw32"
            outcome = _capture_one(spec, plan, ports, payload, run_receipt)
            source_path = payload.with_suffix(".source.json")
            _write_json(source_path, outcome.get("source_state", {}), exclusive=True)
            outcome["source_state_sha256"] = _sha256(source_path)
            if outcome.get("result") == "PASS":
                outcome["source_state_file"] = prereg._relative(source_path)
                outcome["payload_file"] = prereg._relative(payload)
                outcome["payload_sha256"] = outcome["bank"]["payload_sha256"]
                outcome["bank_receipt_file"] = outcome["bank"]["receipt_file"]
                outcome["bank_receipt_sha256"] = _sha256(Path(outcome["bank"]["receipt_file"]))
                outcome["metadata_file"] = outcome["bank"]["files"]["metadata"]
                outcome["metadata_sha256"] = outcome["bank"]["metadata_sha256"]
                outcome["acquisition_integrity"] = "PASS"
            else:
                outcome["source_state_file"] = prereg._relative(source_path)
                outcome["payload_file"] = prereg._relative(payload) if payload.exists() else None
                failed_bank_receipt = payload.with_suffix(".bank.json")
                if failed_bank_receipt.exists():
                    outcome["bank_receipt_file"] = prereg._relative(failed_bank_receipt)
                    outcome["bank_receipt_sha256"] = _sha256(failed_bank_receipt)
                if payload.exists():
                    outcome["payload_sha256"] = _sha256(payload)
                failed_metadata = payload.with_suffix(".metadata.bin")
                if failed_metadata.exists():
                    outcome["metadata_file"] = prereg._relative(failed_metadata)
                    outcome["metadata_sha256"] = _sha256(failed_metadata)
                outcome["acquisition_integrity"] = "FAIL"
            run_receipt["captures"].append(outcome)
            run_receipt["ports"] = dict(ports)
            _write_json(run_path, run_receipt)
            if outcome.get("result") != "PASS":
                run_failure = outcome.get("failure", {"type": "CaptureFailure",
                                                       "message": "bank failed"})
                break
        completed_all = len(run_receipt["captures"]) == prereg.CAPTURE_COUNT and \
                        all(row.get("result") == "PASS" for row in run_receipt["captures"])
        run_receipt["acquisition_integrity_gate"] = (
            "PASS" if completed_all else "FAIL" if run_failure else "INCOMPLETE")
        run_receipt["source_event_eligibility_gate"] = (
            "PASS" if completed_all and all(
                row.get("source_event_eligibility", {}).get("result") == "PASS"
                for row in run_receipt["captures"]) else
            "FAIL" if run_failure else "INCOMPLETE")
        run_receipt["result"] = "CAPTURED_ALL_36" if completed_all else "STOPPED_AFTER_FAILURE"
        run_receipt["failure"] = run_failure
        run_receipt["completed_utc"] = _utc_now()
        _write_json(run_path, run_receipt)
    except BaseException as exc:
        run_failure = {"type": type(exc).__name__, "message": str(exc)}
        run_receipt["result"] = "STOPPED_AFTER_FAILURE"
        run_receipt["failure"] = run_failure
        run_receipt["completed_utc"] = _utc_now()
        _write_json(run_path, run_receipt)
        if isinstance(exc, KeyboardInterrupt):
            run_failure = {"type": "KeyboardInterrupt", "message": "host interrupted; restoration attempted"}
    finally:
        flash_attempted = installation.get("flash_attempted_any") is True
        if flash_attempted:
            recovery_checkpoint = {
                "file": _relative(installation_path),
                "sha256_before_restore": _sha256(installation_path),
                "flash_attempted_aliases": sorted(
                    alias for alias, row in installation.get("boards", {}).items()
                    if isinstance(row, dict) and row.get("flash_attempted") is True),
            }
            try:
                restoration = _restore_all(ports, plan, restoration_path,
                                           plan_hash=plan_hash,
                                           checkpoint=recovery_checkpoint)
            except BaseException as exc:
                restoration = {"schema": RESTORE_SCHEMA, "result": "FAIL",
                               "error": {"type": type(exc).__name__, "message": str(exc)},
                               "all_restored": False, "all_board_radio_off": False}
                _write_json(restoration_path, restoration)
        else:
            restoration = {"schema": RESTORE_SCHEMA, "result": "NOT-REQUIRED",
                           "all_restored": False,
                           "all_board_radio_off": _safe_off_all(ports, plan).get("all_off") is True,
                           "reason": "no target flash was attempted"}
            _write_json(restoration_path, restoration, exclusive=True)
        run_receipt["restoration_result"] = restoration.get("result")
        run_receipt["all_restored"] = restoration.get("all_restored") is True
        run_receipt["all_restored_radios_off"] = restoration.get("all_board_radio_off") is True
        run_receipt["restoration_file"] = prereg._relative(restoration_path)
        if restoration_path.is_file():
            run_receipt["restoration_sha256"] = _sha256(restoration_path)
        if completed_all:
            try:
                report = _write_analysis(plan, run_receipt, output_dir)
                run_receipt["analysis_manifest_file"] = plan["outputs"]["analysis_manifest"]
                run_receipt["analysis_manifest_sha256"] = _sha256(
                    _repo_path(plan["outputs"]["analysis_manifest"], "analysis manifest"))
                run_receipt["analysis_file"] = plan["outputs"]["analysis"]
                run_receipt["analysis_sha256"] = _sha256(
                    _repo_path(plan["outputs"]["analysis"], "analysis report"))
                run_receipt["association_file"] = plan["outputs"]["association"]
                run_receipt["association_sha256"] = _sha256(
                    _repo_path(plan["outputs"]["association"], "association report"))
                run_receipt["analysis_result"] = report.get("analysis_result")
                run_receipt["endpoint_scientific_disposition"] = report.get("scientific_disposition")
                run_receipt["qualifying_gain_indices"] = report.get("qualifying_gain_indices", [])
                run_receipt["receiver_source_association_by_gain"] = report.get(
                    "source_association_gate_by_gain")
                run_receipt["receiver_source_association_gate"] = (
                    "ANALYZED; synthetic-method threshold only; see association artifact")
                run_receipt["endpoint_gain0_baseline"] = report.get("gain0_baseline")
                run_receipt["controlled_source_expansion"] = report.get(
                    "controlled_source_expansion")
                run_receipt["endpoint_science_gate"] = report.get("scientific_disposition")
            except BaseException as exc:
                run_receipt["analysis_error"] = f"{type(exc).__name__}: {exc}"
        run_receipt["updated_utc"] = _utc_now()
        _write_json(run_path, run_receipt)
    if run_receipt.get("result") == "CAPTURED_ALL_36" and \
            restoration and restoration.get("result") == "PASS":
        return run_receipt
    return run_receipt


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--operator-confirmation")
    parser.add_argument("--port-a")
    parser.add_argument("--port-b")
    parser.add_argument("--port-c")
    parser.add_argument("--restore-only", action="store_true")
    parser.add_argument("--installation-checkpoint", type=Path)
    args = parser.parse_args()
    try:
        if args.restore_only:
            if args.installation_checkpoint is None:
                parser.error("--restore-only requires --installation-checkpoint")
            result = restore_only(args.plan, args.installation_checkpoint,
                                  port_a=args.port_a, port_b=args.port_b, port_c=args.port_c)
        else:
            result = run(args.plan, operator_confirmation=args.operator_confirmation,
                         port_a=args.port_a, port_b=args.port_b, port_c=args.port_c)
        print(json.dumps({"result": result.get("result"),
                          "restoration_result": result.get("restoration_result"),
                          "all_restored_radios_off": result.get("all_restored_radios_off"),
                          "analysis_result": result.get("analysis_result")}, sort_keys=True))
        return 0 if (
            result.get("result") == "CAPTURED_ALL_36" and
            result.get("restoration_result") == "PASS" and
            result.get("all_restored") is True and
            result.get("all_restored_radios_off") is True
        ) else 2
    except Exception as exc:
        print(f"gain-step runner failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
