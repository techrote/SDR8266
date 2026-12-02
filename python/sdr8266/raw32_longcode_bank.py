"""Fixed-row matched-code analysis for a future 100 ms RAW32 bank profile.

The metric is a polarity-invariant Pearson correlation between rows 0..30's
direct signed-10 q values and the existing fixed 31-bit OOK pilot. Row 31 is a
guard row and never participates in the score. There is no alignment search,
per-row q threshold, CRC, sample-rate conversion, or RF-clock inference.

The capture reader is intentionally strict about the proposed BANK32-0.1.2
100 ms profile. That profile has not yet been built or acquired physically.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import struct
import zlib
from pathlib import Path, PurePosixPath
from typing import Any

from .pilot import FIXED_VECTOR_PILOT_CODE_BITS
from . import rawburst_longcode_bank as longcode_bank
from .rawburst018 import _expected_prefill_crc32


ANALYSIS_SCHEMA = "sdr8266-raw32-longcode-bank-analysis/2"
SYNTHETIC_SCHEMA = "sdr8266-raw32-longcode-bank-synthetic-qualification/1"
BANK_SCHEMA = "sdr8266-raw32-bank-capture/1"
SOURCE_STATE_SCHEMA = "sdr8266-raw32-source-state/1"
EXPECTED_BANK_VERSION = "BANK32-0.1.2"
BANK_ROWS = longcode_bank.BANK_ROWS
SAMPLES_PER_ROW = longcode_bank.BANK_SAMPLES
CODE_ROWS = 31
TOTAL_SAMPLES = BANK_ROWS * SAMPLES_PER_ROW
PAYLOAD_BYTES = longcode_bank.BANK_PAYLOAD_BYTES
METADATA_BYTES = longcode_bank.BANK_SYNC_METADATA_BYTES
FIRST_ROW_US = longcode_bank.BANK_FIRST_US
ROW_PERIOD_US = longcode_bank.BANK_PERIOD_US
MAX_ROW_LATENESS_US = longcode_bank.MAX_ROW_LATENESS_US
MAX_RX_LEASE_US = 8_000_000
CODE_BITS = FIXED_VECTOR_PILOT_CODE_BITS
CORRELATION_THRESHOLD = 0.80
SYNTHETIC_SEED = 82661202
SYNTHETIC_TRIALS_PER_CLASS = 5000
SYNTHETIC_POSITIVE_MINIMUM_PASS_RATE = 0.99
SYNTHETIC_NULL_MAXIMUM_HIT_RATE = 0.01
SYNTHETIC_PHASE_MIN_MS = 20.0
SYNTHETIC_PHASE_MAX_MS = 67.5
SYNTHETIC_CLOCK_SKEW_PPM = 5_000
SYNTHETIC_MAX_SYMBOL_LATENESS_MS = 5.0
START_TO_GO_MAX_NS = 90_000_000
ACK_TO_GO_MIN_NS = 10_000_000
ACK_TO_GO_MAX_NS = 50_000_000
GO_TO_BANKSTART_MAX_NS = 15_000_000
TX_FIRMWARE_NAME = "sdr8266-tx-fixed-2412"
TX_FIRMWARE_PROTOCOL = 1
TX_FIRMWARE_IMAGE_018_SHA256 = "B09CF8EA83371D79746EE87E174FBE67F44F33D3C161A09EBB7F877424F93A2C"
TX_FIRMWARE_IMAGE_021_SHA256 = "21C74452627063A7196C37582053A726B266EC0D7051A0D337C2CAAFC0302E6B"
U32_MAX = 0xFFFFFFFF
_HEX8 = re.compile(r"[0-9A-F]{8}\Z")
_HEX64 = re.compile(r"[0-9A-Fa-f]{64}\Z")
_REQUIRED_INTEGRITY = frozenset({
    "metadata_crc32", "payload_crc32", "row_count", "row_status",
    "changed_count", "prefill_marker", "schedule_lateness",
    "firmware_end_gates",
})
_SOURCE_OFF_PROFILE_018 = {
    "firmware": TX_FIRMWARE_NAME,
    "version": "0.1.18",
    "protocol": TX_FIRMWARE_PROTOCOL,
    "chip": "ESP8266EX",
    "image_sha256": TX_FIRMWARE_IMAGE_018_SHA256,
    "profile": "fixed2412-source-off-only",
    "channel": 0,
    "center_mhz": 0,
    "ask": 63,
    "apwr_code": 32,
}
_LONG_CODE_TX_PROFILE_021 = {
    "firmware": TX_FIRMWARE_NAME,
    "version": "0.1.21",
    "protocol": TX_FIRMWARE_PROTOCOL,
    "chip": "ESP8266EX",
    "image_sha256": TX_FIRMWARE_IMAGE_021_SHA256,
    "channel": 1,
    "center_mhz": 2412,
    "tone_k": 0,
    "apwr_code": 32,
    "profile": "fixed-long-code-pilot",
    "code_bits": CODE_BITS,
    "symbols": 31,
    "symbol_ms": 100,
    "total_ms": 3_100,
    "ask_mark": 32,
    "ask_space": 63,
    "space_gate": "on",
    "gate": "ASK",
    "max_symbol_lateness_us": 5_000,
    "sdk_timer_gate_deadline_ms": 3_300,
    "measured_rf_power": False,
}
_SOURCE_HASH_PATHS = (
    "python/sdr8266/raw32_longcode_bank.py",
    "tools/analyze_raw32_longcode_bank.py",
    "tests/test_raw32_longcode_bank.py",
    "python/sdr8266/pilot.py",
    "python/sdr8266/rawburst_bank.py",
    "python/sdr8266/raw32_bank_q.py",
    "python/sdr8266/rawburst_longcode_bank.py",
    "specimens/tx/src/main.cpp",
    "specimens/rawburst019bankruntime/src/main.cpp",
    "specimens/rawburst019longcodebankruntime/src/main.cpp",
    "tools/build_rawburst_longcode_bank.py",
)


class LongCodeBankError(ValueError):
    """The bank files or source-event receipts violate the fixed profile."""


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise LongCodeBankError(message)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest().upper()


def _safe_repo_file(root: Path, value: str, label: str) -> Path:
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = root.joinpath(*PurePosixPath(value.replace("\\", "/")).parts)
    resolved = candidate.resolve()
    try:
        resolved.relative_to(root.resolve())
    except ValueError as exc:
        raise LongCodeBankError(f"{label} escapes the repository root") from exc
    _need(resolved.is_file(), f"{label} does not exist: {value}")
    return resolved


def _read_json(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise LongCodeBankError(f"could not read {label}: {exc}") from exc
    _need(isinstance(value, dict), f"{label} must be a JSON object")
    return value


def _is_uint(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _u32(value: Any, label: str) -> int:
    _need(_is_uint(value) and value <= U32_MAX, f"{label} must be an unsigned 32-bit integer")
    return int(value)


def _crc32(data: bytes) -> str:
    return f"{zlib.crc32(data) & U32_MAX:08X}"


def _crc32_value(value: Any, label: str) -> int:
    if _is_uint(value) and value <= U32_MAX:
        return int(value)
    if isinstance(value, str) and _HEX8.fullmatch(value):
        return int(value, 16)
    raise LongCodeBankError(f"{label} must be an unsigned 32-bit value or uppercase CRC-32")


def _file_basename(value: Any, label: str) -> str:
    _need(isinstance(value, str) and value != "", f"{label} path is missing")
    return re.split(r"[\\/]", value)[-1].casefold()


def _signed10(value: int) -> int:
    code = value & 0x3FF
    return code - 0x400 if code & 0x200 else code


def row_q_values(payload: bytes) -> list[float]:
    """Compute direct signed-10 q for each contiguous 64-word bank row.

    For each little-endian RAW32 word, A is signed bits 0..9 and B is signed
    bits 10..19. Bits 20..31 are ignored. No sample-rate interpretation is
    applied.
    """
    _need(isinstance(payload, bytes) and len(payload) == PAYLOAD_BYTES,
          "payload must contain exactly 2,048 little-endian RAW32 words")
    result: list[float] = []
    for row in range(BANK_ROWS):
        offset = row * SAMPLES_PER_ROW * 4
        total = 0
        for sample in range(SAMPLES_PER_ROW):
            (word,) = struct.unpack_from("<I", payload, offset + sample * 4)
            a = _signed10(word)
            b = _signed10(word >> 10)
            total += a * a + b * b
        result.append(math.sqrt(total / SAMPLES_PER_ROW) / 512.0)
    return result


def matched_code_correlation(row_q: list[float] | tuple[float, ...]) -> dict[str, Any]:
    """Score only fixed rows 0..30 against the fixed pilot, using |Pearson r|.

    Absolute correlation accommodates unknown ASK envelope polarity. It does
    not search alignments: row 0 maps to chip 0 through row 30 to chip 30.
    Row 31 is excluded as a schedule guard and is returned separately by the
    caller.
    """
    _need(len(row_q) == BANK_ROWS, "exactly 32 row q values are required")
    values = [float(value) for value in row_q[:CODE_ROWS]]
    _need(all(math.isfinite(value) for value in values),
          "code rows must contain finite q values")
    bits = [float(int(bit)) for bit in CODE_BITS]
    bit_mean = math.fsum(bits) / CODE_ROWS
    value_mean = math.fsum(values) / CODE_ROWS
    centered_bits = [value - bit_mean for value in bits]
    centered_values = [value - value_mean for value in values]
    code_energy = math.fsum(value * value for value in centered_bits)
    value_energy = math.fsum(value * value for value in centered_values)
    if code_energy <= 0.0 or value_energy <= 0.0:
        correlation = None
    else:
        numerator = math.fsum(
            left * right for left, right in zip(centered_bits, centered_values)
        )
        correlation = numerator / math.sqrt(code_energy * value_energy)
        correlation = max(-1.0, min(1.0, correlation))
    magnitude = None if correlation is None else abs(correlation)
    return {
        "statistic": "absolute Pearson correlation of row q against centered fixed OOK code",
        "code_bits": CODE_BITS,
        "row_mapping": "rows 0..30 map directly to chips 0..30; no alignment search",
        "polarity_policy": "absolute correlation accepts either mark/space q polarity",
        "guard_row": 31,
        "guard_row_used": False,
        "signed_correlation": correlation,
        "absolute_correlation": magnitude,
        "threshold": CORRELATION_THRESHOLD,
        "threshold_kind": "synthetic-method calibration only; not a physical false-alarm threshold",
        "score_gate": (
            "NOT-SCORED" if magnitude is None else
            "ABOVE-THRESHOLD" if magnitude >= CORRELATION_THRESHOLD else "AT-OR-BELOW-THRESHOLD"
        ),
        "physical_disposition": "NOT-ASSESSED; one bank cannot establish source association",
        "crc": "none; the fixed 31-bit pilot contains no CRC or framed payload",
    }


def _crc_prefill(sequence: int) -> int:
    return _expected_prefill_crc32("5AA", SAMPLES_PER_ROW, sequence)


def _decode_and_validate_metadata(metadata: bytes, sidecar_rows: Any) -> list[dict[str, int]]:
    _need(isinstance(sidecar_rows, list) and len(sidecar_rows) == BANK_ROWS,
          "bank sidecar must contain 32 decoded row records")
    try:
        parsed, _max_lateness = longcode_bank._parse_metadata(
            metadata, period_us=ROW_PERIOD_US, time_sync=True
        )
    except (RuntimeError, ValueError) as exc:
        raise LongCodeBankError(f"100 ms bank metadata validation failed: {exc}") from exc
    for index, parsed_row in enumerate(parsed):
        parsed_row["expected_start_us"] = FIRST_ROW_US + index * ROW_PERIOD_US
        _need(sidecar_rows[index] == parsed_row,
              f"sidecar row {index} differs from binary timing metadata")
    return parsed


def _validate_bank_capture(
    payload_path: str | Path,
    metadata_path: str | Path,
    bank_receipt_path: str | Path,
) -> dict[str, Any]:
    payload_file = Path(payload_path).resolve()
    metadata_file = Path(metadata_path).resolve()
    receipt_file = Path(bank_receipt_path).resolve()
    _need(payload_file.is_file() and metadata_file.is_file() and receipt_file.is_file(),
          "payload, binary metadata, and bank receipt must all exist")
    payload = payload_file.read_bytes()
    metadata = metadata_file.read_bytes()
    receipt = _read_json(receipt_file, "bank receipt")

    _need(receipt.get("schema") == BANK_SCHEMA and receipt.get("result") == "PASS" and
          receipt.get("error") is None,
          "bank receipt must record a complete acquisition PASS")
    _need(receipt.get("go_attempted") is True and
          receipt.get("radio_off_verified") is True,
          "bank GO must have completed and receiver radio-off must be verified")
    _need(
        "not a shared RF or sample clock" in str(receipt.get("host_timing_scope", ""))
        and "CPU scheduling" in str(receipt.get("device_timing_scope", "")),
        "bank receipt must state host/CPU timing limits",
    )
    files = receipt.get("files")
    _need(isinstance(files, dict), "bank receipt file map is missing")
    _need(_file_basename(files.get("payload"), "payload") == payload_file.name.casefold() and
          _file_basename(files.get("metadata"), "metadata") == metadata_file.name.casefold() and
          _file_basename(files.get("receipt"), "receipt") == receipt_file.name.casefold(),
          "supplied files do not match the bank receipt file names")
    _need(len(payload) == PAYLOAD_BYTES,
          "payload must contain exactly 8,192 bytes (32 rows × 64 RAW32 words)")
    _need(len(metadata) == METADATA_BYTES,
          "metadata length must be exactly 640 bytes for the synchronized profile")

    payload_sha = _sha256(payload)
    metadata_sha = _sha256(metadata)
    payload_crc = _crc32(payload)
    metadata_crc = _crc32(metadata)
    _need(receipt.get("payload_sha256") == payload_sha and
          receipt.get("metadata_sha256") == metadata_sha,
          "payload or metadata SHA-256 differs from the bank receipt")
    _need(receipt.get("payload_crc32_host") == payload_crc and
          receipt.get("metadata_crc32_host") == metadata_crc,
          "host-recomputed payload or metadata CRC-32 differs from the bank receipt")

    info = receipt.get("initial_info")
    final_info = receipt.get("final_info")
    _need(isinstance(info, dict) and isinstance(final_info, dict),
          "initial and final receiver INFO are required")
    expected_info = {
        "firmware": "sdr8266-rawburst",
        "version": EXPECTED_BANK_VERSION,
        "chip": "ESP8266EX",
        "cpu_mhz": 80,
        "radio": "off",
        "raw32_bank_capable": True,
        "raw32_bank_rows": BANK_ROWS,
        "raw32_bank_samples_per_row": SAMPLES_PER_ROW,
        "raw32_bank_first_us": FIRST_ROW_US,
        "raw32_bank_period_us": ROW_PERIOD_US,
        "raw32_bank_metadata_bytes": METADATA_BYTES,
        "raw32_bank_time_sync": True,
        "serial_baud": 115200,
        "serial_format": "8N1",
        "rx_pll_offset_units": 0,
    }
    for key, expected in expected_info.items():
        _need(info.get(key) == expected,
              f"initial INFO {key} differs from the fixed 100 ms profile")
    try:
        longcode_bank._validate_info(info, baud=115200)
    except (RuntimeError, ValueError) as exc:
        raise LongCodeBankError(f"100 ms bank firmware identity validation failed: {exc}") from exc
    _need(final_info.get("chip") == "ESP8266EX" and final_info.get("radio") == "off",
          "final receiver INFO must positively report ESP8266EX and radio-off")

    profile = receipt.get("bank_profile")
    _need(isinstance(profile, dict), "bank profile is missing")
    expected_profile = {
        "version": EXPECTED_BANK_VERSION,
        "time_sync": True,
        "longcode_profile": True,
        "rows": BANK_ROWS,
        "samples_per_row": SAMPLES_PER_ROW,
        "metadata_bytes": METADATA_BYTES,
        "payload_bytes": PAYLOAD_BYTES,
        "first_us": FIRST_ROW_US,
        "period_us": ROW_PERIOD_US,
        "max_row_lateness_us": MAX_ROW_LATENESS_US,
    }
    for key, expected in expected_profile.items():
        _need(profile.get(key) == expected,
              f"bank profile {key} differs from the fixed 100 ms profile")

    ready, start, data, end = (
        receipt.get(key) for key in ("ready", "start", "data", "end")
    )
    _need(all(isinstance(item, dict) for item in (ready, start, data, end)),
          "READY, START, DATA, and END receipts are required")
    first_seq = _u32(ready.get("first_seq"), "BANKREADY first_seq")
    _need(first_seq != 0 and ready.get("nonce") == receipt.get("nonce") and
          ready.get("rows") == BANK_ROWS and ready.get("samples") == SAMPLES_PER_ROW and
          ready.get("prefill") == "5AA" and ready.get("prefill_words") == TOTAL_SAMPLES and
          ready.get("prefill_mismatches") == 0 and ready.get("lease_ms") == 1500,
          "BANKREADY does not match the fixed bank profile")
    expected_prefill_crc = _crc_prefill(first_seq)
    _need(ready.get("prefill_crc32") == f"{expected_prefill_crc:08X}",
          "BANKREADY prefill CRC differs from the 2,048-word marker model")
    _need(start.get("nonce") == ready.get("nonce") and
          start.get("first_seq") == first_seq and start.get("rows") == BANK_ROWS and
          start.get("samples") == SAMPLES_PER_ROW and
          start.get("first_us") == FIRST_ROW_US and
          start.get("period_us") == ROW_PERIOD_US,
          "BANKSTART differs from the frozen 100 ms schedule")
    _need(data.get("first_seq") == first_seq and data.get("rows") == BANK_ROWS and
          data.get("samples") == SAMPLES_PER_ROW and
          data.get("metadata_bytes") == METADATA_BYTES and
          data.get("payload_bytes") == PAYLOAD_BYTES and data.get("prefill") == "5AA" and
          data.get("metadata_crc32") == metadata_crc and
          data.get("payload_crc32") == payload_crc,
          "BANKDATA counts or CRCs differ from the binary capture")
    _need(_crc32_value(end.get("prefill_crc32"), "BANKEND prefill_crc32") ==
          expected_prefill_crc and end.get("rows") == BANK_ROWS and
          end.get("changed") == TOTAL_SAMPLES and end.get("outside") == 0 and
          end.get("guard") == 0 and end.get("radio_off") == 1 and
          end.get("prefill_words") == TOTAL_SAMPLES and
          end.get("prefill_mismatches") == 0 and end.get("missed_deadlines") == 0 and
          end.get("lease_ok") == 1,
          "BANKEND completion, guard, marker, lease, or radio-off gate failed")

    rows = _decode_and_validate_metadata(metadata, receipt.get("rows"))
    acquisition_us = _u32(end.get("acquisition_us"), "BANKEND acquisition_us")
    max_lateness = max(int(row["lateness_us"]) for row in rows)
    end_lateness = _u32(end.get("max_lateness_us"), "BANKEND max_lateness_us")
    _need(rows[-1]["start_us"] < acquisition_us < MAX_RX_LEASE_US and
          end_lateness <= MAX_ROW_LATENESS_US and
          end_lateness <= max_lateness and
          end.get("metadata_start_lateness_us_max") == max_lateness,
          "BANKEND acquisition duration or schedule summary is invalid")
    integrity = receipt.get("integrity")
    _need(isinstance(integrity, dict) and _REQUIRED_INTEGRITY.issubset(integrity) and
          all(integrity[key] == "PASS" for key in _REQUIRED_INTEGRITY),
          "bank integrity gates are incomplete or failed")

    marker_mismatches = longcode_bank._validate_payload_markers(payload, first_seq)
    _need(not marker_mismatches,
          f"payload rows retain prefill markers: {marker_mismatches[:8]}")
    return {
        "payload": payload,
        "metadata_sha256": metadata_sha,
        "payload_sha256": payload_sha,
        "metadata_crc32": metadata_crc,
        "payload_crc32": payload_crc,
        "first_sequence": first_seq,
        "rows": rows,
        "bank_sidecar_sha256": _sha256_file(receipt_file),
        "receiver_version": EXPECTED_BANK_VERSION,
    }


def _validate_long_code_start_response(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    prefix = (
        f"TX_STARTING mode=fixed-long-code-pilot code_bits={CODE_BITS} "
        "symbols=31 symbol_ms=100 total_ms=3100 ask_mark=32 ask_space=63 "
        "space_gate=on gate=ASK max_symbol_lateness_us=5000 "
        "sdk_timer_gate_deadline_ms=3300 channel=1 center_mhz=2412 tone_k=0 apwr_code=32 "
        "analog_scale_return_code="
    )
    return re.fullmatch(
        re.escape(prefix) + r"[0-9]+ measured_rf_power=false", value
    ) is not None


def _validate_long_code_stop_response(value: Any) -> bool:
    """Require the firmware's successful natural-completion/off receipt."""
    fields = _parse_tx_line(value, "TX_STOPPED")
    if fields is None or set(fields) != _TX_STOPPED_FIELDS:
        return False
    expected = {
        "reason": "long-code-pilot-complete",
        "radio": "off",
        "shutdown_checks_passed": "1",
        "gate_off_readback": "1",
        "pbus_teardown_ok": "1",
        "manual_mode_off_readback": "1",
        "wifi_off_readback": "1",
        "tx_clock_disable_issued": "1",
        "tx_clock_readback": "false",
        "previous_active": "1",
        "previous_gate_active": "1",
        "tx_mode": "fixed-long-code-pilot",
        "frame_profile_id": "0",
        "frame_bits_started": "31",
        "frame_symbol_updates": "30",
        "long_code_pilot_bits": CODE_BITS,
        "long_code_pilot_symbols": "31",
        "pilot_pattern_bits": "none",
        "previous_pll_offset_units": "0",
    }
    try:
        max_lateness = int(fields["frame_max_symbol_lateness_us"])
    except (TypeError, ValueError):
        return False
    return (all(fields.get(key) == item for key, item in expected.items())
            and 0 <= max_lateness <= 5_000
            and fields["pll_offset_center_restore_issued"] in {"0", "1"})


_TX_STOPPED_FIELDS = frozenset({
    "reason", "radio", "shutdown_checks_passed", "gate_off_readback",
    "pbus_teardown_ok", "manual_mode_off_readback", "wifi_off_readback",
    "tx_clock_disable_issued", "tx_clock_readback", "previous_active",
    "previous_gate_active", "tx_mode", "frame_profile_id",
    "frame_bits_started", "frame_symbol_updates", "frame_max_symbol_lateness_us",
    "pilot_pattern_bits", "long_code_pilot_bits", "long_code_pilot_symbols",
    "previous_pll_offset_units", "pll_offset_center_restore_issued",
})


def _parse_tx_line(value: Any, prefix: str) -> dict[str, str] | None:
    if not isinstance(value, str):
        return None
    tokens = value.strip().split()
    if not tokens or tokens[0] != prefix:
        return None
    fields: dict[str, str] = {}
    for token in tokens[1:]:
        if token.count("=") != 1:
            return None
        key, item = token.split("=", 1)
        if not key or not item or key in fields:
            return None
        fields[key] = item
    return fields


def _validate_arm_ack(value: Any) -> bool:
    fields = _parse_tx_line(value, "TX_ARMED")
    expected = {
        "channel": "1", "center_mhz": "2412", "tone_k": "0",
        "ask": "63", "apwr_code": "32", "arm_ms": "5000",
        "radio": "armed", "tx_clock_disable_issued": "1",
        "tx_clock_readback_available": "false",
        "arm_tone_gate_off_readback": "1",
        "requested_offset_helper_called": "false",
    }
    if fields is None:
        return False
    expected_fields = set(expected) | {"arm_tone_register_readback", "phy_xtal_selector_sampled"}
    if set(fields) != expected_fields or any(fields.get(key) != item for key, item in expected.items()):
        return False
    register = fields["arm_tone_register_readback"]
    selector = fields["phy_xtal_selector_sampled"]
    if re.fullmatch(r"0x[0-9A-F]{8}", register) is None or selector not in {"0", "1", "2"}:
        return False
    return (int(register, 16) & 0x00040000) == 0


def _validate_manual_safe_stop_response(value: Any) -> bool:
    fields = _parse_tx_line(value, "TX_STOPPED")
    if fields is None or set(fields) != _TX_STOPPED_FIELDS:
        return False
    expected = {
        "reason": "emergency-stop", "radio": "off",
        "shutdown_checks_passed": "1", "gate_off_readback": "1",
        "pbus_teardown_ok": "1", "manual_mode_off_readback": "1",
        "wifi_off_readback": "1", "tx_clock_disable_issued": "1",
        "tx_clock_readback": "false", "previous_active": "0",
        "previous_gate_active": "0", "tx_mode": "none",
        "frame_profile_id": "0", "frame_bits_started": "0",
        "frame_symbol_updates": "0", "frame_max_symbol_lateness_us": "0",
        "pilot_pattern_bits": "none", "long_code_pilot_bits": "none",
        "long_code_pilot_symbols": "0", "previous_pll_offset_units": "0",
    }
    return (all(fields.get(key) == item for key, item in expected.items())
            and fields["pll_offset_center_restore_issued"] in {"0", "1"})


def _expected_source_profile(profile: Any, condition: str) -> dict[str, Any]:
    _need(isinstance(profile, dict), "source firmware_profile must be an object")
    if condition == "source-off" and profile.get("version") == "0.1.18":
        expected = _SOURCE_OFF_PROFILE_018
    else:
        expected = _LONG_CODE_TX_PROFILE_021
    _need(profile == expected,
          "source firmware_profile differs from the registered Board B TX profile")
    _need(condition == "source-off" or profile.get("version") == "0.1.21",
          "ARM-only and bounded-active require Board B TX 0.1.21")
    return expected


def _validate_source_status(status: Any, profile: dict[str, Any], label: str) -> None:
    _need(isinstance(status, dict), f"source {label} status receipt is missing")
    _need(status.get("result") == "PASS" and status.get("action") == "status" and
          status.get("device_alias") == "Board B",
          f"source {label} status must be a successful Board B status operation")
    _need(status.get("radio_off_verified") is True and
          status.get("shutdown_checks_passed") is True and
          status.get("tx_clock_readback_available") is False,
          f"source {label} status receipt does not verify safe-off or readback scope")
    info = status.get("firmware")
    _need(isinstance(info, dict), f"source {label} firmware INFO is missing")
    expected_info = {
        "type": "info", "firmware": TX_FIRMWARE_NAME,
        "version": profile["version"], "protocol": TX_FIRMWARE_PROTOCOL,
        "chip": "ESP8266EX", "radio": "off", "channel": 0,
        "center_mhz": 0, "ask": 63, "apwr_code": 32,
        "tx_pll_offset_units": 0, "shutdown_checks_passed": True,
        "tone_gate_off_readback": True, "pbus_teardown_ok": True,
        "manual_mode_off_readback": True, "wifi_off_readback": True,
        "tx_clock_disable_issued": True, "tx_clock_readback": False,
    }
    for key, expected_value in expected_info.items():
        _need(info.get(key) == expected_value,
              f"source {label} INFO {key} differs from the registered safe-off profile")
    if profile["version"] == "0.1.21":
        capabilities = info.get("capabilities")
        _need(isinstance(capabilities, str) and "fixed-long-code-pilot" in capabilities and
              info.get("tx_clock_readback_available") is False,
              f"source {label} INFO does not identify TX 0.1.21 long-code ARM readback")


def _positive_host_time(host: dict[str, Any], key: str) -> int:
    value = host.get(key)
    _need(_is_uint(value) and value > 0,
          f"source host timing {key} is missing or invalid")
    return int(value)


def source_state_eligibility(source_state: dict[str, Any], condition: str,
                             bank_receipt: dict[str, Any]) -> dict[str, Any]:
    """Validate Board B identity, firmware profile, state, actions, and timing.

    This gate validates host-recorded source actions and firmware readbacks. It
    does not map source or receiver CPU timestamps to RF/sample time.
    """
    _need(source_state.get("schema") == SOURCE_STATE_SCHEMA,
          f"source state schema must be {SOURCE_STATE_SCHEMA}")
    _need(source_state.get("result") == "PASS",
          "source state runner did not record PASS")
    _need(source_state.get("condition") == condition,
          "source state condition differs from the requested capture condition")
    _need(source_state.get("board_alias") == "B",
          "long-code source identity must be Board B")
    _need(isinstance(source_state.get("port"), str) and source_state["port"].strip(),
          "source state must record the current port locator")
    _need(isinstance(source_state.get("usb_identity_sha256"), str) and
          _HEX64.fullmatch(source_state["usb_identity_sha256"]),
          "source state must bind Board B to its USB identity SHA-256")
    profile = _expected_source_profile(source_state.get("firmware_profile"), condition)
    if profile["version"] == "0.1.21":
        _need(source_state.get("installed_image_readback_sha256") == profile["image_sha256"],
              "TX 0.1.21 source image readback does not match the registered pilot image")
    else:
        _need(source_state.get("installed_image_readback") ==
              "NOT-READ; status identifies firmware/version only",
              "TX 0.1.18 source-off must state that firmware image readback was not performed")
    _validate_source_status(source_state.get("status_before"), profile, "before")
    _validate_source_status(source_state.get("status_after"), profile, "after")
    for key, expected in (
        ("tone_gate_off_readback", True), ("tx_clock_readback", False),
        ("tx_clock_disable_issued", True), ("wifi_off_readback", True),
        ("shutdown_checks_passed", True),
        ("radio_off_verified", True),
    ):
        _need(source_state.get(key) is expected,
              f"source state {key} does not verify the required safe state")
    _need(source_state.get("status_before", {}).get("device_alias") ==
          source_state.get("status_after", {}).get("device_alias") == "Board B",
          "source Board B identity changed during the bank capture")
    before_info = source_state["status_before"]["firmware"]
    after_info = source_state["status_after"]["firmware"]
    for key in ("firmware", "version", "protocol", "chip", "flash_bytes",
                "capabilities", "ask", "apwr_code", "tx_pll_offset_units"):
        _need(before_info.get(key) == after_info.get(key),
              f"source firmware identity field {key} changed during the bank capture")
    _need(not any(source_state.get(key) not in (None, False, "")
                  for key in ("active_event", "source_event", "tx_start_event")),
          "source state contains a separate active-event receipt")

    arm_attempted = source_state.get("arm_command_attempted")
    start_attempted = source_state.get("start_command_attempted")
    stop_attempted = source_state.get("stop_command_attempted")
    natural_completion = source_state.get("natural_completion")
    if condition == "source-off" and stop_attempted is None:
        stop_attempted = False
    _need(type(arm_attempted) is bool and type(start_attempted) is bool and
          type(stop_attempted) is bool and type(natural_completion) is bool,
          "source command-attempt and completion fields must be explicit booleans")
    arm_command = source_state.get("arm_command")
    start_command = source_state.get("start_command")
    stop_command = source_state.get("stop_command")
    arm_ack = source_state.get("arm_ack")
    start_ack = source_state.get("start_ack")
    done_ack = source_state.get("done_ack")
    host = source_state.get("host_timing")
    _need(isinstance(host, dict), "source state host_timing object is required")
    bank_host = bank_receipt.get("host_timing")
    _need(isinstance(bank_host, dict), "bank GO host timing is missing")
    bank_start = _positive_host_time(bank_host, "go_write_start_monotonic_ns")
    bank_complete = _positive_host_time(bank_host, "go_write_complete_monotonic_ns")
    bank_started_ack = _positive_host_time(bank_host, "bankstart_line_received_monotonic_ns")
    _need(bank_start <= bank_complete <= bank_started_ack,
          "receiver BANK GO host brackets are out of order")
    go_to_bankstart_ns = bank_started_ack - bank_start
    _need(go_to_bankstart_ns <= GO_TO_BANKSTART_MAX_NS,
          "BANK GO write-to-BANKSTART host receipt exceeds 15 ms")

    if condition == "source-off":
        _need(not arm_attempted and not start_attempted and not natural_completion and
              not stop_attempted and arm_command is None and start_command is None and
              stop_command is None and arm_ack is None and start_ack is None and done_ack is None,
              "source-off control must contain no ARM/START/DONE event or acknowledgment")
        _need(profile["version"] in {"0.1.18", "0.1.21"},
              "source-off source profile version is not registered")
        return {
            "result": "PASS",
            "condition": condition,
            "board_alias": "B",
            "usb_identity_sha256": source_state["usb_identity_sha256"].upper(),
            "firmware_version": profile["version"],
            "firmware_profile_image_sha256": profile["image_sha256"],
            "profile_hash_scope": "registered build identity; source INFO is not image readback",
            "active_event_present": False,
            "all_source_off_checks_pass": True,
            "go_write_to_bankstart_ms": go_to_bankstart_ns / 1_000_000.0,
            "go_write_to_bankstart_max_ms": GO_TO_BANKSTART_MAX_NS / 1_000_000.0,
            "cross_device_clock_mapping": "not attempted",
        }

    _need(arm_attempted and arm_command == "TX ARM LOW_POWER_ISM_2412" and
          _validate_arm_ack(arm_ack),
          "source ARM command/ACK does not match Board B TX 0.1.21 gate-off profile")
    arm_times = {
        key: _positive_host_time(host, key) for key in (
            "arm_command_write_start_monotonic_ns",
            "arm_command_write_complete_monotonic_ns",
            "arm_ack_received_monotonic_ns",
        )
    }
    _need(arm_times["arm_command_write_start_monotonic_ns"] <=
          arm_times["arm_command_write_complete_monotonic_ns"] <=
          arm_times["arm_ack_received_monotonic_ns"],
          "source ARM host timing brackets are out of order")
    _need(arm_times["arm_ack_received_monotonic_ns"] <= bank_start <=
          bank_complete <= bank_started_ack,
          "source ARM ACK must precede receiver BANK GO and BANKSTART")

    if condition == "arm-only":
        _need(not start_attempted and not natural_completion and start_command is None and
              start_ack is None and stop_attempted and stop_command == "TX ESTOP" and
              _validate_manual_safe_stop_response(done_ack),
              "ARM-only control must have a gate-off ARM/ESTOP receipt and no TX START")
        return {
            "result": "PASS",
            "condition": condition,
            "board_alias": "B",
            "usb_identity_sha256": source_state["usb_identity_sha256"].upper(),
            "firmware_version": profile["version"],
            "firmware_profile_image_sha256": profile["image_sha256"],
            "arm_ack_gate_off_verified": True,
            "start_command_attempted": False,
            "manual_safe_stop_verified": True,
            "all_source_off_checks_pass": True,
            "go_write_to_bankstart_ms": go_to_bankstart_ns / 1_000_000.0,
            "go_write_to_bankstart_max_ms": GO_TO_BANKSTART_MAX_NS / 1_000_000.0,
            "cross_device_clock_mapping": "not attempted",
        }

    _need(condition == "bounded-active", "unknown source-state condition")
    _need(start_attempted and start_command == "TX START LONG_CODE_PILOT" and
          _validate_long_code_start_response(start_ack),
          "bounded-active START command/ACK differs from the fixed 31-chip profile")
    _need(natural_completion and _validate_long_code_stop_response(done_ack),
          "bounded-active must finish naturally with all 31 pilot symbols and safe-off checks")
    _need(not stop_attempted and stop_command is None,
          "bounded-active natural completion must not be replaced by a commanded stop")
    start_times = {
        key: _positive_host_time(host, key) for key in (
            "start_command_write_start_monotonic_ns",
            "start_command_write_complete_monotonic_ns",
            "start_ack_received_monotonic_ns",
        )
    }
    _need(arm_times["arm_ack_received_monotonic_ns"] <=
          start_times["start_command_write_start_monotonic_ns"] <=
          start_times["start_command_write_complete_monotonic_ns"] <=
          start_times["start_ack_received_monotonic_ns"] <= bank_start <=
          bank_complete <= bank_started_ack,
          "source ARM/START and receiver BANK GO host brackets are out of order")
    ack_to_go_ns = bank_start - start_times["start_ack_received_monotonic_ns"]
    source_to_go_ns = bank_start - start_times["start_command_write_start_monotonic_ns"]
    _need(ACK_TO_GO_MIN_NS <= ack_to_go_ns <= ACK_TO_GO_MAX_NS,
          "START ACK-to-GO host settle interval is outside 10..50 ms")
    _need(source_to_go_ns <= START_TO_GO_MAX_NS,
          "source START write-to-GO interval exceeds the derived 90 ms ceiling")
    return {
        "result": "PASS",
        "condition": condition,
        "board_alias": "B",
        "usb_identity_sha256": source_state["usb_identity_sha256"].upper(),
        "firmware_version": profile["version"],
        "firmware_profile_image_sha256": profile["image_sha256"],
        "arm_ack_gate_off_verified": True,
        "start_ack_fixed_code_verified": True,
        "natural_done_verified": True,
        "final_safe_off_verified": True,
        "host_command_order": "ARM ACK; TX START ACK; 10..50 ms settle; BANK GO",
        "chip0_start_scope": (
            "TX_STARTING is flushed before chip 0; source ACK receipt precedes chip 0; "
            "host ACK-to-GO and bounded serial path define only a modeled phase envelope"
        ),
        "ack_to_go_ms": ack_to_go_ns / 1_000_000.0,
        "source_write_to_go_ms": source_to_go_ns / 1_000_000.0,
        "source_write_to_go_max_ms": START_TO_GO_MAX_NS / 1_000_000.0,
        "go_write_to_bankstart_ms": go_to_bankstart_ns / 1_000_000.0,
        "go_write_to_bankstart_max_ms": GO_TO_BANKSTART_MAX_NS / 1_000_000.0,
        "code_row_mapping_eligible": "fixed row 0 to chip 0 through row 30 to chip 30",
        "row_31_role": "guard only",
        "cross_device_clock_mapping": "not attempted; host monotonic command brackets only",
        "rf_edge_or_sample_clock_claim": False,
    }


def analyze_bank(
    payload_path: str | Path,
    metadata_path: str | Path,
    bank_receipt_path: str | Path,
    *,
    condition: str,
    source_state_path: str | Path | None = None,
) -> dict[str, Any]:
    """Verify and score one proposed BANK32-0.1.2 100 ms capture.

    The returned metric is per-capture only. Source association still requires
    separate matched source-off and ARM-only controls and a batch analyzer.
    """
    _need(condition in {"source-off", "arm-only", "bounded-active"},
          "condition must be source-off, arm-only, or bounded-active")
    _need(source_state_path is not None,
          "a versioned Board B source-state receipt is required for every condition")
    bank = _validate_bank_capture(payload_path, metadata_path, bank_receipt_path)
    receipt_path = Path(bank_receipt_path).resolve()
    bank_receipt = _read_json(receipt_path, "bank receipt")
    source_state_file = Path(source_state_path).resolve()
    source_state = _read_json(source_state_file, "source state")
    source_state_hash = _sha256_file(source_state_file)
    source_eligibility = source_state_eligibility(source_state, condition, bank_receipt)
    row_q = row_q_values(bank["payload"])
    match = matched_code_correlation(row_q)
    return {
        "schema": ANALYSIS_SCHEMA,
        "result": "PASS",
        "claim_class": "DERIVED-RAW32-CODE-DOMAIN-MATCHED-CODE-SCORE",
        "scientific_disposition": "NOT-ASSESSED; single capture does not establish source association",
        "physical_detection": "INCONCLUSIVE" if condition == "bounded-active" else "NOT-APPLICABLE",
        "condition": condition,
        "inputs": {
            "payload_path": str(Path(payload_path).resolve()),
            "payload_sha256": bank["payload_sha256"],
            "payload_crc32": bank["payload_crc32"],
            "metadata_path": str(Path(metadata_path).resolve()),
            "metadata_sha256": bank["metadata_sha256"],
            "metadata_crc32": bank["metadata_crc32"],
            "bank_receipt_path": str(receipt_path),
            "bank_receipt_sha256": bank["bank_sidecar_sha256"],
            "source_state_path": str(source_state_file),
            "source_state_sha256": source_state_hash,
        },
        "bank": {
            "firmware_version": EXPECTED_BANK_VERSION,
            "rows": BANK_ROWS,
            "samples_per_row": SAMPLES_PER_ROW,
            "total_samples": TOTAL_SAMPLES,
            "first_row_us": FIRST_ROW_US,
            "row_period_us": ROW_PERIOD_US,
            "timebase": "ESP8266 CPU micros() schedule; not sample or RF time",
            "row_metadata_integrity": "PASS",
            "payload_integrity": "PASS",
            "final_receiver_radio_off": True,
        },
        "metric": {
            **match,
            "row_q_values": [
                {"row": index, "q_signed10": value,
                 "role": "pilot-chip" if index < CODE_ROWS else "guard"}
                for index, value in enumerate(row_q)
            ],
            "full_bank_q_threshold_0_16_applied": False,
        },
        "source_state_eligibility": source_eligibility,
        "interpretation_limits": [
            "This per-capture score is not a batch source-association result.",
            "A physical matched-code claim requires balanced source-off and ARM-only controls.",
            "The 0.80 threshold was qualified only on synthetic method fixtures.",
            "The synthetic timing envelope assumes a 20..67.5 ms row-0 phase and ±5000 ppm period ratio; it is not a measured shared clock or RF edge.",
            "The fixed pilot is 31 OOK chips and has no on-air CRC or framed payload.",
            "RAW32 q is an uncalibrated code-domain magnitude, not RF voltage or power.",
            "Host command brackets and row CPU timestamps do not map RF edges or sample rate.",
        ],
    }


class _SplitMix64:
    """Small fixed PRNG so the synthetic receipt does not depend on NumPy."""

    def __init__(self, seed: int) -> None:
        self.state = seed & 0xFFFFFFFFFFFFFFFF

    def next_u64(self) -> int:
        self.state = (self.state + 0x9E3779B97F4A7C15) & 0xFFFFFFFFFFFFFFFF
        value = self.state
        value = ((value ^ (value >> 30)) * 0xBF58476D1CE4E5B9) & 0xFFFFFFFFFFFFFFFF
        value = ((value ^ (value >> 27)) * 0x94D049BB133111EB) & 0xFFFFFFFFFFFFFFFF
        return value ^ (value >> 31)

    def uniform(self) -> float:
        return (self.next_u64() >> 11) * (1.0 / (1 << 53))

    def noise(self, sigma: float) -> float:
        # Irwin-Hall(12) is a deterministic, bounded, zero-mean unit-variance
        # approximation. This is method stress data, not a PHY noise model.
        return (math.fsum(self.uniform() for _ in range(12)) - 6.0) * sigma

    def balanced_code(self) -> list[int]:
        bits = [int(bit) for bit in CODE_BITS]
        ones = sum(bits)
        positions = list(range(CODE_ROWS))
        for index in range(CODE_ROWS - 1, 0, -1):
            swap = self.next_u64() % (index + 1)
            positions[index], positions[swap] = positions[swap], positions[index]
        result = [0] * CODE_ROWS
        for position in positions[:ones]:
            result[position] = 1
        if result == bits or result == [1 - bit for bit in bits]:
            result = result[1:] + result[:1]
        return result


def _pearson_for(values: list[float], bits: list[int]) -> float:
    q = [float(value) for value in values]
    code = [float(value) for value in bits]
    q_mean = math.fsum(q) / len(q)
    code_mean = math.fsum(code) / len(code)
    q_centered = [value - q_mean for value in q]
    code_centered = [value - code_mean for value in code]
    q_energy = math.fsum(value * value for value in q_centered)
    code_energy = math.fsum(value * value for value in code_centered)
    if q_energy == 0.0 or code_energy == 0.0:
        return 0.0
    result = math.fsum(a * b for a, b in zip(q_centered, code_centered)) / math.sqrt(q_energy * code_energy)
    return max(-1.0, min(1.0, result))


def _correlated_noise(rng: _SplitMix64, *, sigma: float, rho: float,
                      count: int) -> list[float]:
    scale = math.sqrt(1.0 - rho * rho)
    result: list[float] = []
    previous = 0.0
    for _ in range(count):
        previous = rho * previous + scale * rng.noise(sigma)
        result.append(previous)
    return result


def _timing_edge_cases(skew_sign: int) -> list[dict[str, Any]]:
    """Return deterministic phase endpoints and every in-envelope chip edge."""
    _need(skew_sign in {-1, 1}, "synthetic timing skew sign must be -1 or +1")
    receiver_over_source = 1.0 + skew_sign * SYNTHETIC_CLOCK_SKEW_PPM / 1_000_000.0
    cases: list[dict[str, Any]] = [
        {"case": "phase-minimum", "phase_ms": SYNTHETIC_PHASE_MIN_MS},
        {"case": "phase-maximum", "phase_ms": SYNTHETIC_PHASE_MAX_MS},
    ]
    for row in range(CODE_ROWS):
        for chip in range(1, CODE_ROWS):
            for lateness_ms in (0.0, SYNTHETIC_MAX_SYMBOL_LATENESS_MS):
                phase_ms = chip * 100.0 + lateness_ms - row * 100.0 * receiver_over_source
                if SYNTHETIC_PHASE_MIN_MS <= phase_ms <= SYNTHETIC_PHASE_MAX_MS:
                    cases.append({
                        "case": "source-chip-transition",
                        "phase_ms": phase_ms,
                        "receiver_row": row,
                        "source_chip": chip,
                        "source_boundary_lateness_ms": lateness_ms,
                    })
    return cases


def _synthetic_vector(kind: str, rng: _SplitMix64, *,
                      timing_case: dict[str, Any] | None = None
                      ) -> tuple[list[float], list[int] | None]:
    target = [int(bit) for bit in CODE_BITS]
    centered = [bit - math.fsum(target) / CODE_ROWS for bit in target]
    x = [index / (CODE_ROWS - 1) * 2.0 - 1.0 for index in range(CODE_ROWS)]
    if kind in {"positive-mark-high", "positive-mark-low"}:
        polarity = 1.0 if kind == "positive-mark-high" else -1.0
        noise = _correlated_noise(rng, sigma=0.055, rho=0.35, count=CODE_ROWS)
        values = [
            0.70 + polarity * 0.35 * code + 0.025 * x_i + noise_i
            for code, x_i, noise_i in zip(centered, x, noise)
        ]
        return values, target
    if kind in {
        "positive-timing-skew-minus-5000ppm",
        "positive-timing-skew-plus-5000ppm",
    }:
        skew_sign = -1.0 if "minus" in kind else 1.0
        receiver_over_source = 1.0 + skew_sign * SYNTHETIC_CLOCK_SKEW_PPM / 1_000_000.0
        row0_phase_ms = (
            float(timing_case["phase_ms"]) if timing_case is not None else
            SYNTHETIC_PHASE_MIN_MS + rng.uniform() * (
                SYNTHETIC_PHASE_MAX_MS - SYNTHETIC_PHASE_MIN_MS
            )
        )
        transition_lateness_ms = [0.0] + [
            rng.uniform() * SYNTHETIC_MAX_SYMBOL_LATENESS_MS
            for _ in range(CODE_ROWS - 1)
        ]
        if timing_case is not None and timing_case["case"] == "source-chip-transition":
            transition_lateness_ms[int(timing_case["source_chip"])] = float(
                timing_case["source_boundary_lateness_ms"]
            )
        sampled_bits: list[int] = []
        for row in range(CODE_ROWS):
            receiver_time_ms = row0_phase_ms + row * 100.0 * receiver_over_source
            chip = max(
                index for index in range(CODE_ROWS)
                if index * 100.0 + transition_lateness_ms[index] <= receiver_time_ms
            )
            sampled_bits.append(target[chip])
        polarity = 1.0 if rng.uniform() < 0.5 else -1.0
        sampled_centered = [
            bit - math.fsum(target) / CODE_ROWS for bit in sampled_bits
        ]
        noise = _correlated_noise(rng, sigma=0.055, rho=0.35, count=CODE_ROWS)
        values = [
            0.70 + polarity * 0.35 * code + 0.025 * x_i + noise_i
            for code, x_i, noise_i in zip(sampled_centered, x, noise)
        ]
        return values, sampled_bits
    if kind == "null-iid-q-noise":
        values = [0.70 + rng.noise(0.12) for _ in range(CODE_ROWS)]
        return values, None
    if kind == "null-correlated-drift":
        noise = _correlated_noise(rng, sigma=0.05, rho=0.90, count=CODE_ROWS)
        slope = (2.0 * rng.uniform() - 1.0) * 0.18
        curve = (2.0 * rng.uniform() - 1.0) * 0.12
        values = [
            0.70 + slope * x_i + curve * (x_i * x_i - 1.0 / 3.0) + noise_i
            for x_i, noise_i in zip(x, noise)
        ]
        return values, None
    if kind == "null-unrelated-balanced-code":
        unrelated = rng.balanced_code()
        unrelated_centered = [bit - math.fsum(unrelated) / CODE_ROWS for bit in unrelated]
        noise = _correlated_noise(rng, sigma=0.06, rho=0.25, count=CODE_ROWS)
        values = [
            0.70 + 0.35 * code + noise_i
            for code, noise_i in zip(unrelated_centered, noise)
        ]
        return values, unrelated
    raise LongCodeBankError(f"unknown synthetic fixture class: {kind}")


def build_synthetic_qualification(*, repo_root: str | Path,
                                  trials_per_class: int = SYNTHETIC_TRIALS_PER_CLASS,
                                  seed: int = SYNTHETIC_SEED) -> dict[str, Any]:
    """Qualify the fixed 0.80 method threshold on deterministic synthetic data."""
    _need(isinstance(trials_per_class, int) and not isinstance(trials_per_class, bool)
          and 100 <= trials_per_class <= 100_000,
          "trials_per_class must be in 100..100000")
    _need(isinstance(seed, int) and not isinstance(seed, bool) and 0 <= seed <= U32_MAX,
          "seed must be an unsigned 32-bit integer")
    root = Path(repo_root).resolve()
    source_hashes: dict[str, str] = {}
    for relative in _SOURCE_HASH_PATHS:
        path = _safe_repo_file(root, relative, "source input")
        source_hashes[relative] = _sha256_file(path)

    classes = (
        "positive-mark-high", "positive-mark-low",
        "positive-timing-skew-minus-5000ppm",
        "positive-timing-skew-plus-5000ppm",
        "null-iid-q-noise", "null-correlated-drift",
        "null-unrelated-balanced-code",
    )
    rng = _SplitMix64(seed)
    results: dict[str, Any] = {}
    for kind in classes:
        scores: list[float] = []
        timing_edge_cases: list[dict[str, Any]] = []
        positive = kind.startswith("positive-")
        edge_cases: list[dict[str, Any]] = []
        if kind.startswith("positive-timing-skew-"):
            skew_sign = -1 if "minus" in kind else 1
            edge_cases = _timing_edge_cases(skew_sign)
        for trial_index in range(trials_per_class):
            timing_case = edge_cases[trial_index] if trial_index < len(edge_cases) else None
            values, sampled_bits = _synthetic_vector(kind, rng, timing_case=timing_case)
            score = abs(_pearson_for(values, [int(bit) for bit in CODE_BITS]))
            scores.append(score)
            if timing_case is not None:
                aligned = sampled_bits == [int(bit) for bit in CODE_BITS]
                timing_edge_cases.append({
                    **timing_case,
                    "trial_index": trial_index,
                    "sampled_fixed_code_exactly": aligned,
                    "absolute_correlation": score,
                    "above_frozen_threshold": score >= CORRELATION_THRESHOLD,
                })
        hits = sum(score >= CORRELATION_THRESHOLD for score in scores)
        rate = hits / trials_per_class
        pass_rate = rate if positive else None
        results[kind] = {
            "trials": trials_per_class,
            "threshold_hits": hits,
            "threshold_hit_rate": rate,
            "positive_pass_rate": pass_rate,
            "maximum_score": max(scores),
            "median_score": float(sorted(scores)[len(scores) // 2]),
            "minimum_score": min(scores),
            "synthetic_only": True,
            **({"timing_edge_cases": timing_edge_cases} if edge_cases else {}),
        }

    example_rng = _SplitMix64(seed ^ 0x4C4F4E47)
    target_bits = [int(bit) for bit in CODE_BITS]
    unrelated_examples: list[dict[str, Any]] = []
    seen_examples: set[str] = set()
    while len(unrelated_examples) < 3:
        example_bits = example_rng.balanced_code()
        example_code = "".join(str(bit) for bit in example_bits)
        if example_code in seen_examples:
            continue
        seen_examples.add(example_code)
        unrelated_examples.append({
            "code_bits": example_code,
            "same_mark_count_as_target": sum(example_bits) == sum(target_bits),
            "absolute_binary_code_correlation_to_target": abs(
                _pearson_for([float(bit) for bit in example_bits], target_bits)
            ),
        })

    positive_pass = all(
        float(results[kind]["positive_pass_rate"]) >= SYNTHETIC_POSITIVE_MINIMUM_PASS_RATE
        for kind in classes if kind.startswith("positive-")
    )
    null_rates = [float(results[kind]["threshold_hit_rate"])
                  for kind in classes if kind.startswith("null-")]
    null_pass = all(rate <= SYNTHETIC_NULL_MAXIMUM_HIT_RATE for rate in null_rates)
    qualified = positive_pass and null_pass
    return {
        "schema": SYNTHETIC_SCHEMA,
        "result": "PASS" if qualified else "FAIL",
        "claim_class": "SYNTHETIC-METHOD-QUALIFICATION-ONLY",
        "disposition": "THRESHOLD-FROZEN-FOR-FUTURE-ANALYSIS" if qualified else "METHOD-QUALIFICATION-FAILED",
        "physical_detection": "NOT-RUN",
        "question": "Does the fixed signed-10 row-q Pearson matcher separate prespecified synthetic pilot vectors, including declared ±5000 ppm timing-skew cases, from selected synthetic null classes?",
        "metric": {
            "name": "absolute Pearson correlation of 31 row-q values against the centered fixed 31-chip code",
            "code_bits": CODE_BITS,
            "row_mapping": "rows 0..30 map to chips 0..30; row 31 is excluded as guard",
            "alignment_search": "none",
            "polarity_policy": "absolute correlation; both q-level polarities count as a synthetic positive",
            "threshold": CORRELATION_THRESHOLD,
            "threshold_rationale": "prespecified method threshold; not selected or tuned using TX021 or physical code captures",
            "positive_minimum_pass_rate": SYNTHETIC_POSITIVE_MINIMUM_PASS_RATE,
            "null_maximum_hit_rate": SYNTHETIC_NULL_MAXIMUM_HIT_RATE,
        },
        "synthetic_model": {
            "seed": seed,
            "trials_per_class": trials_per_class,
            "prng": "fixed SplitMix64 stream; 12-uniform Irwin-Hall noise",
            "timing_skew_model": {
                "receiver_over_source_period_ratio_ppm": [
                    -SYNTHETIC_CLOCK_SKEW_PPM, SYNTHETIC_CLOCK_SKEW_PPM,
                ],
                "row0_phase_after_chip0_ms": [
                    SYNTHETIC_PHASE_MIN_MS, SYNTHETIC_PHASE_MAX_MS,
                ],
                "source_symbol_boundary_lateness_ms": [
                    0.0, SYNTHETIC_MAX_SYMBOL_LATENESS_MS,
                ],
                "fixed_receiver_row_period_ms": 100.0,
                "fixed_source_symbol_period_ms": 100.0,
                "row0_phase_basis": (
                    "TX_STARTING is flushed before chip 0; combine the 10..50 ms "
                    "source-ACK-to-GO bound, the admitted GO-to-BANKSTART serial "
                    "receipt gate (including line serialization), and the 1 ms "
                    "first-row schedule offset; the conservative admitted synthetic "
                    "phase envelope is 20..67.5 ms"
                ),
                "interpretation": (
                    "declared synthetic timing envelope only; no source/receiver "
                    "clock or RF timing was measured"
                ),
            },
            "classes": {
                "positive-mark-high": "baseline 0.70; centered code amplitude +0.35; bounded correlated noise and linear drift",
                "positive-mark-low": "baseline 0.70; centered code amplitude -0.35; bounded correlated noise and linear drift",
                "positive-timing-skew-minus-5000ppm": "piecewise-constant code sample under -5000 ppm receiver/source period ratio, 20..67.5 ms row-0 phase, 0..5 ms transition lateness; deterministic endpoints and in-envelope transition breakpoints are included",
                "positive-timing-skew-plus-5000ppm": "piecewise-constant code sample under +5000 ppm receiver/source period ratio, 20..67.5 ms row-0 phase, 0..5 ms transition lateness; deterministic endpoints and in-envelope transition breakpoints are included",
                "null-iid-q-noise": "baseline 0.70 with independent bounded Irwin-Hall q perturbation",
                "null-correlated-drift": "AR(1) q perturbation (rho=0.90) with independent linear and quadratic drift",
                "null-unrelated-balanced-code": "same-popcount shuffled code, correlated q noise, fixed target code used for scoring",
            },
            "unrelated_balanced_code_examples": unrelated_examples,
            "limitations": [
                "Synthetic vectors are not measured ESP8266 PHY or ambient-noise samples.",
                "Synthetic hit rates do not estimate a physical false-alarm probability.",
                "The model does not map ASK mark/space polarity to RF amplitude or raw q.",
                "The ±5000 ppm ratio, 20..67.5 ms phase, and 0..5 ms symbol delay are modeled bounds, not measurements of either ESP8266 clock or RF edge timing.",
                "The finite 64-word aperture is not expanded into individual synthetic sample times.",
            ],
        },
        "gates": {
            "positive_classes_at_least_99_percent": "PASS" if positive_pass else "FAIL",
            "timing_skew_positive_classes_at_least_99_percent": (
                "PASS" if all(
                    float(results[kind]["positive_pass_rate"])
                    >= SYNTHETIC_POSITIVE_MINIMUM_PASS_RATE
                    for kind in classes if kind.startswith("positive-timing-skew-")
                ) else "FAIL"
            ),
            "null_classes_at_most_1_percent": "PASS" if null_pass else "FAIL",
            "q_0_16_per_row_used": False,
            "alignment_search_used": False,
            "crc_claim": False,
        },
        "results_by_class": results,
        "source_hashes": source_hashes,
        "physical_requirements_not_satisfied": [
            f"No {EXPECTED_BANK_VERSION} 100 ms cadence bank has been acquired.",
            "No matched physical source-off / ARM-only / bounded-active bank set has been analyzed.",
            "No source-associated physical code recovery or CRC result is claimed.",
        ],
    }
