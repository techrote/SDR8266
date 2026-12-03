"""Welch power-density analysis for finite complex captures.

The estimator is two-sided for complex baseband samples. Its frequency scale
is supplied by the caller; a repository capture's nominal or assumed rate is
never silently treated as a calibrated clock.
"""

from __future__ import annotations

import hashlib
import math
from pathlib import Path
from typing import Any

import numpy as np

from .formats import read_cf32
from .rawburst_replay import read_cap20, read_raw32


MAX_WELCH_FFT_SIZE = 65_536


def _positive_rate(sample_rate_hz: float) -> float:
    if isinstance(sample_rate_hz, bool):
        raise ValueError("sample rate must be positive and finite")
    try:
        rate = float(sample_rate_hz)
    except (TypeError, OverflowError, ValueError) as exc:
        raise ValueError("sample rate must be positive and finite") from exc
    if not math.isfinite(rate) or rate <= 0:
        raise ValueError("sample rate must be positive and finite")
    return rate


def _settings(segment_length: int, overlap: int | None, nfft: int | None,
              window: str) -> tuple[int, int, int, str]:
    if (not isinstance(segment_length, (int, np.integer))
            or isinstance(segment_length, (bool, np.bool_))
            or segment_length < 8):
        raise ValueError("segment_length must be an integer of at least 8")
    length = int(segment_length)
    if overlap is None:
        overlap_value = length // 2
    elif (not isinstance(overlap, (int, np.integer))
          or isinstance(overlap, (bool, np.bool_))):
        raise ValueError("overlap must be an integer from 0 to segment_length - 1")
    else:
        overlap_value = int(overlap)
    if not 0 <= overlap_value < length:
        raise ValueError("overlap must be from 0 to segment_length - 1")
    if nfft is None:
        fft_size = length
    elif (not isinstance(nfft, (int, np.integer))
          or isinstance(nfft, (bool, np.bool_))):
        raise ValueError("nfft must be an integer at least segment_length")
    else:
        fft_size = int(nfft)
    if fft_size < length:
        raise ValueError("nfft must be at least segment_length")
    if fft_size > MAX_WELCH_FFT_SIZE:
        raise ValueError(
            f"nfft must not exceed the {MAX_WELCH_FFT_SIZE:,}-point resource limit"
        )
    normalized_window = window.strip().lower() if isinstance(window, str) else ""
    if normalized_window not in {"hann", "rect"}:
        raise ValueError("window must be 'hann' or 'rect'")
    return length, overlap_value, fft_size, normalized_window


def welch_psd(samples: np.ndarray, sample_rate_hz: float, *,
              segment_length: int = 256, overlap: int | None = None,
              nfft: int | None = None, window: str = "hann",
              remove_segment_mean: bool = False) -> tuple[np.ndarray, np.ndarray]:
    """Estimate a two-sided PSD using averaged, overlapping periodograms.

    The returned arrays are fftshift-ordered frequency in Hz and linear power
    density in input-sample-units squared per Hz. ``nfft`` above the segment
    length zero-pads the transform and interpolates the frequency grid; it
    does not improve the segment's true resolving power. The selected window
    is periodic Hann or rectangular. The PSD normalization uses
    ``sample_rate_hz * sum(window**2)`` so integrating bins estimates the
    window-weighted mean sample power.

    Temporary FFT batches are limited to roughly one million complex bins.
    """
    rate = _positive_rate(sample_rate_hz)
    length, overlap_value, fft_size, window_name = _settings(
        segment_length, overlap, nfft, window,
    )
    if not isinstance(remove_segment_mean, (bool, np.bool_)):
        raise ValueError("remove_segment_mean must be a boolean")
    values = np.asarray(samples, dtype=np.complex128).reshape(-1)
    if values.size < length:
        raise ValueError("sample count must be at least segment_length")
    if not np.all(np.isfinite(values.real)) or not np.all(np.isfinite(values.imag)):
        raise ValueError("samples must be finite")

    hop = length - overlap_value
    segment_count = 1 + (values.size - length) // hop
    starts = np.arange(segment_count, dtype=np.int64) * hop
    offsets = np.arange(length, dtype=np.int64)
    if window_name == "hann":
        coefficients = np.hanning(length + 1)[:-1]
    else:
        coefficients = np.ones(length, dtype=np.float64)
    window_power = float(np.sum(coefficients * coefficients))
    if not math.isfinite(window_power) or window_power <= 0:
        raise ValueError("analysis window must have positive finite power")

    power_sum = np.zeros(fft_size, dtype=np.float64)
    rows_per_batch = max(1, min(128, 1_000_000 // fft_size))
    for first in range(0, segment_count, rows_per_batch):
        batch_starts = starts[first:first + rows_per_batch]
        frames = values[batch_starts[:, None] + offsets[None, :]]
        if remove_segment_mean:
            frames = frames - np.mean(frames, axis=1, keepdims=True)
        transformed = np.fft.fft(frames * coefficients[None, :], n=fft_size, axis=1)
        power_sum += np.sum(transformed.real ** 2 + transformed.imag ** 2, axis=0)

    density = power_sum / (segment_count * rate * window_power)
    frequencies = np.fft.fftfreq(fft_size, d=1.0 / rate)
    return np.fft.fftshift(frequencies), np.fft.fftshift(density)


def analyze_capture_welch(path: str | Path, sample_rate_hz: float, *,
                          segment_length: int = 256, overlap: int | None = None,
                          nfft: int | None = None, window: str = "hann",
                          remove_segment_mean: bool = False) -> dict[str, Any]:
    """Strictly load a supported finite capture and return a portable PSD report.

    RAW32 and CAP20 inputs pass their existing capture-receipt validators.
    CF32 inputs require their adjacent format metadata. The explicit sample
    rate argument is used even when metadata includes a nominal or assumed rate.
    """
    source = Path(path)
    suffix = source.suffix.lower()
    if suffix == ".raw32":
        iq, metadata = read_raw32(source)
        source_format = "raw32"
        receipt_path = Path(metadata["source_capture_receipt_file"])
        receipt_hash = hashlib.sha256(receipt_path.read_bytes()).hexdigest().upper()
    elif suffix == ".cap20":
        iq, metadata = read_cap20(source)
        source_format = "cap20"
        receipt_path = Path(metadata["source_capture_receipt_file"])
        receipt_hash = hashlib.sha256(receipt_path.read_bytes()).hexdigest().upper()
    elif suffix in {".cf32", ".cfile", ".iq"}:
        iq, metadata = read_cf32(source)
        source_format = metadata["format"]
        sidecar = source.with_suffix(source.suffix + ".json")
        receipt_hash = hashlib.sha256(sidecar.read_bytes()).hexdigest().upper()
    else:
        raise ValueError("input must be a validated .raw32, .cap20 or metadata-backed .cf32/.cfile/.iq file")

    rate = _positive_rate(sample_rate_hz)
    length, overlap_value, fft_size, window_name = _settings(
        segment_length, overlap, nfft, window,
    )
    frequencies, density = welch_psd(
        iq, rate, segment_length=length, overlap=overlap_value, nfft=fft_size,
        window=window_name, remove_segment_mean=remove_segment_mean,
    )
    segment_count = 1 + (int(iq.size) - length) // (length - overlap_value)
    bin_width = rate / fft_size
    integrated_power = float(np.sum(density) * bin_width)
    source_digest = metadata.get("source_payload_sha256")
    if not isinstance(source_digest, str):
        source_digest = hashlib.sha256(source.read_bytes()).hexdigest().upper()
    saved_rate = metadata.get(
        "sample_rate_hz", metadata.get("sample_rate_hz_user_supplied")
    )
    if (isinstance(saved_rate, bool)
            or not isinstance(saved_rate, (int, float))
            or not math.isfinite(float(saved_rate))):
        saved_rate = None
    else:
        saved_rate = float(saved_rate)
    density_floor = np.finfo(np.float64).tiny
    bins = [
        {
            "fft_bin": index - fft_size // 2,
            "frequency_hz": float(frequency),
            "power_density_input_units2_per_hz": float(value),
            "power_density_db_re_1_input_units2_per_hz": float(
                10.0 * np.log10(max(float(value), density_floor))
            ),
        }
        for index, (frequency, value) in enumerate(zip(frequencies, density))
    ]
    return {
        "schema": "sdr8266-finite-capture-welch-psd/1",
        "result": "PASS",
        "scientific_disposition": "DESCRIPTIVE_ONLY",
        "claim_class": "HOST-DESCRIPTIVE",
        "input": {
            "payload_file": source.name,
            "payload_sha256": source_digest,
            "receipt_or_metadata_file": (
                receipt_path.name if suffix in {".raw32", ".cap20"}
                else source.with_suffix(source.suffix + ".json").name
            ),
            "receipt_or_metadata_sha256": receipt_hash,
            "source_format": source_format,
            "sample_count": int(iq.size),
            "sample_rate_hz": rate,
            "sample_rate_basis": "explicit user-supplied; not independently calibrated",
            "sample_rate_from_metadata_ignored": saved_rate,
        },
        "transform": {
            "spectrum": "two-sided complex Welch periodogram; fftshift order",
            "window": "periodic Hann" if window_name == "hann" else "rectangular",
            "segment_length_samples": length,
            "overlap_samples": overlap_value,
            "hop_samples": length - overlap_value,
            "segment_count": segment_count,
            "nfft": fft_size,
            "zero_padding": fft_size - length,
            "bin_width_hz": bin_width,
            "remove_segment_mean": bool(remove_segment_mean),
            "psd_normalization": "average |FFT(frame * window)|^2 / (sample_rate * sum(window^2))",
            "power_density_units": "input_sample_units^2/Hz",
            "integrated_power_input_units2": integrated_power,
            "frequency_scale_basis": "explicit user-supplied; not calibrated",
            "bin_count": fft_size,
            "bins": bins,
        },
        "interpretation_limits": [
            "The PSD is descriptive for these finite stored samples; its amplitude units come from the input file normalization.",
            "A sample-rate value from a capture receipt or CF32 sidecar was recorded for context but not used unless supplied explicitly.",
            "The frequency axis is only the explicit user-supplied scale and is not independently calibrated.",
            "Welch segment averaging trades frequency resolution for lower estimate variance; zero-padding interpolates bins and does not improve resolving power.",
            "This analysis does not establish source attribution, RF power, sensitivity, bandwidth, continuous reception or regulatory compliance.",
        ],
    }
