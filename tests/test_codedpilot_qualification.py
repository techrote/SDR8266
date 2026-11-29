import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.codedpilot_qualification import run_e4_long_code_screen, run_long_code_screen
from sdr8266.pilot import (FIXED_VECTOR_PILOT_CODE_BITS, analyze_complex_code_sequence,
                           analyze_e4_code_sequence)
import numpy as np


class LongCodePilotTests(unittest.TestCase):
    def test_known_code_has_balanced_m_sequence_autocorrelation(self):
        bits = np.fromiter((int(bit) for bit in FIXED_VECTOR_PILOT_CODE_BITS), dtype=np.int64)
        bipolar = 2 * bits - 1
        self.assertEqual(len(bits), 31)
        self.assertEqual(int(bits.sum()), 16)
        self.assertEqual(
            {int(np.dot(bipolar, np.roll(bipolar, shift))) for shift in range(1, len(bits))},
            {-1},
        )

    def test_complex_code_fit_recovers_constant_phase_and_rejects_bad_inputs(self):
        sample_rate_hz = 583.0
        count = 4096
        rng = np.random.default_rng(8266)
        phase = np.deg2rad(-73.0)
        start_s = 0.008
        period_s = 0.1002
        code = np.fromiter((int(bit) for bit in FIXED_VECTOR_PILOT_CODE_BITS), dtype=np.float64)
        time_s = np.arange(count) / sample_rate_hz - start_s
        index = np.floor(time_s / period_s).astype(np.int64)
        inside = (index >= 0) & (index < code.size)
        iq = 0.2 * (rng.normal(size=count) + 1j * rng.normal(size=count))
        iq[inside] += np.exp(1j * phase) * (2.0 * code[index[inside]] - 1.0)
        result = analyze_complex_code_sequence(iq.astype(np.complex64), sample_rate_hz)
        self.assertGreater(result["absolute_correlation"], 0.98)
        self.assertAlmostEqual(result["fitted_phase_deg"], -73.0, delta=3.0)
        self.assertEqual(result["symbol_count"], 31)

        with self.assertRaisesRegex(ValueError, "both zero and one"):
            analyze_complex_code_sequence(np.ones(count, dtype=np.complex64), sample_rate_hz, "1" * 31)
        with self.assertRaisesRegex(ValueError, "binary string"):
            analyze_complex_code_sequence(np.ones(count, dtype=np.complex64), sample_rate_hz, "10x01")

    def test_screen_is_seeded_and_synthetic_only(self):
        first = run_long_code_screen(trials=2, seed=8266, sample_count=2048)
        second = run_long_code_screen(trials=2, seed=8266, sample_count=2048)
        self.assertEqual(first, second)
        self.assertEqual(first["physical_claim"], "NONE_SYNTHETIC_QUALIFICATION_ONLY")
        self.assertEqual(first["fixed_code"]["periodic_bipolar_autocorrelation_nonzero_lags"], [-1])
        self.assertEqual(first["trials_per_case"], 2)

    def test_screen_rejects_capture_that_cannot_fit_the_code(self):
        with self.assertRaisesRegex(ValueError, "at least"):
            run_long_code_screen(trials=1, sample_count=1800)

    def test_e4_detector_uses_mark_high_polarity_and_rejects_complement(self):
        sample_rate_hz = 310.0
        count = 31 * 31
        code = np.fromiter((int(bit) for bit in FIXED_VECTOR_PILOT_CODE_BITS), dtype=np.float64)
        positive = np.full(count, 25_000_000.0)
        negative = positive.copy()
        for index, bit in enumerate(code):
            start = index * 31
            value = 25_000_000.0 + (2.0 * bit - 1.0) * 500_000.0
            inverse = 25_000_000.0 - (2.0 * bit - 1.0) * 500_000.0
            positive[start:start + 31] = value
            negative[start:start + 31] = inverse
        found = analyze_e4_code_sequence(
            positive, sample_rate_hz, start_search_s=0.0,
            period_tolerance=0.0, window_fraction=0.60,
        )
        inverted = analyze_e4_code_sequence(
            negative, sample_rate_hz, start_search_s=0.0,
            period_tolerance=0.0, window_fraction=0.60,
        )
        self.assertGreater(found["signed_correlation"], 0.99)
        self.assertLess(inverted["signed_correlation"], -0.99)
        self.assertEqual(found["metric_source"], "e4_raw_register_known_binary_code_central_window")

    def test_e4_screen_is_seeded_and_synthetic_only(self):
        first = run_e4_long_code_screen(trials=2, seed=8266)
        second = run_e4_long_code_screen(trials=2, seed=8266)
        self.assertEqual(first, second)
        self.assertEqual(first["physical_claim"], "NONE_SYNTHETIC_QUALIFICATION_ONLY")
        self.assertEqual(first["candidate_gate"]["signed_correlation_minimum"], 0.80)
        self.assertEqual(first["candidate_gate"]["start_search_s"], [0.0, 0.5])
        self.assertEqual(first["trials_per_case"], 2)

    def test_e4_screen_reports_configured_period_tolerance(self):
        result = run_e4_long_code_screen(
            trials=10, seed=8266, period_tolerance=0.02,
        )
        self.assertEqual(result["candidate_gate"]["period_tolerance_fraction"], 0.02)
        self.assertEqual(result["trials_per_case"], 10)
        self.assertGreaterEqual(result["positive_control"]["pass_rate"], 0.9)


if __name__ == "__main__":
    unittest.main()
