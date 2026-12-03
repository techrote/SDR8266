import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.pilot import (PILOT_ORTHOGONAL_PATTERN_BITS, PILOT_PATTERNS,
                           PILOT_PATTERN, analyze_fixed_complex_envelope_pilot,
                           analyze_fixed_envelope_pilot)


def make_pilot(sample_rate_hz=1000.0, start_s=0.011, period_samples=201.0,
               amplitude=18.0, noise_rms=1.0, seed=8266, corrupt_index=None,
               pattern_bits="10101010"):
    rng = np.random.default_rng(seed)
    count = 2200
    values = 100.0 + rng.normal(0.0, noise_rms, count)
    pattern = PILOT_PATTERNS[pattern_bits]
    for sample in range(count):
        elapsed = sample - start_s * sample_rate_hz
        symbol = int(elapsed // period_samples)
        if 0 <= symbol < pattern.size:
            mark = int(pattern[symbol])
            if symbol == corrupt_index:
                mark = 1 - mark
            values[sample] += amplitude * mark
    return values


def make_complex_pilot(sample_rate_hz=1000.0, start_s=0.011, period_samples=201.0,
                       amplitude=18.0, noise_rms=0.5, seed=8266,
                       pattern_bits="10101010", phase_deg=137.0):
    rng = np.random.default_rng(seed)
    count = 2200
    offset = 0.2 - 0.1j
    values = offset + (
        rng.normal(0.0, noise_rms, count)
        + 1j * rng.normal(0.0, noise_rms, count)
    )
    pattern = PILOT_PATTERNS[pattern_bits]
    gain = amplitude * np.exp(1j * np.radians(phase_deg))
    for sample in range(count):
        elapsed = sample - start_s * sample_rate_hz
        symbol = int(elapsed // period_samples)
        if 0 <= symbol < pattern.size:
            values[sample] += gain * pattern[symbol]
    return values.astype(np.complex64)


class PilotAnalysisTests(unittest.TestCase):
    def test_fixed_gate_pilot_is_recovered_with_small_clock_and_start_offset(self):
        result = analyze_fixed_envelope_pilot(make_pilot(), 1000.0)
        self.assertTrue(result["pattern_correlated"], result)
        self.assertGreaterEqual(result["absolute_correlation"], 0.95)
        self.assertEqual(result["polarity"], "mark-high")
        self.assertLessEqual(result["start_offset_s"], 0.020)
        self.assertAlmostEqual(result["observed_symbol_duration_s"], 0.201, delta=0.003)

    def test_fixed_gate_pilot_rejects_noise_only_baseline(self):
        rng = np.random.default_rng(113)
        values = 100.0 + rng.normal(0.0, 2.0, 2200)
        result = analyze_fixed_envelope_pilot(values, 1000.0)
        self.assertFalse(result["pattern_correlated"], result)
        self.assertLess(result["absolute_correlation"], 0.80)

    def test_single_corrupted_pilot_state_falls_below_pattern_gate(self):
        result = analyze_fixed_envelope_pilot(
            make_pilot(corrupt_index=3, seed=73), 1000.0,
        )
        self.assertFalse(result["pattern_correlated"], result)
        self.assertLess(result["absolute_correlation"], 0.80)

    def test_orthogonal_balanced_pattern_is_recovered_and_distinguished(self):
        values = make_pilot(pattern_bits=PILOT_ORTHOGONAL_PATTERN_BITS)
        selected = analyze_fixed_envelope_pilot(
            values, 1000.0, PILOT_ORTHOGONAL_PATTERN_BITS,
        )
        cross_pattern = analyze_fixed_envelope_pilot(values, 1000.0, "10101010")
        self.assertTrue(selected["pattern_correlated"], selected)
        self.assertGreaterEqual(selected["absolute_correlation"], 0.95)
        self.assertEqual(selected["pilot_pattern_bits"], PILOT_ORTHOGONAL_PATTERN_BITS)
        self.assertLess(cross_pattern["absolute_correlation"], 0.20, cross_pattern)

    def test_pattern_selector_rejects_unreviewed_sequences(self):
        with self.assertRaisesRegex(ValueError, "pattern_bits must be one of"):
            analyze_fixed_envelope_pilot(np.ones(2200), 1000.0, "11110000")

    def test_too_short_and_nonfinite_inputs_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "too short"):
            analyze_fixed_envelope_pilot(np.ones(500), 1000.0)
        bad = np.ones(1800)
        bad[10] = np.nan
        with self.assertRaisesRegex(ValueError, "finite"):
            analyze_fixed_envelope_pilot(bad, 1000.0)

    def test_complex_vector_fit_is_phase_invariant_and_scores_alternate_at_same_timing(self):
        iq = make_complex_pilot()
        result = analyze_fixed_complex_envelope_pilot(iq, 1000.0)
        self.assertGreater(result["absolute_correlation"], 0.99, result)
        self.assertAlmostEqual(result["fitted_phase_deg"], 137.0, delta=2.0)
        self.assertEqual(result["same_timing_alternative_pattern_bits"], "11001100")
        self.assertLess(result["same_timing_alternative_absolute_correlation"], 0.02)
        self.assertGreater(result["same_timing_pattern_margin"], 0.97)
        self.assertEqual(result["qualification"], "EXPLORATORY_NOT_QUALIFIED")

    def test_complex_vector_fit_recovers_the_other_reviewed_pattern(self):
        result = analyze_fixed_complex_envelope_pilot(
            make_complex_pilot(pattern_bits=PILOT_ORTHOGONAL_PATTERN_BITS),
            1000.0,
            PILOT_ORTHOGONAL_PATTERN_BITS,
        )
        self.assertGreater(result["absolute_correlation"], 0.99, result)
        self.assertEqual(result["pilot_pattern_bits"], PILOT_ORTHOGONAL_PATTERN_BITS)
        self.assertEqual(result["alternative_pattern_bits"], "10101010")

    def test_complex_vector_fit_keeps_noise_and_constant_iq_as_unqualified_low_scores(self):
        rng = np.random.default_rng(73)
        noise = rng.normal(size=2200) + 1j * rng.normal(size=2200)
        noise_result = analyze_fixed_complex_envelope_pilot(noise, 1000.0)
        constant_result = analyze_fixed_complex_envelope_pilot(
            np.full(2200, 0.4 + 0.2j, dtype=np.complex64), 1000.0,
        )
        self.assertLess(noise_result["absolute_correlation"], 0.90, noise_result)
        self.assertEqual(constant_result["absolute_correlation"], 0.0)

    def test_complex_vector_fit_rejects_nonfinite_and_short_inputs(self):
        with self.assertRaisesRegex(ValueError, "too short"):
            analyze_fixed_complex_envelope_pilot(np.ones(500, dtype=np.complex64), 1000.0)
        bad = np.ones(1800, dtype=np.complex64)
        bad[10] = complex(float("nan"), 0.0)
        with self.assertRaisesRegex(ValueError, "finite"):
            analyze_fixed_complex_envelope_pilot(bad, 1000.0)

    def test_complex_vector_fit_accepts_a_source_bounded_period_search(self):
        result = analyze_fixed_complex_envelope_pilot(
            make_complex_pilot(period_samples=200.0),
            1000.0,
            period_tolerance=0.0,
            start_search_s=0.020,
        )
        self.assertGreater(result["absolute_correlation"], 0.99)
        self.assertEqual(result["period_tolerance_fraction"], 0.0)
        self.assertEqual(result["period_samples"], 200.0)

    def test_complex_vector_fit_rejects_invalid_search_bounds(self):
        values = make_complex_pilot()
        with self.assertRaisesRegex(ValueError, "start_search_s"):
            analyze_fixed_complex_envelope_pilot(values, 1000.0, start_search_s=-0.001)
        with self.assertRaisesRegex(ValueError, "period_tolerance"):
            analyze_fixed_complex_envelope_pilot(values, 1000.0, period_tolerance=0.11)


if __name__ == "__main__":
    unittest.main()
