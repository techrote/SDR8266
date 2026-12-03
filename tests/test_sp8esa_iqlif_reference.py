from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from research.sp8esa_iqlif_reference import (  # noqa: E402
    DEFAULT_CPU_HZ,
    run_sp8esa_iqlif,
    second_order_cic,
    make_synthetic_tone_registers,
)


def _direct_cic_fir(values: np.ndarray, decimation: int) -> tuple[np.ndarray, np.ndarray]:
    """Independent wide-integer FIR oracle for the two-integrator CIC."""
    box = np.ones(decimation, dtype=np.int64)
    impulse = np.convolve(box, box)
    convolution = np.convolve(values.astype(np.int64), impulse)
    positions = np.arange(decimation - 1, len(values), decimation, dtype=np.int64)
    return convolution[positions], positions


def _dominant_complex_frequency(i: np.ndarray, q: np.ndarray, rate_hz: float) -> float:
    signal = i.astype(np.float64) + 1j * q.astype(np.float64)
    signal = signal[len(signal) // 8 :]
    signal = signal - np.mean(signal)
    spectrum = np.fft.fft(signal * np.hanning(len(signal)))
    frequencies = np.fft.fftfreq(len(signal), d=1.0 / rate_hz)
    return float(frequencies[int(np.argmax(np.abs(spectrum)))])


class Sp8esaIqlifReferenceTests(unittest.TestCase):
    def test_second_order_cic_matches_independent_fir_oracle(self) -> None:
        rng = np.random.default_rng(8266)
        values = rng.integers(-300, 301, size=257, dtype=np.int64)
        for decimation in (4, 15, 16, 63):
            with self.subTest(decimation=decimation):
                expected, positions = _direct_cic_fir(values, decimation)
                actual, actual_positions = second_order_cic(values, decimation)
                np.testing.assert_array_equal(actual, expected)
                np.testing.assert_array_equal(actual_positions, positions)

    def test_cic_wrap_matches_wide_fir_modulo_u32(self) -> None:
        values = np.asarray(
            [0x7FFFFFFF, 0x70000000, -0x70000000, 0x7FFFFFF0, -0x7FFFFFF0] * 5,
            dtype=np.int64,
        )
        decimation = 4
        wide, positions = _direct_cic_fir(values, decimation)
        signed_modulo = ((wide + (1 << 31)) & 0xFFFFFFFF) - (1 << 31)
        actual, actual_positions = second_order_cic(values, decimation)
        np.testing.assert_array_equal(actual, signed_modulo)
        np.testing.assert_array_equal(actual_positions, positions)

    def test_positive_and_negative_residual_tones_survive_cycle_wrap(self) -> None:
        for residual_hz in (-4_000.0, 4_000.0):
            with self.subTest(residual_hz=residual_hz):
                sums_i, sums_q, cycles, _metadata = make_synthetic_tone_registers(
                    residual_hz=residual_hz,
                    duration_s=0.12,
                    counter_start=0xFFFF_FF00,
                )
                result = run_sp8esa_iqlif(sums_i, sums_q, cycles)
                measured_hz = _dominant_complex_frequency(
                    result.i, result.q, result.sample_rate_hz
                )
                self.assertGreater(len(result.i), 4_000)
                self.assertAlmostEqual(measured_hz, residual_hz, delta=50.0)
                self.assertEqual(result.normalization_shift, 13)
                self.assertNotEqual(int(cycles[-1]), int(cycles[0]))

    def test_reported_output_rate_uses_cycle_counter_cadence(self) -> None:
        sums_i, sums_q, cycles, _metadata = make_synthetic_tone_registers(
            duration_s=0.02,
            counter_start=0xFFFF_FF00,
        )
        result = run_sp8esa_iqlif(sums_i, sums_q, cycles)
        words = cycles.astype(np.uint64)
        intervals = ((words[1:] - words[:-1]) & 0xFFFFFFFF).astype(np.uint64)
        expected = DEFAULT_CPU_HZ / float(np.median(intervals)) / 15
        self.assertEqual(result.sample_rate_hz, expected)

    def test_dc_tracker_removes_steady_synthetic_estimator_offset(self) -> None:
        sums_i, sums_q, cycles, _metadata = make_synthetic_tone_registers(
            residual_hz=0.0,
            duration_s=0.2,
            amplitude_units=0.0,
            dc_i_units=160.0,
            dc_q_units=-96.0,
        )
        result = run_sp8esa_iqlif(sums_i, sums_q, cycles)
        steady = result.i[len(result.i) // 10 :].astype(np.float64) + 1j * result.q[
            len(result.q) // 10 :
        ].astype(np.float64)
        self.assertLess(float(np.sqrt(np.mean(np.abs(steady) ** 2))), 3.0)


if __name__ == "__main__":
    unittest.main()
