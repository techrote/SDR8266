#!/usr/bin/env python3
"""Run the explicit RAW32 serializer canary against an attached target."""

from __future__ import annotations

import argparse
import json
import re
import struct
import sys
import time
import zlib
from typing import Any, Protocol


LOW20 = 0x54321
UPPER12 = (0x000, 0x003, 0x5AA, 0xA55, 0xFFF)
EXPECTED_WORDS = tuple((upper << 20) | LOW20 for upper in UPPER12)

_RAW32_HEADER = re.compile(
    rb"RAW32DATA ([0-9]+) ([0-9A-Fa-f]{8}) ([0-9]+) ([0-9]+)\r?\n"
)
_CANARY_END = re.compile(
    rb"CANARYEND count=([0-9]+) crc32=([0-9A-Fa-f]{8}) radio_off=([01])\r?\n"
)
_STARTUP_READY = re.compile(
    rb"READY sdr8266-rawburst 0\.1\.9-canary\.1 radio_off=1 map_safe=1 "
    rb"cpu=80 flash=4194304\r?\n"
)
STARTUP_READY_WINDOW_S = 3.0


class SerialLike(Protocol):
    timeout: float | None

    def write(self, data: bytes) -> int: ...

    def readline(self) -> bytes: ...

    def read(self, size: int = 1) -> bytes: ...


class CanaryError(RuntimeError):
    """Target or transport did not satisfy the frozen canary contract."""


def _read_line_until(session: SerialLike, deadline: float) -> bytes:
    while time.monotonic() < deadline:
        line = session.readline()
        if line:
            return line
    raise CanaryError("timed out waiting for a target response")


def _read_exact(session: SerialLike, size: int, deadline: float) -> bytes:
    result = bytearray()
    while len(result) < size and time.monotonic() < deadline:
        chunk = session.read(size - len(result))
        if chunk:
            result.extend(chunk)
    if len(result) != size:
        raise CanaryError(f"timed out during RAW32 payload ({len(result)}/{size} bytes)")
    return bytes(result)


def _wait_for_startup_ready(session: SerialLike, timeout_s: float) -> bool:
    """Drain an open-triggered ESP8266 boot before the first command is sent.

    Some USB-UART bridges pulse reset when pyserial opens the port. If this
    happens, the first command can otherwise land while setup() is still
    running and disappear before loop() starts. A running target that did not
    reboot has no retained READY line, so the bounded window falls back to the
    ordinary INFO? identity gate.
    """
    deadline = time.monotonic() + min(STARTUP_READY_WINDOW_S, timeout_s)
    while time.monotonic() < deadline:
        line = session.readline()
        ready_start = line.find(b"READY ")
        if ready_start >= 0:
            ready_line = line[ready_start:]
            line_end = ready_line.find(b"\n")
            if line_end >= 0:
                ready_line = ready_line[:line_end + 1]
            if not _STARTUP_READY.fullmatch(ready_line):
                raise CanaryError(
                    f"target startup banner is not the centered/off canary profile: "
                    f"{ready_line!r}"
                )
            return True
        if not line:
            time.sleep(min(0.01, max(0.0, deadline - time.monotonic())))
    return False


def _target_identity(session: SerialLike, timeout_s: float) -> tuple[dict[str, Any], bool]:
    startup_ready_observed = _wait_for_startup_ready(session, timeout_s)
    session.write(b"INFO?\n")
    flush = getattr(session, "flush", None)
    if callable(flush):
        flush()
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        line = _read_line_until(session, deadline)
        if line.startswith(b"ERR "):
            raise CanaryError(f"target rejected INFO?: {line.decode(errors='replace').strip()}")
        if not line.startswith(b"INFO "):
            continue  # Startup READY and any prior complete status line.
        try:
            identity = json.loads(line[5:].decode("ascii"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise CanaryError("target INFO response is not valid JSON") from exc
        if not isinstance(identity, dict):
            raise CanaryError("target INFO response is not a JSON object")
        if identity.get("firmware") != "sdr8266-rawburst":
            raise CanaryError("unexpected target firmware identity")
        if (identity.get("version") != "0.1.9-canary.1" or
                identity.get("cpu_mhz") != 80 or
                identity.get("serial_baud") != 115200 or
                identity.get("radio") != "off" or
                identity.get("channel") != 0 or
                identity.get("rx_pll_offset_units") != 0):
            raise CanaryError("target identity is not the centered/off RAW32 canary profile")
        if identity.get("raw32_capable") is not True or identity.get(
            "raw32_encoding"
        ) != "raw32-le-u32":
            raise CanaryError("target does not advertise RAW32 little-endian word transport")
        if identity.get("map_safe") is not True:
            raise CanaryError("target reports an unsafe capture memory map")
        return identity, startup_ready_observed
    raise CanaryError("timed out waiting for target INFO response")


def run_canary(session: SerialLike, timeout_s: float = 8.0) -> dict[str, Any]:
    """Query identity, send one explicit CANARY, and validate its framed stream."""
    if timeout_s <= 0:
        raise ValueError("timeout_s must be positive")
    identity, startup_ready_observed = _target_identity(session, timeout_s)

    # Firmware handles CANARY by reasserting and verifying radio-off before
    # writing the pattern or emitting RAW32DATA. No capture/TX command is sent.
    session.write(b"CANARY\n")
    flush = getattr(session, "flush", None)
    if callable(flush):
        flush()
    deadline = time.monotonic() + timeout_s
    header = _read_line_until(session, deadline)
    if header.startswith(b"ERR "):
        raise CanaryError(f"target rejected CANARY: {header.decode(errors='replace').strip()}")
    match = _RAW32_HEADER.fullmatch(header)
    if not match:
        raise CanaryError(f"unexpected RAW32 header: {header!r}")
    count = int(match.group(1))
    header_crc = int(match.group(2), 16)
    if count != len(EXPECTED_WORDS):
        raise CanaryError(f"canary count is {count}, expected {len(EXPECTED_WORDS)}")

    payload = _read_exact(session, count * 4, deadline)
    trailer = _read_line_until(session, deadline)
    end_match = _CANARY_END.fullmatch(trailer)
    if not end_match:
        raise CanaryError(f"unexpected canary trailer: {trailer!r}")
    end_count = int(end_match.group(1))
    end_crc = int(end_match.group(2), 16)
    radio_off = end_match.group(3) == b"1"

    expected_payload = struct.pack("<5I", *EXPECTED_WORDS)
    observed_crc = zlib.crc32(payload) & 0xFFFFFFFF
    if payload != expected_payload:
        raise CanaryError(
            "RAW32 payload differs from the frozen five-word upper-field pattern"
        )
    if header_crc != observed_crc or end_crc != observed_crc:
        raise CanaryError(
            f"CRC mismatch: header={header_crc:08X}, trailer={end_crc:08X}, "
            f"observed={observed_crc:08X}"
        )
    if end_count != count:
        raise CanaryError("header/trailer count mismatch")
    if not radio_off:
        raise CanaryError("target did not confirm radio-off after the canary")

    return {
        "result": "PASS",
        "transport_qualified": True,
        "physical_sample_field_semantics": "not qualified",
        "firmware_version": identity.get("version"),
        "startup_ready_observed": startup_ready_observed,
        "startup_sync": ("READY observed" if startup_ready_observed else
                         "READY not observed; centered/off INFO verified"),
        "count": count,
        "crc32": f"{observed_crc:08X}",
        "words": [f"0x{word:08X}" for word in EXPECTED_WORDS],
        "payload_hex": payload.hex().upper(),
        "radio_off": radio_off,
    }


def _open_serial_no_reset(serial_module: Any, port: str, baud: int,
                          timeout: float) -> Any:
    """Open the ESP8266 UART with DTR/RTS inactive from the first edge."""
    serial_port = serial_module.Serial(
        port=None, baudrate=baud, timeout=timeout,
        rtscts=False, dsrdtr=False,
    )
    # pySerial otherwise starts with both modem-control lines asserted. On the
    # ESP8266 USB-UART wiring those transitions can reset the target at open.
    serial_port.dtr = False
    serial_port.rts = False
    serial_port.port = port
    try:
        serial_port.open()
    except BaseException:
        try:
            serial_port.close()
        except Exception:
            pass
        raise
    return serial_port


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True, help="explicit serial port, e.g. COM12")
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--timeout", type=float, default=8.0)
    args = parser.parse_args(argv)
    if args.baud != 115200:
        parser.error("this specimen is pinned to 115200 baud")
    if args.timeout <= 0:
        parser.error("--timeout must be positive")

    try:
        import serial  # Imported only for the explicit live-port command.
    except ImportError:
        print("pyserial is required for --port mode", file=sys.stderr)
        return 2

    try:
        with _open_serial_no_reset(
                serial, args.port, args.baud, timeout=min(args.timeout, 1.0)) as port:
            result = run_canary(port, timeout_s=args.timeout)
    except (OSError, CanaryError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
