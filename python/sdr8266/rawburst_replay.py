"""Validated replay of finite ESP8266 CAP20 raw-I/Q captures."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any

import numpy as np

from .rawburst import decode_cap20


CAP20_ENCODING = "cap20-lsb-first-signed-10-bit-A-B"
CAP20_CONVENTION = "I=A/512, Q=-B/512"
CAP20_NORMALIZATION = "dimensionless signed 10-bit codes; not calibrated RF amplitude"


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
