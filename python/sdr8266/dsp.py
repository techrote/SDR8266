"""Small, explicit DSP primitives for reproducible narrowband experiments.

Complex samples are dimensionless linear values.  Unless a capture manifest says
otherwise, they are not calibrated RF volts or dBm.  Positive frequency is a
counter-clockwise complex tone; tune(iq, offset_hz) shifts that tone down by the
requested positive offset.
"""

from __future__ import annotations

import math
from typing import Literal

import numpy as np

Array = np.ndarray
MAX_RESAMPLE_KERNEL_TAPS = 16_385


def _complex(iq: Array) -> Array:
    values = np.asarray(iq, dtype=np.complex128).reshape(-1)
    if values.size == 0:
        raise ValueError("at least one sample is required")
    if not np.all(np.isfinite(values)):
        raise ValueError("samples must be finite")
    return values


def _real(audio: Array) -> Array:
    values = np.asarray(audio, dtype=np.float64).reshape(-1)
    if values.size == 0:
        raise ValueError("at least one audio sample is required")
    if not np.all(np.isfinite(values)):
        raise ValueError("audio samples must be finite")
    return values


def complex_tone(sample_rate_hz: float, frequency_hz: float, duration_s: float,
                 amplitude: float = 1.0, phase_rad: float = 0.0) -> Array:
    _check_rate(sample_rate_hz)
    if duration_s <= 0 or amplitude < 0:
        raise ValueError("duration must be positive and amplitude nonnegative")
    count = max(1, int(round(sample_rate_hz * duration_s)))
    t = np.arange(count, dtype=np.float64) / sample_rate_hz
    return amplitude * np.exp(1j * (phase_rad + 2.0 * np.pi * frequency_hz * t))


def _check_rate(sample_rate_hz: float) -> None:
    if not math.isfinite(sample_rate_hz) or sample_rate_hz <= 0:
        raise ValueError("sample rate must be positive and finite")


def analytic_signal(audio: Array) -> Array:
    """Return the FFT Hilbert analytic signal using the standard even/odd mask."""
    x = _real(audio)
    n = x.size
    spectrum = np.fft.fft(x)
    mask = np.zeros(n, dtype=np.float64)
    mask[0] = 1.0
    if n % 2 == 0:
        mask[n // 2] = 1.0
        mask[1:n // 2] = 2.0
    else:
        mask[1:(n + 1) // 2] = 2.0
    return np.fft.ifft(spectrum * mask)


def am_modulate(audio: Array, modulation_index: float = 0.7,
                carrier_amplitude: float = 1.0) -> Array:
    """Create conventional double-sideband AM complex-envelope samples."""
    x = _real(audio)
    if not 0.0 <= modulation_index <= 1.0 or carrier_amplitude <= 0:
        raise ValueError("modulation index must be 0..1 and carrier positive")
    peak = max(float(np.max(np.abs(x))), np.finfo(float).tiny)
    normalized = x / peak
    envelope = 1.0 + modulation_index * normalized
    return carrier_amplitude * envelope.astype(np.complex128)


def nfm_modulate(audio: Array, sample_rate_hz: float,
                 deviation_hz: float = 2500.0) -> Array:
    """Create unit-amplitude narrowband FM at zero IF from audio in -1..1."""
    _check_rate(sample_rate_hz)
    x = _real(audio)
    if deviation_hz <= 0 or deviation_hz >= sample_rate_hz / 2:
        raise ValueError("deviation must be positive and below Nyquist")
    peak = max(float(np.max(np.abs(x))), np.finfo(float).tiny)
    normalized = x / peak
    phase = np.cumsum((2.0 * np.pi * deviation_hz / sample_rate_hz) * normalized)
    return np.exp(1j * phase)


def ssb_modulate(audio: Array, sideband: Literal["usb", "lsb"] = "usb") -> Array:
    """Create an analytic single-sideband complex envelope.

    USB occupies positive complex-baseband frequencies. LSB is its conjugate.
    The returned value is normalized so that its real part reconstructs audio.
    """
    x = _real(audio)
    analytic = analytic_signal(x)
    if sideband.lower() == "usb":
        return analytic
    if sideband.lower() == "lsb":
        return np.conjugate(analytic)
    raise ValueError("sideband must be 'usb' or 'lsb'")


def cw_modulate(gate: Array, sample_rate_hz: float, tone_hz: float = 700.0) -> Array:
    """Generate an on/off keyed CW beat note from a 0..1 gate envelope."""
    _check_rate(sample_rate_hz)
    envelope = np.clip(_real(gate), 0.0, 1.0)
    if abs(tone_hz) >= sample_rate_hz / 2:
        raise ValueError("CW tone must be below Nyquist")
    t = np.arange(envelope.size, dtype=np.float64) / sample_rate_hz
    return envelope * np.exp(1j * 2.0 * np.pi * tone_hz * t)


def add_awgn(iq: Array, snr_db: float, seed: int = 8266) -> Array:
    """Add seeded circular complex white noise at the requested average SNR."""
    x = _complex(iq)
    power = float(np.mean(np.abs(x) ** 2))
    if power == 0:
        raise ValueError("cannot set SNR for a zero-power input")
    noise_power = power / (10.0 ** (snr_db / 10.0))
    rng = np.random.default_rng(seed)
    noise = (rng.standard_normal(x.size) + 1j * rng.standard_normal(x.size))
    return x + noise * math.sqrt(noise_power / 2.0)


def add_iq_imbalance(iq: Array, gain_error: float = 0.0,
                     phase_error_deg: float = 0.0) -> Array:
    """Apply a simple widely-linear gain/phase imbalance model."""
    x = _complex(iq)
    if abs(gain_error) >= 1.0:
        raise ValueError("gain error magnitude must be below one")
    g_i = 1.0 + gain_error
    g_q = 1.0 - gain_error
    theta = math.radians(phase_error_deg)
    return g_i * x.real + 1j * g_q * (x.imag * math.cos(theta) + x.real * math.sin(theta))


def quantize_iq(iq: Array, bits: int = 8, full_scale: float = 1.0) -> Array:
    """Round and saturate I and Q independently; return complex float samples."""
    x = _complex(iq)
    if bits < 2 or bits > 16 or full_scale <= 0:
        raise ValueError("bits must be 2..16 and full scale positive")
    limit = (1 << (bits - 1)) - 1
    scale = limit / full_scale
    # Use a symmetric signed range so reconstructed samples never exceed full_scale.
    i = np.clip(np.rint(x.real * scale), -limit, limit) / scale
    q = np.clip(np.rint(x.imag * scale), -limit, limit) / scale
    return i + 1j * q


def tune(iq: Array, sample_rate_hz: float, offset_hz: float) -> Array:
    """Shift a positive offset down to DC; negative offset shifts up to DC."""
    _check_rate(sample_rate_hz)
    x = _complex(iq)
    if abs(offset_hz) >= sample_rate_hz / 2:
        raise ValueError("digital tuning offset must be inside Nyquist")
    phase = -2.0 * np.pi * offset_hz * np.arange(x.size, dtype=np.float64) / sample_rate_hz
    return x * np.exp(1j * phase)


def design_lowpass(cutoff_hz: float, sample_rate_hz: float, taps: int = 129) -> Array:
    """Hamming-windowed sinc FIR, normalized to unity DC gain."""
    _check_rate(sample_rate_hz)
    if not 0 < cutoff_hz < sample_rate_hz / 2:
        raise ValueError("cutoff must be between zero and Nyquist")
    if taps < 3 or taps % 2 == 0:
        raise ValueError("FIR tap count must be odd and at least three")
    n = np.arange(taps, dtype=np.float64) - (taps - 1) / 2.0
    h = (2.0 * cutoff_hz / sample_rate_hz) * np.sinc(2.0 * cutoff_hz * n / sample_rate_hz)
    h *= np.hamming(taps)
    h /= np.sum(h)
    return h


def fir_filter(samples: Array, coefficients: Array) -> Array:
    """Causal FIR with zero initial state and output length equal to input."""
    x = np.asarray(samples).reshape(-1)
    h = np.asarray(coefficients, dtype=np.float64).reshape(-1)
    if x.size == 0 or h.size == 0:
        raise ValueError("samples and coefficients must be nonempty")
    return np.convolve(x, h, mode="full")[:x.size]


def dc_correct(iq: Array) -> Array:
    x = _complex(iq)
    return x - np.mean(x)


def agc(samples: Array, sample_rate_hz: float, target: float = 0.25,
        attack_s: float = 0.01, release_s: float = 0.2, floor: float = 1e-5) -> Array:
    """One-pole envelope AGC with separate attack and release constants."""
    _check_rate(sample_rate_hz)
    x = np.asarray(samples).reshape(-1)
    if x.size == 0 or target <= 0 or attack_s <= 0 or release_s <= 0 or floor <= 0:
        raise ValueError("AGC parameters and input must be positive and nonempty")
    mag = np.abs(x)
    env = np.empty(mag.size, dtype=np.float64)
    attack = math.exp(-1.0 / (sample_rate_hz * attack_s))
    release = math.exp(-1.0 / (sample_rate_hz * release_s))
    state = max(float(mag[0]), floor)
    for i, value in enumerate(mag):
        coefficient = attack if value > state else release
        state = coefficient * state + (1.0 - coefficient) * float(value)
        env[i] = max(state, floor)
    return x * (target / env)


def am_demodulate(iq: Array, sample_rate_hz: float, cutoff_hz: float = 4000.0,
                  taps: int = 129) -> Array:
    x = _complex(iq)
    envelope = np.abs(x)
    envelope -= np.mean(envelope)
    return fir_filter(envelope, design_lowpass(cutoff_hz, sample_rate_hz, taps))


def nfm_demodulate(iq: Array, sample_rate_hz: float, deviation_hz: float,
                   cutoff_hz: float = 4000.0, taps: int = 129) -> Array:
    _check_rate(sample_rate_hz)
    x = _complex(iq)
    if not 0 < deviation_hz < sample_rate_hz / 2:
        raise ValueError("deviation must be positive and below Nyquist")
    phase_step = np.angle(x[1:] * np.conjugate(x[:-1]))
    audio = np.concatenate(([0.0], phase_step * sample_rate_hz / (2.0 * np.pi * deviation_hz)))
    return fir_filter(audio, design_lowpass(cutoff_hz, sample_rate_hz, taps))


def ssb_demodulate(iq: Array, sample_rate_hz: float, cutoff_hz: float = 4000.0,
                   taps: int = 129) -> Array:
    x = _complex(iq)
    audio = np.real(x)
    return fir_filter(audio, design_lowpass(cutoff_hz, sample_rate_hz, taps))


def cw_demodulate(iq: Array, sample_rate_hz: float, beat_hz: float = 700.0,
                  cutoff_hz: float = 1200.0, taps: int = 129) -> Array:
    baseband = tune(iq, sample_rate_hz, beat_hz)
    envelope = np.abs(baseband)
    envelope -= np.mean(envelope)
    return fir_filter(envelope, design_lowpass(cutoff_hz, sample_rate_hz, taps))


def demodulate(iq: Array, sample_rate_hz: float, mode: str, *,
               offset_hz: float = 0.0, cutoff_hz: float = 3000.0,
               deviation_hz: float = 2500.0, beat_hz: float = 700.0,
               taps: int = 129, compensate_delay: bool = True) -> tuple[Array, int]:
    """Tune then demodulate AM, NFM, USB, LSB or CW; return audio and delay."""
    x = tune(iq, sample_rate_hz, offset_hz) if offset_hz else _complex(iq)
    normalized_mode = mode.strip().upper()
    if normalized_mode == "AM":
        audio = am_demodulate(x, sample_rate_hz, cutoff_hz, taps)
    elif normalized_mode in {"NFM", "FM"}:
        audio = nfm_demodulate(x, sample_rate_hz, deviation_hz, cutoff_hz, taps)
    elif normalized_mode in {"USB", "LSB", "SSB"}:
        audio = ssb_demodulate(x, sample_rate_hz, cutoff_hz, taps)
    elif normalized_mode == "CW":
        audio = cw_demodulate(x, sample_rate_hz, beat_hz, cutoff_hz, taps)
    else:
        raise ValueError("mode must be AM, NFM, USB, LSB or CW")
    delay = (taps - 1) // 2
    if compensate_delay:
        audio = audio[delay:]
    return audio, delay


def _resample_sinc_stage(samples: Array, input_rate_hz: float,
                         output_rate_hz: float, half_taps: int,
                         output_count: int, cutoff_hz: float | None) -> Array:
    """One bounded-support windowed-sinc stage, with output-domain support."""
    x = np.asarray(samples).reshape(-1)
    rate_ratio = min(1.0, output_rate_hz / input_rate_hz)
    if cutoff_hz is not None:
        if not math.isfinite(cutoff_hz) or cutoff_hz <= 0:
            raise ValueError("cutoff_hz must be positive and finite")
        if cutoff_hz >= min(input_rate_hz, output_rate_hz) / 2.0:
            raise ValueError("cutoff_hz must be below both input and output Nyquist")
        rate_ratio = min(rate_ratio, 2.0 * cutoff_hz / input_rate_hz)
    if not math.isfinite(rate_ratio) or rate_ratio <= 0:
        raise ValueError("resampler cutoff/rate ratio must be positive and finite")

    max_radius = (MAX_RESAMPLE_KERNEL_TAPS - 1) // 2
    required_radius = half_taps / rate_ratio
    if (not math.isfinite(required_radius)
            or half_taps > max_radius
            or required_radius > max_radius):
        raise ValueError(
            "resampler kernel would exceed the "
            f"{MAX_RESAMPLE_KERNEL_TAPS:,}-tap limit; use a higher cutoff "
            "or a less extreme rate conversion"
        )
    radius = max(half_taps, int(math.ceil(required_radius)))
    offsets = np.arange(-radius, radius + 1, dtype=np.int64)
    window = np.kaiser(offsets.size, 8.6)
    result = np.empty(output_count, dtype=np.result_type(x.dtype, np.float64))
    positions_per_output = input_rate_hz / output_rate_hz
    # Bound each temporary 2-D matrix to about one million entries even when
    # the input-to-output ratio is large (for example 40 MS/s to 48 kHz).
    rows_per_block = max(1, min(2048, 1_000_000 // offsets.size))
    for start in range(0, output_count, rows_per_block):
        stop = min(output_count, start + rows_per_block)
        positions = np.arange(start, stop, dtype=np.float64) * positions_per_output
        centers = np.floor(positions).astype(np.int64)
        indices = centers[:, None] + offsets[None, :]
        delta = positions[:, None] - indices
        weights = rate_ratio * np.sinc(rate_ratio * delta) * window[None, :]
        valid = (indices >= 0) & (indices < x.size)
        weights *= valid
        weights /= np.maximum(np.sum(weights, axis=1, keepdims=True), 1e-15)
        clipped = np.clip(indices, 0, x.size - 1)
        result[start:stop] = np.sum(x[clipped] * weights, axis=1)
    return result


def resample_sinc(samples: Array, input_rate_hz: float, output_rate_hz: float,
                  half_taps: int = 12, *, cutoff_hz: float | None = None,
                  output_count: int | None = None) -> Array:
    """Anti-aliased windowed-sinc resampling with duration-based output count.

    ``half_taps`` is the interpolation support measured in output-rate cycles.
    Large downsampling ratios are split into 2:1 stages so a low audio rate
    does not require one enormous temporary kernel. ``cutoff_hz`` optionally
    limits the final passband; without it, the cutoff is the lower Nyquist.
    ``output_count`` can pin the final integer length to the original capture
    duration after staged decimation.
    """
    _check_rate(input_rate_hz)
    _check_rate(output_rate_hz)
    x = np.asarray(samples).reshape(-1)
    if (x.size == 0 or not isinstance(half_taps, (int, np.integer))
            or half_taps < 2):
        raise ValueError("samples must be nonempty and half_taps >= 2")
    if not np.all(np.isfinite(x)):
        raise ValueError("samples must be finite")
    if output_count is not None and (
            not isinstance(output_count, (int, np.integer)) or output_count < 1):
        raise ValueError("output_count must be a positive integer")

    desired_count = (
        int(output_count) if output_count is not None else max(
            1, int(round(x.size * output_rate_hz / input_rate_hz)))
    )
    current = x
    current_rate = input_rate_hz
    while current_rate / output_rate_hz > 2.0 and current.size > 1:
        next_rate = current_rate / 2.0
        intermediate_count = (current.size + 1) // 2
        current = _resample_sinc_stage(
            current, current_rate, next_rate, half_taps,
            intermediate_count, None,
        )
        current_rate = next_rate

    return _resample_sinc_stage(
        current, current_rate, output_rate_hz, half_taps,
        desired_count, cutoff_hz,
    )


def spectrum(samples: Array, sample_rate_hz: float, fft_size: int | None = None,
             window: Literal["hann", "rect"] = "hann") -> tuple[Array, Array]:
    """Return shifted Hz bins and relative dBFS amplitude bins."""
    _check_rate(sample_rate_hz)
    x = _complex(samples)
    n = min(x.size, fft_size or x.size)
    if n < 2:
        raise ValueError("at least two samples are required for a spectrum")
    x = x[:n]
    if window == "hann":
        w = np.hanning(n)
    elif window == "rect":
        w = np.ones(n)
    else:
        raise ValueError("window must be hann or rect")
    coherent_gain = max(float(np.mean(w)), 1e-15)
    bins = np.fft.fftshift(np.fft.fft(x * w, n=n)) / (n * coherent_gain)
    hz = np.fft.fftshift(np.fft.fftfreq(n, 1.0 / sample_rate_hz))
    db = 20.0 * np.log10(np.maximum(np.abs(bins), 1e-12))
    return hz, db


def rms(samples: Array) -> float:
    x = np.asarray(samples).reshape(-1)
    if x.size == 0:
        raise ValueError("samples must be nonempty")
    return float(np.sqrt(np.mean(np.abs(x) ** 2)))


def snr_db(reference: Array, measured: Array) -> float:
    ref = np.asarray(reference).reshape(-1)
    got = np.asarray(measured).reshape(-1)
    if ref.size != got.size or ref.size == 0:
        raise ValueError("reference and measured arrays must have equal nonzero length")
    error = got - ref
    signal_power = float(np.mean(np.abs(ref) ** 2))
    noise_power = float(np.mean(np.abs(error) ** 2))
    if signal_power == 0:
        return float("-inf")
    if noise_power == 0:
        return float("inf")
    return 10.0 * math.log10(signal_power / noise_power)


def phase_jumps(iq: Array) -> tuple[int, float]:
    """Count large adjacent phase steps and report the largest absolute step."""
    x = _complex(iq)
    if x.size < 2:
        return 0, 0.0
    delta = np.angle(x[1:] * np.conjugate(x[:-1]))
    return int(np.count_nonzero(np.abs(delta) > np.pi * 0.9)), float(np.max(np.abs(delta)))
