"""Host protocol for the isolated rawburst 0.1.8 two-pattern RAW32 profile."""

from __future__ import annotations

import json
import re
import struct
import zlib
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import Any, Iterator

from . import rawburst_capture as rawburst
from .serialbench import validate_candidate_fingerprint

RAWBURST_018_VERSION = "0.1.8"
RAW32_018_ENCODING = "raw32-le-u32"
RAW32_018_PREFILLS = {0x5AA: "5AA", 0xA55: "A55"}
RAW32_018_TRAILER_FIELDS = frozenset({
    "seq", "changed", "outside", "guard", "radio_off", "prefill",
    "prefill_words", "prefill_mismatches", "prefill_crc32",
})
def _canonical_prefill(value: int) -> str:
    if isinstance(value, bool) or not isinstance(value, int) or value not in RAW32_018_PREFILLS:
        raise ValueError("rawburst 0.1.8 prefill must be exactly 0x5AA or 0xA55")
    return RAW32_018_PREFILLS[value]


def _validate_018_info(info: dict[str, Any], selected_baud: int = 115200,
                       *, require_off: bool = True,
                       common_validator: Any = None) -> None:
    """Require the exact 0.1.8 build and its selector/readback capability."""
    if info.get("version") != RAWBURST_018_VERSION:
        raise RuntimeError("rawburst 0.1.8 operation requires exact firmware version 0.1.8")
    if (info.get("raw32_prefill_patterns") != "5AA,A55" or
            info.get("raw32_prefill_echo") is not True or
            info.get("raw32_prefill_readback") is not True):
        raise RuntimeError("rawburst 0.1.8 selector, trailer echo, or prefill-readback capability is missing")
    if info.get("radio") != "off" and not (
            not require_off and info.get("radio") == "rx-idle"):
        raise RuntimeError("rawburst 0.1.8 requires receiver radio-off before operation")

    # The unchanged common gate covers chip, flash, CPU, map, center, baud,
    # and RAW32 encoding. Its 0.1.7 compatibility copy exists only for
    # validation; the live INFO and resulting receipts remain version 0.1.8.
    compatibility_profile = dict(info)
    compatibility_profile["version"] = "0.1.7"
    if not require_off:
        compatibility_profile["radio"] = "off"
    validator = common_validator or rawburst._validate_rawburst_info
    validator(compatibility_profile, selected_baud)
    if info.get("cpu_mhz") != 80 or info.get("serial_baud") != 115200 or info.get("max_samples") != 2048:
        raise RuntimeError("rawburst 0.1.8 requires its pinned 80 MHz / 115200 / 2048-word profile")


@contextmanager
def _allow_018_profile() -> Iterator[None]:
    """Temporarily adapt the frozen 0.1.7 parser for this serial, single-threaded 0.1.8 runner."""
    with rawburst._PROFILE_COMPAT_LOCK:
        original_validator = rawburst._validate_rawburst_info
        original_timed_versions = rawburst.RAWBURST_VERSION_TIMED_HEADER

        def validate(info: dict[str, Any], selected_baud: int = 115200) -> None:
            _validate_018_info(info, selected_baud,
                               common_validator=original_validator)

        rawburst._validate_rawburst_info = validate
        rawburst.RAWBURST_VERSION_TIMED_HEADER = (
            set(original_timed_versions) | {RAWBURST_018_VERSION})
        try:
            yield
        finally:
            rawburst._validate_rawburst_info = original_validator
            rawburst.RAWBURST_VERSION_TIMED_HEADER = original_timed_versions


@rawburst._serialize_profile_access
def identify_rawburst018_port(port: str, *, baud: int = 115200,
                              expected_usb_identity_sha256: str) -> dict[str, Any]:
    """Read-only identity/status probe bound to a preregistered CH340 fingerprint."""
    rawburst._validate_serial_baud(baud)
    validate_candidate_fingerprint(port, expected_usb_identity_sha256)
    with rawburst._connect(port, baud, timeout=0.25) as ser:
        info = rawburst._request_rawburst_info(ser)
    _validate_018_info(info, selected_baud=baud)
    return info


@rawburst._serialize_profile_access
def emergency_rawburst018_off(port: str, *, baud: int = 115200,
                              expected_usb_identity_sha256: str) -> dict[str, Any]:
    """Issue OFF to an identified 0.1.8 receiver and verify its centered/off state."""
    rawburst._validate_serial_baud(baud)
    validate_candidate_fingerprint(port, expected_usb_identity_sha256)
    with rawburst._connect(port, baud, timeout=0.5) as ser:
        before = rawburst._request_rawburst_info(ser)
        _validate_018_info(before, selected_baud=baud, require_off=False)
        ser.write(b"OFF\n")
        ser.flush()
        acknowledgement = rawburst._read_line(
            ser, rawburst.time.monotonic() + 2.0, b"OFF ").decode("ascii")
        if acknowledgement != "OFF ok":
            raise RuntimeError(f"rawburst 0.1.8 receiver OFF failed: {acknowledgement!r}")
        ser.write(b"INFO?\n")
        ser.flush()
        after = rawburst._parse_info(
            rawburst._read_line(ser, rawburst.time.monotonic() + 2.0, b"INFO "))
    _validate_018_info(after, selected_baud=baud)
    if after.get("rx_pll_offset_units") != 0:
        raise RuntimeError("rawburst 0.1.8 receiver OFF did not confirm centered state")
    return {"off_ack": acknowledgement, "firmware": after,
            "radio_off_verified": True, "centered": True}


def _expected_prefill_crc32(prefill: str, sample_count: int, sequence: int) -> int:
    if prefill not in RAW32_018_PREFILLS.values():
        raise ValueError("unknown rawburst 0.1.8 prefill token")
    if not 2 <= sample_count <= 2048 or sequence <= 0:
        raise ValueError("prefill CRC requires a valid sample count and positive sequence")
    upper = int(prefill, 16)
    marker = (upper << 20) | (0x00050000 ^ ((sequence & 0xFFF) << 4))
    crc = 0
    for index in range(2048):
        crc = zlib.crc32(struct.pack("<I", marker ^ index), crc)
    return crc & 0xFFFFFFFF


class _Rawburst018SerialAdapter:
    """Add the explicit selector and verify the pre-arm readback trailer."""

    def __init__(self, serial: Any, requested_prefill: str) -> None:
        if requested_prefill not in RAW32_018_PREFILLS.values():
            raise ValueError("unknown rawburst 0.1.8 prefill token")
        self._serial = serial
        self.requested_prefill = requested_prefill
        self.command_seen = False
        self.sample_count: int | None = None
        self.echo_seen: str | None = None
        self.end_fields: dict[str, str] | None = None

    def write(self, data: bytes) -> int:
        if data.startswith(b"RAW32 "):
            fields = data.strip().split()
            if len(fields) != 2 or self.command_seen:
                raise ValueError("0.1.8 adapter expected one legacy-shaped RAW32 count request")
            try:
                count_text = fields[1].decode("ascii")
            except UnicodeDecodeError as exc:
                raise ValueError("RAW32 sample count must be ASCII decimal") from exc
            if not count_text.isdecimal():
                raise ValueError("RAW32 sample count must be decimal")
            self.sample_count = int(count_text, 10)
            if not 2 <= self.sample_count <= 2048:
                raise ValueError("RAW32 sample count must be 2..2048")
            data = f"RAW32 {count_text} {self.requested_prefill}\n".encode("ascii")
            self.command_seen = True
        return self._serial.write(data)

    def readline(self) -> bytes:
        line = self._serial.readline()
        if line.startswith(b"RAW32END "):
            if not self.command_seen or self.sample_count is None:
                raise ValueError("received RAW32END before the requested capture")
            if self.end_fields is not None:
                raise ValueError("received a duplicate RAW32END trailer")
            try:
                tokens = line.decode("ascii", errors="strict").strip().split()
            except UnicodeDecodeError as exc:
                raise ValueError("RAW32END trailer is not ASCII") from exc
            if not tokens or tokens[0] != "RAW32END":
                raise ValueError("malformed RAW32END trailer")
            fields: dict[str, str] = {}
            for token in tokens[1:]:
                if token.count("=") != 1:
                    raise ValueError("malformed RAW32END field")
                name, value = token.split("=", 1)
                if name in fields:
                    raise ValueError("duplicate RAW32END field")
                fields[name] = value
            if set(fields) != RAW32_018_TRAILER_FIELDS:
                raise ValueError("RAW32END fields differ from the frozen 0.1.8 schema")
            if not re.fullmatch(r"[0-9A-F]{3}", fields["prefill"]):
                raise ValueError("RAW32END must echo one uppercase three-digit prefill token")
            if fields["prefill"] != self.requested_prefill:
                raise ValueError("RAW32END prefill echo differs from the requested selector")
            for name in ("seq", "changed", "outside", "guard", "radio_off",
                         "prefill_words", "prefill_mismatches"):
                if not fields[name].isdecimal():
                    raise ValueError(f"RAW32END {name} must be decimal")
            if not re.fullmatch(r"[0-9A-F]{8}", fields["prefill_crc32"]):
                raise ValueError("RAW32END prefill CRC must be eight uppercase hexadecimal digits")
            sequence = int(fields["seq"], 10)
            if (sequence <= 0 or int(fields["changed"]) != self.sample_count or
                    int(fields["outside"]) != 0 or int(fields["guard"]) != 0 or
                    int(fields["radio_off"]) != 1 or
                    int(fields["prefill_words"]) != 2048 or
                    int(fields["prefill_mismatches"]) != 0):
                raise RuntimeError("RAW32END capture or full-prefill readback gate failed")
            expected_crc = _expected_prefill_crc32(
                self.requested_prefill, self.sample_count, sequence)
            if int(fields["prefill_crc32"], 16) != expected_crc:
                raise RuntimeError("RAW32END pre-arm prefill CRC differs from the host model")
            self.echo_seen = fields["prefill"]
            self.end_fields = fields
        return line

    def __getattr__(self, name: str) -> Any:
        return getattr(self._serial, name)


def _write_receipt(path: Path, receipt: dict[str, Any]) -> None:
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                         encoding="utf-8", newline="\n")
    temporary.replace(path)


def capture_raw32_018_port(
        port: str, output_path: str | Path, *, prefill: int, channel: int,
        sample_count: int, sample_rate_hz: float, source_label: str,
        baud: int = 115200, timeout_s: float = 10.0,
        receiver_usb_identity_sha256: str,
        source_port: str | None = None,
        source_usb_identity_sha256: str | None = None,
        source_off_control: bool = False,
        source_pll_offset_units: int = 0,
        receiver_pll_offset_units: int = 0) -> dict[str, Any]:
    """Capture one RAW32 record with selected-pattern and pre-arm readback checks."""
    requested = _canonical_prefill(prefill)
    if not receiver_usb_identity_sha256:
        raise ValueError("receiver USB identity fingerprint is required")
    if source_port and source_port.casefold() == port.casefold():
        raise ValueError("receiver and source must use different serial ports")
    if source_port is not None:
        if not source_usb_identity_sha256:
            raise ValueError("source USB identity fingerprint is required")
        if source_off_control:
            raise ValueError("source_off_control cannot be combined with a source port")
    elif source_usb_identity_sha256 is not None:
        raise ValueError("source USB identity requires a source port")

    rawburst._validate_serial_baud(baud)
    validate_candidate_fingerprint(port, receiver_usb_identity_sha256)
    if source_port is not None:
        validate_candidate_fingerprint(source_port, source_usb_identity_sha256)
    output_path = Path(output_path)

    with ExitStack() as stack:
        receiver = stack.enter_context(rawburst._connect(port, baud, timeout=0.25))
        adapter = _Rawburst018SerialAdapter(receiver, requested)
        common = {
            "channel": channel,
            "sample_count": sample_count,
            "sample_rate_hz": sample_rate_hz,
            "source_label": source_label,
            "baud": baud,
            "capture_port": port,
            "timeout_s": timeout_s,
            "receiver_pll_offset_units": receiver_pll_offset_units,
            "capture_encoding": "raw32",
            # 0.1.8 times from command recognition through all 2,048 prefill
            # writes/readbacks. Preserve this diagnostic counter as a uint32;
            # the legacy <80,000-cycle gate predates that bounded work.
            "max_command_recognition_to_capture_start_cycles": 0xFFFFFFFF,
            "capture_port_usb_identity_sha256": receiver_usb_identity_sha256,
            "source_port_usb_identity_sha256": source_usb_identity_sha256,
        }
        with _allow_018_profile():
            if source_port is None:
                receipt = rawburst.capture_on_serial(
                    adapter, output_path, source_off_control=source_off_control, **common)
            else:
                source = stack.enter_context(rawburst._connect(source_port, 115200, timeout=0.25))
                peer = rawburst.FixedToneburstPeer(source, source_pll_offset_units)
                peer.preflight()
                receipt = rawburst.capture_on_serial(
                    adapter, output_path,
                    source_start=peer.start, source_finish=peer.finish,
                    source_abort=peer.abort,
                    source_capture_guard=peer.verify_capture_gate,
                    source_pll_offset_units=source_pll_offset_units,
                    **common)

    if not adapter.command_seen or adapter.echo_seen != requested or adapter.end_fields is None:
        raise RuntimeError("rawburst 0.1.8 capture completed without verified selector/readback evidence")
    receipt["raw32_prefill_requested"] = f"0x{prefill:03X}"
    receipt["raw32_prefill_echoed"] = f"0x{int(adapter.echo_seen, 16):03X}"
    receipt["raw32_prefill_echo_source"] = "firmware RAW32END trailer"
    receipt["capture_counter_start_to_done_scope"] = (
        "CCOUNT starts after the armed register read and immediately before the pulse write; "
        "it includes pulse assert/deassert writes and status polling")
    receipt["command_recognition_to_capture_counter_start_scope"] = (
        "CCOUNT starts after complete RAW32 line reception and prefill-selector validation, "
        "before sample-count parsing; it ends after the armed register read before the pulse. "
        "It includes count validation, receiver preflight, interrupt masking, 2048-word prefill "
        "and readback, and count/arm register setup")
    receipt["command_recognition_to_capture_start_counter_interpretation"] = (
        "positive uint32 diagnostic; no legacy 80,000-cycle timing gate because the 0.1.8 "
        "counter includes the bounded full-buffer prefill and readback; not an RF sample clock")
    receipt["prefill_readback"] = {
        "result": "PASS",
        "verification": "all 2048 full words equal the host-reconstructed marker before capture arm",
        "words_reported": int(adapter.end_fields["prefill_words"]),
        "mismatches_reported": int(adapter.end_fields["prefill_mismatches"]),
        "crc32_reported": adapter.end_fields["prefill_crc32"],
        "crc32_host_expected": adapter.end_fields["prefill_crc32"],
        "firmware_capture_sequence": int(adapter.end_fields["seq"]),
        "scope": "firmware pre-arm readback summarized in RAW32END; host recomputed expected marker CRC; does not validate capture-word semantics",
    }
    receipt_path = output_path.with_suffix(output_path.suffix + ".capture.json")
    _write_receipt(receipt_path, receipt)
    receipt["receipt_file"] = receipt_path.as_posix()
    return receipt
