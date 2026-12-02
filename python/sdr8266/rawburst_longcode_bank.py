"""Strict host protocol for the 100 ms long-code ESP8266 RAW32 bank."""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import struct
import time
import zlib
from pathlib import Path
from typing import Any, Callable

from . import rawburst_capture as rawburst
from .rawburst018 import _expected_prefill_crc32
from .serialbench import validate_candidate_fingerprint

BANK_ROWS = 32
BANK_SAMPLES = 64
BANK_FIRST_US = 1_000
BANK_PERIOD_US = 100_000
BANK_METADATA_BYTES = BANK_ROWS * 16
BANK_SYNC_METADATA_BYTES = BANK_ROWS * 20
BANK_PAYLOAD_BYTES = BANK_ROWS * BANK_SAMPLES * 4
BANK_PREFILL = "5AA"
BANK_PREFILL_WORDS = 2_048
BANK_READY_LEASE_MS = 1_500
MAX_HOST_READY_TO_GO_MS = 500
MAX_ROW_LATENESS_US = 1_000
ROW_STATUS_OK = ((BANK_SAMPLES + 1) << 16) | BANK_SAMPLES
ROW_METADATA = struct.Struct("<IIII")
ROW_SYNC_METADATA = struct.Struct("<IIIII")
U32_MAX = 0xFFFFFFFF

_READY_FIELDS = frozenset({
    "nonce", "first_seq", "rows", "samples", "prefill", "prefill_words",
    "prefill_mismatches", "prefill_crc32", "lease_ms",
})
_START_FIELDS = frozenset({
    "nonce", "first_seq", "rows", "samples", "first_us", "period_us",
})
_DATA_FIELDS = frozenset({
    "rows", "samples", "metadata_bytes", "payload_bytes", "metadata_crc32",
    "payload_crc32", "first_seq", "prefill",
})
_END_FIELDS = frozenset({
    "rows", "changed", "outside", "guard", "radio_off", "prefill_words",
    "prefill_mismatches", "prefill_crc32", "acquisition_us",
    "max_lateness_us", "missed_deadlines", "lease_ok",
})
_SYNC_END_FIELDS = _END_FIELDS | {"epoch_us"}
_HEX8 = re.compile(r"[0-9A-F]{8}\Z")
_NONCE = re.compile(r"[0-9A-F]{8}\Z")


def _strict_fields(line: bytes, prefix: bytes,
                   expected: frozenset[str]) -> dict[str, str]:
    if not line.startswith(prefix):
        raise ValueError(f"expected {prefix.decode('ascii').strip()} line")
    try:
        text = line.decode("ascii").rstrip("\r\n")
    except UnicodeDecodeError as exc:
        raise ValueError("bank control line is not ASCII") from exc
    tokens = text.split()
    if not tokens or tokens[0] != prefix.decode("ascii").strip():
        raise ValueError("bank control marker is malformed")
    result: dict[str, str] = {}
    for token in tokens[1:]:
        if token.count("=") != 1:
            raise ValueError("bank control field is malformed")
        key, value = token.split("=", 1)
        if not key or not value or key in result:
            raise ValueError("bank control field is empty or duplicated")
        result[key] = value
    if frozenset(result) != expected:
        raise ValueError("bank control fields differ from the frozen protocol schema")
    return result


def _uint(fields: dict[str, str], name: str, *, maximum: int = U32_MAX) -> int:
    value = fields[name]
    if not re.fullmatch(r"(?:0|[1-9][0-9]*)", value):
        raise ValueError(f"bank {name} must be canonical unsigned decimal")
    number = int(value, 10)
    if number > maximum:
        raise ValueError(f"bank {name} exceeds its unsigned field")
    return number


def _crc32_field(fields: dict[str, str], name: str) -> int:
    value = fields[name]
    if not _HEX8.fullmatch(value):
        raise ValueError(f"bank {name} must be eight uppercase hexadecimal digits")
    return int(value, 16)


def _write_full_line(ser: Any, data: bytes) -> None:
    written = ser.write(data)
    if written != len(data):
        raise IOError(f"short bank command write ({written!r} of {len(data)} bytes)")
    ser.flush()


def _read_result_line(ser: Any, timeout_s: float,
                      expected_prefix: bytes) -> bytes:
    line = rawburst._read_result_line(
        ser, time.monotonic() + timeout_s, (expected_prefix, b"ERR "))
    if line.startswith(b"ERR "):
        raise RuntimeError(line.decode("ascii", errors="replace"))
    return line


class _TruncatedBankSection(TimeoutError):
    def __init__(self, section: str, expected: int, partial: bytes) -> None:
        self.section = section
        self.expected = expected
        self.partial = partial
        super().__init__(
            f"truncated RAW32 bank {section}: received {len(partial)} of {expected} bytes")


def _read_bank_section(ser: Any, count: int, deadline: float,
                       section: str) -> bytes:
    data = bytearray()
    while len(data) < count and time.monotonic() < deadline:
        piece = ser.read(min(count - len(data), 1024))
        if piece:
            data.extend(piece)
        else:
            time.sleep(0.001)
    if len(data) != count:
        raise _TruncatedBankSection(section, count, bytes(data))
    return bytes(data)


def _validate_info(info: dict[str, Any], *, baud: int) -> dict[str, Any]:
    rawburst._validate_serial_baud(baud)
    version = info.get("version")
    profiles = {
        "BANK32-0.1.2": (BANK_PERIOD_US, True, BANK_SYNC_METADATA_BYTES),
    }
    if version not in profiles:
        raise RuntimeError("INFO does not identify a supported RAW32 bank runtime")
    period_us, time_sync, metadata_bytes = profiles[version]
    if (info.get("firmware") != "sdr8266-rawburst" or
            info.get("chip") != "ESP8266EX" or
            info.get("flash_bytes") != 4_194_304 or
            info.get("cpu_mhz") != 80 or
            info.get("serial_baud") != baud or
            info.get("serial_format") != "8N1" or
            info.get("map_safe") is not True or
            not isinstance(info.get("heap_free"), int) or
            info.get("heap_free") < 2_500 or
            info.get("rx_pll_offset_units") != 0 or
            info.get("rx_pll_offset_readback_available") is not False or
            info.get("encoding") != "CAP20-LSB20-S10" or
            info.get("raw32_capable") is not True or
            info.get("raw32_encoding") != rawburst.RAW32_ENCODING or
            info.get("max_samples") != BANK_PREFILL_WORDS):
        raise RuntimeError("INFO does not identify the centered RAW32 ESP8266 bank receiver")
    expected_bank_fields = {
        "raw32_bank_capable": True,
        "raw32_bank_rows": BANK_ROWS,
        "raw32_bank_samples_per_row": BANK_SAMPLES,
        "raw32_bank_first_us": BANK_FIRST_US,
        "raw32_bank_period_us": period_us,
        "raw32_bank_metadata_bytes": metadata_bytes,
    }
    if any(info.get(key) != expected for key, expected in expected_bank_fields.items()):
        raise RuntimeError("INFO does not advertise the exact 32x64 bank profile")
    if time_sync and info.get("raw32_bank_time_sync") is not True:
        raise RuntimeError("BANK32-0.1.2 does not advertise binary CPU clock sync")
    if info.get("raw32_bank_longcode_profile") is not True:
        raise RuntimeError("INFO does not advertise the BANK32-0.1.2 long-code profile")
    return {"version": version, "period_us": period_us, "time_sync": time_sync,
            "longcode_profile": True, "metadata_bytes": metadata_bytes}
def _parse_ready(line: bytes, nonce: str) -> dict[str, Any]:
    fields = _strict_fields(line, b"BANKREADY ", _READY_FIELDS)
    if not _NONCE.fullmatch(fields["nonce"]) or fields["nonce"] != nonce:
        raise ValueError("BANKREADY nonce differs from the request")
    if not _HEX8.fullmatch(fields["prefill_crc32"]):
        raise ValueError("BANKREADY prefill CRC must be uppercase hexadecimal")
    ready = {
        "nonce": fields["nonce"],
        "first_seq": _uint(fields, "first_seq"),
        "rows": _uint(fields, "rows", maximum=BANK_ROWS),
        "samples": _uint(fields, "samples", maximum=BANK_SAMPLES),
        "prefill": fields["prefill"],
        "prefill_words": _uint(fields, "prefill_words", maximum=BANK_PREFILL_WORDS),
        "prefill_mismatches": _uint(fields, "prefill_mismatches", maximum=BANK_PREFILL_WORDS),
        "prefill_crc32": fields["prefill_crc32"],
        "lease_ms": _uint(fields, "lease_ms", maximum=60_000),
    }
    if (ready["first_seq"] == 0 or ready["rows"] != BANK_ROWS or
            ready["samples"] != BANK_SAMPLES or ready["prefill"] != BANK_PREFILL or
            ready["prefill_words"] != BANK_PREFILL_WORDS or
            ready["prefill_mismatches"] != 0 or
            ready["lease_ms"] != BANK_READY_LEASE_MS):
        raise RuntimeError("BANKREADY does not match the fixed bank, prefill, or lease profile")
    expected_crc = _expected_prefill_crc32(
        BANK_PREFILL, BANK_PREFILL_WORDS, ready["first_seq"])
    if int(ready["prefill_crc32"], 16) != expected_crc:
        raise RuntimeError("BANKREADY 2048-word prefill CRC differs from the host marker model")
    return ready


def _parse_start(line: bytes, nonce: str, ready: dict[str, Any], *,
                 period_us: int) -> dict[str, Any]:
    fields = _strict_fields(line, b"BANKSTART ", _START_FIELDS)
    if not _NONCE.fullmatch(fields["nonce"]) or fields["nonce"] != nonce:
        raise ValueError("BANKSTART nonce differs from the request")
    start = {name: _uint(fields, name) for name in (
        "first_seq", "rows", "samples", "first_us", "period_us")}
    if (start["first_seq"] != ready["first_seq"] or
            start["rows"] != BANK_ROWS or start["samples"] != BANK_SAMPLES or
            start["first_us"] != BANK_FIRST_US or
            start["period_us"] != period_us):
        raise RuntimeError("BANKSTART differs from the validated BANKREADY schedule")
    start["nonce"] = fields["nonce"]
    return start


def _parse_data(line: bytes, ready: dict[str, Any], *,
                metadata_bytes: int = BANK_METADATA_BYTES) -> dict[str, Any]:
    fields = _strict_fields(line, b"BANKDATA ", _DATA_FIELDS)
    result = {
        "rows": _uint(fields, "rows", maximum=BANK_ROWS),
        "samples": _uint(fields, "samples", maximum=BANK_SAMPLES),
        "metadata_bytes": _uint(fields, "metadata_bytes", maximum=BANK_SYNC_METADATA_BYTES),
        "payload_bytes": _uint(fields, "payload_bytes", maximum=BANK_PAYLOAD_BYTES),
        "metadata_crc32": _crc32_field(fields, "metadata_crc32"),
        "payload_crc32": _crc32_field(fields, "payload_crc32"),
        "first_seq": _uint(fields, "first_seq"),
        "prefill": fields["prefill"],
    }
    if (result["rows"] != BANK_ROWS or result["samples"] != BANK_SAMPLES or
            result["metadata_bytes"] != metadata_bytes or
            result["payload_bytes"] != BANK_PAYLOAD_BYTES or
            result["first_seq"] != ready["first_seq"] or
            result["prefill"] != BANK_PREFILL):
        raise RuntimeError("BANKDATA does not match the prepared bank profile")
    return result


def _sequence(first_seq: int, row: int) -> int:
    sequence = (first_seq + row) & U32_MAX
    return sequence or 1


def _row_marker(sequence: int, index: int) -> int:
    return ((int(BANK_PREFILL, 16) << 20) |
            (0x00050000 ^ ((sequence & 0xFFF) << 4))) ^ index


def _parse_metadata(metadata: bytes, *,
                    period_us: int = BANK_PERIOD_US,
                    time_sync: bool = False) -> tuple[list[dict[str, int]], int]:
    metadata_layout = ROW_SYNC_METADATA if time_sync else ROW_METADATA
    expected_bytes = BANK_SYNC_METADATA_BYTES if time_sync else BANK_METADATA_BYTES
    if len(metadata) != expected_bytes:
        raise ValueError("RAW32 bank metadata length differs from the fixed profile")
    rows: list[dict[str, int]] = []
    max_lateness = 0
    previous_start: int | None = None
    for row in range(BANK_ROWS):
        values = metadata_layout.unpack_from(metadata, row * metadata_layout.size)
        if time_sync:
            start_us, capture_end_us, elapsed_cycles, status_word, changed = values
        else:
            start_us, elapsed_cycles, status_word, changed = values
            capture_end_us = None
        expected_us = BANK_FIRST_US + row * period_us
        lateness = start_us - expected_us
        if start_us > U32_MAX or elapsed_cycles == 0:
            raise ValueError(f"bank row {row} has an invalid timestamp or duration")
        if capture_end_us is not None and not (
                start_us <= capture_end_us <= U32_MAX and capture_end_us - start_us < 100_000):
            raise ValueError(f"bank row {row} capture-end timestamp is invalid")
        if lateness < 0:
            raise RuntimeError(f"bank row {row} started before its scheduled CPU offset")
        if previous_start is not None and start_us <= previous_start:
            raise ValueError("bank row start_us values are not strictly increasing")
        if status_word != ROW_STATUS_OK:
            raise RuntimeError(f"bank row {row} status word is not the exact count=64 success value")
        if changed != BANK_SAMPLES:
            raise RuntimeError(f"bank row {row} changed count is not exactly 64")
        if lateness > MAX_ROW_LATENESS_US:
            raise RuntimeError(f"bank row {row} is more than 1000 us late against its CPU schedule")
        parsed_row = {
            "row": row,
            "start_us": start_us,
            "expected_start_us": expected_us,
            "lateness_us": lateness,
            "elapsed_cycles": elapsed_cycles,
            "status_word": status_word,
            "changed": changed,
        }
        if capture_end_us is not None:
            parsed_row["capture_end_us"] = capture_end_us
        rows.append(parsed_row)
        max_lateness = max(max_lateness, lateness)
        previous_start = start_us

    return rows, max_lateness


def _validate_payload_markers(payload: bytes, first_seq: int) -> list[int]:
    mismatches: list[int] = []
    for row in range(BANK_ROWS):
        base = row * BANK_SAMPLES * 4
        marker_changes = 0
        sequence = _sequence(first_seq, row)
        for index in range(BANK_SAMPLES):
            (word,) = struct.unpack_from("<I", payload, base + index * 4)
            marker_changes += word != _row_marker(sequence, index)
        if marker_changes != BANK_SAMPLES:
            mismatches.append(row)
    return mismatches


def _parse_end(line: bytes, rows: list[dict[str, int]], max_lateness: int,
               ready: dict[str, Any], *, time_sync: bool = False) -> dict[str, int]:
    expected_fields = _SYNC_END_FIELDS if time_sync else _END_FIELDS
    fields = _strict_fields(line, b"BANKEND ", expected_fields)
    end = {name: _uint(fields, name) for name in _END_FIELDS
           if name != "prefill_crc32"}
    end["prefill_crc32"] = _crc32_field(fields, "prefill_crc32")
    if time_sync:
        end["epoch_us"] = _crc32_field(fields, "epoch_us")
    if (end["rows"] != BANK_ROWS or end["changed"] != BANK_ROWS * BANK_SAMPLES or
            end["outside"] != 0 or end["guard"] != 0 or end["radio_off"] != 1 or
            end["prefill_words"] != BANK_PREFILL_WORDS or
            end["prefill_mismatches"] != 0 or end["missed_deadlines"] != 0 or
            end["lease_ok"] != 1 or
            end["prefill_crc32"] != int(ready["prefill_crc32"], 16)):
        raise RuntimeError("BANKEND acquisition, lease, guard, or radio-off gate failed")
    if (end["acquisition_us"] <= rows[-1]["start_us"] or
            end["acquisition_us"] >= 8_000_000):
        raise RuntimeError("BANKEND acquisition duration is outside the active receiver lease")
    # Firmware measures lateness when its wait loop reaches the scheduled row.
    # The row metadata timestamp is taken later, after guard/register setup and
    # immediately before the capture pulse. These CPU-local checkpoints are not
    # equal by definition: the later metadata timestamp must be at least as
    # late, and both independently remain inside the same fixed 1 ms bound.
    if end["max_lateness_us"] > MAX_ROW_LATENESS_US:
        raise RuntimeError(
            f"BANKEND firmware schedule lateness {end['max_lateness_us']} us "
            f"exceeds the fixed {MAX_ROW_LATENESS_US} us bound")
    if end["max_lateness_us"] > max_lateness:
        raise RuntimeError(
            f"BANKEND firmware lateness {end['max_lateness_us']} us exceeds "
            f"later row-metadata start lateness {max_lateness} us")
    end["metadata_start_lateness_us_max"] = max_lateness
    if any(row["changed"] != BANK_SAMPLES for row in rows):
        raise RuntimeError("BANKEND total changed count conflicts with row metadata")
    return end


def _read_info(ser: Any) -> dict[str, Any]:
    return rawburst._request_rawburst_info(ser)


def _verify_off(info: dict[str, Any]) -> None:
    if info.get("radio") != "off":
        raise RuntimeError("final INFO does not independently verify receiver radio=off")
    for key in ("raw32_bank_armed", "capture_armed", "armed"):
        if key in info and info[key] is not False:
            raise RuntimeError(f"final INFO reports {key} is not false")


def _recover(ser: Any, *, receiver_validated: bool, bank_go_attempted: bool,
            baud: int) -> dict[str, Any]:
    recovery: dict[str, Any] = {"bank_abort_attempted": False}
    if not receiver_validated:
        recovery["attempted"] = False
        recovery["reason"] = "receiver identity/profile was not validated; no command sent"
        recovery["radio_off_verified"] = False
        return recovery
    recovery["attempted"] = True
    if bank_go_attempted:
        try:
            _write_full_line(ser, b"\n")
            _write_full_line(ser, b"BANK ABORT\n")
            recovery["bank_abort_attempted"] = True
            abort_line = rawburst._read_result_line(
                ser, time.monotonic() + 2.5,
                (b"ERR BANK aborted ", b"ERR BANK no-active-bank "))
            text = abort_line.decode("ascii")
            fields = text.split()
            if fields[:2] == ["ERR", "BANK"] and len(fields) >= 3:
                values: dict[str, str] = {}
                for token in fields[3:]:
                    if token.count("=") != 1:
                        raise ValueError("malformed BANK ABORT response field")
                    key, value = token.split("=", 1)
                    if key in values:
                        raise ValueError("duplicate BANK ABORT response field")
                    values[key] = value
                if fields[2] == "aborted":
                    if set(values) != {"row", "radio_off"}:
                        raise ValueError("BANK aborted response fields differ from schema")
                    _uint(values, "row", maximum=BANK_ROWS)
                elif fields[2] == "no-active-bank":
                    if set(values) != {"radio_off"}:
                        raise ValueError("BANK no-active-bank response fields differ from schema")
                else:
                    raise ValueError("unknown BANK ABORT response")
                if values["radio_off"] not in {"0", "1"}:
                    raise ValueError("BANK ABORT radio_off must be 0 or 1")
                recovery["abort_ack"] = text
                recovery["abort_radio_off_reported"] = values["radio_off"] == "1"
        except Exception as exc:
            recovery["bank_abort_error"] = f"{type(exc).__name__}: {exc}"
    try:
        # A failed abort write can leave a partial command in the target line
        # buffer; terminate it before issuing the idempotent full OFF command.
        _write_full_line(ser, b"\n")
        _write_full_line(ser, b"OFF\n")
    except Exception as exc:
        recovery["off_write_error"] = f"{type(exc).__name__}: {exc}"
    try:
        ack = rawburst._read_line(
            ser, time.monotonic() + 2.0, b"OFF ").decode("ascii")
        recovery["off_ack"] = ack
    except Exception as exc:
        recovery["off_ack_error"] = f"{type(exc).__name__}: {exc}"
    try:
        _write_full_line(ser, b"\n")
        info = _read_info(ser)
        _validate_info(info, baud=baud)
        _verify_off(info)
        recovery["final_info"] = info
        recovery["radio_off_verified"] = True
    except Exception as exc:
        recovery["radio_off_verified"] = False
        recovery["off_error"] = f"{type(exc).__name__}: {exc}"
    return recovery


def _write_exclusive(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as handle:
        handle.write(data)


def _write_receipt(path: Path, receipt: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(receipt, indent=2, sort_keys=True) + "\n")


def capture_raw32_bank_on_serial(
        ser: Any, output_path: str | Path, *, baud: int = 115200,
        timeout_s: float = 10.0, nonce: str | None = None,
        before_go: Callable[[dict[str, Any], int], None] | None = None,
        before_go_write: Callable[[dict[str, Any], int], None] | None = None,
        after_start: Callable[[dict[str, Any], int], None] | None = None,
        on_failure: Callable[[BaseException], None] | None = None,
        ) -> dict[str, Any]:
    """Acquire one fixed 32x64 bank over an already-open serial connection.

    Output files are created exclusively: ``<output>.metadata.bin``, the RAW32
    payload at ``output_path``, and ``<output>.bank.json``.  The receiver is
    explicitly initialized for channel 1 at center and must end independently
    verified radio-off.
    """
    rawburst._validate_serial_baud(baud)
    if baud != 115200:
        raise ValueError("the fixed RAW32 bank protocol requires 115200 baud")
    if not isinstance(timeout_s, (int, float)) or isinstance(timeout_s, bool) or not 1 <= timeout_s <= 30:
        raise ValueError("bank timeout must be in 1..30 seconds")
    nonce = nonce or secrets.token_hex(4).upper()
    if not _NONCE.fullmatch(nonce):
        raise ValueError("bank nonce must be eight uppercase hexadecimal digits")
    output_path = Path(output_path)
    if output_path.suffix.lower() != ".raw32":
        raise ValueError("RAW32 bank output path must use the .raw32 suffix")
    metadata_path = output_path.with_suffix(".metadata.bin")
    receipt_path = output_path.with_suffix(".bank.json")
    for path in (output_path, metadata_path, receipt_path):
        if path.exists():
            raise FileExistsError(f"refusing to overwrite existing bank evidence: {path}")

    receipt: dict[str, Any] = {
        "schema": "sdr8266-raw32-bank-capture/1",
        "result": "FAIL",
        "nonce": nonce,
        "bank_profile": {
            "rows": BANK_ROWS, "samples_per_row": BANK_SAMPLES,
            "metadata_bytes": BANK_METADATA_BYTES,
            "payload_bytes": BANK_PAYLOAD_BYTES,
            "first_us": BANK_FIRST_US, "period_us": BANK_PERIOD_US,
            "time_sync": True, "longcode_profile": True,
            "max_row_lateness_us": MAX_ROW_LATENESS_US,
        },
        "radio_mode": "finite-bank-rx-open during acquisition; full radioOff required at completion",
        "host_timing_scope": "host serial command and delivery timing only; not a shared RF or sample clock",
        "device_timing_scope": "reported micros/CCOUNT values describe ESP8266 CPU scheduling and capture duration only",
        "go_attempted": False,
        "files": {
            "payload": output_path.as_posix(),
            "metadata": metadata_path.as_posix(),
            "receipt": receipt_path.as_posix(),
        },
    }
    go_attempted = False
    bank_end_seen = False
    receiver_validated = False
    saved_metadata = False
    saved_payload = False
    before_go_hook_start_ns: int | None = None
    before_go_hook_complete_ns: int | None = None
    before_go_write_hook_start_ns: int | None = None
    before_go_write_hook_complete_ns: int | None = None
    after_start_hook_start_ns: int | None = None
    after_start_hook_complete_ns: int | None = None
    ready_received_ns: int | None = None
    go_write_start_ns: int | None = None
    go_write_complete_ns: int | None = None
    start_received_ns: int | None = None
    data_header_received_ns: int | None = None
    payload_complete_ns: int | None = None
    end_received_ns: int | None = None
    try:
        info = _read_info(ser)
        bank_profile = _validate_info(info, baud=baud)
        receiver_validated = True
        receipt["initial_info"] = info
        receipt["bank_profile"].update({
            "version": bank_profile["version"],
            "period_us": bank_profile["period_us"],
            "metadata_bytes": bank_profile["metadata_bytes"],
            "time_sync": bank_profile["time_sync"],
            "longcode_profile": bank_profile["longcode_profile"],
        })
        _verify_off(info)

        init_command = b"INIT 1 0\n"
        _write_full_line(ser, init_command)
        init_line = rawburst._read_result_line(
            ser, time.monotonic() + 3.0, (b"INIT ", b"ERR "))
        if not init_line.startswith(b"INIT ok "):
            raise RuntimeError(f"receiver INIT failed: {init_line.decode('ascii', errors='replace')}")
        init_text = init_line.decode("ascii")
        init_fields = dict(re.findall(r"([a-z_]+)=([^\s]+)", init_text))
        if (init_fields.get("channel") != "1" or
                init_fields.get("rx_pll_offset_units") != "0" or
                init_fields.get("pll_offset_readback") != "false"):
            raise RuntimeError("receiver INIT did not confirm channel 1, centered, no-offset-helper profile")
        receipt["init"] = init_text

        prepare = f"BANK PREPARE {nonce}\n".encode("ascii")
        _write_full_line(ser, prepare)
        ready_line = _read_result_line(ser, timeout_s, b"BANKREADY ")
        ready_received_ns = time.perf_counter_ns()
        ready = _parse_ready(ready_line, nonce)
        receipt["ready_wire_line"] = ready_line.decode("ascii")
        receipt["ready"] = ready

        if before_go is not None:
            before_go_hook_start_ns = time.perf_counter_ns()
            before_go(ready, before_go_hook_start_ns)
            before_go_hook_complete_ns = time.perf_counter_ns()
            receipt["external_before_go_hook_ms"] = (
                before_go_hook_complete_ns - before_go_hook_start_ns) / 1_000_000.0
        ready_age_ns = time.perf_counter_ns() - ready_received_ns
        go_command = f"BANK GO {nonce}\n".encode("ascii")
        wire_estimate_us = (len(go_command) * 10_000_000 + baud - 1) // baud
        if ready_age_ns < 0 or ready_age_ns > MAX_HOST_READY_TO_GO_MS * 1_000_000:
            raise RuntimeError("host BANK READY-to-GO bound expired; no GO was sent")
        if before_go_write is not None:
            before_go_write_hook_start_ns = time.perf_counter_ns()
            before_go_write(ready, before_go_write_hook_start_ns)
            before_go_write_hook_complete_ns = time.perf_counter_ns()
            receipt["external_before_go_write_hook_ms"] = (
                before_go_write_hook_complete_ns - before_go_write_hook_start_ns) / 1_000_000.0
        go_attempted = True
        receipt["go_attempted"] = True
        go_write_start_ns = time.perf_counter_ns()
        _write_full_line(ser, go_command)
        go_write_complete_ns = time.perf_counter_ns()
        receipt["go_wire_bytes"] = len(go_command)
        receipt["go_wire_time_estimate_us"] = wire_estimate_us
        receipt["ready_to_go_host_ms"] = ready_age_ns / 1_000_000.0
        start_line = _read_result_line(ser, timeout_s, b"BANKSTART ")
        start_received_ns = time.perf_counter_ns()
        start = _parse_start(start_line, nonce, ready,
                             period_us=bank_profile["period_us"])
        receipt["start_wire_line"] = start_line.decode("ascii")
        receipt["start"] = start
        if after_start is not None:
            after_start_hook_start_ns = time.perf_counter_ns()
            after_start(start, start_received_ns)
            after_start_hook_complete_ns = time.perf_counter_ns()
            receipt["external_after_start_hook_ms"] = (
                after_start_hook_complete_ns - after_start_hook_start_ns) / 1_000_000.0

        data_line = _read_result_line(ser, timeout_s, b"BANKDATA ")
        data_header_received_ns = time.perf_counter_ns()
        data = _parse_data(data_line, ready,
                           metadata_bytes=bank_profile["metadata_bytes"])
        receipt["data_wire_line"] = data_line.decode("ascii")
        receipt["data"] = {**data,
                            "metadata_crc32": f"{data['metadata_crc32']:08X}",
                            "payload_crc32": f"{data['payload_crc32']:08X}"}
        binary_deadline = time.monotonic() + timeout_s
        try:
            metadata = _read_bank_section(
                ser, bank_profile["metadata_bytes"], binary_deadline, "metadata")
        except _TruncatedBankSection:
            raise
        _write_exclusive(metadata_path, metadata)
        saved_metadata = True
        payload = _read_bank_section(
            ser, BANK_PAYLOAD_BYTES, binary_deadline, "payload")
        payload_complete_ns = time.perf_counter_ns()
        _write_exclusive(output_path, payload)
        saved_payload = True
        metadata_crc = zlib.crc32(metadata) & U32_MAX
        payload_crc = zlib.crc32(payload) & U32_MAX
        receipt["metadata_sha256"] = hashlib.sha256(metadata).hexdigest().upper()
        receipt["payload_sha256"] = hashlib.sha256(payload).hexdigest().upper()
        receipt["metadata_crc32_host"] = f"{metadata_crc:08X}"
        receipt["payload_crc32_host"] = f"{payload_crc:08X}"
        if (metadata_crc != data["metadata_crc32"] or
                payload_crc != data["payload_crc32"]):
            raise RuntimeError("BANKDATA metadata or payload CRC-32 mismatch")

        rows, max_lateness = _parse_metadata(
            metadata, period_us=bank_profile["period_us"],
            time_sync=bank_profile["time_sync"])
        receipt["rows"] = rows
        receipt["metadata_start_lateness_us_max"] = max_lateness
        marker_mismatches = _validate_payload_markers(payload, ready["first_seq"])
        if marker_mismatches:
            raise RuntimeError(f"RAW32 marker check failed for rows {marker_mismatches}")
        end_line = _read_result_line(ser, timeout_s, b"BANKEND ")
        end_received_ns = time.perf_counter_ns()
        bank_end_seen = True
        receipt["end_wire_line"] = end_line.decode("ascii")
        end = _parse_end(end_line, rows, max_lateness, ready,
                         time_sync=bank_profile["time_sync"])
        receipt["end"] = end
        receipt["schedule_timing"] = {
            "firmware_wait_release_max_lateness_us": end["max_lateness_us"],
            "row_metadata_start_max_lateness_us": max_lateness,
            "scope": (
                "independent CPU-local checkpoints: firmware wait release precedes "
                "guard/register setup; row metadata start is recorded just before "
                "the capture pulse. Both are bounded by 1000 us; no RF/sample clock."),
        }
        receipt["host_timing"] = {
            "bankready_line_received_monotonic_ns": ready_received_ns,
            "before_go_hook_start_monotonic_ns": before_go_hook_start_ns,
            "before_go_hook_complete_monotonic_ns": before_go_hook_complete_ns,
            "before_go_write_hook_start_monotonic_ns": before_go_write_hook_start_ns,
            "before_go_write_hook_complete_monotonic_ns": before_go_write_hook_complete_ns,
            "go_write_start_monotonic_ns": go_write_start_ns,
            "go_write_complete_monotonic_ns": go_write_complete_ns,
            "bankstart_line_received_monotonic_ns": start_received_ns,
            "after_start_hook_start_monotonic_ns": after_start_hook_start_ns,
            "after_start_hook_complete_monotonic_ns": after_start_hook_complete_ns,
            "bankdata_header_received_monotonic_ns": data_header_received_ns,
            "binary_complete_monotonic_ns": payload_complete_ns,
            "bankend_line_received_monotonic_ns": end_received_ns,
            "go_write_to_bankstart_ms": (start_received_ns - go_write_start_ns) / 1_000_000.0,
            "go_write_to_binary_complete_ms": (payload_complete_ns - go_write_start_ns) / 1_000_000.0,
            "scope": "host serial request/delivery path; includes device operation, UART, host scheduling and buffering",
        }
        receipt["integrity"] = {
            "metadata_crc32": "PASS", "payload_crc32": "PASS",
            "row_count": "PASS", "row_status": "PASS",
            "changed_count": "PASS", "prefill_marker": "PASS",
            "schedule_lateness": "PASS", "firmware_end_gates": "PASS",
        }

        final_info = _read_info(ser)
        _validate_info(final_info, baud=baud)
        _verify_off(final_info)
        receipt["final_info"] = final_info
        receipt["radio_off_verified"] = True
        receipt["result"] = "PASS"
        receipt["receipt_file"] = receipt_path.as_posix()
        _write_receipt(receipt_path, receipt)
        return receipt
    except (Exception, KeyboardInterrupt) as exc:
        if on_failure is not None:
            receipt["external_failure_hook_attempted"] = True
            try:
                on_failure(exc)
                receipt["external_failure_hook_result"] = "RETURNED"
            except Exception as hook_exc:
                receipt["external_failure_hook_result"] = "FAILED"
                receipt["external_failure_hook_error"] = (
                    f"{type(hook_exc).__name__}: {hook_exc}")
        if isinstance(exc, _TruncatedBankSection) and exc.partial:
            partial_path = (metadata_path.with_suffix(metadata_path.suffix + ".partial")
                            if exc.section == "metadata" else
                            output_path.with_suffix(output_path.suffix + ".partial"))
            try:
                _write_exclusive(partial_path, exc.partial)
                receipt["partial_section_file"] = partial_path.as_posix()
            except FileExistsError:
                receipt["partial_section_file_error"] = "refused to overwrite existing partial data"
            receipt["partial_section"] = {
                "name": exc.section,
                "received_bytes": len(exc.partial),
                "expected_bytes": exc.expected,
            }
        recovery = _recover(ser, receiver_validated=receiver_validated,
                            bank_go_attempted=go_attempted and not bank_end_seen,
                            baud=baud)
        receipt["recovery"] = recovery
        receipt["radio_off_verified"] = recovery.get("radio_off_verified") is True
        receipt["error"] = f"{type(exc).__name__}: {exc}"
        receipt["partial_evidence_saved"] = {
            "metadata": saved_metadata, "payload": saved_payload,
        }
        if bank_end_seen:
            receipt["bank_end_seen"] = True
        receipt["host_timing"] = {
            "bankready_line_received_monotonic_ns": ready_received_ns,
            "before_go_hook_start_monotonic_ns": before_go_hook_start_ns,
            "before_go_hook_complete_monotonic_ns": before_go_hook_complete_ns,
            "before_go_write_hook_start_monotonic_ns": before_go_write_hook_start_ns,
            "before_go_write_hook_complete_monotonic_ns": before_go_write_hook_complete_ns,
            "go_write_start_monotonic_ns": go_write_start_ns,
            "go_write_complete_monotonic_ns": go_write_complete_ns,
            "bankstart_line_received_monotonic_ns": start_received_ns,
            "after_start_hook_start_monotonic_ns": after_start_hook_start_ns,
            "after_start_hook_complete_monotonic_ns": after_start_hook_complete_ns,
            "bankdata_header_received_monotonic_ns": data_header_received_ns,
            "binary_complete_monotonic_ns": payload_complete_ns,
            "bankend_line_received_monotonic_ns": end_received_ns,
            "scope": "host serial ordering only; no shared RF/sample clock",
        }
        try:
            _write_receipt(receipt_path, receipt)
        except FileExistsError:
            pass
        if isinstance(exc, KeyboardInterrupt):
            raise RuntimeError("bank capture interrupted; OFF recovery was attempted") from exc
        raise


def capture_raw32_bank_port(
        port: str, output_path: str | Path, *,
        receiver_usb_identity_sha256: str, baud: int = 115200,
        timeout_s: float = 10.0, nonce: str | None = None) -> dict[str, Any]:
    """Identify, capture one bank, and verify final receiver radio-off."""
    rawburst._validate_serial_baud(baud)
    if (not isinstance(receiver_usb_identity_sha256, str) or
            not re.fullmatch(r"[0-9A-Fa-f]{64}", receiver_usb_identity_sha256)):
        raise ValueError("receiver USB identity fingerprint must be a SHA-256 hex string")
    validate_candidate_fingerprint(port, receiver_usb_identity_sha256)
    with rawburst._connect(port, baud, timeout=0.25) as ser:
        return capture_raw32_bank_on_serial(
            ser, output_path, baud=baud, timeout_s=timeout_s, nonce=nonce)
