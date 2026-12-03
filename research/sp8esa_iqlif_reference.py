"""Independent host model of the pinned SP8ESA ESP8266 IQLIF receive loop.

This models estimator-register words already produced by a synthetic input;
it does not model the ESP8266 analog front end. The arithmetic follows the
public a5bc0f3 reference design but is reimplemented here: signed estimator
conversion, Q8 DC tracker, cycle-counter phase NCO, two-stage modulo-u32 CIC,
the upstream shift normalization, and int16 saturation.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np


U32_MASK = (1 << 32) - 1
I32_MIN = -(1 << 31)
I32_MAX = (1 << 31) - 1
I16_MIN = -(1 << 15)
I16_MAX = (1 << 15) - 1
DEFAULT_CPU_HZ = 160_000_000
DEFAULT_IQ_ESTIMATOR_WINDOW = 32
MIN_DECIMATION = 4
MAX_DECIMATION = 64
SAMPLES_PER_REFERENCE_FRAME = 16


def _round_away_from_zero(value: float) -> int:
    return math.floor(value + 0.5) if value >= 0 else math.ceil(value - 0.5)


def _signed32(value: int) -> int:
    value &= U32_MASK
    return value - (1 << 32) if value & (1 << 31) else value


def _sine_table() -> tuple[int, ...]:
    # The reference uses lroundf(16383 * sinf(i * 6.2831853f / 1024)).
    # Python's double-precision libm is used here; the fixed-point table is
    # independently generated and may differ from target libm by one count.
    return tuple(
        _round_away_from_zero(16383.0 * math.sin(i * 6.2831853 / 1024.0))
        for i in range(1024)
    )


SINE_TABLE = _sine_table()


def nco_phase_increment(cpu_hz: int, nco_hz: float) -> int:
    """Return the signed 32-bit phase step calculated by the reference code."""
    if isinstance(cpu_hz, bool) or not isinstance(cpu_hz, int) or cpu_hz <= 0:
        raise ValueError("CPU frequency must be a positive integer")
    if isinstance(nco_hz, bool) or not math.isfinite(nco_hz):
        raise ValueError("NCO frequency must be finite")
    if abs(nco_hz) >= cpu_hz / 2:
        raise ValueError("NCO frequency must be inside the CPU-cycle Nyquist interval")
    step = _round_away_from_zero(nco_hz * (1 << 32) / cpu_hz)
    if not I32_MIN <= step <= I32_MAX:
        raise ValueError("NCO phase increment does not fit signed int32")
    return step


def cic_normalization_shift(decimation: int) -> int:
    """Reproduce ``5 + ceil(2*log2(D))`` from the pinned loop."""
    if (isinstance(decimation, bool) or not isinstance(decimation, int)
            or not MIN_DECIMATION <= decimation <= MAX_DECIMATION):
        raise ValueError(f"decimation must be an integer in {MIN_DECIMATION}..{MAX_DECIMATION}")
    return 5 + math.ceil(2.0 * math.log2(decimation))


def second_order_cic(values: np.ndarray | list[int], decimation: int) -> tuple[np.ndarray, np.ndarray]:
    """Run the reference modulo-2^32 CIC and return raw signed outputs/indices.

    Output positions are the last high-rate input index in each decimation
    block (D-1, 2D-1, ...), matching the loop's first output after D samples.
    """
    cic_normalization_shift(decimation)
    source = np.asarray(values, dtype=np.int64).reshape(-1)
    if np.any(source < I32_MIN) or np.any(source > I32_MAX):
        raise ValueError("CIC inputs must fit signed int32")

    i1 = i2 = previous_i2 = previous_ci = 0
    count = 0
    outputs: list[int] = []
    output_indices: list[int] = []
    for index, raw in enumerate(source):
        i1 = (i1 + (int(raw) & U32_MASK)) & U32_MASK
        i2 = (i2 + i1) & U32_MASK
        count += 1
        if count == decimation:
            count = 0
            ci = (i2 - previous_i2) & U32_MASK
            difference = (ci - previous_ci) & U32_MASK
            previous_i2 = i2
            previous_ci = ci
            outputs.append(_signed32(difference))
            output_indices.append(index)
    return np.asarray(outputs, dtype=np.int64), np.asarray(output_indices, dtype=np.int64)


@dataclass(frozen=True)
class IqlifModelResult:
    i: np.ndarray
    q: np.ndarray
    sample_rate_hz: float
    phase_increment: int
    normalization_shift: int
    frame_anchor_cycles: np.ndarray


def run_sp8esa_iqlif(
    estimator_sum_i: np.ndarray | list[int],
    estimator_sum_q: np.ndarray | list[int],
    cycle_count: np.ndarray | list[int],
    *,
    cpu_hz: int = DEFAULT_CPU_HZ,
    nco_hz: float = 100_000.0,
    decimation: int = 15,
) -> IqlifModelResult:
    """Run the pinned estimator-to-I/Q data path on synthetic register words.

    ``estimator_sum_i/q`` are the signed 32-bit register bit patterns read by
    the ROM estimator. The reference shifts each by eight before processing,
    so fixture values should encode estimator units as ``units << 8``.
    ``cycle_count`` contains one CPU cycle timestamp per estimator window.
    """
    if isinstance(cpu_hz, bool) or not isinstance(cpu_hz, int) or cpu_hz <= 0:
        raise ValueError("CPU frequency must be a positive integer")
    if isinstance(nco_hz, bool) or not math.isfinite(nco_hz):
        raise ValueError("NCO frequency must be finite")
    shift = cic_normalization_shift(decimation)
    sums_i = np.asarray(estimator_sum_i, dtype=np.int64).reshape(-1)
    sums_q = np.asarray(estimator_sum_q, dtype=np.int64).reshape(-1)
    cycles = np.asarray(cycle_count, dtype=np.int64).reshape(-1)
    if not (sums_i.size == sums_q.size == cycles.size) or cycles.size < decimation + 1:
        raise ValueError("I/Q sums and cycle counts must match and include at least D+1 windows")
    if (np.any(sums_i < I32_MIN) or np.any(sums_i > U32_MASK)
            or np.any(sums_q < I32_MIN) or np.any(sums_q > U32_MASK)):
        raise ValueError("estimator sums must fit a signed or unsigned 32-bit register word")
    if np.any(cycles < 0) or np.any(cycles > U32_MASK):
        raise ValueError("cycle counts must be unsigned 32-bit values")

    cycle_words = cycles.astype(np.uint64)
    intervals = ((cycle_words[1:] - cycle_words[:-1]) & U32_MASK).astype(np.uint64)
    if np.any(intervals == 0) or np.any(intervals >= (1 << 31)):
        raise ValueError("cycle counts must advance by an unambiguous positive interval")
    observed_input_rate = cpu_hz / float(np.median(intervals))

    step = nco_phase_increment(cpu_hz, nco_hz)
    dc_i = dc_q = 0
    previous_i = previous_q = 0
    previous_cycle = 0
    have_previous = False
    mixed_i: list[int] = []
    mixed_q: list[int] = []

    for index in range(cycle_words.size):
        if have_previous:
            dc_i += ((previous_i << 8) - dc_i) >> 11
            dc_q += ((previous_q << 8) - dc_q) >> 11
            real_i = previous_i - (dc_i >> 8)
            real_q = previous_q - (dc_q >> 8)
            if not I16_MIN <= real_i <= I16_MAX or not I16_MIN <= real_q <= I16_MAX:
                raise ValueError("DC-corrected estimator values exceed signed-i16-safe mixer range")

            phase = (((previous_cycle * (step & U32_MASK)) & U32_MASK) >> 22)
            sine = SINE_TABLE[phase]
            cosine = SINE_TABLE[(phase + 256) & 1023]
            # Products and sums stay signed-32 safe under the accepted i16
            # bounds; the Xtensa arithmetic right shift is floor for negatives.
            out_i = (real_i * cosine + real_q * sine) >> 4
            out_q = (real_q * cosine - real_i * sine) >> 4
            mixed_i.append(out_i)
            mixed_q.append(out_q)

        previous_i = _signed32(int(sums_i[index])) >> 8
        previous_q = _signed32(int(sums_q[index])) >> 8
        if not I16_MIN <= previous_i <= I16_MAX or not I16_MIN <= previous_q <= I16_MAX:
            raise ValueError("estimator sum >> 8 must fit the source's signed-i16-safe range")
        previous_cycle = int(cycle_words[index])
        have_previous = True

    raw_i, output_positions = second_order_cic(mixed_i, decimation)
    raw_q, q_positions = second_order_cic(mixed_q, decimation)
    if not np.array_equal(output_positions, q_positions):
        raise AssertionError("I and Q CIC output timing diverged")

    output_i = np.right_shift(raw_i, shift)
    output_q = np.right_shift(raw_q, shift)
    output_i = np.clip(output_i, I16_MIN, I16_MAX).astype(np.int16)
    output_q = np.clip(output_q, I16_MIN, I16_MAX).astype(np.int16)

    # Upstream stamps each 16-sample serial group when it emits the first
    # sample. This model anchors that header to the corresponding outer-loop
    # acquisition-cycle value; it does not model UART FIFO timing overhead.
    outer_indices = output_positions + 1
    frame_cycles = cycle_words[outer_indices[::SAMPLES_PER_REFERENCE_FRAME]].astype(np.uint32)

    return IqlifModelResult(
        i=output_i,
        q=output_q,
        sample_rate_hz=observed_input_rate / decimation,
        phase_increment=step,
        normalization_shift=shift,
        frame_anchor_cycles=frame_cycles,
    )


def make_synthetic_tone_registers(
    *,
    cpu_hz: int = DEFAULT_CPU_HZ,
    input_rate_hz: float = 550_000.0,
    nco_hz: float = 100_000.0,
    residual_hz: float = 4_000.0,
    duration_s: float = 0.12,
    amplitude_units: float = 256.0,
    dc_i_units: float = 160.0,
    dc_q_units: float = -96.0,
    noise_rms_units: float = 0.0,
    counter_start: int = 0xFFFF_FF00,
    seed: int = 8266,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict[str, Any]]:
    """Make deterministic synthetic IQ_EST register words for an IF tone."""
    if isinstance(cpu_hz, bool) or not isinstance(cpu_hz, int) or cpu_hz <= 0:
        raise ValueError("CPU frequency must be a positive integer")
    if (not math.isfinite(input_rate_hz) or input_rate_hz <= 0
            or input_rate_hz >= cpu_hz / 2):
        raise ValueError("estimator cadence must be finite and between 0 and Nyquist")
    if not math.isfinite(nco_hz) or not math.isfinite(residual_hz):
        raise ValueError("tone and NCO frequencies must be finite")
    if abs(nco_hz + residual_hz) >= input_rate_hz / 2:
        raise ValueError("synthetic input tone must fit inside the estimator Nyquist interval")
    if not math.isfinite(duration_s) or not 0.01 <= duration_s <= 2.0:
        raise ValueError("duration must be finite and in 0.01..2 seconds")
    for label, value in (("amplitude", amplitude_units), ("DC I", dc_i_units),
                         ("DC Q", dc_q_units), ("noise RMS", noise_rms_units)):
        if not math.isfinite(value):
            raise ValueError(f"{label} must be finite")
    if amplitude_units < 0 or amplitude_units > 10_000:
        raise ValueError("tone amplitude must be in 0..10000 estimator units")
    if abs(dc_i_units) > 10_000 or abs(dc_q_units) > 10_000:
        raise ValueError("DC I/Q must be in -10000..10000 estimator units")
    if not 0 <= noise_rms_units <= 1000:
        raise ValueError("noise RMS must be in 0..1000 estimator units")
    if isinstance(counter_start, bool) or not isinstance(counter_start, int) or not 0 <= counter_start <= U32_MASK:
        raise ValueError("counter start must be an unsigned 32-bit value")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("seed must be a nonnegative integer")

    count = int(math.ceil(duration_s * input_rate_hz)) + 1
    elapsed = np.rint(np.arange(count, dtype=np.float64) * cpu_hz / input_rate_hz).astype(np.int64)
    cycles = ((elapsed.astype(np.uint64) + counter_start) & U32_MASK).astype(np.uint32)
    time_s = elapsed.astype(np.float64) / cpu_hz
    rng = np.random.default_rng(seed)
    theta = 2.0 * math.pi * (nco_hz + residual_hz) * time_s
    sample_i = dc_i_units + amplitude_units * np.cos(theta)
    sample_q = dc_q_units + amplitude_units * np.sin(theta)
    if noise_rms_units:
        sample_i = sample_i + rng.normal(0.0, noise_rms_units, count)
        sample_q = sample_q + rng.normal(0.0, noise_rms_units, count)
    sample_i = np.rint(sample_i).astype(np.int64)
    sample_q = np.rint(sample_q).astype(np.int64)
    if (np.any(sample_i < I16_MIN) or np.any(sample_i > I16_MAX)
            or np.any(sample_q < I16_MIN) or np.any(sample_q > I16_MAX)):
        raise ValueError("synthetic tone plus DC/noise exceeds the signed estimator model")
    sum_i = ((sample_i << 8) & U32_MASK).astype(np.uint32)
    sum_q = ((sample_q << 8) & U32_MASK).astype(np.uint32)
    details = {
        "claim_class": "DERIVED/SIMULATED",
        "hardware_accessed": False,
        "radio_emission": False,
        "cpu_hz": cpu_hz,
        "input_rate_hz_requested": input_rate_hz,
        "input_tone_hz": nco_hz + residual_hz,
        "nco_hz": nco_hz,
        "residual_hz_expected": residual_hz,
        "duration_s_requested": duration_s,
        "estimator_window_conversions": DEFAULT_IQ_ESTIMATOR_WINDOW,
        "estimator_sum_scale": "synthetic estimator units encoded as signed value << 8",
        "amplitude_units": amplitude_units,
        "dc_i_units": dc_i_units,
        "dc_q_units": dc_q_units,
        "noise_rms_units": noise_rms_units,
        "cycle_counter_start": counter_start,
        "seed": seed,
        "limitation": "No analog RF, IQ_EST quantization/noise, UART transport, or thermal behavior is modeled.",
    }
    return sum_i, sum_q, cycles, details
