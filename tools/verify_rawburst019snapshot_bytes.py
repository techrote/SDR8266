#!/usr/bin/env python3
"""Independently verify RAWBURST 0.1.9 snapshot smoke byte artifacts.

This standard-library-only verifier checks framing, byte counts, CRC32 and
SHA-256 without unpacking or interpreting any payload word. Optional runner
receipt summaries are reported separately as assertions from that receipt;
they are not independently measured hardware facts.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import zlib
from pathlib import Path
from typing import Any


FRAME_NAME = "rawburst019snapshot-frame.bin"
PAYLOAD_NAME = "rawburst019snapshot-payload.raw32"
READY_NAME = "rawburst019snapshot-ready.txt"
RECEIPT_NAME = "run-receipt.json"
MAX_COUNT = 2048
MIN_COUNT = 2

HEADER_RE = re.compile(
    rb"RAW32DATA ([0-9]+) ([0-9A-Fa-f]{8}) ([0-9]+) ([0-9]+)\r?"
)
KEY_RE = re.compile(r"[A-Za-z][A-Za-z0-9_]*\Z")
HEX8_RE = re.compile(r"[0-9A-Fa-f]{8}\Z")
CRC_DIAGNOSTIC_FIELDS = (
    "source_pre_crc32",
    "source_post_crc32",
    "saved_crc_before_off",
    "saved_crc_after_off",
)


class AuditError(ValueError):
    """An artifact does not satisfy the expected byte-level format."""


def _single_line(data: bytes, label: str) -> bytes:
    """Return one ASCII line's content, rejecting extra lines and bytes."""
    if not data.endswith(b"\n"):
        raise AuditError(f"{label} is missing its final newline")
    line = data[:-2] if data.endswith(b"\r\n") else data[:-1]
    if b"\n" in line or b"\r" in line:
        raise AuditError(f"{label} contains more than one line or an invalid CR")
    return line


def _parse_key_values(line: bytes, marker: str, label: str) -> dict[str, str]:
    try:
        text = line.decode("ascii")
    except UnicodeDecodeError as exc:
        raise AuditError(f"{label} is not ASCII") from exc
    tokens = text.split()
    if not tokens or tokens[0] != marker:
        raise AuditError(f"{label} does not start with {marker}")
    values: dict[str, str] = {}
    for token in tokens[1:]:
        if "=" not in token:
            raise AuditError(f"{label} has a malformed field")
        key, value = token.split("=", 1)
        if not KEY_RE.fullmatch(key) or not value or key in values:
            raise AuditError(f"{label} has an invalid or duplicate field")
        values[key] = value
    return values


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _check_receipt_assertions(
    directory: Path,
    frame_sha256: str,
    payload_sha256: str,
    payload_crc32: str,
    payload_bytes: int,
    count: int,
    ready_sha256: str,
    sequence: str,
    nonce: str,
) -> dict[str, Any]:
    """Summarize runner-reported fields without presenting them as measurements."""
    receipt_path = directory / RECEIPT_NAME
    if not receipt_path.is_file():
        return {
            "result": "NOT_PRESENT",
            "basis": "No run-receipt.json was present; this verifier made no device-state assertion.",
        }

    try:
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        if not isinstance(receipt, dict):
            raise ValueError("receipt root is not an object")
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        return {
            "result": "FAIL",
            "basis": "Runner receipt assertions only; not independently measured facts.",
            "error": f"Could not read a valid receipt: {exc}",
        }

    assertions: dict[str, Any] = {}

    def record(name: str, observed: Any, expected: Any) -> bool:
        passed = observed == expected
        assertions[name] = {
            "result": "PASS" if passed else "FAIL",
            "observed": observed,
            "expected": expected,
        }
        return passed

    capture = receipt.get("capture")
    capture = capture if isinstance(capture, dict) else {}
    record("runner_result", receipt.get("result"), "PASS")
    record("frame_sha256_matches_receipt", capture.get("raw_frame_sha256"), frame_sha256)
    record("payload_sha256_matches_receipt", capture.get("payload_sha256"), payload_sha256)
    record("payload_crc32_matches_receipt", str(capture.get("payload_crc32", "")).upper(), payload_crc32)
    record("payload_bytes_match_receipt", capture.get("payload_bytes"), payload_bytes)
    record("count_matches_receipt", capture.get("count"), count)
    record("ready_sha256_matches_receipt", capture.get("ready_line_sha256"), ready_sha256)
    record("sequence_matches_receipt", str(capture.get("sequence", "")), sequence)
    record("nonce_matches_receipt", str(capture.get("nonce", "")).upper(), nonce.upper())

    source = receipt.get("source_control")
    source = source if isinstance(source, dict) else {}
    profile = receipt.get("capture_profile")
    profile = profile if isinstance(profile, dict) else {}
    record("source_start_sequence_attempt_count", receipt.get("source_start_sequence_attempt_count"), 1)
    record("source_start_command_count", receipt.get("source_start_command_count"), 1)
    record("source_start_attempted", source.get("source_start_attempted"), True)
    record("source_start_acknowledged", receipt.get("source_start_command_acknowledged"), True)
    record("valid_tx_start_commands_max", profile.get("valid_tx_start_commands_max"), 1)
    record("go_capture_command_count", receipt.get("capture_command_count"), 1)
    record("go_capture_started", receipt.get("capture_started"), True)
    record("go_write_not_pending", receipt.get("capture_go_write_pending"), False)
    record("valid_go_commands_max", profile.get("valid_go_commands_max"), 1)
    record("source_control_gate", receipt.get("source_control_gate", {}).get("result")
           if isinstance(receipt.get("source_control_gate"), dict) else None, "PASS")

    stop = source.get("stop")
    stop = stop if isinstance(stop, dict) else {}
    stop_ack = stop.get("stop_ack", "")
    stop_firmware = stop.get("final_firmware")
    stop_firmware = stop_firmware if isinstance(stop_firmware, dict) else {}
    record("source_natural_stop_method", source.get("stop_method"), "fixed-window-natural-completion")
    record("source_stop_ack_reports_natural_completion",
           isinstance(stop_ack, str) and "reason=rawburst-window-complete" in stop_ack, True)
    record("source_stop_ack_reports_radio_off",
           isinstance(stop_ack, str) and "radio=off" in stop_ack, True)
    record("source_final_firmware_radio_off", stop_firmware.get("radio"), "off")
    record("source_recovery_not_required", receipt.get("source_recovery_required"), False)

    before = receipt.get("pre_install_app_image_readback")
    before = before if isinstance(before, dict) else {}
    restoration = receipt.get("restoration")
    restoration = restoration if isinstance(restoration, dict) else {}
    record("original_image_readback_bytes", before.get("readback_bytes"), restoration.get("readback_bytes"))
    record("original_image_readback_sha256", before.get("readback_sha256"), restoration.get("readback_sha256"))
    record("restoration_hash_check", restoration.get("readback_sha256_check"), "PASS")
    record("restoration_write_verify", restoration.get("write_verify"), "PASS")
    record("restored_profile_verified", restoration.get("restored_profile_verified"), True)
    record("restore_not_required", receipt.get("restore_required"), False)

    final_status = receipt.get("final_safe_off_status")
    final_status = final_status if isinstance(final_status, dict) else {}
    for alias in ("A", "B", "C"):
        board = final_status.get(alias)
        board = board if isinstance(board, dict) else {}
        firmware = board.get("firmware")
        firmware = firmware if isinstance(firmware, dict) else {}
        record(f"final_{alias}_status", board.get("result"), "PASS")
        record(f"final_{alias}_radio_off_verified", board.get("radio_off_verified"), True)
        record(f"final_{alias}_firmware_radio_off", firmware.get("radio"), "off")
    record("all_devices_radio_off_verified", receipt.get("all_devices_radio_off_verified"), True)

    return {
        "result": "PASS" if all(item["result"] == "PASS" for item in assertions.values()) else "FAIL",
        "basis": (
            "Runner receipt assertions only; fields are reported by run-receipt.json and are not "
            "independently measured device or RF facts."
        ),
        "assertions": assertions,
    }


def audit_directory(directory: Path | str) -> dict[str, Any]:
    """Verify the frame and saved payload; never decode payload sample values."""
    root = Path(directory)
    if not root.is_dir():
        raise AuditError(f"not a directory: {root}")

    try:
        frame = (root / FRAME_NAME).read_bytes()
        saved_payload = (root / PAYLOAD_NAME).read_bytes()
        ready_bytes = (root / READY_NAME).read_bytes()
    except OSError as exc:
        raise AuditError(f"could not read required artifact: {exc}") from exc

    newline = frame.find(b"\n")
    if newline < 0:
        raise AuditError("frame has no complete RAW32DATA header line")
    header_line = frame[:newline]
    header_match = HEADER_RE.fullmatch(header_line)
    if not header_match:
        raise AuditError("frame header does not match RAW32DATA count/CRC/cycle format")
    count = int(header_match.group(1), 10)
    if not MIN_COUNT <= count <= MAX_COUNT:
        raise AuditError(f"frame count {count} is outside {MIN_COUNT}..{MAX_COUNT}")
    header_crc = header_match.group(2).decode("ascii").upper()
    capture_cycles = int(header_match.group(3), 10)
    command_to_start_cycles = int(header_match.group(4), 10)

    payload_start = newline + 1
    payload_end = payload_start + count * 4
    if len(frame) < payload_end:
        raise AuditError("frame payload is truncated")
    payload = frame[payload_start:payload_end]
    trailer_bytes = frame[payload_end:]
    try:
        trailer_line = _single_line(trailer_bytes, "frame trailer")
    except AuditError as exc:
        raise AuditError(f"invalid RAW32END framing: {exc}") from exc
    trailer_fields = _parse_key_values(trailer_line, "RAW32END", "frame trailer")
    if not trailer_fields.get("seq", "").isdigit():
        raise AuditError("frame trailer has no decimal sequence")
    nonce = trailer_fields.get("nonce", "")
    if not HEX8_RE.fullmatch(nonce):
        raise AuditError("frame trailer has no eight-digit hexadecimal nonce")

    ready_line = _single_line(ready_bytes, "READY artifact")
    ready_fields = _parse_key_values(ready_line, "RAW32READY", "READY artifact")
    sequence = trailer_fields["seq"]
    if ready_fields.get("seq") != sequence:
        raise AuditError("READY and RAW32END sequence identities differ")
    if ready_fields.get("nonce", "").upper() != nonce.upper():
        raise AuditError("READY and RAW32END nonce identities differ")
    if ready_fields.get("count") != str(count):
        raise AuditError("READY count does not match RAW32DATA header")

    payload_crc = zlib.crc32(payload) & 0xFFFFFFFF
    payload_crc_hex = f"{payload_crc:08X}"
    if payload_crc_hex != header_crc:
        raise AuditError("payload CRC32 does not match RAW32DATA header")
    if saved_payload != payload:
        raise AuditError("saved .raw32 payload does not exactly match frame payload bytes")

    checked_crc_fields: list[str] = []
    for key in CRC_DIAGNOSTIC_FIELDS:
        if key in trailer_fields:
            value = trailer_fields[key]
            if not HEX8_RE.fullmatch(value) or value.upper() != payload_crc_hex:
                raise AuditError(f"trailer {key} does not match payload CRC32")
            checked_crc_fields.append(key)

    frame_sha256 = _sha256(frame)
    payload_sha256 = _sha256(payload)
    ready_sha256 = _sha256(ready_bytes)
    receipt_assertions = _check_receipt_assertions(
        root,
        frame_sha256,
        payload_sha256,
        payload_crc_hex,
        len(payload),
        count,
        ready_sha256,
        sequence,
        nonce,
    )

    return {
        "byte_check_result": "PASS",
        "byte_checks": {
            "frame": {"bytes": len(frame), "sha256": frame_sha256},
            "header": {
                "count": count,
                "crc32": header_crc,
                "capture_cycles": capture_cycles,
                "command_to_start_cycles": command_to_start_cycles,
            },
            "payload": {
                "bytes": len(payload),
                "sha256": payload_sha256,
                "crc32": payload_crc_hex,
                "saved_file_equals_frame_payload": True,
            },
            "ready": {"sha256": ready_sha256, "sequence": sequence, "nonce": nonce.upper()},
            "trailer": {
                "sequence": sequence,
                "nonce": nonce.upper(),
                "payload_crc_fields_checked": checked_crc_fields,
            },
        },
        "receipt_assertions": receipt_assertions,
        "payload_interpretation": "none; payload words were not unpacked or interpreted",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Verify RAWBURST 0.1.9 snapshot frame and opaque payload bytes. "
            "Runner-reported device details are labeled separately as receipt assertions."
        )
    )
    parser.add_argument("directory", type=Path, help="directory containing the four snapshot artifacts")
    args = parser.parse_args(argv)
    try:
        result = audit_directory(args.directory)
    except AuditError as exc:
        result = {
            "byte_check_result": "FAIL",
            "failure": str(exc),
            "payload_interpretation": "none; payload words were not unpacked or interpreted",
        }
        print(json.dumps(result, indent=2, sort_keys=True))
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
