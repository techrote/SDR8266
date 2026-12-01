"""Bounded time-frequency views for finite complex captures.

The function returns bin frequencies and frame-center times under the supplied
sample-rate scale. The rate may be assumed; this module does not calibrate it.
"""

from __future__ import annotations

import math

import numpy as np


MAX_SPECTROGRAM_FFT_SIZE = 65_536
MAX_SPECTROGRAM_FRAME_CELLS = 1_048_576


def _positive_rate(sample_rate_hz: float) -> float:
    if isinstance(sample_rate_hz, (bool, np.bool_)):
        raise ValueError("sample rate must be positive and finite")
    try:
        rate = float(sample_rate_hz)
    except (TypeError, OverflowError, ValueError) as exc:
        raise ValueError("sample rate must be positive and finite") from exc
    if not math.isfinite(rate) or rate <= 0:
        raise ValueError("sample rate must be positive and finite")
    return rate


def finite_spectrogram(samples: np.ndarray, sample_rate_hz: float, *,
                       segment_length: int = 1024,
                       overlap: int | None = None,
                       max_frames: int = 100,
                       window: str = "hann"
                       ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return ``(frequency_hz, frame_center_s, magnitude_dbfs)`` arrays.

    ``magnitude_dbfs`` has shape ``(frames, frequency_bins)`` and follows the
    Workbench's coherent-gain-corrected amplitude scale. Frames use a 50%
    overlap by default. When the input is shorter than ``segment_length``, one
    frame spans the complete record. If more than ``max_frames`` are available,
    only the latest frames are retained, but their timestamps remain relative
    to the beginning of the complete capture.

    The time and frequency scales use the supplied sample rate. A generated,
    assumed, metadata-derived, or uncalibrated rate remains just that scale;
    no physical clock calibration follows from these coordinates.
    """
    rate = _positive_rate(sample_rate_hz)
    values = np.asarray(samples, dtype=np.complex128).reshape(-1)
    if values.size < 2:
        raise ValueError("at least two samples are required for a spectrogram")
    if not np.all(np.isfinite(values.real)) or not np.all(np.isfinite(values.imag)):
        raise ValueError("samples must be finite")

    if (not isinstance(segment_length, (int, np.integer))
            or isinstance(segment_length, (bool, np.bool_))
            or not 2 <= int(segment_length) <= MAX_SPECTROGRAM_FFT_SIZE):
        raise ValueError(
            f"segment_length must be an integer from 2 to {MAX_SPECTROGRAM_FFT_SIZE:,}"
        )
    requested_length = int(segment_length)
    if overlap is None:
        overlap_value = requested_length // 2
    elif (not isinstance(overlap, (int, np.integer))
          or isinstance(overlap, (bool, np.bool_))):
        raise ValueError("overlap must be an integer from 0 to segment_length - 1")
    else:
        overlap_value = int(overlap)
    if not 0 <= overlap_value < requested_length:
        raise ValueError("overlap must be from 0 to segment_length - 1")
    if (not isinstance(max_frames, (int, np.integer))
            or isinstance(max_frames, (bool, np.bool_))
            or not 1 <= int(max_frames) <= 4096):
        raise ValueError("max_frames must be an integer from 1 to 4096")
    max_frames_value = int(max_frames)
    window_name = window.strip().casefold() if isinstance(window, str) else ""
    if window_name not in {"hann", "rect"}:
        raise ValueError("window must be 'hann' or 'rect'")

    frame_length = min(requested_length, int(values.size))
    hop = frame_length if frame_length < requested_length else requested_length - overlap_value
    frame_count = 1 + (int(values.size) - frame_length) // hop
    selected_count = min(frame_count, max_frames_value)
    if selected_count * frame_length > MAX_SPECTROGRAM_FRAME_CELLS:
        raise ValueError(
            "requested spectrogram frame buffer exceeds the "
            f"{MAX_SPECTROGRAM_FRAME_CELLS:,}-cell limit"
        )
    first_frame = frame_count - selected_count
    starts = np.arange(first_frame, frame_count, dtype=np.int64) * hop
    offsets = np.arange(frame_length, dtype=np.int64)
    frames = values[starts[:, None] + offsets[None, :]]

    if window_name == "hann":
        coefficients = np.hanning(frame_length)
    else:
        coefficients = np.ones(frame_length, dtype=np.float64)
    coherent_gain = max(float(np.mean(coefficients)), 1e-15)
    transformed = np.fft.fftshift(
        np.fft.fft(frames * coefficients[None, :], axis=1), axes=1,
    ) / (frame_length * coherent_gain)
    magnitude = np.maximum(np.abs(transformed), 1e-12)
    levels_db = 20.0 * np.log10(magnitude)
    frequencies_hz = np.fft.fftshift(np.fft.fftfreq(frame_length, d=1.0 / rate))
    frame_center_s = (starts.astype(np.float64) + (frame_length - 1) / 2.0) / rate
    return frequencies_hz, frame_center_s, levels_db
