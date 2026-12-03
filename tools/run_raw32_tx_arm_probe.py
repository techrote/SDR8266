#!/usr/bin/env python3
"""Run or restore one byte-instrumented, no-START Board B ARM probe."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(1, str(ROOT / "tools"))

from sdr8266 import raw32_tx_arm_probe as method  # noqa: E402
from sdr8266 import rawburst_capture as rawburst  # noqa: E402
from sdr8266 import raw32_pulse_envelope as txprobe  # noqa: E402
from sdr8266 import serialbench  # noqa: E402
from sdr8266 import txcontrol  # noqa: E402
from sdr8266.build_provenance import sha256_text_lf  # noqa: E402
from sdr8266.serial_byte_capture import (  # noqa: E402
    BufferedSerialReader,
    capture_serial_line,
)
from preregister_raw32_tx_arm_probe import (  # noqa: E402
    RESTORE_PROFILES,
    validate_preflight,
)
from run_raw32_bank_smoke import _flash_image  # noqa: E402
import prepare_raw32_preflight as preflight_tool  # noqa: E402


def _path(value: str | Path, label: str) -> Path:
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = ROOT / candidate
    candidate = candidate.resolve()
    if not candidate.is_relative_to(ROOT.resolve()):
        raise ValueError(f"{label} escapes the SDR8266 repository")
    return candidate


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object in {path}")
    return value


def _write_json(path: Path, value: dict[str, Any], *, exclusive: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if exclusive:
        with path.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(value, indent=2, sort_keys=True) + "\n")
        return
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n",
                         encoding="utf-8", newline="\n")
    temporary.replace(path)


def verify_plan(plan_path: Path, *, require_fresh_preflight: bool = True
                ) -> tuple[dict[str, Any], str]:
    plan_path = _path(plan_path, "diagnostic plan")
    plan = _read_json(plan_path)
    plan_hash = _sha256(plan_path)
    if plan.get("schema") != method.PLAN_SCHEMA or plan.get("result") != "NOT-RUN":
        raise ValueError("runner requires a frozen NOT-RUN ARM probe plan")
    if plan_path.stat().st_mode & stat.S_IWRITE:
        raise ValueError("frozen ARM probe plan must be read-only")
    if plan.get("implementation_file_sha256_semantics") != "normalized UTF-8 text with LF line endings":
        raise ValueError("plan does not declare normalized source hash semantics")
    implementation = plan.get("implementation_file_sha256")
    if (not isinstance(implementation, dict) or
            set(implementation) != set(method.IMPLEMENTATION_FILES)):
        raise ValueError("plan implementation hash set differs from pinned source closure")
    for relative, expected in implementation.items():
        source = _path(relative, "ARM probe source")
        if not source.is_file() or sha256_text_lf(source) != expected:
            raise ValueError(f"frozen ARM probe implementation changed: {relative}")

    reference = plan.get("reference_q_transfer_plan", {})
    reference_path = _path(reference.get("file", ""), "reference q-transfer plan")
    if (reference.get("sha256") != method.REFERENCE_PLAN_SHA256 or
            not reference_path.is_file() or _sha256(reference_path) != method.REFERENCE_PLAN_SHA256):
        raise ValueError("reference q-transfer plan is missing or changed")
    reference_plan = _read_json(reference_path)
    reference_artifacts = reference_plan.get("artifacts", {})

    preflight_ref = plan.get("preflight", {}).get("collection", {})
    preflight_path = _path(preflight_ref.get("file", ""), "frozen A/B/C preflight")
    if (not preflight_path.is_file() or _sha256(preflight_path) != preflight_ref.get("sha256")):
        raise ValueError("frozen A/B/C preflight collection changed or is missing")
    collection, _bindings = validate_preflight(
        preflight_path, require_fresh=require_fresh_preflight)
    boards = plan.get("boards", {})
    if not isinstance(boards, dict) or set(boards) != set("ABC"):
        raise ValueError("ARM probe must bind all three ESP8266 boards for postflight")
    for alias in "ABC":
        board = boards[alias]
        if (str(board.get("usb_identity_sha256", "")).upper() !=
                str(collection.get("usb_identity_sha256_by_alias", {}).get(alias, "")).upper() or
                board.get("port_at_preflight") != collection.get("selected_ports", {}).get(alias)):
            raise ValueError(f"Board {alias} plan differs from its frozen preflight identity")
    if set(plan.get("preflight", {}).get("boards", {})) != set("ABC"):
        raise ValueError("plan does not bind all A/B/C status receipts")
    for alias, binding in plan["preflight"]["boards"].items():
        receipt_path = _path(binding.get("file", ""), f"Board {alias} preflight receipt")
        if not receipt_path.is_file() or _sha256(receipt_path) != binding.get("sha256"):
            raise ValueError(f"Board {alias} preflight status receipt changed")

    expected_artifacts = {
        "source_target": "tx-fixed-2412-timing-0.1.24",
        "restore_A": "rx-rawburst-0.1.3",
        "restore_B": "tx-fixed-2412-0.1.18",
        "restore_C": "rx-rawburst-460800-0.1.5",
    }
    artifacts = plan.get("artifacts", {})
    if not isinstance(artifacts, dict) or set(artifacts) != set(expected_artifacts):
        raise ValueError("plan artifact set is incomplete")
    for name, specimen in expected_artifacts.items():
        artifact = artifacts[name]
        if artifact != reference_artifacts.get(name):
            raise ValueError(f"frozen {name} artifact differs from the exact reference plan")
        image = _path(artifact.get("image_file", ""), f"{name} image")
        receipt = _path(artifact.get("receipt_file", ""), f"{name} build receipt")
        if (artifact.get("specimen") != specimen or not image.is_file() or
                image.stat().st_size != artifact.get("image_bytes") or
                _sha256(image) != artifact.get("image_sha256") or
                not receipt.is_file() or _sha256(receipt) != artifact.get("receipt_sha256")):
            raise ValueError(f"frozen {name} image or build receipt changed")

    outputs = plan.get("outputs", {})
    output_root = _path(outputs.get("root", ""), "ARM probe output root")
    expected_outputs = {
        "root": output_root.relative_to(ROOT).as_posix(),
        "preregistration": (output_root / "preregistration.json").relative_to(ROOT).as_posix(),
        "installation": (output_root / "installation.json").relative_to(ROOT).as_posix(),
        "run": (output_root / "run.json").relative_to(ROOT).as_posix(),
        "restoration": (output_root / "restoration.json").relative_to(ROOT).as_posix(),
        "postflight_dir": (output_root / "postflight").relative_to(ROOT).as_posix(),
        "analysis": (output_root / "analysis.json").relative_to(ROOT).as_posix(),
    }
    if outputs != expected_outputs or plan_path != output_root / "preregistration.json":
        raise ValueError("frozen output paths do not match the plan directory")
    if plan.get("procedure") != method.procedure_manifest():
        raise ValueError("frozen ARM procedure differs from the canonical bounded procedure")
    return plan, plan_hash


def _resolve_ports(plan: dict[str, Any], overrides: dict[str, str | None]) -> dict[str, str]:
    ports = {
        alias: overrides.get(alias) or plan["boards"][alias]["port_at_preflight"]
        for alias in "ABC"
    }
    if len({port.casefold() for port in ports.values()}) != 3:
        raise ValueError("A/B/C runtime ports must be distinct")
    for alias in "ABC":
        serialbench.validate_candidate_fingerprint(
            ports[alias], plan["boards"][alias]["usb_identity_sha256"])
    return ports


def _live_restore_profiles(ports: dict[str, str], plan: dict[str, Any]) -> dict[str, Any]:
    statuses: dict[str, Any] = {}
    identities = plan["boards"]
    for alias in "AC":
        baud = RESTORE_PROFILES[alias][3]
        info = rawburst.identify_rawburst_port(ports[alias], baud=baud)
        expected = RESTORE_PROFILES[alias]
        if (info.get("firmware") != expected[0] or info.get("version") != expected[1] or
                info.get("chip") != "ESP8266EX" or info.get("cpu_mhz") != expected[2] or
                info.get("radio") != "off" or info.get("channel") != 0 or
                info.get("rx_pll_offset_units") != 0 or info.get("map_safe") is not True):
            raise RuntimeError(f"Board {alias} is not at its centered/off restore profile")
        statuses[alias] = {"result": "PASS", "firmware": info}
    source = txcontrol.operate_tx_fixture(ports["B"], "Board B", "status")
    info = source.get("firmware", {})
    expected = RESTORE_PROFILES["B"]
    if (source.get("result") != "PASS" or source.get("radio_off_verified") is not True or
            source.get("shutdown_checks_passed") is not True or
            info.get("firmware") != expected[0] or info.get("version") != expected[1] or
            info.get("chip") != "ESP8266EX" or info.get("cpu_mhz") != expected[2] or
            info.get("radio") != "off" or info.get("channel") != 0 or
            info.get("center_mhz") != 0 or info.get("tone_gate_off_readback") is not True or
            info.get("tx_clock_readback") is not False or
            info.get("tx_pll_offset_units") != 0):
        raise RuntimeError("Board B did not match the stopped/off TX 0.1.18 preflash profile")
    statuses["B"] = source
    for alias in "ABC":
        statuses[alias]["port"] = ports[alias]
        statuses[alias]["usb_identity_sha256"] = identities[alias]["usb_identity_sha256"]
    return statuses


def _checkpoint(result: dict[str, Any], callback: Any) -> None:
    if callback is None:
        return
    try:
        callback(result)
    except Exception as exc:
        message = f"{type(exc).__name__}: {exc}"
        result.setdefault("receipt_checkpoint_errors", []).append(message)
        raise RuntimeError(f"durable protocol checkpoint failed: {message}") from exc


def _write_command(ser: Any, command: bytes, result: dict[str, Any], *,
                   checkpoint: Any = None,
                   pre_write_guard: Any = None) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "command_ascii": command.decode("ascii"),
        "command_hex": command.hex().upper(),
        "bytes_requested": len(command),
        "bytes_written": None,
        "write_start_monotonic_ns": None,
        "write_complete_monotonic_ns": None,
        "write_result": "IN-PROGRESS",
    }
    result["command_writes"].append(entry)
    _checkpoint(result, checkpoint)
    if command == method.ARM_COMMAND:
        if not callable(pre_write_guard):
            raise RuntimeError("ARM write requires an instantaneous serial-queue guard")
        guard_state = pre_write_guard()
        entry["pre_write_guard"] = guard_state
        result["pre_arm_buffer_state_immediately_before_write"] = guard_state
        guard_passed = (
            isinstance(guard_state, dict) and
            guard_state.get("total_observed_bytes_waiting") == 0)
        entry["pre_write_guard_passed"] = guard_passed
        if not guard_passed:
            result["arm_command_count"] = 0
            result["arm_attempted"] = False
            result["arm_blocked_before_write"] = True
            entry.update({
                "bytes_written": 0,
                "write_complete_monotonic_ns": time.monotonic_ns(),
                "write_result": "BLOCKED_PRE_WRITE_GUARD",
            })
            _checkpoint(result, checkpoint)
            return entry
        result["arm_command_count"] = 1
        result["arm_attempted"] = True
    start_ns = time.monotonic_ns()
    entry["write_start_monotonic_ns"] = start_ns
    try:
        written = ser.write(command)
        ser.flush()
        complete_ns = time.monotonic_ns()
        entry.update({
            "bytes_written": written,
            "write_complete_monotonic_ns": complete_ns,
            "write_result": "PASS" if written == len(command) else "FAIL",
        })
    except BaseException as exc:
        entry.update({
            "write_complete_monotonic_ns": time.monotonic_ns(),
            "write_result": "ERROR",
            "write_error": {"type": type(exc).__name__, "message": str(exc)},
        })
        _checkpoint(result, checkpoint)
        raise
    _checkpoint(result, checkpoint)
    return entry


def _read_response_line(ser: Any, *, timeout_s: float, max_bytes: int,
                        max_lines: int = 1) -> dict[str, Any]:
    lines: list[dict[str, Any]] = []
    deadline = time.monotonic() + timeout_s
    for _ in range(max_lines):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        capture, _old_timeout = _capture_line_bounded(
            ser, timeout_s=remaining, max_bytes=max_bytes,
            port_timeout_s=method.INFO_CAPTURE_PORT_TIMEOUT_S)
        value = capture.to_dict()
        lines.append(value)
        if not capture.complete_line:
            break
        body = (capture.data[:-2] if capture.terminator == "CRLF" else capture.data[:-1])
        try:
            text = body.decode("utf-8", errors="strict")
            parsed = json.loads(text)
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
        if isinstance(parsed, dict) and parsed.get("type") == "info":
            return {"lines": lines, "info": parsed, "result": "PASS"}
    return {"lines": lines, "info": None, "result": "FAIL"}


def _capture_line_bounded(ser: Any, *, timeout_s: float, max_bytes: int,
                          port_timeout_s: float) -> tuple[Any, float | None]:
    """Apply a matching per-read port timeout while retaining the total deadline."""
    previous_timeout = ser.timeout
    ser.timeout = port_timeout_s
    try:
        capture = capture_serial_line(
            ser, timeout_s=timeout_s, max_bytes=max_bytes, read_available=True)
        if capture.trailing_bytes:
            unread = getattr(ser, "unread", None)
            if not callable(unread):
                raise RuntimeError("serial response over-read cannot be preserved for the next line")
            unread(capture.trailing_bytes)
    finally:
        ser.timeout = previous_timeout
    return capture, previous_timeout


def _serial_buffer_state(reader: BufferedSerialReader) -> dict[str, Any]:
    pushback = reader.buffered_bytes
    driver_waiting = reader.port_bytes_waiting
    return {
        "pushback_bytes": pushback,
        "serial_driver_bytes_waiting": driver_waiting,
        "total_observed_bytes_waiting": pushback + driver_waiting,
        "observed_monotonic_ns": time.monotonic_ns(),
        "scope": "instantaneous host queue check; bytes arriving afterward are not covered",
    }


def _no_tx_start_was_sent(protocol: dict[str, Any]) -> bool:
    writes = protocol.get("command_writes", [])
    if not isinstance(writes, list) or protocol.get("start_command_count") != 0:
        return False
    for item in writes:
        if not isinstance(item, dict):
            return False
        command_ascii = item.get("command_ascii")
        try:
            command_bytes = bytes.fromhex(item.get("command_hex", ""))
        except (TypeError, ValueError):
            return False
        if (isinstance(command_ascii, str) and command_ascii.startswith("TX START") or
                command_bytes.startswith(b"TX START")):
            return False
    return True


def _capture_protocol(port: str, identity: str, *, checkpoint: Any = None
                      ) -> dict[str, Any]:
    result: dict[str, Any] = {
        "arm_command_count": 0,
        "arm_command_intent_count": 0,
        "arm_attempted": False,
        "start_command_count": 0,
        "normal_estop_command_count": 0,
        "command_writes": [],
        "pre_arm_info": None,
        "arm_capture": None,
        "arm_classification": None,
        "stop_capture": None,
        "stop_result": "NOT-RUN",
        "post_stop_info": None,
        "post_stop_safe_off": False,
        "serial_timeout_policy": {
            "connect_timeout_s": method.SERIAL_CONNECT_TIMEOUT_S,
            "info_total_and_per_read_timeout_s": method.INFO_RESPONSE_TIMEOUT_S,
            "arm_total_timeout_s": method.ARM_RESPONSE_TIMEOUT_S,
            "arm_per_read_timeout_s": method.ARM_CAPTURE_PORT_TIMEOUT_S,
            "stop_total_timeout_s": method.STOP_RESPONSE_TIMEOUT_S,
            "stop_per_read_timeout_s": method.STOP_CAPTURE_PORT_TIMEOUT_S,
        },
    }
    _checkpoint(result, checkpoint)
    serialbench.validate_candidate_fingerprint(port, identity)
    with rawburst._connect(
            port, 115200, timeout=method.SERIAL_CONNECT_TIMEOUT_S) as ser:
        reader = BufferedSerialReader(ser)
        time.sleep(0.2)
        boot_capture = capture_serial_line(
            reader, timeout_s=0.1, max_bytes=512, read_available=True)
        if boot_capture.trailing_bytes:
            reader.unread(boot_capture.trailing_bytes)
        result["boot_capture"] = boot_capture.to_dict()
        _checkpoint(result, checkpoint)
        pre_info_cmd = _write_command(ser, b"INFO\n", result, checkpoint=checkpoint)
        if pre_info_cmd.get("write_result") != "PASS":
            raise RuntimeError("pre-ARM INFO command was not fully written")
        pre_info = _read_response_line(
            reader, timeout_s=method.INFO_RESPONSE_TIMEOUT_S,
            max_bytes=method.INFO_RESPONSE_MAX_BYTES, max_lines=6)
        result["pre_arm_info"] = pre_info
        result["pre_arm_buffer_state_after_info"] = _serial_buffer_state(reader)
        _checkpoint(result, checkpoint)
        if (pre_info.get("result") != "PASS" or
                not method.tx_info_safe_off(pre_info.get("info"), version=method.TARGET_VERSION)):
            raise RuntimeError("target TX 0.1.24 did not report complete safe-off INFO before ARM")
        if result["pre_arm_buffer_state_after_info"]["total_observed_bytes_waiting"]:
            raise RuntimeError("unexpected serial bytes remained buffered after safe-off INFO before ARM")

        # Persist an ARM intent before the final queue check. The actual
        # command count advances only after the durable write-intent checkpoint
        # and the instantaneous driver/pushback queue guard both pass.
        result["arm_command_intent_count"] = 1
        _checkpoint(result, checkpoint)
        try:
            arm_cmd = _write_command(
                ser, method.ARM_COMMAND, result, checkpoint=checkpoint,
                pre_write_guard=lambda: _serial_buffer_state(reader))
            if arm_cmd.get("write_result") == "BLOCKED_PRE_WRITE_GUARD":
                raise RuntimeError("serial bytes queued immediately before ARM; command suppressed")
            result["arm_write_passed"] = arm_cmd["write_result"] == "PASS"
            arm_capture, prior_timeout = _capture_line_bounded(
                reader, timeout_s=method.ARM_RESPONSE_TIMEOUT_S,
                max_bytes=method.ARM_RESPONSE_MAX_BYTES,
                port_timeout_s=method.ARM_CAPTURE_PORT_TIMEOUT_S)
            result["serial_timeout_policy"]["port_timeout_before_arm_capture_s"] = prior_timeout
            result["serial_timeout_policy"]["port_timeout_restored_after_arm_capture_s"] = ser.timeout
            result["arm_capture"] = arm_capture.to_dict()
            result["arm_classification"] = method.classify_arm_capture(arm_capture)
        except BaseException as exc:
            result["arm_write_passed"] = False
            result["arm_io_error"] = {"type": type(exc).__name__, "message": str(exc)}
        finally:
            # Regardless of response quality or read/write error, send exactly
            # one normal ESTOP attempt before leaving the serial session.
            result["normal_estop_command_count"] = 1
            try:
                stop_cmd = _write_command(
                    ser, method.ESTOP_COMMAND, result, checkpoint=checkpoint)
                stop_capture, prior_timeout = _capture_line_bounded(
                    reader, timeout_s=method.STOP_RESPONSE_TIMEOUT_S,
                    max_bytes=method.STOP_RESPONSE_MAX_BYTES,
                    port_timeout_s=method.STOP_CAPTURE_PORT_TIMEOUT_S)
                result["serial_timeout_policy"]["port_timeout_before_stop_capture_s"] = prior_timeout
                result["serial_timeout_policy"]["port_timeout_restored_after_stop_capture_s"] = ser.timeout
                result["stop_capture"] = stop_capture.to_dict()
                stop_passed, stop_fields, stop_error = method.stop_capture_passes(stop_capture)
                result["stop_result"] = "PASS" if (
                    stop_cmd.get("write_result") == "PASS" and stop_passed) else "FAIL"
                result["stop_fields"] = stop_fields
                result["stop_error"] = stop_error
            except BaseException as exc:
                result["stop_result"] = "FAIL"
                result["normal_stop_io_error"] = {
                    "type": type(exc).__name__, "message": str(exc)}
            _checkpoint(result, checkpoint)

            # INFO is attempted after the stop attempt, even when its ACK was
            # malformed, so the live off state is independently checked.
            try:
                post_info_cmd = _write_command(
                    ser, b"INFO\n", result, checkpoint=checkpoint)
                post_info = _read_response_line(
                    reader, timeout_s=method.INFO_RESPONSE_TIMEOUT_S,
                    max_bytes=method.INFO_RESPONSE_MAX_BYTES, max_lines=6)
                result["post_stop_info"] = post_info
                result["post_stop_buffer_state_after_info"] = _serial_buffer_state(reader)
                result["post_stop_safe_off"] = (
                    post_info_cmd.get("write_result") == "PASS" and
                    post_info.get("result") == "PASS" and
                    result["post_stop_buffer_state_after_info"][
                        "total_observed_bytes_waiting"] == 0 and
                    method.tx_info_safe_off(post_info.get("info"), version=method.TARGET_VERSION))
            except BaseException as exc:
                result["post_stop_safe_off"] = False
                result["post_stop_info_error"] = {
                    "type": type(exc).__name__, "message": str(exc)}
            _checkpoint(result, checkpoint)

    result["arm_ack_gate"] = (
        "PASS" if isinstance(result.get("arm_classification"), dict) and
        result["arm_classification"].get("classification") ==
        "COMPLETE_EXPECTED_ACK" else "FAIL")
    result["no_tx_start_gate"] = (
        _no_tx_start_was_sent(result))
    result["arm_write_gate"] = (
        "PASS" if result.get("arm_write_passed") is True else "FAIL")
    _checkpoint(result, checkpoint)
    return result


def _postflight(ports: dict[str, str], plan: dict[str, Any], output_dir: Path) -> dict[str, Any]:
    collection = preflight_tool.collect(ports, output_dir)
    expected = {alias: plan["boards"][alias]["usb_identity_sha256"] for alias in "ABC"}
    actual = {alias: str(collection.get("usb_identity_sha256_by_alias", {}).get(alias, "")).upper()
              for alias in "ABC"}
    result = {
        "result": collection.get("result"),
        "collection_file": (output_dir / "collection.json").relative_to(ROOT).as_posix(),
        "collection_sha256": _sha256(output_dir / "collection.json"),
        "identity_match": actual == expected,
        "all_devices_radio_off_verified": (
            collection.get("all_devices_radio_off_verified") is True),
        "profiles_passed": collection.get("preflight_profiles_passed") is True,
        "selected_ports": collection.get("selected_ports"),
    }
    result["result"] = "PASS" if (
        result["result"] == "PASS" and result["identity_match"] and
        result["all_devices_radio_off_verified"] and result["profiles_passed"]
    ) else "FAIL"
    return result


def _pre_restore_safe_off_guard(port: str, identity_sha256: str) -> dict[str, Any]:
    """Verify safe-off for either the installed target or already-restored image."""
    txprobe.validate_candidate_fingerprint(port, identity_sha256)
    try:
        with rawburst._connect(port, txprobe.TX_BAUD, timeout=0.25) as ser:
            observed = txprobe._read_info(ser)
    except Exception as exc:
        return {"result": "FAIL", "guard_kind": "identity-read-failed",
                "error": f"{type(exc).__name__}: {exc}"}

    firmware_version = (observed.get("firmware"), observed.get("version"))
    if (firmware_version == (method.TARGET_FIRMWARE, method.TARGET_VERSION) and
            observed.get("chip") == "ESP8266EX"):
        try:
            result = txprobe.verify_tx_off_port(port, identity_sha256)
            result["guard_kind"] = "tx024-estop"
            return result
        except Exception as exc:
            return {"result": "FAIL", "radio_off_verified": False,
                    "guard_kind": "tx024-estop", "stop_command_attempt_count": 0,
                    "error": f"{type(exc).__name__}: {exc}"}

    expected = RESTORE_PROFILES["B"]
    if (firmware_version == (expected[0], expected[1]) and
            observed.get("chip") == "ESP8266EX"):
        try:
            status = txcontrol.operate_tx_fixture(port, "Board B", "status")
            final_info = status.get("firmware", {})
            profile_pass = (
                status.get("result") == "PASS" and
                status.get("radio_off_verified") is True and
                status.get("shutdown_checks_passed") is True and
                final_info.get("firmware") == expected[0] and
                final_info.get("version") == expected[1] and
                final_info.get("chip") == "ESP8266EX" and
                final_info.get("cpu_mhz") == expected[2] and
                final_info.get("radio") == "off" and
                final_info.get("channel") == 0 and
                final_info.get("center_mhz") == 0 and
                final_info.get("tx_pll_offset_units") == 0 and
                final_info.get("tone_gate_off_readback") is True and
                final_info.get("tx_clock_readback") is False)
            return {
                "guard_kind": "already-restored-tx018-status",
                "result": "PASS" if profile_pass else "FAIL",
                "action": status.get("action"),
                "stop_command_attempt_count": 0,
                "radio_off_verified": status.get("radio_off_verified") is True and profile_pass,
                "shutdown_checks_passed": status.get("shutdown_checks_passed") is True,
                "final_info": final_info,
            }
        except Exception as exc:
            return {"result": "FAIL", "radio_off_verified": False,
                    "guard_kind": "already-restored-tx018-status",
                    "action": "status", "stop_command_attempt_count": 0,
                    "error": f"{type(exc).__name__}: {exc}"}

    return {
        "result": "FAIL",
        "radio_off_verified": False,
        "guard_kind": "unsupported-live-profile",
        "observed_profile": {
            key: observed.get(key) for key in
            ("firmware", "version", "chip", "cpu_mhz", "radio", "channel", "center_mhz")
        },
    }


def _restore_board_b(ports: dict[str, str], plan: dict[str, Any],
                     installation: dict[str, Any], restoration_path: Path,
                     output_dir: Path) -> dict[str, Any]:
    identity = plan["boards"]["B"]["usb_identity_sha256"]
    target_off = _pre_restore_safe_off_guard(ports["B"], identity)
    restoration: dict[str, Any] = {
        "schema": "sdr8266-raw32-tx-arm-probe-restoration/1",
        "result": "IN-PROGRESS",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "target_safe_off_before_restore": target_off,
        "restored_B": {"result": "IN-PROGRESS"},
    }
    _write_json(restoration_path, restoration)
    restore_artifact = plan["artifacts"]["restore_B"]
    try:
        restoration["restored_B"]["image"] = _flash_image(
            ports["B"], identity, restore_artifact["image_file"],
            restore_artifact["image_sha256"], restore_artifact["image_bytes"])
        restoration["restored_B"]["result"] = "PASS"
    except Exception as exc:
        restoration["restored_B"].update({
            "result": "FAIL",
            "error": {"type": type(exc).__name__, "message": str(exc)},
        })
    _write_json(restoration_path, restoration)
    try:
        postflight = _postflight(ports, plan, output_dir / "postflight")
    except Exception as exc:
        postflight = {"result": "FAIL",
                      "error": {"type": type(exc).__name__, "message": str(exc)}}
    restoration["postflight"] = postflight
    restoration["result"] = "PASS" if (
        target_off.get("result") == "PASS" and
        target_off.get("radio_off_verified") is True and
        restoration["restored_B"]["result"] == "PASS" and
        postflight.get("result") == "PASS") else "FAIL"
    restoration["completed_utc"] = datetime.now(timezone.utc).isoformat()
    _write_json(restoration_path, restoration)
    return restoration


def run(plan_path: Path, *, operator_confirmation: str | None,
        port_overrides: dict[str, str | None] | None = None) -> dict[str, Any]:
    plan, plan_hash = verify_plan(plan_path)
    if operator_confirmation != method.OPERATOR_CONFIRMATION:
        raise ValueError(f"run requires operator confirmation {method.OPERATOR_CONFIRMATION}")
    ports = _resolve_ports(plan, port_overrides or {})
    output_dir = _path(plan["outputs"]["root"], "ARM probe output directory")
    run_path = _path(plan["outputs"]["run"], "ARM probe run receipt")
    installation_path = _path(plan["outputs"]["installation"], "ARM probe installation receipt")
    restoration_path = _path(plan["outputs"]["restoration"], "ARM probe restoration receipt")
    if any(path.exists() for path in (run_path, installation_path, restoration_path)) or \
            (output_dir / "postflight").exists():
        raise FileExistsError("run already started; use the restore command, never rerun the ARM probe")

    run_receipt: dict[str, Any] = {
        "schema": method.RUN_SCHEMA,
        "result": "IN-PROGRESS",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "preregistration_file": plan["outputs"]["preregistration"],
        "preregistration_sha256": plan_hash,
        "ports": ports,
        "usb_identity_sha256_by_alias": {
            alias: plan["boards"][alias]["usb_identity_sha256"] for alias in "ABC"},
        "installation_file": installation_path.relative_to(ROOT).as_posix(),
        "restoration_file": restoration_path.relative_to(ROOT).as_posix(),
        "arm_command_count": 0,
        "start_command_count": 0,
        "start_command_sent": False,
        "commanded_rf_burst": False,
        "interpretation_scope": (
            "one host-side serial ARM acknowledgment; no TX START, no RF-edge or RF-output measurement"),
        "interrupted_arm_write_policy": (
            "an IN-PROGRESS ARM intent or write receipt around ser.write is ambiguous; "
            "restore and reverify before another attempt"),
    }
    installation: dict[str, Any] = {
        "schema": "sdr8266-raw32-tx-arm-probe-installation/1",
        "result": "IN-PROGRESS",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "boards": {},
        "flash_attempted": False,
    }
    _write_json(run_path, run_receipt, exclusive=True)
    _write_json(installation_path, installation, exclusive=True)
    failure: dict[str, str] | None = None
    restoration: dict[str, Any] = {"result": "NOT-REQUIRED_NO_FLASH_ATTEMPT"}
    try:
        live = _live_restore_profiles(ports, plan)
        run_receipt["initial_live_profiles"] = live
        target = plan["artifacts"]["source_target"]
        installation["flash_attempted"] = True
        installation["boards"]["B"] = {"target_artifact": "source_target",
                                         "result": "IN-PROGRESS"}
        _write_json(installation_path, installation)
        installation["boards"]["B"]["flash"] = _flash_image(
            ports["B"], plan["boards"]["B"]["usb_identity_sha256"],
            target["image_file"], target["image_sha256"], target["image_bytes"])
        target_status = txprobe.verify_tx_off_port(
            ports["B"], plan["boards"]["B"]["usb_identity_sha256"])
        if (target_status.get("result") != "PASS" or
                target_status.get("radio_off_verified") is not True):
            raise RuntimeError("installed TX 0.1.24 did not verify centered and radio-off")
        installation["boards"]["B"]["target_status"] = target_status
        installation["boards"]["B"]["result"] = "PASS"
        installation["result"] = "PASS"
        _write_json(installation_path, installation)

        def persist_protocol(protocol: dict[str, Any]) -> None:
            run_receipt["protocol"] = protocol
            run_receipt["arm_command_count"] = protocol.get("arm_command_count", 0)
            run_receipt["start_command_count"] = protocol.get("start_command_count", 0)
            run_receipt["start_command_sent"] = False
            run_receipt["commanded_rf_burst"] = False
            _write_json(run_path, run_receipt)

        protocol = _capture_protocol(
            ports["B"], plan["boards"]["B"]["usb_identity_sha256"],
            checkpoint=persist_protocol)
        run_receipt["protocol"] = protocol
        run_receipt["arm_command_count"] = protocol.get("arm_command_count", 0)
        run_receipt["start_command_count"] = protocol.get("start_command_count", 0)
        run_receipt["start_command_sent"] = False
        run_receipt["commanded_rf_burst"] = False
        run_receipt["diagnostic_outcome"] = protocol.get(
            "arm_classification", {}).get("classification", "NOT-CLASSIFIED")
        if not protocol.get("no_tx_start_gate"):
            raise RuntimeError("runner attempted a forbidden TX START command")
        run_receipt["stop_and_live_info_off"] = (
            protocol.get("stop_result") == "PASS" and
            protocol.get("post_stop_safe_off") is True)
        if not run_receipt["stop_and_live_info_off"]:
            run_receipt["recovery_stop"] = txprobe.verify_tx_off_port(
                ports["B"], plan["boards"]["B"]["usb_identity_sha256"])
            run_receipt["stop_and_live_info_off"] = (
                run_receipt["recovery_stop"].get("result") == "PASS")
        if not run_receipt["stop_and_live_info_off"]:
            raise RuntimeError("TX ESTOP/INFO did not verify safe-off")
        if protocol.get("receipt_checkpoint_errors"):
            raise RuntimeError("one or more command/protocol checkpoints failed to persist")
        if protocol.get("arm_write_passed") is not True:
            raise RuntimeError("the single ARM command was not fully written")
    except KeyboardInterrupt as exc:
        failure = {"type": type(exc).__name__, "message": "operator interrupted diagnostic"}
    except Exception as exc:
        failure = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        if installation.get("flash_attempted") is True:
            try:
                restoration = _restore_board_b(
                    ports, plan, installation, restoration_path, output_dir)
            except Exception as exc:
                restoration = {
                    "result": "FAIL",
                    "error": {"type": type(exc).__name__, "message": str(exc)},
                }
                _write_json(restoration_path, restoration)
        final_protocol = run_receipt.get("protocol")
        if isinstance(final_protocol, dict):
            final_protocol["no_tx_start_gate"] = _no_tx_start_was_sent(final_protocol)
            run_receipt["no_tx_start_gate"] = final_protocol["no_tx_start_gate"]
        else:
            run_receipt["no_tx_start_gate"] = False
        run_receipt["restoration_result"] = restoration.get("result")
        run_receipt["restoration"] = restoration
        run_receipt["failure"] = failure
        run_receipt["completed_utc"] = datetime.now(timezone.utc).isoformat()
        safe = (restoration.get("result") == "PASS" and
                run_receipt.get("start_command_count") == 0 and
                run_receipt.get("start_command_sent") is False)
        if failure is None and safe:
            run_receipt["result"] = "PASS"
        elif restoration.get("result") != "PASS":
            run_receipt["result"] = (
                "FAIL_RESTORATION" if installation.get("flash_attempted") is True
                else "FAIL_NO_FLASH_ATTEMPT")
        else:
            run_receipt["result"] = "FAIL"
        _write_json(run_path, run_receipt)
    return run_receipt


def restore(plan_path: Path, *, port_overrides: dict[str, str | None] | None = None) -> dict[str, Any]:
    # Recovery must remain available after the preflight freshness window expires.
    # The immutable receipt hashes and live USB fingerprints are still checked.
    plan, _plan_hash = verify_plan(plan_path, require_fresh_preflight=False)
    output_dir = _path(plan["outputs"]["root"], "ARM probe output directory")
    install_path = _path(plan["outputs"]["installation"], "installation checkpoint")
    restore_path = _path(plan["outputs"]["restoration"], "restoration receipt")
    if not install_path.is_file():
        raise FileNotFoundError("no installation checkpoint exists; nothing was flashed by this plan")
    installation = _read_json(install_path)
    if installation.get("flash_attempted") is not True:
        raise ValueError("installation checkpoint does not record a flash attempt")
    if restore_path.is_file() and _read_json(restore_path).get("result") == "PASS":
        raise FileExistsError("the recorded exact-image restoration and postflight already passed")
    recovery_root = output_dir / "recovery"
    attempt = 1
    while True:
        attempt_root = recovery_root / f"attempt-{attempt:03d}"
        if not attempt_root.exists():
            break
        prior_receipt = attempt_root / "restoration.json"
        if prior_receipt.is_file() and _read_json(prior_receipt).get("result") == "PASS":
            raise FileExistsError("a recorded recovery attempt already passed")
        attempt += 1
    ports = _resolve_ports(plan, port_overrides or {})
    restoration = _restore_board_b(
        ports, plan, installation, attempt_root / "restoration.json", attempt_root)
    run_path = _path(plan["outputs"]["run"], "ARM probe run receipt")
    if run_path.is_file():
        run_receipt = _read_json(run_path)
        recoveries = run_receipt.setdefault("manual_recoveries", [])
        recoveries.append({
            "file": (attempt_root / "restoration.json").relative_to(ROOT).as_posix(),
            "sha256": _sha256(attempt_root / "restoration.json"),
            "result": restoration.get("result"),
            "attempt": attempt,
        })
        _write_json(run_path, run_receipt)
    return restoration


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="action", required=True)
    run_parser = subparsers.add_parser("run", help="install, capture one ARM line, stop, and restore")
    run_parser.add_argument("--plan", type=Path, required=True)
    run_parser.add_argument("--operator-confirmation", required=True)
    restore_parser = subparsers.add_parser("restore", help="restore Board B from an installation checkpoint")
    restore_parser.add_argument("--plan", type=Path, required=True)
    for child in (run_parser, restore_parser):
        child.add_argument("--port-a")
        child.add_argument("--port-b")
        child.add_argument("--port-c")
    args = parser.parse_args()
    overrides = {"A": args.port_a, "B": args.port_b, "C": args.port_c}
    if args.action == "run":
        result = run(args.plan, operator_confirmation=args.operator_confirmation,
                     port_overrides=overrides)
    else:
        result = restore(args.plan, port_overrides=overrides)
    print(json.dumps({"result": result.get("result"),
                      "failure": result.get("failure"),
                      "diagnostic_outcome": result.get("diagnostic_outcome"),
                      "run": plan_path_for_result(args.plan)},
                     indent=2, sort_keys=True))
    return 0 if result.get("result") == "PASS" else 2


def plan_path_for_result(plan_path: Path) -> str:
    plan = _read_json(_path(plan_path, "diagnostic plan"))
    return str(_path(plan.get("outputs", {}).get("run", ""), "run receipt").relative_to(ROOT))


if __name__ == "__main__":
    raise SystemExit(main())
