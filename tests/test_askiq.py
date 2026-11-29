import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.askiq import lag_correlation, symbol_level_separation  # noqa: E402


class AskIqAnalysisTests(unittest.TestCase):
    def test_symbol_level_measurement_uses_nonintegral_sample_timing(self):
        rate = 1103.7
        duration = 0.0304
        start = 0.137
        bits = np.asarray(([1, 0] * 20), dtype=np.uint8)
        count = int(np.ceil((start + bits.size * duration + 0.1) * rate))
        x = np.full(count, 0.2, dtype=np.float64)
        for index, bit in enumerate(bits):
            left = int(np.floor((start + index * duration) * rate))
            right = int(np.floor((start + (index + 1) * duration) * rate))
            x[left:right] = 1.0 if bit else 0.25
        result = symbol_level_separation(x, rate, start, duration, bits)
        self.assertEqual(result["mark_symbol_count"], 20)
        self.assertEqual(result["space_symbol_count"], 20)
        self.assertAlmostEqual(result["mark_median"], 1.0)
        self.assertAlmostEqual(result["space_median"], 0.25)
        self.assertEqual(result["classification_accuracy_in_sample"], 1.0)

    def test_symbol_levels_reject_truncated_frame_and_invalid_bits(self):
        with self.assertRaises(ValueError):
            symbol_level_separation(np.ones(120), 1000.0, 0.1, 0.03, [1, 0, 1])
        with self.assertRaises(ValueError):
            symbol_level_separation(np.ones(512), 1000.0, 0.1, 0.03, [0, 2])

    def test_lag_correlation_reports_exact_alignment(self):
        rng = np.random.default_rng(8266)
        x = rng.normal(size=128)
        y = np.zeros_like(x)
        y[3:] = x[:-3]
        result = lag_correlation(x, y, 8)
        self.assertEqual(result["best_lag_samples"], 3)
        self.assertAlmostEqual(result["best_pearson"], 1.0)

    def test_lag_correlation_rejects_invalid_bounds(self):
        with self.assertRaises(ValueError):
            lag_correlation([1, 2, 3], [1, 2], 0)
        with self.assertRaises(ValueError):
            lag_correlation([1, 2, 3], [1, 2, 3], 1)


if __name__ == "__main__":
    unittest.main()
