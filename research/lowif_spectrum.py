"""Scale-free spectral summaries for modeled and captured low-IF streams."""

from __future__ import annotations

import math
from typing import Any

import numpy as np


def spectral_band_fractions(
    samples: np.ndarray,
    sample_rate_hz: float,
    symbol_rate_hz: float,
) -> dict[str, Any]:
    """Measure centered Hann-periodogram energy around the ASK symbol rate.

    Fractions are computed separately for the complex sequence and its
    magnitude envelope. This is a descriptive frequency-domain summary, not
    a detector or a physical RF bandwidth measurement.
    """
    data = np.asarray(samples, dtype=np.complex128).reshape(-1)
    if data.size < 16:
        raise ValueError("at least 16 complex samples are required")
    if not np.all(np.isfinite(data.real)) or not np.all(np.isfinite(data.imag)):
        raise ValueError("samples must be finite")
    if not math.isfinite(sample_rate_hz) or sample_rate_hz <= 0:
        raise ValueError("sample rate must be finite and positive")
    if not math.isfinite(symbol_rate_hz) or symbol_rate_hz <= 0:
        raise ValueError("symbol rate must be finite and positive")
    if sample_rate_hz <= 8.0 * symbol_rate_hz:
        raise ValueError("sample rate must exceed 8x symbol rate to represent the high band")

    n = int(data.size)
    window = np.hanning(n)
    frequencies = np.fft.fftfreq(n, d=1.0 / sample_rate_hz)
    below = np.abs(frequencies) <= symbol_rate_hz
    above = np.abs(frequencies) > 4.0 * symbol_rate_hz
    output: dict[str, Any] = {
        "sample_count": n,
        "sample_rate_hz": float(sample_rate_hz),
        "fourier_spacing_hz": float(sample_rate_hz / n),
        "symbol_rate_hz": float(symbol_rate_hz),
        "bands_hz": {
            "low_inclusive": [-float(symbol_rate_hz), float(symbol_rate_hz)],
            "high_strict_abs_greater_than": float(4.0 * symbol_rate_hz),
        },
    }
    for label, series in (("complex", data), ("magnitude", np.abs(data).astype(np.complex128))):
        centered = series - np.mean(series)
        spectrum = np.fft.fft(centered * window)
        power = np.abs(spectrum) ** 2
        total = float(np.sum(power))
        if not math.isfinite(total) or total <= 0:
            raise ValueError(f"{label} stream has no finite AC energy")
        output[label] = {
            "below_1x_symbol_fraction": float(np.sum(power[below]) / total),
            "above_4x_symbol_fraction": float(np.sum(power[above]) / total),
            "centered_rms": float(np.sqrt(np.mean(np.abs(centered) ** 2))),
        }
    return output
