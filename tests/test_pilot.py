import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.pilot import (PILOT_ORTHOGONAL_PATTERN_BITS, PILOT_PATTERNS,
                           PILOT_PATTERN, analyze_fixed_envelope_pilot)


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


if __name__ == "__main__":
    unittest.main()
