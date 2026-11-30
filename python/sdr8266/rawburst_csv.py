"""Validated, spreadsheet-friendly export for finite CAP20 captures."""

from __future__ import annotations

import csv
import hashlib
import io
import json
from pathlib import Path
from typing import Any
import zlib

import numpy as np

from .rawburst_replay import read_cap20


CSV_SCHEMA = "sdr8266-rawburst-sample-csv/1"
CSV_COLUMNS = (
    "sample_index",
    "code_a_signed10",
    "code_b_signed10",
    "i_normalized",
    "q_normalized",
)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _signed_codes(iq: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    i_codes_float = np.asarray(iq.real, dtype=np.float64) * 512.0
    b_codes_float = -np.asarray(iq.imag, dtype=np.float64) * 512.0
    if not (np.all(np.isfinite(i_codes_float)) and np.all(np.isfinite(b_codes_float))):
        raise ValueError("decoded CAP20 samples contain non-finite components")
    i_codes = np.rint(i_codes_float)
    b_codes = np.rint(b_codes_float)
    if (not np.allclose(i_codes_float, i_codes, rtol=0.0, atol=1e-6) or
            not np.allclose(b_codes_float, b_codes, rtol=0.0, atol=1e-6)):
        raise ValueError("decoded CAP20 samples do not map to integer signed-10-bit codes")
    if (np.any(i_codes < -512) or np.any(i_codes > 511) or
            np.any(b_codes < -512) or np.any(b_codes > 511)):
        raise ValueError("decoded CAP20 sample is outside signed 10-bit range")
    return i_codes.astype(np.int16), b_codes.astype(np.int16)


def _capture_integrity(payload: bytes, receipt: dict[str, Any]) -> dict[str, Any]:
    gates = receipt.get("capture_integrity_gates")
    if isinstance(gates, dict):
        failed = sorted(key for key, value in gates.items() if value is False)
        if failed:
            raise ValueError("capture receipt has failed integrity gates: " + ", ".join(failed))

    end_checks = receipt.get("capture_end_checks")
    if isinstance(end_checks, dict):
        expected = {
            "changed": receipt.get("sample_count"),
            "outside": 0,
            "guard": 0,
            "radio_off": 1,
        }
        failed = [key for key, value in expected.items()
                  if key in end_checks and end_checks.get(key) != value]
        if failed:
            raise ValueError("capture receipt has failed end checks: " + ", ".join(failed))

    crc_expected = receipt.get("payload_crc32_expected")
    crc_actual_receipt = receipt.get("payload_crc32_actual")
    crc_actual = f"{zlib.crc32(payload) & 0xFFFFFFFF:08X}"
    crc_checked = crc_expected is not None or crc_actual_receipt is not None
    if crc_checked:
        if (not isinstance(crc_expected, str) or not isinstance(crc_actual_receipt, str) or
                crc_expected.upper() != crc_actual or crc_actual_receipt.upper() != crc_actual):
            raise ValueError("CAP20 payload CRC-32 does not match its capture receipt")
    return {
        "payload_sha256_validated_by_reader": True,
        "payload_crc32_rechecked": crc_checked,
        "payload_crc32_actual": crc_actual if crc_checked else None,
        "capture_integrity_gates_validated": isinstance(gates, dict),
        "capture_end_checks_validated": isinstance(end_checks, dict),
    }


def _safe_capture_summary(receipt: dict[str, Any]) -> dict[str, Any]:
    device = receipt.get("device")
    device = device if isinstance(device, dict) else {}
    source_control = receipt.get("source_control")
    source_control = source_control if isinstance(source_control, dict) else {}
    source_status = source_control.get("start")
    source_status = source_status if isinstance(source_status, dict) else {}
    return {
        "device_alias": receipt.get("device_alias"),
        "firmware": device.get("firmware"),
        "firmware_version": device.get("version"),
        "chip": device.get("chip"),
        "cpu_mhz": device.get("cpu_mhz"),
        "channel": receipt.get("channel"),
        "center_frequency_hz_nominal": receipt.get("center_frequency_hz_nominal"),
        "frequency_status": receipt.get("frequency_status"),
        "sample_count": receipt.get("sample_count"),
        "sample_rate_hz_user_supplied": receipt.get("sample_rate_hz_user_supplied"),
        "sample_rate_is_physical_measurement": receipt.get("sample_rate_is_physical_measurement"),
        "continuity_status": receipt.get("continuity_status"),
        "source_label": receipt.get("source_label"),
        "source_off_control": receipt.get("source_off_control"),
        "source_pll_offset_units_requested": receipt.get("source_pll_offset_units_requested"),
        "receiver_pll_offset_units_requested": receipt.get("receiver_pll_offset_units_requested"),
        "source_firmware_version": source_status.get("version"),
        "source_radio_state_after_stop": source_status.get("radio"),
        "radio_state_after_capture": receipt.get("radio_state_after_capture"),
    }


def export_cap20_csv(input_path: str | Path, output_path: str | Path, *,
                     overwrite: bool = False) -> dict[str, Any]:
    """Export normalized CAP20 samples and signed component codes to CSV.

    The payload and adjacent capture receipt are validated by ``read_cap20``.
    A compact JSON companion records hashes and non-unique capture metadata.
    Existing outputs are preserved unless ``overwrite`` is explicitly true.
    """
    source = Path(input_path).resolve()
    output = Path(output_path).resolve()
    metadata_output = Path(str(output) + ".json")
    if source.suffix.casefold() != ".cap20":
        raise ValueError("input must be a .cap20 capture")
    if output.suffix.casefold() != ".csv":
        raise ValueError("output must use the .csv extension")
    source_receipt_path = Path(f"{source}.capture.json")
    if output in {source, source_receipt_path} or metadata_output in {source, source_receipt_path}:
        raise ValueError("output paths must not replace the CAP20 payload or capture receipt")
    if not overwrite and (output.exists() or metadata_output.exists()):
        raise FileExistsError("CSV or its JSON companion already exists; choose a new name or pass overwrite=True")

    iq, metadata = read_cap20(source)
    payload = source.read_bytes()
    source_hash = _sha256(payload)
    if source_hash != metadata.get("source_payload_sha256"):
        raise ValueError("CAP20 payload changed during export; retry from an unchanged file")
    receipt_bytes = source_receipt_path.read_bytes()
    try:
        receipt_on_disk = json.loads(receipt_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("capture receipt changed or became unreadable during export") from exc
    receipt = metadata.get("source_capture_receipt")
    if not isinstance(receipt, dict) or receipt_on_disk != receipt:
        raise ValueError("capture receipt changed during export; retry from an unchanged file")
    integrity = _capture_integrity(payload, receipt)
    i_codes, b_codes = _signed_codes(iq)

    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(CSV_COLUMNS)
    for index, (sample, i_code, b_code) in enumerate(zip(iq, i_codes, b_codes)):
        writer.writerow((
            index,
            int(i_code),
            int(b_code),
            format(float(sample.real), ".9g"),
            format(float(sample.imag), ".9g"),
        ))
    csv_bytes = buffer.getvalue().encode("utf-8-sig")
    output_hash = _sha256(csv_bytes)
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
        "integrity": integrity,
        "csv": {
            "file_name": output.name,
            "sha256": output_hash,
            "rows": int(iq.size),
            "columns": list(CSV_COLUMNS),
            "encoding": "UTF-8 with BOM; CRLF rows",
            "code_convention": "code_a=I*512; code_b=-Q*512; signed 10-bit",
            "normalization": "I=code_a/512; Q=-code_b/512; dimensionless, not calibrated RF amplitude",
        },
        "sample_rate": {
            "value_hz_user_supplied": metadata["sample_rate_hz_user_supplied"],
            "is_physical_measurement": False,
            "frequency_interpretation": "unmeasured replay scale; not calibrated",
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
            stream = output.open("xb")
            output_created = True
            with stream:
                stream.write(csv_bytes)
            stream = metadata_output.open("xb")
            metadata_created = True
            with stream:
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
        "sample_rate_hz_user_supplied": metadata["sample_rate_hz_user_supplied"],
        "sample_rate_is_physical_measurement": False,
        "source_payload_sha256": source_hash,
    }
