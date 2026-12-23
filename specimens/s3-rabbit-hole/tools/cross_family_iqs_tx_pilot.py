#!/usr/bin/env python3
"""Fail-closed S3 IQS / ESP8266 bounded TX pilot controller.

Default operation is receive-only on COM16. TX requires the explicit
``--execute-authorized-pilot`` option, a verified S3 receiver, a verified
fixed-profile ESP8266 source, and the existing 2412 MHz source controls.
Importing this module never imports pyserial or opens a port.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import threading
import time
import zlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Protocol


RECEIVER_PORT = "COM16"
SOURCE_PORT = "COM24"
RECEIVER_BAUD = 2_000_000
SOURCE_BAUD = 115_200
IQS_COMMAND = "RX IQS 2500 128 8 6"
IQS_DURATION_MS = 2500
IQS_INPUT_HZ = 16_000_000
IQS_DECIMATION = 128
IQS_BITS = 8
IQS_SHIFT = 7
IQS_MODE = 0
IQS_CENTER_MHZ = 2412
IQS_OUTPUT_HZ = IQS_INPUT_HZ // IQS_DECIMATION
IQS_HEADER = struct.Struct("<4sIQHBBHBB")
IQSEND_FIELDS = (
    "status detail units pairs elapsed_us late_max work_max frames drops "
    "abandoned ffts stopped_by_host"
).split()

SAFEINFO = (
    "SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx_ready=0 "
    "nvs=driver-disabled rx=operator-command tx=not-exposed max_rx_ms=5000"
)
SAFE_RX_REVISION = "3ab3b65bb62f2d9427ee33c2c3b627427e729294-dirty"
SAFE_RX_PROFILE = "esp32s3"
TX_FIRMWARE = "sdr8266-tx-fixed-2412"
TX_VERSION = "0.1.18"
TX_CHIP = "ESP8266EX"
TX_CPU_MHZ = 80
TX_FLASH_BYTES = 4_194_304
TX_ASK = 63
TX_APWR_CODE = 32
TX_CHANNEL = 1
TX_CENTER_MHZ = 2412
TX_TONE_K = 0
TX_PULSE_MS = 30
TX_HARD_DEADLINE_MS = 100
TX_PROFILE = "LOW_POWER_ISM_2412"
TX_ARM_COMMAND = "TX ARM LOW_POWER_ISM_2412"
TX_START_COMMAND = "TX START RAWBURST_WINDOW"

# This is the exact currently preregistered sequence (3 OFF_ON, 2 ON_OFF).
PAIR_ORDERS: tuple[tuple[str, str], ...] = (
    ("OFF", "ON"),
    ("OFF", "ON"),
    ("ON", "OFF"),
    ("ON", "OFF"),
    ("OFF", "ON"),
)

READY_FRAME_COUNT = 8
BASELINE_MS = 100
SCHEDULE_CUTOFF_MS = 2300
IQS_END_GUARD_MS = 200
POLL_SLICE_MS = 5
MAX_TG_RTT_MS = 10.0
MIN_REMAINING_US = 20_000
MAX_IQS_FRAME_SILENCE_MS = 100
ARM_PHY_INIT_MIN_MS = 140.0
PAIR_TRANSITION_MS = 20.0
MAX_LINE_BYTES = 4096
ARM_ACK_TIMEOUT_MS = 800
START_ACK_TIMEOUT_MS = 100
STOP_ACK_TIMEOUT_MS = 400
IQS_JOIN_SLACK_MS = 1500

# Wire sizes are the recorded TX 0.1.18 command/response lengths, including LF.
# TX 0.1.18 TG is four fields: active, gate, index, remaining_us.
WIRE_BYTES = {
    "gate_off_query_reply": 20,
    "arm_command_ack": 114,
    "start_command_ack": 208,
    "active_gate_query_reply": 24,
    "tx_stopped_line": 512,
    "operator_stop_command_ack": 520,
}


class PilotError(RuntimeError):
    """A protocol, integrity, identity, timing, or safety gate failed."""


class SafetyError(PilotError):
    """The source could not be verified safe-off after an abort."""


class BytePort(Protocol):
    def read(self, size: int = 1) -> bytes: ...
    def write(self, data: bytes) -> int: ...
    def close(self) -> None: ...


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def wire_ms(byte_count: int, baud: int) -> float:
    return byte_count * 10_000.0 / baud


def _key_values(line: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for token in line.split()[1:]:
        if "=" in token:
            key, value = token.split("=", 1)
            result[key] = value
    return result


def _read_exact(port: BytePort, size: int, deadline_ns: int, *, now_ns: Callable[[], int]) -> bytes:
    output = bytearray()
    while len(output) < size:
        if now_ns() >= deadline_ns:
            raise TimeoutError(f"short serial read {len(output)}/{size}")
        block = port.read(size - len(output))
        if block:
            output.extend(block)
    return bytes(output)


def _line_from_prefix(
    port: BytePort,
    prefix: bytes,
    deadline_ns: int,
    *,
    now_ns: Callable[[], int],
) -> str:
    data = bytearray(prefix)
    while not data.endswith(b"\n"):
        if now_ns() >= deadline_ns or len(data) >= MAX_LINE_BYTES:
            raise TimeoutError("serial line timeout or line too long")
        chunk = port.read(1)
        if chunk:
            data.extend(chunk)
    return data.decode("ascii", errors="replace").strip()


def parse_iqsend(line: str) -> dict[str, int]:
    parts = line.split()
    if not parts or parts[0] != "IQSEND" or len(parts) != len(IQSEND_FIELDS) + 1:
        raise PilotError(f"unexpected IQS terminal report: {line!r}")
    try:
        result = dict(zip(IQSEND_FIELDS, (int(value) for value in parts[1:])))
    except ValueError as exc:
        raise PilotError(f"non-integer IQSEND field: {line!r}") from exc
    return result


def parse_iqs_config(line: str) -> dict[str, int]:
    fields = line.split()
    if len(fields) != 7 or fields[0] != "IQS":
        raise PilotError(f"unexpected IQS configuration line: {line!r}")
    try:
        values = list(map(int, fields[1:]))
    except ValueError as exc:
        raise PilotError(f"non-integer IQS configuration: {line!r}") from exc
    return dict(zip(("input_rate_hz", "decimation", "bits", "shift", "mode", "center_mhz"), values))


def validate_iqs_config(
    line: str,
    *,
    decimation: int = IQS_DECIMATION,
    bits: int = IQS_BITS,
) -> dict[str, int]:
    config = parse_iqs_config(line)
    expected = {
        "input_rate_hz": IQS_INPUT_HZ,
        "decimation": decimation,
        "bits": bits,
        "shift": max(0, 15 - bits),
        "mode": IQS_MODE,
        "center_mhz": IQS_CENTER_MHZ,
    }
    if config != expected:
        raise PilotError(f"unexpected IQS configuration {config!r}; expected {expected!r}")
    return config


def validate_receiver_identity(version_line: str, caps_line: str, safeinfo_line: str) -> dict[str, Any]:
    if not version_line.startswith("VERSION "):
        raise PilotError(f"unexpected receiver version line: {version_line!r}")
    try:
        version = json.loads(version_line[len("VERSION "):])
    except json.JSONDecodeError as exc:
        raise PilotError("receiver VERSION payload is not JSON") from exc
    if version.get("revision") != SAFE_RX_REVISION or version.get("profile") != SAFE_RX_PROFILE:
        raise PilotError(f"receiver firmware identity mismatch: {version!r}")
    required_caps = {"VERSION", "SAFEINFO", "FREQ", "RX_CAP", "RX_SPEC", "RX_IQS", "RX_RINGCAP"}
    optional_caps = {"RX_IQS_TEL"}
    caps = set(caps_line.split()[1:]) if caps_line.startswith("CAPS ") else set()
    if not required_caps.issubset(caps) or not caps.issubset(required_caps | optional_caps):
        raise PilotError(f"receiver capabilities mismatch: {caps_line!r}")
    # ESP-IDF can leave the final, unterminated boot-log fragment in the USB
    # Serial/JTAG stream.  The command reply may therefore share that physical
    # line.  Accept only the exact radio-off reply as a suffix and preserve
    # the preceding console fragment in the receipt for inspection.
    if not safeinfo_line.endswith(SAFEINFO):
        raise PilotError(f"receiver did not report radio-off idle: {safeinfo_line!r}")
    safeinfo_console_prefix = safeinfo_line[:-len(SAFEINFO)]
    return {
        "revision": version["revision"],
        "profile": version["profile"],
        "capabilities": sorted(caps),
        "safeinfo_console_prefix": safeinfo_console_prefix,
    }


def validate_source_identity(info_line: str, gate_line: str) -> dict[str, Any]:
    try:
        info = json.loads(info_line)
    except json.JSONDecodeError as exc:
        raise PilotError("source INFO is not JSON") from exc
    if info.get("type") != "info":
        raise PilotError(f"source INFO response has wrong type: {info!r}")
    expected = {
        "firmware": TX_FIRMWARE,
        "version": TX_VERSION,
        "chip": TX_CHIP,
        "cpu_mhz": TX_CPU_MHZ,
        "flash_bytes": TX_FLASH_BYTES,
        "ask": TX_ASK,
        "apwr_code": TX_APWR_CODE,
    }
    mismatch = {key: (info.get(key), value) for key, value in expected.items() if info.get(key) != value}
    if mismatch:
        raise PilotError(f"source identity/profile mismatch: {mismatch!r}")
    if info.get("radio") != "off" or info.get("shutdown_checks_passed") is not True:
        raise PilotError("source is not verified radio-off")
    required_off_readbacks = (
        "tone_gate_off_readback", "pbus_teardown_ok", "manual_mode_off_readback",
        "wifi_off_readback", "tx_clock_disable_issued",
    )
    if any(info.get(key) is not True for key in required_off_readbacks):
        raise PilotError("source gate/PBUS/manual/Wi-Fi/clock off readback failed")
    if info.get("tx_clock_readback") is not False:
        raise PilotError("source TX clock readback is not disabled")
    if "rawburst-window" not in info.get("capabilities", ""):
        raise PilotError("source firmware does not advertise RAWBURST_WINDOW")
    gate = parse_tg(gate_line)
    if gate != {"active": 0, "gate": 0, "index": 0, "remaining_us": 0}:
        raise PilotError(f"source TG was not off at admission: {gate!r}")
    return {key: info[key] for key in expected} | {"radio": info["radio"], "gate": gate}


def parse_tg(line: str) -> dict[str, int]:
    fields = line.split()
    if len(fields) != 5 or fields[0] != "TG":
        raise PilotError(f"TX 0.1.18 TG must have four numeric fields: {line!r}")
    try:
        active, gate, index, remaining = map(int, fields[1:])
    except ValueError as exc:
        raise PilotError(f"invalid TG value: {line!r}") from exc
    return {"active": active, "gate": gate, "index": index, "remaining_us": remaining}


def validate_tx_armed(line: str) -> dict[str, str]:
    if not line.startswith("TX_ARMED "):
        raise PilotError(f"unexpected TX ARM acknowledgement: {line!r}")
    fields = _key_values(line)
    expected = {
        "channel": "1", "center_mhz": "2412", "tone_k": "0", "ask": "63",
        "apwr_code": "32", "arm_ms": "5000", "radio": "armed",
    }
    if fields != expected:
        raise PilotError(f"TX_ARMED fixed profile mismatch: {fields!r}")
    return fields


def validate_tx_starting(line: str) -> dict[str, str]:
    if not line.startswith("TX_STARTING "):
        raise PilotError(f"unexpected TX START acknowledgement: {line!r}")
    fields = _key_values(line)
    expected = {
        "mode": "rawburst-window", "pulse_ms": "30", "sdk_timer_gate_deadline_ms": "100",
        "channel": "1", "center_mhz": "2412", "tone_k": "0", "ask": "63",
        "apwr_code": "32", "analog_scale_return_code": "32", "measured_rf_power": "false",
    }
    if fields != expected:
        raise PilotError(f"TX_STARTING fixed profile mismatch: {fields!r}")
    return fields


def validate_tx_stopped(line: str, reason: str) -> dict[str, str]:
    if not line.startswith("TX_STOPPED "):
        raise PilotError(f"unexpected TX stop line: {line!r}")
    fields = _key_values(line)
    expected = {
        "reason": reason,
        "radio": "off",
        "shutdown_checks_passed": "1",
        "gate_off_readback": "1",
        "pbus_teardown_ok": "1",
        "manual_mode_off_readback": "1",
        "wifi_off_readback": "1",
        "tx_clock_disable_issued": "1",
        "tx_clock_readback": "false",
    }
    mismatch = {key: (fields.get(key), value) for key, value in expected.items() if fields.get(key) != value}
    if mismatch:
        raise PilotError(f"TX shutdown readback failed: {mismatch!r}")
    if reason == "rawburst-window-complete":
        completed_pulse = {
            "previous_active": "1",
            "previous_gate_active": "1",
            "tx_mode": "rawburst-window",
        }
        mismatch = {key: (fields.get(key), value) for key, value in completed_pulse.items() if fields.get(key) != value}
        if mismatch:
            raise PilotError(f"automatic RAWBURST_WINDOW completion was not verified: {mismatch!r}")
    return fields


class IqsStreamReader(threading.Thread):
    """Sole COM16 reader after IQS configuration; preserves and validates frames."""

    def __init__(
        self,
        port: BytePort,
        raw_path: Path,
        config: dict[str, int],
        config_line_ns: int,
        *,
        duration_ms: int = IQS_DURATION_MS,
        command: str = IQS_COMMAND,
        now_ns: Callable[[], int] = time.perf_counter_ns,
    ) -> None:
        super().__init__(name="COM16-IQS-reader", daemon=True)
        self.port = port
        self.raw_path = raw_path
        self.config = config
        self.config_line_ns = config_line_ns
        self.duration_ms = duration_ms
        self.command = command
        self.now_ns = now_ns
        self.expected_bits = config["bits"]
        self.expected_decimation = config["decimation"]
        self.expected_shift = config["shift"]
        self.ready = threading.Event()
        self.done = threading.Event()
        self._lock = threading.Lock()
        self.frames: list[dict[str, Any]] = []
        self.errors: list[str] = []
        self.report: dict[str, int] | None = None
        self.rxidle: str | None = None
        self.final_safeinfo: str | None = None
        self.framed_bytes = 0
        self.payload_bytes = 0
        self.sample_count = 0
        self._consecutive_valid = 0
        self._previous_sequence: int | None = None
        self._previous_end_index: int | None = None
        self._stream_error = False
        self._thread_error: str | None = None
        self._last_frame_ns: int | None = None

    def _mark_error(self, message: str) -> None:
        with self._lock:
            self.errors.append(message)
            self._stream_error = True
            self._consecutive_valid = 0
            self.ready.set()

    @property
    def stream_error(self) -> str | None:
        with self._lock:
            return self.errors[0] if self.errors else self._thread_error

    @property
    def consecutive_valid_frames(self) -> int:
        with self._lock:
            return self._consecutive_valid

    def check_healthy(self) -> None:
        error = self.stream_error
        if error:
            raise PilotError(f"IQS reader error: {error}")
        if self.done.is_set():
            raise PilotError("IQS stream ended before the source schedule completed")
        with self._lock:
            last_frame_ns = self._last_frame_ns
        if last_frame_ns is not None and self.now_ns() - last_frame_ns > MAX_IQS_FRAME_SILENCE_MS * 1_000_000:
            raise PilotError("IQS frame stream stalled for more than 100 ms")

    def wait_ready(self, *, timeout_ms: int = 500) -> None:
        deadline = self.config_line_ns + timeout_ms * 1_000_000
        while self.now_ns() < deadline:
            self.check_healthy()
            if self.done.is_set():
                raise PilotError("IQS stream ended before the 8-frame readiness gate")
            baseline_done = self.now_ns() - self.config_line_ns >= BASELINE_MS * 1_000_000
            if self.consecutive_valid_frames >= READY_FRAME_COUNT and baseline_done:
                return
            self.ready.wait(POLL_SLICE_MS / 1000)
        raise PilotError("IQS readiness/baseline gate timed out")

    def _read_exact(self, size: int, deadline_ns: int) -> bytes:
        return _read_exact(self.port, size, deadline_ns, now_ns=self.now_ns)

    def _read_text_line(self, prefix: bytes, deadline_ns: int) -> str:
        return _line_from_prefix(self.port, prefix, deadline_ns, now_ns=self.now_ns)

    def _record_frame(self, header: bytes, payload: bytes, crc_bytes: bytes, completed_ns: int) -> None:
        magic, sequence, sample_index, count, bits, flags, decimation, gain, shift = IQS_HEADER.unpack(header)
        expected_crc = struct.unpack("<I", crc_bytes)[0]
        actual_crc = zlib.crc32(header + payload) & 0xFFFFFFFF
        issues: list[str] = []
        if magic != b"IQS1" or count <= 0:
            issues.append("invalid_magic_or_empty_frame")
        if (bits != self.expected_bits or decimation != self.expected_decimation
                or shift != self.expected_shift):
            issues.append("frame_config_mismatch")
        if flags != 0:
            issues.append(f"frame_flags_nonzero:{flags}")
        if actual_crc != expected_crc:
            issues.append("crc_mismatch")
        if self._previous_sequence is not None and sequence != ((self._previous_sequence + 1) & 0xFFFFFFFF):
            issues.append("sequence_gap")
        if self._previous_end_index is not None and sample_index != self._previous_end_index:
            issues.append("sample_index_gap")
        if not self.frames and sample_index != 0:
            issues.append("first_sample_index_not_zero")

        frame_bytes = header + payload + crc_bytes
        self.raw_path.parent.mkdir(parents=True, exist_ok=True)
        with self.raw_path.open("ab") as output:
            output.write(frame_bytes)
        self.framed_bytes += len(frame_bytes)
        self.payload_bytes += len(payload)
        self.sample_count += count
        record = {
            "sequence": sequence,
            "sample_index": sample_index,
            "count": count,
            "bits": bits,
            "flags": flags,
            "decimation": decimation,
            "gain": gain,
            "shift": shift,
            "crc32_expected": f"{expected_crc:08X}",
            "crc32_actual": f"{actual_crc:08X}",
            "host_complete_ns": completed_ns,
            "valid": not issues,
            "issues": issues,
        }
        with self._lock:
            self.frames.append(record)
            self._last_frame_ns = completed_ns
            if issues:
                self.errors.extend(issues)
                self._stream_error = True
                self._consecutive_valid = 0
            elif not self._stream_error:
                self._consecutive_valid += 1
                if self._consecutive_valid >= READY_FRAME_COUNT:
                    self.ready.set()
            self._previous_sequence = sequence
            self._previous_end_index = sample_index + count

    def run(self) -> None:
        self.raw_path.parent.mkdir(parents=True, exist_ok=True)
        self.raw_path.write_bytes(b"")
        deadline_ns = self.config_line_ns + (self.duration_ms + IQS_JOIN_SLACK_MS) * 1_000_000
        try:
            while self.now_ns() < deadline_ns:
                prefix = self._read_exact(4, deadline_ns)
                if prefix != b"IQS1":
                    line = self._read_text_line(prefix, deadline_ns)
                    self.report = parse_iqsend(line)
                    break
                rest = self._read_exact(IQS_HEADER.size - 4, deadline_ns)
                header = prefix + rest
                try:
                    magic, sequence, sample_index, count, bits, flags, decimation, gain, shift = IQS_HEADER.unpack(header)
                except struct.error as exc:
                    self._mark_error(f"malformed_iqs_header:{exc}")
                    raise PilotError("cannot safely continue after malformed IQS header") from exc
                if magic != b"IQS1" or count <= 0 or bits not in (4, 8, 16):
                    self._mark_error("unrecoverable_iqs_header")
                    raise PilotError("cannot determine payload length after invalid IQS header")
                payload_size = count * (2 if bits == 8 else 4) if bits != 4 else count
                payload = self._read_exact(payload_size, deadline_ns)
                crc_bytes = self._read_exact(4, deadline_ns)
                self._record_frame(header, payload, crc_bytes, self.now_ns())

            if self.report is None:
                raise PilotError("missing IQSEND terminal report")
            if self.report["status"] != 0:
                self._mark_error(f"iqsend_status_{self.report['status']}")
            if self.report["frames"] != len(self.frames):
                self._mark_error("iqsend_frame_count_mismatch")
            if self.report["drops"] or self.report["abandoned"] or self.report["stopped_by_host"]:
                self._mark_error("iqsend_drop_abandon_or_host_stop")
            expected_elapsed_us = self.duration_ms * 1000
            if not expected_elapsed_us - 200_000 <= self.report["elapsed_us"] <= expected_elapsed_us + 200_000:
                self._mark_error("iqsend_elapsed_us_outside_bounded_session")
            if self.report["pairs"] <= 0 or self.report["frames"] <= 0:
                self._mark_error("iqsend_empty_device_report")
            expected_internal_pairs = self.config["input_rate_hz"] * self.report["elapsed_us"] / 1_000_000
            if abs(self.report["pairs"] - expected_internal_pairs) > max(100_000, expected_internal_pairs * 0.01):
                self._mark_error("iqsend_internal_pair_count_mismatch")
            expected_samples = self.config["input_rate_hz"] // self.config["decimation"] * self.duration_ms / 1000
            if abs(self.sample_count - expected_samples) > max(2048, expected_samples * 0.02):
                self._mark_error("iqs_sample_count_outside_2_percent")
            self.rxidle = self._read_text_line(self._read_exact(1, deadline_ns), deadline_ns)
            if self.rxidle != "RXIDLE":
                self._mark_error(f"unexpected_rxidle:{self.rxidle}")
            self.port.write(b"SAFEINFO?\n")
            self.final_safeinfo = self._read_text_line(self._read_exact(1, deadline_ns), deadline_ns)
            if self.final_safeinfo != SAFEINFO:
                self._mark_error("receiver_not_safe_off_after_iqs")
        except Exception as exc:
            with self._lock:
                self._thread_error = f"{type(exc).__name__}: {exc}"
                self.ready.set()
        finally:
            self.done.set()

    def receipt(self) -> dict[str, Any]:
        return {
            "command": self.command,
            "duration_ms": self.duration_ms,
            "config": self.config,
            "frames": list(self.frames),
            "frame_count": len(self.frames),
            "sample_count": self.sample_count,
            "payload_bytes": self.payload_bytes,
            "framed_bytes": self.framed_bytes,
            "raw_stream": self.raw_path.name,
            "raw_stream_sha256": hashlib.sha256(self.raw_path.read_bytes()).hexdigest().upper() if self.raw_path.exists() else None,
            "device_report": self.report,
            "rxidle": self.rxidle,
            "final_safeinfo": self.final_safeinfo,
            "errors": list(self.errors) + ([self._thread_error] if self._thread_error else []),
            "result": "PASS" if self.done.is_set() and not self.stream_error and self.report and self.rxidle == "RXIDLE" and self.final_safeinfo == SAFEINFO else "FAIL",
        }


class SourceController:
    """Single-owner source control path with fail-closed one-shot recovery."""

    def __init__(
        self,
        port: BytePort,
        iqs_health: Any,
        *,
        session_start_ns: int,
        session_duration_ms: int = IQS_DURATION_MS,
        schedule_cutoff_ms: int = SCHEDULE_CUTOFF_MS,
        now_ns: Callable[[], int] = time.perf_counter_ns,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.port = port
        self.iqs_health = iqs_health
        self.session_start_ns = session_start_ns
        self.session_duration_ms = session_duration_ms
        self.schedule_cutoff_ms = schedule_cutoff_ms
        self.now_ns = now_ns
        self.sleep = sleep
        self.potential_starts = 0
        self.source_start_writes = 0
        self.events: list[dict[str, Any]] = []
        self.in_flight_on_event: dict[str, Any] | None = None
        self.source_verified_off = False
        self.emergency_attempted = False
        self._source_info: dict[str, Any] | None = None
        self._max_arm_rtt_ms = ARM_PHY_INIT_MIN_MS + wire_ms(WIRE_BYTES["arm_command_ack"], SOURCE_BAUD)
        self._max_start_rtt_ms = wire_ms(WIRE_BYTES["start_command_ack"], SOURCE_BAUD)
        self._max_stop_line_ms = wire_ms(WIRE_BYTES["tx_stopped_line"], SOURCE_BAUD)
        self._max_stop_rtt_ms = wire_ms(WIRE_BYTES["operator_stop_command_ack"], SOURCE_BAUD)
        self._max_gate_rtt_ms = MAX_TG_RTT_MS

    def _check_iqs(self) -> None:
        self.iqs_health.check_healthy()

    def _write(self, command: str, *, potential_start: bool = False, check_iqs: bool = True) -> int:
        if check_iqs:
            self._check_iqs()
        send_ns = self.now_ns()
        if potential_start:
            # A thrown/short write is ambiguous once transmission is attempted.
            self.source_start_writes += 1
            self.potential_starts += 1
        payload = (command + "\n").encode("ascii")
        written = self.port.write(payload)
        if written != len(payload):
            raise PilotError(f"short source write for {command!r}: {written}/{len(payload)}")
        return send_ns

    def _read_line(self, deadline_ns: int, *, check_iqs: bool = True) -> str:
        data = bytearray()
        while self.now_ns() < deadline_ns:
            if check_iqs:
                self._check_iqs()
            chunk = self.port.read(1)
            if chunk:
                data.extend(chunk)
                if len(data) > MAX_LINE_BYTES:
                    raise PilotError("source line exceeded maximum length")
                if data.endswith(b"\n"):
                    if check_iqs:
                        self._check_iqs()
                    return data.decode("ascii", errors="replace").strip()
            else:
                # The physical port has <=5 ms read timeout; this also advances
                # deterministic mock clocks without a busy loop.
                self.sleep(POLL_SLICE_MS / 1000)
        raise TimeoutError("source response timeout")

    def _response(
        self,
        command: str,
        predicate: Callable[[str], bool],
        timeout_ms: int,
        *,
        check_iqs: bool = True,
        potential_start: bool = False,
    ) -> tuple[str, int, int]:
        send_ns = self._write(command, potential_start=potential_start, check_iqs=check_iqs)
        deadline = self.now_ns() + timeout_ms * 1_000_000
        ignored: list[str] = []
        while self.now_ns() < deadline:
            line = self._read_line(deadline, check_iqs=check_iqs)
            receive_ns = self.now_ns()
            if predicate(line):
                return line, send_ns, receive_ns
            ignored.append(line)
        raise TimeoutError(f"no matching response to {command!r}; preceding lines={ignored!r}")

    def _await_line(
        self,
        predicate: Callable[[str], bool],
        timeout_ms: int,
        *,
        check_iqs: bool = True,
    ) -> tuple[str, int]:
        deadline = self.now_ns() + timeout_ms * 1_000_000
        ignored: list[str] = []
        while self.now_ns() < deadline:
            line = self._read_line(deadline, check_iqs=check_iqs)
            receive_ns = self.now_ns()
            if predicate(line):
                return line, receive_ns
            ignored.append(line)
        raise TimeoutError(f"no matching unsolicited response; lines={ignored!r}")

    def _query_tg(self, *, check_iqs: bool = True) -> tuple[dict[str, int], float, int, int, str]:
        line, send_ns, receive_ns = self._response(
            "TX GATE?", lambda row: row.startswith("TG "), 250,
            check_iqs=check_iqs,
        )
        values = parse_tg(line)
        rtt_ms = (receive_ns - send_ns) / 1_000_000
        self._max_gate_rtt_ms = max(self._max_gate_rtt_ms, rtt_ms)
        return values, rtt_ms, send_ns, receive_ns, line

    def _query_info(self, *, check_iqs: bool = True) -> dict[str, Any]:
        line, _, _ = self._response(
            "INFO", lambda row: row.startswith("{") and '"type":"info"' in row,
            1000, check_iqs=check_iqs,
        )
        try:
            return json.loads(line)
        except json.JSONDecodeError as exc:
            raise PilotError("source INFO JSON malformed") from exc

    def verify_initial_off(self) -> dict[str, Any]:
        info_line, _, _ = self._response(
            "INFO", lambda row: row.startswith("{") and '"type":"info"' in row,
            1000, check_iqs=False,
        )
        gate_line, _, _ = self._response(
            "TX GATE?", lambda row: row.startswith("TG "), 250,
            check_iqs=False,
        )
        self._source_info = json.loads(info_line)
        state = validate_source_identity(info_line, gate_line)
        self.source_verified_off = True
        return state

    def _project_event_ms(self, condition: str, *, arm_needed: bool = True) -> float:
        gate_ms = max(self._max_gate_rtt_ms, 10.0)
        if condition == "OFF":
            return gate_ms + 30.0 + gate_ms
        arm_ms = self._max_arm_rtt_ms if arm_needed else 0.0
        start_ms = self._max_start_rtt_ms
        # The active TG query runs inside the pulse. Use the full 10 ms allowed
        # RTT, then retain the fixed 30 ms gate interval.
        return (
            # OFF precheck, active readback immediately after START, and final
            # OFF readback are three separate TG transactions.
            gate_ms + arm_ms + start_ms + gate_ms + 30.0
            + self._max_stop_line_ms + self._max_stop_rtt_ms + gate_ms
        )

    def projected_finish_ms(self, pair_index: int, condition_index: int, *, arm_needed: bool = True) -> float:
        elapsed_ms = (self.now_ns() - self.session_start_ns) / 1_000_000
        remaining = 0.0
        for p_index in range(pair_index, len(PAIR_ORDERS)):
            start_condition = condition_index if p_index == pair_index else 0
            order = PAIR_ORDERS[p_index]
            for c_index in range(start_condition, len(order)):
                condition = order[c_index]
                current_arm_needed = arm_needed if (p_index == pair_index and c_index == condition_index) else True
                remaining += self._project_event_ms(condition, arm_needed=current_arm_needed)
            remaining += PAIR_TRANSITION_MS
        return elapsed_ms + remaining

    def _require_projection(self, pair_index: int, condition_index: int, *, arm_needed: bool = True) -> float:
        projected = self.projected_finish_ms(pair_index, condition_index, arm_needed=arm_needed)
        if projected > self.schedule_cutoff_ms or projected + IQS_END_GUARD_MS > self.session_duration_ms:
            raise PilotError(
                f"projected schedule end {projected:.3f} ms misses {self.schedule_cutoff_ms} ms cutoff "
                f"with {IQS_END_GUARD_MS} ms guard"
            )
        return projected

    def _verify_off_now(self, stage: str, *, check_iqs: bool = True) -> dict[str, Any]:
        gate, rtt, send_ns, receive_ns, line = self._query_tg(check_iqs=check_iqs)
        if rtt > MAX_TG_RTT_MS or gate != {"active": 0, "gate": 0, "index": 0, "remaining_us": 0}:
            raise PilotError(f"{stage}: source TG is not verified off: {gate!r}, RTT={rtt:.3f} ms")
        return {"stage": stage, "reply": line, "rtt_ms": rtt, "send_ns": send_ns, "receive_ns": receive_ns}

    def emergency_stop(self, cause: str) -> dict[str, Any]:
        """Best-effort ESTOP and explicit readback; never retries a source start."""
        result: dict[str, Any] = {"cause": cause, "estop_command_written": False, "verified_off": False}
        if self.emergency_attempted:
            raise SafetyError("ESTOP recovery was already attempted; refusing a second control write")
        self.emergency_attempted = True
        estop_attempted = False
        try:
            estop_attempted = True
            estop_send_ns = self._write("TX ESTOP", check_iqs=False)
            result["estop_command_written"] = True
            line, receive_ns = self._await_line(
                lambda row: row.startswith("TX_STOPPED ") and "reason=emergency-stop" in row,
                STOP_ACK_TIMEOUT_MS, check_iqs=False,
            )
            fields = validate_tx_stopped(line, "emergency-stop")
            fields["send_ns"] = str(estop_send_ns)
            fields["received_ns"] = str(receive_ns)
            result["estop_readback"] = fields
        except Exception as exc:
            # Even a lost ESTOP ACK is followed by independent status queries.
            result["estop_error_type"] = type(exc).__name__
            result["estop_error_detail"] = "Raw serial response omitted."
            result["estop_command_attempted"] = estop_attempted
        try:
            off = self._verify_off_now("emergency_stop", check_iqs=False)
            info = self._query_info(check_iqs=False)
            if info.get("radio") != "off" or info.get("shutdown_checks_passed") is not True:
                raise SafetyError("INFO did not confirm the source-off state")
            result["gate_off"] = off
            result["info_radio"] = info.get("radio")
            result["verified_off"] = True
            self.source_verified_off = True
        except Exception as exc:
            result["readback_error_type"] = type(exc).__name__
            result["readback_error_detail"] = "Raw serial response omitted."
            self.source_verified_off = False
            raise SafetyError(f"cannot verify source off after {cause}: {result!r}") from exc
        return result

    def _wait_for_auto_stop(self, query_send_ns: int, remaining_us: int) -> tuple[dict[str, str], int]:
        earliest = query_send_ns + remaining_us * 1000
        timeout_ms = max(
            200,
            remaining_us / 1000 + self._max_stop_line_ms + 120,
        )
        deadline = self.now_ns() + int(timeout_ms * 1_000_000)
        line, receive_ns = self._await_line(
            lambda row: row.startswith("TX_STOPPED "), timeout_ms,
            check_iqs=True,
        )
        if receive_ns < earliest:
            raise PilotError("automatic TX_STOPPED arrived before the TG remaining-time lower bound")
        fields = validate_tx_stopped(line, "rawburst-window-complete")
        fields["received_ns"] = str(receive_ns)
        return fields, deadline

    def _run_off_window(self, pair_index: int) -> dict[str, Any]:
        pre = self._verify_off_now(f"pair_{pair_index + 1}_off_pre")
        window_start = self.now_ns()
        deadline = window_start + 30_000_000
        while self.now_ns() < deadline:
            self._check_iqs()
            self.sleep(min(POLL_SLICE_MS / 1000, max(0.0, (deadline - self.now_ns()) / 1e9)))
        self._check_iqs()
        post = self._verify_off_now(f"pair_{pair_index + 1}_off_post")
        return {
            "condition": "OFF", "window_start_ns": window_start,
            "window_end_ns": deadline, "window_ms": 30.0,
            "post_gate_check_ns": post["receive_ns"],
            "pre_gate": pre, "post_gate": post,
        }

    def _run_on_event(self, pair_index: int, condition_index: int) -> dict[str, Any]:
        self.in_flight_on_event = {
            "pair": pair_index + 1,
            "condition": "ON",
            "condition_index": condition_index,
            "phase": "pre_arm_schedule_admission",
            "projected_finish_before_arm_ms": self.projected_finish_ms(
                pair_index, condition_index, arm_needed=True
            ),
        }
        projected_before_arm = self._require_projection(pair_index, condition_index, arm_needed=True)
        pre = self._verify_off_now(f"pair_{pair_index + 1}_on_pre")
        self.in_flight_on_event["pre_arm_gate"] = pre
        # ARM initializes the PHY and leaves the source prepared. Treat it as
        # non-off before the write so every interruption before START still
        # takes the explicit ESTOP/off-readback path.
        self.source_verified_off = False
        self.in_flight_on_event["phase"] = "arm_sent_waiting_for_ack"
        self.in_flight_on_event["arm_command"] = TX_ARM_COMMAND
        arm_line, arm_send_ns, arm_ack_ns = self._response(
            TX_ARM_COMMAND,
            lambda row: row.startswith("TX_ARMED "),
            ARM_ACK_TIMEOUT_MS,
            check_iqs=True,
        )
        arm = validate_tx_armed(arm_line)
        arm_rtt_ms = (arm_ack_ns - arm_send_ns) / 1_000_000
        self._max_arm_rtt_ms = max(self._max_arm_rtt_ms, arm_rtt_ms)
        self.in_flight_on_event["arm"] = {
            "ack": arm,
            "send_ns": arm_send_ns,
            "ack_ns": arm_ack_ns,
            "rtt_ms": arm_rtt_ms,
        }
        self._check_iqs()
        self.in_flight_on_event["phase"] = "post_arm_schedule_admission"
        self.in_flight_on_event["projected_finish_before_start_ms"] = self.projected_finish_ms(
            pair_index, condition_index, arm_needed=False
        )
        projected_before_start = self._require_projection(pair_index, condition_index, arm_needed=False)
        self.in_flight_on_event["phase"] = "start_sent_waiting_for_ack"
        self.in_flight_on_event["start_command"] = TX_START_COMMAND
        self.in_flight_on_event["start_attempted"] = True
        start_line, start_send_ns, start_ack_ns = self._response(
            TX_START_COMMAND,
            lambda row: row.startswith("TX_STARTING "),
            START_ACK_TIMEOUT_MS,
            check_iqs=True,
            potential_start=True,
        )
        start = validate_tx_starting(start_line)
        self.source_verified_off = False
        start_rtt_ms = (start_ack_ns - start_send_ns) / 1_000_000
        self._max_start_rtt_ms = max(self._max_start_rtt_ms, start_rtt_ms)
        self.in_flight_on_event["start"] = {
            "ack": start,
            "send_ns": start_send_ns,
            "ack_ns": start_ack_ns,
            "rtt_ms": start_rtt_ms,
        }

        # First operation after TX_STARTING: read the four-field TX 0.1.18 TG.
        self.in_flight_on_event["phase"] = "active_gate_readback"
        active_tg, active_rtt_ms, tg_send_ns, tg_receive_ns, active_line = self._query_tg(check_iqs=True)
        self.in_flight_on_event["active_tg"] = {
            "reply": active_line,
            **active_tg,
            "send_ns": tg_send_ns,
            "receive_ns": tg_receive_ns,
            "rtt_ms": active_rtt_ms,
        }
        if active_rtt_ms > MAX_TG_RTT_MS:
            raise PilotError(f"active TG RTT {active_rtt_ms:.3f} ms exceeds {MAX_TG_RTT_MS:.1f} ms")
        if (
            active_tg["active"] != 1 or active_tg["gate"] != 1
            or active_tg["index"] != 0 or active_tg["remaining_us"] < MIN_REMAINING_US
        ):
            raise PilotError(f"active TG admission failed: {active_tg!r}")
        self._check_iqs()

        self.in_flight_on_event["phase"] = "automatic_stop_wait"
        auto_stop, _ = self._wait_for_auto_stop(tg_send_ns, active_tg["remaining_us"])
        self.in_flight_on_event["automatic_stop"] = auto_stop
        self.in_flight_on_event["phase"] = "operator_stop"
        stop_line, stop_send_ns, stop_ack_ns = self._response(
            "TX STOP", lambda row: row.startswith("TX_STOPPED ") and "reason=operator-stop" in row,
            STOP_ACK_TIMEOUT_MS, check_iqs=True,
        )
        stopped = validate_tx_stopped(stop_line, "operator-stop")
        stop_rtt_ms = (stop_ack_ns - stop_send_ns) / 1_000_000
        self._max_stop_rtt_ms = max(self._max_stop_rtt_ms, stop_rtt_ms)
        final_gate = self._verify_off_now(f"pair_{pair_index + 1}_on_post")
        self.in_flight_on_event["final_gate"] = final_gate
        self.source_verified_off = True
        result = {
            "condition": "ON", "potential_start": True,
            "projected_finish_before_arm_ms": projected_before_arm,
            "projected_finish_before_start_ms": projected_before_start,
            "arm": {"ack": arm, "send_ns": arm_send_ns, "ack_ns": arm_ack_ns, "rtt_ms": arm_rtt_ms},
            "start": {"ack": start, "send_ns": start_send_ns, "ack_ns": start_ack_ns, "rtt_ms": start_rtt_ms},
            "active_tg": {"reply": active_line, **active_tg, "send_ns": tg_send_ns, "receive_ns": tg_receive_ns, "rtt_ms": active_rtt_ms},
            "pulse_ms": TX_PULSE_MS,
            "sdk_hard_deadline_ms": TX_HARD_DEADLINE_MS,
            "automatic_stop": auto_stop,
            "operator_stop": {"ack": stopped, "send_ns": stop_send_ns, "ack_ns": stop_ack_ns, "rtt_ms": stop_rtt_ms},
            "final_gate": final_gate,
        }
        self.events.append(result)
        self.in_flight_on_event = None
        return result

    def run_pairs(self) -> list[dict[str, Any]]:
        if not self.source_verified_off:
            raise PilotError("initial source identity/off gate has not passed")
        pair_records: list[dict[str, Any]] = []
        try:
            for pair_index, order in enumerate(PAIR_ORDERS):
                self._check_iqs()
                record: dict[str, Any] = {"pair": pair_index + 1, "order": list(order), "events": []}
                for condition_index, condition in enumerate(order):
                    self._check_iqs()
                    if condition == "OFF":
                        event = self._run_off_window(pair_index)
                        record["events"].append(event)
                        self.events.append(event)
                    else:
                        event = self._run_on_event(pair_index, condition_index)
                        record["events"].append(event)
                pair_records.append(record)
                self.sleep(PAIR_TRANSITION_MS / 1000)
                self._check_iqs()
            elapsed_ms = (self.now_ns() - self.session_start_ns) / 1_000_000
            if elapsed_ms > self.schedule_cutoff_ms:
                raise PilotError(f"actual schedule completion {elapsed_ms:.3f} ms exceeded {self.schedule_cutoff_ms} ms cutoff")
            if elapsed_ms + IQS_END_GUARD_MS > self.session_duration_ms:
                raise PilotError("completed schedule did not retain the 200 ms IQS end guard")
            return pair_records
        except Exception as exc:
            if self.in_flight_on_event is not None:
                self.events.append({
                    "incomplete_on_event": self.in_flight_on_event,
                    "error_type": type(exc).__name__,
                    "error_detail": "Raw serial response omitted.",
                })
                self.in_flight_on_event = None
            if self.source_start_writes or not self.source_verified_off:
                try:
                    recovery = self.emergency_stop(f"pilot_abort:{type(exc).__name__}")
                    self.events.append({"emergency_stop": recovery})
                except Exception:
                    # Propagate the safety failure; the receipt includes it.
                    raise
            raise


def _read_command_line(port: BytePort, command: str, *, timeout_ms: int = 1000) -> str:
    payload = (command + "\n").encode("ascii")
    written = port.write(payload)
    if written != len(payload):
        raise PilotError(f"short receiver write for {command!r}")
    deadline = time.perf_counter_ns() + timeout_ms * 1_000_000
    prefix = _read_exact(port, 1, deadline, now_ns=time.perf_counter_ns)
    return _line_from_prefix(port, prefix, deadline, now_ns=time.perf_counter_ns)


def _open_serial(port_name: str, baud: int) -> BytePort:
    # Import lazily: host tests and receiver/source protocol helpers need no
    # pyserial installation, and no import-time hardware operation is possible.
    import serial  # type: ignore[import-not-found]

    device = serial.Serial()
    device.port = port_name
    device.baudrate = baud
    device.timeout = POLL_SLICE_MS / 1000
    device.write_timeout = 0.5
    device.dtr = False
    device.rts = False
    device.open()
    # The native USB Serial/JTAG endpoint can deliver late boot-console text
    # from a preceding reset. Drain it before command/reply framing; otherwise
    # it can prefix the first SAFEINFO line. Match the already-qualified S3
    # receive tool's one-second startup wait and 250 ms quiet interval.
    time.sleep(1.0)
    deadline = time.monotonic() + 3.0
    quiet_since = time.monotonic()
    drained = 0
    while time.monotonic() < deadline:
        waiting = device.in_waiting
        if waiting:
            drained += len(device.read(waiting))
            quiet_since = time.monotonic()
        elif time.monotonic() - quiet_since >= 0.25:
            break
        else:
            time.sleep(0.02)
    device.reset_input_buffer()
    device._sdr_startup_bytes_discarded = drained
    return device


def _verify_receiver(port: BytePort) -> dict[str, Any]:
    safe = _read_command_line(port, "SAFEINFO?")
    version = _read_command_line(port, "VERSION?")
    caps = _read_command_line(port, "CAPS")
    verified = validate_receiver_identity(version, caps, safe)
    tune = _read_command_line(port, "FREQ 2412")
    if tune != "OK stored":
        raise PilotError(f"receiver tune failed: {tune!r}")
    safe_after_tune = _read_command_line(port, "SAFEINFO?")
    if not safe_after_tune.endswith(SAFEINFO):
        raise PilotError("receiver did not remain radio-off after tuning")
    return {
        **verified,
        "initial_safeinfo": safe,
        "tune_reply": tune,
        "safeinfo_after_tune": safe_after_tune,
        "safeinfo_after_tune_console_prefix": safe_after_tune[:-len(SAFEINFO)],
    }


def _start_iqs(
    port: BytePort,
    raw_path: Path,
    *,
    duration_ms: int = IQS_DURATION_MS,
    decimation: int = IQS_DECIMATION,
    bits: int = IQS_BITS,
) -> tuple[IqsStreamReader, int, dict[str, int], str]:
    command = f"RX IQS {duration_ms} {decimation} {bits} 6"
    payload = (command + "\n").encode("ascii")
    if port.write(payload) != len(payload):
        raise PilotError("short COM16 IQS command write")
    deadline = time.perf_counter_ns() + 5000 * 1_000_000
    first = _line_from_prefix(port, _read_exact(port, 1, deadline, now_ns=time.perf_counter_ns), deadline, now_ns=time.perf_counter_ns)
    if first != "RXACTIVE bounded":
        raise PilotError(f"IQS did not enter bounded RX: {first!r}")
    config_line = _line_from_prefix(port, _read_exact(port, 1, deadline, now_ns=time.perf_counter_ns), deadline, now_ns=time.perf_counter_ns)
    config_ns = time.perf_counter_ns()
    config_error: str | None = None
    try:
        config = validate_iqs_config(config_line, decimation=decimation, bits=bits)
    except PilotError as exc:
        config_error = str(exc)
        config = {
            "input_rate_hz": IQS_INPUT_HZ,
            "decimation": decimation,
            "bits": bits,
            "shift": max(0, 15 - bits),
            "mode": IQS_MODE,
            "center_mhz": IQS_CENTER_MHZ,
        }
    reader = IqsStreamReader(port, raw_path, config, config_ns, duration_ms=duration_ms, command=command)
    reader.start()
    if config_error:
        reader._mark_error(f"iqs_config_mismatch:{config_error}")
    return reader, config_ns, config, config_line


def run_receiver_only(
    receiver: BytePort,
    output_dir: Path,
    *,
    duration_ms: int = IQS_DURATION_MS,
    decimation: int = IQS_DECIMATION,
    bits: int = IQS_BITS,
) -> dict[str, Any]:
    identity = _verify_receiver(receiver)
    reader, config_ns, config, config_line = _start_iqs(
        receiver, output_dir / "com16-iqs.iqs", duration_ms=duration_ms,
        decimation=decimation, bits=bits,
    )
    reader.join((duration_ms + IQS_JOIN_SLACK_MS) / 1000)
    if reader.is_alive():
        raise PilotError("bounded receiver stream did not terminate before deadline")
    return {
        "mode": "receiver-only",
        "receiver_identity": identity,
        "iqs_command": reader.command,
        "iqs_config_line": config_line,
        "iqs_config_ns": config_ns,
        "iqs": reader.receipt(),
        "result": "PASS" if reader.receipt()["result"] == "PASS" else "FAIL",
    }


def run_authorized_pilot(
    receiver: BytePort,
    source: BytePort,
    output_dir: Path,
    *,
    receiver_identity: dict[str, Any] | None = None,
    duration_ms: int = IQS_DURATION_MS,
    decimation: int = IQS_DECIMATION,
    bits: int = IQS_BITS,
) -> dict[str, Any]:
    identity = receiver_identity if receiver_identity is not None else _verify_receiver(receiver)
    # Initial source identity/off queries precede IQS. Instantiate a temporary
    # controller for them; the scheduled controller starts its clock at IQS config.
    pre_controller = SourceController(source, _HealthyPlaceholder(), session_start_ns=time.perf_counter_ns())
    source_identity = pre_controller.verify_initial_off()
    schedule_cutoff_ms = duration_ms - IQS_END_GUARD_MS
    reader, config_ns, config, config_line = _start_iqs(
        receiver, output_dir / "com16-iqs.iqs", duration_ms=duration_ms,
        decimation=decimation, bits=bits,
    )
    controller = SourceController(
        source,
        reader,
        session_start_ns=config_ns,
        session_duration_ms=duration_ms,
        schedule_cutoff_ms=schedule_cutoff_ms,
    )
    controller.source_verified_off = True
    pair_records: list[dict[str, Any]] = []
    error: str | None = None
    ready_frames_at_start = 0
    try:
        reader.wait_ready(timeout_ms=500)
        ready_frames_at_start = reader.consecutive_valid_frames
        # Carry initial TG query RTT into the future-event projection.
        controller._max_gate_rtt_ms = max(10.0, pre_controller._max_gate_rtt_ms)
        controller.source_verified_off = True
        pair_records = controller.run_pairs()
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        if (controller.source_start_writes or not controller.source_verified_off) and not controller.emergency_attempted:
            try:
                controller.emergency_stop(error)
            except Exception as recovery_exc:
                error += f"; safe-off verification failed: {type(recovery_exc).__name__}: {recovery_exc}"
    finally:
        reader.join((duration_ms + IQS_JOIN_SLACK_MS) / 1000)
    if reader.is_alive():
        error = (error + "; " if error else "") + "IQS reader did not finish within bounded session"
    if reader.stream_error:
        error = (error + "; " if error else "") + f"IQS stream failed: {reader.stream_error}"
        if controller.potential_starts and not controller.emergency_attempted:
            try:
                controller.emergency_stop("final_iqs_integrity_failure")
            except Exception as recovery_exc:
                error += f"; safe-off verification failed: {recovery_exc}"
    final_source: dict[str, Any] | None = None
    try:
        if controller.potential_starts or controller.source_start_writes:
            final_source = controller.verify_initial_off()
        else:
            final_source = source_identity
    except Exception as exc:
        error = (error + "; " if error else "") + f"final source off verification failed: {exc}"
        if controller.potential_starts and not controller.emergency_attempted:
            try:
                controller.emergency_stop("final_source_status_ambiguous")
            except Exception as recovery_exc:
                error += f"; safe-off verification failed: {recovery_exc}"
    return {
        "mode": "authorized-pilot",
        "receiver_identity": identity,
        "source_identity_before_iqs": source_identity,
        "iqs_command": reader.command,
        "iqs_duration_ms": duration_ms,
        "iqs_config_line": config_line,
        "iqs_config_ns": config_ns,
        "readiness": {
            "required_valid_consecutive_frames": READY_FRAME_COUNT,
            "baseline_ms_after_iqs_config": BASELINE_MS,
            "ready_frames_at_start": ready_frames_at_start,
        },
        "pairs": pair_records,
        "potential_source_starts": controller.potential_starts,
        "source_start_writes": controller.source_start_writes,
        "source_events": controller.events,
        "projected_schedule_cutoff_ms": controller.schedule_cutoff_ms,
        "iqs_end_guard_ms": IQS_END_GUARD_MS,
        "final_source_off": final_source,
        "iqs": reader.receipt(),
        "error": error,
        "result": "PASS" if error is None and len(pair_records) == len(PAIR_ORDERS) and reader.receipt()["result"] == "PASS" else "FAIL",
    }


class _HealthyPlaceholder:
    def check_healthy(self) -> None:
        return


def _default_output_dir() -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return Path("evidence/physical/auxiliary/cross-family-iqs-pilot/runs") / stamp


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=_default_output_dir())
    parser.add_argument("--duration-ms", type=int, choices=(2500, 4500, 5000), default=2500)
    parser.add_argument("--iqs-decimation", type=int, choices=(64, 128, 256, 512, 1024), default=IQS_DECIMATION)
    parser.add_argument("--iqs-bits", type=int, choices=(4, 8, 16), default=IQS_BITS)
    parser.add_argument(
        "--preflight-source-only", action="store_true",
        help="query one explicitly selected TX source and confirm it is radio/gate-off; sends no ARM/START",
    )
    parser.add_argument(
        "--source-port",
        help="source port for --preflight-source-only (required; never inferred from a COM number)",
    )
    parser.add_argument(
        "--execute-authorized-pilot", action="store_true",
        help="after all identity/readiness/timing gates, run the exact five-pair bounded TX pilot",
    )
    args = parser.parse_args(argv)
    if args.preflight_source_only:
        if not args.source_port:
            parser.error("--preflight-source-only requires an explicit --source-port")
        if args.execute_authorized_pilot:
            parser.error("--preflight-source-only cannot be combined with --execute-authorized-pilot")
        output_dir: Path = args.output_dir
        try:
            output_dir.mkdir(parents=True, exist_ok=False)
        except FileExistsError:
            parser.error(f"refusing to reuse existing output directory: {output_dir}")
        source = None
        failure_type = None
        source_state = None
        startup_bytes_discarded = None
        try:
            source = _open_serial(args.source_port, SOURCE_BAUD)
            startup_bytes_discarded = getattr(source, "_sdr_startup_bytes_discarded", None)
            controller = SourceController(
                source, None, session_start_ns=time.perf_counter_ns(),
            )
            source_state = controller.verify_initial_off()
        except Exception as exc:
            # Do not persist the raw INFO line: it contains unique chip and MAC identifiers.
            failure_type = type(exc).__name__
        finally:
            if source is not None:
                source.close()
        receipt = {
            "schema": "s3-cross-family-tx-source-preflight/1",
            "created_utc": utc_now(),
            "mode": "source-only-read-only-preflight",
            "port": args.source_port,
            "baud": SOURCE_BAUD,
            "read_only_commands": ["INFO", "TX GATE?"],
            "source_identity": source_state,
            "startup_bytes_discarded": startup_bytes_discarded,
            "firmware_image_sha256": None,
            "firmware_image_hash_status": "NOT-READ; live INFO identifies profile but does not attest image bytes",
            "arm_or_start_command_sent": False,
            "receive_session_started": False,
            "rf_transmission": "none",
            "result": "PASS" if source_state is not None else "FAIL",
        }
        if failure_type is not None:
            receipt["failure_type"] = failure_type
            receipt["failure_detail"] = "Read-only identity/gate validation failed; raw response omitted."
        with (output_dir / "source-preflight.json").open("x", encoding="utf-8", newline="\n") as output:
            json.dump(receipt, output, indent=2)
            output.write("\n")
        print(json.dumps(receipt, indent=2))
        return 0 if receipt["result"] == "PASS" else 1
    if args.source_port and not args.execute_authorized_pilot:
        parser.error("--source-port requires --preflight-source-only or --execute-authorized-pilot")
    if args.execute_authorized_pilot and args.duration_ms != 4500:
        parser.error("source-on mode requires the current preregistered 4500 ms receiver window")
    output_dir: Path = args.output_dir
    source_port = args.source_port or SOURCE_PORT
    output_dir.mkdir(parents=True, exist_ok=False)
    receiver = source = None
    receipt: dict[str, Any]
    try:
        receiver = _open_serial(RECEIVER_PORT, RECEIVER_BAUD)
        if args.execute_authorized_pilot:
            # Qualify COM16 before opening the transmitter endpoint.  A
            # receiver identity failure must leave the source port unopened.
            receiver_identity = _verify_receiver(receiver)
            source = _open_serial(source_port, SOURCE_BAUD)
            receipt = run_authorized_pilot(
                receiver,
                source,
                output_dir,
                receiver_identity=receiver_identity,
                duration_ms=args.duration_ms,
                decimation=args.iqs_decimation,
                bits=args.iqs_bits,
            )
        else:
            receipt = run_receiver_only(
                receiver, output_dir, duration_ms=args.duration_ms,
                decimation=args.iqs_decimation, bits=args.iqs_bits,
            )
    except Exception as exc:
        receipt = {
            "mode": "authorized-pilot" if args.execute_authorized_pilot else "receiver-only",
            "result": "FAIL",
            "error_type": type(exc).__name__,
            "error_detail": "Raw serial response omitted.",
        }
    finally:
        if source is not None:
            source.close()
        if receiver is not None:
            receiver.close()
    receipt.update({
        "schema": "sdr8266-cross-family-iqs-tx-pilot/1",
        "created_utc": utc_now(),
        "ports": {"receiver": RECEIVER_PORT, "source": source_port if args.execute_authorized_pilot else None},
        "baud": {"receiver": RECEIVER_BAUD, "source": SOURCE_BAUD if args.execute_authorized_pilot else None},
        "execute_authorized_pilot_flag": bool(args.execute_authorized_pilot),
        "iqs_duration_ms": args.duration_ms,
        "iqs_decimation": args.iqs_decimation,
        "iqs_bits": args.iqs_bits,
        "iqs_output_rate_hz": IQS_INPUT_HZ // args.iqs_decimation,
        "iqs_command": f"RX IQS {args.duration_ms} {args.iqs_decimation} {args.iqs_bits} 6",
        "source_port_opened": source is not None,
        "startup_bytes_discarded_before_commands": {
            "receiver": getattr(receiver, "_sdr_startup_bytes_discarded", None),
            "source": getattr(source, "_sdr_startup_bytes_discarded", None) if source is not None else None,
        },
        "rf_transmission_claim": "not independently measured; fixed low-power profile name only" if args.execute_authorized_pilot else "none",
    })
    if source is None:
        receipt.setdefault("potential_source_starts", 0)
        receipt.setdefault("source_start_writes", 0)
    (output_dir / "run-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2))
    return 0 if receipt.get("result") == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
