"""Identity-gated capture orchestration for the TX 0.1.21 fixed source.

This module is intentionally version-specific.  It never installs firmware and
has no implicit TX path: callers must explicitly select ``bounded-active`` to
send the fixed 30 ms ``RAWBURST_WINDOW`` command.  ``arm-only`` sends ARM and
gate/status queries, but never sends a TX START command.
"""

from __future__ import annotations

import json
import math
import re
import secrets
import time
from contextlib import ExitStack
from pathlib import Path
from typing import Any, Callable

import serial

from .rawburst_capture import capture_on_serial
from .rawburst018 import RAW32_018_PREFILLS
from .rawburst019 import _Rawburst019SerialAdapter, _allow_019_profile
from .rawburst_gates import MIN_SOURCE_GATE_MARGIN_AFTER_RAW32_GO_US
from .serialbench import DEFAULT_BAUD, _connect, validate_candidate_fingerprint

TX021_FIRMWARE = "sdr8266-tx-fixed-2412"
TX021_VERSION = "0.1.21"
TX021_ARM_COMMAND = b"TX ARM LOW_POWER_ISM_2412\n"
TX021_START_COMMAND = b"TX START RAWBURST_WINDOW\n"
TX021_GATE_COMMAND = b"TX GATE?\n"
TX021_ESTOP_COMMAND = b"TX ESTOP\n"
ARM_LEASE_MS = 5000
ARM_LEASE_MARGIN_MS = 300
ARM_ACK_TO_GO_MAX_MS = 1000
GATE_ADMISSION_MIN_US = 2500
TONE_GATE_MASK = 0x00040000
DEFAULT_PREFILL = 0x5AA


class TX021CaptureError(RuntimeError):
    """A failed TX 0.1.21 operation with any recovery receipt attached."""


class _TX021PreparedReceiver:
    """Wrap RAW32 0.1.9 PREPARE/GO and guard arm-only lease at the GO write."""

    def __init__(self, adapter: _Rawburst019SerialAdapter, peer: "TX021Peer",
                 *, enforce_arm_lease: bool, enforce_ack_to_go: bool) -> None:
        self.adapter = adapter
        self.peer = peer
        self.enforce_arm_lease = enforce_arm_lease
        self.enforce_ack_to_go = enforce_ack_to_go
        self.arm_lease_remaining_ms_at_go: float | None = None
        self.arm_ack_to_go_ms: float | None = None
        self.go_adapter_write_monotonic_ns: int | None = None

    def write(self, data: bytes) -> int:
        if data.startswith(b"RAW32 ") and self.enforce_ack_to_go:
            self.peer.require_arm_ack_to_go_alive()
            if self.enforce_arm_lease:
                self.peer.require_arm_lease_alive()
                assert self.peer.arm_host_started_ns is not None
                deadline_ns = (self.peer.arm_host_started_ns +
                               (ARM_LEASE_MS - self.peer.lease_margin_ms) * 1_000_000)
                self.arm_lease_remaining_ms_at_go = (
                    deadline_ns - time.monotonic_ns()) / 1_000_000.0
            assert self.peer.arm_ack_received_monotonic_ns is not None
            self.go_adapter_write_monotonic_ns = time.monotonic_ns()
            self.arm_ack_to_go_ms = (
                self.go_adapter_write_monotonic_ns -
                self.peer.arm_ack_received_monotonic_ns) / 1_000_000.0
        return self.adapter.write(data)

    def __getattr__(self, name: str) -> Any:
        return getattr(self.adapter, name)


def _kv(line: str) -> dict[str, str]:
    return dict(token.split("=", 1) for token in line.split() if "=" in token)


def _public_info(info: dict[str, Any]) -> dict[str, Any]:
    """Remove hardware-unique chip IDs and MAC addresses from receipts."""
    return {key: value for key, value in info.items()
            if key not in {"chip_id", "flash_chip_id", "mac"}}


def _safe_off(info: dict[str, Any]) -> bool:
    return (
        info.get("radio") == "off"
        and info.get("shutdown_checks_passed") is True
        and info.get("tone_gate_off_readback") is True
        and info.get("pbus_teardown_ok") is True
        and info.get("manual_mode_off_readback") is True
        and info.get("wifi_off_readback") is True
        and info.get("tx_clock_disable_issued") is True
        and info.get("tx_clock_readback_available") is False
    )


def _positive_tx021_identity(info: dict[str, Any]) -> bool:
    """Whether INFO identifies this exact target well enough for its safe ESTOP."""
    return (
        (info.get("firmware"), info.get("version")) == (TX021_FIRMWARE, TX021_VERSION)
        and info.get("chip") == "ESP8266EX"
        and info.get("cpu_mhz") == 80
        and info.get("flash_bytes") == 4_194_304
        and "rawburst-window" in set(str(info.get("capabilities", "")).split(","))
        and info.get("tx_clock_readback_available") is False
    )


def _wait_line(ser: serial.Serial, timeout_s: float, accepted: tuple[str, ...]) -> str:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        raw = ser.readline()
        if not raw:
            continue
        line = raw.decode("ascii", errors="strict").strip()
        if line.startswith(accepted) or line.startswith("ERR "):
            return line
    raise TimeoutError(f"no {accepted!r} response from TX 0.1.21")


def _read_info(ser: serial.Serial, timeout_s: float = 1.5) -> dict[str, Any]:
    ser.reset_input_buffer()
    ser.write(b"INFO\n")
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        raw = ser.readline()
        if not raw:
            continue
        try:
            info = json.loads(raw.decode("utf-8", errors="strict"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
        if info.get("type") in {"hello", "info"}:
            return info
    raise TimeoutError("no TX 0.1.21 INFO response")


def _validate_profile(info: dict[str, Any], *, expected_radio: str) -> None:
    if not _positive_tx021_identity(info):
        raise RuntimeError("TX source is not the expected TX 0.1.21 fixed-2412 / 80 MHz / 4 MiB profile")
    if info.get("radio") != expected_radio:
        raise RuntimeError(f"TX 0.1.21 must report radio={expected_radio} for this operation")
    expected_channel = 1 if expected_radio in {"armed", "tx"} else 0
    expected_center_mhz = 2412 if expected_radio in {"armed", "tx"} else 0
    if (info.get("channel") != expected_channel
            or info.get("center_mhz") != expected_center_mhz
            or info.get("ask") != 63
            or info.get("apwr_code") != 32):
        raise RuntimeError("TX 0.1.21 reported a mismatched fixed 2412 MHz source profile")
    if expected_radio == "off" and not _safe_off(info):
        raise RuntimeError("TX 0.1.21 must report all shutdown checks passing before/after capture")


class TX021Peer:
    """Strict command/telemetry adapter for one open TX 0.1.21 serial session."""

    def __init__(self, ser: serial.Serial, *, lease_margin_ms: int = ARM_LEASE_MARGIN_MS,
                 gate_admission_min_us: int = GATE_ADMISSION_MIN_US) -> None:
        if (not isinstance(lease_margin_ms, int) or isinstance(lease_margin_ms, bool)
                or not 100 <= lease_margin_ms < ARM_LEASE_MS):
            raise ValueError("lease_margin_ms must be an integer in 100..4999")
        if (not isinstance(gate_admission_min_us, int) or isinstance(gate_admission_min_us, bool)
                or not 1 <= gate_admission_min_us <= 30_000):
            raise ValueError("gate_admission_min_us must be an integer in 1..30000")
        self.ser = ser
        self.lease_margin_ms = lease_margin_ms
        self.gate_admission_min_us = gate_admission_min_us
        self.initial_info: dict[str, Any] | None = None
        self.last_info: dict[str, Any] | None = None
        self.device_identity_verified = False
        self.preflight_passed = False
        self.commands: list[str] = []
        self.arm_ack: str | None = None
        self.arm_ack_received_monotonic_ns: int | None = None
        self.arm_telemetry: dict[str, Any] | None = None
        self.arm_info_crosscheck: dict[str, Any] | None = None
        self.start_ack: str | None = None
        self.arm_host_started_ns: int | None = None
        self.arm_verified = False
        self.start_verified = False
        self.stop_receipt: dict[str, Any] | None = None
        self._last_gate: dict[str, Any] | None = None

    def preflight(self) -> dict[str, Any]:
        info = _read_info(self.ser)
        self.last_info = info
        self.device_identity_verified = _positive_tx021_identity(info)
        if not self.device_identity_verified:
            raise RuntimeError("TX board INFO did not positively identify the supported TX 0.1.21 target")
        self.initial_info = info
        _validate_profile(info, expected_radio="off")
        self.preflight_passed = True
        return _public_info(info)

    def _arm(self) -> dict[str, Any]:
        if self.initial_info is None or not self.preflight_passed:
            raise RuntimeError("TX 0.1.21 source must pass status preflight before ARM")
        if self.arm_verified:
            raise RuntimeError("TX 0.1.21 ARM may be issued only once per capture row")
        self.ser.reset_input_buffer()
        self.arm_host_started_ns = time.monotonic_ns()
        self.commands.append("TX ARM LOW_POWER_ISM_2412")
        self.ser.write(TX021_ARM_COMMAND)
        line = _wait_line(self.ser, 2.0, ("TX_ARMED ",))
        self.arm_ack_received_monotonic_ns = time.monotonic_ns()
        fields = _kv(line)
        try:
            register = int(fields["arm_tone_register_readback"], 16)
            arm_ms = int(fields["arm_ms"])
        except (KeyError, ValueError) as exc:
            raise RuntimeError(f"malformed TX 0.1.21 ARM telemetry: {line!r}") from exc
        valid = (
            line.startswith("TX_ARMED ")
            and fields.get("channel") == "1"
            and fields.get("center_mhz") == "2412"
            and fields.get("tone_k") == "0"
            and fields.get("ask") == "63"
            and fields.get("apwr_code") == "32"
            and fields.get("radio") == "armed"
            and arm_ms == ARM_LEASE_MS
            and fields.get("tx_clock_disable_issued") == "1"
            and fields.get("tx_clock_readback_available") == "false"
            and fields.get("arm_tone_gate_off_readback") == "1"
            and (register & TONE_GATE_MASK) == 0
        )
        if not valid:
            raise RuntimeError(f"TX 0.1.21 ARM receipt failed its fixed-profile/readback gate: {line!r}")
        self.arm_ack = line
        self.arm_verified = True
        self.arm_telemetry = {
            "ack": line,
            "register_readback": register,
            "register_readback_hex": f"0x{register:08X}",
            "gate_off_readback": True,
            "tx_clock_disable_issued": True,
            "tx_clock_readback_available": False,
        }
        return {
            "ack": line,
            "arm_lease_ms_reported": arm_ms,
            "arm_tone_register_readback": f"0x{register:08X}",
            "arm_tone_gate_off_readback": True,
            "tx_clock_disable_issued": True,
            "tx_clock_readback_available": False,
            "lease_clock": "host monotonic; starts immediately before ARM write, conservatively early",
        }

    def arm_only(self) -> dict[str, Any]:
        """ARM only; this path never writes TX START."""
        result = self._arm()
        info = _read_info(self.ser)
        self.last_info = info
        _validate_profile(info, expected_radio="armed")
        try:
            info_register = int(str(info["last_arm_tone_register_readback"]), 16)
        except (KeyError, ValueError) as exc:
            raise RuntimeError("fresh TX INFO omitted a valid latest-ARM tone-register snapshot") from exc
        if (info.get("last_arm_tone_register_readback_valid") is not True
                or info_register != self.arm_telemetry["register_readback"]
                or info.get("last_arm_tone_gate_off_readback") is not True
                or info.get("tx_clock_disable_issued") is not True):
            raise RuntimeError(
                "fresh TX INFO latest-ARM snapshot did not match the TX_ARMED acknowledgement")
        crosscheck = {
            "result": "PASS",
            "info": _public_info(info),
            "register_readback_matches_arm_ack": True,
            "gate_off_readback": True,
            "tx_clock_disable_issued": True,
            "tx_clock_readback_available": False,
        }
        self.arm_info_crosscheck = crosscheck
        gate = self.verify_capture_gate()
        self.require_arm_lease_alive()
        result["condition"] = "armed-but-never-started"
        result["tx_start_command_sent"] = False
        result["fresh_info_arm_crosscheck"] = crosscheck
        result["live_gate_readback"] = gate
        result["radio_interpretation"] = (
            "tone gate readback is checked separately; PHY preparation enters WIFI_STA, "
            "so this is not a radio-off or zero-emission control"
        )
        return result

    def bounded_active_start(self) -> dict[str, Any]:
        """ARM and explicitly request the fixed 30 ms 2412 MHz test pulse."""
        result = self._arm()
        self.commands.append("TX START RAWBURST_WINDOW")
        self.ser.write(TX021_START_COMMAND)
        line = _wait_line(self.ser, 1.5, ("TX_STARTING ",))
        fields = _kv(line)
        required = {
            "mode": "rawburst-window", "pulse_ms": "30",
            "sdk_timer_gate_deadline_ms": "100", "channel": "1",
            "center_mhz": "2412", "tone_k": "0", "ask": "63",
            "apwr_code": "32", "measured_rf_power": "false",
        }
        if (not line.startswith("TX_STARTING ")
                or any(fields.get(key) != value for key, value in required.items())):
            raise RuntimeError(f"TX 0.1.21 active-start receipt failed bounded profile gate: {line!r}")
        self.start_ack = line
        self.start_verified = True
        result.update({
            "condition": "bounded-active",
            "start_ack": line,
            "tx_start_command_sent": True,
            "bounded_pulse_ms": 30,
            "independent_sdk_hard_deadline_ms": 100,
            "measured_rf_power": False,
        })
        return result

    def verify_capture_gate(self) -> dict[str, Any]:
        """Read the live tone gate and admit CAP20/RAW32 within the ARM lease."""
        if not self.arm_verified or self.arm_host_started_ns is None:
            raise RuntimeError("cannot check TX 0.1.21 gate before verified ARM")
        before_ns = time.perf_counter_ns()
        deadline_ns = self.arm_host_started_ns + (ARM_LEASE_MS - self.lease_margin_ms) * 1_000_000
        if time.monotonic_ns() >= deadline_ns:
            raise TimeoutError("TX 0.1.21 five-second ARM lease is too close to expiry for capture")
        self.ser.reset_input_buffer()
        self.commands.append("TX GATE?")
        self.ser.write(TX021_GATE_COMMAND)
        line = _wait_line(self.ser, 1.0, ("TG ",))
        parts = line.split()
        if len(parts) not in {5, 6} or parts[0] != "TG":
            raise RuntimeError(f"malformed TX GATE? response: {line!r}")
        try:
            active, gate, pulse_index, remaining_us = map(int, parts[1:5])
            ask_code = int(parts[5]) if len(parts) == 6 else None
        except ValueError as exc:
            raise RuntimeError(f"malformed TX GATE? numeric fields: {line!r}") from exc
        after_ns = time.perf_counter_ns()
        if time.monotonic_ns() >= deadline_ns:
            raise TimeoutError("TX 0.1.21 ARM lease margin expired during gate query")
        query_rtt_us = math.ceil((after_ns - before_ns) / 1000.0)
        remaining_lower_bound_us = max(0, remaining_us - query_rtt_us)
        if self.start_verified:
            if (active != 1 or gate != 1
                    or remaining_lower_bound_us < self.gate_admission_min_us):
                raise RuntimeError(
                    "bounded-active capture gate not admitted: require active=1, gate=1, "
                    f"remaining_lower_bound_us>={self.gate_admission_min_us} after subtracting "
                    f"the {query_rtt_us} us TX GATE? round trip; got {line!r}"
                )
        elif active != 0 or gate != 0:
            raise RuntimeError(
                f"arm-only control requires live inactive/low tone gate and no TX START: {line!r}"
            )
        self._last_gate = {
            "response": line,
            "active": active == 1,
            "gate": gate == 1,
            # The generic RAW32 replay validator uses these explicit control
            # names for an actively gated row.  They remain firmware
            # readbacks, not independent RF measurements.
            "tx_active_readback": active == 1,
            "tone_gate_register_readback": gate == 1,
            "pulse_index": pulse_index,
            "remaining_us": remaining_us,
            "query_rtt_us": query_rtt_us,
            "remaining_us_lower_bound_at_host_reply": remaining_lower_bound_us,
            "ask_code": ask_code,
            "_host_reply_monotonic_ns": after_ns,
            "lease_deadline_monotonic_ns_conservative": deadline_ns,
            "lease_margin_ms": self.lease_margin_ms,
            "arm_lease_admission": "PASS",
        }
        return dict(self._last_gate)

    def finish(self) -> dict[str, Any]:
        """Send ESTOP and require the target's full shutdown response and INFO."""
        request_ns = time.monotonic_ns()
        self.commands.append("TX ESTOP")
        self.ser.reset_input_buffer()
        self.ser.write(TX021_ESTOP_COMMAND)
        line = _wait_line(self.ser, 2.0, ("TX_STOPPED ",))
        fields = _kv(line)
        required = (
            "radio=off", "shutdown_checks_passed=1", "gate_off_readback=1",
            "pbus_teardown_ok=1", "manual_mode_off_readback=1", "wifi_off_readback=1",
            "tx_clock_disable_issued=1", "tx_clock_readback=false",
        )
        if not line.startswith("TX_STOPPED ") or any(token not in line for token in required):
            raise RuntimeError(f"TX 0.1.21 ESTOP response failed shutdown gate: {line!r}")
        info = _read_info(self.ser)
        self.last_info = info
        if not _positive_tx021_identity(info) or not _safe_off(info):
            raise RuntimeError("TX 0.1.21 INFO did not confirm positive identity and final radio-off state")
        receipt = {
            "stop_command": "TX ESTOP",
            "stop_response": line,
            "request_monotonic_ns": request_ns,
            "ack_monotonic_ns": time.monotonic_ns(),
            "final_firmware": _public_info(info),
            "radio_off_verified": _safe_off(info),
            "shutdown_checks_passed": True,
        }
        if not receipt["radio_off_verified"]:
            raise RuntimeError("TX 0.1.21 INFO did not confirm final radio-off state")
        self.stop_receipt = receipt
        return receipt

    def abort(self) -> dict[str, Any]:
        """Best-effort safe stop; never issues TX START."""
        if not self.device_identity_verified:
            return {
                "radio_off_verified": False,
                "estop_attempted": False,
                "recovery_attempt": True,
                "reason": "no positive TX 0.1.21 identity; no command was sent",
                "observed_firmware": _public_info(self.last_info) if self.last_info else None,
            }
        try:
            result = self.finish()
            result["estop_attempted"] = True
            result["recovery_attempt"] = True
            return result
        except Exception as exc:
            return {
                "radio_off_verified": False,
                "estop_attempted": True,
                "recovery_attempt": True,
                "error": f"{type(exc).__name__}: {exc}",
                "commands": list(self.commands),
            }

    def verify_off(self) -> dict[str, Any]:
        info = _read_info(self.ser)
        _validate_profile(info, expected_radio="off")
        return {
            "result": "PASS",
            "radio_off_verified": True,
            "shutdown_checks_passed": True,
            "firmware": _public_info(info),
        }

    def require_arm_lease_alive(self) -> None:
        if self.arm_host_started_ns is None:
            raise RuntimeError("TX 0.1.21 ARM has not been issued")
        deadline = self.arm_host_started_ns + (ARM_LEASE_MS - self.lease_margin_ms) * 1_000_000
        if time.monotonic_ns() >= deadline:
            raise TimeoutError("capture completed outside the conservative TX 0.1.21 ARM lease margin")

    def require_arm_ack_to_go_alive(self) -> None:
        if self.arm_ack_received_monotonic_ns is None:
            raise RuntimeError("RAW32 GO requires a verified TX 0.1.21 ARM acknowledgement")
        age_ns = time.monotonic_ns() - self.arm_ack_received_monotonic_ns
        if age_ns < 0 or age_ns > ARM_ACK_TO_GO_MAX_MS * 1_000_000:
            raise TimeoutError(
                f"TX 0.1.21 ARM-ACK-to-GO bound of {ARM_ACK_TO_GO_MAX_MS} ms expired; no GO sent")


def capture_tx021_condition(
    *,
    source_port: str,
    receiver_port: str,
    source_usb_identity_sha256: str,
    receiver_usb_identity_sha256: str,
    condition: str,
    output_path: str | Path,
    source_alias: str,
    receiver_alias: str,
    source_label: str,
    channel: int,
    sample_count: int,
    sample_rate_hz: float,
    prefill: int = DEFAULT_PREFILL,
    nonce: str | None = None,
    encoding: str = "raw32",
    receiver_baud: int = 115200,
    receiver_timeout_s: float = 10.0,
    peer_factory: Callable[..., TX021Peer] = TX021Peer,
    restoration_hook: Callable[[], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run one pinned condition through the existing finite rawburst engine.

    Both bridge fingerprints are mandatory.  The caller owns plan randomization,
    prior registration and firmware installation.  On the final row only, it may
    supply an explicit restoration hook; that hook runs after both serial ports
    close and only after this row verifies the source and receiver are off.
    """
    if condition not in {"source-off", "arm-only", "bounded-active"}:
        raise ValueError("condition must be source-off, arm-only, or bounded-active")
    if source_port.casefold() == receiver_port.casefold():
        raise ValueError("TX source and receiver must use distinct serial ports")
    if source_alias.casefold() == receiver_alias.casefold():
        raise ValueError("TX source and receiver must use distinct board aliases")
    if channel != 1:
        raise ValueError("TX 0.1.21 fixed source is channel 1 / nominal 2412 MHz only")
    output = Path(output_path)
    expected_suffix = ".raw32" if encoding == "raw32" else ".cap20" if encoding == "cap20" else None
    if encoding != "raw32" or expected_suffix is None or output.suffix.lower() != expected_suffix:
        raise ValueError("TX 0.1.21 source-attribution rows require RAWBURST 0.1.9 RAW32 PREPARE/GO")
    if prefill not in RAW32_018_PREFILLS:
        raise ValueError("RAW32 prefill must be exactly 0x5AA or 0xA55")
    nonce = nonce or secrets.token_hex(4).upper()
    if not re.fullmatch(r"[0-9A-F]{8}", nonce):
        raise ValueError("RAW32 PREPARE/GO nonce must be eight uppercase hexadecimal digits")
    if receiver_baud != DEFAULT_BAUD:
        raise ValueError("the pinned RAWBURST 0.1.9 PREPARE/GO receiver uses 115200 baud")
    for fingerprint in (source_usb_identity_sha256, receiver_usb_identity_sha256):
        if not re.fullmatch(r"[0-9A-Fa-f]{64}", fingerprint):
            raise ValueError("both device USB identity SHA-256 fingerprints are required")
    sidecar = output.with_suffix(output.suffix + ".capture.json")
    failure_path = output.with_suffix(output.suffix + ".failure.json")
    if output.exists() or sidecar.exists() or failure_path.exists():
        raise FileExistsError(f"refusing to overwrite existing capture evidence: {output}")
    # Verify fingerprints before any serial open can reset a device.
    validate_candidate_fingerprint(source_port, source_usb_identity_sha256)
    validate_candidate_fingerprint(receiver_port, receiver_usb_identity_sha256)
    # Repeat the complete identity gate immediately before opening either port.
    validate_candidate_fingerprint(source_port, source_usb_identity_sha256)
    validate_candidate_fingerprint(receiver_port, receiver_usb_identity_sha256)

    receipt: dict[str, Any] | None = None
    peer: TX021Peer | None = None
    raw32_adapter: _Rawburst019SerialAdapter | None = None
    prepared_receiver: _TX021PreparedReceiver | None = None
    with ExitStack() as stack:
        source_ser = stack.enter_context(_connect(source_port, DEFAULT_BAUD, timeout=0.2))
        try:
            peer = peer_factory(source_ser)
            initial = peer.preflight()
            receiver_ser = stack.enter_context(
                _connect(receiver_port, receiver_baud, timeout=0.25))
            raw32_adapter = _Rawburst019SerialAdapter(
                receiver_ser, RAW32_018_PREFILLS[prefill], nonce, receiver_baud)
            prepared_receiver = _TX021PreparedReceiver(
                raw32_adapter, peer,
                enforce_arm_lease=(condition == "arm-only"),
                enforce_ack_to_go=(condition != "source-off"))

            def prepare_receiver() -> dict[str, Any]:
                ready = raw32_adapter.prepare(sample_count)
                if condition == "source-off":
                    off_status = peer.verify_off()
                    return {**ready, "source_off_status_after_ready": off_status}
                return ready

            capture_args: dict[str, Any] = {
                "channel": channel,
                "sample_count": sample_count,
                "sample_rate_hz": sample_rate_hz,
                "source_label": source_label,
                "baud": receiver_baud,
                "capture_port": receiver_port,
                "timeout_s": receiver_timeout_s,
                "capture_encoding": encoding,
                "capture_port_usb_identity_sha256": receiver_usb_identity_sha256,
                "source_port_usb_identity_sha256": source_usb_identity_sha256,
                "source_post_capture_check": peer.verify_off,
                "source_abort": peer.abort,
                "receiver_prepare": prepare_receiver,
            }
            if condition == "source-off":
                capture_args["source_off_control"] = True
            else:
                capture_args["source_start"] = (
                    peer.arm_only if condition == "arm-only" else peer.bounded_active_start
                )
                if condition == "bounded-active":
                    capture_args["source_capture_guard"] = peer.verify_capture_gate
                capture_args["source_finish"] = peer.finish
                capture_args["source_finish_after_data_header"] = True

            with _allow_019_profile():
                receipt = capture_on_serial(prepared_receiver, output, **capture_args)
            if (raw32_adapter.ready_fields is None
                    or raw32_adapter.end_fields is None
                    or not raw32_adapter.go_attempted
                    or not raw32_adapter.go_write_complete):
                raise RuntimeError("capture did not complete one validated RAWBURST 0.1.9 PREPARE/GO exchange")
            if condition in {"arm-only", "bounded-active"}:
                peer.require_arm_lease_alive()
            post = receipt.get("source_post_capture_status")
            if not isinstance(post, dict) or post.get("result") != "PASS":
                raise RuntimeError("post-capture TX status did not verify radio-off")
            if condition == "arm-only" and any(
                    command.startswith("TX START") for command in peer.commands):
                raise RuntimeError("arm-only control unexpectedly issued a TX START command")
            gate_go = receipt.get("source_control", {}).get(
                "capture_gate_go_admission", {})
            if condition == "bounded-active" and (
                    not isinstance(gate_go, dict)
                    or gate_go.get("result") != "PASS"
                    or int(gate_go.get("estimated_remaining_after_go_line_us", -1)) <
                    MIN_SOURCE_GATE_MARGIN_AFTER_RAW32_GO_US):
                raise RuntimeError("bounded-active RAW32 GO did not retain the registered post-GO margin")
            receipt.update({
                "overall_condition_result": "PASS",
                "tx021_condition": condition,
                "tx021_initial_firmware": initial,
                "tx021_commands": list(peer.commands),
                "tx021_arm_ack": peer.arm_ack,
                "tx021_start_ack": peer.start_ack,
                "tx021_arm_info_crosscheck": peer.arm_info_crosscheck,
                "tx021_live_gate_readback": peer._last_gate,
                "tx021_stop_receipt": peer.stop_receipt,
                "raw32_prepare_go": {
                    "protocol": "RAWBURST 0.1.9 PREPARE/readback then one-shot token-bound GO",
                    "prefill": RAW32_018_PREFILLS[prefill],
                    "nonce": nonce,
                    "ready": receipt.get("receiver_preparation"),
                    "ready_wire_fields": raw32_adapter.ready_fields,
                    "end_wire_fields": raw32_adapter.end_fields,
                    "go_attempted": raw32_adapter.go_attempted,
                    "go_write_complete": raw32_adapter.go_write_complete,
                    "ready_to_go_host_ms": raw32_adapter.ready_to_go_ms,
                    "trailer_sequence": int(raw32_adapter.end_fields["seq"]),
                    "trailer_nonce": raw32_adapter.end_fields["nonce"],
                    "go_command_wire_time_estimate_us": (
                        receipt.get("receiver_preparation", {}).get(
                            "go_command_wire_time_estimate_us")),
                    "maximum_host_ready_to_go_ms": 500,
                    "source_association_scope": {
                        "source-off": (
                            "source radio-off confirmed by firmware INFO before capture, after PREPARE, "
                            "and after capture; ambient RF presence was not characterized"),
                        "arm-only": (
                            "TX ARM plus fresh INFO latest-ARM snapshot and live tone-gate-off readback; "
                            "no TX START; PHY-prepared state may affect capture; no shared RF/sample clock"),
                        "bounded-active": (
                            "commanded source gate readback, live gate check, GO admission and bounded "
                            "CCOUNT start; no shared RF/sample clock or calibrated RF interpretation"),
                    }[condition],
                    "arm_ack_received_monotonic_ns": peer.arm_ack_received_monotonic_ns,
                    "go_adapter_write_monotonic_ns": (
                        prepared_receiver.go_adapter_write_monotonic_ns
                        if prepared_receiver is not None else None),
                    "arm_ack_to_go_ms": (
                        prepared_receiver.arm_ack_to_go_ms
                        if prepared_receiver is not None else None),
                    "arm_ack_to_go_maximum_ms": ARM_ACK_TO_GO_MAX_MS,
                    "arm_lease_remaining_ms_at_go": (
                        prepared_receiver.arm_lease_remaining_ms_at_go
                        if prepared_receiver is not None else None),
                },
                "tx_clock_disable_interpretation": (
                    "disable call issued; readback unavailable"
                    if condition != "source-off" else "readback unavailable"
                ),
                "source_rf_stimulus_commanded_by_capture_host": condition == "bounded-active",
                "source_off_control": condition == "source-off",
                "source_arm_commanded_by_capture_host": condition == "arm-only",
                "tx_start_command_sent": condition == "bounded-active",
                "radio_off_interpretation": (
                    "TX 0.1.21 ARM preparation enters WIFI_STA; arm-only is not an RF-off sham"
                    if condition == "arm-only" else None
                ),
                "firmware_restoration": {
                    "result": "NOT-RUN",
                    "instruction": "caller must restore and verify the pre-run TX image after the complete registered session",
                },
            })
            if condition == "source-off":
                prepared_status = receipt.get("receiver_preparation", {}).get(
                    "source_off_status_after_ready")
                final_status = receipt.get("source_post_capture_status")
                source_off_passed = (
                    isinstance(prepared_status, dict)
                    and prepared_status.get("radio_off_verified") is True
                    and isinstance(final_status, dict)
                    and final_status.get("result") == "PASS"
                    and final_status.get("radio_off_verified") is True
                    and final_status.get("firmware", {}).get("radio") == "off")
                receipt["source_off_status"] = {
                    "before_receiver_init": {
                        "result": "PASS",
                        "firmware": initial,
                        "radio_off_verified": initial.get("radio") == "off",
                    },
                    "after_receiver_prepare": prepared_status,
                    "after_capture": final_status,
                    "radio_off_verified": source_off_passed,
                    "scope": "independent same-board firmware INFO queries; ambient RF presence was not characterized",
                }
                receipt["source_state_gate"] = {
                    "result": "PASS" if source_off_passed else "FAIL",
                    "scope": "requires radio-off firmware status before receiver init, after PREPARE, and after capture",
                }
                if not source_off_passed:
                    raise RuntimeError("source-off control failed one of its three independent radio-off checks")
            sidecar.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                               encoding="utf-8", newline="\n")
        except (Exception, KeyboardInterrupt) as exc:
            if peer is None:
                # Constructor failures are unexpected, but the already-open
                # source still gets a fresh identity-bound recovery probe.
                peer = TX021Peer(source_ser)
                try:
                    peer.preflight()
                except Exception:
                    pass
            recovery = peer.abort() if peer is not None else {"radio_off_verified": False}
            attempt = {
                "overall_condition_result": "FAIL",
                "tx021_condition": condition,
                "source_port": source_port,
                "receiver_port": receiver_port,
                "source_alias": source_alias,
                "receiver_alias": receiver_alias,
                "source_usb_identity_sha256": source_usb_identity_sha256,
                "receiver_usb_identity_sha256": receiver_usb_identity_sha256,
                "tx021_device_identity_verified": (
                    peer.device_identity_verified if peer is not None else False),
                "tx021_observed_initial_firmware": (
                    _public_info(peer.last_info) if peer is not None and peer.last_info else None),
                "tx021_commands": list(peer.commands) if peer is not None else [],
                "tx021_arm_ack": peer.arm_ack if peer is not None else None,
                "tx021_start_ack": peer.start_ack if peer is not None else None,
                "tx021_arm_info_crosscheck": (
                    peer.arm_info_crosscheck if peer is not None else None),
                "tx021_live_gate_readback": peer._last_gate if peer is not None else None,
                "tx021_stop_receipt": peer.stop_receipt if peer is not None else None,
                "raw32_prepare_go": ({
                    "protocol": "RAWBURST 0.1.9 PREPARE/readback then one-shot token-bound GO",
                    "prefill": RAW32_018_PREFILLS[prefill],
                    "nonce": nonce,
                    "ready_wire_fields": raw32_adapter.ready_fields,
                    "end_wire_fields": raw32_adapter.end_fields,
                    "go_attempted": raw32_adapter.go_attempted,
                    "go_write_complete": raw32_adapter.go_write_complete,
                    "ready_to_go_host_ms": raw32_adapter.ready_to_go_ms,
                    "arm_ack_received_monotonic_ns": (
                        peer.arm_ack_received_monotonic_ns if peer is not None else None),
                    "go_adapter_write_monotonic_ns": (
                        prepared_receiver.go_adapter_write_monotonic_ns
                        if prepared_receiver is not None else None),
                    "arm_ack_to_go_ms": (
                        prepared_receiver.arm_ack_to_go_ms
                        if prepared_receiver is not None else None),
                    "arm_ack_to_go_maximum_ms": ARM_ACK_TO_GO_MAX_MS,
                    "arm_lease_remaining_ms_at_go": prepared_receiver.arm_lease_remaining_ms_at_go,
                } if raw32_adapter is not None and prepared_receiver is not None else None),
                "tx_clock_disable_interpretation": (
                    "disable call issued; readback unavailable"
                    if peer is not None and peer.arm_verified else "readback unavailable"
                ),
                "error": f"{type(exc).__name__}: {exc}",
                "capture_recovery": getattr(exc, "capture_recovery", None),
                "tx021_recovery": recovery,
                "restoration": {
                    "result": "NOT-RUN",
                    "reason": "row did not complete successfully",
                },
                "recovery_issued_start": False,
                "source_final_radio_off_verified": recovery.get("radio_off_verified") is True,
            }
            if receipt is not None:
                receipt.update(attempt)
                sidecar.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                                   encoding="utf-8", newline="\n")
            else:
                failure_path.write_text(json.dumps(attempt, indent=2, sort_keys=True) + "\n",
                                        encoding="utf-8", newline="\n")
            try:
                setattr(exc, "tx021_recovery", recovery)
                setattr(exc, "tx021_attempt", attempt)
            except Exception:
                pass
            raise

    # Restoration can re-enumerate or reset the source board; invoke it only
    # after ExitStack has closed both sessions and the capture sidecar exists.
    if receipt is None:
        raise TX021CaptureError("capture returned no receipt")
    if restoration_hook is not None:
        try:
            restoration = restoration_hook()
            if not isinstance(restoration, dict):
                raise RuntimeError("restoration hook returned no structured receipt")
            if restoration.get("result") != "PASS" or restoration.get("radio_off_verified") is not True:
                raise RuntimeError("restoration hook did not report PASS and verified radio-off")
            receipt["firmware_restoration"] = restoration
        except Exception as exc:
            receipt["firmware_restoration"] = {
                "result": "FAIL",
                "error": f"{type(exc).__name__}: {exc}",
            }
            sidecar.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                               encoding="utf-8", newline="\n")
            error = TX021CaptureError("TX firmware restoration failed after capture")
            setattr(error, "capture_receipt", receipt)
            raise error from exc
        sidecar.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    return receipt
