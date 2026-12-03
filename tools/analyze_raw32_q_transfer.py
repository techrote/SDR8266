#!/usr/bin/env python3
"""Independently validate and analyze a sparse BANK32 q-transfer run."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import raw32_bank_q, raw32_q_transfer as method  # noqa: E402
from sdr8266.build_provenance import (  # noqa: E402
    IMPLEMENTATION_HASH_SEMANTICS,
    sha256_text_lf,
)
from sdr8266.tx_burst_timing import parse_toneburst_timing_line  # noqa: E402
from preregister_raw32_q_transfer import PLAN_SCHEMA  # noqa: E402
from run_raw32_q_transfer import RUN_SCHEMA  # noqa: E402


ANALYSIS_SCHEMA = "sdr8266-raw32-q-transfer-independent-analysis/1"
MAX_TRACE_LATENESS_US = 2_000
MAX_ACTIVE_EVENTS = 8
MAX_TOTAL_GATE_ON_MS = 320
MAX_BANKSTART_TO_GATE_ACK_MS = 15.0
MIN_START_AFTER_BANKSTART_MS = 2.0
TX_ARM_RESPONSE_SCHEMA = "sdr8266-tx-arm-response-receipt/1"
TX_ARM_LINE_CAPTURE_SCHEMA = "sdr8266-tx-arm-line-capture/1"
TX_ARM_RESPONSE_TIMEOUT_NS = 3_000_000_000
TX_ARM_LINE_MAX_BYTES = 512
TX_ARM_MAX_LINES = 8
TX_ARM_MAX_READS_PER_LINE = 4096
TX_ARM_READ_POLL_MAX_S = 0.05
TX_ARM_READ_OVERRUN_TOLERANCE_S = 0.025
TX_ARM_COMMAND = "TX ARM LOW_POWER_ISM_2412"
TX_ARM_EXPECTED_FIELDS = {
    "channel": "1",
    "center_mhz": "2412",
    "tone_k": "0",
    "ask": "63",
    "apwr_code": "32",
    "arm_ms": "5000",
    "radio": "armed",
    "tx_clock_disable_issued": "1",
    "tx_clock_readback_available": "false",
    "arm_tone_register_readback": "0x00030400",
    "arm_tone_gate_off_readback": "1",
    "phy_xtal_selector_sampled": "1",
    "requested_offset_helper_called": "false",
}
TARGET_PROFILES = {
    "A": {"firmware": "sdr8266-rawburst", "version": "BANK32-0.1.1",
          "chip": "ESP8266EX", "cpu_mhz": 80},
    "B": {"firmware": "sdr8266-tx-fixed-2412", "version": "0.1.24",
          "chip": "ESP8266EX", "cpu_mhz": 80},
    "C": {"firmware": "sdr8266-rawburst", "version": "BANK32-0.1.1",
          "chip": "ESP8266EX", "cpu_mhz": 80},
}
TX_SAFE_OFF_FLAGS = (
    "shutdown_checks_passed", "tone_gate_off_readback", "pbus_teardown_ok",
    "manual_mode_off_readback", "wifi_off_readback", "tx_clock_disable_issued",
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _path(value: str | Path, label: str) -> Path:
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = ROOT / candidate
    candidate = candidate.resolve()
    if not candidate.is_relative_to(ROOT.resolve()):
        raise ValueError(f"{label} escapes the SDR8266 repository")
    return candidate


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object in {path}")
    return value


def _same_schedule_fields(row: dict[str, Any], expected: dict[str, Any]) -> bool:
    return all(row.get(key) == expected.get(key) for key in method.SCHEDULE_FIELDS)


def _parse_fields(line: Any, prefix: str) -> dict[str, str]:
    if not isinstance(line, str) or not line.startswith(prefix):
        raise ValueError(f"wire line does not begin with {prefix.strip()}")
    fields: dict[str, str] = {}
    for token in line[len(prefix):].split():
        if token.count("=") != 1:
            raise ValueError(f"malformed {prefix.strip()} field")
        key, value = token.split("=", 1)
        if not key or not value or key in fields:
            raise ValueError(f"empty or duplicate {prefix.strip()} field")
        fields[key] = value
    return fields


def _source_info_passes(info: Any) -> bool:
    if not isinstance(info, dict):
        return False
    return (
        info.get("firmware") == TARGET_PROFILES["B"]["firmware"] and
        info.get("version") == TARGET_PROFILES["B"]["version"] and
        info.get("protocol") == 1 and info.get("chip") == "ESP8266EX" and
        info.get("cpu_mhz") == 80 and info.get("radio") == "off" and
        info.get("channel") == 0 and info.get("center_mhz") == 0 and
        info.get("tx_pll_offset_units") == 0 and
        all(info.get(field) is True for field in TX_SAFE_OFF_FLAGS) and
        info.get("tx_clock_readback") is False
    )


def _nonnegative_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _canonical_hex(value: Any) -> bytes | None:
    if not isinstance(value, str):
        return None
    try:
        raw = bytes.fromhex(value)
    except ValueError:
        return None
    return raw if value == raw.hex().upper() else None


def _arm_line_capture_bytes(capture: Any, deadline_ns: int) -> bytes | None:
    """Replay one one-byte-read line receipt, without trusting its summary fields."""
    if (not isinstance(capture, dict) or
            capture.get("schema") != TX_ARM_LINE_CAPTURE_SCHEMA or
            capture.get("max_bytes") != TX_ARM_LINE_MAX_BYTES or
            capture.get("read_timeout_overrun_tolerance_s") !=
            TX_ARM_READ_OVERRUN_TOLERANCE_S or
            capture.get("deadline_monotonic_ns") != deadline_ns):
        return None
    raw = _canonical_hex(capture.get("raw_bytes_hex"))
    reads = capture.get("reads")
    length = capture.get("raw_bytes_length")
    started_ns = capture.get("started_monotonic_ns")
    completed_ns = capture.get("completed_monotonic_ns")
    if (raw is None or not isinstance(reads, list) or
            not 1 <= len(reads) <= TX_ARM_MAX_READS_PER_LINE or
            not _nonnegative_int(length) or length != len(raw) or
            len(raw) > TX_ARM_LINE_MAX_BYTES or
            not _nonnegative_int(started_ns) or
            not _nonnegative_int(completed_ns) or completed_ns < started_ns or
            completed_ns > deadline_ns or
            not reads):
        return None

    rebuilt = bytearray()
    prior_complete_ns = started_ns
    saw_empty = False
    for read in reads:
        if not isinstance(read, dict):
            return None
        requested = read.get("requested_bytes")
        chunk = _canonical_hex(read.get("data_hex"))
        read_start_ns = read.get("start_monotonic_ns")
        read_complete_ns = read.get("complete_monotonic_ns")
        timeout_s = read.get("timeout_s_applied")
        if (requested != 1 or isinstance(requested, bool) or chunk is None or
                len(chunk) > 1 or
                not _nonnegative_int(read_start_ns) or
                not _nonnegative_int(read_complete_ns) or
                read_start_ns < prior_complete_ns or
                read_complete_ns < read_start_ns or
                read_complete_ns > completed_ns or
                read_complete_ns > deadline_ns or
                read_start_ns > deadline_ns or
                isinstance(timeout_s, bool) or
                not isinstance(timeout_s, (int, float)) or
                not math.isfinite(float(timeout_s)) or
                timeout_s <= 0 or timeout_s > TX_ARM_READ_POLL_MAX_S or
                read_complete_ns - read_start_ns >
                int((float(timeout_s) + TX_ARM_READ_OVERRUN_TOLERANCE_S) *
                    1_000_000_000) or
                timeout_s > (deadline_ns - read_start_ns) / 1_000_000_000):
            return None
        rebuilt.extend(chunk)
        saw_empty = saw_empty or not chunk
        prior_complete_ns = read_complete_ns
    if (bytes(rebuilt) != raw or
            capture.get("empty_read_observed") is not saw_empty):
        return None

    reason = capture.get("completion_reason")
    complete_line = capture.get("complete_line")
    terminator = capture.get("terminator")
    inferred_terminator = (
        "CRLF" if raw.endswith(b"\r\n") else
        "LF" if raw.endswith(b"\n") else None)
    if (reason != "terminator" or complete_line is not True or
            inferred_terminator is None or terminator != inferred_terminator or
            raw.count(b"\n") != 1):
        return None
    return raw


def _arm_ack_passes(control: dict[str, Any]) -> bool:
    """Independently replay the raw TX 0.1.24 ARM acknowledgement receipt."""
    if (control.get("arm_command") != TX_ARM_COMMAND or
            control.get("arm_command_sent") is not True or
            control.get("arm_verified") is not True):
        return False
    write_start_ns = control.get("arm_command_write_start_monotonic_ns")
    write_complete_ns = control.get("arm_command_write_complete_monotonic_ns")
    response_received_ns = control.get("arm_response_received_monotonic_ns")
    if (not _nonnegative_int(write_start_ns) or
            not _nonnegative_int(write_complete_ns) or
            write_complete_ns < write_start_ns or
            not _nonnegative_int(response_received_ns)):
        return False

    receipt = control.get("arm_response_capture")
    if (not isinstance(receipt, dict) or
            receipt.get("schema") != TX_ARM_RESPONSE_SCHEMA or
            receipt.get("result") != "PASS" or
            receipt.get("expected_prefix") != "TX_ARMED " or
            receipt.get("max_bytes_per_line") != TX_ARM_LINE_MAX_BYTES or
            receipt.get("max_lines") != TX_ARM_MAX_LINES):
        return False
    receipt_start_ns = receipt.get("started_monotonic_ns")
    deadline_ns = receipt.get("deadline_monotonic_ns")
    receipt_complete_ns = receipt.get("completed_monotonic_ns")
    if (not _nonnegative_int(receipt_start_ns) or
            not _nonnegative_int(deadline_ns) or
            deadline_ns - receipt_start_ns != TX_ARM_RESPONSE_TIMEOUT_NS or
            receipt_start_ns < write_complete_ns or
            not _nonnegative_int(receipt_complete_ns) or
            receipt_complete_ns < receipt_start_ns):
        return False

    lines = receipt.get("lines")
    response_index = receipt.get("response_line_index")
    if (not isinstance(lines, list) or not 1 <= len(lines) <= TX_ARM_MAX_LINES or
            not isinstance(response_index, int) or isinstance(response_index, bool) or
            response_index != len(lines) - 1):
        return False

    line_bytes: list[bytes] = []
    prior_line_complete_ns = receipt_start_ns
    for capture in lines:
        raw = _arm_line_capture_bytes(capture, deadline_ns)
        if raw is None:
            return False
        line_start_ns = capture["started_monotonic_ns"]
        line_complete_ns = capture["completed_monotonic_ns"]
        if line_start_ns < prior_line_complete_ns or line_complete_ns > receipt_complete_ns:
            return False
        prior_line_complete_ns = line_complete_ns
        line_bytes.append(raw)

    arm_indices = [index for index, raw in enumerate(line_bytes)
                   if raw.startswith(b"TX_ARMED ")]
    if arm_indices != [response_index]:
        return False
    raw_ack = line_bytes[response_index]
    if not raw_ack.endswith(b"\r\n") or b"\r" in raw_ack[:-2]:
        return False
    try:
        line = raw_ack[:-2].decode("ascii", errors="strict")
        fields = _parse_fields(line, "TX_ARMED ")
    except (UnicodeDecodeError, ValueError):
        return False
    if (set(fields) != set(TX_ARM_EXPECTED_FIELDS) or
            fields != TX_ARM_EXPECTED_FIELDS or
            control.get("arm_response") != line or
            receipt.get("response_fields") != fields or
            receipt.get("response_complete_monotonic_ns") !=
                receipt["lines"][response_index].get("completed_monotonic_ns") or
            response_received_ns != receipt.get("response_complete_monotonic_ns")):
        return False
    return True


def _stop_response(control: dict[str, Any]) -> tuple[dict[str, str], bool]:
    try:
        fields = _parse_fields(control.get("stop_response"), "TX_STOPPED ")
    except ValueError:
        return {}, False
    recorded = control.get("stop_fields")
    if not isinstance(recorded, dict) or recorded != fields:
        return fields, False
    safe_off = (
        fields.get("radio") == "off" and
        fields.get("shutdown_checks_passed") == "1" and
        fields.get("gate_off_readback") == "1" and
        fields.get("pbus_teardown_ok") == "1" and
        fields.get("manual_mode_off_readback") == "1" and
        fields.get("wifi_off_readback") == "1" and
        fields.get("tx_clock_disable_issued") == "1" and
        fields.get("tx_clock_readback") == "false"
    )
    return fields, safe_off


def _target_info_passes(alias: str, status: Any) -> bool:
    if not isinstance(status, dict) or status.get("result") != "PASS" or \
            status.get("radio_off_verified") is not True:
        return False
    info_key = "final" if alias in "AC" else "final_info"
    info = status.get(info_key)
    expected = TARGET_PROFILES[alias]
    if not isinstance(info, dict) or any(info.get(key) != value
                                         for key, value in expected.items()):
        return False
    if info.get("radio") != "off":
        return False
    if alias in "AC":
        return (
            info.get("serial_baud") == 115200 and info.get("channel") == 0 and
            # BANK32 reportIdentity() does not emit center_mhz. The radio-off
            # state is represented by channel=0; an optional explicit center
            # field must still be zero if a future compatible build reports it.
            info.get("center_mhz", 0) == 0 and
            info.get("rx_pll_offset_units") == 0 and
            info.get("raw32_bank_capable") is True and
            info.get("raw32_bank_rows") == 32 and
            info.get("raw32_bank_samples_per_row") == 64
        )
    return (
        info.get("channel") == 0 and info.get("center_mhz") == 0 and
        info.get("tx_pll_offset_units") == 0 and
        all(info.get(field) is True for field in TX_SAFE_OFF_FLAGS) and
        info.get("tx_clock_readback") is False
    )


def _verify_installation(plan: dict[str, Any], run: dict[str, Any],
                         run_root: Path) -> tuple[str, dict[str, Any]]:
    outputs = plan.get("outputs", {})
    expected_installation = outputs.get("installation")
    if not isinstance(expected_installation, str):
        return "FAIL", {"result": "FAIL", "path_binding": False}
    expected_name = Path(expected_installation).name
    expected_path = _path(expected_installation, "frozen installation receipt")
    if (not expected_name or expected_path != run_root / expected_name or
            run.get("installation_receipt") != expected_name):
        return "FAIL", {"result": "FAIL", "path_binding": False}
    installation_path = _path(run_root / expected_name, "installation receipt")
    if not installation_path.is_file():
        return "FAIL", {"result": "FAIL", "missing_receipt": True}
    installation = _read_json(installation_path)
    expected_identities = {
        alias: str(plan.get("boards", {}).get(alias, {}).get(
            "usb_identity_sha256", "")).upper()
        for alias in "ABC"
    }
    identity_map = run.get("usb_identity_sha256_by_alias", {})
    ports = run.get("ports", {})
    boards = installation.get("boards")
    expected_artifact_for = {"A": "receiver_target", "B": "source_target",
                             "C": "receiver_target"}
    frozen_profiles = plan.get("profiles", {})
    receiver_profile = frozen_profiles.get("receiver", {})
    source_profile = frozen_profiles.get("source", {})
    plan_profiles_match = (
        isinstance(receiver_profile, dict) and
        receiver_profile.get("firmware") == TARGET_PROFILES["A"]["firmware"] and
        receiver_profile.get("version") == TARGET_PROFILES["A"]["version"] and
        receiver_profile.get("cpu_mhz") == TARGET_PROFILES["A"]["cpu_mhz"] and
        receiver_profile.get("baud") == 115200 and
        receiver_profile.get("channel") == 1 and
        receiver_profile.get("center_mhz") == 2412 and
        receiver_profile.get("rx_pll_offset_units") == 0 and
        receiver_profile.get("rows") == 32 and
        receiver_profile.get("words_per_row") == 64 and
        receiver_profile.get("words_per_bank") == 2048 and
        receiver_profile.get("row_period_us") == 3000 and
        isinstance(source_profile, dict) and
        source_profile.get("firmware") == TARGET_PROFILES["B"]["firmware"] and
        source_profile.get("version") == TARGET_PROFILES["B"]["version"] and
        source_profile.get("cpu_mhz") == TARGET_PROFILES["B"]["cpu_mhz"] and
        source_profile.get("baud") == 115200 and
        source_profile.get("channel") == 1 and
        source_profile.get("center_mhz") == 2412
    )
    gate = bool(
        installation.get("schema") == "sdr8266-raw32-q-transfer-installation/1" and
        installation.get("result") == "PASS" and
        installation.get("flash_attempted_any") is True and
        isinstance(boards, dict) and set(boards) == set("ABC") and
        plan_profiles_match
    )
    gate = bool(gate and set(expected_identities) == set(identity_map) and
                {alias: str(identity_map.get(alias, "")).upper() for alias in "ABC"}
                == expected_identities and
                set(ports) == set("ABC") and installation.get("ports") == ports)
    profile_gates: dict[str, bool] = {}
    flash_gates: dict[str, bool] = {}
    if isinstance(boards, dict):
        for alias in "ABC":
            item = boards.get(alias, {})
            if not isinstance(item, dict):
                item = {}
            artifact_name = expected_artifact_for[alias]
            artifact = plan.get("artifacts", {}).get(artifact_name, {})
            if not isinstance(artifact, dict):
                artifact = {}
            flash = item.get("flash", {}) if isinstance(item, dict) else {}
            readback = flash.get("readback", {}) if isinstance(flash, dict) else {}
            flash_gates[alias] = (
                item.get("alias") == alias and item.get("result") == "PASS" and
                item.get("flash_attempted") is True and
                item.get("target_artifact") == artifact_name and
                flash.get("image_file") == artifact.get("image_file") and
                flash.get("image_sha256") == artifact.get("image_sha256") and
                flash.get("image_bytes") == artifact.get("image_bytes") and
                flash.get("write_verify") == "PASS" and
                flash.get("readback_sha256_check") == "PASS" and
                readback.get("readback_sha256") == artifact.get("image_sha256") and
                readback.get("readback_bytes") == artifact.get("image_bytes")
            )
            profile_gates[alias] = (
                item.get("target_artifact") == artifact_name and
                _target_info_passes(alias, item.get("target_info"))
            )
    target_status = run.get("target_status_before_run")
    target_status_gates = (
        isinstance(target_status, dict) and set(target_status) == set("ABC") and
        all(_target_info_passes(alias, target_status.get(alias)) for alias in "ABC")
    )
    passed = bool(gate and all(flash_gates.values()) and
                  all(profile_gates.values()) and target_status_gates)
    details = {
        "result": "PASS" if passed else "FAIL",
        "receipt_file": expected_installation,
        "device_identity_map_matches_plan": (
            set(expected_identities) == set(identity_map) and
            {alias: str(identity_map.get(alias, "")).upper() for alias in "ABC"}
            == expected_identities),
        "installation_ports_match_run": set(ports) == set("ABC") and
                                         installation.get("ports") == ports,
        "exact_target_flash_readback_by_board": flash_gates,
        "target_firmware_profile_by_board": profile_gates,
        "pre_run_target_status_by_board": {
            alias: _target_info_passes(alias, target_status.get(alias, {}))
            for alias in "ABC"
        } if isinstance(target_status, dict) else {},
        "pre_run_target_status_complete": target_status_gates,
        "rf_output_measured": False,
    }
    return ("PASS" if passed else "FAIL"), details


def _verify_artifact_set(run_root: Path, values: Any, sequence: int) -> dict[str, Path]:
    if not isinstance(values, dict):
        raise ValueError(f"bank {sequence} has no artifact identity map")
    required = {"payload", "metadata", "bank_receipt", "source_control"}
    if set(values) != required:
        raise ValueError(f"bank {sequence} artifact identity map is incomplete")
    resolved: dict[str, Path] = {}
    for name in sorted(required):
        binding = values[name]
        if not isinstance(binding, dict):
            raise ValueError(f"bank {sequence} artifact {name} binding is invalid")
        filename = binding.get("file")
        if not isinstance(filename, str) or Path(filename).name != filename:
            raise ValueError(f"bank {sequence} artifact {name} must be a simple run-local filename")
        path = _path(run_root / filename, f"bank {sequence} artifact {name}")
        if (not path.is_file() or _sha256(path) != binding.get("sha256") or
                path.stat().st_size != binding.get("bytes")):
            raise ValueError(f"bank {sequence} artifact {name} changed or is missing")
        resolved[name] = path
    return resolved


def _verify_source_control(control_path: Path, expected: dict[str, Any],
                           expected_identities: dict[str, str]
                           ) -> tuple[str, dict[str, Any]]:
    control = _read_json(control_path)
    condition = expected["condition"]
    receiver = expected["receiver_alias"]
    schedule_matches = all(control.get(field) == expected[field]
                           for field in method.SCHEDULE_FIELDS)
    valid_base = (
        control.get("schema") == "sdr8266-raw32-q-transfer-source-control/2" and
        schedule_matches and
        control.get("source_alias") == "B" and
        str(control.get("receiver_usb_identity_sha256", "")).upper() ==
        expected_identities[receiver] and
        str(control.get("source_usb_identity_sha256", "")).upper() ==
        expected_identities["B"] and
        _source_info_passes(control.get("initial_info")) and
        _source_info_passes(control.get("final_info")) and
        control.get("initial_radio_off_verified") is True and
        control.get("radio_off_verified") is True and
        control.get("source_event_passed") is True and
        control.get("cross_device_sync_sent") is False and
        control.get("result") == "PASS"
    )
    if not valid_base:
        return "FAIL", {"result": "FAIL", "schedule_identity_and_safe_off": valid_base}

    if condition == "source-off":
        verified = control.get("arm_verified")
        passed = (control.get("arm_command_sent") is False and
                  (verified is None or verified is False) and
                  control.get("arm_command") is None and
                  control.get("arm_response") is None and
                  control.get("arm_response_capture") is None and
                  all(control.get(key) is None for key in (
                      "arm_command_write_start_monotonic_ns",
                      "arm_command_write_complete_monotonic_ns",
                      "arm_response_received_monotonic_ns")) and
                  control.get("start_command_sent") is False and
                  control.get("source_off_no_tx_command_gate") == "PASS")
        return ("PASS" if passed else "FAIL"), {
            "no_arm_or_start": passed,
            "source_event_passed": True,
            "radio_off_verified": True,
        }

    if condition == "arm-only":
        stop, stop_wire_matches = _stop_response(control)
        passed = (
            control.get("arm_command_sent") is True and
            _arm_ack_passes(control) and
            control.get("start_command_sent") is False and
            control.get("arm_only_no_start_gate") == "PASS" and
            stop_wire_matches and
            control.get("shutdown_checks_passed") is True and
            stop.get("previous_active") == "0" and
            stop.get("reason") == "emergency-stop"
        )
        return ("PASS" if passed else "FAIL"), {
            "arm_gate_off_acknowledged": _arm_ack_passes(control),
            "no_start": control.get("start_command_sent") is False,
            "stop_previous_active_zero": stop.get("previous_active") == "0",
            "stop_wire_matches_parsed_fields": stop_wire_matches,
            "shutdown_readbacks": passed,
            "radio_off_verified": True,
            "rf_output_measured": False,
        }

    try:
        parsed_trace = parse_toneburst_timing_line(
            control.get("timing_trace_wire_line"))
        trace_wire_matches = control.get("timing_trace") == parsed_trace
    except (TypeError, ValueError):
        parsed_trace = {}
        trace_wire_matches = False
    start_ns = control.get("start_command_write_start_monotonic_ns")
    start_complete_ns = control.get("start_command_write_complete_monotonic_ns")
    bankstart_ns = control.get("receiver_bankstart_line_received_monotonic_ns")
    ack_ns = control.get("gate_on_readback_ack_received_monotonic_ns")
    timestamps_valid = all(
        isinstance(value, int) and not isinstance(value, bool) and value >= 0
        for value in (bankstart_ns, start_ns, start_complete_ns, ack_ns))
    start_delay_ms = ((start_ns - bankstart_ns) / 1_000_000.0
                      if timestamps_valid else None)
    ack_delay_ms = ((ack_ns - bankstart_ns) / 1_000_000.0
                    if timestamps_valid else None)
    stop, stop_wire_matches = _stop_response(control)
    trace = parsed_trace
    trace_passed = (
        trace_wire_matches and
        isinstance(trace, dict) and
        trace.get("trace_integrity") == "PASS" and
        trace.get("trace_completion") == "COMPLETE" and
        trace.get("radio_off_result") == "PASS" and
        trace.get("edge_count") == 8 and
        trace.get("edge_brackets_available") is True and
        isinstance(trace.get("max_lateness_us"), int) and
        not isinstance(trace.get("max_lateness_us"), bool) and
        trace.get("max_lateness_us") >= 0 and
        trace.get("max_lateness_us") <= MAX_TRACE_LATENESS_US and
        trace.get("rf_edge_measured") is False and
        trace.get("rf_power_or_frequency_calibrated") is False and
        stop_wire_matches and
        stop.get("reason") == "pattern-complete" and
        stop.get("previous_active") == "1" and
        stop.get("tx_mode") == "toneburst" and
        control.get("shutdown_checks_passed") is True
    )
    passed = (
        control.get("arm_command_sent") is True and
        _arm_ack_passes(control) and
        control.get("start_command_sent") is True and
        control.get("start_command") == "TX START" and
        control.get("pre_gate_start_ack") ==
            "TX_BURST_ACK profile=4x10ms gate=off" and
        control.get("gate_on_readback_response") ==
            "TX_BURST_STARTED profile=4x10ms gate_on_readback=1" and
        start_delay_ms is not None and start_delay_ms >= MIN_START_AFTER_BANKSTART_MS and
        start_complete_ns >= start_ns and ack_ns >= start_complete_ns and
        ack_delay_ms is not None and 0.0 <= ack_delay_ms <= MAX_BANKSTART_TO_GATE_ACK_MS and
        control.get("gate_on_readback_acknowledged") is True and
        control.get("host_bankstart_to_gate_ack_ms") == ack_delay_ms and
        control.get("host_bankstart_to_gate_ack_gate") == "PASS" and
        control.get("source_started_after_receiver_bankstart") is True and
        control.get("timing_trace_passed") is True and trace_passed
    )
    return ("PASS" if passed else "FAIL"), {
        "arm_gate_off_acknowledged": _arm_ack_passes(control),
        "start_delay_after_bankstart_ms": start_delay_ms,
        "start_delay_gate": start_delay_ms is not None and start_delay_ms >= MIN_START_AFTER_BANKSTART_MS,
        "gate_readback_ack_delay_after_bankstart_ms": ack_delay_ms,
        "ack_deadline_gate": ack_delay_ms is not None and
                             0.0 <= ack_delay_ms <= MAX_BANKSTART_TO_GATE_ACK_MS,
        "pattern_complete_stop": stop.get("reason") == "pattern-complete",
        "stop_wire_matches_parsed_fields": stop_wire_matches,
        "complete_eight_edge_trace": trace_passed,
        "radio_off_verified": control.get("radio_off_verified") is True,
        "rf_edge_measured": False,
        "rf_output_measured": False,
    }


def analyze(plan_path: Path, run_path: Path) -> dict[str, Any]:
    plan_path = _path(plan_path, "preregistration")
    run_path = _path(run_path, "run receipt")
    plan = _read_json(plan_path)
    run = _read_json(run_path)
    plan_hash = _sha256(plan_path)
    if plan.get("schema") != PLAN_SCHEMA or plan.get("result") != "NOT-RUN":
        raise ValueError("analysis requires the immutable NOT-RUN q-transfer plan")
    if plan.get("implementation_file_sha256_semantics") != IMPLEMENTATION_HASH_SEMANTICS:
        raise ValueError("plan does not declare normalized UTF-8/LF implementation source hashes")
    if run.get("schema") != RUN_SCHEMA:
        raise ValueError("unsupported q-transfer run receipt")
    if (run.get("preregistration_sha256") != plan_hash or
            run.get("preregistration_file") != plan_path.relative_to(ROOT).as_posix()):
        raise ValueError("run receipt is not bound to this exact preregistration")
    outputs = plan.get("outputs", {})
    if outputs.get("run") != run_path.relative_to(ROOT).as_posix():
        raise ValueError("run receipt path differs from the frozen output path")
    _path(outputs.get("analysis", ""), "frozen analysis output")
    seed = plan.get("schedule_seed")
    method.validate_schedule(plan.get("schedule"), seed)
    if run.get("schedule_seed") != seed or run.get("schedule") != plan.get("schedule"):
        raise ValueError("run schedule differs from the frozen method schedule")
    run_root = run_path.parent

    schedule = plan["schedule"]
    scheduled = {row["sequence"]: row for row in schedule}
    expected_identities = {
        alias: str(plan.get("boards", {}).get(alias, {}).get("usb_identity_sha256", "")).upper()
        for alias in "ABC"
    }
    if any(len(value) != 64 for value in expected_identities.values()):
        raise ValueError("plan does not bind all three device identities")
    installation_gate, installation_details = _verify_installation(plan, run, run_root)
    banks = run.get("banks")
    if not isinstance(banks, list) or len(banks) > 24:
        raise ValueError("run banks must be a bounded list of at most 24 cells")
    execution_rows: list[dict[str, Any]] = []
    attempted: dict[int, dict[str, Any]] = {}
    failed_sequences: list[int] = []
    for item in banks:
        if not isinstance(item, dict):
            raise ValueError("each run bank record must be an object")
        sequence = item.get("sequence")
        if not isinstance(sequence, int) or isinstance(sequence, bool) or sequence not in scheduled:
            raise ValueError("run bank has an invalid sequence")
        if sequence in attempted or sequence != len(attempted) + 1:
            raise ValueError("run bank execution must be a unique contiguous schedule prefix")
        if not _same_schedule_fields(item, scheduled[sequence]):
            raise ValueError(f"run bank {sequence} differs from its frozen schedule row")
        attempted[sequence] = item
        if item.get("result") != "PASS":
            failed_sequences.append(sequence)
        execution_rows.append({
            "sequence": sequence,
            "result": item.get("result"),
            "capture_result": item.get("capture_result"),
            "source_control_result": item.get("source_control_result"),
        })
    first_failure_policy = (
        not failed_sequences or failed_sequences == [max(attempted)]
    )
    if run.get("result") == "PASS":
        first_failure_policy = first_failure_policy and len(banks) == 24 and not failed_sequences

    acquisition_rows = run.get("acquisition_results", [])
    if not isinstance(acquisition_rows, list) or len(acquisition_rows) > 24:
        raise ValueError("acquisition_results must be a bounded list")
    acquisition_by_seq: dict[int, dict[str, Any]] = {}
    acquisition_details: list[dict[str, Any]] = []
    acquisition_error = False
    for row in acquisition_rows:
        if not isinstance(row, dict):
            acquisition_error = True
            continue
        sequence = row.get("sequence")
        if (not isinstance(sequence, int) or isinstance(sequence, bool) or
                sequence not in scheduled or sequence in acquisition_by_seq or
                sequence not in attempted or not _same_schedule_fields(row, scheduled[sequence]) or
                attempted[sequence].get("capture_result") != "PASS"):
            acquisition_error = True
            continue
        try:
            artifacts = _verify_artifact_set(run_root, row.get("artifacts"), sequence)
            bank = raw32_bank_q.analyze_bank(
                artifacts["payload"], artifacts["bank_receipt"], artifacts["metadata"])
            q_value = bank.get("metric", {}).get("full_bank_q")
            frozen_receiver = plan.get("profiles", {}).get("receiver", {})
            receiver_target = TARGET_PROFILES[scheduled[sequence]["receiver_alias"]]
            bank_profile = bank.get("bank", {})
            bank_receipt = _read_json(artifacts["bank_receipt"])
            receiver_info = bank_receipt.get("initial_info", {})
            try:
                init_fields = _parse_fields(bank_receipt.get("init"), "INIT ok ")
            except ValueError:
                init_fields = {}
            exact_bank_profile = (
                frozen_receiver.get("firmware") == receiver_target["firmware"] and
                frozen_receiver.get("version") == receiver_target["version"] and
                frozen_receiver.get("cpu_mhz") == receiver_target["cpu_mhz"] and
                receiver_info.get("firmware") == receiver_target["firmware"] and
                receiver_info.get("version") == receiver_target["version"] and
                receiver_info.get("chip") == receiver_target["chip"] and
                receiver_info.get("cpu_mhz") == receiver_target["cpu_mhz"] and
                receiver_info.get("flash_bytes") == 4_194_304 and
                receiver_info.get("serial_baud") == 115200 and
                receiver_info.get("map_safe") is True and
                receiver_info.get("rx_pll_offset_units") == 0 and
                receiver_info.get("raw32_bank_capable") is True and
                receiver_info.get("raw32_bank_rows") == 32 and
                receiver_info.get("raw32_bank_samples_per_row") == 64 and
                receiver_info.get("raw32_bank_time_sync") is True and
                init_fields.get("channel") == "1" and
                init_fields.get("rx_pll_offset_units") == "0" and
                init_fields.get("pll_offset_readback") == "false" and
                bank_profile.get("firmware_version") == frozen_receiver.get("version") and
                bank_profile.get("rows") == 32 and
                bank_profile.get("samples_per_row") == 64 and
                bank_profile.get("total_samples") == method.SAMPLES_PER_BANK and
                bank_profile.get("period_us") == frozen_receiver.get("row_period_us")
            )
            if (bank.get("result") != "PASS" or row.get("sample_count") != method.SAMPLES_PER_BANK or
                    not exact_bank_profile or
                    row.get("q_rms") != q_value or
                    attempted[sequence].get("q_rms") != q_value):
                raise ValueError(
                    "recorded q, sample count, or exact BANK32 target profile differs "
                    "from independent full-bank replay")
            attempted_artifacts = attempted[sequence].get("artifacts", {})
            if attempted_artifacts.get("source_control") != row["artifacts"].get("source_control"):
                raise ValueError("acquisition and attempted-row source-control bindings differ")
            acquisition_by_seq[sequence] = {**row, "q_rms": q_value}
            acquisition_details.append({
                "sequence": sequence, "result": "PASS", "sample_count": method.SAMPLES_PER_BANK,
                "q_rms": q_value, "payload_sha256": bank["inputs"]["payload_sha256"],
                "metadata_sha256": bank["inputs"]["metadata_sha256"],
                "bank_receipt_sha256": bank["inputs"]["bank_sidecar_sha256"],
                "independent_tx021_agreement": bank["metric"]["independent_reference"]["agreement"],
            })
        except Exception as exc:
            acquisition_error = True
            acquisition_details.append({
                "sequence": sequence, "result": "FAIL",
                "error": {"type": type(exc).__name__, "message": str(exc)},
            })
    for sequence, item in attempted.items():
        if item.get("capture_result") == "PASS" and sequence not in acquisition_by_seq:
            acquisition_error = True
        if item.get("capture_result") != "PASS":
            acquisition_error = True
    if acquisition_error:
        acquisition_integrity = "FAIL"
    elif len(acquisition_by_seq) == 24 and len(attempted) == 24:
        acquisition_integrity = "PASS"
    else:
        acquisition_integrity = "INCOMPLETE"

    source_control_rows: list[dict[str, Any]] = []
    source_error = False
    active_start_count = 0
    for sequence, item in attempted.items():
        try:
            filename = item.get("source_control_file")
            if not isinstance(filename, str) or Path(filename).name != filename:
                raise ValueError("source-control filename is missing or unsafe")
            control_path = _path(run_root / filename, f"bank {sequence} source control")
            expected = scheduled[sequence]
            artifact_binding = item.get("artifacts", {}).get("source_control")
            if (not isinstance(artifact_binding, dict) or
                    artifact_binding.get("file") != filename or
                    _sha256(control_path) != artifact_binding.get("sha256") or
                    control_path.stat().st_size != artifact_binding.get("bytes")):
                raise ValueError("source-control file differs from its scheduled artifact binding")
            source_result, details = _verify_source_control(
                control_path, expected, expected_identities)
            control = _read_json(control_path)
            if control.get("start_command_sent") is True:
                active_start_count += 1
            if item.get("source_control_result") != source_result:
                source_result = "FAIL"
                details["run_receipt_agreement"] = False
            source_control_rows.append({"sequence": sequence, "result": source_result,
                                        "condition": expected["condition"], **details})
            if source_result != "PASS":
                source_error = True
        except Exception as exc:
            source_error = True
            source_control_rows.append({
                "sequence": sequence, "result": "FAIL",
                "error": {"type": type(exc).__name__, "message": str(exc)},
            })
    if active_start_count > MAX_ACTIVE_EVENTS:
        source_error = True
    commanded_gate_on_ms = active_start_count * 40
    if commanded_gate_on_ms > MAX_TOTAL_GATE_ON_MS:
        source_error = True
    if source_error:
        source_control_gate = "FAIL"
    elif len(source_control_rows) == 24:
        source_control_gate = "PASS"
    else:
        source_control_gate = "INCOMPLETE"

    eligible: list[dict[str, Any]] = []
    source_pass_sequences = {row["sequence"] for row in source_control_rows
                             if row.get("result") == "PASS"}
    for sequence, row in acquisition_by_seq.items():
        if sequence in source_pass_sequences:
            eligible.append({field: scheduled[sequence][field]
                             for field in method.SCHEDULE_FIELDS} |
                            {"sample_count": method.SAMPLES_PER_BANK,
                             "q_rms": row["q_rms"]})
    measurement = method.analyze_run(plan, {"bank_results": eligible})

    if not first_failure_policy:
        execution_gate = "FAIL"
    elif len(banks) == 24 and not failed_sequences and run.get("result") == "PASS":
        execution_gate = "PASS"
    elif banks:
        execution_gate = "INCOMPLETE"
    else:
        execution_gate = "NOT-RUN"

    restoration_gate = _verify_restoration_and_postflight(
        plan, run, run_root, expected_identities)

    gate_values = [installation_gate, acquisition_integrity, source_control_gate,
                   measurement["q_transfer_gate"], execution_gate, restoration_gate]
    overall = ("FAIL" if "FAIL" in gate_values else
               "PASS" if all(value == "PASS" for value in gate_values) else "INCOMPLETE")
    return {
        "schema": ANALYSIS_SCHEMA,
        "result": overall,
        "scientific_disposition": measurement["q_transfer_gate"],
        "run_result": run.get("result"),
        "preregistration_file": plan_path.relative_to(ROOT).as_posix(),
        "preregistration_sha256": plan_hash,
        "run_file": run_path.relative_to(ROOT).as_posix(),
        "run_sha256": _sha256(run_path),
        "gates": {
            "target_installation_and_readback": installation_gate,
            "execution_first_failure_policy": execution_gate,
            "acquisition_integrity": acquisition_integrity,
            "source_control": source_control_gate,
            "whole_bank_q_transfer": measurement["q_transfer_gate"],
            "restoration_and_all_board_radio_off": restoration_gate,
            "cross_device_clock_map": "NOT-REQUIRED",
        },
        "counts": {
            "scheduled_banks": 24, "attempted_banks": len(banks),
            "independently_validated_banks": len(acquisition_by_seq),
            "q_eligible_banks": len(eligible), "active_start_commands": active_start_count,
            "commanded_gate_on_upper_bound_ms": commanded_gate_on_ms,
            "commanded_gate_on_cap_ms": MAX_TOTAL_GATE_ON_MS,
        },
        "execution": {
            "first_failure_policy_passed": first_failure_policy,
            "failed_sequences": failed_sequences,
            "attempted_rows": execution_rows,
        },
        "acquisition_integrity": {
            "result": acquisition_integrity,
            "independent_bank_replays": acquisition_details,
            "scope": "BANK32 sidecar, metadata, payload, marker, CRC, guard, lease, timing, and final receiver-off validation",
        },
        "source_control": {
            "result": source_control_gate,
            "per_bank": source_control_rows,
            "cross_device_sync_sent": False,
            "interpretation": (
                "firmware state and CPU-side register-readback telemetry; not an RF edge, "
                "independent RF measurement, or calibrated output level"),
        },
        "target_installation": installation_details,
        "q_transfer": measurement,
        "limitations": [
            "q is the fixed TX021 signed-10 metric over each complete 2,048-word RAW32 bank only.",
            "The q threshold is not applied to rows, windows, or pooled receivers.",
            "A pass supports only whole-bank transfer under this bounded protocol.",
            "The result does not establish row-to-RF timing, sample meaning, RF amplitude, or sample rate.",
            "Firmware CPU timing and gate-register readback are not RF-edge measurements.",
        ],
    }


def _verify_restoration_and_postflight(
    plan: dict[str, Any], run: dict[str, Any], run_root: Path,
    expected_identities: dict[str, str],
) -> str:
    result = run.get("restoration_result")
    if result == "NOT-REQUIRED_NO_FLASH_ATTEMPT":
        return "NOT-RUN"
    if result is None:
        return "INCOMPLETE"
    outputs = plan.get("outputs", {})
    expected_restore_path = outputs.get("restoration")
    restore_name = run.get("restoration_file")
    restore_hash = run.get("restoration_sha256")
    if restore_name != expected_restore_path or not isinstance(restore_hash, str):
        return "FAIL"
    restoration_path = _path(run_root / Path(restore_name).name, "restoration receipt")
    if not restoration_path.is_file() or _sha256(restoration_path) != restore_hash:
        return "FAIL"
    restoration = _read_json(restoration_path)
    restored = restoration.get("restored", {})
    final_off = restoration.get("final_safe_off", {})
    if (restoration.get("result") != "PASS" or
            restoration.get("all_restored") is not True or
            restoration.get("all_board_radio_off") is not True or
            set(restored) != set("ABC") or set(final_off) != set("ABC") or
            run.get("all_restored") is not True or
            run.get("all_restored_radios_off") is not True):
        return "FAIL"
    for alias in "ABC":
        item = restored[alias]
        expected_artifact = plan.get("artifacts", {}).get(f"restore_{alias}", {})
        image = item.get("image", {}) if isinstance(item, dict) else {}
        if (item.get("result") != "PASS" or
                image.get("image_sha256") != expected_artifact.get("image_sha256") or
                final_off[alias].get("result") != "PASS"):
            return "FAIL"

    postflight = run.get("postflight", {})
    if run.get("postflight_result") != "PASS" or not isinstance(postflight, dict):
        return "FAIL"
    expected_collection = (
        str(outputs.get("postflight_dir", "")).rstrip("/") + "/collection.json")
    collection_name = postflight.get("collection_file")
    if collection_name != expected_collection:
        return "FAIL"
    collection_path = _path(run_root / "postflight" / "collection.json", "postflight collection")
    if (not collection_path.is_file() or
            _sha256(collection_path) != postflight.get("collection_sha256")):
        return "FAIL"
    collection = _read_json(collection_path)
    identities = collection.get("usb_identity_sha256_by_alias", {})
    safe_off = collection.get("preflight_safe_off", {})
    normalized_identities = {alias: str(identities.get(alias, "")).upper()
                             for alias in "ABC"}
    if (collection.get("result") != "PASS" or
            collection.get("preflight_profiles_passed") is not True or
            collection.get("all_devices_radio_off_verified") is not True or
            normalized_identities != expected_identities or set(safe_off) != set("ABC") or
            postflight.get("identity_match") is not True or
            postflight.get("profiles_and_safe_off_passed") is not True or
            postflight.get("all_devices_radio_off_verified") is not True):
        return "FAIL"
    ports = collection.get("selected_ports", {})
    receipts = collection.get("receipts", {})
    boards = plan.get("boards", {})
    for alias in "ABC":
        receipt_name = receipts.get(alias)
        if not isinstance(receipt_name, str) or Path(receipt_name).name != receipt_name:
            return "FAIL"
        receipt_path = _path(collection_path.parent / receipt_name,
                             f"postflight Board {alias} receipt")
        if not receipt_path.is_file():
            return "FAIL"
        receipt = _read_json(receipt_path)
        profile = boards.get(alias, {}).get("restore_profile", {})
        info = receipt.get("firmware", {})
        off = safe_off.get(alias, {})
        if (receipt.get("result") != "PASS" or
                receipt.get("device_alias") != f"Board {alias}" or
                receipt.get("port") != ports.get(alias) or
                str(receipt.get("usb_identity_sha256", "")).upper() != expected_identities[alias] or
                info.get("firmware") != profile.get("firmware") or
                info.get("version") != profile.get("version") or
                info.get("cpu_mhz") != profile.get("cpu_mhz") or
                receipt.get("host_serial", {}).get("baud") != profile.get("baud") or
                info.get("radio") != "off" or off.get("result") != "PASS" or
                off.get("radio_off_verified") is not True or
                str(off.get("usb_identity_sha256", "")).upper() != expected_identities[alias]):
            return "FAIL"
    return "PASS"


def _validate_output_path(plan_path: Path, plan: dict[str, Any], output_path: Path) -> Path:
    output = _path(output_path, "analysis output")
    frozen = _path(plan.get("outputs", {}).get("analysis", ""), "frozen analysis output")
    if output != frozen or frozen.parent != plan_path.parent:
        raise ValueError("analysis output must use the exact path frozen in the plan")
    return output


def _validate_supplemental_output_path(
    plan_path: Path, plan: dict[str, Any], output_path: Path,
) -> Path:
    """Permit one distinct post-run correction beside the immutable report.

    The frozen analysis output is preserved. A supplemental correction is
    explicitly named and may only be written after that primary report exists.
    """
    output = _path(output_path, "supplemental analysis output")
    frozen = _path(plan.get("outputs", {}).get("analysis", ""), "frozen analysis output")
    if (output.parent != frozen.parent or output.name != "analysis-corrected.json" or
            frozen.parent != plan_path.parent):
        raise ValueError(
            "supplemental analysis must be analysis-corrected.json beside the frozen report")
    if not frozen.is_file():
        raise ValueError("supplemental analysis requires the preserved frozen analysis report")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    output_args = parser.add_mutually_exclusive_group(required=True)
    output_args.add_argument("--output", type=Path)
    output_args.add_argument(
        "--supplemental-output", type=Path,
        help="write analysis-corrected.json beside the preserved frozen report",
    )
    args = parser.parse_args()
    result = analyze(args.plan, args.run)
    plan_path = _path(args.plan, "preregistration")
    plan = _read_json(plan_path)
    if args.supplemental_output is None:
        assert args.output is not None
        output = _validate_output_path(plan_path, plan, args.output)
    else:
        output = _validate_supplemental_output_path(
            plan_path, plan, args.supplemental_output)
        primary = _path(plan.get("outputs", {}).get("analysis", ""),
                        "frozen analysis output")
        result["supplemental_analysis"] = {
            "role": "POST-RUN ANALYSIS CORRECTION; preserves the original frozen report",
            "primary_report": primary.relative_to(ROOT).as_posix(),
            "primary_report_sha256": _sha256(primary),
            "center_field_correction": (
                "BANK32-0.1.1 reportIdentity() omits center_mhz; receiver safe-off "
                "validation relies on radio=off, channel=0, and rx_pll_offset_units=0. "
                "An explicit nonzero center_mhz still fails."),
            "method_or_threshold_changed": False,
            "analyzer_file": Path(__file__).resolve().relative_to(ROOT).as_posix(),
            "analyzer_sha256_normalized_lf": sha256_text_lf(Path(__file__)),
            "repository_head": subprocess.run(
                ["git", "rev-parse", "HEAD"], cwd=ROOT, check=True,
                capture_output=True, text=True).stdout.strip(),
        }
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"result": result["result"],
                      "scientific_disposition": result["scientific_disposition"],
                      "gates": result["gates"], "output": output.relative_to(ROOT).as_posix()},
                     indent=2, sort_keys=True))
    return 0 if result["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
