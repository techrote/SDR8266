#!/usr/bin/env python3
"""Run the frozen four-cell ESP8266 TX/RX offset-placement screen."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import zlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst_capture import (  # noqa: E402
    _parse_info, _rawburst_serial_profile, _read_line, _request_rawburst_info,
    _validate_rawburst_info, capture_port, identify_rawburst_port,
)
from sdr8266.rawburst_gates import (  # noqa: E402
    MIN_SOURCE_GATE_MARGIN_AT_CAP20_WRITE_US,
)
from sdr8266.rawburst_placement import (  # noqa: E402
    CELLS, SAMPLE_RATE_REPLAY_ASSUMPTION_HZ, SAMPLES, INTERPRETATION_BOUNDARY,
    QUESTION, build_schedule, limitations_spec, method_spec,
    registered_gates_spec, stop_criteria_spec, validate_schedule,
)
from preregister_rawburst_offset_placement import (  # noqa: E402
    BUILD_ARTIFACTS, IMPLEMENTATION_FILES, RESTORE_ARTIFACTS,
)
from sdr8266.serialbench import _connect, validate_candidate  # noqa: E402
from sdr8266.txcontrol import (  # noqa: E402
    _public_info as _public_tx_info, _read_line as _read_tx_line,
    _read_tx_info, _safe_shutdown, _shutdown_fields_passed,
    operate_tx_fixture,
)

RUN_SCHEMA = "sdr8266-rawburst-offset-placement-run/1"
RECEIVER_PROFILE = {
    "firmware": "sdr8266-rawburst", "version": "0.1.6", "chip": "ESP8266EX",
    "cpu_mhz": 80, "flash_bytes": 4_194_304, "radio": "off", "channel": 0,
    "rx_pll_offset_units": 0, "map_safe": True, "encoding": "CAP20-LSB20-S10",
    "serial_baud": 115200, "serial_format": "8N1",
}
SOURCE_PROFILE = {
    "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.20",
    "chip": "ESP8266EX", "cpu_mhz": 80, "flash_bytes": 4_194_304,
    "radio": "off", "channel": 0, "center_mhz": 0,
    "tx_pll_offset_supported": True, "tx_pll_offset_max_units": 12,
    "tx_pll_offset_units": 0,
}
RESTORE_EXPECTED_VERSION = {"receiver": "0.1.3", "source": "0.1.18"}


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _git_commit() -> str:
    return subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()


def _hash_file(path: Path) -> str:
    return _sha256(path.read_bytes())


def _write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(value, indent=2, sort_keys=True) + "\n")


def _write_json_atomic(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n",
                         encoding="utf-8", newline="\n")
    os.replace(temporary, path)


def _repo_path(value: str | Path) -> Path:
    path = Path(value)
    if not path.is_absolute():
        path = ROOT / path
    resolved = path.resolve()
    if not resolved.is_relative_to(ROOT):
        raise ValueError(f"path must stay inside the repository: {value}")
    return resolved


def _require_clean_checkout() -> None:
    status = subprocess.check_output(
        ["git", "status", "--porcelain"], cwd=ROOT, text=True).strip()
    if status:
        raise RuntimeError("commit the frozen plan and keep the checkout clean before running")


def _validate_fixed_plan_definition(plan: dict[str, Any]) -> None:
    schedule = plan.get("schedule")
    validate_schedule(schedule)
    seed = plan.get("schedule_seed")
    if schedule != build_schedule(seed):
        raise ValueError("preregistration schedule differs from its recorded randomization seed")
    fixed_plan_fields = {
        "question": QUESTION,
        "interpretation_boundary": INTERPRETATION_BOUNDARY,
        "method": method_spec(),
        "registered_gates": registered_gates_spec(),
        "stop_criteria": stop_criteria_spec(),
        "limitations": limitations_spec(),
    }
    for field, expected in fixed_plan_fields.items():
        if plan.get(field) != expected:
            raise ValueError(f"preregistration {field} differs from the fixed experiment definition")
    implementation_hashes = plan.get("implementation_files_sha256")
    if (not isinstance(implementation_hashes, dict) or
            set(implementation_hashes) != set(IMPLEMENTATION_FILES)):
        raise ValueError("preregistration must hash the complete fixed implementation file set")


def _verify_plan_inputs(plan: dict[str, Any], plan_path: Path, *,
                        require_clean: bool = True) -> str:
    if plan.get("schema") != "sdr8266-rawburst-offset-placement-preregistration/1":
        raise ValueError("unrecognized preregistration schema")
    if plan.get("result") != "NOT-RUN":
        raise ValueError("preregistration is not marked NOT-RUN")
    _validate_fixed_plan_definition(plan)
    for role, artifact in BUILD_ARTIFACTS.items():
        registered = plan.get("firmware_artifacts", {}).get(role) or {}
        for key in ("image", "build_receipt", "map_receipt", "version", "sha256"):
            if registered.get(key) != artifact.get(key):
                raise ValueError(f"preregistration {role} build artifact identity changed at {key}")
    restore_plan = plan.get("restoration", {}).get("artifacts", {})
    if set(restore_plan) != set(RESTORE_ARTIFACTS):
        raise ValueError("preregistration restoration roles differ from the fixed Board A/B set")
    fixed_restoration_instructions = {
        "tool": "esptool.py v4.14.0 write_flash --verify --flash_size keep 0x0; read back exactly the image byte length and compare SHA-256; query firmware INFO/STATUS radio-off afterward",
        "board_a": "Restore privately verified pre-run rawburst 0.1.3 / 80 MHz; verify image readback, INFO identity, center and radio-off.",
        "board_b": "Restore TX 0.1.18 / 80 MHz; verify image readback, STATUS identity, shutdown checks and radio-off.",
        "board_c": "Do not flash or reset Board C for this experiment.",
    }
    restoration = plan.get("restoration", {})
    for field, expected in fixed_restoration_instructions.items():
        if restoration.get(field) != expected:
            raise ValueError(f"preregistration restoration instruction changed at {field}")
    for role, artifact in RESTORE_ARTIFACTS.items():
        registered = restore_plan.get(role) or {}
        for key in ("image", "version", "sha256"):
            if registered.get(key) != artifact.get(key):
                raise ValueError(f"preregistration {role} restoration artifact changed at {key}")
    for role, required in (("receiver", RECEIVER_PROFILE), ("source", SOURCE_PROFILE)):
        registered = plan.get("firmware_artifacts", {}).get(role) or {}
        if registered.get("version") != required["version"]:
            raise ValueError(f"preregistration {role} firmware version is unexpected")
        image_sha = _hash_file(_repo_path(registered["image"]))
        if image_sha != registered.get("image_sha256") or image_sha != registered.get("sha256"):
            raise ValueError(f"preregistered {role} image hash changed")
        if _hash_file(_repo_path(registered["build_receipt"])) != registered.get("build_receipt_sha256"):
            raise ValueError(f"preregistered {role} build receipt changed")
        if registered.get("map_receipt") and _hash_file(
                _repo_path(registered["map_receipt"])) != registered.get("map_receipt_sha256"):
            raise ValueError(f"preregistered {role} map receipt changed")
    for relative, digest in plan.get("implementation_files_sha256", {}).items():
        if _hash_file(_repo_path(relative)) != digest:
            raise ValueError(f"preregistered implementation file changed: {relative}")
    for role, artifact in plan.get("restoration", {}).get("artifacts", {}).items():
        if _hash_file(_repo_path(artifact["image"])) != artifact.get("image_sha256"):
            raise ValueError(f"restoration image hash changed for {role}")
    for role, receipt in plan.get("preflight_status_files", {}).items():
        status_path = _repo_path(receipt["path"])
        if _hash_file(status_path) != receipt.get("sha256"):
            raise ValueError(f"frozen preflight status hash changed for {role}")
    preflight = plan.get("preflight_status_files", {})
    if set(preflight) not in ({"receiver", "source"}, {"receiver", "source", "board_c"}):
        raise ValueError("preregistration must contain receiver and source status, plus optional Board C only")
    receiver_receipt = json.loads(_repo_path(preflight["receiver"]["path"]).read_text(encoding="utf-8"))
    source_receipt = json.loads(_repo_path(preflight["source"]["path"]).read_text(encoding="utf-8"))
    receiver_info = receiver_receipt.get("firmware") or {}
    receiver_status_ok = (
        receiver_receipt.get("result") == "PASS" and
        receiver_receipt.get("device_alias") == "Board A" and
        receiver_receipt.get("capture_started") is False and
        receiver_receipt.get("rf_stimulus_used") is False and
        all(receiver_info.get(key) == value for key, value in RECEIVER_PROFILE.items())
    )
    if not receiver_status_ok:
        raise ValueError("frozen Board A status does not match the experimental receiver profile")
    _require_source(source_receipt)
    if (source_receipt.get("device_alias") != "Board B" or
            source_receipt.get("rf_stimulus_used") is not False):
        raise ValueError("frozen Board B status is not a status-only source receipt")
    profiles = plan.get("profiles") or {}
    if (profiles.get("receiver") != {
            "device_alias": "Board A", "port": receiver_receipt.get("port"),
            "required_firmware": "rawburst 0.1.6 / 80 MHz / 115200 baud"} or
            profiles.get("source") != {
                "device_alias": "Board B", "port": source_receipt.get("port"),
                "required_firmware": "TX 0.1.20 / 80 MHz / 115200 baud"}):
        raise ValueError("preregistration role profiles do not match their frozen device receipts")
    if "board_c" in preflight:
        board_c = json.loads(_repo_path(preflight["board_c"]["path"]).read_text(encoding="utf-8"))
        board_c_info = board_c.get("firmware") or {}
        if (board_c.get("device_alias") != "Board C" or
                board_c.get("capture_started") is not False or
                board_c.get("rf_stimulus_used") is not False or
                board_c_info.get("firmware") != "sdr8266-rawburst" or
                board_c_info.get("version") != "0.1.5" or
                board_c_info.get("chip") != "ESP8266EX" or
                board_c_info.get("cpu_mhz") != 160 or
                board_c_info.get("serial_baud") != 460800 or
                board_c_info.get("radio") != "off" or
                board_c_info.get("rx_pll_offset_units") != 0):
            raise ValueError("optional Board C status does not match its known 0.1.5 / 160 MHz / 460800 profile")
        if profiles.get("optional_board_c_status_only") != preflight["board_c"]:
            raise ValueError("optional Board C profile reference differs from its frozen status receipt")
    elif profiles.get("optional_board_c_status_only") is not None:
        raise ValueError("preregistration has an unreceipted optional Board C profile")
    source_commit = plan.get("source_commit")
    if not isinstance(source_commit, str) or not source_commit:
        raise ValueError("preregistration has no source commit")
    subprocess.run(["git", "merge-base", "--is-ancestor", source_commit, "HEAD"],
                   cwd=ROOT, check=True, capture_output=True)
    if require_clean:
        _require_clean_checkout()
    if plan_path.is_relative_to(ROOT) is False:
        raise ValueError("preregistration must be in this repository")
    if plan.get("evidence_output_dir") != plan_path.parent.relative_to(ROOT).as_posix():
        raise ValueError("preregistration evidence directory does not match the plan file location")
    return _sha256(plan_path.read_bytes())


def _require_receiver(info: dict[str, Any]) -> None:
    for key, value in RECEIVER_PROFILE.items():
        if info.get(key) != value:
            raise RuntimeError(f"Board A receiver profile mismatch at {key}: {info.get(key)!r}")
    if (info.get("phy_xtal_selector_known") is True and
            info.get("phy_xtal_selector") not in {0, 1, 2}):
        raise RuntimeError("Board A reported an invalid PHY selector")


def _require_source(status: dict[str, Any]) -> dict[str, Any]:
    if (status.get("result") != "PASS" or status.get("radio_off_verified") is not True or
            status.get("shutdown_checks_passed") is not True):
        raise RuntimeError("Board B did not pass its TX radio-off status check")
    info = status.get("firmware") or {}
    for key, value in SOURCE_PROFILE.items():
        if info.get(key) != value:
            raise RuntimeError(f"Board B source profile mismatch at {key}: {info.get(key)!r}")
    capabilities = set(str(info.get("capabilities", "")).split(","))
    if "rawburst-window" not in capabilities:
        raise RuntimeError("Board B does not advertise the fixed rawburst-window mode")
    if (info.get("phy_xtal_selector_known") is True and
            info.get("phy_xtal_selector") not in {0, 1, 2}):
        raise RuntimeError("Board B reported an invalid PHY selector")
    return info


def _source_status(port: str, action: str = "status") -> dict[str, Any]:
    if action != "status":
        raise ValueError("source status helper only accepts read-only status")
    status = operate_tx_fixture(port, "Board B", action)
    _require_source(status)
    status["created_utc"] = datetime.now(timezone.utc).isoformat()
    status["port"] = port
    return status


def _source_estop(port: str) -> dict[str, Any]:
    """Identify the expected TX firmware on the open handle before sending ESTOP."""
    validate_candidate(port)
    with _connect(port, 115200, timeout=0.25) as ser:
        initial = _read_tx_info(ser)
        identity = (initial.get("firmware"), initial.get("version"),
                    initial.get("chip"), initial.get("cpu_mhz"),
                    initial.get("flash_bytes"))
        expected_identity = ("sdr8266-tx-fixed-2412", "0.1.20",
                             "ESP8266EX", 80, 4_194_304)
        if identity != expected_identity:
            raise RuntimeError("refusing TX ESTOP: current port no longer identifies as Board B 0.1.20")
        capabilities = set(str(initial.get("capabilities", "")).split(","))
        if "rawburst-window" not in capabilities:
            raise RuntimeError("refusing TX ESTOP: Board B rawburst-window capability changed")
        ser.reset_input_buffer()
        ser.write(b"TX ESTOP\n")
        ack = _read_tx_line(ser, 2.0, "TX_STOPPED ")
        final = _read_tx_info(ser)
    if not ack.startswith("TX_STOPPED ") or not _shutdown_fields_passed(ack) or not _safe_shutdown(final):
        raise RuntimeError("Board B TX ESTOP did not verify all shutdown gates")
    stop_fields = dict(token.split("=", 1) for token in ack.split() if "=" in token)
    previous_offset_text = stop_fields.get("previous_pll_offset_units")
    if previous_offset_text is None or not re.fullmatch(r"-?(?:0|[1-9][0-9]*)", previous_offset_text):
        raise RuntimeError("Board B TX ESTOP omitted valid previous-offset telemetry")
    previous_offset = int(previous_offset_text)
    if abs(previous_offset) > 12:
        raise RuntimeError("Board B TX ESTOP reported an out-of-range previous offset")
    offset_restored = (
        final.get("tx_pll_offset_units") == 0 and
        (previous_offset == 0 or
         (stop_fields.get("pll_offset_center_restore_issued") == "1" and
          final.get("tx_pll_offset_center_restore_issued") is True))
    )
    if not offset_restored:
        raise RuntimeError("Board B TX ESTOP failed to restore its requested offset")
    status = {
        "result": "PASS", "claim_class": "PHYSICAL", "device_alias": "Board B",
        "action": "estop", "port": port, "firmware": _public_tx_info(final),
        "response": ack, "radio_off_verified": True,
        "shutdown_checks_passed": True,
        "pll_offset_center_restore_verified": offset_restored,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "Identity-checked TX ESTOP and firmware shutdown readback.",
    }
    _require_source(status)
    return status


def _receiver_off(port: str) -> dict[str, Any]:
    """Issue receiver OFF and verify radio-off, centered state on the expected target."""
    validate_candidate(port)
    with _connect(port, 115200, timeout=0.25) as ser:
        before = _request_rawburst_info(ser)
        if before.get("firmware") != "sdr8266-rawburst" or before.get("version") != "0.1.6":
            raise RuntimeError("refusing receiver OFF: Board A firmware identity changed")
        ser.reset_input_buffer()
        ser.write(b"OFF\n")
        ser.flush()
        ack = _read_line(ser, time.monotonic() + 2.0, b"OFF ").decode("ascii")
        if ack != "OFF ok":
            raise RuntimeError(f"Board A OFF command did not pass: {ack!r}")
        after = _request_rawburst_info(ser)
        _validate_rawburst_info(after, selected_baud=115200)
        _require_receiver(after)
    return {
        "result": "PASS", "claim_class": "PHYSICAL", "device_alias": "Board A",
        "port": port, "action": "OFF", "off_ack": ack,
        "firmware": after, "radio_off_verified": True,
        "receiver_centered": after.get("rx_pll_offset_units") == 0,
        "created_utc": datetime.now(timezone.utc).isoformat(),
    }


def _validate_capture_receipt(receipt: dict[str, Any], schedule_row: dict[str, Any]) -> None:
    if receipt.get("result") != "PASS":
        raise RuntimeError("capture receipt does not report PASS")
    device = receipt.get("device") or {}
    expected_device = {
        "firmware": "sdr8266-rawburst", "version": "0.1.6", "chip": "ESP8266EX",
        "cpu_mhz": 80, "flash_bytes": 4_194_304, "capture_map_safe": True,
    }
    for key, value in expected_device.items():
        if device.get(key) != value:
            raise RuntimeError(f"capture device identity mismatch at {key}")
    source_offset = int(schedule_row["source_pll_offset_units_requested"])
    receiver_offset = int(schedule_row["receiver_pll_offset_units_requested"])
    if (receipt.get("sample_count") != SAMPLES or receipt.get("channel") != 1 or
            receipt.get("source_pll_offset_units_requested") != source_offset or
            receipt.get("receiver_pll_offset_units_requested") != receiver_offset):
        raise RuntimeError("capture settings do not match the frozen schedule")
    if (receipt.get("receiver_phy_xtal_selector_sampled") not in {0, 1, 2} or
            receipt.get("receiver_requested_offset_helper_called") is not (receiver_offset != 0)):
        raise RuntimeError("receiver selector/helper telemetry is invalid")
    gates = receipt.get("capture_integrity_gates") or {}
    required_gates = (
        "firmware_success_path", "crc32_match", "exact_sample_count",
        "outside_buffer_zero", "guard_zero", "target_unwritten_and_overrun_error_gates_passed",
        "radio_off",
    )
    if not all(gates.get(name) is True for name in required_gates):
        raise RuntimeError("capture receipt failed a target integrity gate")
    checks = receipt.get("capture_end_checks") or {}
    if (checks.get("changed") != SAMPLES or checks.get("outside") != 0 or
            checks.get("guard") != 0 or checks.get("radio_off") != 1):
        raise RuntimeError("capture end checks did not verify count, guard and radio-off")
    if receipt.get("payload_bytes") != (SAMPLES * 20 + 7) // 8:
        raise RuntimeError("CAP20 payload length is not exact")

    active = schedule_row["condition"] == "active"
    source_control = receipt.get("source_control")
    if not active:
        if (receipt.get("source_off_control") is not True or source_control is not None or
                receipt.get("source_rf_stimulus_commanded_by_capture_host") is not False or
                receipt.get("source_pll_offset_units_requested") != 0):
            raise RuntimeError("source-off control receipt contains source activity")
        return
    if (receipt.get("source_off_control") is not False or
            receipt.get("source_rf_stimulus_commanded_by_capture_host") is not True or
            not isinstance(source_control, dict)):
        raise RuntimeError("active capture is missing controlled source evidence")
    start = source_control.get("start") or {}
    finish = source_control.get("finish") or {}
    gate = source_control.get("capture_gate_check") or {}
    timing = source_control.get("capture_timing") or {}
    expected_source_helper = source_offset != 0
    if (start.get("source_pll_offset_units_requested") != source_offset or
            start.get("phy_xtal_selector_sampled") not in {0, 1, 2} or
            start.get("requested_offset_helper_called") is not expected_source_helper):
        raise RuntimeError("source selector/helper telemetry does not match the requested offset")
    if (finish.get("shutdown_checks_passed") is not True or
            finish.get("pll_offset_center_restore_verified") is not True):
        raise RuntimeError("bounded source stop or center restore did not verify")
    if (gate.get("tx_active_readback") is not True or
            gate.get("tone_gate_register_readback") is not True or
            not isinstance(gate.get("remaining_us_lower_bound_at_host_reply"), (int, float))):
        raise RuntimeError("source capture gate did not pass its active readback")
    delay_ms = timing.get("gate_readback_reply_to_cap20_write_ms")
    remaining_us = float(gate["remaining_us_lower_bound_at_host_reply"])
    if (not isinstance(delay_ms, (int, float)) or
            remaining_us - float(delay_ms) * 1000 <
            MIN_SOURCE_GATE_MARGIN_AT_CAP20_WRITE_US):
        raise RuntimeError("source active-window margin at CAP20 request was below 2.5 ms")


def _esptool(port: str, *arguments: str) -> None:
    result = subprocess.run(
        [sys.executable, "-m", "esptool", "--chip", "esp8266", "--port", port,
         "--baud", "115200", *arguments], cwd=ROOT, capture_output=True,
        text=True, timeout=120,
    )
    if result.returncode != 0:
        operation = arguments[0] if arguments else "command"
        raise RuntimeError(f"esptool {operation} failed with exit code {result.returncode}")


def _restore_image(role: str, port: str, plan: dict[str, Any]) -> dict[str, Any]:
    artifact = plan["restoration"]["artifacts"][role]
    image_path = _repo_path(artifact["image"])
    image_sha = _hash_file(image_path)
    if image_sha != artifact["image_sha256"]:
        raise RuntimeError(f"restoration image hash mismatch for {role}")
    if role == "receiver":
        current = identify_rawburst_port(port, 115200)
        try:
            _require_receiver(current)
        except RuntimeError as exc:
            raise RuntimeError(
                "refusing receiver restoration after firmware/profile changed"
            ) from exc
    else:
        current = _source_status(port, "status")["firmware"]
        if current.get("version") != "0.1.20":
            raise RuntimeError("refusing source restoration after firmware identity changed")
    validate_candidate(port)
    _esptool(port, "write_flash", "--verify", "--flash_size", "keep",
             "0x0", str(image_path))
    with tempfile.TemporaryDirectory(prefix="sdr8266-restore-readback-") as temporary_dir:
        readback_path = Path(temporary_dir) / "image-readback.bin"
        _esptool(port, "read_flash", "0x0", f"0x{image_path.stat().st_size:X}",
                 str(readback_path))
        readback_sha = _hash_file(readback_path)
    if readback_sha != image_sha:
        raise RuntimeError(f"restored {role} flash readback does not match its image")
    if role == "receiver":
        restored_info = identify_rawburst_port(port, 115200)
        radio_off = restored_info.get("radio") == "off"
        centered = restored_info.get("rx_pll_offset_units") == 0
        valid = (restored_info.get("firmware") == "sdr8266-rawburst" and
                 restored_info.get("version") == RESTORE_EXPECTED_VERSION[role] and
                 restored_info.get("chip") == "ESP8266EX" and radio_off and centered)
        safe_status: dict[str, Any] = {
            "firmware": restored_info, "radio_off_verified": radio_off,
            "centered": centered,
        }
    else:
        restored_status = _source_status(port, "status")
        restored_info = restored_status["firmware"]
        valid = restored_info.get("firmware") == "sdr8266-tx-fixed-2412" and \
            restored_info.get("version") == RESTORE_EXPECTED_VERSION[role] and \
            restored_status.get("radio_off_verified") is True and \
            restored_status.get("shutdown_checks_passed") is True
        safe_status = restored_status
    if not valid:
        raise RuntimeError(f"restored {role} image did not pass identity and radio-off checks")
    return {
        "result": "PASS", "role": role, "port": port,
        "image": artifact["image"], "image_sha256": image_sha,
        "readback_bytes": image_path.stat().st_size,
        "readback_sha256": readback_sha,
        "flash_parameters": {
            "chip": "esp8266", "offset": "0x0", "flash_size": "keep",
            "mode": "preserved from image header", "write_verify": "esptool and readback sha256",
        },
        "firmware_status": safe_status,
        "radio_off_verified": True,
        "created_utc": datetime.now(timezone.utc).isoformat(),
    }


def _status_receipt(output_dir: Path, name: str, status: dict[str, Any]) -> dict[str, str]:
    relative_path = (output_dir / name).relative_to(ROOT).as_posix()
    _write_json(ROOT / relative_path, status)
    return {"path": relative_path, "sha256": _hash_file(ROOT / relative_path)}


def run_experiment(preregistration_path: Path, receiver_port: str,
                   source_port: str, output_dir: Path,
                   board_c_port: str | None = None,
                   board_c_baud: int = 460800) -> dict[str, Any]:
    preregistration_path = _repo_path(preregistration_path)
    plan = json.loads(preregistration_path.read_text(encoding="utf-8"))
    plan_sha = _verify_plan_inputs(plan, preregistration_path)
    output_dir = _repo_path(output_dir)
    if output_dir.exists():
        raise FileExistsError(f"run output already exists: {output_dir}")
    if receiver_port.casefold() == source_port.casefold():
        raise ValueError("receiver and source must be distinct CH340 ports")
    recorded_c = "board_c" in plan.get("preflight_status_files", {})
    if recorded_c != (board_c_port is not None):
        raise ValueError("Board C port must be provided exactly when preregistered for status-only checks")
    if board_c_port and board_c_port.casefold() in {
            receiver_port.casefold(), source_port.casefold()}:
        raise ValueError("Board C port must differ from experimental Boards A and B")

    # Fresh positive identity and radio-off status immediately before any capture.
    receiver_info = identify_rawburst_port(receiver_port, 115200)
    _require_receiver(receiver_info)
    source_preflight = _source_status(source_port, "status")
    _require_source(source_preflight)
    board_c_preflight = None
    if board_c_port:
        board_c_status = identify_rawburst_port(board_c_port, board_c_baud)
        if board_c_status.get("chip") != "ESP8266EX" or board_c_status.get("radio") != "off":
            raise RuntimeError("Board C status-only check did not identify an ESP8266 radio-off receiver")
        board_c_preflight = {
            "result": "PASS", "device_alias": "Board C", "port": board_c_port,
            "host_baud": board_c_baud, "firmware": board_c_status,
            "capture_started": False, "rf_stimulus_used": False,
        }

    schedule = plan["schedule"]
    output_dir.mkdir(parents=True, exist_ok=False)
    output_rel = output_dir.relative_to(ROOT).as_posix()
    run_order: dict[str, Any] = {
        "schema": RUN_SCHEMA,
        "experiment_id": plan["experiment_id"],
        "claim_class": "PHYSICAL-FINITE-RAWBURST-RUN",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "result": "RUNNING",
        "preregistration_file": preregistration_path.relative_to(ROOT).as_posix(),
        "preregistration_sha256": plan_sha,
        "source_commit": plan["source_commit"],
        "preregistration_commit": _git_commit(),
        "firmware_artifacts": plan["firmware_artifacts"],
        "receiver_port_current_locator": receiver_port,
        "source_port_current_locator": source_port,
        "preflight": {},
        "captures": [],
        "postflight": {},
        "limitations": [
            "Host event timing is not a shared RF sample clock.",
            "No absolute RF frequency, sample-rate, power, spectrum or compliance measurement is made.",
        ],
    }
    run_order["preflight"]["receiver"] = _status_receipt(
        output_dir, "preflight-receiver-status.json", {
            "result": "PASS", "device_alias": "Board A", "port": receiver_port,
            "firmware": receiver_info, "radio_off_verified": True,
        })
    run_order["preflight"]["source"] = _status_receipt(
        output_dir, "preflight-source-status.json", source_preflight)
    if board_c_preflight:
        run_order["preflight"]["board_c_status_only"] = _status_receipt(
            output_dir, "preflight-board-c-status.json", board_c_preflight)
    _write_json_atomic(output_dir / "run-order.json", run_order)

    failure: str | None = None
    capture_error_recovery: dict[str, Any] | None = None
    original_cwd = Path.cwd()
    os.chdir(ROOT)
    try:
        for row in schedule:
            sequence = int(row["sequence_index"])
            source_before = _source_status(source_port, "status")
            _require_source(source_before)
            source_before_ref = _status_receipt(
                output_dir, f"source-status-{sequence:03d}-pre.json", source_before)
            safe_cell = str(row["cell_id"]).replace("_", "-")
            condition = str(row["condition"])
            stem = f"capture-{sequence:03d}-b{int(row['block']):02d}-{safe_cell}-{condition}"
            payload_rel = (output_dir / f"{stem}.cap20").relative_to(ROOT)
            active = condition == "active"
            receipt = capture_port(
                receiver_port, payload_rel,
                channel=1, sample_count=SAMPLES,
                sample_rate_hz=SAMPLE_RATE_REPLAY_ASSUMPTION_HZ,
                source_label=(
                    "Board B bounded custom channel-1 rawburst-window tone; "
                    "operator-started firmware path, nominal power setting not calibrated"
                    if active else "preregistered Board B TX-off control"),
                baud=115200,
                source_port=source_port if active else None,
                source_pll_offset_units=int(row["source_pll_offset_units_requested"]),
                receiver_pll_offset_units=int(row["receiver_pll_offset_units_requested"]),
                source_off_control=not active,
            )
            _validate_capture_receipt(receipt, row)
            receipt_path = Path(str(payload_rel) + ".capture.json")
            receipt_relative = receipt_path.as_posix()
            sidecar = json.loads((ROOT / receipt_path).read_text(encoding="utf-8"))
            returned_receipt = dict(receipt)
            returned_receipt.pop("receipt_file", None)
            if sidecar != returned_receipt:
                raise RuntimeError("capture receipt changed between write and run validation")
            payload_path = ROOT / payload_rel
            payload_sha = _hash_file(payload_path)
            if payload_sha != receipt.get("payload_sha256"):
                raise RuntimeError("CAP20 payload hash differs from its capture receipt")
            source_after = _source_status(source_port, "status")
            _require_source(source_after)
            source_after_ref = _status_receipt(
                output_dir, f"source-status-{sequence:03d}-post.json", source_after)
            entry = {
                "sequence_index": sequence,
                "block": int(row["block"]),
                "pair_id": row["pair_id"],
                "cell_id": row["cell_id"],
                "condition": condition,
                "active": active,
                "source_pll_offset_units_requested": int(row["source_pll_offset_units_requested"]),
                "receiver_pll_offset_units_requested": int(row["receiver_pll_offset_units_requested"]),
                "relative_tx_to_rx_pll_offset_units_requested": int(
                    row["relative_tx_to_rx_pll_offset_units_requested"]),
                "payload_file": payload_rel.as_posix(),
                "payload_sha256": payload_sha,
                "capture_receipt_file": receipt_relative,
                "capture_receipt_sha256": _hash_file(ROOT / receipt_path),
                "source_status_before": source_before_ref,
                "source_status_after": source_after_ref,
                "capture_integrity": "PASS",
                "source_association": "ACTIVE" if active else "SOURCE-OFF-CONTROL",
            }
            run_order["captures"].append(entry)
            _write_json_atomic(output_dir / "run-order.json", run_order)
    except (Exception, KeyboardInterrupt) as exc:
        failure = f"{type(exc).__name__}: {exc}"
        recovery = getattr(exc, "capture_recovery", None)
        if isinstance(recovery, dict):
            capture_error_recovery = recovery
    finally:
        os.chdir(original_cwd)

    # End every physical attempt with explicit source ESTOP and receiver OFF.
    receiver_final: dict[str, Any] | None = None
    source_final: dict[str, Any] | None = None
    receiver_off_error: str | None = None
    source_stop_error: str | None = None
    try:
        receiver_final = _receiver_off(receiver_port)
    except (Exception, KeyboardInterrupt) as exc:
        receiver_off_error = f"{type(exc).__name__}: {exc}"
    try:
        source_final = _source_estop(source_port)
    except (Exception, KeyboardInterrupt) as exc:
        source_stop_error = f"{type(exc).__name__}: {exc}"

    restoration: dict[str, Any] = {}
    final_off_verified = bool(
        receiver_final and receiver_final.get("radio_off_verified") is True and
        receiver_final.get("receiver_centered") is True and
        source_final and source_final.get("radio_off_verified") is True and
        source_final.get("shutdown_checks_passed") is True
    )
    if final_off_verified:
        for role, port in (("receiver", receiver_port), ("source", source_port)):
            try:
                restoration[role] = _restore_image(role, port, plan)
            except (Exception, KeyboardInterrupt) as exc:
                restoration[role] = {
                    "result": "FAIL",
                    "role": role,
                    "port": port,
                    "error": f"{type(exc).__name__}: {exc}",
                }
    else:
        restoration["result"] = "NOT-RUN-SAFE-OFF-FAILED"

    board_c_final = None
    board_c_error = None
    if board_c_port:
        try:
            board_c_info = identify_rawburst_port(board_c_port, board_c_baud)
            board_c_final = {
                "result": "PASS", "device_alias": "Board C", "port": board_c_port,
                "host_baud": board_c_baud, "firmware": board_c_info,
                "radio_off_verified": board_c_info.get("radio") == "off",
                "capture_started": False, "rf_stimulus_used": False,
            }
            if not board_c_final["radio_off_verified"]:
                raise RuntimeError("Board C status-only postflight did not report radio off")
        except (Exception, KeyboardInterrupt) as exc:
            board_c_error = f"{type(exc).__name__}: {exc}"

    run_order["postflight"] = {
        "receiver_experimental_profile_off": receiver_final,
        "source_experimental_profile_estop": source_final,
        "receiver_off_error": receiver_off_error,
        "source_stop_error": source_stop_error,
        "capture_error_recovery": capture_error_recovery,
        "restoration": restoration,
        "board_c_status_only": board_c_final,
        "board_c_error": board_c_error,
    }
    restoration_pass = (
        restoration.get("receiver", {}).get("result") == "PASS" and
        restoration.get("source", {}).get("result") == "PASS"
    )
    if (failure is None and final_off_verified and restoration_pass and
            (board_c_port is None or board_c_final is not None)):
        run_order["result"] = "PASS"
    else:
        run_order["result"] = "FAIL"
    run_order["failure"] = failure
    run_order["completed_utc"] = datetime.now(timezone.utc).isoformat()
    run_order_path = output_dir / "run-order.json"
    _write_json_atomic(run_order_path, run_order)
    summary = {
        "schema": "sdr8266-rawburst-offset-placement-run-summary/1",
        "result": run_order["result"],
        "capture_count": len(run_order["captures"]),
        "active_capture_count": sum(item["active"] for item in run_order["captures"]),
        "source_off_control_count": sum(not item["active"] for item in run_order["captures"]),
        "final_safe_off": "PASS" if final_off_verified else "FAIL",
        "firmware_restoration": "PASS" if restoration_pass else "FAIL",
        "run_order_file": run_order_path.relative_to(ROOT).as_posix(),
        "run_order_sha256": _hash_file(run_order_path),
        "failure": failure,
    }
    _write_json(output_dir / "run-summary.json", summary)
    if run_order["result"] != "PASS":
        restoration_errors = [
            record.get("error") for record in restoration.values()
            if isinstance(record, dict) and record.get("result") != "PASS"
        ]
        raise RuntimeError(
            f"physical run failed; preserved partial evidence at {output_rel}: "
            f"{failure or receiver_off_error or source_stop_error or restoration_errors}"
        )
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receiver-port", required=True,
                        help="freshly identified current CH340 port for Board A")
    parser.add_argument("--source-port", required=True,
                        help="freshly identified current CH340 port for Board B")
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path,
                        help="new run directory; defaults to <preregistration dir>/run-001")
    parser.add_argument("--board-c-port",
                        help="current CH340 Board C port, only if registered status-only")
    parser.add_argument("--board-c-baud", type=int, choices=(115200, 460800), default=460800)
    args = parser.parse_args()
    preregistration_path = _repo_path(args.preregistration)
    output_dir = (_repo_path(args.output_dir) if args.output_dir else
                  preregistration_path.parent / "run-001")
    try:
        result = run_experiment(
            preregistration_path, args.receiver_port, args.source_port, output_dir,
            args.board_c_port, args.board_c_baud,
        )
    except (OSError, RuntimeError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
