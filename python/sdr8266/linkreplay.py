"""Offline framed-link decoding for recorded complex I/Q files."""

from __future__ import annotations

import hashlib
import math
import time
from pathlib import Path
from typing import Any

from .digital import decode_frame
from .formats import read_cf32


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _payload_bit_errors(expected: bytes, actual: bytes | None) -> tuple[int | None, int, int, int]:
    """Count BER only over bits from a CRC-valid, byte-aligned comparison.

    Missing frames and CRC-failed payloads are erasures, not guessed bit errors.
    A valid but length-mismatched payload compares only its common byte prefix;
    unobserved expected bits are reported separately.
    """
    if actual is None:
        return None, 0, len(expected) * 8, 0
    compared_bytes = min(len(expected), len(actual))
    errors = sum((expected[index] ^ actual[index]).bit_count()
                 for index in range(compared_bytes))
    denominator = compared_bytes * 8
    unavailable = (len(expected) - compared_bytes) * 8
    extra_bytes = max(0, len(actual) - len(expected))
    return errors, denominator, unavailable, extra_bytes


def replay_link_capture(input_path: str | Path, samples_per_symbol: int = 8,
                        expected_payload: bytes | None = None,
                        expected_sequence: int | None = None,
                        max_cfo_cycles_per_symbol: float = 0.25) -> dict[str, Any]:
    """Decode one BPSK frame from CF32 and report integrity and replay metrics.

    Files that declare missing or dropped samples are rejected: zero-filled gaps
    must not be mistaken for a valid quiet interval or a clean demodulator input.
    """
    source = Path(input_path)
    iq, metadata = read_cf32(source)
    gap_count = metadata.get("gap_count")
    dropped_samples = metadata.get("dropped_samples")
    if (not isinstance(gap_count, int) or isinstance(gap_count, bool) or gap_count < 0
            or not isinstance(dropped_samples, int) or isinstance(dropped_samples, bool)
            or dropped_samples < 0):
        raise ValueError("capture must explicitly declare nonnegative integer gap/drop counts")
    if gap_count or dropped_samples:
        raise ValueError("cannot claim link replay from a capture with declared gaps or dropped samples")
    if (not isinstance(samples_per_symbol, int) or isinstance(samples_per_symbol, bool)
            or not 2 <= samples_per_symbol <= 128):
        raise ValueError("samples per symbol must be in 2..128")
    if expected_payload is not None and not isinstance(expected_payload, bytes):
        raise TypeError("expected payload must be bytes")
    if (expected_sequence is not None
            and (not isinstance(expected_sequence, int) or isinstance(expected_sequence, bool)
                 or not 0 <= expected_sequence <= 0xFFFFFFFF)):
        raise ValueError("expected sequence must be an integer u32")

    started = time.perf_counter()
    decoded = decode_frame(
        iq,
        samples_per_symbol,
        max_cfo_cycles_per_symbol=max_cfo_cycles_per_symbol,
    )
    decode_elapsed_s = time.perf_counter() - started
    payload_matches = (decoded.payload == expected_payload
                       if expected_payload is not None else None)
    sequence_matches = (decoded.sequence == expected_sequence
                        if expected_sequence is not None else None)
    if expected_payload is None:
        bit_errors = None
        bit_denominator = None
        bit_error_rate = None
        expected_payload_bits = None
        unavailable_payload_bits = None
        payload_length_matches = None
        extra_payload_bytes = None
    else:
        expected_payload_bits = len(expected_payload) * 8
        bit_errors, bit_denominator, unavailable_payload_bits, extra_payload_bytes = _payload_bit_errors(
            expected_payload, decoded.payload if decoded.frame_valid else None
        )
        bit_error_rate = (bit_errors / bit_denominator) if bit_denominator else None
        payload_length_matches = (
            len(decoded.payload) == len(expected_payload)
            if decoded.frame_valid and decoded.payload is not None else False
        )

    sidecar = source.with_suffix(source.suffix + ".json")
    sample_rate_hz = float(metadata["sample_rate_hz"])
    if not math.isfinite(sample_rate_hz) or sample_rate_hz <= 0:
        raise ValueError("CF32 sample rate must be finite and positive for link replay")
    success = (
        decoded.frame_valid
        and payload_matches is not False
        and sequence_matches is not False
    )
    return {
        "schema": "sdr8266-link-replay-v1",
        "result": "PASS" if success else "FAIL",
        "claim_class": "NATIVE-EXECUTED / DERIVED-SIMULATED",
        "input_file": source.name,
        "input_sha256": _sha256(source),
        "metadata_file": sidecar.name,
        "metadata_sha256": _sha256(sidecar),
        "capture_mode": metadata.get("capture_mode", "unspecified-replay"),
        "sample_rate_hz": sample_rate_hz,
        "sample_count": int(iq.size),
        "capture_duration_s": float(iq.size / sample_rate_hz),
        "samples_per_symbol": samples_per_symbol,
        "max_cfo_cycles_per_symbol": max_cfo_cycles_per_symbol,
        "estimated_cfo_cycles_per_symbol": decoded.cfo_cycles_per_symbol,
        "estimated_cfo_hz": (
            decoded.cfo_cycles_per_symbol * sample_rate_hz / samples_per_symbol
        ),
        "frame_detected": decoded.sequence is not None,
        "sequence": decoded.sequence,
        "expected_sequence": expected_sequence,
        "sequence_matches": sequence_matches,
        "frames_expected": 1,
        "frames_detected": int(decoded.sequence is not None),
        "frames_crc_valid": int(decoded.frame_valid),
        "frame_errors": int(not success),
        "frame_error_rate": float(not success),
        "crc_valid": decoded.frame_valid,
        "payload_bytes": len(decoded.payload) if decoded.payload is not None else None,
        "payload_sha256": (hashlib.sha256(decoded.payload).hexdigest()
                           if decoded.payload is not None else None),
        "expected_payload_matches": payload_matches,
        "payload_length_matches": payload_length_matches,
        "payload_bits_expected": expected_payload_bits,
        "payload_bit_errors": bit_errors,
        "payload_bit_denominator": bit_denominator,
        "payload_ber": bit_error_rate,
        "payload_bits_unavailable": unavailable_payload_bits,
        "extra_payload_bytes": extra_payload_bytes,
        "preamble_bit_errors": decoded.bit_errors,
        "frame_sample_offset": decoded.sample_offset,
        "host_decode_latency_s": decode_elapsed_s,
        "offered_payload_rate_bps": (
            len(expected_payload) * 8 / (iq.size / sample_rate_hz)
            if expected_payload is not None else None
        ),
        "crc_valid_payload_goodput_bps": (
            len(decoded.payload) * 8 / (iq.size / sample_rate_hz)
            if decoded.frame_valid and decoded.payload is not None else 0.0
        ),
        "gap_count": gap_count,
        "dropped_samples": dropped_samples,
        "rf_or_hardware_used": False,
        "scope": (
            "One-frame CF32 offline replay. BER is conditional on CRC-valid, byte-aligned "
            "decoded payload bits; missing/CRC-failed payload bits are reported as unavailable "
            "and frame errors separately. Decode latency is host execution time, not radio or "
            "end-to-end latency."
        ),
    }
