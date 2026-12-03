"""Fixed protocol interpretation for the single-event TX ARM byte probe."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .serial_byte_capture import SerialLineCapture


ARM_COMMAND = b"TX ARM LOW_POWER_ISM_2412\n"
ESTOP_COMMAND = b"TX ESTOP\n"
FORBIDDEN_START_COMMAND = b"TX START\n"
TARGET_FIRMWARE = "sdr8266-tx-fixed-2412"
TARGET_VERSION = "0.1.24"
RESTORE_VERSION = "0.1.18"
PLAN_SCHEMA = "sdr8266-raw32-tx-arm-probe-plan/1"
RUN_SCHEMA = "sdr8266-raw32-tx-arm-probe-run/1"
ANALYSIS_SCHEMA = "sdr8266-raw32-tx-arm-probe-analysis/1"
REFERENCE_PLAN = "evidence/physical/raw32-q-transfer-20261202/run-20261202T0138Z/preregistration.json"
REFERENCE_PLAN_SHA256 = "623083BF8F1BD7D3319ED5CA8507F6A0761A77E60FDEC29DF6644D3AC5CB48F5"
IMPLEMENTATION_FILES = (
    "python/sdr8266/raw32_tx_arm_probe.py",
    "python/sdr8266/__init__.py",
    "python/sdr8266/serial_byte_capture.py",
    "python/sdr8266/build_provenance.py",
    "python/sdr8266/raw32_pulse_envelope.py",
    "python/sdr8266/rawburst_capture.py",
    "python/sdr8266/rawburst.py",
    "python/sdr8266/rawburst_gates.py",
    "python/sdr8266/rawburst_bank.py",
    "python/sdr8266/rawburst018.py",
    "python/sdr8266/rxwire.py",
    "python/sdr8266/duplex_clock_alignment.py",
    "python/sdr8266/tx_burst_timing.py",
    "python/sdr8266/serialbench.py",
    "python/sdr8266/txcontrol.py",
    "python/sdr8266/artifacts.py",
    "python/sdr8266/formats.py",
    "python/sdr8266/ask.py",
    "python/sdr8266/pilot.py",
    "python/sdr8266/protocol.py",
    "tools/prepare_raw32_preflight.py",
    "tools/freeze_raw32_bank_smoke.py",
    "tools/run_raw32_bank_smoke.py",
    "tools/preregister_raw32_tx_arm_probe.py",
    "tools/run_raw32_tx_arm_probe.py",
    "tools/analyze_raw32_tx_arm_probe.py",
    "tests/test_raw32_tx_arm_probe.py",
    "tests/test_serial_byte_capture.py",
)
ROOT = Path(__file__).resolve().parents[2]
OPERATOR_CONFIRMATION = "RUN-ONE-ARM-ACK-PROBE"
MAX_PREFLIGHT_AGE_S = 30 * 60
SERIAL_CONNECT_TIMEOUT_S = 0.25
ARM_RESPONSE_TIMEOUT_S = 1.0
ARM_CAPTURE_PORT_TIMEOUT_S = 1.0
ARM_RESPONSE_MAX_BYTES = 512
HISTORICAL_PARTIAL_ARM_PREFIX = b"TX_ARMED channel=1 center_mhz=24"
STOP_RESPONSE_TIMEOUT_S = 2.0
STOP_CAPTURE_PORT_TIMEOUT_S = 2.0
STOP_RESPONSE_MAX_BYTES = 1024
INFO_RESPONSE_TIMEOUT_S = 2.0
INFO_CAPTURE_PORT_TIMEOUT_S = 2.0
INFO_RESPONSE_MAX_BYTES = 2048
PRIOR_HOST_READ_TIMEOUT_S = 0.25
CAPTURE_DEADLINE_OVERRUN_TOLERANCE_NS = 10_000_000
SAFE_OFF_HELPER_ESTOP_MAX_WRITES = 2
POSTFLIGHT_ESTOP_MAX_WRITES = 2
ARM_ACK_FIELDS = {
    "channel": "1",
    "center_mhz": "2412",
    "tone_k": "0",
    "ask": "63",
    "apwr_code": "32",
    "arm_ms": "5000",
    "radio": "armed",
    "tx_clock_disable_issued": "1",
    "arm_tone_gate_off_readback": "1",
}
STOP_SAFE_FIELDS = {
    "radio": "off",
    "reason": "emergency-stop",
    "previous_active": "0",
    "previous_gate_active": "0",
    "tx_mode": "none",
    "shutdown_checks_passed": "1",
    "gate_off_readback": "1",
    "pbus_teardown_ok": "1",
    "manual_mode_off_readback": "1",
    "wifi_off_readback": "1",
    "tx_clock_disable_issued": "1",
    "tx_clock_readback": "false",
}


def procedure_manifest() -> dict[str, Any]:
    """Canonical, fully bounded procedure frozen into the plan."""
    return {
        "source_alias": "B",
        "target_firmware": TARGET_FIRMWARE,
        "target_version": TARGET_VERSION,
        "serial_connect_timeout_s": SERIAL_CONNECT_TIMEOUT_S,
        "prior_host_read_timeout_s": PRIOR_HOST_READ_TIMEOUT_S,
        "prior_host_timeout_scope": (
            "per read call; the previous prefix reader had a longer outer deadline "
            "but returned as soon as a partial line matched its prefix"),
        "serial_read_mode": (
            "read currently available bytes as bounded chunks using in_waiting; "
            "fall back to read(1) when no bytes are queued; preserve line suffixes"),
        "serial_timing_basis": (
            "host read-call start/completion brackets; a chunk can contain multiple "
            "bytes and does not provide individual byte arrival timestamps; completion "
            "of the first nonempty chunk is only an upper bound on host observation"),
        "historical_prefix_timing_interpretation": (
            "Report the first serial read after the historical prefix and the first "
            "nonempty serial read separately. Only the duration of that first nonempty "
            "read can exceed the prior per-read timeout. If prefix and remainder share "
            "a chunk, later reads are not evidence of their inter-byte delay"),
        "historical_partial_arm_prefix_hex": HISTORICAL_PARTIAL_ARM_PREFIX.hex().upper(),
        "pre_arm_info_command_ascii": "INFO\n",
        "pre_arm_info_command_max_count": 1,
        "pre_arm_info_trailing_bytes": (
            "must be drained; both pushback bytes and current serial-driver queued bytes "
            "must be zero after INFO and at the instantaneous pre-write check"),
        "arm_command_ascii": ARM_COMMAND.decode("ascii"),
        "arm_command_intent_max_count": 1,
        "arm_command_max_count": 1,
        "pre_arm_queue_check_scope": (
            "instantaneous check after the durable command-write intent checkpoint and "
            "immediately before the UART write; "
            "does not cover bytes arriving after the check"),
        "arm_command_count_semantics": (
            "UART write attempts only; durable intent is recorded separately, and full "
            "transmission requires the bytes_written field to equal bytes_requested"),
        "arm_write_interruption_semantics": (
            "if the process or USB link fails around ser.write before the completed write "
            "receipt is persisted, delivery is ambiguous; restore and reverify before any retry"),
        "arm_response_timeout_s": ARM_RESPONSE_TIMEOUT_S,
        "arm_capture_port_timeout_s": ARM_CAPTURE_PORT_TIMEOUT_S,
        "arm_response_max_bytes": ARM_RESPONSE_MAX_BYTES,
        "arm_ack_extra_fields_policy": (
            "The required fixed-profile fields must all match. Additional unique key=value "
            "diagnostic fields are retained in the exact raw line and do not change the "
            "classification; duplicate keys or malformed tokens are rejected."),
        "capture_deadline_overrun_tolerance_ns": CAPTURE_DEADLINE_OVERRUN_TOLERANCE_NS,
        "start_command_max_count": 0,
        "forbidden_command_ascii": FORBIDDEN_START_COMMAND.decode("ascii"),
        "normal_stop_command_ascii": ESTOP_COMMAND.decode("ascii"),
        "normal_stop_max_count": 1,
        "stop_response_timeout_s": STOP_RESPONSE_TIMEOUT_S,
        "stop_capture_port_timeout_s": STOP_CAPTURE_PORT_TIMEOUT_S,
        "stop_response_max_bytes": STOP_RESPONSE_MAX_BYTES,
        "post_stop_info_command_ascii": "INFO\n",
        "post_stop_info_command_max_count": 1,
        "post_stop_info_trailing_bytes": (
            "must be drained; both pushback bytes and current serial-driver queued bytes "
            "must be zero at the instantaneous safe-off check"),
        "info_response_timeout_s": INFO_RESPONSE_TIMEOUT_S,
        "info_capture_port_timeout_s": INFO_CAPTURE_PORT_TIMEOUT_S,
        "info_response_max_bytes": INFO_RESPONSE_MAX_BYTES,
        "safe_off_estop_write_caps": {
            "post_install_target_check": SAFE_OFF_HELPER_ESTOP_MAX_WRITES,
            "optional_post_probe_recovery": SAFE_OFF_HELPER_ESTOP_MAX_WRITES,
            "pre_restore_guard": SAFE_OFF_HELPER_ESTOP_MAX_WRITES,
            "all_board_postflight_board_b": POSTFLIGHT_ESTOP_MAX_WRITES,
        },
        "initial_run_board_b_estop_write_max_count": (
            1 + SAFE_OFF_HELPER_ESTOP_MAX_WRITES +
            SAFE_OFF_HELPER_ESTOP_MAX_WRITES +
            SAFE_OFF_HELPER_ESTOP_MAX_WRITES + POSTFLIGHT_ESTOP_MAX_WRITES),
        "manual_recovery_attempt_board_b_estop_write_max_count": (
            SAFE_OFF_HELPER_ESTOP_MAX_WRITES + POSTFLIGHT_ESTOP_MAX_WRITES),
        "manual_recovery_attempts": (
            "Append-only explicit restore invocations are permitted after a failed or "
            "interrupted restore. Each attempt is independently bounded by the guard "
            "and postflight ESTOP caps; no ARM or START is sent by restore."),
        "safe_off_helper_call_maxima": {
            "post_install_target_check": 1,
            "optional_post_probe_recovery": 1,
            "pre_restore_guard": 1,
            "all_board_postflight": 1,
        },
        "arm_probe_retries_or_replacements": "NOT-ALLOWED; at most one ARM in the initial run",
        "tx_start_or_rf_burst": "NOT-ALLOWED",
        "arm_condition_rf_interpretation": (
            "ARM prepares the PHY with the tone gate reported off; this is not a "
            "radio-off or verified-zero-RF condition, and incidental behavior is not measured"),
    }


def _line_bytes(capture: SerialLineCapture) -> bytes | None:
    if capture.terminator is None or capture.completion_reason != "terminator":
        return None
    if capture.terminator == "CRLF":
        return capture.data[:-2]
    return capture.data[:-1]


def parse_fields(line: str, prefix: str) -> dict[str, str]:
    if not isinstance(line, str) or not line.startswith(prefix):
        raise ValueError(f"response does not begin with {prefix.strip()}")
    fields: dict[str, str] = {}
    for token in line[len(prefix):].split():
        if token.count("=") != 1:
            raise ValueError("malformed key=value response field")
        key, value = token.split("=", 1)
        if not key or not value or key in fields:
            raise ValueError("empty or duplicate response field")
        fields[key] = value
    return fields


def classify_arm_capture(capture: SerialLineCapture) -> dict[str, Any]:
    """Classify one exact capture without trimming away line-ending evidence."""
    if capture.trailing_bytes:
        return {
            "classification": "COMPLETE_UNEXPECTED_OR_MALFORMED",
            "complete_line": capture.complete_line,
            "terminator": capture.terminator,
            "completion_reason": capture.completion_reason,
            "raw_bytes_hex": capture.data.hex().upper(),
            "raw_bytes_length": len(capture.data),
            "trailing_bytes_hex": capture.trailing_bytes.hex().upper(),
            "fields": None,
            "parse_error": "unexpected bytes followed the first ARM response line",
        }
    body = _line_bytes(capture)
    if body is None:
        if capture.completion_reason == "max-bytes":
            classification = "OVER_LIMIT"
        elif capture.data:
            classification = "TRUNCATED"
        else:
            classification = "EMPTY_TIMEOUT"
        return {
            "classification": classification,
            "complete_line": False,
            "terminator": capture.terminator,
            "completion_reason": capture.completion_reason,
            "raw_bytes_hex": capture.data.hex().upper(),
            "raw_bytes_length": len(capture.data),
            "fields": None,
        }
    try:
        line = body.decode("ascii", errors="strict")
    except UnicodeDecodeError:
        return {
            "classification": "COMPLETE_NON_ASCII",
            "complete_line": True,
            "terminator": capture.terminator,
            "completion_reason": capture.completion_reason,
            "raw_bytes_hex": capture.data.hex().upper(),
            "raw_bytes_length": len(capture.data),
            "fields": None,
        }
    try:
        fields = parse_fields(line, "TX_ARMED ")
    except ValueError as exc:
        return {
            "classification": "COMPLETE_UNEXPECTED_OR_MALFORMED",
            "complete_line": True,
            "terminator": capture.terminator,
            "completion_reason": capture.completion_reason,
            "line_ascii": line,
            "raw_bytes_hex": capture.data.hex().upper(),
            "raw_bytes_length": len(capture.data),
            "parse_error": str(exc),
            "fields": None,
        }
    expected = all(fields.get(key) == value for key, value in ARM_ACK_FIELDS.items())
    return {
        "classification": "COMPLETE_EXPECTED_ACK" if expected else "COMPLETE_PROFILE_MISMATCH",
        "complete_line": True,
        "terminator": capture.terminator,
        "completion_reason": capture.completion_reason,
        "line_ascii": line,
        "raw_bytes_hex": capture.data.hex().upper(),
        "raw_bytes_length": len(capture.data),
        "fields": fields,
        "expected_fields_match": expected,
    }


def stop_capture_passes(capture: SerialLineCapture) -> tuple[bool, dict[str, str] | None, str | None]:
    if capture.trailing_bytes:
        return False, None, "unexpected bytes followed the first stop response line"
    body = _line_bytes(capture)
    if body is None:
        return False, None, "stop response has no complete line terminator"
    try:
        line = body.decode("ascii", errors="strict")
        fields = parse_fields(line, "TX_STOPPED ")
    except (UnicodeDecodeError, ValueError) as exc:
        return False, None, f"malformed stop response: {exc}"
    passed = all(fields.get(key) == value for key, value in STOP_SAFE_FIELDS.items())
    return passed, fields, None if passed else "stop response lacks required safe-off fields"


def parse_info_capture(capture: SerialLineCapture) -> dict[str, Any]:
    body = _line_bytes(capture)
    if body is None:
        raise ValueError("INFO response has no complete line terminator")
    try:
        value = json.loads(body.decode("utf-8", errors="strict"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"INFO response is not a complete UTF-8 JSON line: {exc}") from exc
    if not isinstance(value, dict) or value.get("type") not in {"hello", "info"}:
        raise ValueError("INFO response is not a firmware identity object")
    return value


def tx_info_safe_off(info: Any, *, version: str) -> bool:
    if not isinstance(info, dict):
        return False
    return (
        info.get("firmware") == TARGET_FIRMWARE and
        info.get("version") == version and
        info.get("chip") == "ESP8266EX" and
        info.get("protocol") == 1 and
        info.get("cpu_mhz") == 80 and
        info.get("flash_bytes") == 4_194_304 and
        info.get("radio") == "off" and
        info.get("channel") == 0 and
        info.get("center_mhz") == 0 and
        info.get("tx_pll_offset_units") == 0 and
        info.get("tone_gate_off_readback") is True and
        info.get("pbus_teardown_ok") is True and
        info.get("manual_mode_off_readback") is True and
        info.get("wifi_off_readback") is True and
        info.get("tx_clock_disable_issued") is True and
        info.get("tx_clock_readback") is False and
        info.get("tx_clock_readback_available") is False and
        info.get("shutdown_checks_passed") is True
    )
