"""Training-only complex IQ_EST ASK replay for the fixed ESP8266 link profile.

The known 0x55 preamble and 0xD3 sync word are the only symbols used to search
frame timing, fit carrier phase drift, estimate the complex mark/space vector,
and set the projection threshold. Sequence, payload and CRC bits are decoded
after those choices are frozen. This is an offline estimator-code decoder, not
a claim that IQ_EST values are raw ADC samples or calibrated RF amplitude.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from .ask import (
    SYMBOL_DURATION_S,
    SYNC_WORD,
    TRAINING_PREAMBLE,
    byte_bits,
    crc8,
)


# Frozen before replaying the physical matrix. The period range matches the
# existing bounded ASK timing search; every legal integer first-sample index is
# considered. Training data is always the protocol's 16 fixed preamble/sync
# symbols. No payload samples participate in these choices.
PERIOD_TOLERANCE = 0.03
PERIOD_STEPS = 61
APERTURE_FRACTIONS = (0.10, 0.90)
APERTURE_POINTS = 17
TRAINING_BYTES = bytes((TRAINING_PREAMBLE, SYNC_WORD))
TRAINING_BITS = np.asarray(
    [bit for value in TRAINING_BYTES for bit in byte_bits(value)], dtype=np.uint8,
)
_TRAINING_MARKS = np.flatnonzero(TRAINING_BITS == 1)
_TRAINING_SPACES = np.flatnonzero(TRAINING_BITS == 0)
_TRAINING_TRANSITIONS = np.flatnonzero(TRAINING_BITS[:-1] != TRAINING_BITS[1:])
_EDGE_OFFSETS = np.asarray((-0.03, 0.03), dtype=np.float64)
_FRAME_BITS = 40


def _complex(values: Any, name: str, *, minimum: int = 1) -> np.ndarray:
    array = np.asarray(values, dtype=np.complex128).reshape(-1)
    if (array.size < minimum or not np.isfinite(array.real).all()
            or not np.isfinite(array.imag).all()):
        raise ValueError(f"{name} must contain at least {minimum} finite complex samples")
    return array


def _expected_frame(value: bytes | None) -> bytes | None:
    if value is None:
        return None
    if (not isinstance(value, bytes) or len(value) != 5
            or value[0] != TRAINING_PREAMBLE or value[1] != SYNC_WORD
            or crc8(value[1:4]) != value[4]):
        raise ValueError("expected_frame must be a valid five-byte 0x55/0xD3 ASK frame")
    return value


def _symbol_samples(iq: np.ndarray, starts: np.ndarray, period: float,
                    symbols: np.ndarray, aperture: np.ndarray) -> np.ndarray:
    offsets = (symbols[None, :, None] + aperture[None, None, :]) * period
    indices = np.rint(starts[:, None, None] + offsets).astype(np.int64)
    indices = np.clip(indices, 0, iq.size - 1)
    return iq[indices]


def _symbol_means(iq: np.ndarray, starts: np.ndarray, period: float,
                  symbols: np.ndarray, aperture: np.ndarray) -> np.ndarray:
    return np.mean(_symbol_samples(iq, starts, period, symbols, aperture), axis=2)


def _phase_fit(mark_levels: np.ndarray, period: float,
               sample_rate_hz: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Fit phase versus time using only known mark symbols in the training word."""
    mark_phase = np.unwrap(np.angle(mark_levels), axis=1)
    mark_weight = np.maximum(np.abs(mark_levels), 1e-9)
    mark_times = (_TRAINING_MARKS.astype(np.float64) + 0.5) * period / sample_rate_hz
    time_origin = float(np.mean(mark_times))
    t = mark_times - time_origin
    design = np.column_stack((np.ones(t.size), t, t * t))
    # Vectorized weighted least squares. A tiny diagonal floor keeps a silent or
    # noise-only candidate well-defined; such candidates still have to pass the
    # fixed preamble/sync decision gate and held-out CRC.
    normal = np.einsum("ji,bj,jk->bik", design, mark_weight, design, optimize=True)
    rhs = np.einsum("ji,bj,bj->bi", design, mark_weight, mark_phase, optimize=True)
    normal += np.eye(3, dtype=np.float64)[None, :, :] * 1e-12
    coefficients = np.linalg.solve(normal, rhs[..., None])[..., 0]
    fitted = np.einsum("ji,bi->bj", design, coefficients, optimize=True)
    residual = mark_phase - fitted
    phase_rms = np.sqrt(
        np.sum(mark_weight * residual * residual, axis=1)
        / np.maximum(np.sum(mark_weight, axis=1), 1e-12)
    )
    return coefficients, phase_rms, np.asarray(time_origin)


def _phase_at_symbols_full(coefficients: np.ndarray, time_origin_s: float,
                           period: float, sample_rate_hz: float,
                           symbols: np.ndarray) -> np.ndarray:
    times = (symbols.astype(np.float64) + 0.5) * period / sample_rate_hz
    t = times - time_origin_s
    return (coefficients[:, 0, None] + coefficients[:, 1, None] * t[None, :]
            + coefficients[:, 2, None] * (t[None, :] ** 2))


def _crc_payload(bits: np.ndarray) -> tuple[bytes, int, bool]:
    tail = bits.astype(np.uint8).reshape(3, 8)
    weights = (1 << np.arange(7, -1, -1, dtype=np.uint16))[None, :]
    decoded = bytes((tail * weights).sum(axis=1).astype(np.uint8).tolist())
    sequence, payload, received_crc = decoded
    return decoded, int(received_crc), crc8(bytes((SYNC_WORD, sequence, payload))) == received_crc


def _candidate_key(candidate: dict[str, Any]) -> tuple[float, ...]:
    # Fixed protocol rule: exact preamble is required; at most one sync error
    # is tolerated, matching the existing fixed-frame method. Among equal-error
    # candidates, prefer transition timing, then training-aperture accuracy and
    # normalized separation. Every score is calculated from the 16 training
    # symbols only.
    return (
        float(candidate["preamble_errors"]),
        float(candidate["sync_errors"]),
        -float(candidate["training_edge_accuracy"]),
        -float(candidate["training_edge_margin"]),
        -float(candidate["training_sample_accuracy"]),
        -float(candidate["training_quality"]),
        -float(candidate["training_contrast"]),
        float(candidate["start_sample"]),
        float(candidate["period_samples"]),
    )


def decode_complex_ask_training(
        iq: Any,
        sample_rate_hz: float,
        *,
        baseline_iq: Any | None = None,
        expected_frame: bytes | None = None,
) -> dict[str, Any]:
    """Decode a fixed 40-symbol ASK frame from complex IQ_EST samples.

    The search is fixed to 121 symbol-period candidates over ±3% of the
    nominal 30 ms period and every legal integer first-sample index. The
    complex phase model and mark/space projection use only symbols 0..15
    (0x55 preamble + 0xD3 sync). Symbols 16..39 are classified only after the
    training result is fixed; their sequence, payload and CRC are never used to
    select timing, phase correction, vector direction or threshold.

    A matched radio-off capture may be supplied as ``baseline_iq``. Its mean is
    subtracted from IQ before processing, following the existing paired IQ/E4
    analysis convention. With no control supplied, the mean is zero and callers
    should state that limitation in their result context.
    """
    samples = _complex(iq, "iq", minimum=64)
    capture_sample_count = int(samples.size)
    expected = _expected_frame(expected_frame)
    if (isinstance(sample_rate_hz, bool) or not isinstance(sample_rate_hz, (int, float))
            or not math.isfinite(float(sample_rate_hz)) or float(sample_rate_hz) <= 0):
        raise ValueError("sample_rate_hz must be positive and finite")
    rate = float(sample_rate_hz)
    if baseline_iq is None:
        dc = 0j
    else:
        baseline = _complex(baseline_iq, "baseline_iq", minimum=16)
        dc = complex(float(np.mean(baseline.real)), float(np.mean(baseline.imag)))
    corrected = samples - dc

    nominal_period = rate * SYMBOL_DURATION_S
    periods = np.linspace(
        nominal_period * (1.0 - PERIOD_TOLERANCE),
        nominal_period * (1.0 + PERIOD_TOLERANCE),
        PERIOD_STEPS,
        dtype=np.float64,
    )
    aperture = np.linspace(
        APERTURE_FRACTIONS[0], APERTURE_FRACTIONS[1], APERTURE_POINTS,
        dtype=np.float64,
    )
    training_symbols = np.arange(TRAINING_BITS.size, dtype=np.int64)
    best: dict[str, Any] | None = None

    for period in periods:
        frame_span = int(math.ceil(_FRAME_BITS * float(period)))
        last_start = corrected.size - frame_span
        if last_start < 0:
            continue
        starts = np.arange(last_start + 1, dtype=np.int64)
        training_samples = _symbol_samples(
            corrected, starts, float(period), training_symbols, aperture,
        )
        levels = np.mean(training_samples, axis=2)
        mark_levels = levels[:, _TRAINING_MARKS]
        coefficients, phase_rms, phase_origin = _phase_fit(mark_levels, float(period), rate)
        phase = _phase_at_symbols_full(
            coefficients, float(phase_origin), float(period), rate, training_symbols,
        )
        rotated = levels * np.exp(-1j * phase)
        mark_centroid = np.mean(rotated[:, _TRAINING_MARKS], axis=1)
        space_centroid = np.mean(rotated[:, _TRAINING_SPACES], axis=1)
        delta = mark_centroid - space_centroid
        contrast = np.abs(delta)
        safe_contrast = np.maximum(contrast, 1e-12)
        unit = delta / safe_contrast
        projected = np.real(rotated * np.conjugate(unit[:, None]))
        mark_projection = np.mean(projected[:, _TRAINING_MARKS], axis=1)
        space_projection = np.mean(projected[:, _TRAINING_SPACES], axis=1)
        threshold = (mark_projection + space_projection) / 2.0
        decisions = projected > threshold[:, None]
        preamble_errors = np.count_nonzero(
            decisions[:, :8] != TRAINING_BITS[None, :8], axis=1,
        )
        sync_errors = np.count_nonzero(
            decisions[:, 8:] != TRAINING_BITS[None, 8:], axis=1,
        )
        expected_projection = np.where(
            TRAINING_BITS[None, :] == 1,
            mark_projection[:, None],
            space_projection[:, None],
        )
        symbol_times = (
            training_symbols[None, :, None] + aperture[None, None, :]
        ) * float(period) / rate - float(phase_origin)
        sample_phase = (
            coefficients[:, 0, None, None]
            + coefficients[:, 1, None, None] * symbol_times
            + coefficients[:, 2, None, None] * (symbol_times ** 2)
        )
        rotated_samples = training_samples * np.exp(-1j * sample_phase)
        sample_projection = np.real(rotated_samples * np.conjugate(unit[:, None, None]))
        expected_sample_projection = expected_projection[:, :, None]
        residual = np.abs(sample_projection - expected_sample_projection)
        mad = np.median(residual, axis=(1, 2))
        quality = contrast / np.maximum(mad, 1e-9)
        sample_accuracy = np.mean(
            (sample_projection > threshold[:, None, None])
            == TRAINING_BITS[None, :, None], axis=(1, 2),
        )
        edge_relative_samples = (
            _TRAINING_TRANSITIONS[:, None] + 1.0 + _EDGE_OFFSETS[None, :]
        )
        edge_indices = np.rint(
            starts[:, None, None] + edge_relative_samples[None, :, :] * float(period)
        ).astype(np.int64)
        edge_indices = np.clip(edge_indices, 0, corrected.size - 1)
        edge_samples = corrected[edge_indices]
        edge_times = (
            edge_relative_samples[None, :, :] * float(period) / rate
            - float(phase_origin)
        )
        edge_phase = (
            coefficients[:, 0, None, None]
            + coefficients[:, 1, None, None] * edge_times
            + coefficients[:, 2, None, None] * (edge_times ** 2)
        )
        edge_rotated = edge_samples * np.exp(-1j * edge_phase)
        edge_projection = np.real(edge_rotated * np.conjugate(unit[:, None, None]))
        edge_bits = np.stack((
            TRAINING_BITS[_TRAINING_TRANSITIONS],
            TRAINING_BITS[_TRAINING_TRANSITIONS + 1],
        ), axis=1)
        edge_accuracy = np.mean(
            (edge_projection > threshold[:, None, None])
            == edge_bits[None, :, :], axis=(1, 2),
        )
        edge_sign = 2.0 * edge_bits.astype(np.float64) - 1.0
        edge_margin = np.mean(
            edge_sign[None, :, :] * (edge_projection - threshold[:, None, None]),
            axis=(1, 2),
        ) / np.maximum(contrast, 1e-12)

        # Keep a small local top set per period and then one global best row.
        # This avoids storing every candidate while preserving deterministic
        # quality ordering for equal training error counts.
        eligible = np.flatnonzero((preamble_errors == 0) & (sync_errors <= 1))
        if eligible.size == 0:
            continue
        order = np.lexsort((
            quality[eligible], sample_accuracy[eligible],
            edge_margin[eligible], edge_accuracy[eligible],
        ))
        best_indices = eligible[order[-8:]]
        for index in best_indices:
            candidate = {
                "start_sample": int(starts[index]),
                "period_samples": float(period),
                "preamble_errors": int(preamble_errors[index]),
                "sync_errors": int(sync_errors[index]),
                "training_quality": float(quality[index]),
                "training_contrast": float(contrast[index]),
                "training_threshold": float(threshold[index]),
                "training_unit": complex(unit[index]),
                "training_sample_accuracy": float(sample_accuracy[index]),
                "training_edge_accuracy": float(edge_accuracy[index]),
                "training_edge_margin": float(edge_margin[index]),
                "phase_coefficients": coefficients[index].copy(),
                "phase_origin_s": float(phase_origin),
                "phase_rms_rad": float(phase_rms[index]),
            }
            if best is None or _candidate_key(candidate) < _candidate_key(best):
                best = candidate

    if best is None:
        return {
            "result": "NO_FRAME",
            "frame_detected": False,
            "crc_valid": False,
            "training_gate_pass": False,
            "reason": "no candidate passed the fixed training-only preamble/sync gate",
            "sample_count": capture_sample_count,
            "sample_rate_hz": rate,
            "nominal_symbol_rate_bps": 1.0 / SYMBOL_DURATION_S,
            "period_search_samples": [float(periods[0]), float(periods[-1])],
            "period_search_steps": PERIOD_STEPS,
            "start_search_step_samples": 1,
            "training_symbol_count": int(TRAINING_BITS.size),
            "payload_used_for_fit": False,
            "baseline_mean_removed": {"i": dc.real, "q": dc.imag},
        }

    period = float(best["period_samples"])
    start = int(best["start_sample"])
    symbols = np.arange(_FRAME_BITS, dtype=np.int64)
    all_levels = _symbol_means(corrected, np.asarray([start]), period, symbols, aperture)[0]
    coefficients = np.asarray(best["phase_coefficients"], dtype=np.float64)[None, :]
    phase = _phase_at_symbols_full(
        coefficients, float(best["phase_origin_s"]), period, rate, symbols,
    )[0]
    rotated_levels = all_levels * np.exp(-1j * phase)
    unit = complex(best["training_unit"])
    projection = np.real(rotated_levels * np.conjugate(unit))
    threshold = float(best["training_threshold"])
    payload_bits = (projection[TRAINING_BITS.size:] > threshold).astype(np.uint8)
    decoded_tail, received_crc, crc_valid = _crc_payload(payload_bits)
    sequence, payload, _ = decoded_tail
    decoded_frame = bytes((TRAINING_PREAMBLE, SYNC_WORD, sequence, payload, received_crc))
    expected_match = (None if expected is None else decoded_frame == expected)
    coefficients_1d = np.asarray(best["phase_coefficients"], dtype=np.float64)
    t0 = float(best["phase_origin_s"])
    cfo_at_frame_start = (
        coefficients_1d[1] - 2.0 * coefficients_1d[2] * t0
    ) / (2.0 * math.pi)
    drift_hz_per_s = coefficients_1d[2] / math.pi
    phase_end = (
        coefficients_1d[0] + coefficients_1d[1] * (0.5 - t0)
        + coefficients_1d[2] * (0.5 - t0) ** 2
    )

    return {
        "result": "PASS" if crc_valid else "CRC_FAIL",
        "frame_detected": True,
        "crc_valid": bool(crc_valid),
        "training_gate_pass": True,
        "reason": "held-out sequence, payload and CRC decoded" if crc_valid
        else "training gate passed but held-out CRC did not validate",
        "decoded_bytes": decoded_frame.hex(),
        "sequence": int(sequence),
        "payload_byte": int(payload),
        "crc8": int(received_crc),
        "expected_frame_hex": None if expected is None else expected.hex(),
        "expected_frame_match": expected_match,
        "frame_start_sample_estimate": float(start),
        "period_samples": period,
        "observed_symbol_rate_bps": float(rate / period),
        "nominal_symbol_rate_bps": 1.0 / SYMBOL_DURATION_S,
        "frame_start_search_scope": "all integer sample indices that leave room for 40 symbols",
        "period_search_scope": {
            "fractional_tolerance": PERIOD_TOLERANCE,
            "steps": PERIOD_STEPS,
            "minimum_samples_per_symbol": float(periods[0]),
            "maximum_samples_per_symbol": float(periods[-1]),
        },
        "training_symbols": {
            "bytes_hex": TRAINING_BYTES.hex(),
            "count": int(TRAINING_BITS.size),
            "preamble_errors": int(best["preamble_errors"]),
            "sync_errors": int(best["sync_errors"]),
            "fixed_gate": "preamble errors == 0 and sync errors <= 1",
            "projection_threshold": threshold,
            "complex_mark_space_contrast": float(best["training_contrast"]),
            "normalized_quality": float(best["training_quality"]),
            "sample_accuracy_over_training_apertures": float(
                best["training_sample_accuracy"]
            ),
            "transition_edge_accuracy": float(best["training_edge_accuracy"]),
            "transition_edge_margin_relative": float(best["training_edge_margin"]),
            "phase_fit_rms_rad": float(best["phase_rms_rad"]),
        },
        "phase_fit": {
            "method": "weighted quadratic phase fit on known training mark-symbol means",
            "cfo_hz_at_frame_start": float(cfo_at_frame_start),
            "linear_frequency_drift_hz_per_s": float(drift_hz_per_s),
            "phase_model_rad_at_0p5s": float(phase_end),
        },
        "payload_used_for_fit": False,
        "baseline_mean_removed": {"i": dc.real, "q": dc.imag},
        "sample_count": capture_sample_count,
        "sample_rate_hz": rate,
        "capture_duration_s": float(capture_sample_count / rate),
        "metric_source": "complex_iq_estimator_code",
    }
