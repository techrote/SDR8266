"""Descriptive time/frequency shape metrics for validated TX022 RAW32 rows."""

from __future__ import annotations

from typing import Any

import numpy as np

from .rawburst_offset import estimate_phase_slope


def summarize_raw32_shape(iq: np.ndarray) -> dict[str, Any]:
    """Summarize one decoded record without treating it as calibrated I/Q.

    The spectrum uses a symmetric Hann window after arithmetic-mean removal.
    Frequencies are cycles/sample only. The five-bin near-DC share is an
    exploratory display summary, not a detector or significance test.
    """
    values = np.asarray(iq, dtype=np.complex128)
    if values.ndim != 1 or values.size < 4:
        raise ValueError("shape analysis requires a one-dimensional record of at least four samples")
    if not np.all(np.isfinite(values.real)) or not np.all(np.isfinite(values.imag)):
        raise ValueError("shape input contains non-finite samples")

    dc = complex(np.mean(values))
    centered = values - dc
    total_power = float(np.mean(np.abs(values) ** 2))
    dc_power_fraction = float(abs(dc) ** 2 / total_power) if total_power > 0 else 0.0
    ac_rms = float(np.sqrt(np.mean(np.abs(centered) ** 2)))
    full_rms = float(np.sqrt(total_power))

    window = np.hanning(values.size)
    transformed = np.fft.fftshift(np.fft.fft(centered * window))
    spectral_power = np.abs(transformed) ** 2
    spectral_power_sum = float(np.sum(spectral_power))
    fft_bins = np.arange(values.size, dtype=np.int64) - values.size // 2
    if spectral_power_sum > 0.0:
        peak_index = int(np.argmax(spectral_power))
        peak_bin: int | None = int(fft_bins[peak_index])
        peak_cycles_per_sample: float | None = float(peak_bin / values.size)
        peak_power_fraction: float | None = float(
            spectral_power[peak_index] / spectral_power_sum)
        near_dc = np.abs(fft_bins) <= 2
        near_dc_power_fraction: float | None = float(
            np.sum(spectral_power[near_dc]) / spectral_power_sum)
    else:
        peak_bin = None
        peak_cycles_per_sample = None
        peak_power_fraction = None
        near_dc_power_fraction = None

    phase = estimate_phase_slope(values)
    raw_left = values[:-1]
    raw_right = values[1:]
    raw_scale = float(np.sqrt(
        np.vdot(raw_left, raw_left).real * np.vdot(raw_right, raw_right).real))
    raw_lag1_coherence = (
        min(1.0, float(abs(np.vdot(raw_left, raw_right)) / raw_scale))
        if raw_scale > 0 else 0.0)
    return {
        "dc_i_normalized_code": float(dc.real),
        "dc_q_normalized_code": float(dc.imag),
        "dc_magnitude_normalized_code": float(abs(dc)),
        "full_rms_normalized_code": full_rms,
        "mean_removed_ac_rms_normalized_code": ac_rms,
        "dc_power_fraction_of_record": dc_power_fraction,
        "lag1_coherence_mean_removed": float(phase["lag1_coherence"]),
        "lag1_coherence_including_dc": raw_lag1_coherence,
        "phase_slope_cycles_per_sample": float(
            phase["phase_slope_cycles_per_sample"]),
        "spectrum": {
            "method": "mean-removed complex FFT with symmetric Hann window",
            "bin_count": int(values.size),
            "bin_spacing_cycles_per_sample": float(1.0 / values.size),
            "peak_fft_bin": peak_bin,
            "peak_cycles_per_sample": peak_cycles_per_sample,
            "peak_power_fraction": peak_power_fraction,
            "near_dc_pm2_power_fraction": near_dc_power_fraction,
            "near_dc_roi_fft_bins": [-2, -1, 0, 1, 2],
            "near_dc_roi_selection": "exploratory, selected after observing active peaks at +/-1; no gate",
        },
        "units": "normalized signed-10-bit code-domain values; not calibrated voltage or RF power",
    }
