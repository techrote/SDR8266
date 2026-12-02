"""Descriptive spectra for integrity-validated sparse RAW32 banks.

Each BANK32 row contains 64 words captured in a separate scheduled window.
The rows are transformed independently and are never concatenated into a
continuous 2,048-sample record.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import numpy as np

from . import raw32_bank_q
from .rawburst import decode_raw32


def _finite_summary(values: np.ndarray) -> dict[str, float]:
    return {
        "minimum": float(np.min(values)),
        "median": float(np.median(values)),
        "maximum": float(np.max(values)),
        "population_standard_deviation": float(np.std(values, ddof=0)),
    }


def analyze_raw32_bank_spectrum(
        payload_path: str | Path, sidecar_path: str | Path,
        metadata_path: str | Path | None = None, *,
        remove_row_mean: bool = True) -> dict[str, Any]:
    """Validate a BANK32 capture and describe the 32 rows independently.

    Each row receives its own 64-point two-sided complex Hann transform. The
    report averages per-row bin power, not row samples or complex spectra.
    Frequency is expressed only in cycles/sample; row timing does not calibrate
    an intra-row sample clock.
    """
    if not isinstance(remove_row_mean, bool):
        raise ValueError("remove_row_mean must be a boolean")

    payload_file = Path(payload_path).resolve()
    sidecar_file = Path(sidecar_path).resolve()
    metadata_file = (Path(metadata_path).resolve() if metadata_path is not None else
                     payload_file.with_suffix(".metadata.bin"))

    # The bank analyzer is the integrity gate: it validates the sidecar, binary
    # metadata, fixed 32x64 geometry, markers, hashes, CRCs and radio-off state.
    validation = raw32_bank_q.analyze_bank(
        payload_file, sidecar_file, metadata_file)
    payload = payload_file.read_bytes()
    samples, _decode = decode_raw32(payload, raw32_bank_q.TOTAL_SAMPLES)
    rows = np.asarray(samples, dtype=np.complex128).reshape(
        raw32_bank_q.BANK_ROWS, raw32_bank_q.SAMPLES_PER_ROW)
    if not np.all(np.isfinite(rows.real)) or not np.all(np.isfinite(rows.imag)):
        raise ValueError("validated RAW32 bank samples must be finite")

    row_size = raw32_bank_q.SAMPLES_PER_ROW
    window = np.hanning(row_size)
    coherent_sum = float(np.sum(window))
    window_power_sum = float(np.sum(window * window))
    if (not math.isfinite(coherent_sum) or coherent_sum <= 0.0 or
            not math.isfinite(window_power_sum) or window_power_sum <= 0.0):
        raise ValueError("64-sample symmetric Hann window is invalid")

    cycles = np.fft.fftshift(np.fft.fftfreq(row_size, d=1.0))
    bin_numbers = np.arange(-row_size // 2, row_size // 2, dtype=np.int32)
    row_reports: list[dict[str, Any]] = []
    all_bin_power: list[np.ndarray] = []
    row_dc: list[complex] = []
    row_ac_rms: list[float] = []

    for row_index, values in enumerate(rows):
        dc = complex(np.mean(values))
        row_dc.append(dc)
        ac = values - dc
        transformed_values = values - dc if remove_row_mean else values
        transformed = np.fft.fftshift(
            np.fft.fft(transformed_values * window) / coherent_sum)
        magnitude = np.abs(transformed)
        power = magnitude * magnitude
        all_bin_power.append(power)
        weighted_ac_rms = float(np.sqrt(
            np.sum(np.abs(ac * window) ** 2) / window_power_sum))
        row_ac_rms.append(weighted_ac_rms)

        peak_power = float(np.max(power))
        peak_index = int(np.argmax(power)) if peak_power > 0.0 else None
        bins = [
            {
                "fft_bin": int(bin_numbers[index]),
                "cycles_per_sample": float(cycles[index]),
                "amplitude_real_normalized_code": float(transformed[index].real),
                "amplitude_imag_normalized_code": float(transformed[index].imag),
                "magnitude_normalized_code": float(magnitude[index]),
                "power_normalized_code_squared": float(power[index]),
            }
            for index in range(row_size)
        ]
        row_reports.append({
            "row": row_index,
            "dc_mean_normalized_code": {
                "real": float(dc.real),
                "imag": float(dc.imag),
                "magnitude": float(abs(dc)),
            },
            "windowed_ac_rms_normalized_code": weighted_ac_rms,
            "displayed_spectrum_status": "ZERO" if peak_power == 0.0 else "NONZERO",
            "largest_bin": None if peak_index is None else {
                "fft_bin": int(bin_numbers[peak_index]),
                "cycles_per_sample": float(cycles[peak_index]),
                "magnitude_normalized_code": float(magnitude[peak_index]),
                "power_normalized_code_squared": peak_power,
                "interpretation": "descriptive maximum only; no detector or threshold",
            },
            "bins": bins,
        })

    row_power = np.stack(all_bin_power, axis=0)
    mean_power = np.mean(row_power, axis=0)
    power_std = np.std(row_power, axis=0, ddof=0)
    average_power_bins = [
        {
            "fft_bin": int(bin_numbers[index]),
            "cycles_per_sample": float(cycles[index]),
            "mean_row_power_normalized_code_squared": float(mean_power[index]),
            "population_standard_deviation_normalized_code_squared": float(power_std[index]),
        }
        for index in range(row_size)
    ]

    dc_magnitudes = np.asarray([abs(value) for value in row_dc], dtype=np.float64)
    row_ac = np.asarray(row_ac_rms, dtype=np.float64)
    peak_powers = np.max(row_power, axis=1)
    zero_spectrum_count = int(np.count_nonzero(peak_powers == 0.0))
    bank = validation["bank"]
    inputs = validation["inputs"]

    return {
        "schema": "sdr8266-raw32-bank-row-spectrum/1",
        "result": "PASS",
        "scientific_disposition": "DESCRIPTIVE_ONLY",
        "claim_class": "DERIVED-RAW32-CODE-DOMAIN-DESCRIPTIVE",
        "input": {
            "payload_file": payload_file.name,
            "payload_sha256": inputs["payload_sha256"],
            "metadata_file": metadata_file.name,
            "metadata_sha256": inputs["metadata_sha256"],
            "bank_sidecar_file": sidecar_file.name,
            "bank_sidecar_sha256": inputs["bank_sidecar_sha256"],
            "firmware_version": bank["firmware_version"],
            "receiver_radio_off_verified": bank["final_receiver_radio_off"],
        },
        "bank": {
            "rows": raw32_bank_q.BANK_ROWS,
            "samples_per_row": row_size,
            "row_period_us_reported_by_firmware": bank["period_us"],
            "row_samples_treated_as_contiguous_only_within_each_row": True,
            "rows_concatenated": False,
            "integrity_validation": "PASS via raw32_bank_q.analyze_bank",
        },
        "transform": {
            "spectrum": "two-sided complex FFT per row; fftshift order",
            "window": "symmetric Hann (numpy.hanning), applied independently to each 64-word row",
            "dc_handling": "per-row arithmetic mean removed" if remove_row_mean else "retained per-row",
            "dc_reporting": "unwindowed arithmetic mean reported separately for every row",
            "amplitude_scaling": "FFT divided by the 64-sample Hann coherent sum",
            "amplitude_units": "normalized signed-10-bit complex code; uncalibrated",
            "power_definition": "squared magnitude of coherently scaled row FFT bin",
            "power_units": "normalized code squared; not calibrated RF power",
            "frequency_axis": "cycles/sample only; no sample clock inferred",
            "bin_spacing_cycles_per_sample": float(1.0 / row_size),
            "row_power_aggregation": "arithmetic mean and population standard deviation of corresponding bin powers across 32 independent rows",
            "detector_or_significance_threshold": None,
            "average_row_power_spectrum": average_power_bins,
        },
        "variation_across_rows": {
            "dc_mean_magnitude_normalized_code": _finite_summary(dc_magnitudes),
            "hann_weighted_ac_rms_normalized_code": _finite_summary(row_ac),
            "largest_bin_power_normalized_code_squared": _finite_summary(peak_powers),
            "rows_with_zero_mean_removed_spectrum": zero_spectrum_count,
            "meaning": "descriptive variation among the 32 separate row transforms; no temporal continuity is inferred",
        },
        "row_spectra": row_reports,
        "interpretation_limits": [
            "The 32 scheduled rows are separate finite captures; the analyzer never concatenates them across inter-row gaps.",
            "Frequencies are in cycles/sample because no intra-row physical sample clock is calibrated.",
            "Normalized code magnitudes and powers are not calibrated voltage, RF amplitude, or RF power.",
            "The per-row and averaged spectra are descriptive; no detector, significance test, or scientific pass threshold is applied.",
            "Spectral structure does not establish controlled-source attribution, generic complex-I/Q meaning, sensitivity, bandwidth, EIRP, or compliance.",
        ],
    }
