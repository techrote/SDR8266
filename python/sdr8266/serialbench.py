"""Explicit-port serial identity and deterministic transport qualification."""

from __future__ import annotations

import hashlib
import json
import re
import time
import uuid
from pathlib import Path
from typing import Any

import serial
from serial.tools import list_ports

from .artifacts import append_suffix
from .protocol import FrameParser, KIND_TRANSPORT, encode_frame

CH340_VID = 0x1A86
CH340_PID = 0x7523
DEFAULT_BAUD = 115200


class TransportSetupError(RuntimeError):
    """Identity or framing setup failed before a benchmark result was available."""


def candidates() -> list[dict[str, Any]]:
    """List only the known CH340 bridge class; ESP8266 identity is then checked by firmware."""
    found = []
    for item in list_ports.comports():
        if item.vid == CH340_VID and item.pid == CH340_PID:
            found.append({"port": item.device, "description": item.description,
                          "hardware_id": item.hwid})
    return found


def hardware_id_fingerprint(hardware_id: str | None) -> str:
    """Return a stable, privacy-preserving fingerprint for a bridge hardware ID."""
    if not isinstance(hardware_id, str) or not hardware_id.strip():
        raise RuntimeError("CH340 candidate has no hardware ID; physical alias cannot be frozen")
    normalized = " ".join(hardware_id.split()).casefold()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest().upper()


def candidate_fingerprint(port: str) -> str:
    """Fingerprint the currently enumerated CH340 candidate at an explicit port."""
    matches = [item for item in candidates()
               if item["port"].casefold() == port.casefold()]
    if len(matches) != 1:
        raise RuntimeError(f"{port} is not one unique enumerated CH340 candidate")
    return hardware_id_fingerprint(matches[0].get("hardware_id"))


def validate_candidate_fingerprint(port: str, expected_sha256: str) -> None:
    """Require an explicit port to retain its preregistered physical bridge identity."""
    actual = candidate_fingerprint(port)
    if actual != expected_sha256:
        raise RuntimeError(
            f"{port} CH340 hardware identity changed since preflight; stop and reidentify all boards"
        )


def validate_candidate(port: str) -> None:
    if not any(item["port"].casefold() == port.casefold() for item in candidates()):
        raise RuntimeError(f"{port} is not an enumerated CH340 candidate; reidentify the board")


def _connect(port: str, baud: int, timeout: float = 1.0,
             write_timeout: float | None = None) -> serial.Serial:
    validate_candidate(port)
    stop_bits = serial.STOPBITS_TWO if baud >= 921600 else serial.STOPBITS_ONE
    # Open only after the USB-UART control lines are inactive. On ESP8266
    # boards, opening with pySerial's default DTR/RTS levels can reset or
    # change the boot strap state before the caller sends any command.
    ser = serial.Serial(port=None, baudrate=baud, timeout=timeout,
                        write_timeout=(timeout if write_timeout is None else write_timeout),
                        stopbits=stop_bits,
                        rtscts=False, dsrdtr=False)
    ser.dtr = False
    ser.rts = False
    ser.port = port
    try:
        ser.open()
    except BaseException:
        try:
            ser.close()
        except Exception:
            pass
        raise
    return ser


def _read_info(ser: serial.Serial, timeout_s: float = 2.0,
               raw_response: list[bytes] | None = None) -> dict[str, Any]:
    ser.reset_input_buffer()
    # Opening a CH340 can reset an ESP8266. Retry after the startup banner rather
    # than assuming the first command arrives after the sketch has entered loop().
    for _attempt in range(3):
        ser.write(b"INFO\n")
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            line = ser.readline()
            if not line:
                continue
            try:
                parsed = json.loads(line.decode("utf-8", errors="strict"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue
            if parsed.get("type") in {"info", "hello"} and parsed.get("firmware") == "sdr8266-foundation":
                if parsed.get("chip") != "ESP8266EX" or parsed.get("radio") != "off":
                    raise RuntimeError("device did not report the expected ESP8266/radio-off state")
                if raw_response is not None:
                    raw_response.append(line.rstrip(b"\r\n"))
                return parsed
        time.sleep(0.1)
    raise TimeoutError("no SDR8266 foundation INFO response; no benchmark was started")


def identify(port: str, baud: int = DEFAULT_BAUD) -> dict[str, Any]:
    info, _exchange = identify_exchange(port, baud)
    return info


def _redacted_info_line(raw_response: bytes) -> str:
    """Return the original JSON line with stable unique identifiers removed."""
    redacted = re.sub(rb'("(?:chip_id|flash_chip_id)"\s*:\s*)"[^"]*"',
                      rb'\1"<redacted>"', raw_response.rstrip(b"\r\n"))
    return redacted.decode("utf-8", errors="replace")


def identify_exchange(port: str, baud: int = DEFAULT_BAUD) -> tuple[dict[str, Any], dict[str, Any]]:
    """Verify the foundation firmware and retain a redacted INFO exchange receipt."""
    raw_response: list[bytes] = []
    with _connect(port, baud) as ser:
        info = _read_info(ser, raw_response=raw_response)
    response = _redacted_info_line(raw_response[-1]) if raw_response else ""
    exchange = {
        "exchange_id": uuid.uuid4().hex,
        "request_hex": b"INFO\n".hex(),
        "request_text": "INFO\n",
        "response_utf8_redacted": response,
        "redacted_fields": ["chip_id", "flash_chip_id"],
        "serial_port_closed_after_exchange": True,
    }
    return info, exchange


def _expected_payload(seed: int, byte_count: int) -> bytes:
    state = (seed ^ 0x9E3779B9) & 0xFFFFFFFF
    result = bytearray(byte_count)
    for i in range(byte_count):
        state = (state * 1664525 + 1013904223) & 0xFFFFFFFF
        result[i] = state >> 24
    return bytes(result)


def _change_baud(ser: serial.Serial, requested: int) -> dict[str, Any]:
    """Change both UART ends without reopening the port (which may reset the MCU)."""
    ser.reset_input_buffer()
    ser.write(f"SETBAUD {requested}\n".encode("ascii"))
    deadline = time.monotonic() + 2.0
    answer = b""
    while time.monotonic() < deadline:
        answer = ser.readline()
        if answer.startswith(b"BAUD_CHANGE ") or answer.startswith(b"ERR "):
            break
    expected = f"BAUD_CHANGE {requested}"
    if answer.decode("ascii", errors="replace").strip() != expected:
        raise RuntimeError(f"unexpected baud response: {answer!r}")
    time.sleep(0.05)
    ser.baudrate = requested
    ser.stopbits = serial.STOPBITS_TWO if requested >= 921600 else serial.STOPBITS_ONE
    time.sleep(0.05)
    # Keep the host at the requested setting if identity fails; the caller's
    # finally path can still send SETBAUD at that rate and restore the target.
    return _read_info(ser)


def benchmark(port: str, device_alias: str, byte_count: int = 262144, seed: int = 8266,
              baud: int = DEFAULT_BAUD, output_prefix: str | Path | None = None,
              timeout_s: float = 30.0) -> dict[str, Any]:
    """Run a bounded framed test, validate payload independently, and write receipt."""
    if not 1 <= byte_count <= 16 * 1024 * 1024:
        raise ValueError("byte_count must be in 1..16777216")
    allowed = {115200, 230400, 460800, 921600, 1500000, 2000000}
    if baud not in allowed:
        raise ValueError("unsupported test baud")
    validate_candidate(port)
    parser = FrameParser()
    frames = []
    wire = bytearray()
    payload = bytearray()
    elapsed_start = None
    info: dict[str, Any] = {}
    post_info: dict[str, Any] = {}
    baud_restored = (baud == DEFAULT_BAUD)
    with _connect(port, DEFAULT_BAUD, timeout=0.25) as ser:
        try:
            info = _read_info(ser)
        except Exception as exc:
            raise TransportSetupError("default-rate diagnostic identity handshake failed") from exc
        try:
            if baud != DEFAULT_BAUD:
                baud_restored = False
                try:
                    info = _change_baud(ser, baud)
                except Exception as exc:
                    raise TransportSetupError("baud transition identity check failed before BENCH start") from exc
            ser.reset_input_buffer()
            ser.write(f"BENCH {byte_count} {seed}\n".encode("ascii"))
            begin_deadline = time.monotonic() + 3.0
            line = b""
            while time.monotonic() < begin_deadline:
                line = ser.readline()
                if line.startswith(b"BENCH_BEGIN "):
                    break
                if line.startswith(b"ERR "):
                    raise RuntimeError(line.decode("ascii", errors="replace").strip())
            match = re.fullmatch(rb"BENCH_BEGIN frames=(\d+) payload=(\d+)\r?\n", line)
            if match is None or int(match.group(2)) != byte_count:
                raise TransportSetupError("target did not return a valid BENCH_BEGIN; payload result is unavailable")
            expected_frames = int(match.group(1))
            elapsed_start = time.perf_counter()
            deadline = time.monotonic() + timeout_s
            while len(payload) < byte_count and time.monotonic() < deadline:
                chunk = ser.read(max(1, min(4096, ser.in_waiting or 1)))
                if not chunk:
                    continue
                wire.extend(chunk)
                parsed = parser.feed(chunk)
                for frame in parsed:
                    if frame.kind != KIND_TRANSPORT:
                        raise RuntimeError(f"unexpected frame type {frame.kind}")
                    frames.append(frame)
                    payload.extend(frame.payload)
                    if len(payload) > byte_count:
                        raise RuntimeError("target sent more transport data than requested")
            elapsed = time.perf_counter() - elapsed_start
            try:
                post_info = _read_info(ser)
            except Exception:
                post_info = {}
        finally:
            if baud != DEFAULT_BAUD:
                try:
                    _change_baud(ser, DEFAULT_BAUD)
                    baud_restored = True
                except Exception:
                    baud_restored = False
    expected = _expected_payload(seed, len(payload))
    byte_errors = sum(a != b for a, b in zip(payload, expected))
    missing_frames = max(0, expected_frames - parser.stats.frames_ok) if "expected_frames" in locals() else 0
    complete = len(payload) == byte_count and parser.stats.frames_ok == (expected_frames if "expected_frames" in locals() else -1)
    expected_wire_bytes = (byte_count + expected_frames * (16 + 4)) if "expected_frames" in locals() else len(wire)
    trailing = bytes(wire[expected_wire_bytes:]) if len(wire) > expected_wire_bytes else b""
    marker = b"BENCH_DONE\r\n"
    marker_tail = marker[:len(trailing)] if marker.startswith(trailing) else b""
    adjusted_resync = max(0, parser.stats.resync_bytes - max(0, len(marker_tail) - 3))
    public_info = {key: value for key, value in info.items()
                   if key not in {"chip_id", "flash_chip_id"}}
    public_post_info = {key: value for key, value in post_info.items()
                        if key not in {"chip_id", "flash_chip_id"}}
    receipt: dict[str, Any] = {
        "mission": "SDR8266-FOUND-001",
        "claim_class": "PHYSICAL",
        "device_alias": device_alias,
        "bridge": "CH340 USB-to-UART",
        "firmware": public_info,
        "firmware_after": public_post_info or None,
        "baud": baud,
        "data_bits": 8,
        "stop_bits": 2 if baud >= 921600 else 1,
        "requested_payload_bytes": byte_count,
        "received_payload_bytes": len(payload),
        "payload_byte_errors": byte_errors,
        "elapsed_s": elapsed if "elapsed" in locals() else None,
        "payload_goodput_bps": (len(payload) * 8.0 / elapsed) if "elapsed" in locals() and elapsed > 0 else None,
        "wire_goodput_bps": (expected_wire_bytes * 8.0 / elapsed) if "elapsed" in locals() and elapsed > 0 else None,
        "frames_expected": expected_frames if "expected_frames" in locals() else None,
        "frames_valid": parser.stats.frames_ok,
        "frames_missing_or_corrupt": missing_frames,
        "crc_errors": parser.stats.crc_errors,
        "sequence_gaps": parser.stats.sequence_gaps,
        "duplicate_or_reordered": parser.stats.duplicate_or_reordered,
        "resync_bytes": adjusted_resync,
        "trailing_control_bytes": len(trailing),
        "baud_restored_to_default": baud_restored,
        "payload_sha256": hashlib.sha256(payload).hexdigest(),
        "wire_sha256": hashlib.sha256(wire).hexdigest(),
        "result": "PASS" if complete and byte_errors == 0 and parser.stats.crc_errors == 0 and baud_restored else "FAIL",
        "notes": "Diagnostic pseudo-random transport only; no RF samples or calibrated I/Q.",
    }
    if output_prefix is not None:
        prefix = Path(output_prefix)
        prefix.parent.mkdir(parents=True, exist_ok=True)
        wire_path = append_suffix(prefix, ".s26wire")
        payload_path = append_suffix(prefix, ".payload.bin")
        receipt_path = append_suffix(prefix, ".json")
        wire_path.write_bytes(bytes(wire))
        payload_path.write_bytes(bytes(payload))
        receipt["wire_file"] = wire_path.name
        receipt["payload_file"] = payload_path.name
        receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        receipt["receipt_file"] = receipt_path.name
    return receipt
