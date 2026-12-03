"""Strict host parser for the RAWBURST 0.1.9 snapshot diagnostic protocol.

The parser keeps ordinary capture/transport integrity separate from the
post-capture source-window observations. A diagnostic mismatch is reported in
``snapshot_stability`` and never removes an otherwise well-framed payload.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Mapping
import zlib


MAX_SAMPLES = 2048
GUARD_WORDS = 16
UINT32_MAX = 0xFFFFFFFF
PREFILL_VALUES = {"5AA": 0x5AA, "A55": 0xA55}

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
LIFECYCLE_END_FIELDS = (
    "lifecycle_off_return_uptime_us",
    "life10_target_us", "life10_start_us", "life10_end_us", "life10_gate",
    "life10_prefix_start_us", "life10_prefix_end_us", "life10_prefix_words",
    "life10_prefix_mismatches", "life10_prefix_first", "life10_prefix_crc32",
    "life10_tail_start_us", "life10_tail_end_us", "life10_tail_words",
    "life10_tail_mismatches", "life10_tail_first", "life10_tail_crc32",
    "life10_guard_start_us", "life10_guard_end_us", "life10_guard_words",
    "life10_guard_mismatches", "life10_guard_first", "life10_guard_crc32",
    "life100_target_us", "life100_start_us", "life100_end_us", "life100_gate",
    "life100_prefix_start_us", "life100_prefix_end_us", "life100_prefix_words",
    "life100_prefix_mismatches", "life100_prefix_first", "life100_prefix_crc32",
    "life100_tail_start_us", "life100_tail_end_us", "life100_tail_words",
    "life100_tail_mismatches", "life100_tail_first", "life100_tail_crc32",
    "life100_guard_start_us", "life100_guard_end_us", "life100_guard_words",
    "life100_guard_mismatches", "life100_guard_first", "life100_guard_crc32",
    "lifecycle_gate",
)


class SnapshotProtocolError(ValueError):
    """Raised when framing or required protocol structure is invalid."""


@dataclass(frozen=True)
class GateResult:
    """A gate result with stable, machine-readable failure names."""

    result: str
    failures: tuple[str, ...]
    scope: str


@dataclass(frozen=True)
class ReadyRecord:
    sequence: int
    nonce: int
    count: int
    prefill: int
    crc32: int
    lease_ms: int
    prefill_words: int
    prefill_mismatches: int


@dataclass(frozen=True)
class DataHeader:
    count: int
    crc32: int
    capture_cycles: int
    command_to_start_cycles: int


@dataclass(frozen=True)
class SnapshotCapture:
    """Parsed capture. ``payload`` remains available when either gate fails."""

    ready: ReadyRecord
    data_header: DataHeader
    payload: bytes
    trailer: Mapping[str, int]
    acquisition_integrity: GateResult
    snapshot_stability: GateResult


def prefill_crc32(sequence: int, prefill: int) -> int:
    """Independent CRC-32 of the target's full 2048-word prefill pattern."""
    if not 0 <= sequence <= UINT32_MAX:
        raise ValueError("sequence must be an unsigned 32-bit integer")
    if prefill not in PREFILL_VALUES.values():
        raise ValueError("prefill must be 0x5AA or 0xA55")
    marker = (((prefill & 0x0FFF) << 20) |
              (0x00050000 ^ ((sequence & 0x0FFF) << 4)))
    crc = 0
    for index in range(MAX_SAMPLES):
        word = (marker ^ index) & UINT32_MAX
        crc = zlib.crc32(word.to_bytes(4, "little"), crc)
    return crc & UINT32_MAX


def _line_body(value: bytes | str, label: str) -> str:
    if isinstance(value, bytes):
        try:
            text = value.decode("ascii")
        except UnicodeDecodeError as exc:
            raise SnapshotProtocolError(f"{label} is not ASCII") from exc
    elif isinstance(value, str):
        text = value
    else:
        raise TypeError(f"{label} must be bytes or str")
    if text.endswith("\r\n"):
        body = text[:-2]
    elif text.endswith("\n"):
        body = text[:-1]
    else:
        raise SnapshotProtocolError(f"{label} is missing its line terminator")
    if "\r" in body or "\n" in body or not body:
        raise SnapshotProtocolError(f"{label} contains an invalid line")
    return body


def _uint_decimal(value: str, name: str, *, maximum: int = UINT32_MAX) -> int:
    if not re.fullmatch(r"(?:0|[1-9][0-9]*)", value):
        raise SnapshotProtocolError(f"{name} is not an unsigned decimal integer")
    parsed = int(value, 10)
    if parsed > maximum:
        raise SnapshotProtocolError(f"{name} is outside its allowed range")
    return parsed


def _hex_value(value: str, name: str, width: int) -> int:
    if not re.fullmatch(rf"[0-9A-Fa-f]{{{width}}}", value):
        raise SnapshotProtocolError(f"{name} is not exactly {width} hexadecimal digits")
    return int(value, 16)


def _fixed_fields(line: str, marker: str, expected: tuple[str, ...]) -> dict[str, str]:
    tokens = line.split(" ")
    if not tokens or tokens[0] != marker or any(not token for token in tokens):
        raise SnapshotProtocolError(f"malformed {marker} line")
    pairs = tokens[1:]
    keys: list[str] = []
    values: dict[str, str] = {}
    for pair in pairs:
        if pair.count("=") != 1:
            raise SnapshotProtocolError(f"malformed field in {marker} line")
        key, value = pair.split("=", 1)
        if not re.fullmatch(r"[a-z][a-z0-9_]*", key) or not value:
            raise SnapshotProtocolError(f"malformed field in {marker} line")
        if key in values:
            raise SnapshotProtocolError(f"duplicate {key} field in {marker} line")
        keys.append(key)
        values[key] = value
    if tuple(keys) != expected:
        missing = [key for key in expected if key not in values]
        extra = [key for key in keys if key not in expected]
        if missing or extra:
            raise SnapshotProtocolError(
                f"{marker} fields differ from the snapshot protocol "
                f"(missing={missing}, extra={extra})"
            )
        raise SnapshotProtocolError(f"{marker} fields are out of protocol order")
    return values


def _expected_count(value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 2 <= value <= MAX_SAMPLES:
        raise ValueError(f"expected count must be an integer from 2 through {MAX_SAMPLES}")
    return value


def _expected_nonce(value: int | str) -> int:
    if isinstance(value, bool):
        raise ValueError("expected nonce must be a 32-bit integer or eight hex digits")
    if isinstance(value, int):
        if 0 <= value <= UINT32_MAX:
            return value
    elif isinstance(value, str) and re.fullmatch(r"[0-9A-Fa-f]{8}", value):
        return int(value, 16)
    raise ValueError("expected nonce must be a 32-bit integer or eight hex digits")


def _expected_prefill(value: int | str) -> int:
    if isinstance(value, str):
        normalized = value.upper()
        if normalized in PREFILL_VALUES:
            return PREFILL_VALUES[normalized]
    elif not isinstance(value, bool) and value in PREFILL_VALUES.values():
        return value
    raise ValueError("expected prefill must be 5AA or A55")


def parse_ready_line(
    line: bytes | str,
    *,
    requested_count: int,
    requested_nonce: int | str,
    requested_prefill: int | str,
) -> ReadyRecord:
    """Validate a RAW32READY line against the host's PREPARE request.

    The target prefills the entire 2048-word region even when only a prefix is
    requested. Its CRC is recomputed independently here before the GO token is
    accepted.
    """
    count = _expected_count(requested_count)
    nonce = _expected_nonce(requested_nonce)
    prefill = _expected_prefill(requested_prefill)
    body = _line_body(line, "RAW32READY")
    fields = _fixed_fields(body, "RAW32READY", READY_FIELDS)
    record = ReadyRecord(
        sequence=_uint_decimal(fields["seq"], "seq"),
        nonce=_hex_value(fields["nonce"], "nonce", 8),
        count=_uint_decimal(fields["count"], "count", maximum=MAX_SAMPLES),
        prefill=_hex_value(fields["prefill"], "prefill", 3),
        crc32=_hex_value(fields["crc32"], "crc32", 8),
        lease_ms=_uint_decimal(fields["lease_ms"], "lease_ms"),
        prefill_words=_uint_decimal(fields["prefill_words"], "prefill_words"),
        prefill_mismatches=_uint_decimal(fields["prefill_mismatches"], "prefill_mismatches"),
    )
    failures: list[str] = []
    if not 1 <= record.sequence <= UINT32_MAX:
        failures.append("ready_sequence_invalid")
    if record.nonce != nonce:
        failures.append("ready_nonce_mismatch")
    if record.count != count:
        failures.append("ready_count_mismatch")
    if record.prefill != prefill:
        failures.append("ready_prefill_mismatch")
    if record.prefill not in PREFILL_VALUES.values():
        failures.append("ready_prefill_unsupported")
    if record.lease_ms != 1500:
        failures.append("ready_lease_mismatch")
    if record.prefill_words != MAX_SAMPLES:
        failures.append("ready_prefill_word_count_mismatch")
    if record.prefill_mismatches != 0:
        failures.append("ready_prefill_readback_mismatch")
    if (record.prefill in PREFILL_VALUES.values() and
            record.crc32 != prefill_crc32(record.sequence, record.prefill)):
        failures.append("ready_prefill_crc_mismatch")
    if failures:
        raise SnapshotProtocolError("RAW32READY failed validation: " + ", ".join(failures))
    return record


def _parse_data_header(line: bytes) -> DataHeader:
    try:
        text = line.decode("ascii")
    except UnicodeDecodeError as exc:
        raise SnapshotProtocolError("RAW32DATA header is not ASCII") from exc
    tokens = text.split(" ")
    if len(tokens) != 5 or tokens[0] != "RAW32DATA" or any(not token for token in tokens):
        raise SnapshotProtocolError("RAW32DATA header must contain exactly five fields")
    return DataHeader(
        count=_uint_decimal(tokens[1], "RAW32DATA count", maximum=MAX_SAMPLES),
        crc32=_hex_value(tokens[2], "RAW32DATA crc32", 8),
        capture_cycles=_uint_decimal(tokens[3], "capture_cycles"),
        command_to_start_cycles=_uint_decimal(tokens[4], "command_to_start_cycles"),
    )


def _parse_end_line(line: bytes, *, extra_fields: tuple[str, ...] = ()) -> dict[str, int]:
    body = _line_body(line, "RAW32END")
    if extra_fields not in ((), LIFECYCLE_END_FIELDS):
        raise ValueError("unsupported RAW32END extension schema")
    fields = _fixed_fields(body, "RAW32END", END_FIELDS + extra_fields)
    parsed: dict[str, int] = {}
    hex_fields = {
        "nonce", "prefill", "prefill_crc32", "source_pre_first",
        "source_pre_crc32", "source_post_first", "source_post_crc32",
        "saved_crc_before_off", "saved_crc_after_off", "tail_post_first",
        "tail_post_crc32", "guard_post_first", "guard_post_crc32",
    }
    for key, value in fields.items():
        if key in hex_fields or key.endswith("_crc32") or key.endswith("_first"):
            width = 3 if key == "prefill" else 8
            parsed[key] = _hex_value(value, key, width)
        else:
            parsed[key] = _uint_decimal(value, key)
    return parsed


def _take_line(data: bytes, label: str) -> tuple[bytes, bytes]:
    newline = data.find(b"\n")
    if newline < 0:
        raise SnapshotProtocolError(f"{label} is missing its line terminator")
    line = data[:newline + 1]
    if line.endswith(b"\r\n"):
        body = line[:-2]
    else:
        body = line[:-1]
    if b"\r" in body or b"\n" in body:
        raise SnapshotProtocolError(f"{label} contains an invalid line")
    return body, data[newline + 1:]


def _prefill_word(sequence: int, prefill: int, index: int) -> int:
    marker = (((prefill & 0x0FFF) << 20) |
              (0x00050000 ^ ((sequence & 0x0FFF) << 4)))
    return (marker ^ index) & UINT32_MAX


def _expected_words_crc(words: list[int]) -> int:
    crc = 0
    for word in words:
        crc = zlib.crc32((word & UINT32_MAX).to_bytes(4, "little"), crc)
    return crc & UINT32_MAX


def _first_index_failure(
    fields: Mapping[str, int], prefix: str, *, words: int, absolute_start: int = 0,
) -> bool:
    mismatches = fields[f"{prefix}_mismatches"]
    first = fields[f"{prefix}_first"]
    if fields[f"{prefix}_words"] != words or mismatches > words:
        return True
    if mismatches == 0:
        return first != UINT32_MAX
    return not absolute_start <= first < absolute_start + words


def _snapshot_gate(fields: Mapping[str, int], payload_crc32: int,
                   sequence: int, prefill: int, count: int) -> GateResult:
    failures: list[str] = []
    for prefix in ("source_pre", "source_post"):
        if _first_index_failure(fields, prefix, words=count):
            failures.append(f"{prefix}_scan_shape_invalid")
        if fields[f"{prefix}_mismatches"] != 0:
            failures.append(f"{prefix}_mismatch")
    if fields["saved_crc_stable"] not in {0, 1}:
        failures.append("saved_crc_stable_invalid")
    crc_equal = fields["saved_crc_before_off"] == fields["saved_crc_after_off"]
    if bool(fields["saved_crc_stable"]) != crc_equal:
        failures.append("saved_crc_stability_flag_inconsistent")
    if not crc_equal:
        failures.append("saved_crc_changed_across_radio_off")
    if fields["saved_crc_after_off"] != payload_crc32:
        failures.append("saved_crc_after_off_differs_from_payload")
    if (fields["source_pre_mismatches"] == 0 and
            fields["source_pre_crc32"] != payload_crc32):
        failures.append("source_pre_crc_inconsistent_with_saved_payload")
    if (fields["source_post_mismatches"] == 0 and
            fields["source_post_crc32"] != fields["saved_crc_after_off"]):
        failures.append("source_post_crc_inconsistent_with_saved_copy")

    tail_words = MAX_SAMPLES - count
    if _first_index_failure(fields, "tail_post", words=tail_words,
                            absolute_start=count):
        failures.append("tail_scan_shape_invalid")
    if fields["tail_post_mismatches"] != 0:
        failures.append("tail_post_mismatch")
    expected_tail_crc = _expected_words_crc([
        _prefill_word(sequence, prefill, index)
        for index in range(count, MAX_SAMPLES)
    ])
    if fields["tail_post_mismatches"] == 0 and fields["tail_post_crc32"] != expected_tail_crc:
        failures.append("tail_post_crc_inconsistent_with_prefill")

    if _first_index_failure(fields, "guard_post", words=GUARD_WORDS):
        failures.append("guard_post_scan_shape_invalid")
    if fields["guard_post_mismatches"] != 0:
        failures.append("guard_post_mismatch")
    expected_guard_crc = _expected_words_crc([
        (0xCAFE0000 ^ sequence ^ index) & UINT32_MAX
        for index in range(GUARD_WORDS)
    ])
    if fields["guard_post_mismatches"] == 0 and fields["guard_post_crc32"] != expected_guard_crc:
        failures.append("guard_post_crc_inconsistent_with_guard")
    return GateResult(
        result="FAIL" if failures else "PASS",
        failures=tuple(dict.fromkeys(failures)),
        scope=("Observed value-by-value comparisons and CRC32 checks at the target's "
               "pre-off and post-off read points; does not rule out CRC collisions "
               "or transient changes that revert."),
    )


def parse_capture_frame(
    frame: bytes,
    ready: ReadyRecord,
    *,
    go_sequence: int,
    go_nonce: int | str,
    expected_count: int,
    extra_end_fields: tuple[str, ...] = (),
) -> SnapshotCapture:
    """Parse one exact ``RAW32DATA`` + payload + ``RAW32END`` transfer.

    ``frame`` starts at the RAW32DATA line and includes its newline, exactly
    ``count * 4`` payload bytes, and one newline-terminated RAW32END line. The
    PREPARE/GO tuple is cross-checked against ``ready`` and the explicit GO
    arguments before the transfer is accepted. ``extra_end_fields`` selects
    only the separately qualified lifecycle trailer schema; the default keeps
    the original snapshot.1 trailer exact and unchanged.
    """
    if not isinstance(frame, bytes):
        raise TypeError("frame must be bytes")
    count_requested = _expected_count(expected_count)
    nonce_requested = _expected_nonce(go_nonce)
    if isinstance(go_sequence, bool) or not isinstance(go_sequence, int) or not 1 <= go_sequence <= UINT32_MAX:
        raise ValueError("GO sequence must be an unsigned nonzero 32-bit integer")
    if ready.count != count_requested:
        raise SnapshotProtocolError("requested capture count differs from RAW32READY")
    if ready.sequence != go_sequence or ready.nonce != nonce_requested:
        raise SnapshotProtocolError("GO sequence/nonce differs from RAW32READY")

    header_line, remainder = _take_line(frame, "RAW32DATA header")
    header = _parse_data_header(header_line)
    if not 2 <= header.count <= MAX_SAMPLES:
        raise SnapshotProtocolError("RAW32DATA count is outside 2..2048")
    payload_bytes = header.count * 4
    if len(remainder) < payload_bytes:
        raise SnapshotProtocolError(
            f"truncated RAW32 payload: got {len(remainder)} bytes after header, "
            f"need {payload_bytes}"
        )
    payload = remainder[:payload_bytes]
    trailer_wire = remainder[payload_bytes:]
    _trailer_body, after_trailer = _take_line(trailer_wire, "RAW32END")
    if after_trailer:
        raise SnapshotProtocolError("extra bytes follow RAW32END")
    # Reattach one newline for the shared line validator; _take_line has
    # already established the exact terminator and isolated one line.
    trailer_line = _trailer_body + b"\n"
    trailer = _parse_end_line(trailer_line, extra_fields=extra_end_fields)
    payload_crc = zlib.crc32(payload) & UINT32_MAX

    acquisition_failures: list[str] = []
    if header.count != count_requested:
        acquisition_failures.append("sample_count_mismatch")
    if header.capture_cycles == 0:
        acquisition_failures.append("capture_counter_invalid")
    if header.command_to_start_cycles == 0:
        acquisition_failures.append("command_to_start_counter_invalid")
    if payload_crc != header.crc32:
        acquisition_failures.append("payload_crc_mismatch")
    if trailer["seq"] != ready.sequence:
        acquisition_failures.append("trailer_sequence_mismatch")
    if trailer["nonce"] != ready.nonce:
        acquisition_failures.append("trailer_nonce_mismatch")
    if trailer["prefill"] != ready.prefill:
        acquisition_failures.append("trailer_prefill_mismatch")
    if trailer["changed"] != header.count:
        acquisition_failures.append("changed_count_mismatch")
    if trailer["outside"] != 0:
        acquisition_failures.append("outside_buffer_nonzero")
    if trailer["guard"] != 0:
        acquisition_failures.append("capture_guard_nonzero")
    if trailer["radio_off"] != 1:
        acquisition_failures.append("radio_off_unverified")
    if trailer["prefill_words"] != MAX_SAMPLES:
        acquisition_failures.append("prefill_readback_word_count_mismatch")
    if trailer["prefill_mismatches"] != 0:
        acquisition_failures.append("prefill_readback_mismatch")
    if trailer["prefill_crc32"] != ready.crc32:
        acquisition_failures.append("prefill_crc_mismatch")

    snapshot = _snapshot_gate(trailer, payload_crc, ready.sequence, ready.prefill,
                              header.count)
    return SnapshotCapture(
        ready=ready,
        data_header=header,
        payload=payload,
        trailer=trailer,
        acquisition_integrity=GateResult(
            result="FAIL" if acquisition_failures else "PASS",
            failures=tuple(acquisition_failures),
            scope=("Exact RAW32 framing, requested count, payload CRC, PREPARE/GO "
                   "identity, target count/overrun/guard/prefill and radio-off "
                   "fields. These are transport/acquisition gates only."),
        ),
        snapshot_stability=snapshot,
    )
