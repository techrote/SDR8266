"""Descriptive single-complex-tone regression for finite rawburst records.

The fitted tone is a mathematical component of the stored sample codes. The
search does not establish that the component came from a transmitter or that
the user-supplied replay rate is the physical ADC/RF sample clock.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np


def _tone_score(centered: np.ndarray, frequency: float) -> tuple[float, complex, float]:
    """Return reduction in AC residual energy for a tone plus fitted DC."""
    count = centered.size
    index = np.arange(count, dtype=np.float64)
    tone = np.exp(2j * np.pi * frequency * index)
    tone_centered = tone - np.mean(tone)
    denominator = float(np.vdot(tone_centered, tone_centered).real)
    if denominator <= np.finfo(np.float64).eps * count:
        return 0.0, 0j, 0.0
    coefficient = np.vdot(tone_centered, centered) / denominator
    explained = float(abs(np.vdot(tone_centered, centered)) ** 2 / denominator)
    return explained, complex(coefficient), denominator


def _refine_frequency(centered: np.ndarray, left: float, right: float,
                      iterations: int = 48) -> float:
    """Refine a coarse periodogram maximum with bounded golden-section search."""
    ratio = (math.sqrt(5.0) - 1.0) / 2.0
    x1 = right - ratio * (right - left)
    x2 = left + ratio * (right - left)
    score1 = _tone_score(centered, x1)[0]
    score2 = _tone_score(centered, x2)[0]
    for _ in range(iterations):
        if score1 < score2:
            left, x1, score1 = x1, x2, score2
            x2 = left + ratio * (right - left)
            score2 = _tone_score(centered, x2)[0]
        else:
            right, x2, score2 = x2, x1, score1
            x1 = right - ratio * (right - left)
            score1 = _tone_score(centered, x1)[0]
    return float((left + right) / 2.0)


def fit_complex_tone(iq: np.ndarray, sample_rate_hz: float, *,
                     oversample: int = 16,
                     minimum_frequency_cycles_per_sample: float | None = None
                     ) -> dict[str, Any]:
    """Fit ``DC + complex_exponential`` over the record's complex Nyquist band.

    The full record is searched with a zero-padded FFT, then the strongest
    coarse candidate is refined by least-squares frequency search. At least
    one cycle across the record is required by default; closer-to-DC tones are
    not identifiable from the record mean with useful conditioning.
    """
    values = np.asarray(iq, dtype=np.complex128)
    if values.ndim != 1 or values.size < 16:
        raise ValueError("tone-fit input must be a one-dimensional record of at least 16 samples")
    if not np.all(np.isfinite(values.real)) or not np.all(np.isfinite(values.imag)):
        raise ValueError("tone-fit input contains non-finite values")
    if (isinstance(sample_rate_hz, bool) or not isinstance(sample_rate_hz, (int, float, np.integer, np.floating))
            or not math.isfinite(float(sample_rate_hz)) or float(sample_rate_hz) <= 0):
        raise ValueError("sample rate must be finite and positive")
    if not isinstance(oversample, int) or isinstance(oversample, bool) or not 2 <= oversample <= 64:
        raise ValueError("oversample must be an integer from 2 to 64")

    count = int(values.size)
    if isinstance(minimum_frequency_cycles_per_sample, bool):
        raise ValueError("minimum frequency must be finite, at least 1/sample_count and below Nyquist")
    minimum = 1.0 / count if minimum_frequency_cycles_per_sample is None else float(
        minimum_frequency_cycles_per_sample)
    if (not math.isfinite(minimum) or minimum < 1.0 / count or minimum >= 0.5):
        raise ValueError("minimum frequency must be finite, at least 1/sample_count and below Nyquist")

    mean = complex(np.mean(values))
    centered = values - mean
    ac_power = float(np.vdot(centered, centered).real)
    if not math.isfinite(ac_power) or ac_power <= np.finfo(np.float64).tiny:
        raise ValueError("tone-fit requires nonzero finite AC sample power")

    nfft = 1 << (count * oversample - 1).bit_length()
    grid = np.fft.fftfreq(nfft)
    correlation = np.fft.fft(centered, nfft)
    # Project the exponential away from the fitted constant. The denominator
    # is ||exp(j*2*pi*f*n) - mean(exp(...))||^2; this prevents a near-DC tone
    # from appearing arbitrarily strong merely because it duplicates the DC fit.
    tone_sum = np.fft.fft(np.ones(count, dtype=np.complex128), nfft)
    denominator = count - np.abs(tone_sum) ** 2 / count
    score = np.zeros(nfft, dtype=np.float64)
    valid = (np.abs(grid) >= minimum) & (denominator > np.finfo(np.float64).eps * count)
    score[valid] = np.abs(correlation[valid]) ** 2 / denominator[valid]
    if not np.any(valid):
        raise ValueError("frequency search has no well-conditioned candidate bins")
    best_index = int(np.argmax(score))
    spacing = 1.0 / nfft
    coarse = float(grid[best_index])
    if coarse < 0.0:
        left = max(-0.5, coarse - spacing)
        right = min(-minimum, coarse + spacing)
    else:
        left = max(minimum, coarse - spacing)
        right = min(0.5 - spacing, coarse + spacing)
    frequency = _refine_frequency(centered, left, right)
    explained_power, coefficient, _ = _tone_score(centered, frequency)
    explained_power = min(ac_power, max(0.0, explained_power))
    residual_power = max(0.0, ac_power - explained_power)
    fitted_dc = mean - coefficient * np.mean(np.exp(
        2j * np.pi * frequency * np.arange(count, dtype=np.float64)))
    fraction = explained_power / ac_power

    return {
        "sample_count": count,
        "sample_rate_hz_assumption": float(sample_rate_hz),
        "sample_rate_is_physical_measurement": False,
        "dc_sample_mean": {"i": float(mean.real), "q": float(mean.imag)},
        "single_tone_model": {
            "frequency_cycles_per_sample": frequency,
            "frequency_hz_under_rate_assumption": frequency * float(sample_rate_hz),
            "coefficient": {"i": float(coefficient.real), "q": float(coefficient.imag)},
            "amplitude_code_rms": float(abs(coefficient)),
            "phase_rad": float(np.angle(coefficient)),
            "fitted_constant": {"i": float(fitted_dc.real), "q": float(fitted_dc.imag)},
        },
        "fit": {
            "centered_sample_power": ac_power / count,
            "explained_centered_power": explained_power / count,
            "residual_centered_power": residual_power / count,
            "explained_fraction_of_centered_power": fraction,
            "residual_fraction_of_centered_power": residual_power / ac_power,
        },
        "search": {
            "frequency_range_cycles_per_sample": "[-0.5, 0.5)",
            "minimum_search_frequency_cycles_per_sample": minimum,
            "minimum_search_frequency_basis": (
                "explicit caller limit" if minimum_frequency_cycles_per_sample is not None
                else "one cycle across the finite record"
            ),
            "coarse_fft_length": nfft,
            "coarse_grid_spacing_cycles_per_sample": spacing,
            "refinement": "48-iteration golden-section least-squares search near strongest coarse bin",
            "global_frequency_search": True,
        },
        "interpretation": (
            "Descriptive complex single-tone regression of finite sample codes after fitting DC. "
            "The frequency is record-relative and converted to Hz only under the supplied rate "
            "assumption. Selecting the strongest tone over many frequencies introduces a search "
            "bias; explained power is not a significance test, source attribution, or RF power."
        ),
    }
