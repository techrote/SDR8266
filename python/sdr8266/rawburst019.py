"""Host protocol for the isolated rawburst 0.1.9 PREPARE/GO receiver."""

from __future__ import annotations

import json
import math
import re
import secrets
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import Any, Iterator

from . import rawburst_capture as rawburst
from .rawburst018 import (
    RAW32_018_PREFILLS,
    _canonical_prefill,
    _expected_prefill_crc32,
)
from .serialbench import validate_candidate_fingerprint

RAWBURST_019_VERSION = "0.1.9"
RAW32_019_TRAILER_FIELDS = frozenset({
    "seq", "nonce", "changed", "outside", "guard", "radio_off", "prefill",
    "prefill_words", "prefill_mismatches", "prefill_crc32",
})
RAW32_019_READY_FIELDS = frozenset({
    "seq", "nonce", "count", "prefill", "crc32", "lease_ms",
    "prefill_words", "prefill_mismatches",
})
READY_LEASE_MS = 1500
MAX_HOST_READY_TO_GO_MS = 500


def _validate_019_info(info: dict[str, Any], selected_baud: int = 115200,
                       *, require_off: bool = True,
                       common_validator: Any = None) -> None:
    if info.get("version") != RAWBURST_019_VERSION:
        raise RuntimeError("rawburst 0.1.9 operation requires exact firmware version 0.1.9")
    if (info.get("raw32_capable") is not True or
            info.get("raw32_encoding") != rawburst.RAW32_ENCODING or
            info.get("raw32_prefill_patterns") != "5AA,A55" or
            info.get("raw32_prefill_echo") is not True or
            info.get("raw32_prefill_readback") is not True or
            info.get("raw32_prepare_go") is not True or
            info.get("raw32_ready_lease_ms") != READY_LEASE_MS):
        raise RuntimeError("rawburst 0.1.9 PREPARE/GO, selector, or readback capability is incomplete")
    if info.get("radio") != "off" and not (
            not require_off and info.get("radio") == "rx-idle"):
        raise RuntimeError("rawburst 0.1.9 requires receiver radio-off before operation")

    compatibility_profile = dict(info)
    compatibility_profile["version"] = "0.1.7"
    if not require_off:
        compatibility_profile["radio"] = "off"
    validator = common_validator or rawburst._validate_rawburst_info
    validator(compatibility_profile, selected_baud)
    if (info.get("cpu_mhz") != 80 or info.get("serial_baud") != 115200 or
            info.get("max_samples") != 2048):
        raise RuntimeError("rawburst 0.1.9 requires its pinned 80 MHz / 115200 / 2048-word profile")


@contextmanager
def _allow_019_profile() -> Iterator[None]:
    """Temporarily admit the isolated profile in the shared capture parser."""
    with rawburst._PROFILE_COMPAT_LOCK:
        original_validator = rawburst._validate_rawburst_info
        original_timed_versions = rawburst.RAWBURST_VERSION_TIMED_HEADER

        def validate(info: dict[str, Any], selected_baud: int = 115200) -> None:
            _validate_019_info(info, selected_baud,
                               common_validator=original_validator)

        rawburst._validate_rawburst_info = validate
        rawburst.RAWBURST_VERSION_TIMED_HEADER = (
            set(original_timed_versions) | {RAWBURST_019_VERSION})
        try:
            yield
        finally:
            rawburst._validate_rawburst_info = original_validator
            rawburst.RAWBURST_VERSION_TIMED_HEADER = original_timed_versions


@rawburst._serialize_profile_access
def identify_rawburst019_port(port: str, *, baud: int = 115200,
                              expected_usb_identity_sha256: str) -> dict[str, Any]:
    rawburst._validate_serial_baud(baud)
    validate_candidate_fingerprint(port, expected_usb_identity_sha256)
    with rawburst._connect(port, baud, timeout=0.25) as ser:
        info = rawburst._request_rawburst_info(ser)
    _validate_019_info(info, selected_baud=baud)
    return info


@rawburst._serialize_profile_access
def emergency_rawburst019_off(port: str, *, baud: int = 115200,
                              expected_usb_identity_sha256: str) -> dict[str, Any]:
    rawburst._validate_serial_baud(baud)
    validate_candidate_fingerprint(port, expected_usb_identity_sha256)
    with rawburst._connect(port, baud, timeout=0.5) as ser:
        # A previous partial PREPARE/GO line can survive a host reconnect.
        # Terminate it before INFO? so the recovery command cannot be appended
        # to the unfinished command text.
        delimiter_written = ser.write(b"\n")
        if delimiter_written != 1:
            raise IOError("could not resynchronize receiver line before emergency OFF")
        ser.flush()
        before = rawburst._request_rawburst_info(ser)
        _validate_019_info(before, selected_baud=baud, require_off=False)
        ser.write(b"OFF\n")
        ser.flush()
        acknowledgement = rawburst._read_line(
            ser, rawburst.time.monotonic() + 2.0, b"OFF ").decode("ascii")
        if acknowledgement != "OFF ok":
            raise RuntimeError(f"rawburst 0.1.9 receiver OFF failed: {acknowledgement!r}")
        ser.write(b"INFO?\n")
        ser.flush()
        after = rawburst._parse_info(
            rawburst._read_line(ser, rawburst.time.monotonic() + 2.0, b"INFO "))
    _validate_019_info(after, selected_baud=baud)
    if after.get("rx_pll_offset_units") != 0:
        raise RuntimeError("rawburst 0.1.9 OFF did not confirm centered state")
    return {"off_ack": acknowledgement, "firmware": after,
            "radio_off_verified": True, "centered": True}


@rawburst._serialize_profile_access
def probe_rawburst019_rejections(port: str, *,
                                 expected_usb_identity_sha256: str,
                                 prefill: int = 0x5AA,
                                 lease_overrun_ms: int = 100) -> dict[str, Any]:
    """Physically verify wrong-nonce and expired GO rejection with no source.

    The probe writes PREPARE and invalid GO commands only. It never sends a
    valid GO and has no transmitter port argument, so it cannot request a
    capture-triggered source event.
    """
    token = _canonical_prefill(prefill)
    if (not isinstance(lease_overrun_ms, int) or isinstance(lease_overrun_ms, bool) or
            not 50 <= lease_overrun_ms <= 500):
        raise ValueError("lease overrun must be bounded to 50..500 ms")
    baud = 115200
    rawburst._validate_serial_baud(baud)
    validate_candidate_fingerprint(port, expected_usb_identity_sha256)
    wrong_nonce_result: dict[str, Any] | None = None
    expiry_result: dict[str, Any] | None = None
    wrong_nonce_receiver_init: dict[str, Any] | None = None
    expiry_receiver_init: dict[str, Any] | None = None
    with rawburst._connect(port, baud, timeout=0.25) as ser:
        before = rawburst._request_rawburst_info(ser)
        _validate_019_info(before, selected_baud=baud)

        wrong_nonce_receiver_init = _initialize_probe_receiver(ser)
        wrong_adapter = _Rawburst019SerialAdapter(ser, token, secrets.token_hex(4).upper(), baud)
        wrong_ready = wrong_adapter.prepare(2048)
        nonce = wrong_ready["nonce"]
        wrong_nonce = ("0" if nonce[0] != "0" else "1") + nonce[1:]
        wrong_command = f"RAW32 GO {wrong_ready['sequence']} {wrong_nonce}\n".encode("ascii")
        if ser.write(wrong_command) != len(wrong_command):
            raise IOError("short wrong-nonce RAW32 GO probe write")
        ser.flush()
        wrong_line = rawburst._read_result_line(
            ser, rawburst.time.monotonic() + 2.0, (b"ERR ", b"RAW32DATA "))
        if not wrong_line.startswith(b"ERR RAW32 GO token-or-lease radio_off=1"):
            raise RuntimeError(f"wrong-nonce GO was not rejected radio-off: {wrong_line!r}")
        ser.write(b"OFF\n")
        ser.flush()
        wrong_off_ack = rawburst._read_line(
            ser, rawburst.time.monotonic() + 2.0, b"OFF ").decode("ascii")
        wrong_after = rawburst._request_rawburst_info(ser)
        _validate_019_info(wrong_after, selected_baud=baud)
        if wrong_after.get("rx_pll_offset_units") != 0:
            raise RuntimeError("wrong-nonce rejection did not leave the receiver centered")
        wrong_nonce_result = {
            "result": "PASS", "sequence": wrong_ready["sequence"],
            "sequence_sent": wrong_ready["sequence"],
            "nonce_sent": wrong_nonce, "nonce_prepared": nonce,
            "response": wrong_line.decode("ascii").strip(),
            "off_ack": wrong_off_ack, "radio_off_verified": True,
        }

        # The fail-closed wrong-token path turns the receiver back off, so the
        # second PREPARE needs its own explicit receiver INIT as well.
        expiry_receiver_init = _initialize_probe_receiver(ser)
        expired_adapter = _Rawburst019SerialAdapter(
            ser, token, secrets.token_hex(4).upper(), baud)
        expired_ready = expired_adapter.prepare(2048)
        wait_ms = READY_LEASE_MS + lease_overrun_ms
        time.sleep(wait_ms / 1000.0)
        expired_command = (
            f"RAW32 GO {expired_ready['sequence']} {expired_ready['nonce']}\n".encode("ascii"))
        if ser.write(expired_command) != len(expired_command):
            raise IOError("short expired RAW32 GO probe write")
        ser.flush()
        expired_line = rawburst._read_result_line(
            ser, rawburst.time.monotonic() + 2.0, (b"ERR ", b"RAW32DATA "))
        if not expired_line.startswith(b"ERR RAW32 GO token-or-lease radio_off=1"):
            raise RuntimeError(f"expired GO was not rejected radio-off: {expired_line!r}")
        ser.write(b"OFF\n")
        ser.flush()
        expired_off_ack = rawburst._read_line(
            ser, rawburst.time.monotonic() + 2.0, b"OFF ").decode("ascii")
        expired_after = rawburst._request_rawburst_info(ser)
        _validate_019_info(expired_after, selected_baud=baud)
        if expired_after.get("rx_pll_offset_units") != 0:
            raise RuntimeError("expired GO rejection did not leave the receiver centered")
        expiry_result = {
            "result": "PASS", "sequence": expired_ready["sequence"],
            "nonce": expired_ready["nonce"],
            "sequence_sent": expired_ready["sequence"],
            "nonce_sent": expired_ready["nonce"],
            "lease_ms": READY_LEASE_MS,
            "wait_ms_after_ready": wait_ms,
            "response": expired_line.decode("ascii").strip(),
            "off_ack": expired_off_ack, "radio_off_verified": True,
        }
    return {
        "schema": "sdr8266-rawburst019-prepare-go-negative-probe/1",
        "result": "PASS",
        "board_port": port,
        "usb_identity_sha256": expected_usb_identity_sha256,
        "firmware_before": before,
        "receiver_init_before_wrong_nonce_probe": wrong_nonce_receiver_init,
        "receiver_init_before_expired_probe": expiry_receiver_init,
        "wrong_nonce_rejection": wrong_nonce_result,
        "expired_ready_rejection": expiry_result,
        "valid_go_sent": False,
        "source_port_opened": False,
        "radio_off_verified": True,
        "scope": "Physical protocol safety probe; two explicit receiver INIT/PREPARE cycles, wrong-nonce and expired GO attempts, zero valid GO or TX source commands.",
    }


def _initialize_probe_receiver(ser: rawburst.SerialLike) -> dict[str, Any]:
    """Explicitly enter RX-idle before a negative PREPARE/GO safety probe."""
    command = b"INIT 1 0\n"
    if ser.write(command) != len(command):
        raise IOError("short channel-1 receiver INIT write for PREPARE/GO safety probe")
    ser.flush()
    acknowledgement = rawburst._read_line(
        ser, rawburst.time.monotonic() + 3.0, b"INIT ").decode("ascii").strip()
    if (not acknowledgement.startswith("INIT ok channel=1 ") or
            "rx_pll_offset_units=0" not in acknowledgement or
            "pll_offset_readback=false" not in acknowledgement):
        raise RuntimeError(f"receiver INIT for PREPARE/GO safety probe failed: {acknowledgement!r}")
    status = rawburst._request_rawburst_info(ser)
    _validate_019_info(status, selected_baud=115200, require_off=False)
    if (status.get("radio") != "rx-idle" or status.get("channel") != 1 or
            status.get("rx_pll_offset_units") != 0):
        raise RuntimeError("receiver INIT did not establish channel-1 centered RX-idle state")
    return {"result": "PASS", "acknowledgement": acknowledgement,
            "status": status, "radio_rx_idle_verified": True}


@rawburst._serialize_profile_access
def probe_rawburst019_duplicate_go(port: str, *,
                                   expected_usb_identity_sha256: str,
                                   sequence: int, nonce: str) -> dict[str, Any]:
    """Verify that replaying a consumed sequence/nonce is rejected radio-off."""
    if not isinstance(sequence, int) or isinstance(sequence, bool) or sequence <= 0:
        raise ValueError("duplicate GO probe sequence must be a positive integer")
    if not re.fullmatch(r"[0-9A-F]{8}", nonce):
        raise ValueError("duplicate GO probe nonce must be eight uppercase hexadecimal digits")
    rawburst._validate_serial_baud(115200)
    validate_candidate_fingerprint(port, expected_usb_identity_sha256)
    with rawburst._connect(port, 115200, timeout=0.25) as ser:
        before = rawburst._request_rawburst_info(ser)
        _validate_019_info(before, selected_baud=115200)
        command = f"RAW32 GO {sequence} {nonce}\n".encode("ascii")
        if ser.write(command) != len(command):
            raise IOError("short duplicate RAW32 GO probe write")
        ser.flush()
        rejection = rawburst._read_result_line(
            ser, rawburst.time.monotonic() + 2.0, (b"ERR ", b"RAW32DATA "))
        if not rejection.startswith(b"ERR RAW32 GO token-or-lease radio_off=1"):
            raise RuntimeError(f"duplicate GO was not rejected radio-off: {rejection!r}")
        after = rawburst._request_rawburst_info(ser)
    _validate_019_info(after, selected_baud=115200)
    if after.get("rx_pll_offset_units") != 0:
        raise RuntimeError("duplicate GO rejection did not leave the receiver centered")
    return {
        "result": "PASS", "sequence": sequence, "nonce": nonce,
        "response": rejection.decode("ascii").strip(),
        "radio_off_verified": True,
        "valid_go_sent": False,
        "scope": "One replayed token after its capture was consumed; no second acquisition is accepted.",
    }


def _strict_fields(line: bytes, prefix: bytes, expected: frozenset[str]) -> dict[str, str]:
    try:
        tokens = line.decode("ascii", errors="strict").strip().split()
    except UnicodeDecodeError as exc:
        raise ValueError(f"{prefix.decode('ascii')} response is not ASCII") from exc
    if not tokens or tokens[0].encode("ascii") != prefix.rstrip():
        raise ValueError(f"malformed {prefix.decode('ascii')} response")
    fields: dict[str, str] = {}
    for token in tokens[1:]:
        if token.count("=") != 1:
            raise ValueError(f"malformed {prefix.decode('ascii')} field")
        name, value = token.split("=", 1)
        if name in fields:
            raise ValueError(f"duplicate {prefix.decode('ascii')} field {name}")
        fields[name] = value
    if set(fields) != expected:
        raise ValueError(f"{prefix.decode('ascii')} fields differ from the frozen 0.1.9 schema")
    return fields


class _Rawburst019SerialAdapter:
    """Translate one legacy-shaped host request into a single token-bound GO."""

    def __init__(self, serial: Any, requested_prefill: str, nonce: str,
                 baud: int = 115200) -> None:
        if requested_prefill not in RAW32_018_PREFILLS.values():
            raise ValueError("unknown rawburst 0.1.9 prefill token")
        if not re.fullmatch(r"[0-9A-F]{8}", nonce):
            raise ValueError("rawburst 0.1.9 nonce must be eight uppercase hexadecimal digits")
        self._serial = serial
        self.requested_prefill = requested_prefill
        self.nonce = nonce
        self.baud = rawburst._validate_serial_baud(baud)
        self.sample_count: int | None = None
        self.ready_fields: dict[str, str] | None = None
        self.end_fields: dict[str, str] | None = None
        self.prepare_attempted = False
        self.go_attempted = False
        self.go_write_complete = False
        self.partial_line_may_exist = False
        self.ready_received_monotonic_ns: int | None = None
        self.ready_to_go_ms: float | None = None

    def prepare(self, sample_count: int) -> dict[str, Any]:
        if self.prepare_attempted or self.ready_fields is not None:
            raise RuntimeError("rawburst 0.1.9 PREPARE may be issued only once per capture")
        if not isinstance(sample_count, int) or isinstance(sample_count, bool) or not 2 <= sample_count <= 2048:
            raise ValueError("RAW32 sample count must be 2..2048")
        self.prepare_attempted = True
        self.sample_count = sample_count
        request = (f"RAW32 PREPARE {sample_count} {self.requested_prefill} {self.nonce}\n"
                   .encode("ascii"))
        self._write_full_line(request)
        self._serial.flush()
        line = rawburst._read_result_line(
            self, rawburst.time.monotonic() + 2.0,
            (b"RAW32READY ", b"ERR "))
        if line.startswith(b"ERR "):
            raise RuntimeError(line.decode("ascii", errors="replace"))
        fields = _strict_fields(line, b"RAW32READY ", RAW32_019_READY_FIELDS)
        for key in ("seq", "count", "lease_ms", "prefill_words", "prefill_mismatches"):
            if not fields[key].isdecimal():
                raise ValueError(f"RAW32READY {key} must be decimal")
        if (not re.fullmatch(r"[0-9A-F]{8}", fields["nonce"]) or
                not re.fullmatch(r"[0-9A-F]{3}", fields["prefill"]) or
                not re.fullmatch(r"[0-9A-F]{8}", fields["crc32"])):
            raise ValueError("RAW32READY token, prefill, or CRC syntax is invalid")
        sequence = int(fields["seq"], 10)
        if (sequence <= 0 or fields["nonce"] != self.nonce or
                int(fields["count"]) != sample_count or
                fields["prefill"] != self.requested_prefill or
                int(fields["lease_ms"]) != READY_LEASE_MS or
                int(fields["prefill_words"]) != 2048 or
                int(fields["prefill_mismatches"]) != 0):
            raise RuntimeError("RAW32READY does not match the requested one-shot capture profile")
        expected_crc = _expected_prefill_crc32(
            self.requested_prefill, sample_count, sequence)
        if int(fields["crc32"], 16) != expected_crc:
            raise RuntimeError("RAW32READY pre-arm prefill CRC differs from the host model")
        self.ready_fields = fields
        self.ready_received_monotonic_ns = time.perf_counter_ns()
        go_command = f"RAW32 GO {sequence} {self.nonce}\n".encode("ascii")
        wire_time_estimate_us = math.ceil(len(go_command) * 10_000_000 / self.baud)
        return {
            "result": "READY",
            "sequence": sequence,
            "nonce": self.nonce,
            "sample_count": sample_count,
            "prefill": self.requested_prefill,
            "prefill_crc32": fields["crc32"],
            "prefill_crc32_host_expected": f"{expected_crc:08X}",
            "prefill_readback_words": 2048,
            "prefill_readback_mismatches": 0,
            "lease_ms": READY_LEASE_MS,
            "go_command_wire_bytes": len(go_command),
            "go_command_wire_time_estimate_us": wire_time_estimate_us,
            "maximum_host_ready_to_go_ms": MAX_HOST_READY_TO_GO_MS,
            "scope": "firmware completed full prefill write/readback before source start; host validated CRC and echoed token",
        }

    def _write_full_line(self, data: bytes) -> None:
        self.partial_line_may_exist = True
        written = self._serial.write(data)
        if written != len(data):
            raise IOError(f"short serial command write ({written!r} of {len(data)} bytes)")
        self.partial_line_may_exist = False

    def write(self, data: bytes) -> int:
        if data == b"OFF\n" and self.partial_line_may_exist:
            delimiter = self._serial.write(b"\n")
            if delimiter != 1:
                raise IOError("could not terminate a possibly partial rawburst command")
            self._serial.flush()
            self.partial_line_may_exist = False
        if data.startswith(b"RAW32 "):
            fields = data.strip().split()
            if len(fields) != 2 or fields[0] != b"RAW32" or self.go_attempted:
                raise ValueError("0.1.9 adapter expected one RAW32 count request")
            if self.ready_fields is None or self.sample_count is None:
                raise RuntimeError("RAW32 GO refused without validated PREPARE readiness")
            if not fields[1].isdigit() or int(fields[1]) != self.sample_count:
                raise ValueError("RAW32 GO count differs from the prepared count")
            if self.ready_received_monotonic_ns is None:
                raise RuntimeError("RAW32 GO refused without a host timestamp for READY")
            age_ns = time.perf_counter_ns() - self.ready_received_monotonic_ns
            self.ready_to_go_ms = age_ns / 1_000_000.0
            if age_ns < 0 or age_ns > MAX_HOST_READY_TO_GO_MS * 1_000_000:
                raise RuntimeError(
                    "RAW32 GO refused because the host READY-to-GO bound expired; no GO sent")
            self.go_attempted = True
            sequence = self.ready_fields["seq"]
            command = f"RAW32 GO {sequence} {self.nonce}\n".encode("ascii")
            self.partial_line_may_exist = True
            written = self._serial.write(command)
            if written != len(command):
                raise IOError(f"short one-shot GO write ({written!r} of {len(command)} bytes); GO will not be retried")
            self.partial_line_may_exist = False
            self.go_write_complete = True
            return len(data)
        written = self._serial.write(data)
        if written != len(data):
            raise IOError(f"short serial write ({written!r} of {len(data)} bytes)")
        return written

    def readline(self) -> bytes:
        line = self._serial.readline()
        if line.startswith(b"RAW32END "):
            if not self.go_attempted or self.ready_fields is None or self.sample_count is None:
                raise ValueError("received RAW32END before one-shot GO")
            if self.end_fields is not None:
                raise ValueError("received a duplicate RAW32END trailer")
            fields = _strict_fields(line, b"RAW32END ", RAW32_019_TRAILER_FIELDS)
            for key in ("seq", "changed", "outside", "guard", "radio_off",
                        "prefill_words", "prefill_mismatches"):
                if not fields[key].isdecimal():
                    raise ValueError(f"RAW32END {key} must be decimal")
            if (not re.fullmatch(r"[0-9A-F]{8}", fields["nonce"]) or
                    not re.fullmatch(r"[0-9A-F]{3}", fields["prefill"]) or
                    not re.fullmatch(r"[0-9A-F]{8}", fields["prefill_crc32"])):
                raise ValueError("RAW32END nonce, prefill, or CRC syntax is invalid")
            if (fields["seq"] != self.ready_fields["seq"] or
                    fields["nonce"] != self.nonce or
                    fields["prefill"] != self.requested_prefill or
                    int(fields["changed"]) != self.sample_count or
                    int(fields["outside"]) != 0 or int(fields["guard"]) != 0 or
                    int(fields["radio_off"]) != 1 or
                    int(fields["prefill_words"]) != 2048 or
                    int(fields["prefill_mismatches"]) != 0):
                raise RuntimeError("RAW32END integrity, readiness-token, or source-state echo gate failed")
            expected_crc = _expected_prefill_crc32(
                self.requested_prefill, self.sample_count, int(fields["seq"]))
            if int(fields["prefill_crc32"], 16) != expected_crc:
                raise RuntimeError("RAW32END prefill CRC differs from the validated PREPARE record")
            self.end_fields = fields
        return line

    def __getattr__(self, name: str) -> Any:
        return getattr(self._serial, name)


def capture_raw32_019_port(
        port: str, output_path: str | Path, *, prefill: int, channel: int,
        sample_count: int, sample_rate_hz: float, source_label: str,
        baud: int = 115200, timeout_s: float = 10.0,
        receiver_usb_identity_sha256: str,
        source_port: str,
        source_usb_identity_sha256: str,
        source_pll_offset_units: int = 0,
        receiver_pll_offset_units: int = 0,
        nonce: str | None = None,
        source_active: bool = True) -> dict[str, Any]:
    """Capture one fixed-channel RAW32 record with active or verified-off source state."""
    requested = _canonical_prefill(prefill)
    if channel != 1:
        raise ValueError("rawburst 0.1.9 PREPARE/GO is paired with the fixed source on channel 1 only")
    if not isinstance(source_active, bool):
        raise ValueError("source_active must be a boolean")
    if not source_active and source_pll_offset_units != 0:
        raise ValueError("source-off control cannot request a transmitter PLL offset")
    if not receiver_usb_identity_sha256 or not source_usb_identity_sha256:
        raise ValueError("receiver and source USB identity fingerprints are required")
    if source_port.casefold() == port.casefold():
        raise ValueError("receiver and source must use different serial ports")
    nonce = nonce or secrets.token_hex(4).upper()
    if not re.fullmatch(r"[0-9A-F]{8}", nonce):
        raise ValueError("nonce must be eight uppercase hexadecimal digits")

    rawburst._validate_serial_baud(baud)
    validate_candidate_fingerprint(port, receiver_usb_identity_sha256)
    validate_candidate_fingerprint(source_port, source_usb_identity_sha256)
    output_path = Path(output_path)
    adapter: _Rawburst019SerialAdapter
    with ExitStack() as stack:
        receiver = stack.enter_context(rawburst._connect(port, baud, timeout=0.25))
        adapter = _Rawburst019SerialAdapter(receiver, requested, nonce, baud)
        source = stack.enter_context(rawburst._connect(source_port, 115200, timeout=0.25))
        peer = rawburst.FixedToneburstPeer(source, source_pll_offset_units)
        initial_source_status = peer.preflight()

        def prepare_receiver() -> dict[str, Any]:
            ready = adapter.prepare(sample_count)
            if source_active:
                return ready
            source_status = peer.preflight()
            if source_status.get("radio") != "off":
                raise RuntimeError("source-off control did not remain radio-off after receiver PREPARE")
            return {**ready, "source_off_status_after_ready": source_status}

        def verify_source_off_after_capture() -> dict[str, Any]:
            try:
                source_status = peer.preflight()
                if source_status.get("radio") != "off":
                    raise RuntimeError("source-off control reported a non-off radio after capture")
                return {"result": "PASS", "firmware": source_status,
                        "radio_off_verified": True}
            except Exception as exc:
                failure = {"result": "FAIL",
                           "error": f"{type(exc).__name__}: {exc}",
                           "radio_off_verified": False}
                try:
                    failure["recovery"] = peer.abort()
                except Exception as recovery_exc:
                    failure["recovery"] = {
                        "radio_off_verified": False,
                        "error": f"{type(recovery_exc).__name__}: {recovery_exc}",
                    }
                return failure

        with _allow_019_profile():
            common = {
                "channel": channel, "sample_count": sample_count,
                "sample_rate_hz": sample_rate_hz, "source_label": source_label,
                "baud": baud, "capture_port": port, "timeout_s": timeout_s,
                "receiver_pll_offset_units": receiver_pll_offset_units,
                "source_pll_offset_units": source_pll_offset_units,
                "capture_encoding": "raw32",
                "max_command_recognition_to_capture_start_cycles": 79_999,
                "capture_port_usb_identity_sha256": receiver_usb_identity_sha256,
                "source_port_usb_identity_sha256": source_usb_identity_sha256,
                "receiver_prepare": prepare_receiver,
            }
            if source_active:
                receipt = rawburst.capture_on_serial(
                    adapter, output_path, source_start=peer.start,
                    source_finish=peer.finish, source_abort=peer.abort,
                    source_capture_guard=peer.verify_capture_gate, **common)
            else:
                receipt = rawburst.capture_on_serial(
                    adapter, output_path, source_off_control=True,
                    source_abort=peer.abort,
                    source_post_capture_check=verify_source_off_after_capture,
                    **common)
                final_source_status = receipt.get("source_post_capture_status", {})
                source_off_passed = final_source_status.get("result") == "PASS"
                receipt["source_off_status"] = {
                    "before_receiver_init": initial_source_status,
                    "after_receiver_prepare": receipt["receiver_preparation"][
                        "source_off_status_after_ready"],
                    "after_capture": final_source_status,
                    "radio_off_verified": final_source_status.get("radio_off_verified") is True,
                    "scope": "independent same-board firmware INFO queries; ambient RF presence was not characterized",
                }
                receipt["source_state_gate"] = {
                    "result": "PASS" if source_off_passed else "FAIL",
                    "scope": "requires radio-off firmware status before receiver init, after PREPARE, and after capture",
                }
                receipt["acquisition_result"] = receipt.get("result")
                if not source_off_passed:
                    receipt["result"] = "FAIL"

    if adapter.ready_fields is None or adapter.end_fields is None or not adapter.go_write_complete:
        raise RuntimeError("rawburst 0.1.9 capture lacks complete PREPARE/GO readiness and trailer evidence")
    receipt["raw32_prepare_go"] = {
        "protocol": ("receiver PREPARE/readback, bounded source start/gate, one-shot token GO"
                     if source_active else
                     "receiver PREPARE/readback, independent source-off checks, one-shot token GO"),
        "ready": receipt.get("receiver_preparation"),
        "ready_wire_fields": adapter.ready_fields,
        "end_wire_fields": adapter.end_fields,
        "go_attempted": adapter.go_attempted,
        "go_write_complete": adapter.go_write_complete,
        "ready_to_go_host_ms": adapter.ready_to_go_ms,
        "maximum_host_ready_to_go_ms": MAX_HOST_READY_TO_GO_MS,
        "trailer_sequence": int(adapter.end_fields["seq"]),
        "trailer_nonce": adapter.end_fields["nonce"],
        "source_association_scope": (
            "commanded source gate readback, GO admission, and bounded CCOUNT start; no shared RF/sample clock or calibrated RF interpretation"
            if source_active else
            "source radio-off confirmed by firmware INFO before and after capture; ambient RF presence was not characterized"),
    }
    receipt_path = output_path.with_suffix(output_path.suffix + ".capture.json")
    receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                            encoding="utf-8", newline="\n")
    receipt["receipt_file"] = receipt_path.as_posix()
    if (not source_active and
            receipt.get("source_state_gate", {}).get("result") != "PASS"):
        raise RuntimeError(
            "rawburst 0.1.9 capture integrity completed, but the source-off control gate failed; "
            f"preserved payload and receipt at {output_path}"
        )
    return receipt
