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
from pathlib import Path
from typing import Any, Protocol

from .rawburst import RAW_BURST_MAX_SAMPLES
from .rxwire import MAX_RX_PLL_OFFSET_UNITS, RX_PLL_OFFSET_UNIT_HZ
from .serialbench import _connect, validate_candidate
from .txcontrol import (
    _public_info as _public_tx_info,
    _read_line as _read_tx_line,
    _read_tx_info,
    _reported_pll_offset_units,
    _safe_shutdown,
    _shutdown_fields_passed,
)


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


def capture_on_serial(ser: SerialLike, output_path: Path, *, channel: int,
                      sample_count: int, sample_rate_hz: float,
                      source_label: str, timeout_s: float = 10.0,
                      source_start: Any = None, source_finish: Any = None,
                      source_abort: Any = None,
                      source_pll_offset_units: int = 0,
                      receiver_pll_offset_units: int = 0) -> dict[str, Any]:
    """Capture one finite CAP20 burst and save a sanitized, hash-checked receipt."""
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
    if receiver_pll_offset_units and source_start is None:
        raise ValueError("a nonzero receiver PLL offset requires a controlled TX source")
    if not source_label or not source_label.strip():
        raise ValueError("source_label is required; use a controlled owned test source")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    ser.write(b"INFO?\n")
    ser.flush()
    info = _parse_info(_read_line(ser, time.monotonic() + 2.0, b"INFO "))
    if info.get("firmware") != "sdr8266-rawburst":
        raise RuntimeError("selected port is not running the raw-burst specimen")
    if info.get("version") != "0.1.1":
        raise RuntimeError("raw-burst receiver PLL control requires firmware 0.1.1")
    if info.get("chip") != "ESP8266EX" or info.get("radio") != "off":
        raise RuntimeError("raw-burst preflight requires an ESP8266EX with radio off")
    if info.get("flash_bytes") != 4_194_304:
        raise RuntimeError("raw-burst specimen requires the identified 4 MiB ESP8266 board profile")
    if info.get("cpu_mhz") != 80 or info.get("map_safe") is not True:
        raise RuntimeError("raw-burst firmware clock or linked memory-map gate failed")
    if info.get("encoding") != "CAP20-LSB20-S10":
        raise RuntimeError("unexpected sample encoding")
    if (info.get("rx_pll_offset_units") != 0 or
            info.get("rx_pll_offset_readback_available") is not False):
        raise RuntimeError("raw-burst preflight requires a centered RX PLL and honest readback status")

    source_control: dict[str, Any] | None = None
    init_ack = ""
    try:
        ser.write(f"INIT {channel} {receiver_pll_offset_units}\n".encode("ascii"))
        ser.flush()
        init = _read_line(ser, time.monotonic() + 3.0, b"INIT ").decode("ascii")
        init_offset = re.search(r"(?:^|\s)rx_pll_offset_units=(-?\d+)(?:\s|$)", init)
        if (not init.startswith("INIT ok ") or init_offset is None or
                int(init_offset.group(1)) != receiver_pll_offset_units or
                "pll_offset_readback=false" not in init):
            raise RuntimeError(f"receiver initialization failed: {init}")
        init_ack = init

        if source_start is not None:
            source_control = {"start": source_start()}

        cap_request_started = time.perf_counter()
        ser.write(f"CAP20 {sample_count}\n".encode("ascii"))
        ser.flush()
        data_line = _read_result_line(ser, time.monotonic() + timeout_s,
                                      (b"DATA ", b"ERR "))
        if data_line.startswith(b"ERR "):
            raise RuntimeError(data_line.decode("ascii", errors="replace"))
        fields = data_line.decode("ascii").split()
        if len(fields) != 4:
            raise ValueError("malformed DATA header")
        received_count = int(fields[1], 10)
        expected_crc = int(fields[2], 16)
        capture_cycles = int(fields[3], 10)
        if received_count != sample_count:
            raise ValueError("device returned a different sample count")
        payload_size = (sample_count * 20 + 7) // 8
        payload = _read_exact(ser, payload_size, time.monotonic() + timeout_s)
        payload_complete = time.perf_counter()
        if zlib.crc32(payload) & 0xffffffff != expected_crc:
            raise ValueError("CAP20 payload CRC-32 mismatch")
        end_line = _read_line(ser, time.monotonic() + 2.0, b"END ").decode("ascii")
        end_complete = time.perf_counter()
        ending = dict(re.findall(r"([a-z_]+)=([0-9]+)", end_line))
        if (int(ending.get("changed", -1)) != sample_count or
                int(ending.get("outside", -1)) != 0 or
                int(ending.get("guard", -1)) != 0 or
                int(ending.get("radio_off", -1)) != 1):
            raise RuntimeError("capture integrity or post-capture radio-off check failed")
        if source_finish is not None:
            source_control = source_control or {}
            source_control["finish"] = source_finish()
    except Exception:
        try:
            ser.write(b"OFF\n")
            ser.flush()
        except Exception:
            pass
        if source_abort is not None:
            try:
                source_abort()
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

    output_path.write_bytes(payload)
    digest = hashlib.sha256(payload).hexdigest().upper()
    receipt = {
        "mission": "SDR8266-RX-001",
        "claim_class": "PHYSICAL-FINITE-RAWBURST",
        "result": "PASS",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "device": {
            "firmware": info["firmware"],
            "version": info.get("version"),
            "chip": info["chip"],
            "cpu_mhz": info["cpu_mhz"],
            "flash_bytes": info.get("flash_bytes"),
            "capture_map_safe": info["map_safe"],
            "rx_pll_offset_readback_available": False,
        },
        "channel": channel,
        "center_frequency_hz_nominal": 2_412_000_000 + (channel - 1) * 5_000_000,
        "frequency_status": "configured Wi-Fi channel center; not independently calibrated",
        "sample_count": sample_count,
        "sample_rate_hz_user_supplied": float(sample_rate_hz),
        "sample_rate_is_physical_measurement": False,
        "trigger_to_done_cpu_cycles": capture_cycles,
        "encoding": "cap20-lsb-first-signed-10-bit-A-B",
        "complex_convention": "I=A/512, Q=-B/512",
        "normalization": "dimensionless signed 10-bit codes; not calibrated RF amplitude",
        "payload_file": output_path.as_posix(),
        "payload_bytes": len(payload),
        "payload_sha256": digest,
        "transport_timing": {
            "start_event": "host wrote CAP20 request line",
            "payload_complete_ms": (payload_complete - cap_request_started) * 1000.0,
            "end_line_complete_ms": (end_complete - cap_request_started) * 1000.0,
            "request_to_payload_effective_kbps":
                len(payload) * 8.0 / (payload_complete - cap_request_started) / 1000.0,
            "scope": "includes target capture, header, UART delivery and host scheduling; not pure UART baud goodput",
        },
        "source_label": source_label.strip(),
        "source_pll_offset_units_requested": source_pll_offset_units,
        "source_pll_offset_hz_requested": source_pll_offset_units * RX_PLL_OFFSET_UNIT_HZ,
        "receiver_pll_offset_units_requested": receiver_pll_offset_units,
        "receiver_pll_offset_hz_requested_nominal": receiver_pll_offset_units * RX_PLL_OFFSET_UNIT_HZ,
        "receiver_pll_offset_hardware_readback": False,
        "receiver_pll_offset_init_ack": init_ack,
        "receiver_pll_center_restore_issued": bool(
            post.get("rx_pll_center_restore_issued", False)),
        "radio_state_after_capture": "off",
        "continuity_status": "finite snapshot; inter-capture gaps and sample clock unmeasured",
        "scope": "Target capture and transport checks passed; no absolute RF, calibrated sensitivity, bandwidth, or compliance claim.",
    }
    if source_control is not None:
        receipt["source_control"] = source_control
    receipt_path = output_path.with_suffix(output_path.suffix + ".capture.json")
    receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                            encoding="utf-8", newline="\n")
    receipt["receipt_file"] = receipt_path.as_posix()
    return receipt


def capture_port(port: str, output_path: Path, *, channel: int,
                 sample_count: int, sample_rate_hz: float,
                 source_label: str, baud: int = 115200,
                 timeout_s: float = 10.0,
                 source_port: str | None = None,
                 source_pll_offset_units: int = 0,
                 receiver_pll_offset_units: int = 0) -> dict[str, Any]:
    """Open explicit CH340 ports and acquire one snapshot, optionally with a fixed peer burst."""
    if source_port and source_port.casefold() == port.casefold():
        raise ValueError("receiver and source must use two different ESP8266 ports")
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
    if receiver_pll_offset_units and not source_port:
        raise ValueError("a nonzero receiver PLL offset requires --source-port")
    validate_candidate(port)
    if source_port:
        validate_candidate(source_port)
    with ExitStack() as stack:
        ser = stack.enter_context(_connect(port, baud, timeout=0.25))
        if source_port is None:
            return capture_on_serial(ser, output_path, channel=channel,
                                     sample_count=sample_count,
                                     sample_rate_hz=sample_rate_hz,
                                     source_label=source_label,
                                     timeout_s=timeout_s,
                                     source_pll_offset_units=source_pll_offset_units,
                                     receiver_pll_offset_units=receiver_pll_offset_units)
        tx_ser = stack.enter_context(_connect(source_port, 115200, timeout=0.25))
        peer = FixedToneburstPeer(tx_ser, source_pll_offset_units)
        peer.preflight()
        return capture_on_serial(
            ser, output_path, channel=channel, sample_count=sample_count,
            sample_rate_hz=sample_rate_hz, source_label=source_label,
            timeout_s=timeout_s, source_start=peer.start,
            source_finish=peer.finish, source_abort=peer.abort,
            source_pll_offset_units=source_pll_offset_units,
            receiver_pll_offset_units=receiver_pll_offset_units)


class FixedToneburstPeer:
    """Single fixed channel-1 toneburst from the project's bounded TX specimen."""

    def __init__(self, ser: Any, pll_offset_units: int = 0) -> None:
        self.ser = ser
        self.pll_offset_units = pll_offset_units
        self.initial_info: dict[str, Any] | None = None

    def preflight(self) -> dict[str, Any]:
        info = _read_tx_info(self.ser)
        if (info.get("firmware") != "sdr8266-tx-fixed-2412" or
                info.get("version") != "0.1.16" or
                info.get("chip") != "ESP8266EX" or
                info.get("cpu_mhz") != 80 or
                info.get("flash_bytes") != 4_194_304 or
                not _safe_shutdown(info)):
            raise RuntimeError("source port must be the 80 MHz / 4 MiB ESP8266 TX 0.1.16 specimen with radio off")
        if self.pll_offset_units and (
                info.get("tx_pll_offset_supported") is not True or
                abs(self.pll_offset_units) > int(info.get("tx_pll_offset_max_units", 0))):
            raise RuntimeError("source TX does not advertise the requested bounded PLL offset")
        self.initial_info = info
        return _public_tx_info(info)

    def start(self) -> dict[str, Any]:
        if self.initial_info is None:
            raise RuntimeError("toneburst source was not preflighted")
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
        self.ser.write(b"TX START\n")
        started = _read_tx_line(self.ser, 2.0, "TX_STARTING ")
        required = ("pattern=4x10ms-on/10ms-off", "channel=1", "center_mhz=2412",
                    "tone_k=0", "ask=63", "apwr_code=32", "measured_rf_power=false")
        if any(field not in started for field in required):
            raise RuntimeError(f"fixed toneburst start profile mismatch: {started!r}")
        if (_reported_pll_offset_units(started) != (self.pll_offset_units or None) or
                "analog_scale_return_code=" not in started or
                not started.endswith("measured_rf_power=false")):
            raise RuntimeError(f"fixed toneburst source offset was not acknowledged: {started!r}")
        # Let the TX firmware reach its first 10 ms gate before the receiver
        # command arrives; the schedule's timing is fixed and remains bounded.
        time.sleep(0.002)
        return {"arm_ack": armed, "start_ack": started,
                "requested_profile": "four 10 ms on / 10 ms off pulses at channel 1 / 2412 MHz",
                "settle_delay_after_start_ack_ms": 2,
                "source_pll_offset_units_requested": self.pll_offset_units,
                "source_pll_offset_hz_requested": self.pll_offset_units * RX_PLL_OFFSET_UNIT_HZ,
                "initial_firmware": _public_tx_info(self.initial_info)}

    def finish(self) -> dict[str, Any]:
        stopped = _read_tx_line(self.ser, 2.0, "TX_STOPPED ")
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
        if (not _shutdown_fields_passed(stopped) or not _safe_shutdown(final_info)
                or not offset_restored):
            raise RuntimeError("bounded toneburst source did not verify its radio-off shutdown")
        return {"stop_ack": stopped, "final_firmware": _public_tx_info(final_info),
                "shutdown_checks_passed": True,
                "pll_offset_center_restore_verified": offset_restored}

    def abort(self) -> dict[str, Any]:
        self.ser.reset_input_buffer()
        self.ser.write(b"TX ESTOP\n")
        try:
            stopped = _read_tx_line(self.ser, 2.0, "TX_STOPPED ")
        except TimeoutError:
            stopped = "no stop line"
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
        return {"abort_stop_ack": stopped,
                "radio_off_verified": _safe_shutdown(final_info) and offset_restored,
                "pll_offset_center_restore_verified": offset_restored,
                "final_firmware": _public_tx_info(final_info)}
