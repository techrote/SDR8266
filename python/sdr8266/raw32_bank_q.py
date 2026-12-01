"""Offline integrity checks and TX021 q summaries for a RAW32 bank."""

from __future__ import annotations

import hashlib
import json
import math
import re
import struct
import zlib
from pathlib import Path
from typing import Any

from . import rawburst_bank, tx021_reference

BANK_Q_SCHEMA = "sdr8266-raw32-bank-q-analysis/1"
BANK_RECEIPT_SCHEMA = "sdr8266-raw32-bank-capture/1"
BANK_ROWS = 32
SAMPLES_PER_ROW = 64
TOTAL_SAMPLES = BANK_ROWS * SAMPLES_PER_ROW
PAYLOAD_BYTES = TOTAL_SAMPLES * 4
Q_THRESHOLD = 0.16
ROW_STATUS_OK = ((SAMPLES_PER_ROW + 1) << 16) | SAMPLES_PER_ROW


class BankQError(ValueError):
    """The bank inputs do not satisfy the offline analysis contract."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise BankQError(message)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while block := source.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest().upper()


def _valid_sha(value: Any, label: str) -> str:
    _require(isinstance(value, str) and re.fullmatch(r"[0-9A-F]{64}", value) is not None,
             f"{label} must be an uppercase SHA-256 digest")
    return value


def _valid_crc(value: Any, label: str) -> str:
    _require(isinstance(value, str) and re.fullmatch(r"[0-9A-F]{8}", value) is not None,
             f"{label} must be an uppercase CRC-32 digest")
    return value


def _crc32_value(value: Any, label: str) -> int:
    if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 0xFFFFFFFF:
        return value
    if isinstance(value, str) and re.fullmatch(r"[0-9A-F]{8}", value) is not None:
        return int(value, 16)
    raise BankQError(f"{label} must be an unsigned 32-bit integer or uppercase hex CRC-32")


def _int(value: Any, label: str, *, minimum: int = 0) -> int:
    _require(isinstance(value, int) and not isinstance(value, bool) and value >= minimum,
             f"{label} must be an integer >= {minimum}")
    return value


def _q_raw32(payload: bytes) -> float:
    """TX021's fixed q over low-20-bit signed A/B, ignoring upper 12 bits."""
    _require(isinstance(payload, bytes) and len(payload) > 0 and len(payload) % 4 == 0,
             "RAW32 q input must contain complete 32-bit words")
    squares: list[int] = []
    for (word,) in struct.iter_unpack("<I", payload):
        a = word & 0x3FF
        b = (word >> 10) & 0x3FF
        if a & 0x200:
            a -= 0x400
        if b & 0x200:
            b -= 0x400
        squares.append(a * a + b * b)
    return math.sqrt(math.fsum(squares) / len(squares)) / 512.0


def _metadata_profile(receipt: dict[str, Any]) -> tuple[int, bool, int]:
    profile = receipt.get("bank_profile")
    info = receipt.get("initial_info")
    _require(isinstance(profile, dict) and isinstance(info, dict),
             "bank profile and initial INFO are required")
    version = info.get("version")
    _require(version in {"BANK32-0.1.0", "BANK32-0.1.1"},
             "sidecar does not identify a supported 32x64 bank firmware")
    time_sync = version == "BANK32-0.1.1"
    metadata_bytes = rawburst_bank.BANK_SYNC_METADATA_BYTES if time_sync else rawburst_bank.BANK_METADATA_BYTES
    period_us = rawburst_bank.BANK_SYNC_PERIOD_US if time_sync else rawburst_bank.BANK_PERIOD_US
    expected_profile = {
        "rows": BANK_ROWS,
        "samples_per_row": SAMPLES_PER_ROW,
        "metadata_bytes": metadata_bytes,
        "payload_bytes": PAYLOAD_BYTES,
        "first_us": rawburst_bank.BANK_FIRST_US,
        "period_us": period_us,
    }
    for key, expected in expected_profile.items():
        _require(profile.get(key) == expected,
                 f"bank profile {key} differs from fixed 32x64 format")
    if "time_sync" in profile:
        _require(profile["time_sync"] is time_sync,
                 "bank profile time_sync flag differs from firmware version")
    return metadata_bytes, time_sync, period_us


def _read_json(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise BankQError(f"could not read {label}: {exc}") from exc
    _require(isinstance(value, dict), f"{label} must be a JSON object")
    return value


def analyze_bank(payload_path: str | Path, sidecar_path: str | Path,
                 metadata_path: str | Path | None = None) -> dict[str, Any]:
    """Validate a completed bank, then compute full-bank and per-row q values.

    Full-bank q pools all 2,048 words as one dimensionless code-domain RMS,
    exactly matching TX021's fixed expression. Per-row q values are descriptive
    summaries of each contiguous 64-word bank row; the 0.16 threshold is not
    applied to those short rows.
    """
    payload_file = Path(payload_path).resolve()
    sidecar_file = Path(sidecar_path).resolve()
    metadata_file = (Path(metadata_path).resolve() if metadata_path is not None else
                     payload_file.with_suffix(".metadata.bin"))
    receipt = _read_json(sidecar_file, "bank sidecar")
    _require(receipt.get("schema") == BANK_RECEIPT_SCHEMA,
             "unsupported RAW32 bank sidecar schema")
    _require(receipt.get("result") == "PASS" and receipt.get("error") is None,
             "bank sidecar must record a complete acquisition PASS")
    _require(receipt.get("radio_off_verified") is True,
             "bank sidecar does not confirm final receiver radio-off")

    files = receipt.get("files")
    _require(isinstance(files, dict), "bank sidecar file map is missing")
    for key, actual in (("payload", payload_file), ("metadata", metadata_file),
                        ("receipt", sidecar_file)):
        recorded = files.get(key)
        _require(isinstance(recorded, str) and Path(recorded).name.casefold() == actual.name.casefold(),
                 f"bank sidecar {key} filename does not match the supplied input")
    _require(payload_file.is_file() and metadata_file.is_file() and sidecar_file.is_file(),
             "payload, binary metadata, or bank sidecar file is missing")

    profile = receipt.get("bank_profile")
    data = receipt.get("data")
    ready = receipt.get("ready")
    start = receipt.get("start")
    end = receipt.get("end")
    _require(isinstance(profile, dict) and isinstance(data, dict) and
             isinstance(ready, dict) and isinstance(start, dict) and isinstance(end, dict),
             "bank profile, DATA, READY, START, or END receipt section is missing")
    metadata_bytes_expected, time_sync, period_us = _metadata_profile(receipt)
    _require(data.get("rows") == BANK_ROWS and data.get("samples") == SAMPLES_PER_ROW and
             data.get("metadata_bytes") == metadata_bytes_expected and
             data.get("payload_bytes") == PAYLOAD_BYTES,
             "BANKDATA summary differs from the fixed bank dimensions")
    _require(start.get("nonce") == ready.get("nonce") == receipt.get("nonce") and
             start.get("rows") == BANK_ROWS and start.get("samples") == SAMPLES_PER_ROW and
             start.get("first_us") == rawburst_bank.BANK_FIRST_US and
             start.get("period_us") == period_us and
             start.get("first_seq") == ready.get("first_seq") and
             data.get("first_seq") == ready.get("first_seq") and
             ready.get("prefill") == rawburst_bank.BANK_PREFILL and
             data.get("prefill") == rawburst_bank.BANK_PREFILL and
             ready.get("sample_count", TOTAL_SAMPLES) == TOTAL_SAMPLES and
             ready.get("prefill_words") == rawburst_bank.BANK_PREFILL_WORDS and
             ready.get("prefill_mismatches") == 0,
             "BANKSTART does not match the READY token and fixed row schedule")

    payload = payload_file.read_bytes()
    metadata = metadata_file.read_bytes()
    _require(len(payload) == PAYLOAD_BYTES,
             f"RAW32 bank payload must be exactly {PAYLOAD_BYTES} bytes")
    _require(len(metadata) == metadata_bytes_expected,
             f"RAW32 bank metadata must be exactly {metadata_bytes_expected} bytes")
    payload_sha = _sha256(payload)
    metadata_sha = _sha256(metadata)
    payload_crc = f"{zlib.crc32(payload) & 0xFFFFFFFF:08X}"
    metadata_crc = f"{zlib.crc32(metadata) & 0xFFFFFFFF:08X}"
    expected_payload_sha = _valid_sha(
        receipt.get("payload_sha256"), "sidecar payload_sha256")
    expected_metadata_sha = _valid_sha(
        receipt.get("metadata_sha256"), "sidecar metadata_sha256")
    expected_payload_crc = _valid_crc(
        receipt.get("payload_crc32_host"), "sidecar payload_crc32_host")
    expected_metadata_crc = _valid_crc(
        receipt.get("metadata_crc32_host"), "sidecar metadata_crc32_host")
    _require(expected_payload_sha == payload_sha,
             "payload SHA-256 differs from the bank sidecar")
    _require(expected_metadata_sha == metadata_sha,
             "metadata SHA-256 differs from the bank sidecar")
    _require(expected_payload_crc == payload_crc,
             "payload CRC-32 differs from the bank sidecar")
    _require(expected_metadata_crc == metadata_crc,
             "metadata CRC-32 differs from the bank sidecar")
    _require(_crc32_value(data.get("payload_crc32"), "BANKDATA payload_crc32") == int(payload_crc, 16) and
             _crc32_value(data.get("metadata_crc32"), "BANKDATA metadata_crc32") == int(metadata_crc, 16),
             "binary payload or metadata CRC-32 differs from BANKDATA")

    rows, max_lateness = rawburst_bank._parse_metadata(
        metadata, period_us=period_us, time_sync=time_sync)
    sidecar_rows = receipt.get("rows")
    _require(sidecar_rows == rows,
             "decoded row metadata in the sidecar differs from the binary metadata")
    _require(len(rows) == BANK_ROWS and all(row.get("changed") == SAMPLES_PER_ROW and
             row.get("status_word") == ROW_STATUS_OK for row in rows),
             "binary metadata does not contain 32 complete successful 64-word rows")
    first_seq = _int(ready.get("first_seq"), "READY first_seq", minimum=1)
    _require(first_seq <= rawburst_bank.U32_MAX,
             "READY first_seq exceeds the RAW32 bank protocol field")
    expected_prefill_crc = rawburst_bank._expected_prefill_crc32(
        rawburst_bank.BANK_PREFILL, rawburst_bank.BANK_PREFILL_WORDS, first_seq)
    _require(ready.get("prefill_crc32") == f"{expected_prefill_crc:08X}",
             "READY prefill CRC does not match the 2048-word marker model")
    marker_mismatches = rawburst_bank._validate_payload_markers(payload, first_seq)
    _require(not marker_mismatches,
             f"RAW32 row payload markers are invalid in rows {marker_mismatches}")

    integrity = receipt.get("integrity")
    required_integrity = {
        "metadata_crc32", "payload_crc32", "row_count", "row_status",
        "changed_count", "prefill_marker", "schedule_lateness", "firmware_end_gates",
    }
    _require(isinstance(integrity, dict) and required_integrity.issubset(integrity) and
             all(value == "PASS" for value in integrity.values()),
             "bank sidecar integrity gates are incomplete or failed")
    final_info = receipt.get("final_info")
    end_max_lateness = _int(end.get("max_lateness_us"), "BANKEND max_lateness_us")
    acquisition_us = _int(end.get("acquisition_us"), "BANKEND acquisition_us")
    _require(isinstance(final_info, dict) and final_info.get("radio") == "off" and
             _int(end.get("radio_off"), "BANKEND radio_off") == 1 and
             _int(end.get("rows"), "BANKEND rows") == BANK_ROWS and
             _int(end.get("changed"), "BANKEND changed") == TOTAL_SAMPLES and
             _int(end.get("outside"), "BANKEND outside") == 0 and
             _int(end.get("guard"), "BANKEND guard") == 0 and
             _int(end.get("prefill_words"), "BANKEND prefill_words") == 2048 and
             _int(end.get("prefill_mismatches"), "BANKEND prefill_mismatches") == 0 and
             _int(end.get("missed_deadlines"), "BANKEND missed_deadlines") == 0 and
             _int(end.get("lease_ok"), "BANKEND lease_ok") == 1 and
             _int(end.get("prefill_crc32"), "BANKEND prefill_crc32") ==
             int(ready["prefill_crc32"], 16) and
             rows[-1]["start_us"] < acquisition_us < 8_000_000 and
             end_max_lateness <= rawburst_bank.MAX_ROW_LATENESS_US and
             end_max_lateness <= max_lateness and
             end.get("metadata_start_lateness_us_max", max_lateness) == max_lateness,
             "BANKEND or final INFO does not satisfy bank completion and radio-off gates")

    full_q = _q_raw32(payload)
    reference = tx021_reference.analyze_raw32_bytes(payload, sample_count=TOTAL_SAMPLES)
    _require(reference["payload_sha256"] == payload_sha and
             reference["payload_crc32"] == payload_crc and
             reference["q_rms"] == full_q,
             "independent TX021 reference does not match the verified full-bank q")
    row_q = [
        _q_raw32(payload[row * SAMPLES_PER_ROW * 4:(row + 1) * SAMPLES_PER_ROW * 4])
        for row in range(BANK_ROWS)
    ]
    _require(all(math.isfinite(value) for value in [full_q, *row_q]),
             "computed q value is not finite")
    return {
        "schema": BANK_Q_SCHEMA,
        "result": "PASS",
        "scientific_disposition": "NOT-ASSESSED",
        "claim_class": "DERIVED-RAW32-CODE-DOMAIN-DESCRIPTIVE",
        "inputs": {
            "payload_path": str(payload_file),
            "payload_sha256": payload_sha,
            "payload_crc32": payload_crc,
            "payload_bytes": len(payload),
            "metadata_path": str(metadata_file),
            "metadata_sha256": metadata_sha,
            "metadata_crc32": metadata_crc,
            "metadata_bytes": len(metadata),
            "bank_sidecar_path": str(sidecar_file),
            "bank_sidecar_sha256": _sha256_file(sidecar_file),
        },
        "bank": {
            "rows": BANK_ROWS,
            "samples_per_row": SAMPLES_PER_ROW,
            "total_samples": TOTAL_SAMPLES,
            "firmware_version": receipt["initial_info"]["version"],
            "period_us": period_us,
            "binary_metadata_rows_match_sidecar": True,
            "final_receiver_radio_off": True,
        },
        "metric": {
            "id": "TX021_Q_FULL_BANK_2048_V1",
            "definition": "sqrt(mean((A/512)^2 + (B/512)^2)) over all 2,048 words",
            "decode": "little-endian u32; A=bits 0..9 and B=bits 10..19 signed 10-bit; upper 12 bits ignored",
            "full_bank_q": full_q,
            "threshold": Q_THRESHOLD,
            "threshold_position": "ABOVE" if full_q > Q_THRESHOLD else "AT_OR_BELOW",
            "independent_reference": {
                "module": "python/sdr8266/tx021_reference.py",
                "function": "analyze_raw32_bytes",
                "q_rms": reference["q_rms"],
                "payload_sha256": reference["payload_sha256"],
                "payload_crc32": reference["payload_crc32"],
                "agreement": "PASS",
            },
            "row_q_values": [
                {"row": row, "sample_count": SAMPLES_PER_ROW, "q_rms": value}
                for row, value in enumerate(row_q)
            ],
            "row_threshold_applied": False,
            "interpretation_limit": (
                "full-bank scalar code-domain summary only; row q values are descriptive. "
                "This receipt does not establish source association, generic complex-I/Q meaning, "
                "an RF/sample clock, calibrated RF amplitude, or pulse timing."
            ),
        },
        "implementation": {
            "module": "python/sdr8266/raw32_bank_q.py",
            "module_sha256": _sha256_file(Path(__file__).resolve()),
            "reference_module": "python/sdr8266/tx021_reference.py",
            "reference_module_sha256": _sha256_file(Path(__file__).resolve().with_name("tx021_reference.py")),
            "reference_function": "analyze_raw32_bytes",
        },
        "validated_checks": [
            "sidecar schema and acquisition PASS",
            "32x64 fixed dimensions and binary lengths",
            "payload and metadata SHA-256 and CRC-32",
            "full-bank q agreement with independent TX021 reference implementation",
            "BANKDATA CRC binding",
            "binary metadata schedule/status and sidecar row equivalence",
            "per-row changed count and status",
            "payload marker change checks",
            "BANKEND guard/outside/lease/radio-off gates",
            "final receiver radio-off readback",
        ],
    }
