"""Lagged exact-word and bit-change diagnostics for validated RAW32 captures.

The analysis treats each transported 32-bit word as opaque. Lags are counts of
word indices, not calibrated time or frequency.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct
from typing import Any, Sequence

from .raw32_inspector import inspect_raw32_captures
from .rawburst_replay import read_raw32

MAX_LAG = 64
MAX_CAPTURE_COUNT = 16


def _validated_words(path: str | Path) -> tuple[list[int], dict[str, Any]]:
    """Validate through the normal replay path and bind the subsequent read."""
    source = Path(path)
    validated = inspect_raw32_captures([source])["captures"][0]
    payload = source.read_bytes()
    if hashlib.sha256(payload).hexdigest().upper() != validated["payload_sha256"]:
        raise ValueError("RAW32 payload changed after validated replay read")
    receipt_path = Path(f"{source}.capture.json")
    receipt_bytes = receipt_path.read_bytes()
    receipt_hash = hashlib.sha256(receipt_bytes).hexdigest().upper()
    if receipt_hash != validated["capture_receipt_sha256"]:
        raise ValueError("RAW32 capture receipt changed after validated replay read")
    try:
        receipt = json.loads(receipt_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("RAW32 capture receipt changed after validated replay read") from exc
    if len(payload) % 4:
        raise ValueError("RAW32 payload does not contain complete 32-bit words")
    words = [item[0] for item in struct.iter_unpack("<I", payload)]
    if len(words) != validated["sample_count"]:
        raise ValueError("RAW32 word count changed after validated replay read")
    # The receipt bytes are hashed against the prior validation pass above.
    validated["_receipt"] = receipt
    return words, validated


def _capture_lags(words: Sequence[int], max_lag: int) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for lag in range(1, min(max_lag, len(words) - 1) + 1):
        pairs = len(words) - lag
        hamming = [0] * 33
        bit_changes = [0] * 32
        exact = 0
        for left, right in zip(words, words[lag:]):
            xor = left ^ right
            distance = xor.bit_count()
            hamming[distance] += 1
            exact += xor == 0
            for bit in range(32):
                bit_changes[bit] += (xor >> bit) & 1
        result.append({
            "word_lag": lag,
            "pair_count": pairs,
            "exact_word_match_count": exact,
            "exact_word_match_fraction": exact / pairs,
            "hamming_distance_histogram_bits_0_to_32": hamming,
            "mean_hamming_distance_bits": sum(
                distance * count for distance, count in enumerate(hamming)
            ) / pairs,
            "bit_change_counts_lsb_first": bit_changes,
            "bit_change_fractions_lsb_first": [count / pairs for count in bit_changes],
        })
    return result


def analyze_raw32_lag_structure(
        paths: Sequence[str | Path], max_lag: int = MAX_LAG) -> dict[str, Any]:
    """Compute bounded lag profiles without interpreting word or sample meaning."""
    if not paths:
        raise ValueError("at least one RAW32 capture is required")
    if len(paths) > MAX_CAPTURE_COUNT:
        raise ValueError(f"at most {MAX_CAPTURE_COUNT} RAW32 captures can be analyzed at once")
    if (not isinstance(max_lag, int) or isinstance(max_lag, bool)
            or not 1 <= max_lag <= MAX_LAG):
        raise ValueError(f"max_lag must be an integer from 1 to {MAX_LAG}")

    captures: list[dict[str, Any]] = []
    for capture_index, path in enumerate(paths):
        words, validated = _validated_words(path)
        receipt = validated["_receipt"]
        device = receipt.get("device", {})
        captures.append({
            "capture_index": capture_index,
            "payload_file": Path(path).name,
            "payload_sha256": validated["payload_sha256"],
            "capture_receipt_file": Path(f"{Path(path).name}.capture.json").name,
            "capture_receipt_sha256": validated["capture_receipt_sha256"],
            "capture_sequence": validated.get("capture_sequence"),
            "sample_count": len(words),
            "firmware_profile": {
                "chip": device.get("chip"),
                "firmware": device.get("firmware"),
                "version": device.get("version"),
                "cpu_mhz": device.get("cpu_mhz"),
            },
            "declared_capture_condition_flags": {
                key: receipt.get(key) if isinstance(receipt.get(key), bool) else None
                for key in (
                    "source_off_control",
                    "source_rf_stimulus_commanded_by_capture_host",
                )
            },
            "lag_profiles": _capture_lags(words, max_lag),
        })

    replay_source = Path(read_raw32.__code__.co_filename)
    inspector_source = Path(inspect_raw32_captures.__code__.co_filename)
    return {
        "schema": "sdr8266-raw32-lag-structure/1",
        "result": "PASS",
        "scientific_disposition": "DESCRIPTIVE_ONLY",
        "capture_count": len(captures),
        "max_word_lag_requested": max_lag,
        "lag_unit": "word-index difference; physical sample clock is uncalibrated",
        "analysis_scope": (
            "Exact-word recurrence and XOR bit-change distributions at bounded word-index "
            "lags, computed on receipt-validated little-endian RAW32 transport words."
        ),
        "replicate_unit": "capture; lagged word pairs within a capture are not independent replicates",
        "interpretation_limit": (
            "No ADC, I/Q, analog-source, physical-time, frequency, calibration, or receiver-"
            "performance interpretation is made. A word lag is not converted to seconds or Hz."
        ),
        "implementation_sha256": {
            "raw32_lag_structure_module": hashlib.sha256(
                Path(__file__).read_bytes()).hexdigest().upper(),
            "raw32_word_inspector": hashlib.sha256(
                inspector_source.read_bytes()).hexdigest().upper(),
            "rawburst_replay_validator": hashlib.sha256(
                replay_source.read_bytes()).hexdigest().upper(),
        },
        "thresholds_applied": False,
        "captures": captures,
    }
