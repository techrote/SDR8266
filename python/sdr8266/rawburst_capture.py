"""Explicit-port host acquisition for the finite raw-burst ESP8266 specimen."""

from __future__ import annotations

import hashlib
import json
import math
import re
import time
import zlib
from contextlib import ExitStack
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path
from threading import RLock
from typing import Any, Protocol

from .rawburst import RAW_BURST_MAX_SAMPLES
from .rawburst_gates import (
    MIN_SOURCE_GATE_MARGIN_AFTER_RAW32_GO_US,
    MIN_SOURCE_GATE_MARGIN_AT_CAP20_WRITE_US,
)
from .rxwire import MAX_RX_PLL_OFFSET_UNITS, RX_PLL_OFFSET_UNIT_HZ
from .serialbench import _connect, validate_candidate, validate_candidate_fingerprint
from .txcontrol import (
    _public_info as _public_tx_info,
    _read_line as _read_tx_line,
    _read_tx_info,
    _reported_pll_offset_units,
    _safe_shutdown,
    _shutdown_fields_passed,
)

SUPPORTED_RAWBURST_SERIAL_BAUDS = frozenset({115200, 460800})
RAW32_ENCODING = "raw32-le-u32"
CAP20_ENCODING = "cap20-lsb-first-signed-10-bit-A-B"
RAWBURST_VERSION_TIMED_HEADER = {"0.1.2", "0.1.3", "0.1.4", "0.1.5", "0.1.6", "0.1.7"}
_PROFILE_COMPAT_LOCK = RLock()


def _serialize_profile_access(function: Any) -> Any:
    """Keep temporary version-parser compatibility profiles process-wide exclusive."""
    @wraps(function)
    def serialized(*args: Any, **kwargs: Any) -> Any:
        with _PROFILE_COMPAT_LOCK:
            return function(*args, **kwargs)
    return serialized


def _validate_serial_baud(baud: int) -> int:
    """Reject unprofiled rates before any serial port is inspected or opened."""
    if (not isinstance(baud, int) or isinstance(baud, bool) or
            baud not in SUPPORTED_RAWBURST_SERIAL_BAUDS):
        rates = ", ".join(str(rate) for rate in sorted(SUPPORTED_RAWBURST_SERIAL_BAUDS))
        raise ValueError(f"unsupported raw-burst serial baud {baud!r}; supported rates: {rates}")
    return baud


def _rawburst_serial_profile(info: dict[str, Any]) -> tuple[int, str, str]:
    version = info.get("version")
    reported_baud = info.get("serial_baud")
    serial_format = info.get("serial_format")
    if version == "0.1.5":
        if "serial_baud" not in info:
            raise RuntimeError("raw-burst 0.1.5 must report its runtime serial baud")
        if (not isinstance(reported_baud, int) or isinstance(reported_baud, bool) or
                reported_baud not in SUPPORTED_RAWBURST_SERIAL_BAUDS):
            raise RuntimeError(
                f"raw-burst 0.1.5 reports unsupported serial baud {reported_baud!r}"
            )
        if serial_format != "8N1":
            raise RuntimeError("raw-burst 0.1.5 must explicitly report serial format 8N1")
        return reported_baud, "8N1", "firmware-reported"

    expected_baud = 115200
    if "serial_baud" not in info:
        validation = "legacy-known-profile-default"
    else:
        validation = "firmware-reported"
        if (not isinstance(reported_baud, int) or isinstance(reported_baud, bool) or
                reported_baud != expected_baud):
            raise RuntimeError(
                f"raw-burst {version} reports serial baud {reported_baud!r}; "
                f"its pinned profile requires {expected_baud}"
            )
    if serial_format is None:
        serial_format = "8N1"
    if serial_format != "8N1":
        raise RuntimeError("raw-burst serial format must be 8N1")
    return expected_baud, "8N1", validation


def _capture_device_identity(info: dict[str, Any]) -> dict[str, Any]:
    """Preserve the firmware capabilities required to validate each RAW32 receipt."""
    device = {
        "firmware": info["firmware"],
        "version": info.get("version"),
        "chip": info["chip"],
        "cpu_mhz": info["cpu_mhz"],
        "flash_bytes": info.get("flash_bytes"),
        "capture_map_safe": info["map_safe"],
        "raw32_capable": info.get("raw32_capable") is True,
        "raw32_encoding": info.get("raw32_encoding"),
        "rx_pll_offset_readback_available": False,
        "phy_xtal_selector_initial_info": info.get("phy_xtal_selector"),
        "phy_xtal_selector_initial_info_known": info.get("phy_xtal_selector_known"),
    }
    if info.get("version") == "0.1.9":
        # Replay validation needs the one-shot capture protocol capabilities
        # advertised by the same pre-capture INFO snapshot.
        device["raw32_prepare_go"] = info.get("raw32_prepare_go") is True
        device["raw32_ready_lease_ms"] = info.get("raw32_ready_lease_ms")
    return device


class SerialLike(Protocol):
    def write(self, data: bytes) -> int: ...
    def flush(self) -> None: ...
    def readline(self) -> bytes: ...
    def read(self, size: int = 1) -> bytes: ...


def _read_line(ser: SerialLike, deadline: float, prefix: bytes) -> bytes:
    while time.monotonic() < deadline:
        line = ser.readline()
        if line.startswith(prefix):
            return line.rstrip(b"\r\n")
    raise TimeoutError(f"no serial response beginning {prefix.decode('ascii')!r}")


def _read_result_line(ser: SerialLike, deadline: float,
                      prefixes: tuple[bytes, ...]) -> bytes:
    while time.monotonic() < deadline:
        line = ser.readline()
        if line.startswith(prefixes):
            return line.rstrip(b"\r\n")
    names = ", ".join(prefix.decode("ascii") for prefix in prefixes)
    raise TimeoutError(f"no serial response beginning {names}")


def _read_exact(ser: SerialLike, count: int, deadline: float) -> bytes:
    result = bytearray()
    while len(result) < count and time.monotonic() < deadline:
        piece = ser.read(min(count - len(result), 1024))
        if piece:
            result.extend(piece)
    if len(result) != count:
        raise TimeoutError(f"truncated raw burst: received {len(result)} of {count} bytes")
    return bytes(result)


def _parse_info(line: bytes) -> dict[str, Any]:
    try:
        value = json.loads(line[len(b"INFO "):].decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("invalid INFO JSON from raw-burst firmware") from exc
    if not isinstance(value, dict):
        raise ValueError("raw-burst INFO response is not an object")
    return value


def _validate_rawburst_info(info: dict[str, Any], selected_baud: int = 115200) -> None:
    _validate_serial_baud(selected_baud)
    if info.get("firmware") != "sdr8266-rawburst":
        raise RuntimeError("selected port is not running the raw-burst specimen")
    if info.get("version") not in {"0.1.1", "0.1.2", "0.1.3", "0.1.4", "0.1.5", "0.1.6", "0.1.7"}:
        raise RuntimeError("raw-burst receiver requires firmware 0.1.1 through 0.1.7")
    if info.get("version") == "0.1.7" and (
            info.get("raw32_capable") is not True or
            info.get("raw32_encoding") != RAW32_ENCODING):
            raise RuntimeError("raw-burst 0.1.7 must advertise its RAW32 capability (raw32-le-u32)")
    if info.get("chip") != "ESP8266EX" or info.get("radio") != "off":
        raise RuntimeError("raw-burst status requires an ESP8266EX with radio off")
    if info.get("flash_bytes") != 4_194_304:
        raise RuntimeError("raw-burst specimen requires the identified 4 MiB ESP8266 board profile")
    expected_cpu_mhz = 160 if info.get("version") in {"0.1.4", "0.1.5"} else 80
    if info.get("cpu_mhz") != expected_cpu_mhz or info.get("map_safe") is not True:
        raise RuntimeError("raw-burst firmware clock or linked memory-map gate failed")
    if info.get("encoding") != "CAP20-LSB20-S10":
        raise RuntimeError("unexpected raw-burst sample encoding")
    if (info.get("rx_pll_offset_units") != 0 or
            info.get("rx_pll_offset_readback_available") is not False):
        raise RuntimeError("raw-burst status requires a centered RX PLL and honest readback status")
    expected_baud, _serial_format, _evidence = _rawburst_serial_profile(info)
    if selected_baud != expected_baud:
        raise RuntimeError(
            f"selected host baud {selected_baud} does not match firmware profile baud "
            f"{expected_baud} for raw-burst {info.get('version')}"
        )


def _request_rawburst_info(ser: SerialLike, attempts: int = 3,
                           timeout_s: float = 2.0) -> dict[str, Any]:
    if attempts < 1 or timeout_s <= 0:
        raise ValueError("raw-burst INFO retry count and timeout must be positive")
    last_timeout: TimeoutError | None = None
    for _attempt in range(attempts):
        reset_input = getattr(ser, "reset_input_buffer", None)
        if callable(reset_input):
            reset_input()
        ser.write(b"INFO?\n")
        ser.flush()
        try:
            return _parse_info(_read_line(ser, time.monotonic() + timeout_s, b"INFO "))
        except TimeoutError as exc:
            last_timeout = exc
    raise TimeoutError("raw-burst INFO query timed out after startup retry") from last_timeout


@_serialize_profile_access
def identify_rawburst_port(port: str, baud: int = 115200) -> dict[str, Any]:
    """Read one rawburst INFO reply and require the receiver to be radio-off."""
    _validate_serial_baud(baud)
    validate_candidate(port)
    with _connect(port, baud, timeout=0.25) as ser:
        info = _request_rawburst_info(ser)
    _validate_rawburst_info(info, selected_baud=baud)
    return info


@_serialize_profile_access
def emergency_rawburst_off(port: str, baud: int = 115200) -> dict[str, Any]:
    """Identity-gate the rawburst OFF command, then verify radio-off and center."""
    selected_baud = _validate_serial_baud(baud)
    validate_candidate(port)
    with _connect(port, selected_baud, timeout=0.5) as ser:
        before = _request_rawburst_info(ser)
        version = before.get("version")
        _validate_serial_baud(selected_baud)
        expected_cpu = 160 if version in {"0.1.4", "0.1.5"} else 80
        if (before.get("firmware") != "sdr8266-rawburst" or
                version not in {"0.1.1", "0.1.2", "0.1.3", "0.1.4", "0.1.5", "0.1.6", "0.1.7"} or
                before.get("chip") != "ESP8266EX" or
                before.get("flash_bytes") != 4_194_304 or
                before.get("cpu_mhz") != expected_cpu or
                before.get("map_safe") is not True or
                before.get("encoding") != "CAP20-LSB20-S10"):
            raise RuntimeError("refusing receiver OFF: current port is not a reviewed rawburst ESP8266")
        expected_baud, _format, _source = _rawburst_serial_profile(before)
        if expected_baud != selected_baud:
            raise RuntimeError("refusing receiver OFF: host baud does not match identified rawburst profile")
        if version == "0.1.7" and (before.get("raw32_capable") is not True or
                                   before.get("raw32_encoding") != RAW32_ENCODING):
            raise RuntimeError("refusing receiver OFF: rawburst 0.1.7 capability identity is incomplete")
        ser.write(b"OFF\n")
        ser.flush()
        acknowledgement = _read_line(ser, time.monotonic() + 2.0, b"OFF ").decode("ascii")
        if acknowledgement != "OFF ok":
            raise RuntimeError(f"receiver OFF command failed: {acknowledgement!r}")
        ser.write(b"INFO?\n")
        ser.flush()
        info = _parse_info(_read_line(ser, time.monotonic() + 2.0, b"INFO "))
    _validate_rawburst_info(info, selected_baud=selected_baud)
    if info.get("radio") != "off" or info.get("rx_pll_offset_units") != 0:
        raise RuntimeError("receiver OFF/status check did not confirm radio-off and centered state")
    return {"off_ack": acknowledgement, "firmware": info,
            "radio_off_verified": True, "centered": True}


@_serialize_profile_access
def capture_on_serial(ser: SerialLike, output_path: Path, *, channel: int,
                      sample_count: int, sample_rate_hz: float,
                      source_label: str, baud: int = 115200,
                      capture_port: str | None = None,
                      timeout_s: float = 10.0,
                      source_start: Any = None, source_finish: Any = None,
                      source_abort: Any = None,
                      source_capture_guard: Any = None,
                      receiver_prepare: Any = None,
                      source_post_capture_check: Any = None,
                      source_finish_after_data_header: bool = False,
                      source_pll_offset_units: int = 0,
                      receiver_pll_offset_units: int = 0,
                      source_off_control: bool = False,
                      capture_encoding: str = "cap20",
                      max_command_recognition_to_capture_start_cycles: int = 79_999,
                      capture_port_usb_identity_sha256: str | None = None,
                      source_port_usb_identity_sha256: str | None = None) -> dict[str, Any]:
    """Capture one finite CAP20 or capability-gated RAW32 burst with a checked receipt."""
    _validate_serial_baud(baud)
    if capture_encoding not in {"cap20", "raw32"}:
        raise ValueError("capture_encoding must be 'cap20' or 'raw32'")
    if receiver_prepare is not None and not callable(receiver_prepare):
        raise ValueError("receiver_prepare must be a callable hook when provided")
    if source_post_capture_check is not None and not callable(source_post_capture_check):
        raise ValueError("source_post_capture_check must be a callable hook when provided")
    if (not isinstance(max_command_recognition_to_capture_start_cycles, int) or
            isinstance(max_command_recognition_to_capture_start_cycles, bool) or
            not 1 <= max_command_recognition_to_capture_start_cycles <= 0xFFFFFFFF):
        raise ValueError("timed-header counter limit must be a positive uint32 value")
    if not 1 <= channel <= 13:
        raise ValueError("channel must be 1..13 (2.4 GHz ISM channels only)")
    if not 2 <= sample_count <= RAW_BURST_MAX_SAMPLES:
        raise ValueError(f"sample_count must be 2..{RAW_BURST_MAX_SAMPLES}")
    if not math.isfinite(sample_rate_hz) or sample_rate_hz <= 0:
        raise ValueError("sample_rate_hz must be finite and positive")
    if (not isinstance(source_pll_offset_units, int)
            or isinstance(source_pll_offset_units, bool)
            or abs(source_pll_offset_units) > MAX_RX_PLL_OFFSET_UNITS):
        raise ValueError(
            f"source PLL offset must be an integer in -{MAX_RX_PLL_OFFSET_UNITS}..{MAX_RX_PLL_OFFSET_UNITS}"
        )
    if source_pll_offset_units and source_start is None:
        raise ValueError("a nonzero source PLL offset requires a controlled TX source")
    if (not isinstance(receiver_pll_offset_units, int)
            or isinstance(receiver_pll_offset_units, bool)
            or abs(receiver_pll_offset_units) > MAX_RX_PLL_OFFSET_UNITS):
        raise ValueError(
            f"receiver PLL offset must be an integer in -{MAX_RX_PLL_OFFSET_UNITS}..{MAX_RX_PLL_OFFSET_UNITS}"
        )
    if not isinstance(source_off_control, bool):
        raise ValueError("source_off_control must be a boolean")
    if source_off_control and source_start is not None:
        raise ValueError("a source-off control cannot start a controlled source")
    if receiver_pll_offset_units and source_start is None and not source_off_control:
        raise ValueError("a nonzero receiver PLL offset requires a controlled TX source")
    if source_capture_guard is not None and source_start is None:
        raise ValueError("a source capture guard requires a controlled TX source")
    if not isinstance(source_finish_after_data_header, bool):
        raise ValueError("source_finish_after_data_header must be a boolean")
    if source_finish_after_data_header and source_finish is None:
        raise ValueError("finishing after the data header requires a controlled source stop handler")
    if not source_label or not source_label.strip():
        raise ValueError("source_label is required; use a controlled owned test source")
    if capture_port is not None and not capture_port.strip():
        raise ValueError("capture_port must be non-empty when provided")
    for identity in (capture_port_usb_identity_sha256, source_port_usb_identity_sha256):
        if identity is not None and not re.fullmatch(r"[0-9A-Fa-f]{64}", identity):
            raise ValueError("USB hardware identity fingerprints must be SHA-256 hex strings")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    info = _request_rawburst_info(ser)
    _validate_rawburst_info(info, selected_baud=baud)
    if capture_encoding == "raw32" and (
            info.get("raw32_capable") is not True or
            info.get("raw32_encoding") != RAW32_ENCODING):
        raise RuntimeError("selected raw-burst firmware does not advertise raw32-le-u32 capability")
    serial_baud, serial_format, serial_baud_validation = _rawburst_serial_profile(info)
    rawburst_version = info.get("version")

    source_control: dict[str, Any] | None = None
    receiver_preparation: dict[str, Any] | None = None
    source_post_capture_status: dict[str, Any] | None = None
    source_gate_remaining_lower_bound_us: int | None = None
    source_guard_reply_monotonic_ns: int | None = None
    source_finish_called = False
    source_stop_request_monotonic_ns: int | None = None
    source_stop_ack_monotonic_ns: int | None = None
    source_finish_complete_monotonic_ns: int | None = None
    init_ack = ""
    receiver_phy_xtal_selector: int | None = None
    try:
        ser.write(f"INIT {channel} {receiver_pll_offset_units}\n".encode("ascii"))
        ser.flush()
        init = _read_line(ser, time.monotonic() + 3.0, b"INIT ").decode("ascii")
        init_offset = re.search(r"(?:^|\s)rx_pll_offset_units=(-?\d+)(?:\s|$)", init)
        init_selector = re.search(
            r"(?:^|\s)phy_xtal_selector_sampled=(\d+)(?:\s|$)", init)
        init_helper_called = re.search(
            r"(?:^|\s)requested_offset_helper_called=(true|false)(?:\s|$)", init)
        if (not init.startswith("INIT ok ") or init_offset is None or
                int(init_offset.group(1)) != receiver_pll_offset_units or
                "pll_offset_readback=false" not in init):
            raise RuntimeError(f"receiver initialization failed: {init}")
        if init_selector is not None:
            receiver_phy_xtal_selector = int(init_selector.group(1))
        if rawburst_version == "0.1.6":
            if (receiver_phy_xtal_selector not in {0, 1, 2} or
                    init_helper_called is None or
                    (init_helper_called.group(1) == "true") !=
                    (receiver_pll_offset_units != 0)):
                raise RuntimeError("raw-burst 0.1.6 did not report its sampled selector/requested-offset helper state")
        init_ack = init

        if receiver_prepare is not None:
            prepared = receiver_prepare()
            if not isinstance(prepared, dict):
                raise RuntimeError("receiver prepare hook returned no structured readiness record")
            receiver_preparation = dict(prepared)
            source_control = {"receiver_prepare": receiver_preparation}

        if source_start is not None:
            source_control = source_control or {}
            source_control["start"] = source_start()
        if source_capture_guard is not None:
            guard = source_capture_guard()
            if not isinstance(guard, dict):
                raise RuntimeError("source capture guard returned no structured readback")
            guard = dict(guard)
            source_guard_reply_monotonic_ns = guard.pop(
                "_host_reply_monotonic_ns", time.perf_counter_ns())
            raw_remaining = guard.get("remaining_us_lower_bound_at_host_reply")
            if isinstance(raw_remaining, int) and not isinstance(raw_remaining, bool):
                source_gate_remaining_lower_bound_us = raw_remaining
            source_control = source_control or {}
            source_control["capture_gate_check"] = guard

        cap_request_started = time.perf_counter()
        cap_request_write_monotonic_ns = time.perf_counter_ns()
        if (receiver_preparation is not None and source_start is not None and
                source_guard_reply_monotonic_ns is not None):
            wire_time_us = receiver_preparation.get(
                "go_command_wire_time_estimate_us")
            if (source_gate_remaining_lower_bound_us is None or
                    not isinstance(wire_time_us, int) or isinstance(wire_time_us, bool) or
                    wire_time_us < 1):
                raise RuntimeError("PREPARE/GO active-source path lacks bounded gate and GO wire-time evidence")
            query_reply_to_write_us = math.ceil(
                (cap_request_write_monotonic_ns - source_guard_reply_monotonic_ns) / 1000.0)
            estimated_remaining_after_go_line_us = (
                source_gate_remaining_lower_bound_us - query_reply_to_write_us - wire_time_us)
            if estimated_remaining_after_go_line_us < MIN_SOURCE_GATE_MARGIN_AFTER_RAW32_GO_US:
                raise RuntimeError(
                    "source gate margin was insufficient after host delay and complete RAW32 GO line: "
                    f"remaining_lower_bound_us={source_gate_remaining_lower_bound_us}, "
                    f"reply_to_write_us={query_reply_to_write_us}, wire_time_estimate_us={wire_time_us}, "
                    f"estimated_remaining_after_go_us={estimated_remaining_after_go_line_us}"
                )
            source_control = source_control or {}
            source_control["capture_gate_go_admission"] = {
                "host_reply_to_go_write_us": query_reply_to_write_us,
                "go_line_wire_time_estimate_us": wire_time_us,
                "estimated_remaining_after_go_line_us": estimated_remaining_after_go_line_us,
                "required_remaining_after_go_line_us": MIN_SOURCE_GATE_MARGIN_AFTER_RAW32_GO_US,
                "result": "PASS",
                "clock_scope": "host-estimated query-reply-to-adapter-write interval plus calculated 8N1 command duration; adapter/USB queue latency and RF/sample timing are not independently bounded",
            }
        command_name = "RAW32" if capture_encoding == "raw32" else "CAP20"
        data_prefix = b"RAW32DATA " if capture_encoding == "raw32" else b"DATA "
        end_prefix = b"RAW32END " if capture_encoding == "raw32" else b"END "
        ser.write(f"{command_name} {sample_count}\n".encode("ascii"))
        ser.flush()
        data_line = _read_result_line(ser, time.monotonic() + timeout_s,
                                      (data_prefix, b"ERR "))
        data_header_received_monotonic_ns = time.perf_counter_ns()
        if data_line.startswith(b"ERR "):
            raise RuntimeError(data_line.decode("ascii", errors="replace"))
        fields = data_line.decode("ascii").split()
        expected_header = "RAW32DATA" if capture_encoding == "raw32" else "DATA"
        if not fields or fields[0] != expected_header:
            raise ValueError(f"malformed {expected_header} header marker")
        expected_data_fields = 5 if rawburst_version in RAWBURST_VERSION_TIMED_HEADER else 4
        if len(fields) != expected_data_fields:
            raise ValueError(f"malformed {expected_header} header")
        received_count = int(fields[1], 10)
        expected_crc = int(fields[2], 16)
        capture_cycles = int(fields[3], 10)
        command_recognition_to_capture_start_cycles = (
            int(fields[4], 10) if rawburst_version in RAWBURST_VERSION_TIMED_HEADER
            else None
        )
        if received_count != sample_count:
            raise ValueError("device returned a different sample count")
        if not 0 < capture_cycles <= 0xFFFFFFFF:
            raise ValueError(f"{command_name} capture counter is outside its uint32 field")
        if (command_recognition_to_capture_start_cycles is not None and
                not 0 < command_recognition_to_capture_start_cycles <=
                max_command_recognition_to_capture_start_cycles):
            raise ValueError(
                f"{command_name} command-to-capture-start counter is outside its configured range"
            )
        if source_finish_after_data_header and source_finish is not None:
            source_control = source_control or {}
            finish_result = source_finish()
            if isinstance(finish_result, dict):
                finish_result = dict(finish_result)
                source_stop_request_monotonic_ns = finish_result.pop(
                    "_host_stop_request_monotonic_ns", None)
                source_stop_ack_monotonic_ns = finish_result.pop(
                    "_host_stop_ack_received_monotonic_ns", None)
            source_control["finish"] = finish_result
            source_finish_complete_monotonic_ns = time.perf_counter_ns()
            source_finish_called = True
        payload_size = sample_count * 4 if capture_encoding == "raw32" else (sample_count * 20 + 7) // 8
        payload = _read_exact(ser, payload_size, time.monotonic() + timeout_s)
        payload_complete = time.perf_counter()
        actual_crc = zlib.crc32(payload) & 0xffffffff
        if actual_crc != expected_crc:
            raise ValueError(f"{command_name} payload CRC-32 mismatch")
        end_line = _read_line(ser, time.monotonic() + 2.0, end_prefix).decode("ascii")
        end_complete = time.perf_counter()
        ending = dict(re.findall(r"([a-z_]+)=([0-9]+)", end_line))
        if (int(ending.get("changed", -1)) != sample_count or
                int(ending.get("outside", -1)) != 0 or
                int(ending.get("guard", -1)) != 0 or
                int(ending.get("radio_off", -1)) != 1):
            raise RuntimeError("capture integrity or post-capture radio-off check failed")
        if capture_encoding == "raw32" and int(ending.get("seq", 0)) <= 0:
            raise ValueError("RAW32 trailer has no valid capture sequence")
        if source_finish is not None and not source_finish_called:
            source_control = source_control or {}
            finish_result = source_finish()
            if isinstance(finish_result, dict):
                finish_result = dict(finish_result)
                source_stop_request_monotonic_ns = finish_result.pop(
                    "_host_stop_request_monotonic_ns", None)
                source_stop_ack_monotonic_ns = finish_result.pop(
                    "_host_stop_ack_received_monotonic_ns", None)
            source_control["finish"] = finish_result
    except (Exception, KeyboardInterrupt) as exc:
        recovery: dict[str, Any] = {}
        if receiver_preparation is not None:
            recovery["receiver_preparation"] = receiver_preparation
        try:
            ser.write(b"OFF\n")
            ser.flush()
            off_ack = _read_line(ser, time.monotonic() + 2.0, b"OFF ").decode("ascii")
            ser.write(b"INFO?\n")
            ser.flush()
            shutdown_info = _parse_info(
                _read_line(ser, time.monotonic() + 2.0, b"INFO "))
            receiver_radio_off = shutdown_info.get("radio") == "off"
            receiver_centered = (
                shutdown_info.get("rx_pll_offset_units") == 0 and
                (not receiver_pll_offset_units or
                 shutdown_info.get("rx_pll_center_restore_issued") is True)
            )
            recovery["receiver"] = {
                "off_ack": off_ack,
                "radio_off_verified": receiver_radio_off,
                "pll_center_verified": receiver_centered,
                "center_restore_issued": shutdown_info.get(
                    "rx_pll_center_restore_issued", False),
            }
        except Exception as recovery_exc:
            recovery["receiver"] = {
                "radio_off_verified": False,
                "pll_center_verified": False,
                "error": f"{type(recovery_exc).__name__}: {recovery_exc}",
            }
        if source_abort is not None:
            try:
                result = source_abort()
                recovery["source"] = result if isinstance(result, dict) else {
                    "radio_off_verified": False,
                    "response_type": type(result).__name__,
                }
            except Exception as recovery_exc:
                recovery["source"] = {
                    "radio_off_verified": False,
                    "error": f"{type(recovery_exc).__name__}: {recovery_exc}",
                }
        try:
            setattr(exc, "capture_recovery", recovery)
        except Exception:
            pass
        raise

    ser.write(b"INFO?\n")
    ser.flush()
    try:
        post = _parse_info(_read_line(ser, time.monotonic() + 2.0, b"INFO "))
        if post.get("radio") != "off":
            raise RuntimeError("post-capture identity check did not report radio off")
        if post.get("rx_pll_offset_units") != 0:
            raise RuntimeError("post-capture RX PLL state did not report center")
        if receiver_pll_offset_units and post.get("rx_pll_center_restore_issued") is not True:
            raise RuntimeError("post-capture RX PLL center restore was not issued")
    except Exception:
        try:
            ser.write(b"OFF\n")
            ser.flush()
        except Exception:
            pass
        raise

    if source_post_capture_check is not None:
        try:
            post_capture_result = source_post_capture_check()
            if not isinstance(post_capture_result, dict):
                source_post_capture_status = {
                    "result": "FAIL",
                    "error": "post-capture source check returned no structured status",
                }
            else:
                source_post_capture_status = dict(post_capture_result)
                source_post_capture_status.setdefault("result", "PASS")
        except Exception as exc:
            # Preserve a valid receiver payload and its integrity result while
            # making the independent source-state gate failure durable.
            source_post_capture_status = {
                "result": "FAIL",
                "error": f"{type(exc).__name__}: {exc}",
            }

    output_path.write_bytes(payload)
    digest = hashlib.sha256(payload).hexdigest().upper()
    receipt = {
        "mission": "SDR8266-RX-001",
        "claim_class": "PHYSICAL-FINITE-RAWBURST",
        "result": "PASS",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "device": _capture_device_identity(info),
        "capture_port": capture_port,
        "capture_port_usb_identity_sha256": capture_port_usb_identity_sha256,
        "source_port_usb_identity_sha256": source_port_usb_identity_sha256,
        "serial_baud": serial_baud,
        "serial_format": serial_format,
        "serial_baud_validation": serial_baud_validation,
        "channel": channel,
        "center_frequency_hz_nominal": 2_412_000_000 + (channel - 1) * 5_000_000,
        "frequency_status": "configured Wi-Fi channel center; not independently calibrated",
        "sample_count": sample_count,
        "received_sample_count": received_count,
        "payload_crc32_expected": f"{expected_crc:08X}",
        "payload_crc32_actual": f"{actual_crc:08X}",
        "capture_end_checks": {
            "changed": int(ending["changed"]),
            "outside": int(ending["outside"]),
            "guard": int(ending["guard"]),
            "radio_off": int(ending["radio_off"]),
        },
        "capture_integrity_gates": {
            "firmware_success_path": True,
            "crc32_match": actual_crc == expected_crc,
            "exact_sample_count": received_count == sample_count,
            "outside_buffer_zero": int(ending["outside"]) == 0,
            "guard_zero": int(ending["guard"]) == 0,
            "target_unwritten_and_overrun_error_gates_passed": True,
            "radio_off": int(ending["radio_off"]) == 1,
            "scope": (
                f"Target emits {expected_header} only when capture() returns success; its source checks count, "
                "unwritten words, overrun/guard region, and radio-off before payload delivery."
            ),
        },
        "sample_rate_hz_user_supplied": float(sample_rate_hz),
        "sample_rate_is_physical_measurement": False,
        "capture_counter_start_to_done_cpu_cycles": capture_cycles,
        "capture_counter_start_to_done_scope": (
            "CCOUNT starts after the armed register read and immediately before the pulse write; it ends when DONE is first observed and includes pulse assert/deassert writes and status polling"
            if rawburst_version in {"0.1.1", "0.1.3", "0.1.4", "0.1.5", "0.1.6", "0.1.7", "0.1.9"} else
            "CCOUNT starts before count/arm/pulse register writes and ends when DONE is first observed; it includes those setup writes and status polling"
        ),
        "command_recognition_to_capture_counter_start_cpu_cycles": command_recognition_to_capture_start_cycles,
        "command_recognition_to_capture_start_counter_limit_cycles": (
            max_command_recognition_to_capture_start_cycles
            if command_recognition_to_capture_start_cycles is not None else None),
        "command_recognition_to_capture_counter_start_cpu_mhz_reported": info.get("cpu_mhz"),
        "command_recognition_to_capture_counter_start_scope": (
            "CCOUNT baseline is sampled after complete RAW32 GO syntax, sequence/nonce, and lease validation; it ends after the armed-register read before the pulse. It covers receiver preflight and arm setup but excludes the pre-source PREPARE fill/readback; it is not an RF sample clock"
            if rawburst_version == "0.1.9" else
            "CCOUNT starts when a complete CAP20 line is recognized and ends after the armed register read before the pulse; includes count validation, receiver preflight, interrupt masking, sentinel initialization, and count/arm register setup"
            if rawburst_version in {"0.1.2", "0.1.3", "0.1.4", "0.1.5", "0.1.6", "0.1.7"} else None
        ),
        "encoding": RAW32_ENCODING if capture_encoding == "raw32" else CAP20_ENCODING,
        "complex_convention": "I=A/512, Q=-B/512",
        "normalization": (
            "dimensionless signed 10-bit A/B codes from low 20 word bits; upper 12 bits are opaque"
            if capture_encoding == "raw32" else
            "dimensionless signed 10-bit codes; not calibrated RF amplitude"
        ),
        "payload_file": output_path.as_posix(),
        "payload_bytes": len(payload),
        "payload_sha256": digest,
        "transport_timing": {
            "start_event": ("host adapter attempted the one-shot RAW32 GO token line"
                            if rawburst_version == "0.1.9" else
                            f"host wrote {command_name} request line"),
            "payload_complete_ms": (payload_complete - cap_request_started) * 1000.0,
            "end_line_complete_ms": (end_complete - cap_request_started) * 1000.0,
            "request_to_payload_effective_kbps":
                len(payload) * 8.0 / (payload_complete - cap_request_started) / 1000.0,
            "scope": "includes target capture, header, UART delivery and host scheduling; not pure UART baud goodput",
        },
        "source_label": source_label.strip(),
        "source_rf_stimulus_commanded_by_capture_host": source_start is not None,
        "source_off_control": source_off_control,
        "source_post_capture_status": source_post_capture_status,
        "source_state_scope": (
            "capture host invoked a controlled source callback; see source_control"
            if source_start is not None else
            ("preregistered source-off control; independent transmitter status is linked by the run receipt; "
             "ambient RF presence was not characterized" if source_off_control else
             "no host-controlled source command was issued; ambient RF presence was not characterized")
        ),
        "source_pll_offset_units_requested": source_pll_offset_units,
        "source_pll_offset_hz_requested": source_pll_offset_units * RX_PLL_OFFSET_UNIT_HZ,
        "receiver_pll_offset_units_requested": receiver_pll_offset_units,
        "receiver_pll_offset_hz_requested_nominal": receiver_pll_offset_units * RX_PLL_OFFSET_UNIT_HZ,
        "receiver_pll_offset_hardware_readback": False,
        "receiver_pll_offset_init_ack": init_ack,
        "receiver_phy_xtal_selector_sampled": receiver_phy_xtal_selector,
        "receiver_requested_offset_helper_called": (
            init_helper_called.group(1) == "true" if init_helper_called else None),
        "receiver_pll_center_restore_issued": bool(
            post.get("rx_pll_center_restore_issued", False)),
        "receiver_preparation": receiver_preparation,
        "radio_state_after_capture": "off",
        "continuity_status": "finite snapshot; inter-capture gaps and sample clock unmeasured",
        "scope": "Target capture and transport checks passed; no absolute RF, calibrated sensitivity, bandwidth, or compliance claim.",
    }
    if capture_encoding == "raw32":
        receipt["capture_sequence"] = int(ending["seq"])
        receipt["payload_crc32_algorithm"] = "CRC-32/ISO-HDLC over all four little-endian bytes per sample word"
        receipt["upper_word_bits_interpretation"] = (
            "bits 20..31 are transported verbatim but remain opaque; they are not treated as sample extension bits"
        )
    if source_control is not None:
        if source_guard_reply_monotonic_ns is not None:
            capture_command = "RAW32" if capture_encoding == "raw32" else "CAP20"
            capture_timing = {
                "capture_command": capture_command,
                "gate_readback_reply_to_capture_command_write_ms": max(
                    0.0, (cap_request_write_monotonic_ns -
                          source_guard_reply_monotonic_ns) / 1_000_000.0),
                "gate_readback_reply_to_data_header_ms": max(
                    0.0, (data_header_received_monotonic_ns -
                          source_guard_reply_monotonic_ns) / 1_000_000.0),
                "capture_command_write_to_data_header_ms": max(
                    0.0, (data_header_received_monotonic_ns -
                          cap_request_write_monotonic_ns) / 1_000_000.0),
                "source_finish_after_data_header": source_finish_called,
                "data_header_to_source_stop_command_write_ms": (
                    max(0.0, (source_stop_request_monotonic_ns -
                              data_header_received_monotonic_ns) / 1_000_000.0)
                    if source_stop_request_monotonic_ns is not None else None
                ),
                "data_header_to_source_stop_ack_received_ms": (
                    max(0.0, (source_stop_ack_monotonic_ns -
                              data_header_received_monotonic_ns) / 1_000_000.0)
                    if source_stop_ack_monotonic_ns is not None else None
                ),
                "data_header_to_source_finish_callback_complete_ms": (
                    max(0.0, (source_finish_complete_monotonic_ns -
                              data_header_received_monotonic_ns) / 1_000_000.0)
                    if source_finish_complete_monotonic_ns is not None else None
                ),
                # Kept for existing scan receipts: this includes the complete
                # source callback, including its post-stop INFO verification.
                "data_header_to_source_stop_complete_ms": (
                    max(0.0, (source_finish_complete_monotonic_ns -
                              data_header_received_monotonic_ns) / 1_000_000.0)
                    if source_finish_complete_monotonic_ns is not None else None
                ),
                "clock": "host monotonic; bounds host events only",
            }
            if capture_encoding == "cap20":
                capture_timing["gate_readback_reply_to_cap20_write_ms"] = (
                    capture_timing["gate_readback_reply_to_capture_command_write_ms"])
                capture_timing["cap20_write_to_data_header_ms"] = (
                    capture_timing["capture_command_write_to_data_header_ms"])
            source_control["capture_timing"] = capture_timing
        receipt["source_control"] = source_control
    receipt_path = output_path.with_suffix(output_path.suffix + ".capture.json")
    receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                            encoding="utf-8", newline="\n")
    receipt["receipt_file"] = receipt_path.as_posix()
    return receipt


@_serialize_profile_access
def capture_port(port: str, output_path: Path, *, channel: int,
                 sample_count: int, sample_rate_hz: float,
                 source_label: str, baud: int = 115200,
                 timeout_s: float = 10.0,
                 source_port: str | None = None,
                 source_pll_offset_units: int = 0,
                 receiver_pll_offset_units: int = 0,
                 source_off_control: bool = False,
                 source_symbol_index: int | None = None,
                 source_signal_mode: str = "ook",
                 capture_encoding: str = "cap20",
                 capture_port_usb_identity_sha256: str | None = None,
                 source_port_usb_identity_sha256: str | None = None) -> dict[str, Any]:
    """Open explicit CH340 ports and acquire one snapshot, optionally with a fixed peer burst."""
    if source_port and source_port.casefold() == port.casefold():
        raise ValueError("receiver and source must use two different ESP8266 ports")
    _validate_serial_baud(baud)
    if capture_encoding not in {"cap20", "raw32"}:
        raise ValueError("capture_encoding must be 'cap20' or 'raw32'")
    if source_port and channel != 1:
        raise ValueError("the built-in fixed toneburst source is channel 1 / 2412 MHz")
    if (not isinstance(source_pll_offset_units, int)
            or isinstance(source_pll_offset_units, bool)
            or abs(source_pll_offset_units) > MAX_RX_PLL_OFFSET_UNITS):
        raise ValueError(
            f"source PLL offset must be an integer in -{MAX_RX_PLL_OFFSET_UNITS}..{MAX_RX_PLL_OFFSET_UNITS}"
        )
    if source_pll_offset_units and not source_port:
        raise ValueError("a nonzero source PLL offset requires --source-port")
    if (not isinstance(receiver_pll_offset_units, int)
            or isinstance(receiver_pll_offset_units, bool)
            or abs(receiver_pll_offset_units) > MAX_RX_PLL_OFFSET_UNITS):
        raise ValueError(
            f"receiver PLL offset must be an integer in -{MAX_RX_PLL_OFFSET_UNITS}..{MAX_RX_PLL_OFFSET_UNITS}"
        )
    if not isinstance(source_off_control, bool):
        raise ValueError("source_off_control must be a boolean")
    if source_off_control and source_port:
        raise ValueError("source_off_control cannot be combined with --source-port")
    if receiver_pll_offset_units and not source_port and not source_off_control:
        raise ValueError("a nonzero receiver PLL offset requires --source-port")
    if (source_symbol_index is not None and
            (not isinstance(source_symbol_index, int) or isinstance(source_symbol_index, bool)
             or source_symbol_index not in {0, 1} or not source_port)):
        raise ValueError("source_symbol_index must be 0 or 1 and requires --source-port")
    if source_signal_mode not in {"ook", "ask-level"}:
        raise ValueError("source_signal_mode must be 'ook' or 'ask-level'")
    if source_signal_mode != "ook" and source_symbol_index is None:
        raise ValueError("a non-default source signal mode requires --source-symbol-index")
    if capture_port_usb_identity_sha256 is not None:
        validate_candidate_fingerprint(port, capture_port_usb_identity_sha256)
    else:
        validate_candidate(port)
    if source_port:
        if source_port_usb_identity_sha256 is not None:
            validate_candidate_fingerprint(source_port, source_port_usb_identity_sha256)
        else:
            validate_candidate(source_port)
    with ExitStack() as stack:
        ser = stack.enter_context(_connect(port, baud, timeout=0.25))
        if source_port is None:
            return capture_on_serial(ser, output_path, channel=channel,
                                     sample_count=sample_count,
                                     sample_rate_hz=sample_rate_hz,
                                     source_label=source_label,
                                     baud=baud,
                                     capture_port=port,
                                     timeout_s=timeout_s,
                                     source_pll_offset_units=source_pll_offset_units,
                                     receiver_pll_offset_units=receiver_pll_offset_units,
                                     source_off_control=source_off_control,
                                     capture_encoding=capture_encoding,
                                     capture_port_usb_identity_sha256=capture_port_usb_identity_sha256,
                                     source_port_usb_identity_sha256=source_port_usb_identity_sha256)
        tx_ser = stack.enter_context(_connect(source_port, 115200, timeout=0.25))
        if source_symbol_index is not None:
            peer = FixedAskFramePeer(
                tx_ser, source_pll_offset_units, symbol_index=source_symbol_index,
                signal_mode=source_signal_mode,
            )
            peer.preflight()
            return capture_on_serial(
                ser, output_path, channel=channel, sample_count=sample_count,
                sample_rate_hz=sample_rate_hz, source_label=source_label,
                baud=baud,
                capture_port=port,
                timeout_s=timeout_s, source_start=peer.start,
                source_finish=peer.finish, source_abort=peer.abort,
                source_capture_guard=peer.verify_capture_gate,
                source_finish_after_data_header=True,
                source_pll_offset_units=source_pll_offset_units,
                receiver_pll_offset_units=receiver_pll_offset_units,
                capture_encoding=capture_encoding,
                capture_port_usb_identity_sha256=capture_port_usb_identity_sha256,
                source_port_usb_identity_sha256=source_port_usb_identity_sha256)
        peer = FixedToneburstPeer(tx_ser, source_pll_offset_units)
        peer.preflight()
        return capture_on_serial(
            ser, output_path, channel=channel, sample_count=sample_count,
            sample_rate_hz=sample_rate_hz, source_label=source_label,
            baud=baud,
            capture_port=port,
            timeout_s=timeout_s, source_start=peer.start,
            source_finish=peer.finish, source_abort=peer.abort,
            source_capture_guard=peer.verify_capture_gate,
            source_pll_offset_units=source_pll_offset_units,
            receiver_pll_offset_units=receiver_pll_offset_units,
            capture_encoding=capture_encoding,
            capture_port_usb_identity_sha256=capture_port_usb_identity_sha256,
            source_port_usb_identity_sha256=source_port_usb_identity_sha256)


class FixedToneburstPeer:
    """Fixed channel-1, finite capture-window source for rawburst experiments."""

    def __init__(self, ser: Any, pll_offset_units: int = 0) -> None:
        self.ser = ser
        self.pll_offset_units = pll_offset_units
        self.initial_info: dict[str, Any] | None = None
        self._pending_stop_lines: list[str] = []

    def preflight(self) -> dict[str, Any]:
        info = _read_tx_info(self.ser)
        if (info.get("firmware") != "sdr8266-tx-fixed-2412" or
                info.get("version") not in {"0.1.18", "0.1.19", "0.1.20"} or
                "rawburst-window" not in set(
                    str(info.get("capabilities", "")).split(",")) or
                info.get("chip") != "ESP8266EX" or
                info.get("cpu_mhz") != 80 or
                info.get("flash_bytes") != 4_194_304 or
                not _safe_shutdown(info)):
            raise RuntimeError("source port must be the 80 MHz / 4 MiB ESP8266 TX 0.1.18+ rawburst-window specimen with radio off")
        if self.pll_offset_units and (
                info.get("tx_pll_offset_supported") is not True or
                abs(self.pll_offset_units) > int(info.get("tx_pll_offset_max_units", 0))):
            raise RuntimeError("source TX does not advertise the requested bounded PLL offset")
        self.initial_info = info
        return _public_tx_info(info)

    def start(self) -> dict[str, Any]:
        if self.initial_info is None:
            raise RuntimeError("toneburst source was not preflighted")
        self._pending_stop_lines.clear()
        self.ser.reset_input_buffer()
        arm_command = (
            b"TX ARM LOW_POWER_ISM_2412\n" if self.pll_offset_units == 0 else
            f"TX ARM LOW_POWER_ISM_2412 OFFSET {self.pll_offset_units}\n".encode("ascii")
        )
        self.ser.write(arm_command)
        armed = _read_tx_line(self.ser, 3.0, "TX_ARMED ")
        expected = ("TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 "
                    "apwr_code=32 arm_ms=5000 radio=armed")
        if (not armed.startswith(expected) or
                _reported_pll_offset_units(armed) != (self.pll_offset_units or None)):
            raise RuntimeError(f"fixed toneburst arm profile mismatch: {armed!r}")
        selector_match = re.search(
            r"(?:^|\s)phy_xtal_selector_sampled=(\d+)(?:\s|$)", armed)
        selector = int(selector_match.group(1)) if selector_match else None
        helper_match = re.search(
            r"(?:^|\s)requested_offset_helper_called=(true|false)(?:\s|$)", armed)
        helper_called = helper_match.group(1) == "true" if helper_match else None
        if self.initial_info.get("version") == "0.1.20":
            if (selector not in {0, 1, 2} or helper_called is None or
                    helper_called != (self.pll_offset_units != 0)):
                raise RuntimeError("TX 0.1.20 did not report PHY crystal selector/requested-offset helper state")
        self.ser.write(b"TX START RAWBURST_WINDOW\n")
        started = _read_tx_line(self.ser, 2.0, "TX_STARTING ")
        required = ("mode=rawburst-window pulse_ms=30 sdk_timer_gate_deadline_ms=100",
                    "channel=1", "center_mhz=2412",
                    "tone_k=0", "ask=63", "apwr_code=32", "measured_rf_power=false")
        if any(field not in started for field in required):
            raise RuntimeError(f"rawburst capture-window start profile mismatch: {started!r}")
        if (_reported_pll_offset_units(started) != (self.pll_offset_units or None) or
                "analog_scale_return_code=" not in started or
                not started.endswith("measured_rf_power=false")):
            raise RuntimeError(f"rawburst capture-window source offset was not acknowledged: {started!r}")
        return {"arm_ack": armed, "start_ack": started,
                "requested_profile": "single 30 ms channel-1 / 2412 MHz capture-window pulse",
                "intentional_settle_delay_after_start_ack_ms": 0,
                "source_pll_offset_units_requested": self.pll_offset_units,
                "source_pll_offset_hz_requested": self.pll_offset_units * RX_PLL_OFFSET_UNIT_HZ,
                "phy_xtal_selector_sampled": selector,
                "requested_offset_helper_called": helper_called,
                "initial_firmware": _public_tx_info(self.initial_info)}

    def verify_capture_gate(self) -> dict[str, Any]:
        """Read the live gate and preserve a stop line that raced with the query."""
        query_started_ns = time.perf_counter_ns()
        self.ser.write(b"TX GATE?\n")
        deadline = time.monotonic() + 2.0
        line = None
        while time.monotonic() < deadline:
            raw = self.ser.readline()
            if not raw:
                continue
            text = raw.decode("ascii", errors="strict").strip()
            if text.startswith("TX_STOPPED"):
                if not text.startswith("TX_STOPPED "):
                    raise RuntimeError(f"malformed toneburst stop line during gate query: {text!r}")
                if self._pending_stop_lines:
                    raise RuntimeError("received duplicate TX_STOPPED while checking the capture gate")
                self._pending_stop_lines.append(text)
            elif text.startswith("TG "):
                line = text
                break
            elif text.startswith("ERR "):
                raise RuntimeError(f"toneburst capture-gate query failed: {text}")
            else:
                raise RuntimeError(f"unexpected toneburst capture-gate response: {text!r}")
        if line is None:
            raise TimeoutError("no toneburst TG response before the capture-gate deadline")
        if self._pending_stop_lines:
            raise RuntimeError("toneburst source stopped during the capture-gate query")
        query_reply_ns = time.perf_counter_ns()
        fields = line.split()
        if len(fields) not in {5, 6} or fields[0] != "TG":
            raise RuntimeError(f"malformed live tone-gate response: {line!r}")
        try:
            active, gate, pulse_index, remaining_us = map(int, fields[1:5])
            ask_code_readback = int(fields[5]) if len(fields) == 6 else None
        except ValueError as exc:
            raise RuntimeError(f"malformed live tone-gate values: {line!r}") from exc
        query_round_trip_us = math.ceil(
            (query_reply_ns - query_started_ns) / 1000.0)
        remaining_at_reply_lower_bound_us = remaining_us - query_round_trip_us
        if (active != 1 or gate != 1 or pulse_index != 0 or
                ask_code_readback not in {None, 63} or
                remaining_us > 30_000 or
                remaining_at_reply_lower_bound_us < MIN_SOURCE_GATE_MARGIN_AT_CAP20_WRITE_US):
            raise RuntimeError(
                "source capture-window gate lacked active-pulse capture margin "
                f"(active={active}, gate={gate}, pulse_index={pulse_index}, "
                f"remaining_us={remaining_us}, query_round_trip_us={query_round_trip_us}, "
                f"remaining_lower_bound_us={remaining_at_reply_lower_bound_us})"
            )
        return {
            "tx_active_readback": True,
            "tone_gate_register_readback": True,
            "pulse_index": pulse_index,
            "ask_code_readback": ask_code_readback,
            "pulse_duration_ms": 30,
            "remaining_us_at_firmware_readback": remaining_us,
            "query_round_trip_ms": query_round_trip_us / 1000.0,
            "remaining_us_lower_bound_at_host_reply": remaining_at_reply_lower_bound_us,
            "scope": "firmware gate readback sampled before receiver capture command; host monotonic bounds query events only",
            "_host_reply_monotonic_ns": query_reply_ns,
        }

    def finish(self) -> dict[str, Any]:
        stopped = (self._pending_stop_lines.pop(0) if self._pending_stop_lines else
                   _read_tx_line(self.ser, 2.0, "TX_STOPPED "))
        final_info = _read_tx_info(self.ser)
        fields = dict(token.split("=", 1) for token in stopped.split() if "=" in token)
        offset_restored = (
            self.pll_offset_units == 0 or (
                fields.get("previous_pll_offset_units") == str(self.pll_offset_units)
                and fields.get("pll_offset_center_restore_issued") == "1"
                and final_info.get("tx_pll_offset_units") == 0
                and final_info.get("tx_pll_offset_center_restore_issued") is True
            )
        )
        if (not _shutdown_fields_passed(stopped)
                or "reason=rawburst-window-complete" not in stopped
                or "tx_mode=rawburst-window" not in stopped
                or not _safe_shutdown(final_info) or not offset_restored):
            raise RuntimeError("bounded rawburst-window source did not verify normal completion and radio-off shutdown")
        return {"stop_ack": stopped, "final_firmware": _public_tx_info(final_info),
                "shutdown_checks_passed": True,
                "pll_offset_center_restore_verified": offset_restored}

    def abort(self) -> dict[str, Any]:
        if self._pending_stop_lines:
            stopped = self._pending_stop_lines.pop(0)
        else:
            self.ser.write(b"TX ESTOP\n")
            try:
                stopped = _read_tx_line(self.ser, 2.0, "TX_STOPPED ")
            except TimeoutError:
                stopped = "no stop line"
        final_info = _read_tx_info(self.ser)
        offset_restored = (
            self.pll_offset_units == 0 or (
                final_info.get("tx_pll_offset_units") == 0
                and final_info.get("tx_pll_offset_center_restore_issued") is True
            )
        )
        return {"abort_stop_ack": stopped,
                "radio_off_verified": _safe_shutdown(final_info) and offset_restored,
                "pll_offset_center_restore_verified": offset_restored,
                "final_firmware": _public_tx_info(final_info)}


class FixedAskFramePeer:
    """Short one-symbol OOK or two-level ASK source for rawburst captures."""

    _FRAME_HEX = "55d301a5f5"
    _SYMBOL_MS = 30
    _MARK = 1

    def __init__(self, ser: Any, pll_offset_units: int = 0, *, symbol_index: int,
                 signal_mode: str = "ook") -> None:
        if symbol_index not in {0, 1}:
            raise ValueError("fixed rawburst probe supports only the first two symbols")
        if signal_mode not in {"ook", "ask-level"}:
            raise ValueError("signal_mode must be 'ook' or 'ask-level'")
        self.ser = ser
        self.pll_offset_units = pll_offset_units
        self.symbol_index = symbol_index
        self.signal_mode = signal_mode
        self.expected_gate = 1 if signal_mode == "ask-level" or symbol_index == self._MARK else 0
        self.expected_ask_code = (
            (32 if symbol_index == self._MARK else 63)
            if signal_mode == "ask-level" else 63
        )
        self.initial_info: dict[str, Any] | None = None

    def preflight(self) -> dict[str, Any]:
        info = _read_tx_info(self.ser)
        capabilities = set(str(info.get("capabilities", "")).split(","))
        if (info.get("firmware") != "sdr8266-tx-fixed-2412" or
                info.get("version") != "0.1.19" or
                "fixed-ook-frame" not in capabilities or
                info.get("chip") != "ESP8266EX" or
                info.get("cpu_mhz") != 80 or
                info.get("flash_bytes") != 4_194_304 or
                not _safe_shutdown(info)):
            raise RuntimeError("source port must be the 80 MHz / 4 MiB ESP8266 TX 0.1.19 fixed-ook-frame specimen with radio off")
        if self.pll_offset_units and (
                info.get("tx_pll_offset_supported") is not True or
                abs(self.pll_offset_units) > int(info.get("tx_pll_offset_max_units", 0))):
            raise RuntimeError("source TX does not advertise the requested bounded PLL offset")
        self.initial_info = info
        return _public_tx_info(info)

    def start(self) -> dict[str, Any]:
        if self.initial_info is None:
            raise RuntimeError("fixed OOK source was not preflighted")
        self.ser.reset_input_buffer()
        arm_command = (
            b"TX ARM LOW_POWER_ISM_2412\n" if self.pll_offset_units == 0 else
            f"TX ARM LOW_POWER_ISM_2412 OFFSET {self.pll_offset_units}\n".encode("ascii")
        )
        self.ser.write(arm_command)
        armed = _read_tx_line(self.ser, 3.0, "TX_ARMED ")
        expected = ("TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 "
                    "apwr_code=32 arm_ms=5000 radio=armed")
        if (not armed.startswith(expected) or
                _reported_pll_offset_units(armed) != (self.pll_offset_units or None)):
            raise RuntimeError(f"fixed OOK source arm profile mismatch: {armed!r}")
        self.ser.write(b"TX START ASK_LEVEL_FRAME\n" if self.signal_mode == "ask-level"
                       else b"TX START ASK_FRAME\n")
        started = _read_tx_line(self.ser, 2.0, "TX_STARTING ")
        required = ((
            "mode=fixed-ask-frame frame_profile_id=0",
            f"frame_hex={self._FRAME_HEX}",
            "bits=40 symbol_ms=30 ask_mark=32 ask_space=63 space_gate=on gate=ASK",
            "sdk_timer_gate_deadline_ms=1400 channel=1 center_mhz=2412 tone_k=0 apwr_code=32",
        ) if self.signal_mode == "ask-level" else (
            "mode=fixed-ook-frame frame_profile_id=0",
            f"frame_hex={self._FRAME_HEX}",
            "bits=40 symbol_ms=30 ask_mark=63 ask_space=128 space_gate=off gate=OOK",
            "sdk_timer_gate_deadline_ms=1400 channel=1 center_mhz=2412 tone_k=0 apwr_code=32",
        ))
        if (any(field not in started for field in required) or
                _reported_pll_offset_units(started) != (self.pll_offset_units or None)):
            raise RuntimeError(f"fixed OOK source start profile mismatch: {started!r}")
        # The firmware initializes the first ASK bit and starts its frame timer
        # after draining the TX_STARTING acknowledgment.
        time.sleep((self.symbol_index * self._SYMBOL_MS + 3) / 1000.0)
        return {
            "arm_ack": armed,
            "start_ack": started,
            "requested_profile": (
                "fixed 40-bit ASK-level frame; one checked 30 ms ASK 63/32 symbol snapshot"
                if self.signal_mode == "ask-level" else
                "fixed 40-bit OOK frame; one checked 30 ms off/on symbol snapshot"
            ),
            "target_symbol_index": self.symbol_index,
            "target_symbol_gate_expected": self.expected_gate,
            "symbol_offset_after_ack_ms": self.symbol_index * self._SYMBOL_MS + 3,
            "source_pll_offset_units_requested": self.pll_offset_units,
            "source_pll_offset_hz_requested": self.pll_offset_units * RX_PLL_OFFSET_UNIT_HZ,
            "initial_firmware": _public_tx_info(self.initial_info),
        }

    def verify_capture_gate(self) -> dict[str, Any]:
        """Verify the one-symbol TX window immediately before CAP20."""
        self.ser.reset_input_buffer()
        query_started_ns = time.perf_counter_ns()
        self.ser.write(b"TX GATE?\n")
        line = _read_tx_line(self.ser, 2.0, "TG ")
        query_reply_ns = time.perf_counter_ns()
        fields = line.split()
        if len(fields) != 6 or fields[0] != "TG":
            raise RuntimeError(f"malformed fixed OOK live-gate response: {line!r}")
        try:
            active, gate, symbol_index, remaining_us, ask_code = map(int, fields[1:])
        except ValueError as exc:
            raise RuntimeError(f"malformed fixed OOK live-gate values: {line!r}") from exc
        query_round_trip_us = math.ceil((query_reply_ns - query_started_ns) / 1000.0)
        remaining_lower_bound_us = remaining_us - query_round_trip_us
        if (active != 1 or gate != self.expected_gate or
                symbol_index != self.symbol_index or ask_code != self.expected_ask_code or
                remaining_us > self._SYMBOL_MS * 1000 or
                remaining_lower_bound_us < MIN_SOURCE_GATE_MARGIN_AT_CAP20_WRITE_US):
            raise RuntimeError(
                "fixed OOK source lacked expected bounded symbol at capture admission "
                f"(active={active}, gate={gate}, symbol={symbol_index}, ask={ask_code}, "
                f"remaining_us={remaining_us}, query_us={query_round_trip_us})"
            )
        return {
            "tx_active_readback": True,
            "tone_gate_register_readback": True,
            "pattern_mode": "fixed-ask-level-frame" if self.signal_mode == "ask-level"
                            else "fixed-ook-frame",
            "pattern_symbol_index": symbol_index,
            "pattern_gate_expected": self.expected_gate,
            "ask_code_readback": ask_code,
            "expected_ask_code": self.expected_ask_code,
            "pulse_duration_ms": self._SYMBOL_MS,
            "remaining_us_at_firmware_readback": remaining_us,
            "query_round_trip_ms": query_round_trip_us / 1000.0,
            "remaining_us_lower_bound_at_host_reply": remaining_lower_bound_us,
            "scope": "TX mode/gate/ASK code readback before CAP20; host monotonic bounds the query interval",
            "_host_reply_monotonic_ns": query_reply_ns,
        }

    def finish(self) -> dict[str, Any]:
        self.ser.reset_input_buffer()
        stop_request_monotonic_ns = time.perf_counter_ns()
        self.ser.write(b"TX STOP\n")
        stopped = _read_tx_line(self.ser, 2.0, "TX_STOPPED ")
        stop_ack_received_monotonic_ns = time.perf_counter_ns()
        final_info = _read_tx_info(self.ser)
        fields = dict(token.split("=", 1) for token in stopped.split() if "=" in token)
        offset_restored = (
            self.pll_offset_units == 0 or (
                fields.get("previous_pll_offset_units") == str(self.pll_offset_units)
                and fields.get("pll_offset_center_restore_issued") == "1"
                and final_info.get("tx_pll_offset_units") == 0
                and final_info.get("tx_pll_offset_center_restore_issued") is True
            )
        )
        if (not _shutdown_fields_passed(stopped) or
                fields.get("reason") != "operator-stop" or
                fields.get("tx_mode") != ("fixed-ask-frame" if self.signal_mode == "ask-level"
                                           else "fixed-ook-frame") or
                fields.get("previous_active") != "1" or
                int(fields.get("frame_bits_started", "0")) < self.symbol_index + 1 or
                not _safe_shutdown(final_info) or not offset_restored):
            raise RuntimeError("fixed OOK source did not verify operator stop and radio-off shutdown")
        return {
            "stop_ack": stopped,
            "final_firmware": _public_tx_info(final_info),
            "shutdown_checks_passed": True,
            "pll_offset_center_restore_verified": offset_restored,
            "_host_stop_request_monotonic_ns": stop_request_monotonic_ns,
            "_host_stop_ack_received_monotonic_ns": stop_ack_received_monotonic_ns,
        }

    def abort(self) -> dict[str, Any]:
        """Request an emergency stop and verify shutdown after a failed capture."""
        self.ser.reset_input_buffer()
        self.ser.write(b"TX ESTOP\n")
        try:
            stopped = _read_tx_line(self.ser, 2.0, "TX_STOPPED ")
        except TimeoutError:
            stopped = "no stop line"
        final_info = _read_tx_info(self.ser)
        offset_restored = (
            self.pll_offset_units == 0 or (
                final_info.get("tx_pll_offset_units") == 0
                and final_info.get("tx_pll_offset_center_restore_issued") is True
            )
        )
        return {
            "abort_stop_ack": stopped,
            "radio_off_verified": _safe_shutdown(final_info) and offset_restored,
            "pll_offset_center_restore_verified": offset_restored,
            "final_firmware": _public_tx_info(final_info),
        }
