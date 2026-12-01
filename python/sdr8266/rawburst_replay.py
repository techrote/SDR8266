"""Validated replay of finite ESP8266 CAP20 raw-I/Q captures."""

from __future__ import annotations

import hashlib
import json
import math
import struct
import zlib
from pathlib import Path
from typing import Any

import numpy as np

from .rawburst import decode_cap20, decode_raw32


CAP20_ENCODING = "cap20-lsb-first-signed-10-bit-A-B"
CAP20_CONVENTION = "I=A/512, Q=-B/512"
CAP20_NORMALIZATION = "dimensionless signed 10-bit codes; not calibrated RF amplitude"
RAW32_ENCODING = "raw32-le-u32"
RAW32_NORMALIZATION = (
    "dimensionless signed 10-bit A/B codes from low 20 word bits; upper 12 bits are opaque"
)


def _raw32_prefill_crc32(prefill: str, sequence: int) -> int:
    """Recompute the fixed 2,048-word 0.1.9 prefill CRC from its token."""
    if prefill not in {"5AA", "A55"} or sequence <= 0:
        raise ValueError("invalid 0.1.9 RAW32 prefill CRC token")
    marker = (int(prefill, 16) << 20) | (0x00050000 ^ ((sequence & 0xFFF) << 4))
    crc = 0
    for index in range(2048):
        crc = zlib.crc32(struct.pack("<I", marker ^ index), crc)
    return crc & 0xFFFFFFFF


def _capture_receipt_path(payload_path: Path) -> Path:
    return Path(f"{payload_path}.capture.json")


def read_cap20(path: str | Path) -> tuple[np.ndarray, dict[str, Any]]:
    """Read CAP20 only when its adjacent capture receipt validates the payload.

    CAP20 is a packed finite capture, not a self-describing stream. The receipt
    therefore supplies the sample count and explicitly user-supplied sample
    rate, and its digest binds those claims to the selected bytes.
    """
    src = Path(path)
    if src.suffix.lower() != ".cap20":
        raise ValueError("rawburst replay requires a .cap20 payload")
    receipt_path = _capture_receipt_path(src)
    if not receipt_path.is_file():
        raise ValueError(f"capture receipt is required: {receipt_path.name}")
    try:
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read CAP20 capture receipt: {exc}") from exc
    if not isinstance(receipt, dict):
        raise ValueError("CAP20 capture receipt must contain a JSON object")
    if receipt.get("result") != "PASS":
        raise ValueError("CAP20 capture receipt must report result PASS")
    if receipt.get("encoding") != CAP20_ENCODING:
        raise ValueError("unsupported CAP20 encoding in capture receipt")
    if receipt.get("complex_convention") != CAP20_CONVENTION:
        raise ValueError("unsupported complex convention in capture receipt")
    if receipt.get("normalization") != CAP20_NORMALIZATION:
        raise ValueError("unsupported sample normalization in capture receipt")
    if receipt.get("sample_rate_is_physical_measurement") is not False:
        raise ValueError("CAP20 receipt must identify the sample rate as unmeasured")
    continuity = receipt.get("continuity_status")
    if not isinstance(continuity, str) or not continuity.strip():
        raise ValueError("CAP20 receipt must describe capture continuity")
    if receipt.get("radio_state_after_capture") != "off":
        raise ValueError("CAP20 capture receipt must confirm radio-off after capture")

    sample_count = receipt.get("sample_count")
    if (not isinstance(sample_count, int) or isinstance(sample_count, bool)
            or not 1 <= sample_count <= 2048):
        raise ValueError("CAP20 receipt sample_count must be an integer from 1 to 2048")
    sample_rate_value = receipt.get("sample_rate_hz_user_supplied")
    if isinstance(sample_rate_value, bool) or not isinstance(sample_rate_value, (int, float)):
        raise ValueError("CAP20 receipt must provide a numeric user-supplied sample rate")
    try:
        sample_rate_hz = float(sample_rate_value)
    except (OverflowError, ValueError) as exc:
        raise ValueError("CAP20 user-supplied sample rate must be finite and positive") from exc
    if not math.isfinite(sample_rate_hz) or sample_rate_hz <= 0:
        raise ValueError("CAP20 user-supplied sample rate must be finite and positive")

    expected_payload_bytes = (sample_count * 20 + 7) // 8
    payload_bytes = receipt.get("payload_bytes")
    if (not isinstance(payload_bytes, int) or isinstance(payload_bytes, bool)
            or payload_bytes != expected_payload_bytes):
        raise ValueError("CAP20 receipt payload length does not match its sample count")
    if src.stat().st_size != expected_payload_bytes:
        raise ValueError("CAP20 payload length does not match its capture receipt")
    payload = src.read_bytes()
    if len(payload) != expected_payload_bytes:
        raise ValueError("CAP20 payload length does not match its capture receipt")
    expected_digest = receipt.get("payload_sha256")
    actual_digest = hashlib.sha256(payload).hexdigest().upper()
    if (not isinstance(expected_digest, str) or len(expected_digest) != 64
            or expected_digest.upper() != actual_digest):
        raise ValueError("CAP20 payload SHA-256 does not match its capture receipt")

    iq, decode = decode_cap20(payload, sample_count)
    metadata: dict[str, Any] = {
        "source_format": CAP20_ENCODING,
        "sample_rate_hz": sample_rate_hz,
        "sample_rate_hz_user_supplied": sample_rate_hz,
        "sample_rate_is_physical_measurement": False,
        "sample_rate_basis": "user-supplied; physical sample clock unmeasured",
        "sample_count": int(iq.size),
        "iq_order": "I,Q",
        "complex_convention": CAP20_CONVENTION,
        "scale": CAP20_NORMALIZATION,
        "normalization": CAP20_NORMALIZATION,
        "capture_mode": "finite rawburst CAP20 replay",
        "gap_count": None,
        "dropped_samples": None,
        "continuity_status": continuity,
        "claim_class": receipt.get("claim_class"),
        "center_frequency_hz_nominal": receipt.get("center_frequency_hz_nominal"),
        "frequency_status": receipt.get("frequency_status"),
        "source_payload_file": str(src),
        "source_payload_sha256": actual_digest,
        "source_capture_receipt_file": str(receipt_path),
        "source_capture_receipt": receipt,
        "decode": decode,
    }
    return iq, metadata


def read_raw32(path: str | Path) -> tuple[np.ndarray, dict[str, Any]]:
    """Read RAW32 only after receipt, exact length, CRC, hash and off-state checks."""
    src = Path(path)
    if src.suffix.lower() != ".raw32":
        raise ValueError("rawburst replay requires a .raw32 payload")
    receipt_path = _capture_receipt_path(src)
    if not receipt_path.is_file():
        raise ValueError(f"capture receipt is required: {receipt_path.name}")
    try:
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read RAW32 capture receipt: {exc}") from exc
    if not isinstance(receipt, dict):
        raise ValueError("RAW32 capture receipt must contain a JSON object")
    if receipt.get("result") != "PASS":
        raise ValueError("RAW32 capture receipt must report result PASS")
    if receipt.get("encoding") != RAW32_ENCODING:
        raise ValueError("unsupported RAW32 encoding in capture receipt")
    if receipt.get("complex_convention") != CAP20_CONVENTION:
        raise ValueError("unsupported RAW32 complex convention in capture receipt")
    if receipt.get("normalization") != RAW32_NORMALIZATION:
        raise ValueError("unsupported RAW32 normalization in capture receipt")
    device = receipt.get("device")
    if (not isinstance(device, dict) or
            device.get("firmware") != "sdr8266-rawburst" or
            device.get("version") not in {"0.1.7", "0.1.9"} or
            device.get("chip") != "ESP8266EX" or device.get("cpu_mhz") != 80 or
            device.get("flash_bytes") != 4_194_304 or
            device.get("capture_map_safe") is not True or
            device.get("raw32_capable") is not True or
            device.get("raw32_encoding") != RAW32_ENCODING):
        raise ValueError("RAW32 receipt must identify a firmware profile advertising this encoding")
    if device.get("version") == "0.1.9":
        protocol = receipt.get("raw32_prepare_go")
        ready = protocol.get("ready") if isinstance(protocol, dict) else None
        ready_wire = protocol.get("ready_wire_fields") if isinstance(protocol, dict) else None
        end_wire = protocol.get("end_wire_fields") if isinstance(protocol, dict) else None
        if not isinstance(ready_wire, dict) or not isinstance(end_wire, dict):
            raise ValueError("RAW32 0.1.9 receipt must preserve the complete READY and END wire fields")
        sequence = receipt.get("capture_sequence")
        prefill = ready.get("prefill") if isinstance(ready, dict) else None
        if not isinstance(sequence, int) or isinstance(sequence, bool):
            raise ValueError("RAW32 0.1.9 receipt must contain a numeric capture sequence")
        expected_prefill_crc = f"{_raw32_prefill_crc32(prefill, sequence):08X}"
        token_gates = {
            "go_attempted": isinstance(protocol, dict) and protocol.get("go_attempted") is True,
            "go_write_complete": isinstance(protocol, dict) and protocol.get("go_write_complete") is True,
            "ready_record": isinstance(ready, dict) and ready.get("result") == "READY",
            "ready_sequence": isinstance(ready, dict) and ready.get("sequence") == receipt.get("capture_sequence"),
            "trailer_sequence": isinstance(protocol, dict) and protocol.get("trailer_sequence") == receipt.get("capture_sequence"),
            "ready_nonce": isinstance(ready, dict) and isinstance(ready.get("nonce"), str),
            "trailer_nonce": isinstance(protocol, dict) and protocol.get("trailer_nonce") == ready.get("nonce") if isinstance(ready, dict) else False,
            "prefill": isinstance(ready, dict) and ready.get("prefill") in {"5AA", "A55"},
            "prefill_crc_echo": (isinstance(ready, dict) and
                                 ready.get("prefill_crc32") == expected_prefill_crc and
                                 ready.get("prefill_crc32_host_expected") == expected_prefill_crc),
            "ready_wire_token": (
                ready_wire.get("seq") == str(sequence) and
                ready_wire.get("nonce") == ready.get("nonce") and
                ready_wire.get("count") == str(receipt.get("sample_count")) and
                ready_wire.get("prefill") == prefill and
                ready_wire.get("crc32") == expected_prefill_crc and
                ready_wire.get("lease_ms") == "1500" and
                ready_wire.get("prefill_words") == "2048" and
                ready_wire.get("prefill_mismatches") == "0"),
            "end_wire_echo": (
                end_wire.get("seq") == str(sequence) and
                end_wire.get("nonce") == ready.get("nonce") and
                end_wire.get("prefill") == prefill and
                end_wire.get("changed") == str(receipt.get("sample_count")) and
                end_wire.get("outside") == "0" and end_wire.get("guard") == "0" and
                end_wire.get("radio_off") == "1" and
                end_wire.get("prefill_words") == "2048" and
                end_wire.get("prefill_mismatches") == "0" and
                end_wire.get("prefill_crc32") == expected_prefill_crc),
            "source_scope": isinstance(protocol, dict) and protocol.get("source_association_scope") is not None,
        }
        failed_token_gates = [name for name, passed in token_gates.items() if not passed]
        if failed_token_gates:
            raise ValueError(
                "RAW32 0.1.9 receipt must bind its one-shot READY/GO token and trailer; "
                f"failed: {', '.join(failed_token_gates)}"
            )
        if device.get("raw32_prepare_go") is not True or device.get("raw32_ready_lease_ms") != 1500:
            raise ValueError("RAW32 0.1.9 device identity omits its READY/GO lease capability")
        if receipt.get("source_off_control") is True:
            source_gate = receipt.get("source_state_gate", {})
            source_status = receipt.get("source_off_status", {})
            before = source_status.get("before_receiver_init", {})
            prepared = source_status.get("after_receiver_prepare", {})
            after = source_status.get("after_capture", {})
            if (source_gate.get("result") != "PASS" or
                    source_status.get("radio_off_verified") is not True or
                    before.get("radio") != "off" or prepared.get("radio") != "off" or
                    after.get("result") != "PASS" or
                    after.get("radio_off_verified") is not True or
                    after.get("firmware", {}).get("radio") != "off"):
                raise ValueError("RAW32 0.1.9 source-off control lacks three verified radio-off status checks")
        elif receipt.get("source_rf_stimulus_commanded_by_capture_host") is True:
            control = receipt.get("source_control", {})
            gate = control.get("capture_gate_check", {})
            admission = control.get("capture_gate_go_admission", {})
            finish = control.get("finish", {})
            if (not isinstance(control.get("start"), dict) or
                    gate.get("tx_active_readback") is not True or
                    gate.get("tone_gate_register_readback") is not True or
                    admission.get("result") != "PASS" or
                    not isinstance(admission.get("estimated_remaining_after_go_line_us"), int) or
                    admission.get("estimated_remaining_after_go_line_us", 0) < 10_000 or
                    finish.get("shutdown_checks_passed") is not True):
                raise ValueError("RAW32 0.1.9 active source receipt lacks gate, GO admission, or stop checks")
        else:
            raise ValueError("RAW32 0.1.9 receipt does not declare active or source-off operation")
    if receipt.get("payload_crc32_algorithm") != (
            "CRC-32/ISO-HDLC over all four little-endian bytes per sample word"):
        raise ValueError("RAW32 receipt must identify the full-word CRC-32 algorithm")
    if receipt.get("sample_rate_is_physical_measurement") is not False:
        raise ValueError("RAW32 receipt must identify the sample rate as unmeasured")
    continuity = receipt.get("continuity_status")
    if not isinstance(continuity, str) or not continuity.strip():
        raise ValueError("RAW32 receipt must describe capture continuity")
    if receipt.get("radio_state_after_capture") != "off":
        raise ValueError("RAW32 capture receipt must confirm radio-off after capture")
    checks = receipt.get("capture_end_checks")
    sample_count = receipt.get("sample_count")
    if (not isinstance(sample_count, int) or isinstance(sample_count, bool)
            or not 1 <= sample_count <= 2048):
        raise ValueError("RAW32 receipt sample_count must be an integer from 1 to 2048")
    if receipt.get("received_sample_count") != sample_count:
        raise ValueError("RAW32 receipt received sample count does not match sample_count")
    if not isinstance(checks, dict) or (
            checks.get("changed") != sample_count or checks.get("outside") != 0 or
            checks.get("guard") != 0 or checks.get("radio_off") != 1):
        raise ValueError("RAW32 receipt capture-end checks must pass count, guard and radio-off gates")
    sequence = receipt.get("capture_sequence")
    if not isinstance(sequence, int) or isinstance(sequence, bool) or sequence <= 0:
        raise ValueError("RAW32 receipt must contain a positive capture sequence")

    sample_rate_value = receipt.get("sample_rate_hz_user_supplied")
    if isinstance(sample_rate_value, bool) or not isinstance(sample_rate_value, (int, float)):
        raise ValueError("RAW32 receipt must provide a numeric user-supplied sample rate")
    try:
        sample_rate_hz = float(sample_rate_value)
    except (TypeError, OverflowError, ValueError) as exc:
        raise ValueError("RAW32 receipt must provide a numeric user-supplied sample rate") from exc
    if not math.isfinite(sample_rate_hz) or sample_rate_hz <= 0:
        raise ValueError("RAW32 user-supplied sample rate must be finite and positive")

    expected_payload_bytes = sample_count * 4
    payload_bytes = receipt.get("payload_bytes")
    if (not isinstance(payload_bytes, int) or isinstance(payload_bytes, bool)
            or payload_bytes != expected_payload_bytes):
        raise ValueError("RAW32 receipt payload length does not match its sample count")
    if src.stat().st_size != expected_payload_bytes:
        raise ValueError("RAW32 payload length does not match its capture receipt")
    payload = src.read_bytes()
    expected_crc = receipt.get("payload_crc32_expected")
    actual_crc = zlib.crc32(payload) & 0xFFFFFFFF
    received_crc = receipt.get("payload_crc32_actual")
    crc_hex = f"{actual_crc:08X}"
    if (not isinstance(expected_crc, str) or expected_crc.upper() != crc_hex or
            not isinstance(received_crc, str) or received_crc.upper() != crc_hex):
        raise ValueError("RAW32 payload CRC-32 does not match its capture receipt")
    actual_digest = hashlib.sha256(payload).hexdigest().upper()
    expected_digest = receipt.get("payload_sha256")
    if (not isinstance(expected_digest, str) or len(expected_digest) != 64
            or expected_digest.upper() != actual_digest):
        raise ValueError("RAW32 payload SHA-256 does not match its capture receipt")

    iq, decode = decode_raw32(payload, sample_count)
    metadata: dict[str, Any] = {
        "source_format": RAW32_ENCODING,
        "sample_rate_hz": sample_rate_hz,
        "sample_rate_hz_user_supplied": sample_rate_hz,
        "sample_rate_is_physical_measurement": False,
        "sample_rate_basis": "user-supplied; physical sample clock unmeasured",
        "sample_count": int(iq.size),
        "iq_order": "I,Q",
        "complex_convention": CAP20_CONVENTION,
        "normalization": RAW32_NORMALIZATION,
        "capture_mode": "finite rawburst RAW32 replay; upper 12 word bits are opaque",
        "gap_count": None,
        "dropped_samples": None,
        "continuity_status": continuity,
        "claim_class": receipt.get("claim_class"),
        "center_frequency_hz_nominal": receipt.get("center_frequency_hz_nominal"),
        "frequency_status": receipt.get("frequency_status"),
        "capture_sequence": sequence,
        "source_payload_file": str(src),
        "source_payload_sha256": actual_digest,
        "source_capture_receipt_file": str(receipt_path),
        "source_capture_receipt": receipt,
        "decode": decode,
    }
    return iq, metadata
