"""Descriptive spectra for integrity-validated finite RAW32 captures."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import numpy as np

from .rawburst_replay import read_raw32


def analyze_raw32_spectrum(
        path: str | Path, *, sample_rate_hz: float | None = None,
        remove_mean: bool = True) -> dict[str, Any]:
    """Return a two-sided Hann spectrum after strict RAW32 receipt validation.

    Frequency bins are always expressed in cycles/sample. ``sample_rate_hz``
    is an optional explicit display scale and is never inferred from the
    capture receipt, whose nominal rate is not a physical measurement.
    Magnitudes use normalized signed-10-bit code units; they are not calibrated
    voltage, power, or RF levels.
    """
    if not isinstance(remove_mean, bool):
        raise ValueError("remove_mean must be a boolean")
    if sample_rate_hz is not None:
        if isinstance(sample_rate_hz, bool):
            raise ValueError("explicit sample rate must be finite and positive")
        try:
            sample_rate_hz = float(sample_rate_hz)
        except (TypeError, OverflowError, ValueError) as exc:
            raise ValueError("explicit sample rate must be finite and positive") from exc
        if not math.isfinite(sample_rate_hz) or sample_rate_hz <= 0:
            raise ValueError("explicit sample rate must be finite and positive")

    iq, metadata = read_raw32(path)
    values = np.asarray(iq, dtype=np.complex128).reshape(-1)
    if values.size < 4:
        raise ValueError("RAW32 spectrum requires at least four validated samples")
    if not np.all(np.isfinite(values.real)) or not np.all(np.isfinite(values.imag)):
        raise ValueError("validated RAW32 samples must be finite")

    dc = complex(np.mean(values))
    transformed_values = values - dc if remove_mean else values
    window = np.hanning(values.size)
    coherent_sum = float(np.sum(window))
    if not math.isfinite(coherent_sum) or coherent_sum <= 0:
        raise ValueError("record is too short for a nonzero Hann window")
    transformed = np.fft.fftshift(
        np.fft.fft(transformed_values * window) / coherent_sum)
    magnitude = np.abs(transformed)
    peak = float(np.max(magnitude))
    window_power_sum = float(np.sum(window * window))
    centered_windowed = (values - dc) * window
    windowed_ac_rms = float(np.sqrt(
        np.sum(np.abs(centered_windowed) ** 2) / window_power_sum))
    nonzero_bin_count = int(np.count_nonzero(magnitude))
    relative_db: list[float | None] = []
    for value in magnitude:
        if peak == 0.0:
            relative_db.append(None)
        else:
            relative_db.append(float(20.0 * np.log10(max(float(value / peak), 1e-12))))

    cycles_per_sample = np.fft.fftshift(np.fft.fftfreq(values.size, d=1.0))
    if sample_rate_hz is None:
        frequencies_hz: list[float | None] = [None] * int(values.size)
        rate_basis = None
    else:
        frequencies_hz = [float(value * sample_rate_hz) for value in cycles_per_sample]
        rate_basis = "explicit user-supplied scale; not independently calibrated"

    receipt = metadata["source_capture_receipt"]
    device = receipt["device"]
    source_control = receipt.get("source_control")
    source_start = source_control.get("start") if isinstance(source_control, dict) else None
    source_off_control = receipt.get("source_off_control") is True
    source_mode = (
        "source-off firmware control" if source_off_control else
        "bounded source command recorded" if isinstance(source_start, dict) else
        "source state not inferred by spectrum tool"
    )

    bins = [
        {
            "fft_bin": index - values.size // 2,
            "cycles_per_sample": float(cycles),
            "frequency_hz": frequencies_hz[index],
            "amplitude_real_normalized_code": float(transformed[index].real),
            "amplitude_imag_normalized_code": float(transformed[index].imag),
            "magnitude_normalized_code": float(magnitude[index]),
            "relative_db_to_display_peak": relative_db[index],
        }
        for index, cycles in enumerate(cycles_per_sample)
    ]
    largest_displayed_bin: dict[str, Any] | None = None
    if peak > 0.0:
        peak_index = int(np.argmax(magnitude))
        largest_displayed_bin = {
            "fft_bin": peak_index - values.size // 2,
            "cycles_per_sample": float(cycles_per_sample[peak_index]),
            "frequency_hz": frequencies_hz[peak_index],
            "magnitude_normalized_code": float(magnitude[peak_index]),
            "relative_db_to_display_peak": 0.0,
            "interpretation": "descriptive maximum only; no detector or significance threshold",
        }
    return {
        "schema": "sdr8266-raw32-windowed-spectrum/1",
        "result": "PASS",
        "scientific_disposition": "DESCRIPTIVE_ONLY",
        "input": {
            "payload_file": Path(path).name,
            "payload_sha256": metadata["source_payload_sha256"],
            "capture_receipt_file": Path(metadata["source_capture_receipt_file"]).name,
            "capture_sequence": metadata["capture_sequence"],
            "firmware_version": device["version"],
            "sample_count": int(values.size),
            "sample_rate_hz_from_receipt_ignored": metadata["sample_rate_hz"],
            "source_state_context": source_mode,
        },
        "transform": {
            "spectrum": "two-sided complex FFT; fftshift order",
            "window": "symmetric Hann (numpy.hanning)",
            "dc_handling": "arithmetic mean removed" if remove_mean else "retained",
            "dc_mean_normalized_code": {
                "real": float(dc.real), "imag": float(dc.imag),
                "magnitude": float(abs(dc)),
            },
            "amplitude_scaling": "FFT divided by Hann window sum",
            "amplitude_units": "normalized signed-10-bit complex code; uncalibrated",
            "bin_spacing_cycles_per_sample": float(1.0 / values.size),
            "explicit_sample_rate_hz": sample_rate_hz,
            "frequency_hz_scale_basis": rate_basis,
            "relative_db_reference": "largest displayed bin; descriptive only",
            "bin_count": int(values.size),
            "bins_omitted_because_all_zero": peak == 0.0,
            "bins": bins if peak > 0.0 else [],
        },
        "display_summary": {
            "displayed_spectrum_status": "ZERO" if peak == 0.0 else "NONZERO",
            "displayed_spectrum_bin_count": int(values.size),
            "stored_spectrum_bin_count": len(bins) if peak > 0.0 else 0,
            "displayed_spectrum_nonzero_bin_count": nonzero_bin_count,
            "largest_displayed_bin": largest_displayed_bin,
            "windowed_ac_content": {
                "status": "ZERO" if windowed_ac_rms == 0.0 else "NONZERO",
                "weighted_rms_normalized_code": windowed_ac_rms,
                "definition": (
                    "RMS of arithmetic-mean-removed samples weighted by squared Hann window"
                ),
                "units": "normalized signed-10-bit complex code; uncalibrated",
            },
        },
        "interpretation_limits": [
            "The nominal sample rate in the receipt is not a physical clock measurement and was not used to construct the default frequency axis.",
            "An explicit Hz axis is only a user-supplied scale and is not independently calibrated.",
            "Finite-record windowed bins are descriptive; this report applies no detector or significance threshold.",
            "Spectrum content does not establish source attribution, RF amplitude, RF power, sensitivity, bandwidth, EIRP, or regulatory compliance.",
            "Zero mean-removed windowed AC content describes this finite decoded record only; it does not establish absence of RF or a cause for the constant samples.",
        ],
    }
