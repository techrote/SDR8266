"""Fixed, finite OOK/ASK fixture and envelope decoder for ESP8266 research."""

from __future__ import annotations

import math
from typing import Any

import numpy as np


# The upstream 100 bit/s raw-data result held each 8-ASK symbol for 30 ms.
# This one-bit-per-symbol specimen therefore runs at about 33.3 raw bit/s.
SYMBOL_DURATION_S = 0.030
SYMBOL_RATE_BPS = 1.0 / SYMBOL_DURATION_S
HARD_TX_WINDOW_MS = 1400
SYNTHETIC_SPACE_TO_MARK_RATIO = 0.0
TRAINING_PREAMBLE = 0x55
SYNC_WORD = 0xD3
FIXED_SEQUENCE = 0x01
FIXED_PAYLOAD = 0xA5
_FRAME_PREFIX = bytes((TRAINING_PREAMBLE, SYNC_WORD, FIXED_SEQUENCE, FIXED_PAYLOAD))


def crc8(data: bytes) -> int:
    """CRC-8/ATM (poly 0x07, init/xorout 0), MSB first."""
    value = 0
    for byte in data:
        value ^= byte
        for _ in range(8):
            value = (((value << 1) ^ 0x07) if value & 0x80 else value << 1) & 0xFF
    return value


FIXED_FRAME = _FRAME_PREFIX + bytes((crc8(_FRAME_PREFIX[1:]),))


def _build_profile_frame(sequence: int, payload: int) -> bytes:
    crc_input = bytes((SYNC_WORD, sequence, payload))
    return bytes((TRAINING_PREAMBLE, SYNC_WORD, sequence, payload, crc8(crc_input)))
# Closed set of wire frames implemented by TX specimen 0.1.16. Keep profile 0
# byte-for-byte compatible with 0.1.15; the later profiles differ in sequence
# and payload so a receiver must decode those fields rather than only detect ASK.
ASK_FRAME_PROFILES: dict[int, bytes] = {
    0: FIXED_FRAME,
    1: _build_profile_frame(0x02, 0x3C),
    2: _build_profile_frame(0x03, 0x96),
}
ASK_FRAME_PROFILE_NAMES = {
    0: "sequence-1-payload-a5",
    1: "sequence-2-payload-3c",
    2: "sequence-3-payload-96",
}
FRAME_DURATION_S = len(FIXED_FRAME) * 8 * SYMBOL_DURATION_S


def get_ask_frame_profile(profile_id: int) -> bytes:
    """Return one of the firmware's fixed ASK profiles; reject all other IDs."""
    if isinstance(profile_id, bool) or not isinstance(profile_id, int):
        raise ValueError("ASK frame profile ID must be an integer in 0..2")
    try:
        return ASK_FRAME_PROFILES[profile_id]
    except KeyError as exc:
        raise ValueError("ASK frame profile ID must be one of 0, 1, or 2") from exc


def byte_bits(value: int) -> list[int]:
    if not 0 <= value <= 0xFF:
        raise ValueError("frame bytes must be in 0..255")
    return [(value >> shift) & 1 for shift in range(7, -1, -1)]


def frame_bits(frame: bytes = FIXED_FRAME) -> list[int]:
    if len(frame) != 5:
        raise ValueError("the fixed OOK/ASK test frame is exactly five bytes")
    return [bit for value in frame for bit in byte_bits(value)]


def _crc8_many(prefix: np.ndarray) -> np.ndarray:
    values = np.zeros(prefix.shape[0], dtype=np.uint8)
    for column in range(prefix.shape[1]):
        values ^= prefix[:, column]
        for _ in range(8):
            values = np.where(
                (values & 0x80) != 0,
                ((values.astype(np.uint16) << 1) ^ 0x07) & 0xFF,
                (values.astype(np.uint16) << 1) & 0xFF,
            ).astype(np.uint8)
    return values


def decode_ask_frame(iq: np.ndarray, sample_rate_hz: float,
                     expected_frame: bytes = FIXED_FRAME) -> dict[str, Any]:
    """Decode a fixed OOK/ASK frame from complex IQ magnitude and CRC-8."""
    samples = np.asarray(iq, dtype=np.complex128).reshape(-1)
    if not math.isfinite(sample_rate_hz) or sample_rate_hz <= 0:
        raise ValueError("sample_rate_hz must be finite and positive")
    if samples.size < 64 or not np.isfinite(samples.real).all() or not np.isfinite(samples.imag).all():
        raise ValueError("I/Q input must contain at least 64 finite complex samples")
    return _decode_ask_envelope(
        np.abs(samples), sample_rate_hz, metric_source="complex_iq_magnitude",
        expected_frame=expected_frame,
    )


def decode_ask_envelope(envelope: np.ndarray, sample_rate_hz: float,
                        expected_frame: bytes = FIXED_FRAME) -> dict[str, Any]:
    """Decode the same fixed ASK frame from real-valued amplitude/energy samples."""
    values = np.asarray(envelope, dtype=np.float64).reshape(-1)
    if not math.isfinite(sample_rate_hz) or sample_rate_hz <= 0:
        raise ValueError("sample_rate_hz must be finite and positive")
    if values.size < 64 or not np.isfinite(values).all():
        raise ValueError("envelope input must contain at least 64 finite samples")
    return _decode_ask_envelope(
        values, sample_rate_hz, metric_source="real_envelope", expected_frame=expected_frame,
    )


def _decode_ask_envelope(envelope: np.ndarray, sample_rate_hz: float,
                         metric_source: str, expected_frame: bytes = FIXED_FRAME) -> dict[str, Any]:
    """Bounded clock search with threshold learned from the known preamble and sync."""

    if not isinstance(expected_frame, bytes) or len(expected_frame) != 5:
        raise ValueError("expected_frame must be a fixed five-byte frame")
    if expected_frame[0] != TRAINING_PREAMBLE or expected_frame[1] != SYNC_WORD:
        raise ValueError("expected_frame must use the fixed preamble and sync word")
    if crc8(expected_frame[1:4]) != expected_frame[4]:
        raise ValueError("expected_frame must have a valid CRC-8/ATM")
    expected_sequence, expected_payload = expected_frame[2:4]

    nominal_period = sample_rate_hz * SYMBOL_DURATION_S
    sync = np.asarray(byte_bits(SYNC_WORD), dtype=np.uint8)
    preamble_bits = np.asarray(byte_bits(TRAINING_PREAMBLE), dtype=np.uint8)
    calibration_bits = np.concatenate((preamble_bits, sync))
    data_weights = (1 << np.arange(7, -1, -1, dtype=np.uint16))[None, :]
    smooth_width = max(3, int(round(nominal_period * 0.30)) | 1)
    smoother = np.ones(smooth_width) / smooth_width
    # A triangular aperture covers about 60% of each symbol while leaving a
    # transition margin. It reduces E4 estimator variance without using edges.
    smoothed = np.convolve(np.convolve(envelope, smoother, mode="same"),
                           smoother, mode="same")
    best_sync: dict[str, Any] | None = None
    valid_candidates: list[dict[str, Any]] = []

    for period in np.linspace(nominal_period * 0.97, nominal_period * 1.03, 61):
        first_start = int(math.ceil(8.0 * period))
        last_start = envelope.size - int(math.ceil(31.75 * period))
        if last_start < first_start:
            continue
        starts = np.arange(first_start, last_start + 1, dtype=np.int32)
        centers = starts[:, None] + (np.arange(32, dtype=np.float64)[None, :] + 0.5) * period
        indices = np.rint(centers).astype(np.int32)
        levels = smoothed[indices]
        sync_levels = levels[:, :8]
        preamble_centers = (starts[:, None] - 8.0 * period
                            + (np.arange(8, dtype=np.float64)[None, :] + 0.5) * period)
        preamble_indices = np.rint(preamble_centers).astype(np.int32)
        preamble_levels = smoothed[preamble_indices]
        calibration_levels = np.concatenate((preamble_levels, sync_levels), axis=1)
        high = np.median(calibration_levels[:, calibration_bits == 1], axis=1)
        low = np.median(calibration_levels[:, calibration_bits == 0], axis=1)
        contrast = high - low
        threshold = (high + low) * 0.5
        sync_decisions = sync_levels > threshold[:, None]
        sync_errors = np.count_nonzero(sync_decisions != sync[None, :], axis=1)
        preamble_decisions = preamble_levels > threshold[:, None]
        preamble_errors = np.count_nonzero(preamble_decisions != preamble_bits[None, :], axis=1)
        mad = np.median(np.abs(sync_levels - np.where(sync[None, :] == 1, high[:, None], low[:, None])), axis=1)
        quality = contrast / np.maximum(mad, max(float(np.median(envelope)) * 0.05, 1e-9))

        usable = np.flatnonzero((preamble_errors == 0) & (sync_errors <= 1) & (contrast > 0))
        if usable.size == 0:
            continue
        candidate_index = usable[np.argmax(quality[usable])]
        candidate = {
            "sync_start_sample": int(starts[candidate_index]),
            "period_samples": float(period),
            "sync_errors": int(sync_errors[candidate_index]),
            "preamble_errors": int(preamble_errors[candidate_index]),
            "contrast_relative": float(contrast[candidate_index]),
            "threshold_relative": float(threshold[candidate_index]),
            "quality": float(quality[candidate_index]),
            "level_rows": levels[candidate_index].copy(),
        }
        if (best_sync is None or
                (candidate["sync_errors"], -candidate["quality"], -candidate["contrast_relative"])
                < (best_sync["sync_errors"], -best_sync["quality"], -best_sync["contrast_relative"])):
            best_sync = candidate

        # Keep one measured sync-bit error eligible for the stronger downstream
        # sequence/payload/CRC checks. The sync word is fixed and used as the
        # CRC input; payload/profile identity and CRC must still match exactly.
        sync_valid = usable
        if sync_valid.size == 0:
            continue
        tail_bits = (levels[sync_valid, 8:] > threshold[sync_valid, None]).astype(np.uint8)
        tail_bytes = (tail_bits.reshape(-1, 3, 8) * data_weights).sum(axis=2).astype(np.uint8)
        crc_input = np.column_stack((
            np.full((tail_bytes.shape[0],), SYNC_WORD, dtype=np.uint8), tail_bytes[:, :2]
        ))
        expected_crc = _crc8_many(crc_input)
        crc_ok = expected_crc == tail_bytes[:, 2]
        if not np.any(crc_ok):
            continue
        for row in np.flatnonzero(crc_ok):
            source_index = int(sync_valid[row])
            decoded = tail_bytes[row]
            candidate = {
                "sync_start_sample": int(starts[source_index]),
                "period_samples": float(period),
                "sync_errors": int(sync_errors[source_index]),
                "preamble_errors": 0,
                "contrast_relative": float(contrast[source_index]),
                "threshold_relative": float(threshold[source_index]),
                "quality": float(quality[source_index]),
                "sequence": int(decoded[0]),
                "payload_byte": int(decoded[1]),
                "crc8": int(decoded[2]),
                "decoded_bytes": bytes((SYNC_WORD, *[int(v) for v in decoded])).hex(),
                "level_rows": levels[source_index].copy(),
            }
            candidate["expected_frame_match"] = (
                candidate["sequence"] == expected_sequence
                and candidate["payload_byte"] == expected_payload
            )
            # Preserve the earlier receipt key while its meaning is now the
            # explicitly requested fixed profile rather than profile 0 only.
            candidate["fixed_frame_match"] = candidate["expected_frame_match"]
            valid_candidates.append(candidate)

    if valid_candidates:
        matching_candidates = [item for item in valid_candidates if item["expected_frame_match"]]
        selected = max(matching_candidates or valid_candidates,
                       key=lambda item: (item["quality"], item["contrast_relative"]))
        result = "PASS" if selected["expected_frame_match"] else "INCONCLUSIVE"
        if result == "PASS" and selected["sync_errors"] == 1:
            reason = "fixed profile and CRC-8 decoded with one measured sync-bit error"
        elif result == "PASS":
            reason = "fixed sync, sequence, payload and CRC-8 decoded"
        else:
            reason = "CRC-valid frame found, but it does not match the expected fixed profile"
    elif best_sync is not None:
        selected = best_sync
        result = "INCONCLUSIVE"
        reason = "sync candidate found, but no CRC-valid complete frame"
    else:
        return {
            "result": "FAIL",
            "frame_detected": False,
            "crc_valid": False,
            "reason": "no bounded sync candidate found",
            "sample_count": int(envelope.size),
            "sample_rate_hz": float(sample_rate_hz),
            "nominal_symbol_rate_bps": SYMBOL_RATE_BPS,
            "nominal_samples_per_symbol": float(nominal_period),
            "metric_source": metric_source,
            "smoothing_width_samples": smooth_width,
        }

    period = float(selected["period_samples"])
    sync_start = int(selected["sync_start_sample"])
    frame_start = sync_start - 8.0 * period
    preamble_seen = False
    if frame_start >= 0 and frame_start + 8.0 * period <= envelope.size:
        pre_centers = frame_start + (np.arange(8, dtype=np.float64) + 0.5) * period
        pre_indices = np.rint(pre_centers).astype(np.int32)
        pre_levels = smoothed[pre_indices]
        pre_bits = np.asarray(byte_bits(TRAINING_PREAMBLE), dtype=np.uint8)
        preamble_seen = bool(np.array_equal(pre_levels > selected["threshold_relative"], pre_bits))

    return {
        "result": result,
        "frame_detected": True,
        "crc_valid": "crc8" in selected,
        "reason": reason,
        "frame_start_sample_estimate": float(frame_start),
        "sync_start_sample": sync_start,
        "preamble_fully_captured": preamble_seen,
        "sync_word": f"0x{SYNC_WORD:02X}",
        "preamble_errors": int(selected.get("preamble_errors", -1)),
        "sync_errors": int(selected["sync_errors"]),
        "sequence": selected.get("sequence"),
        "payload_byte": selected.get("payload_byte"),
        "fixed_frame_match": selected.get("fixed_frame_match", False),
        "expected_frame_match": selected.get("expected_frame_match", False),
        "expected_frame_hex": expected_frame.hex(),
        "crc8": selected.get("crc8"),
        "decoded_bytes": selected.get("decoded_bytes"),
        "period_samples": period,
        "observed_symbol_rate_bps": float(sample_rate_hz / period),
        "nominal_symbol_rate_bps": SYMBOL_RATE_BPS,
        "relative_on_minus_off_contrast": float(selected["contrast_relative"]),
        "relative_decision_threshold": float(selected["threshold_relative"]),
        "timing_search_bounds_samples": [float(nominal_period * 0.97), float(nominal_period * 1.03)],
        "sample_count": int(envelope.size),
        "sample_rate_hz": float(sample_rate_hz),
        "capture_duration_s": float(envelope.size / sample_rate_hz),
        "metric_source": metric_source,
        "smoothing_width_samples": smooth_width,
    }


def synthesize_ask_capture(
    sample_rate_hz: float,
    sample_count: int = 45_000,
    frame_start_s: float = 0.004,
    symbol_duration_s: float = SYMBOL_DURATION_S,
    carrier_hz: float = 7200.0,
    amplitude: float = 0.12,
    space_to_mark_ratio: float = SYNTHETIC_SPACE_TO_MARK_RATIO,
    noise_rms: float = 0.0015,
    phase_rad: float = 0.7,
    seed: int = 8266,
    frame: bytes = FIXED_FRAME,
) -> np.ndarray:
    """Generate a fixed OOK/ASK envelope fixture in synthetic units."""
    if not math.isfinite(sample_rate_hz) or sample_rate_hz <= 0:
        raise ValueError("sample_rate_hz must be finite and positive")
    if not 64 <= sample_count <= 1_000_000:
        raise ValueError("sample_count must be in 64..1,000,000")
    if not math.isfinite(frame_start_s):
        raise ValueError("frame_start_s must be finite")
    if not 0 < symbol_duration_s <= SYMBOL_DURATION_S * 1.03:
        raise ValueError("symbol_duration_s must be in (0, 30.9 ms]")
    if (not math.isfinite(amplitude) or not math.isfinite(space_to_mark_ratio)
            or not math.isfinite(noise_rms) or amplitude < 0
            or not 0 <= space_to_mark_ratio <= 1 or noise_rms < 0):
        raise ValueError("amplitude/noise must be non-negative and space ratio in 0..1")

    rng = np.random.default_rng(seed)
    time_axis = np.arange(sample_count, dtype=np.float64) / sample_rate_hz
    noise = (rng.normal(0.0, noise_rms / math.sqrt(2), sample_count)
             + 1j * rng.normal(0.0, noise_rms / math.sqrt(2), sample_count))
    iq = noise.astype(np.complex128)
    bits = frame_bits(frame)
    for index, bit in enumerate(bits):
        start = int(math.floor((frame_start_s + index * symbol_duration_s) * sample_rate_hz))
        end = int(math.floor((frame_start_s + (index + 1) * symbol_duration_s) * sample_rate_hz))
        lo = max(0, start)
        hi = min(sample_count, end)
        if hi <= lo:
            continue
        t = time_axis[lo:hi]
        level = amplitude if bit else amplitude * space_to_mark_ratio
        iq[lo:hi] += level * np.exp(1j * (2.0 * np.pi * carrier_hz * t + phase_rad))
    return iq
