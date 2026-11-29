"""Deterministic fixed-point host model for the experimental RX low-IF path.

This model follows the local RX 0.1.15 loop: 32-conversion IQ_EST samples,
the Q8 DC tracker, cycle-counter phase NCO, signed-i16 input bound, modulo
two-stage CIC and the target's per-output normalization. It is a synthetic
software check, not a calibrated radio or an independent physical model.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from sdr8266.ask import FIXED_FRAME, SYMBOL_RATE_BPS, frame_bits


U32_MASK = (1 << 32) - 1
I16_MIN = -(1 << 15)
I16_MAX = (1 << 15) - 1
MAX_CIC_INPUT = 4096
SINE_TABLE = np.asarray(
    [
        math.floor(16383.0 * math.sin(i * math.pi / 512.0) + 0.5)
        if math.sin(i * math.pi / 512.0) >= 0
        else math.ceil(16383.0 * math.sin(i * math.pi / 512.0) - 0.5)
        for i in range(257)
    ],
    dtype=np.int32,
)


def pll_offset_units_for_low_if(requested_if_hz: int) -> int:
    """Return the local negative 1/1024-MHz PLL offset for a positive IF."""
    if isinstance(requested_if_hz, bool) or not isinstance(requested_if_hz, int):
        raise ValueError("requested IF must be an integer in 20,000..400,000 Hz")
    if not 20_000 <= requested_if_hz <= 400_000:
        raise ValueError("requested IF must be in 20,000..400,000 Hz")
    units = -((requested_if_hz * 1024 + 500_000) // 1_000_000)
    if not -410 <= units <= -20:
        raise ValueError("requested IF is outside the firmware PLL-offset range")
    return units


def realized_if_hz(pll_offset_units: int) -> float:
    """Return the absolute IF represented by a signed PLL offset step."""
    if isinstance(pll_offset_units, bool) or not isinstance(pll_offset_units, int):
        raise ValueError("PLL offset units must be an integer")
    return abs(pll_offset_units) * 1_000_000.0 / 1024.0


def nco_phase_step(cpu_hz: int, pll_offset_units: int) -> int:
    """Reproduce RX 0.1.15's unsigned 32-bit phase increment per CPU cycle."""
    if cpu_hz <= 0 or pll_offset_units >= 0 or abs(pll_offset_units) > 410:
        raise ValueError("positive CPU rate and negative low-IF PLL offset are required")
    numerator = abs(pll_offset_units) * 1_000_000
    return ((numerator << 32) // (1024 * cpu_hz)) & U32_MASK


def _sine_at(phase: int) -> int:
    phase &= 1023
    quadrant, offset = phase >> 8, phase & 255
    if quadrant == 0:
        return int(SINE_TABLE[offset])
    if quadrant == 1:
        return int(SINE_TABLE[256 - offset])
    if quadrant == 2:
        return -int(SINE_TABLE[offset])
    return -int(SINE_TABLE[256 - offset])


def _signed32(value: int) -> int:
    value &= U32_MASK
    return value - (1 << 32) if value & (1 << 31) else value


def _trunc_div(numerator: int, denominator: int) -> int:
    """Integer division with the target C++ truncation-toward-zero rule."""
    if numerator < 0:
        return -((-numerator) // denominator)
    return numerator // denominator


def run_lowif_fixed_point(
    sample_i: np.ndarray,
    sample_q: np.ndarray,
    cycle_count: np.ndarray,
    *,
    cpu_hz: int = 80_000_000,
    pll_offset_units: int = -102,
    decimation: int = 256,
) -> tuple[np.ndarray, np.ndarray]:
    """Run a deterministic host model of the bounded RX 0.1.15 capture loop."""
    i_values = np.asarray(sample_i, dtype=np.int64).reshape(-1)
    q_values = np.asarray(sample_q, dtype=np.int64).reshape(-1)
    cycles = np.asarray(cycle_count, dtype=np.uint64).reshape(-1)
    if not (i_values.size == q_values.size == cycles.size) or cycles.size < decimation:
        raise ValueError("I, Q and cycle arrays must have equal length >= decimation")
    if not 32 <= decimation <= 512:
        raise ValueError("CIC decimation must be in 32..512")
    if np.any(i_values < I16_MIN) or np.any(i_values > I16_MAX):
        raise ValueError("I estimator inputs must fit signed i16")
    if np.any(q_values < I16_MIN) or np.any(q_values > I16_MAX):
        raise ValueError("Q estimator inputs must fit signed i16")
    if np.any(cycles > U32_MASK):
        raise ValueError("cycle counter values must be unsigned 32-bit")

    phase_step = nco_phase_step(cpu_hz, pll_offset_units)
    dc_i = dc_q = 0
    i1 = i2 = q1 = q2 = 0
    previous_i2 = previous_q2 = 0
    previous_ci = previous_cq = 0
    previous_i = previous_q = 0
    previous_cycle = 0
    decimation_count = 0
    have_previous = False
    output_i: list[int] = []
    output_q: list[int] = []
    normalization = decimation * decimation

    for index in range(cycles.size):
        if have_previous:
            dc_i += ((previous_i << 8) - dc_i) >> 11
            dc_q += ((previous_q << 8) - dc_q) >> 11
            corrected_i = previous_i - (dc_i >> 8)
            corrected_q = previous_q - (dc_q >> 8)
            bounded_i = min(I16_MAX, max(I16_MIN, corrected_i))
            bounded_q = min(I16_MAX, max(I16_MIN, corrected_q))
            phase = (((previous_cycle * phase_step) & U32_MASK) >> 22)
            sine = _sine_at(phase)
            cosine = _sine_at(phase + 256)
            mix_i = (bounded_i * cosine + bounded_q * sine) >> 18
            mix_q = (bounded_q * cosine - bounded_i * sine) >> 18
            if abs(mix_i) > MAX_CIC_INPUT or abs(mix_q) > MAX_CIC_INPUT:
                raise AssertionError("mixer output exceeds the firmware CIC input bound")
            i1 = (i1 + mix_i) & U32_MASK
            q1 = (q1 + mix_q) & U32_MASK
            i2 = (i2 + i1) & U32_MASK
            q2 = (q2 + q1) & U32_MASK
            decimation_count += 1
            if decimation_count == decimation:
                decimation_count = 0
                ci = (i2 - previous_i2) & U32_MASK
                cq = (q2 - previous_q2) & U32_MASK
                cic_i = _signed32((ci - previous_ci) & U32_MASK)
                cic_q = _signed32((cq - previous_cq) & U32_MASK)
                previous_i2, previous_q2 = i2, q2
                previous_ci, previous_cq = ci, cq
                out_i = _trunc_div(cic_i * 512, normalization)
                out_q = _trunc_div(cic_q * 512, normalization)
                output_i.append(min(I16_MAX, max(I16_MIN, out_i)))
                output_q.append(min(I16_MAX, max(I16_MIN, out_q)))

        previous_i = int(i_values[index])
        previous_q = int(q_values[index])
        previous_cycle = int(cycles[index])
        have_previous = True

    return np.asarray(output_i, dtype=np.int16), np.asarray(output_q, dtype=np.int16)


def make_synthetic_profile0(
    *,
    requested_if_hz: int = 100_000,
    decimation: int = 256,
    cpu_mhz: int = 80,
    raw_estimator_rate_hz: float = 250_000.0,
    frequency_error_hz: float = 0.0,
    noise_rms: float = 2.0,
    cycle_jitter: int = 2,
    seed: int = 8266,
    counter_start: int = 0xFFFFFF00,
) -> tuple[np.ndarray, float, dict[str, Any]]:
    """Create an owned-ASK synthetic fixture, run the fixed-point RX model."""
    if not math.isfinite(raw_estimator_rate_hz) or raw_estimator_rate_hz < 100_000:
        raise ValueError("raw estimator rate must be finite and at least 100 ksample/s")
    if not math.isfinite(frequency_error_hz) or abs(frequency_error_hz) > 100_000:
        raise ValueError("frequency error must be finite and within ±100 kHz")
    if not math.isfinite(noise_rms) or noise_rms < 0 or noise_rms > 1000:
        raise ValueError("noise_rms must be finite and in 0..1000")
    if not 0 <= cycle_jitter <= 32:
        raise ValueError("cycle_jitter must be in 0..32 CPU cycles")
    if not 0 <= counter_start <= U32_MASK:
        raise ValueError("counter_start must fit unsigned 32-bit")
    if cpu_mhz not in (80, 160):
        raise ValueError("model CPU frequency must be 80 or 160 MHz")

    pll_units = pll_offset_units_for_low_if(requested_if_hz)
    cpu_hz = cpu_mhz * 1_000_000
    carrier_hz = realized_if_hz(pll_units) + frequency_error_hz
    rng = np.random.default_rng(seed)
    bit_values = np.asarray(frame_bits(FIXED_FRAME), dtype=np.uint8)
    leading_s = 0.15
    frame_s = len(bit_values) / SYMBOL_RATE_BPS
    trailing_s = 0.15
    duration_s = leading_s + frame_s + trailing_s
    sample_count = int(math.ceil(duration_s * raw_estimator_rate_hz))
    if sample_count > 1_000_000:
        raise ValueError("synthetic model capture is limited to one million estimator windows")

    nominal_cycles = max(1, int(round(cpu_hz / raw_estimator_rate_hz)))
    increments = np.full(sample_count - 1, nominal_cycles, dtype=np.int64)
    if cycle_jitter:
        increments += rng.integers(-cycle_jitter, cycle_jitter + 1,
                                   size=sample_count - 1, dtype=np.int64)
    elapsed = np.empty(sample_count, dtype=np.int64)
    elapsed[0] = 0
    np.cumsum(increments, out=elapsed[1:])
    cycles = (elapsed + np.int64(counter_start)) & U32_MASK
    time_s = elapsed.astype(np.float64) / cpu_hz

    frame_active = (time_s >= leading_s) & (time_s < leading_s + frame_s)
    bit_index = np.floor((time_s - leading_s) * SYMBOL_RATE_BPS).astype(np.int64)
    bit_index = np.clip(bit_index, 0, len(bit_values) - 1)
    high = frame_active & (bit_values[bit_index] == 1)
    low = frame_active & (bit_values[bit_index] == 0)
    envelope = np.where(high, 300.0, np.where(low, 100.0, 0.0))

    phase = 2.0 * math.pi * carrier_hz * time_s
    i_signal = envelope * np.cos(phase) + 240.0
    q_signal = envelope * np.sin(phase) - 160.0
    if noise_rms:
        i_signal += rng.normal(0.0, noise_rms, sample_count)
        q_signal += rng.normal(0.0, noise_rms, sample_count)
    sample_i = np.clip(np.rint(i_signal), I16_MIN, I16_MAX).astype(np.int16)
    sample_q = np.clip(np.rint(q_signal), I16_MIN, I16_MAX).astype(np.int16)

    output_i, output_q = run_lowif_fixed_point(
        sample_i, sample_q, cycles,
        cpu_hz=cpu_hz,
        pll_offset_units=pll_units,
        decimation=decimation,
    )
    iq = (output_i.astype(np.float64) + 1j * output_q.astype(np.float64)) / 32768.0
    raw_rate_observed = cpu_hz / float(np.median(increments))
    output_rate = raw_rate_observed / decimation
    details: dict[str, Any] = {
        "model": "rx-iqest-lowif-fixedpoint-v1",
        "claim_class": "DERIVED/SIMULATED",
        "hardware_accessed": False,
        "radio_emission": False,
        "frame_hex": FIXED_FRAME.hex(),
        "frame_profile": 0,
        "symbol_rate_bps": SYMBOL_RATE_BPS,
        "requested_if_hz": requested_if_hz,
        "pll_offset_units": pll_units,
        "realized_if_hz_from_pll_step": carrier_hz - frequency_error_hz,
        "injected_frequency_error_hz": frequency_error_hz,
        "cpu_hz": cpu_hz,
        "decimation": decimation,
        "estimator_window_conversions": 32,
        "raw_estimator_rate_hz_nominal": raw_estimator_rate_hz,
        "raw_estimator_rate_hz_observed_median": raw_rate_observed,
        "output_rate_hz_observed_median": output_rate,
        "sample_count": int(iq.size),
        "raw_estimator_window_count": int(sample_count),
        "input_mark_amplitude_codes": 300,
        "input_space_amplitude_codes": 100,
        "input_dc_i_codes": 240,
        "input_dc_q_codes": -160,
        "noise_rms_codes": noise_rms,
        "cycle_jitter_bound": cycle_jitter,
        "random_seed": seed,
        "cycle_counter_start": counter_start,
        "scale": "relative signed-i16 CIC output normalized to CF32",
        "limitations": [
            "synthetic IQ_EST values are not a model of the ESP8266 RF analog chain",
            "amplitude and noise codes are arbitrary, not calibrated RF values",
            "the model checks the local DSP loop only; it cannot qualify physical reception",
        ],
    }
    return iq, output_rate, details
