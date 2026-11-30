"""Offline binary 2-FSK burst modulation and replay for finite complex samples.

The decoder uses a phase-difference frequency discriminator. It does not need
absolute carrier phase or amplitude calibration; its sample-rate and symbol-
rate inputs remain metadata supplied by the caller.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np


PREAMBLE = 0x55
SYNC_WORD = 0xD3
SEQUENCE = 0x01
PAYLOAD = 0xA5
SYMBOL_RATE_BPS = 1.0 / 0.030
DEFAULT_DEVIATION_HZ = 120.0


def crc8(data: bytes) -> int:
    """CRC-8/ATM (poly 0x07, init/xorout 0), MSB first."""
    value = 0
    for byte in data:
        value ^= byte
        for _ in range(8):
            value = (((value << 1) ^ 0x07) if value & 0x80 else value << 1) & 0xFF
    return value


def make_frame(sequence: int = SEQUENCE, payload: int = PAYLOAD) -> bytes:
    """Build the small fixed-format 2-FSK test frame used by synthetic replay."""
    for value, name in ((sequence, "sequence"), (payload, "payload")):
        if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 255:
            raise ValueError(f"{name} must be an integer from 0 to 255")
    protected = bytes((SYNC_WORD, sequence, payload))
    return bytes((PREAMBLE, *protected, crc8(protected)))


FSK_FRAME = make_frame()


def frame_bits(frame: bytes = FSK_FRAME) -> np.ndarray:
    if not isinstance(frame, bytes) or len(frame) != 5:
        raise ValueError("2-FSK frame must contain exactly five bytes")
    return np.unpackbits(np.frombuffer(frame, dtype=np.uint8), bitorder="big")


def modulate_2fsk(bits: np.ndarray | list[int], sample_rate_hz: float,
                  symbol_rate_bps: float = SYMBOL_RATE_BPS,
                  deviation_hz: float = DEFAULT_DEVIATION_HZ, *,
                  carrier_offset_hz: float = 0.0, phase_rad: float = 0.0,
                  amplitude: float = 1.0, noise_rms: float = 0.0,
                  seed: int = 8266) -> np.ndarray:
    """Generate a continuous-phase 2-FSK sample vector for model qualification."""
    bit_values = np.asarray(bits)
    if bit_values.ndim != 1 or bit_values.size == 0 or not np.isin(bit_values, (0, 1)).all():
        raise ValueError("bits must be a non-empty one-dimensional sequence of zeroes and ones")
    parameters = (sample_rate_hz, symbol_rate_bps, deviation_hz,
                  carrier_offset_hz, phase_rad, amplitude, noise_rms)
    if not all(math.isfinite(float(value)) for value in parameters):
        raise ValueError("modulator parameters must be finite")
    if sample_rate_hz <= 0 or symbol_rate_bps <= 0 or deviation_hz <= 0:
        raise ValueError("sample rate, symbol rate and deviation must be positive")
    if sample_rate_hz / symbol_rate_bps < 5:
        raise ValueError("modulator requires at least five samples per symbol")
    if amplitude <= 0 or noise_rms < 0:
        raise ValueError("amplitude must be positive and noise_rms non-negative")
    frequencies = carrier_offset_hz + (2.0 * bit_values.astype(np.float64) - 1.0) * deviation_hz
    if np.max(np.abs(frequencies)) >= 0.45 * sample_rate_hz:
        raise ValueError("carrier offset plus deviation must stay below 0.45 of sample rate")

    boundaries = np.floor(np.arange(bit_values.size + 1) * sample_rate_hz
                          / symbol_rate_bps).astype(np.int64)
    sample_count = int(boundaries[-1])
    instantaneous = np.empty(sample_count, dtype=np.float64)
    for index, frequency in enumerate(frequencies):
        instantaneous[boundaries[index]:boundaries[index + 1]] = frequency
    phase = np.empty(sample_count, dtype=np.float64)
    phase[0] = phase_rad
    if sample_count > 1:
        phase[1:] = phase_rad + (2.0 * np.pi / sample_rate_hz) * np.cumsum(instantaneous[:-1])
    values = amplitude * np.exp(1j * phase)
    if noise_rms:
        rng = np.random.default_rng(seed)
        noise = (rng.normal(0.0, noise_rms / math.sqrt(2.0), sample_count)
                 + 1j * rng.normal(0.0, noise_rms / math.sqrt(2.0), sample_count))
        values = values + noise
    return values.astype(np.complex64)


def _check_frame(frame: bytes) -> None:
    if not isinstance(frame, bytes) or len(frame) != 5:
        raise ValueError("expected_frame must contain exactly five bytes")
    if frame[0] != PREAMBLE or frame[1] != SYNC_WORD:
        raise ValueError("expected_frame must use the fixed preamble and sync word")
    if crc8(frame[1:4]) != frame[4]:
        raise ValueError("expected_frame must have a valid CRC-8/ATM")


def decode_2fsk(iq: np.ndarray, sample_rate_hz: float,
                symbol_rate_bps: float = SYMBOL_RATE_BPS,
                deviation_hz: float = DEFAULT_DEVIATION_HZ, *,
                expected_frame: bytes = FSK_FRAME,
                clock_search_fraction: float = 0.03,
                clock_search_steps: int = 61,
                guard_fraction: float = 0.20,
                iq_sense: str = "normal") -> dict[str, Any]:
    """Decode a finite known-preamble 2-FSK frame using a differential discriminator.

    The sample start and symbol period are searched over the supplied finite
    record. A common frequency offset is estimated from the known preamble and
    sync bits; no calibrated RF frequency is reported. ``iq_sense="inverted"``
    conjugates the input to handle a reversed complex-frequency convention.
    ``iq_sense="auto"`` tries both conventions and selects the expected frame
    when one is recovered.
    """
    if iq_sense not in ("normal", "inverted", "auto"):
        raise ValueError("iq_sense must be 'normal', 'inverted', or 'auto'")
    if iq_sense == "auto":
        trials = {
            sense: decode_2fsk(
                iq, sample_rate_hz, symbol_rate_bps, deviation_hz,
                expected_frame=expected_frame,
                clock_search_fraction=clock_search_fraction,
                clock_search_steps=clock_search_steps,
                guard_fraction=guard_fraction,
                iq_sense=sense,
            )
            for sense in ("normal", "inverted")
        }

        def trial_score(result: dict[str, Any]) -> tuple[bool, bool, int, float]:
            candidate = result["selected_candidate"]
            if candidate is None:
                return False, False, -10_000, float("-inf")
            return (
                bool(candidate["expected_frame_match"]),
                bool(candidate["crc_valid"]),
                -int(candidate["preamble_sync_bit_errors"]),
                float(candidate["discriminator_quality"]),
            )

        selected_sense = max(("normal", "inverted"), key=lambda sense: trial_score(trials[sense]))
        selected = dict(trials[selected_sense])
        matched_senses = [
            sense for sense in ("normal", "inverted")
            if trials[sense]["expected_frame_match"] and trials[sense]["crc_valid"]
        ]
        sense_ambiguous = len(matched_senses) > 1
        selected["iq_sense_requested"] = "auto"
        selected["iq_sense_selected"] = "ambiguous" if sense_ambiguous else selected_sense
        selected["iq_sense_representative"] = selected_sense
        selected["iq_sense_ambiguous"] = sense_ambiguous
        selected["iq_sense_trials"] = {
            sense: {
                "result": trials[sense]["result"],
                "expected_frame_match": trials[sense]["expected_frame_match"],
                "crc_valid": trials[sense]["crc_valid"],
                "candidate_count_crc_valid": trials[sense]["candidate_count_crc_valid"],
                "selected_candidate": trials[sense]["selected_candidate"],
            }
            for sense in ("normal", "inverted")
        }
        return selected

    values = np.asarray(iq, dtype=np.complex128)
    if iq_sense == "inverted":
        values = np.conjugate(values)
    if values.ndim != 1:
        raise ValueError("I/Q input must be a one-dimensional record")
    _check_frame(expected_frame)
    if values.size < 128 or not np.isfinite(values.real).all() or not np.isfinite(values.imag).all():
        raise ValueError("I/Q input must contain at least 128 finite complex samples")
    if (not math.isfinite(sample_rate_hz) or sample_rate_hz <= 0
            or not math.isfinite(symbol_rate_bps) or symbol_rate_bps <= 0
            or not math.isfinite(deviation_hz) or deviation_hz <= 0):
        raise ValueError("sample rate, symbol rate and deviation must be finite and positive")
    if (not math.isfinite(clock_search_fraction) or not 0 <= clock_search_fraction <= 0.10
            or not isinstance(clock_search_steps, int) or isinstance(clock_search_steps, bool)
            or clock_search_steps < 3 or clock_search_steps > 401
            or not math.isfinite(guard_fraction) or not 0.05 <= guard_fraction < 0.45):
        raise ValueError("invalid bounded timing-search settings")

    nominal_period = sample_rate_hz / symbol_rate_bps
    if nominal_period < 5:
        raise ValueError("decoder requires at least five nominal samples per symbol")
    # The phase difference is principal-valued. Keep the admitted model's
    # frequencies below Nyquist with extra margin so CFO cannot hide an alias.
    if deviation_hz >= 0.40 * sample_rate_hz:
        raise ValueError("deviation must be below 0.40 of sample rate")

    adjacent = values[1:] * np.conjugate(values[:-1])
    discriminator = np.angle(adjacent) * (sample_rate_hz / (2.0 * np.pi))
    if not np.isfinite(discriminator).all():
        raise ValueError("frequency discriminator produced non-finite values")
    prefix = np.concatenate(([0.0], np.cumsum(discriminator, dtype=np.float64)))
    known_bits = frame_bits(expected_frame)
    calibration_bits = known_bits[:16].astype(bool)  # preamble plus fixed sync
    period_grid = np.linspace(nominal_period * (1.0 - clock_search_fraction),
                              nominal_period * (1.0 + clock_search_fraction),
                              clock_search_steps)
    best_sync: dict[str, Any] | None = None
    valid_frames: list[dict[str, Any]] = []
    sample_count = discriminator.size

    for period in period_grid:
        symbol_index = np.arange(known_bits.size, dtype=np.float64)
        lower = np.floor((symbol_index + guard_fraction) * period).astype(np.int64)
        upper = np.floor((symbol_index + 1.0 - guard_fraction) * period).astype(np.int64)
        usable_starts = np.arange(max(0, sample_count - int(math.ceil(known_bits.size * period)) + 1),
                                  dtype=np.int64)
        if usable_starts.size == 0:
            continue
        low_indices = usable_starts[:, None] + lower[None, :]
        high_indices = usable_starts[:, None] + upper[None, :]
        inside = high_indices <= sample_count
        if not np.all(inside):
            valid_rows = np.all(inside, axis=1)
            usable_starts = usable_starts[valid_rows]
            low_indices = low_indices[valid_rows]
            high_indices = high_indices[valid_rows]
        widths = high_indices - low_indices
        if usable_starts.size == 0 or np.any(widths <= 0):
            continue
        levels = (prefix[high_indices] - prefix[low_indices]) / widths
        calibration = levels[:, :16]
        expected_calibration = calibration_bits
        high = np.median(calibration[:, expected_calibration], axis=1)
        low = np.median(calibration[:, ~expected_calibration], axis=1)
        contrast = high - low
        threshold = (high + low) * 0.5
        cal_decisions = calibration > threshold[:, None]
        cal_errors = np.count_nonzero(cal_decisions != expected_calibration[None, :], axis=1)
        predicted = np.where(expected_calibration[None, :], high[:, None], low[:, None])
        residual = np.median(np.abs(calibration - predicted), axis=1)
        quality = contrast / np.maximum(residual, max(deviation_hz * 0.01, 1e-9))
        plausible = np.flatnonzero((cal_errors <= 1) & (contrast > 0.0))
        if plausible.size == 0:
            continue

        decoded_bits = (levels[plausible] > threshold[plausible, None]).astype(np.uint8)
        packed = np.packbits(decoded_bits, axis=1, bitorder="big")
        for local_row, packed_frame in enumerate(packed):
            payload = bytes(int(value) for value in packed_frame)
            valid_crc = crc8(payload[1:4]) == payload[4]
            matches_expected = payload == expected_frame
            row = int(plausible[local_row])
            estimated_carrier_offset = float((high[row] + low[row]) * 0.5)
            if iq_sense == "inverted":
                # The discriminator ran on conjugated samples. Report the
                # offset in the original record's complex-frequency sense.
                estimated_carrier_offset = -estimated_carrier_offset
            candidate: dict[str, Any] = {
                "frame_start_sample": int(usable_starts[row]),
                "symbol_period_samples": float(period),
                "symbol_rate_bps_estimate": float(sample_rate_hz / period),
                "preamble_sync_bit_errors": int(cal_errors[row]),
                "estimated_carrier_offset_hz_record_relative": estimated_carrier_offset,
                "estimated_deviation_hz_record_relative": float(contrast[row] * 0.5),
                "frequency_contrast_hz_record_relative": float(contrast[row]),
                "discriminator_quality": float(quality[row]),
                "frame_hex": payload.hex(),
                "sequence": payload[2],
                "payload_byte": payload[3],
                "crc8": payload[4],
                "crc_valid": bool(valid_crc),
                "expected_frame_match": bool(matches_expected),
            }
            if cal_errors[row] <= 1:
                if best_sync is None or (
                    candidate["preamble_sync_bit_errors"], -candidate["discriminator_quality"]
                ) < (best_sync["preamble_sync_bit_errors"], -best_sync["discriminator_quality"]):
                    best_sync = candidate
            if valid_crc:
                valid_frames.append(candidate)

    if valid_frames:
        matching = [candidate for candidate in valid_frames if candidate["expected_frame_match"]]
        selected = max(matching or valid_frames, key=lambda item: item["discriminator_quality"])
        result = "PASS" if selected["expected_frame_match"] else "INCONCLUSIVE"
        reason = ("expected fixed frame and CRC-8 recovered" if result == "PASS"
                  else "CRC-valid 2-FSK frame recovered, but it differs from the expected frame")
    elif best_sync is not None:
        selected = best_sync
        result = "INCONCLUSIVE"
        reason = "preamble/sync candidate found, but no CRC-valid frame"
    else:
        selected = None
        result = "FAIL"
        reason = "no bounded preamble/sync candidate found"

    return {
        "schema": "sdr8266-2fsk-replay-v1",
        "claim_class": "OFFLINE-REPLAY",
        "result": result,
        "frame_detected": selected is not None and bool(selected["crc_valid"]),
        "expected_frame_match": False if selected is None else selected["expected_frame_match"],
        "crc_valid": False if selected is None else selected["crc_valid"],
        "reason": reason,
        "selected_candidate": selected,
        "candidate_count_crc_valid": len(valid_frames),
        "sample_count": int(values.size),
        "sample_rate_hz_user_supplied": float(sample_rate_hz),
        "sample_rate_is_physical_measurement": False,
        "carrier_offset_ambiguity_hz": [-float(sample_rate_hz) / 2.0,
                                        float(sample_rate_hz) / 2.0],
        "symbol_rate_bps_nominal": float(symbol_rate_bps),
        "deviation_hz_user_supplied": float(deviation_hz),
        "nominal_samples_per_symbol": float(nominal_period),
        "clock_search_fraction": float(clock_search_fraction),
        "clock_search_steps": int(clock_search_steps),
        "guard_fraction": float(guard_fraction),
        "iq_sense_requested": iq_sense,
        "iq_sense_selected": iq_sense,
        "iq_sense_representative": iq_sense,
        "iq_sense_ambiguous": False,
        "expected_frame_hex": expected_frame.hex(),
        "scope": (
            "Finite-sample differential 2-FSK discriminator replay. Carrier offset and deviation "
            "are record-relative fits against the supplied sample-rate assumption; this result is "
            "synthetic or offline evidence only and does not calibrate RF frequency, power, bandwidth, "
            "sensitivity, spectrum, EIRP or compliance."
        ),
    }
