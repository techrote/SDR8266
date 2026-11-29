"""Descriptive quality checks for short finite raw-I/Q snapshots.

These checks intentionally do not assign RF frequency, power, sensitivity or
source attribution. The FFT summaries are limited by the 2,048-sample record.
"""

from __future__ import annotations

import math
from typing import Any, Iterable

import numpy as np


DEFAULT_LAGS = (1, 2, 4, 8, 16, 32, 64, 128)


def estimate_multilag(iq: np.ndarray, lags: Iterable[int] = DEFAULT_LAGS) -> dict[str, Any]:
    """Return mean-removed complex autocorrelation estimates at several lags."""
    values = np.asarray(iq, dtype=np.complex128)
    if values.ndim != 1 or values.size < 4:
        raise ValueError("I/Q input must be a one-dimensional record of at least four samples")
    if not np.all(np.isfinite(values.real)) or not np.all(np.isfinite(values.imag)):
        raise ValueError("I/Q input contains non-finite values")
    requested = tuple(lags)
    if (not requested or any(not isinstance(lag, int) or isinstance(lag, bool)
                             or lag < 1 or lag >= values.size for lag in requested)
            or len(set(requested)) != len(requested)):
        raise ValueError("lags must be unique integers between 1 and record length - 1")

    centered = values - np.mean(values)
    estimates: list[dict[str, float | int | None]] = []
    for lag in requested:
        left, right = centered[:-lag], centered[lag:]
        left_energy = float(np.vdot(left, left).real)
        right_energy = float(np.vdot(right, right).real)
        product = np.vdot(left, right)
        scale = math.sqrt(left_energy * right_energy)
        coherence = min(1.0, float(abs(product) / scale)) if scale > 0 else 0.0
        slope = float(np.angle(product) / (2.0 * np.pi * lag)) if abs(product) > 0 else None
        estimates.append({
            "lag_samples": lag,
            "phase_slope_cycles_per_sample": slope,
            "lag_coherence": coherence,
            "unaliased_cycles_per_sample_limit": 1.0 / (2.0 * lag),
        })
    dc = np.mean(values)
    return {
        "sample_count": int(values.size),
        "dc_magnitude_relative": float(abs(dc)),
        "centered_rms_relative": float(np.sqrt(np.mean(np.abs(centered) ** 2))),
        "lag_estimates": estimates,
    }


def _spectrum_summary(values: np.ndarray) -> dict[str, Any]:
    count = int(values.size)
    centered = values - np.mean(values)
    window = np.hanning(count)
    spectrum = np.fft.fft(centered * window)
    power = np.abs(spectrum) ** 2
    positive_index = int(np.argmax(power[1:])) + 1
    peak_index = positive_index if positive_index <= count // 2 else positive_index - count
    total_non_dc = float(np.sum(power[1:]))
    return {
        "fft_length": count,
        "bin_spacing_cycles_per_sample": 1.0 / count,
        "window": "Hann",
        "dc_bin_excluded_from_peak_search": True,
        "dominant_non_dc_bin_cycles_per_sample": float(peak_index / count),
        "dominant_non_dc_bin_power_fraction": (
            float(power[positive_index] / total_non_dc) if total_non_dc > 0 else 0.0
        ),
        "non_dc_windowed_power_relative": total_non_dc,
    }


def summarize_short_record(iq: np.ndarray, *, lags: Iterable[int] = DEFAULT_LAGS,
                           segment_count: int = 4) -> dict[str, Any]:
    """Summarize a finite record without claiming calibrated frequency or power."""
    values = np.asarray(iq, dtype=np.complex128)
    if (not isinstance(segment_count, int) or isinstance(segment_count, bool)
            or segment_count < 2 or values.ndim != 1
            or values.size % segment_count != 0):
        raise ValueError("segment_count must divide a one-dimensional input into at least two segments")
    multi = estimate_multilag(values, lags)
    segments = np.split(values, segment_count)
    spectra = [_spectrum_summary(segment) for segment in segments]
    segment_peaks = [row["dominant_non_dc_bin_cycles_per_sample"] for row in spectra]
    median_peak = float(np.median(segment_peaks))
    return {
        **multi,
        "full_record_spectrum": _spectrum_summary(values),
        "segmented_spectrum": {
            "segment_count": segment_count,
            "samples_per_segment": int(values.size // segment_count),
            "per_segment": spectra,
            "median_dominant_non_dc_bin_cycles_per_sample": median_peak,
            "mad_dominant_non_dc_bin_cycles_per_sample": float(
                np.median(np.abs(np.asarray(segment_peaks) - median_peak))
            ),
            "dominant_bin_sign_consistency": float(
                max(np.count_nonzero(np.asarray(segment_peaks) > 0),
                    np.count_nonzero(np.asarray(segment_peaks) < 0)) / len(segment_peaks)
            ),
        },
        "scope": (
            "Descriptive finite-record code-domain estimates. Mean removal affects near-DC content; "
            "lag estimates alias outside their per-lag limits. FFT bin spacing is not a physical "
            "resolution or calibrated frequency measurement."
        ),
    }


def _pack_then_decode_iq(iq: np.ndarray) -> np.ndarray:
    """Apply the rawburst signed-10-bit component quantizer for synthetic fixtures."""
    values = np.asarray(iq, dtype=np.complex128)
    i = np.clip(np.rint(values.real * 512.0), -512, 511) / 512.0
    q = np.clip(np.rint(values.imag * 512.0), -512, 511) / 512.0
    return i + 1j * q


def _synthetic_tone_fixture(*, frequency_cycles_per_sample: float,
                            amplitude: float, seed: int, sample_count: int = 2048,
                            repeats: int = 12) -> dict[str, Any]:
    rng = np.random.default_rng(seed)
    sample_index = np.arange(sample_count, dtype=np.float64)
    slopes: list[float] = []
    rms_values: list[float] = []
    coherence_values: list[float] = []
    for _ in range(repeats):
        phase = float(rng.uniform(-np.pi, np.pi))
        dc = complex(float(rng.uniform(-0.35, 0.35)), float(rng.uniform(-0.35, 0.35)))
        tone = amplitude * np.exp(2j * np.pi * frequency_cycles_per_sample * sample_index + 1j * phase)
        quantized = _pack_then_decode_iq(tone + dc)
        result = estimate_multilag(quantized, (1,))
        slopes.append(float(result["lag_estimates"][0]["phase_slope_cycles_per_sample"]))
        rms_values.append(float(result["centered_rms_relative"]))
        coherence_values.append(float(result["lag_estimates"][0]["lag_coherence"]))
    median = float(np.median(slopes))
    return {
        "fixture_class": "DETERMINISTIC-SYNTHETIC-SIGNED10-TONE",
        "frequency_cycles_per_sample_requested": frequency_cycles_per_sample,
        "frequency_is_physical_measurement": False,
        "tone_amplitude_relative": amplitude,
        "sample_count": sample_count,
        "repeat_count": repeats,
        "seed": seed,
        "median_estimated_lag1_cycles_per_sample": median,
        "median_absolute_error_cycles_per_sample": float(
            np.median(np.abs(np.asarray(slopes) - frequency_cycles_per_sample))
        ),
        "mad_estimated_lag1_cycles_per_sample": float(
            np.median(np.abs(np.asarray(slopes) - median))
        ),
        "minimum_lag1_coherence": float(min(coherence_values)),
        "median_centered_rms_relative": float(np.median(rms_values)),
        "scope": (
            "Synthetic clean tone with randomized phase/DC and signed-10-bit quantization. It tests "
            "whether low centered RMS alone destabilizes this estimator; it is not a model of the RF path."
        ),
    }


def synthetic_amplitude_controls(*, unit_cycles_per_sample: float = 976.5625 / 40_000_000.0,
                                 sample_count: int = 2048, repeats: int = 12) -> dict[str, Any]:
    """Compare low and high code-energy clean tones at nominal +6 and +18 steps."""
    if not math.isfinite(unit_cycles_per_sample) or unit_cycles_per_sample <= 0:
        raise ValueError("unit_cycles_per_sample must be finite and positive")
    return {
        "claim_class": "SIMULATED",
        "sample_rate_hz_assumption": 40_000_000,
        "sample_rate_is_physical_measurement": False,
        "pll_unit_hz_assumption": 976.5625,
        "pll_unit_is_physical_measurement": False,
        "fixtures": [
            _synthetic_tone_fixture(
                frequency_cycles_per_sample=6 * unit_cycles_per_sample,
                amplitude=0.05, seed=6027, sample_count=sample_count, repeats=repeats,
            ),
            _synthetic_tone_fixture(
                frequency_cycles_per_sample=18 * unit_cycles_per_sample,
                amplitude=0.22, seed=18027, sample_count=sample_count, repeats=repeats,
            ),
        ],
        "scope": (
            "The paired deterministic cases isolate amplitude and record-relative tone frequency under an "
            "ideal tone-plus-DC model. They show behavior of the estimator and signed-10-bit quantizer only; "
            "they do not establish why physical +6 captures have low centered RMS or unstable slopes."
        ),
    }
