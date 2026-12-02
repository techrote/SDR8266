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
UINT32_MAX = 0xFFFFFFFF
ORIGINAL_BOARD_A_APP_BYTES = 284304
ORIGINAL_BOARD_A_APP_SHA256 = "9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE"

READY_FIELDS = (
    "seq", "nonce", "count", "prefill", "crc32", "lease_ms",
    "prefill_words", "prefill_mismatches",
)
END_FIELDS = (
    "seq", "nonce", "changed", "outside", "guard", "radio_off",
    "prefill", "prefill_words", "prefill_mismatches", "prefill_crc32",
    "source_pre_words", "source_pre_mismatches", "source_pre_first",
    "source_pre_crc32", "source_post_words", "source_post_mismatches",
    "source_post_first", "source_post_crc32", "saved_crc_before_off",
    "saved_crc_after_off", "saved_crc_stable", "tail_post_words",
    "tail_post_mismatches", "tail_post_first", "tail_post_crc32",
    "guard_post_words", "guard_post_mismatches", "guard_post_first",
    "guard_post_crc32",
)
READY_DECIMAL_FIELDS = ("seq", "count", "lease_ms", "prefill_words", "prefill_mismatches")
END_DECIMAL_FIELDS = (
    "seq", "changed", "outside", "guard", "radio_off", "prefill_words",
    "prefill_mismatches", "source_pre_words", "source_pre_mismatches",
    "source_post_words", "source_post_mismatches", "saved_crc_stable",
    "tail_post_words", "tail_post_mismatches", "guard_post_words",
    "guard_post_mismatches",
)
READY_HEX_WIDTHS = {"nonce": 8, "prefill": 3, "crc32": 8}
END_HEX_WIDTHS = {
    key: (3 if key == "prefill" else 8)
    for key in (
        "nonce", "prefill", "prefill_crc32", "source_pre_first",
        "source_pre_crc32", "source_post_first", "source_post_crc32",
        "saved_crc_before_off", "saved_crc_after_off", "tail_post_first",
        "tail_post_crc32", "guard_post_first", "guard_post_crc32",
    )
}

HEADER_RE = re.compile(
    rb"RAW32DATA ((?:0|[1-9][0-9]*)) ([0-9A-Fa-f]{8}) "
    rb"((?:0|[1-9][0-9]*)) ((?:0|[1-9][0-9]*))\r?"
)
KEY_RE = re.compile(r"[a-z][a-z0-9_]*\Z")
HEX8_RE = re.compile(r"[0-9A-Fa-f]{8}\Z")
HEX64_RE = re.compile(r"[0-9A-Fa-f]{64}\Z")
UINT32_RE = re.compile(r"(?:0|[1-9][0-9]*)\Z")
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


def _parse_key_values(
    line: bytes, marker: str, label: str, expected_fields: tuple[str, ...],
) -> dict[str, str]:
    try:
        text = line.decode("ascii")
    except UnicodeDecodeError as exc:
        raise AuditError(f"{label} is not ASCII") from exc
    tokens = text.split(" ")
    if not tokens or tokens[0] != marker or any(not token for token in tokens):
        raise AuditError(f"{label} does not start with {marker}")
    values: dict[str, str] = {}
    keys: list[str] = []
    for token in tokens[1:]:
        if token.count("=") != 1:
            raise AuditError(f"{label} has a malformed field")
        key, value = token.split("=", 1)
        if not KEY_RE.fullmatch(key) or not value:
            raise AuditError(f"{label} has an invalid field")
        if key in values:
            raise AuditError(f"{label} has duplicate fields")
        values[key] = value
        keys.append(key)
    if tuple(keys) != expected_fields:
        if len(set(keys)) != len(keys):
            raise AuditError(f"{label} has duplicate fields")
        if set(keys) == set(expected_fields):
            raise AuditError(f"{label} fields are out of protocol order")
        missing = [key for key in expected_fields if key not in values]
        extra = [key for key in keys if key not in expected_fields]
        raise AuditError(f"{label} fields differ from protocol (missing={missing}, extra={extra})")
    return values


def _validate_wire_values(
    fields: dict[str, str], decimal_fields: tuple[str, ...],
    hex_widths: dict[str, int], label: str,
) -> None:
    for key in decimal_fields:
        value = fields[key]
        if (len(value) > 10 or not UINT32_RE.fullmatch(value) or
                int(value, 10) > UINT32_MAX):
            raise AuditError(f"{label} field {key} is not a canonical uint32 decimal")
    for key, width in hex_widths.items():
        if len(value := fields[key]) != width or not re.fullmatch(r"[0-9A-Fa-f]+", value):
            raise AuditError(f"{label} field {key} is not {width}-digit hexadecimal")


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
        if isinstance(expected, bool):
            passed = type(observed) is bool and observed is expected
        elif isinstance(expected, int):
            passed = type(observed) is int and observed == expected
        elif isinstance(expected, str):
            passed = isinstance(observed, str) and observed == expected
        else:
            passed = type(observed) is type(expected) and observed == expected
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
    receipt_payload_crc = capture.get("payload_crc32")
    receipt_payload_crc = (receipt_payload_crc.upper() if isinstance(receipt_payload_crc, str)
                           and HEX8_RE.fullmatch(receipt_payload_crc) else None)
    record("payload_crc32_matches_receipt", receipt_payload_crc, payload_crc32)
    record("payload_bytes_match_receipt", capture.get("payload_bytes"), payload_bytes)
    record("count_matches_receipt", capture.get("count"), count)
    record("ready_sha256_matches_receipt", capture.get("ready_line_sha256"), ready_sha256)
    receipt_sequence = capture.get("sequence")
    if type(receipt_sequence) is int and 0 <= receipt_sequence <= UINT32_MAX:
        receipt_sequence_text = str(receipt_sequence)
    elif isinstance(receipt_sequence, str) and UINT32_RE.fullmatch(receipt_sequence):
        receipt_sequence_text = receipt_sequence
    else:
        receipt_sequence_text = None
    record("sequence_matches_receipt", receipt_sequence_text, sequence)
    receipt_nonce = capture.get("nonce")
    receipt_nonce_text = (receipt_nonce.upper() if isinstance(receipt_nonce, str)
                          and HEX8_RE.fullmatch(receipt_nonce) else None)
    record("nonce_matches_receipt", receipt_nonce_text, nonce.upper())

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
    stop_ack_fields: dict[str, str] = {}
    if isinstance(stop_ack, str):
        tokens = stop_ack.split(" ")
        if tokens and tokens[0] == "TX_STOPPED" and all(tokens):
            parsed: dict[str, str] = {}
            for token in tokens[1:]:
                if token.count("=") != 1:
                    parsed = {}
                    break
                key, value = token.split("=", 1)
                if not KEY_RE.fullmatch(key) or not value or key in parsed:
                    parsed = {}
                    break
                parsed[key] = value
            stop_ack_fields = parsed
    stop_firmware = stop.get("final_firmware")
    stop_firmware = stop_firmware if isinstance(stop_firmware, dict) else {}
    record("source_natural_stop_method", source.get("stop_method"), "fixed-window-natural-completion")
    record("source_stop_ack_reports_natural_completion",
           stop_ack_fields.get("reason"), "rawburst-window-complete")
    record("source_stop_ack_reports_radio_off", stop_ack_fields.get("radio"), "off")
    record("source_final_firmware_radio_off", stop_firmware.get("radio"), "off")
    record("source_recovery_not_required", receipt.get("source_recovery_required"), False)

    before = receipt.get("pre_install_app_image_readback")
    before = before if isinstance(before, dict) else {}
    restoration = receipt.get("restoration")
    restoration = restoration if isinstance(restoration, dict) else {}
    before_hash = before.get("readback_sha256")
    before_hash = before_hash.upper() if isinstance(before_hash, str) and HEX64_RE.fullmatch(before_hash) else None
    restored_hash = restoration.get("readback_sha256")
    restored_hash = restored_hash.upper() if isinstance(restored_hash, str) and HEX64_RE.fullmatch(restored_hash) else None
    record("pre_install_image_bytes_match_pinned_board_a", before.get("readback_bytes"), ORIGINAL_BOARD_A_APP_BYTES)
    record("pre_install_image_sha256_matches_pinned_board_a", before_hash, ORIGINAL_BOARD_A_APP_SHA256)
    record("restored_image_bytes_match_pinned_board_a", restoration.get("readback_bytes"), ORIGINAL_BOARD_A_APP_BYTES)
    record("restored_image_sha256_matches_pinned_board_a", restored_hash, ORIGINAL_BOARD_A_APP_SHA256)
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
    count_text = header_match.group(1).decode("ascii")
    if len(count_text) > 4:
        raise AuditError("RAW32DATA count is outside the supported range")
    count = int(count_text, 10)
    if not MIN_COUNT <= count <= MAX_COUNT:
        raise AuditError(f"frame count {count} is outside {MIN_COUNT}..{MAX_COUNT}")
    header_crc = header_match.group(2).decode("ascii").upper()
    cycle_fields = (header_match.group(3), header_match.group(4))
    if any(len(value) > 10 or int(value, 10) > UINT32_MAX for value in cycle_fields):
        raise AuditError("RAW32DATA cycle field is outside uint32 range")
    capture_cycles = int(cycle_fields[0], 10)
    command_to_start_cycles = int(cycle_fields[1], 10)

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
    trailer_fields = _parse_key_values(trailer_line, "RAW32END", "frame trailer", END_FIELDS)
    _validate_wire_values(trailer_fields, END_DECIMAL_FIELDS, END_HEX_WIDTHS, "frame trailer")
    nonce = trailer_fields.get("nonce", "")

    ready_line = _single_line(ready_bytes, "READY artifact")
    ready_fields = _parse_key_values(ready_line, "RAW32READY", "READY artifact", READY_FIELDS)
    _validate_wire_values(ready_fields, READY_DECIMAL_FIELDS, READY_HEX_WIDTHS, "READY artifact")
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
