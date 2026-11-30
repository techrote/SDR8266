"""Validated, word-preserving CSV export for finite RAW32 captures."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import struct
from pathlib import Path
from typing import Any

from .rawburst_replay import read_raw32


CSV_SCHEMA = "sdr8266-rawburst-raw32-sample-csv/1"
CSV_COLUMNS = (
    "sample_index",
    "raw_word_uint32",
    "raw_word_hex",
    "code_a_signed10",
    "code_b_signed10",
    "i_normalized",
    "q_normalized",
    "upper_12_bits_value",
    "upper_12_bits_hex",
    "upper_12_bits_matches_0x5AA",
)
_SENTINEL_UPPER_12 = 0x5AA


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _signed10(value: int) -> int:
    value &= 0x3FF
    return value if value < 512 else value - 1024


def _safe_capture_summary(receipt: dict[str, Any]) -> dict[str, Any]:
    """Copy useful, non-unique metadata without copying hardware IDs or logs."""
    device = receipt.get("device")
    device = device if isinstance(device, dict) else {}
    return {
        "device_alias": receipt.get("device_alias"),
        "firmware": device.get("firmware"),
        "firmware_version": device.get("version"),
        "chip": device.get("chip"),
        "cpu_mhz": device.get("cpu_mhz"),
        "capture_sequence": receipt.get("capture_sequence"),
        "sample_count": receipt.get("sample_count"),
        "continuity_status": receipt.get("continuity_status"),
        "radio_state_after_capture": receipt.get("radio_state_after_capture"),
        "center_frequency_hz_nominal": receipt.get("center_frequency_hz_nominal"),
        "frequency_status": receipt.get("frequency_status"),
    }


def export_raw32_csv(input_path: str | Path, output_path: str | Path, *,
                     overwrite: bool = False) -> dict[str, Any]:
    """Export every validated RAW32 word and a provenance JSON companion.

    ``read_raw32`` remains the authority for the firmware profile, sample
    count, payload length, CRC, SHA-256, continuity receipt and radio-off
    checks. Existing outputs are preserved unless ``overwrite`` is true.
    """
    source = Path(input_path).resolve()
    output = Path(output_path).resolve()
    metadata_output = Path(str(output) + ".json")
    if source.suffix.casefold() != ".raw32":
        raise ValueError("input must be a .raw32 capture")
    if output.suffix.casefold() != ".csv":
        raise ValueError("output must use the .csv extension")
    source_receipt_path = Path(f"{source}.capture.json").resolve()
    if (output in {source, source_receipt_path} or
            metadata_output in {source, source_receipt_path}):
        raise ValueError("output paths must not replace the RAW32 payload or capture receipt")
    if not overwrite and (output.exists() or metadata_output.exists()):
        raise FileExistsError(
            "CSV or its JSON companion already exists; choose a new name or pass overwrite=True"
        )

    iq, metadata = read_raw32(source)
    payload = source.read_bytes()
    source_hash = _sha256(payload)
    if source_hash != metadata.get("source_payload_sha256"):
        raise ValueError("RAW32 payload changed during export; retry from an unchanged file")
    try:
        receipt_bytes = source_receipt_path.read_bytes()
        receipt_on_disk = json.loads(receipt_bytes.decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("RAW32 capture receipt changed or became unreadable during export") from exc
    receipt = metadata.get("source_capture_receipt")
    if not isinstance(receipt, dict) or receipt_on_disk != receipt:
        raise ValueError("RAW32 capture receipt changed during export; retry from an unchanged file")

    if len(payload) != int(iq.size) * 4:
        raise ValueError("RAW32 payload size changed during export; retry from an unchanged file")

    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(CSV_COLUMNS)
    for index, (word,) in enumerate(struct.iter_unpack("<I", payload)):
        code_a = _signed10(word)
        code_b = _signed10(word >> 10)
        upper = (word >> 20) & 0xFFF
        sample = iq[index]
        i_expected = code_a / 512.0
        q_expected = -code_b / 512.0
        if (not math.isclose(float(sample.real), i_expected, rel_tol=0.0, abs_tol=1e-6) or
                not math.isclose(float(sample.imag), q_expected, rel_tol=0.0, abs_tol=1e-6)):
            raise ValueError("RAW32 decoded samples do not match their source words")
        writer.writerow((
            index,
            word,
            f"0x{word:08X}",
            code_a,
            code_b,
            format(i_expected, ".9g"),
            format(q_expected, ".9g"),
            upper,
            f"0x{upper:03X}",
            upper == _SENTINEL_UPPER_12,
        ))
    csv_bytes = buffer.getvalue().encode("utf-8-sig")
    output_hash = _sha256(csv_bytes)
    sample_rate = metadata["sample_rate_hz_user_supplied"]
    companion = {
        "schema": CSV_SCHEMA,
        "result": "PASS",
        "source": {
            "payload_file_name": source.name,
            "payload_sha256": source_hash,
            "capture_receipt_file_name": source_receipt_path.name,
            "capture_receipt_sha256": _sha256(receipt_bytes),
            **_safe_capture_summary(receipt),
        },
        "integrity": {
            "validated_by_read_raw32": True,
            "payload_sha256_rechecked_during_export": True,
            "capture_receipt_rechecked_during_export": True,
        },
        "csv": {
            "file_name": output.name,
            "sha256": output_hash,
            "rows": int(iq.size),
            "columns": list(CSV_COLUMNS),
            "encoding": "UTF-8 with BOM; CRLF rows",
            "raw_word_encoding": "unsigned 32-bit integer, little-endian source word",
            "component_convention": "A=low signed 10 bits; B=next signed 10 bits",
            "normalization": (
                "I=A/512; Q=-B/512; dimensionless, not calibrated RF amplitude"
            ),
            "upper_bits": "bits 20..31 copied as opaque metadata; not sample extension or calibrated amplitude",
            "sentinel_match": "exact upper-12-bit equality to fixed value 0x5AA",
        },
        "sample_rate": {
            "value_hz_user_supplied": sample_rate,
            "is_physical_measurement": False,
            "interpretation": "user-supplied rate label; physical sample rate is unmeasured",
        },
        "identity_redaction": {
            "chip_id": "not copied",
            "flash_chip_id": "not copied",
            "serial_transcript": "not copied",
        },
    }
    companion_bytes = (json.dumps(companion, indent=2, sort_keys=True) + "\n").encode("utf-8")
    output.parent.mkdir(parents=True, exist_ok=True)
    metadata_output.parent.mkdir(parents=True, exist_ok=True)

    if overwrite:
        output.write_bytes(csv_bytes)
        metadata_output.write_bytes(companion_bytes)
    else:
        output_created = False
        metadata_created = False
        try:
            with output.open("xb") as stream:
                output_created = True
                stream.write(csv_bytes)
            with metadata_output.open("xb") as stream:
                metadata_created = True
                stream.write(companion_bytes)
        except Exception:
            if metadata_created:
                metadata_output.unlink(missing_ok=True)
            if output_created:
                output.unlink(missing_ok=True)
            raise
    return {
        "result": "PASS",
        "csv_file": str(output),
        "csv_sha256": output_hash,
        "companion_file": str(metadata_output),
        "sample_count": int(iq.size),
        "sample_rate_hz_user_supplied": sample_rate,
        "sample_rate_is_physical_measurement": False,
        "source_payload_sha256": source_hash,
        "source_capture_receipt_sha256": _sha256(receipt_bytes),
    }
