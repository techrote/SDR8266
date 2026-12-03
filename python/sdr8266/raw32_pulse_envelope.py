"""Coordinate one finite RAW32 bank with the bounded TX 0.1.24 toneburst."""

from __future__ import annotations

import json
import random
import re
import secrets
import struct
import time
from contextlib import ExitStack
from pathlib import Path
from typing import Any

from . import rawburst_capture as rawburst
from . import rawburst_bank
from .duplex_clock_alignment import DeviceClockMap
from .rawburst_bank import capture_raw32_bank_on_serial
from .serialbench import validate_candidate_fingerprint
from .tx_burst_timing import parse_toneburst_timing_line


TX_FIRMWARE = "sdr8266-tx-fixed-2412"
TX_VERSION = "0.1.24"
RX_BANK_VERSION = "BANK32-0.1.1"
TX_BAUD = 115200
TX_ARM = b"TX ARM LOW_POWER_ISM_2412\n"
TX_START = b"TX START\n"
TX_ESTOP = b"TX ESTOP\n"
TX_ARM_RESPONSE_TIMEOUT_S = 3.0
TX_ARM_RESPONSE_MAX_BYTES = 512
TX_ARM_RESPONSE_MAX_LINES = 8
TX_ARM_RESPONSE_MAX_READS_PER_LINE = 4096
TX_ARM_RESPONSE_READ_POLL_S = 0.05
TX_ARM_RESPONSE_DEADLINE_MARGIN_S = 0.001
TX_ARM_RESPONSE_READ_OVERRUN_TOLERANCE_S = 0.025
CONDITIONS = ("source-off", "arm-only", "bounded-active")
MAX_TRACE_LATENESS_US = 2_000
BANKSTART_TX_DELAY_MS = 2.0
MAX_BANKSTART_TO_GATE_ACK_MS = 15.0
SYNC_EXCHANGES_PER_SIDE = 3
SYNC_INTER_EXCHANGE_DELAY_S = 0.005
MAX_SYNC_MAP_UNCERTAINTY_NS = 1_250_000
MAX_COMBINED_SYNC_UNCERTAINTY_NS = 2_500_000
DEFAULT_SCHEDULE_SEED = 20261201

_SYNC_REPLY_BYTES = 9
_U32_MASK = 0xFFFFFFFF

_INFO_KEYS = (
    "type", "firmware", "version", "protocol", "chip", "capabilities",
    "cpu_mhz", "flash_bytes", "radio", "channel", "center_mhz", "tone_k",
    "ask", "apwr_code", "tx_window_ms", "shutdown_checks_passed",
    "tone_gate_off_readback", "pbus_teardown_ok", "manual_mode_off_readback",
    "wifi_off_readback", "tx_clock_disable_issued", "tx_clock_readback",
    "tx_clock_readback_available", "tx_pll_offset_units",
)
_SAFE_OFF_FIELDS = (
    "shutdown_checks_passed", "tone_gate_off_readback", "pbus_teardown_ok",
    "manual_mode_off_readback", "wifi_off_readback", "tx_clock_disable_issued",
)


class PulseEnvelopeBankError(RuntimeError):
    """One bank ended without passing every capture and TX safety gate."""

    def __init__(self, message: str, receipt_path: Path):
        super().__init__(message)
        self.receipt_path = receipt_path


def make_schedule(seed: int = DEFAULT_SCHEDULE_SEED) -> list[dict[str, Any]]:
    """Return four balanced six-condition blocks in seeded order."""
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise ValueError("schedule seed must be an integer")
    rng = random.Random(seed)
    schedule: list[dict[str, Any]] = []
    previous_receiver: str | None = None
    for replicate in range(1, 5):
        block = [
            {"receiver": receiver, "condition": condition}
            for receiver in ("A", "C") for condition in CONDITIONS
        ]
        rng.shuffle(block)
        if previous_receiver is not None and block[0]["receiver"] == previous_receiver:
            split = next((index for index, item in enumerate(block[1:], 1)
                          if item["receiver"] != previous_receiver), None)
            if split is not None:
                block[0], block[split] = block[split], block[0]
        for item in block:
            schedule.append({
                "bank_index": len(schedule) + 1,
                "block": replicate,
                "replicate": replicate,
                **item,
            })
        previous_receiver = block[-1]["receiver"]
    return schedule


def _write_full_line(ser: Any, payload: bytes) -> None:
    written = ser.write(payload)
    if written != len(payload):
        raise IOError(f"short TX command write ({written!r} of {len(payload)} bytes)")
    ser.flush()


def _fields(line: str, prefix: str) -> dict[str, str]:
    if not line.startswith(prefix):
        raise ValueError(f"expected {prefix.strip()} line")
    result: dict[str, str] = {}
    for token in line[len(prefix):].split():
        if token.count("=") != 1:
            raise ValueError("malformed TX response field")
        key, value = token.split("=", 1)
        if not key or not value or key in result:
            raise ValueError("empty or duplicate TX response field")
        result[key] = value
    return result


def _read_prefix(ser: Any, prefix: str, timeout_s: float) -> tuple[str, int]:
    deadline = time.monotonic() + timeout_s
    skipped: list[str] = []
    while time.monotonic() < deadline:
        line = ser.readline().decode("ascii", errors="replace").strip()
        if not line:
            continue
        if line.startswith(prefix):
            return line, time.perf_counter_ns()
        if line.startswith("ERR "):
            raise RuntimeError(line)
        skipped.append(line[:180])
        if len(skipped) > 4:
            skipped.pop(0)
    raise TimeoutError(
        f"timed out waiting for {prefix.strip()}; skipped={skipped[-4:]}")


def _capture_line_bounded(ser: Any, *, deadline_monotonic_ns: int,
                          max_bytes: int = TX_ARM_RESPONSE_MAX_BYTES) -> dict[str, Any]:
    """Capture one exact LF-terminated serial line without exceeding its deadline.

    Reads are deliberately bounded to one byte so that a line terminator cannot
    be over-read into the following command response. Each host read is timed;
    the outer absolute deadline is shared across all bytes, so a slow or
    fragmented line cannot extend the response window indefinitely.
    """
    if (not isinstance(deadline_monotonic_ns, int) or
            isinstance(deadline_monotonic_ns, bool) or deadline_monotonic_ns <= 0):
        raise ValueError("serial line deadline must be a positive monotonic timestamp")
    if (not isinstance(max_bytes, int) or isinstance(max_bytes, bool) or
            max_bytes < 1 or max_bytes > 4096):
        raise ValueError("serial line byte bound must be in 1..4096")
    if not hasattr(ser, "timeout") or not callable(getattr(ser, "read", None)):
        raise TypeError("bounded line capture requires a serial port with timeout and read()")

    old_timeout = ser.timeout
    raw = bytearray()
    reads: list[dict[str, Any]] = []
    started_ns = time.perf_counter_ns()
    completion_reason = "deadline"
    empty_read_observed = False
    try:
        while len(raw) < max_bytes:
            if len(reads) >= TX_ARM_RESPONSE_MAX_READS_PER_LINE:
                completion_reason = "max_reads"
                break
            now_ns = time.perf_counter_ns()
            remaining_ns = deadline_monotonic_ns - now_ns
            if remaining_ns <= 0:
                completion_reason = "deadline"
                break
            remaining_s = remaining_ns / 1_000_000_000.0
            timeout_applied_s = min(
                TX_ARM_RESPONSE_READ_POLL_S,
                remaining_s - TX_ARM_RESPONSE_DEADLINE_MARGIN_S)
            if timeout_applied_s <= 0:
                completion_reason = "deadline"
                break
            # PySerial's Windows setter reconfigures the COM port. Reassigning
            # the same short poll timeout for every byte adds several
            # milliseconds per read on some drivers, which can consume the
            # receiver's 500 ms READY-to-GO window even though the reads
            # themselves are fast. Keep the already-applied value until the
            # absolute-deadline calculation actually requires a change.
            if ser.timeout != timeout_applied_s:
                ser.timeout = timeout_applied_s
            read_start_ns = time.perf_counter_ns()
            chunk = ser.read(1)
            read_complete_ns = time.perf_counter_ns()
            if not isinstance(chunk, (bytes, bytearray)):
                raise TypeError("serial read() must return bytes")
            chunk = bytes(chunk)
            reads.append({
                "requested_bytes": 1,
                "data_hex": chunk.hex().upper(),
                "start_monotonic_ns": read_start_ns,
                "complete_monotonic_ns": read_complete_ns,
                "timeout_s_applied": timeout_applied_s,
            })
            if read_complete_ns > deadline_monotonic_ns:
                raw.extend(chunk)
                completion_reason = "deadline"
                break
            if (read_complete_ns - read_start_ns >
                    int((timeout_applied_s +
                         TX_ARM_RESPONSE_READ_OVERRUN_TOLERANCE_S) * 1_000_000_000)):
                raw.extend(chunk)
                completion_reason = "read_timeout_overrun"
                break
            if len(chunk) > 1:
                completion_reason = "oversized_read"
                raw.extend(chunk)
                break
            if chunk:
                raw.extend(chunk)
                if chunk == b"\n":
                    completion_reason = "terminator"
                    break
            else:
                empty_read_observed = True
                if read_complete_ns >= deadline_monotonic_ns:
                    completion_reason = "deadline"
                    break
        else:
            completion_reason = "max_bytes"
    finally:
        ser.timeout = old_timeout

    completed_ns = time.perf_counter_ns()
    terminator = (
        "CRLF" if raw.endswith(b"\r\n") else
        "LF" if raw.endswith(b"\n") else None)
    return {
        "schema": "sdr8266-tx-arm-line-capture/1",
        "started_monotonic_ns": started_ns,
        "completed_monotonic_ns": completed_ns,
        "deadline_monotonic_ns": deadline_monotonic_ns,
        "max_bytes": max_bytes,
        "read_timeout_overrun_tolerance_s":
            TX_ARM_RESPONSE_READ_OVERRUN_TOLERANCE_S,
        "completion_reason": completion_reason,
        "complete_line": completion_reason == "terminator",
        "terminator": terminator,
        "timing_scope": (
            "host serial read-call brackets; not individual byte arrival or RF timing"),
        "raw_bytes_hex": raw.hex().upper(),
        "raw_bytes_length": len(raw),
        "empty_read_observed": empty_read_observed,
        "reads": reads,
    }


def _read_arm_ack(ser: Any, control: dict[str, Any]) -> tuple[str, int]:
    """Capture and validate the complete fixed-profile TX 0.1.24 ARM reply."""
    started_ns = time.perf_counter_ns()
    deadline_ns = started_ns + int(TX_ARM_RESPONSE_TIMEOUT_S * 1_000_000_000)
    receipt: dict[str, Any] = {
        "schema": "sdr8266-tx-arm-response-receipt/1",
        "expected_prefix": "TX_ARMED ",
        "started_monotonic_ns": started_ns,
        "deadline_monotonic_ns": deadline_ns,
        "max_bytes_per_line": TX_ARM_RESPONSE_MAX_BYTES,
        "max_lines": TX_ARM_RESPONSE_MAX_LINES,
        "timing_scope": (
            "host serial read-call brackets; not individual byte arrival or RF timing"),
        "lines": [],
        "result": "IN-PROGRESS",
    }
    control["arm_response_capture"] = receipt
    skipped: list[str] = []
    try:
        for _ in range(TX_ARM_RESPONSE_MAX_LINES):
            if time.perf_counter_ns() >= deadline_ns:
                break
            capture = _capture_line_bounded(
                ser, deadline_monotonic_ns=deadline_ns,
                max_bytes=TX_ARM_RESPONSE_MAX_BYTES)
            receipt["lines"].append(capture)
            raw = bytes.fromhex(capture["raw_bytes_hex"])
            if not capture["complete_line"]:
                if raw.startswith(b"TX_ARMED "):
                    raise TimeoutError("incomplete TX_ARMED response before absolute deadline")
                if capture["completion_reason"] == "oversized_read":
                    raise ValueError("serial read returned more bytes than requested")
                if capture["completion_reason"] == "max_bytes":
                    raise ValueError("serial response line exceeded the fixed byte bound")
                if capture["completion_reason"] == "max_reads":
                    raise TimeoutError("serial response line exceeded the fixed read-count bound")
                if capture["completion_reason"] == "read_timeout_overrun":
                    raise TimeoutError("serial read exceeded its timeout plus scheduling tolerance")
                raise TimeoutError(
                    "timed out waiting for complete TX_ARMED response; "
                    f"partial_bytes={len(raw)}")

            is_arm_ack = raw.startswith(b"TX_ARMED ")
            if is_arm_ack and capture["terminator"] != "CRLF":
                raise ValueError("TX_ARMED response must end with exact CRLF")
            if capture["terminator"] != "CRLF":
                skipped.append(raw.decode("ascii", errors="replace")[:180])
                if len(skipped) > 4:
                    skipped.pop(0)
                continue
            try:
                line = raw[:-2].decode("ascii", errors="strict")
            except UnicodeDecodeError as exc:
                if is_arm_ack:
                    raise ValueError("TX_ARMED response is not strict ASCII") from exc
                skipped.append("<non-ASCII line>")
                if len(skipped) > 4:
                    skipped.pop(0)
                continue
            if line.startswith("ERR "):
                raise RuntimeError(line)
            if not line.startswith("TX_ARMED "):
                skipped.append(line[:180])
                if len(skipped) > 4:
                    skipped.pop(0)
                continue

            fields = _fields(line, "TX_ARMED ")
            expected = {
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
            if set(fields) != set(expected):
                missing = sorted(set(expected) - set(fields))
                unexpected = sorted(set(fields) - set(expected))
                raise ValueError(
                    "TX_ARMED response fields differ from the fixed TX 0.1.24 profile: "
                    f"missing={missing}, unexpected={unexpected}")
            mismatched = {key: (fields.get(key), value)
                          for key, value in expected.items()
                          if fields.get(key) != value}
            if mismatched:
                raise RuntimeError(
                    "TX ARM readback differs from the fixed profile: "
                    f"{line}; mismatched={mismatched}")
            receipt.update({
                "result": "PASS",
                "response_line_index": len(receipt["lines"]) - 1,
                "response_fields": fields,
                "skipped_lines": skipped,
                "response_complete_monotonic_ns": capture["completed_monotonic_ns"],
            })
            return line, capture["completed_monotonic_ns"]
        raise TimeoutError(
            "timed out waiting for TX_ARMED response; "
            f"skipped={skipped[-4:]}")
    except BaseException as exc:
        receipt["result"] = "FAIL"
        receipt["error"] = {"type": type(exc).__name__, "message": str(exc)}
        raise
    finally:
        receipt["completed_monotonic_ns"] = time.perf_counter_ns()


def _read_exact(ser: Any, count: int, timeout_s: float) -> bytes:
    deadline = time.monotonic() + timeout_s
    data = bytearray()
    while len(data) < count and time.monotonic() < deadline:
        chunk = ser.read(count - len(data))
        if chunk:
            data.extend(chunk)
    if len(data) != count:
        raise TimeoutError(f"timed out reading binary SYNC reply ({len(data)}/{count} bytes)")
    return bytes(data)


def _sync_exchange(ser: Any, *, marker: bytes, command: bytes,
                   timeout_s: float = 1.0) -> dict[str, int]:
    if len(marker) != 1 or len(command) < 2 or not command.endswith(b"\n"):
        raise ValueError("invalid binary SYNC command/marker")
    ser.reset_input_buffer()
    host_send_ns = time.perf_counter_ns()
    _write_full_line(ser, command)
    response = _read_exact(ser, _SYNC_REPLY_BYTES, timeout_s)
    host_receive_ns = time.perf_counter_ns()
    if response[0:1] != marker:
        raise ValueError(
            f"binary SYNC reply marker mismatch: expected {marker!r}, got {response[0:1]!r}")
    device_receive_us, device_send_us = struct.unpack("<II", response[1:])
    return {
        "host_send_perf_counter_ns": host_send_ns,
        "device_receive_micros": device_receive_us,
        "device_send_micros": device_send_us,
        "host_receive_perf_counter_ns": host_receive_ns,
    }


def _collect_sync_exchanges(ser: Any, *, marker: bytes, command: bytes,
                            count: int = SYNC_EXCHANGES_PER_SIDE) -> list[dict[str, int]]:
    if not isinstance(count, int) or isinstance(count, bool) or count < 2 or count > 8:
        raise ValueError("SYNC exchange count must be in 2..8")
    exchanges = []
    for index in range(count):
        exchanges.append(_sync_exchange(ser, marker=marker, command=command))
        if index + 1 < count:
            time.sleep(SYNC_INTER_EXCHANGE_DELAY_S)
    return exchanges


def _read_info(ser: Any, timeout_s: float = 2.0) -> dict[str, Any]:
    ser.reset_input_buffer()
    _write_full_line(ser, b"INFO\n")
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        raw = ser.readline()
        if not raw:
            continue
        try:
            value = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
        if isinstance(value, dict) and value.get("type") in {"hello", "info"}:
            return value
    raise TimeoutError("no JSON TX INFO response")


def _public_info(info: dict[str, Any]) -> dict[str, Any]:
    return {key: info[key] for key in _INFO_KEYS if key in info}


def _safe_off(info: dict[str, Any]) -> bool:
    return (info.get("radio") == "off" and
            all(info.get(key) is True for key in _SAFE_OFF_FIELDS) and
            info.get("tx_clock_readback") is False)


def _validate_source_identity(info: dict[str, Any]) -> None:
    if (info.get("firmware") != TX_FIRMWARE or info.get("version") != TX_VERSION or
            info.get("chip") != "ESP8266EX" or info.get("protocol") != 1 or
            info.get("radio") not in {"off", "armed", "tx", "fault"}):
        raise RuntimeError("source is not the frozen TX 0.1.24 ESP8266 profile")


def _validate_source_profile(info: dict[str, Any]) -> None:
    _validate_source_identity(info)
    expected_channel, expected_center = (
        (1, 2412) if info.get("radio") in {"armed", "tx"} else (0, 0))
    if (info.get("channel") != expected_channel or
            info.get("center_mhz") != expected_center or
            info.get("tx_pll_offset_units") != 0):
        raise RuntimeError("TX 0.1.24 channel/center/offset state differs from its fixed profile")


def _validate_source_info(info: dict[str, Any]) -> None:
    _validate_source_profile(info)
    if not _safe_off(info):
        raise RuntimeError("TX source must begin in firmware-verified radio-off state")


def _arm(ser: Any, control: dict[str, Any]) -> None:
    control["arm_command"] = TX_ARM.decode("ascii").strip()
    control["arm_command_write_start_monotonic_ns"] = time.perf_counter_ns()
    _write_full_line(ser, TX_ARM)
    control["arm_command_write_complete_monotonic_ns"] = time.perf_counter_ns()
    line, received_ns = _read_arm_ack(ser, control)
    control["arm_response"] = line
    control["arm_response_received_monotonic_ns"] = received_ns
    control["arm_verified"] = True


def _start(ser: Any, control: dict[str, Any]) -> None:
    control["start_command"] = TX_START.decode("ascii").strip()
    control["start_command_write_start_monotonic_ns"] = time.perf_counter_ns()
    _write_full_line(ser, TX_START)
    control["start_command_write_complete_monotonic_ns"] = time.perf_counter_ns()
    line, received_ns = _read_prefix(ser, "TX_BURST_ACK ", 2.0)
    if line != "TX_BURST_ACK profile=4x10ms gate=off":
        raise RuntimeError(f"compact TX burst acknowledgement differs: {line}")
    control["pre_gate_start_ack"] = line
    control["pre_gate_start_ack_received_monotonic_ns"] = received_ns
    control["pre_gate_ack_wire_bytes"] = len(line.encode("ascii")) + 2
    control["pre_gate_ack_wire_estimate_us_115200_8n1"] = (
        control["pre_gate_ack_wire_bytes"] * 10_000_000 + TX_BAUD - 1) // TX_BAUD
    started_line, started_received_ns = _read_prefix(ser, "TX_BURST_STARTED ", 1.0)
    if started_line != "TX_BURST_STARTED profile=4x10ms gate_on_readback=1":
        raise RuntimeError(f"post-gate TX readback acknowledgement differs: {started_line}")
    control["gate_on_readback_response"] = started_line
    control["gate_on_readback_ack_received_monotonic_ns"] = started_received_ns
    control["gate_on_readback_acknowledged"] = True
    control["gate_on_ack_wire_bytes"] = len(started_line.encode("ascii")) + 2
    control["gate_on_ack_wire_estimate_us_115200_8n1"] = (
        control["gate_on_ack_wire_bytes"] * 10_000_000 + TX_BAUD - 1) // TX_BAUD
    control["start_ack_scope"] = (
        "host received firmware confirmation of gate-register-on readback; not an RF edge or measured output")


def _safe_stop_line(line: str) -> tuple[bool, dict[str, str]]:
    try:
        fields = _fields(line, "TX_STOPPED ")
    except ValueError:
        return False, {}
    passed = (
        fields.get("radio") == "off" and
        fields.get("shutdown_checks_passed") == "1" and
        fields.get("gate_off_readback") == "1" and
        fields.get("pbus_teardown_ok") == "1" and
        fields.get("manual_mode_off_readback") == "1" and
        fields.get("wifi_off_readback") == "1" and
        fields.get("tx_clock_disable_issued") == "1" and
        fields.get("tx_clock_readback") == "false"
    )
    return passed, fields


def _send_estop(ser: Any, control: dict[str, Any], *, force: bool = False) -> None:
    if control.get("stop_command_sent") is True and not force:
        return
    attempts = control.setdefault("stop_command_attempts", [])
    if not isinstance(attempts, list):
        attempts = []
        control["stop_command_attempts"] = attempts
    control["stop_command"] = TX_ESTOP.decode("ascii").strip()
    for attempt_number in range(1, 3):
        attempt: dict[str, Any] = {
            "attempt": attempt_number,
            "write_start_monotonic_ns": time.perf_counter_ns(),
        }
        try:
            if attempt_number > 1:
                _write_full_line(ser, b"\n")
            written = ser.write(TX_ESTOP)
            if written != len(TX_ESTOP):
                raise IOError(f"short TX ESTOP write ({written!r} of {len(TX_ESTOP)} bytes)")
            ser.flush()
            attempt["write_complete_monotonic_ns"] = time.perf_counter_ns()
            attempt["result"] = "PASS"
            control["stop_command_sent"] = True
            control["stop_command_write_scope"] = (
                "host write and serial flush completed; not a firmware acknowledgment")
            attempts.append(attempt)
            return
        except Exception as exc:
            attempt["result"] = "FAIL"
            attempt["error"] = f"{type(exc).__name__}: {exc}"
            attempt["write_complete_monotonic_ns"] = time.perf_counter_ns()
            attempts.append(attempt)
            control["stop_command_sent"] = False


def _stop_source(ser: Any, condition: str, control: dict[str, Any], *,
                 force_stop: bool) -> None:
    start_attempted = control.get("start_command_sent") is True
    stop_line: str | None = None
    stop_fields: dict[str, str] = {}
    stop_passed = False
    if condition == "source-off" and not force_stop:
        try:
            info = _read_info(ser)
            _validate_source_profile(info)
            control["final_info"] = _public_info(info)
            control["radio_off_verified"] = _safe_off(info)
        except Exception as exc:
            control["radio_off_verified"] = False
            control["final_info_error"] = {
                "type": type(exc).__name__, "message": str(exc),
            }
        control["source_event_passed"] = control.get("radio_off_verified") is True
        return

    if not (condition == "source-off" and not force_stop):
        should_stop_now = (condition == "arm-only" or force_stop or
                           (condition == "bounded-active" and not start_attempted))
        try:
            if should_stop_now:
                _send_estop(ser, control)
            try:
                stop_line, stop_received_ns = _read_prefix(ser, "TX_STOPPED ", 1.5)
            except TimeoutError:
                _send_estop(ser, control, force=True)
                stop_line, stop_received_ns = _read_prefix(ser, "TX_STOPPED ", 1.5)
            control["stop_response"] = stop_line
            control["stop_response_received_monotonic_ns"] = stop_received_ns
            stop_passed, stop_fields = _safe_stop_line(stop_line)
            control["stop_fields"] = stop_fields
            control["shutdown_checks_passed"] = stop_passed

            if start_attempted:
                trace_line, trace_received_ns = _read_prefix(
                    ser, "TX_BURST_TIMING ", 1.5)
                control["timing_trace_wire_line"] = trace_line
                control["timing_trace_received_monotonic_ns"] = trace_received_ns
                trace = parse_toneburst_timing_line(trace_line)
                control["timing_trace"] = trace
                control["timing_trace_passed"] = (
                    trace.get("trace_integrity") == "PASS" and
                    trace.get("trace_completion") == "COMPLETE" and
                    trace.get("radio_off_result") == "PASS" and
                    trace.get("edge_count") == 8 and
                    trace.get("max_lateness_us", MAX_TRACE_LATENESS_US + 1)
                    <= MAX_TRACE_LATENESS_US and
                    trace.get("edge_brackets_available") is True and
                    stop_fields.get("reason") == "pattern-complete"
                )
            else:
                control["timing_trace"] = None
                control["timing_trace_passed"] = None
        except Exception as exc:
            control["stop_or_trace_error"] = {
                "type": type(exc).__name__, "message": str(exc),
            }
            # A parse/serial failure must not bypass the idempotent stop attempt.
            _send_estop(ser, control, force=True)

    try:
        final_info = _read_info(ser)
        _validate_source_profile(final_info)
        control["final_info"] = _public_info(final_info)
        control["radio_off_verified"] = _safe_off(final_info)
    except Exception as exc:
        control["radio_off_verified"] = False
        control["final_info_error"] = {"type": type(exc).__name__, "message": str(exc)}

    if condition == "bounded-active":
        control["source_event_passed"] = (
            start_attempted and stop_passed and stop_fields.get("reason") == "pattern-complete" and
            stop_fields.get("previous_active") == "1" and
            stop_fields.get("tx_mode") == "toneburst" and
            control.get("gate_on_readback_acknowledged") is True and
            control.get("host_bankstart_to_gate_ack_gate") == "PASS" and
            control.get("source_started_after_receiver_bankstart") is True and
            control.get("timing_trace_passed") is True and
            control.get("radio_off_verified") is True
        )
    elif condition == "arm-only":
        control["source_event_passed"] = (
            stop_passed and stop_fields.get("previous_active") == "0" and
            control.get("radio_off_verified") is True
        )
    else:
        control["source_event_passed"] = (
            control.get("radio_off_verified") is True and
            (condition == "source-off" or stop_passed)
        )


def capture_raw32_pulse_envelope_bank(
        receiver_port: str, source_port: str, output_path: str | Path, *,
        receiver_alias: str, source_alias: str,
        receiver_usb_identity_sha256: str, source_usb_identity_sha256: str,
        condition: str, operator_enabled_tx: bool = False,
        timeout_s: float = 10.0, nonce: str | None = None) -> dict[str, Any]:
    """Run one source-off, ARM-only, or bounded-active dual-serial bank.

    Controlled TX cannot be initiated unless the caller passes the explicit
    operator authorization flag.  The sole source waveform is the reviewed
    channel-1, fixed four-pulse toneburst in the isolated TX 0.1.24 image.
    """
    if condition not in CONDITIONS:
        raise ValueError(f"condition must be one of {CONDITIONS}")
    if receiver_alias not in {"A", "C"} or source_alias != "B":
        raise ValueError("pulse-envelope bank requires receiver A/C and source B")
    if receiver_port.casefold() == source_port.casefold():
        raise ValueError("source and receiver must use distinct serial ports")
    if condition == "bounded-active" and operator_enabled_tx is not True:
        raise PermissionError("bounded source event requires the explicit operator TX flag")
    for label, value in (("receiver", receiver_usb_identity_sha256),
                         ("source", source_usb_identity_sha256)):
        if not isinstance(value, str) or not re.fullmatch(r"[0-9A-Fa-f]{64}", value):
            raise ValueError(f"{label} USB identity fingerprint must be SHA-256 hex")
    if receiver_usb_identity_sha256.upper() == source_usb_identity_sha256.upper():
        raise ValueError("receiver and source hardware identity fingerprints must differ")

    output_path = Path(output_path)
    if output_path.suffix.lower() != ".raw32":
        raise ValueError("pulse-envelope payload path must use .raw32 suffix")
    receipt_path = output_path.with_suffix(".duplex.json")
    metadata_path = output_path.with_suffix(".metadata.bin")
    bank_path = output_path.with_suffix(".bank.json")
    paths = (output_path, metadata_path, bank_path, receipt_path)
    existing = [path for path in paths if path.exists()]
    if existing:
        raise FileExistsError(
            "refusing to overwrite pulse-envelope artifacts: " +
            ", ".join(str(path) for path in existing))
    nonce = nonce or secrets.token_hex(4).upper()
    if not re.fullmatch(r"[0-9A-F]{8}", nonce):
        raise ValueError("bank nonce must be eight uppercase hexadecimal digits")

    control: dict[str, Any] = {
        "schema": "sdr8266-tx-pulse-envelope-control/2",
        "condition": condition,
        "nonce": nonce,
        "source_alias": source_alias,
        "receiver_alias": receiver_alias,
        "arm_command_sent": False,
        "start_command_sent": False,
        "stop_command_sent": False,
        "source_event_passed": None,
        "radio_off_verified": False,
    }
    receipt: dict[str, Any] = {
        "schema": "sdr8266-raw32-pulse-envelope-bank/2",
        "result": "FAIL",
        "condition": condition,
        "source": {
            "alias": source_alias, "port_at_preflight": source_port,
            "usb_identity_sha256": source_usb_identity_sha256.upper(),
            "firmware": TX_FIRMWARE, "version": TX_VERSION,
        },
        "receiver": {
            "alias": receiver_alias, "port_at_preflight": receiver_port,
            "usb_identity_sha256": receiver_usb_identity_sha256.upper(),
            "firmware": "sdr8266-rawburst", "version": RX_BANK_VERSION,
        },
        "timing_scope": (
            "separately fitted CPU micros clocks mapped to host monotonic time; receiver firmware "
            "capture transactions and transmitter gate-register write/readback brackets only; "
            "no PHY sample-aperture, RF-edge, or sample-rate calibration"),
        "controlled_tx_operator_enabled": operator_enabled_tx is True,
        "files": {"payload": output_path.as_posix(),
                  "metadata": metadata_path.as_posix(),
                  "bank_capture": bank_path.as_posix(),
                  "receipt": receipt_path.as_posix()},
    }
    source_validated = False
    capture_receipt: dict[str, Any] | None = None
    capture_error: Exception | None = None
    capture_invoked = False
    interrupted = False
    clock_sync: dict[str, Any] = {
        "schema": "sdr8266-duplex-cpu-clock-sync/1",
        "scope": "software CPU clocks only; not RF/sample-clock alignment or RF edge measurement",
        "max_single_map_empirical_uncertainty_ns": MAX_SYNC_MAP_UNCERTAINTY_NS,
        "max_active_combined_empirical_uncertainty_ns": MAX_COMBINED_SYNC_UNCERTAINTY_NS,
        "source": {"marker": "T", "command_ascii": "TX SYNC\\n",
                   "pre_exchanges": [], "post_exchanges": []},
        "receiver": {"marker": "R", "command_ascii": "SYNC\\n",
                     "pre_exchanges": [], "post_exchanges": []},
    }
    receipt["clock_sync"] = clock_sync
    try:
        validate_candidate_fingerprint(receiver_port, receiver_usb_identity_sha256)
        validate_candidate_fingerprint(source_port, source_usb_identity_sha256)
        with ExitStack() as stack:
            receiver_ser = stack.enter_context(
                rawburst._connect(receiver_port, 115200, timeout=0.25))
            source_ser = stack.enter_context(
                rawburst._connect(source_port, TX_BAUD, timeout=0.25))
            try:
                source_info = _read_info(source_ser)
                _validate_source_identity(source_info)
                source_validated = True
                _validate_source_profile(source_info)
                control["initial_info"] = _public_info(source_info)
                control["initial_radio_off_verified"] = _safe_off(source_info)
                if not control["initial_radio_off_verified"]:
                    raise RuntimeError(
                        "TX source did not begin in firmware-verified radio-off state")

                clock_sync["source"]["pre_exchanges"] = _collect_sync_exchanges(
                    source_ser, marker=b"T", command=b"TX SYNC\n")
                receiver_info = rawburst_bank._read_info(receiver_ser)
                receiver_profile = rawburst_bank._validate_info(
                    receiver_info, baud=115200)
                if (receiver_profile.get("version") != "BANK32-0.1.1" or
                        receiver_profile.get("time_sync") is not True or
                        receiver_info.get("radio") != "off"):
                    raise RuntimeError("receiver is not centered/off BANK32-0.1.1")
                clock_sync["receiver"]["pre_exchanges"] = _collect_sync_exchanges(
                    receiver_ser, marker=b"R", command=b"SYNC\n")

                def before_go(ready: dict[str, Any], hook_ns: int) -> None:
                    control["receiver_before_go_hook_start_monotonic_ns"] = hook_ns
                    control["receiver_ready_nonce"] = ready["nonce"]
                    if condition != "source-off":
                        control["arm_command_sent"] = True
                        _arm(source_ser, control)
                    else:
                        control["arm_skipped_for_source_off_control"] = True
                    if condition != "bounded-active":
                        control["start_skipped_for_control"] = True

                def before_go_write(ready: dict[str, Any], hook_ns: int) -> None:
                    del ready
                    control["receiver_before_go_write_hook_start_monotonic_ns"] = hook_ns

                def after_start(start: dict[str, Any], received_ns: int) -> None:
                    control["receiver_bankstart_line_received_monotonic_ns"] = received_ns
                    control["receiver_first_row_offset_us"] = start["first_us"]
                    control["receiver_row_period_us"] = start["period_us"]
                    control["tx_start_not_before_delay_ms"] = BANKSTART_TX_DELAY_MS
                    control["tx_start_not_before_host_monotonic_ns"] = (
                        received_ns + int(BANKSTART_TX_DELAY_MS * 1_000_000))
                    if condition == "bounded-active":
                        time.sleep(BANKSTART_TX_DELAY_MS / 1000.0)
                        control["start_command_sent"] = True
                        _start(source_ser, control)
                        control["source_started_after_receiver_bankstart"] = True
                        ack_ns = control.get("gate_on_readback_ack_received_monotonic_ns")
                        if not isinstance(ack_ns, int):
                            raise RuntimeError("bounded TX gate-readback ACK was not recorded")
                        delay_ms = (ack_ns - received_ns) / 1_000_000.0
                        control["host_bankstart_to_gate_ack_ms"] = delay_ms
                        control["host_bankstart_to_gate_ack_gate"] = (
                            "PASS" if 0.0 <= delay_ms <= MAX_BANKSTART_TO_GATE_ACK_MS
                            else "FAIL")
                        control["host_bankstart_to_gate_ack_scope"] = (
                            "host monotonic BANKSTART-receipt-to-gate-register-readback ACK; "
                            "not an RF edge or shared sample clock")
                        if control["host_bankstart_to_gate_ack_gate"] != "PASS":
                            raise RuntimeError(
                                f"BANKSTART-to-gate ACK {delay_ms:.3f} ms exceeds "
                                f"the frozen 0..{MAX_BANKSTART_TO_GATE_ACK_MS:.1f} ms limit")

                def on_capture_failure(error: BaseException) -> None:
                    control["receiver_failure_before_recovery"] = {
                        "type": type(error).__name__, "message": str(error),
                    }
                    _stop_source(source_ser, condition, control, force_stop=True)
                    control["source_stopped_before_receiver_recovery"] = (
                        control.get("radio_off_verified") is True)

                capture_invoked = True
                capture_receipt = capture_raw32_bank_on_serial(
                    receiver_ser, output_path, timeout_s=timeout_s, nonce=nonce,
                    before_go=before_go, before_go_write=before_go_write,
                    after_start=after_start, on_failure=on_capture_failure)
                receipt["capture_result"] = capture_receipt.get("result")
                receipt["capture"] = capture_receipt
            except KeyboardInterrupt as exc:
                interrupted = True
                capture_error = RuntimeError(
                    "operator interruption; receiver OFF recovery was attempted")
                receipt["operation_error"] = {
                    "type": type(exc).__name__, "message": str(exc),
                }
            except Exception as exc:
                capture_error = exc
                receipt["operation_error"] = {
                    "type": type(exc).__name__, "message": str(exc),
                }
                if capture_invoked and bank_path.is_file():
                    try:
                        bank_receipt = json.loads(bank_path.read_text(encoding="utf-8"))
                        if (bank_receipt.get("schema") == "sdr8266-raw32-bank-capture/1" and
                                bank_receipt.get("nonce") == nonce):
                            receipt["capture"] = bank_receipt
                            if capture_receipt is None:
                                capture_receipt = bank_receipt
                    except (OSError, json.JSONDecodeError):
                        pass
            finally:
                if source_validated and not (
                        control.get("source_stopped_before_receiver_recovery") is True and
                        control.get("radio_off_verified") is True):
                    _stop_source(source_ser, condition, control,
                                 force_stop=(capture_error is not None or
                                             control.get("initial_radio_off_verified") is not True))
                if source_validated and control.get("radio_off_verified") is True:
                    try:
                        clock_sync["source"]["post_exchanges"] = _collect_sync_exchanges(
                            source_ser, marker=b"T", command=b"TX SYNC\n")
                    except Exception as exc:
                        clock_sync["source"]["post_error"] = (
                            f"{type(exc).__name__}: {exc}")
                receiver_off = bool(
                    capture_receipt and capture_receipt.get("radio_off_verified") is True)
                if receiver_off:
                    try:
                        clock_sync["receiver"]["post_exchanges"] = _collect_sync_exchanges(
                            receiver_ser, marker=b"R", command=b"SYNC\n")
                    except Exception as exc:
                        clock_sync["receiver"]["post_error"] = (
                            f"{type(exc).__name__}: {exc}")
                try:
                    maps = {}
                    for name in ("source", "receiver"):
                        item = clock_sync[name]
                        if (len(item["pre_exchanges"]) < 2 or
                                len(item["post_exchanges"]) < 2):
                            raise ValueError(
                                f"{name} SYNC exchanges do not bracket the bank")
                        exchanges = item["pre_exchanges"] + item["post_exchanges"]
                        mapper = DeviceClockMap.fit(exchanges)
                        item["fit"] = mapper.report()
                        maps[name] = mapper
                    single_ok = all(
                        mapper.uncertainty_ns <= MAX_SYNC_MAP_UNCERTAINTY_NS
                        for mapper in maps.values())
                    combined_uncertainty = sum(
                        mapper.uncertainty_ns for mapper in maps.values())
                    combined_ok = combined_uncertainty <= MAX_COMBINED_SYNC_UNCERTAINTY_NS
                    clock_sync["combined_active_uncertainty_ns"] = combined_uncertainty
                    clock_sync["quality_gate"] = (
                        "PASS" if single_ok and combined_ok else "FAIL")
                    clock_sync["quality_gate_scope"] = (
                        "empirical software CPU-clock mapping envelope; not a formal "
                        "bound on path asymmetry or nonlinear drift")
                    control["clock_sync_gate"] = clock_sync["quality_gate"]
                    if clock_sync["quality_gate"] != "PASS" and capture_error is None:
                        capture_error = RuntimeError(
                            "empirical software clock-map uncertainty exceeded the frozen limit")
                except Exception as exc:
                    clock_sync["quality_gate"] = "FAIL"
                    clock_sync["fit_error"] = f"{type(exc).__name__}: {exc}"
                    control["clock_sync_gate"] = "FAIL"
                    if capture_error is None:
                        capture_error = RuntimeError(
                            f"could not fit bracketing CPU-clock SYNC exchanges: {exc}")
    except KeyboardInterrupt as exc:
        interrupted = True
        capture_error = RuntimeError("operator interruption; no additional capture will start")
        receipt["operation_error"] = {
            "type": type(exc).__name__, "message": str(exc),
        }
    except Exception as exc:
        if capture_error is None:
            capture_error = exc
            receipt["operation_error"] = {
                "type": type(exc).__name__, "message": str(exc),
            }

    receipt["source_control"] = control
    receipt["source_control_result"] = (
        "PASS" if control.get("radio_off_verified") is True and
        control.get("source_event_passed") is not False and
        (condition != "bounded-active" or control.get("source_event_passed") is True)
        else "FAIL")
    if capture_error is None and capture_receipt is not None and \
            capture_receipt.get("result") == "PASS" and \
            receipt["source_control_result"] == "PASS" and \
            clock_sync.get("quality_gate") == "PASS":
        receipt["result"] = "PASS"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with receipt_path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(receipt, indent=2, sort_keys=True) + "\n")

    if interrupted:
        raise KeyboardInterrupt
    if receipt["result"] != "PASS":
        causes = [
            f"capture: {capture_error}" if capture_error else None,
            f"source error: {control.get('stop_or_trace_error')}"
            if control.get("stop_or_trace_error") else None,
            f"source result: {receipt['source_control_result']}"
            if receipt["source_control_result"] != "PASS" else None,
        ]
        raise PulseEnvelopeBankError(
            "; ".join(item for item in causes if item) or
            "capture/source gates did not all pass", receipt_path)
    return receipt


def verify_bank32_off_port(port: str, identity_sha256: str) -> dict[str, Any]:
    """Issue the fixed runtime OFF command and independently verify INFO off."""
    validate_candidate_fingerprint(port, identity_sha256)
    with rawburst._connect(port, 115200, timeout=0.5) as ser:
        _write_full_line(ser, b"\n")
        before = rawburst_bank._read_info(ser)
        rawburst_bank._validate_info(before, baud=115200)
        _write_full_line(ser, b"OFF\n")
        off_line = rawburst._read_line(ser, time.monotonic() + 2.0, b"OFF ")
        if off_line.decode("ascii", errors="replace").strip() != "OFF ok":
            raise RuntimeError("BANK32 OFF acknowledgement failed")
        final = rawburst_bank._read_info(ser)
        rawburst_bank._validate_info(final, baud=115200)
        rawburst_bank._verify_off(final)
    return {
        "result": "PASS", "off_ack": "OFF ok", "radio_off_verified": True,
        "before": _public_bank_info(before), "final": _public_bank_info(final),
    }


def verify_tx_off_port(port: str, identity_sha256: str) -> dict[str, Any]:
    """Send the idempotent TX ESTOP command and verify final 0.1.24 INFO off."""
    validate_candidate_fingerprint(port, identity_sha256)
    with rawburst._connect(port, TX_BAUD, timeout=0.25) as ser:
        before = _read_info(ser)
        _validate_source_identity(before)
        stop_line: str | None = None
        stop_passed = False
        stop_fields: dict[str, str] = {}
        stop_error: str | None = None
        trace: dict[str, Any] | None = None
        stop_command_attempt_count = 0
        try:
            stop_command_attempt_count += 1
            _write_full_line(ser, TX_ESTOP)
            stop_line, _ = _read_prefix(ser, "TX_STOPPED ", 1.5)
            stop_passed, stop_fields = _safe_stop_line(stop_line)
            if before.get("radio") == "tx":
                trace_line, _ = _read_prefix(ser, "TX_BURST_TIMING ", 1.0)
                trace = parse_toneburst_timing_line(trace_line)
        except Exception as exc:
            stop_error = f"{type(exc).__name__}: {exc}"
            try:
                stop_command_attempt_count += 1
                _write_full_line(ser, TX_ESTOP)
            except Exception as retry_exc:
                stop_error += f"; ESTOP retry: {type(retry_exc).__name__}: {retry_exc}"
        try:
            final = _read_info(ser)
            _validate_source_profile(final)
            off_verified = _safe_off(final)
        except Exception as exc:
            final = {}
            off_verified = False
            stop_error = (stop_error + "; " if stop_error else "") + \
                f"final INFO: {type(exc).__name__}: {exc}"
    return {
        "result": "PASS" if stop_passed and off_verified else "FAIL",
        "stop_response": stop_line,
        "stop_command_attempt_count": stop_command_attempt_count,
        "stop_fields": stop_fields,
        "stop_error": stop_error,
        "trace": trace,
        "radio_off_verified": off_verified,
        "final_info": _public_info(final),
    }


def _public_bank_info(info: dict[str, Any]) -> dict[str, Any]:
    keys = ("firmware", "version", "chip", "cpu_mhz", "serial_baud", "radio",
            "channel", "center_mhz", "rx_pll_offset_units", "heap_free",
            "raw32_bank_capable", "raw32_bank_rows", "raw32_bank_samples_per_row")
    return {key: info[key] for key in keys if key in info}
