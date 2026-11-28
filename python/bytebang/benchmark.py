"""Comparable host-only encoding measurements using one declared FIR model."""
from __future__ import annotations

import math
import platform
import time
import numpy as np

from .encoders import ENCODERS, encode_levels, unpack_bits, pattern_dictionary


def _circular_boxcar(values, window):
    # Odd-length symmetric FIR on a periodic test signal: no edge transients.
    half = window // 2
    padded = np.concatenate((values[-half:], values, values[:half]))
    return np.convolve(padded, np.ones(window) / window, mode="valid")


def _spectral_measurement(reference, reconstructed, cycles, sample_rate):
    n = len(reference)
    phase = np.arange(n, dtype=np.float64) * (2 * np.pi * cycles / n)
    sine, cosine = np.sin(phase), np.cos(phase)
    dc = float(np.mean(reconstructed))
    sin_component = float(2 * np.dot(reconstructed - dc, sine) / n)
    cos_component = float(2 * np.dot(reconstructed - dc, cosine) / n)
    amplitude = math.hypot(sin_component, cos_component)
    fit = dc + sin_component * sine + cos_component * cosine
    residual = reconstructed - fit
    noise = float(np.sqrt(np.mean(residual * residual)))
    spectrum = np.fft.rfft(reconstructed - dc) * (2.0 / n)
    harmonic_power = sum(abs(spectrum[cycles * h]) ** 2
                         for h in range(2, 11) if cycles * h < len(spectrum))
    retained = np.zeros(len(spectrum), dtype=bool)
    retained[0] = True
    for h in range(1, 11):
        if cycles * h < len(retained):
            retained[cycles * h] = True
    # Explicit research band, not a claim about analogue television response.
    band = np.fft.rfftfreq(n, 1 / sample_rate) <= sample_rate / 64
    inband = float(np.sqrt(np.sum(abs(spectrum[band & ~retained]) ** 2) / 2))
    error = reconstructed - reference
    return {
        "tone_hz": sample_rate * cycles / n,
        "reference_amplitude": 0.4, "measured_amplitude": amplitude,
        "amplitude_error": amplitude - 0.4,
        "phase_error_rad": math.atan2(cos_component, sin_component),
        "dc_offset": dc - 0.5,
        "rmse_against_unfiltered_source": float(np.sqrt(np.mean(error * error))),
        "residual_rms_after_tone_fit": noise,
        "snr_db_after_tone_fit": None if noise == 0 else float(20 * math.log10(max(amplitude, 1e-300) / math.sqrt(2) / noise)),
        "thd_ratio_harmonics_2_to_10": None if amplitude == 0 else float(math.sqrt(harmonic_power) / amplitude),
        "inband_nonharmonic_rms": inband,
        "inband_upper_hz": sample_rate / 64,
        "nonharmonic_total_rms": float(np.sqrt(np.sum(abs(spectrum[~retained]) ** 2) / 2)),
    }


def run_benchmark(*, samples=65536, repeat=3, sample_rate=1_000_000, word_bits=8):
    if type(samples) is not int or samples < 4096 or samples > 262144 or samples & (samples - 1):
        raise ValueError("samples must be a power of two in 4096..262144")
    if type(repeat) is not int or not 1 <= repeat <= 10:
        raise ValueError("repeat must be 1..10")
    if not math.isfinite(sample_rate) or not 1 <= sample_rate <= 160_000_000:
        raise ValueError("invalid sample rate")
    window = 63
    rows = []
    for cycles in (8, 32, 128, 512):
        phase = np.arange(samples) * (2 * np.pi * cycles / samples)
        source = 0.5 + 0.4 * np.sin(phase)
        for encoder in ENCODERS:
            durations = []
            for _ in range(repeat):
                start = time.perf_counter()
                packed = encode_levels(source, method=encoder, word_bits=word_bits)
                durations.append(time.perf_counter() - start)
            decoded = _circular_boxcar(unpack_bits(packed, samples).astype(float), window)
            row = _spectral_measurement(source, decoded, cycles, sample_rate)
            row.update(encoder=encoder, word_bits=word_bits,
                       encode_seconds_median=float(np.median(durations)),
                       host_encode_bits_per_second=samples / float(np.median(durations)),
                       packed_bytes=int(packed.nbytes),
                       source_array_bytes=int(source.nbytes),
                       reconstruction_array_bytes=int(decoded.nbytes))
            rows.append(row)
    dictionary = pattern_dictionary(word_bits, optimize=True)
    return {
        "evidence_class": "NATIVE_PASS", "source": "SIMULATION",
        "host": platform.platform(), "numpy": np.__version__,
        "sample_rate_hz_model": sample_rate, "samples": samples, "repeats": repeat,
        "reconstruction": {"kind": "periodic symmetric rectangular FIR", "taps": window,
                           "physical_load": "NOT_MODELLED"},
        "rate_boundary": "Host encoding throughput only; no MCU or physical output measurement.",
        "dictionary": {"word_bits": word_bits, "words": int(dictionary.shape[0]),
                       "unpacked_bytes": int(dictionary.nbytes),
                       "objective": "minimum cumulative-area squared error over cyclic phase candidates"},
        "rows": rows,
    }
