import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rxmoment_analysis import _pearson, analyze_rx_iq_moments


class RxMomentAnalysisTests(unittest.TestCase):
    def test_pearson_reports_only_defined_finite_correlations(self) -> None:
        x = np.arange(10, dtype=np.float64)
        self.assertAlmostEqual(_pearson(x, 3 * x + 2), 1.0)
        self.assertIsNone(_pearson(x, np.ones_like(x)))
        self.assertIsNone(_pearson(x[:2], x[:3]))
        self.assertIsNone(_pearson(np.asarray([1.0]), np.asarray([1.0])))

    def test_physical_active_off_pair_stays_uninterpreted_and_hash_checked(self) -> None:
        link = ROOT / "evidence/physical/link/board-b-profile0-rxmom-rx0111-20261129T1136Z.ask-link.json"
        analysis = analyze_rx_iq_moments(link)
        self.assertEqual(analysis["result"], "PASS")
        self.assertFalse(analysis["hardware_accessed"])
        self.assertFalse(analysis["field_semantics_verified"])
        self.assertEqual(len(analysis["pairs"]), 2)

        for pair in analysis["pairs"]:
            self.assertEqual(pair["baseline"]["capture_integrity"], "PASS")
            self.assertEqual(pair["baseline"]["frame_decode"], "FAIL")
            self.assertEqual(pair["active"]["capture_integrity"], "PASS")
            self.assertEqual(pair["active"]["frame_decode"], "PASS")
            for role in ("baseline", "active"):
                capture = pair[role]
                self.assertEqual(capture["sample_count"], 2048)
                self.assertEqual(capture["moment_sample_count"], 256)
                self.assertEqual(capture["moment_iq_sample_stride"], 8)
                for stats in capture["raw_word_summaries"].values():
                    self.assertEqual(stats["minimum_raw_u32"], 0)
                    self.assertEqual(stats["maximum_raw_u32"], 0)
                    self.assertEqual(stats["unique_values"], 1)
                for correlations in capture["aligned_correlations"].values():
                    self.assertIsNone(correlations["pearson_r_with_aligned_E4_raw"])
                    self.assertIsNone(
                        correlations["pearson_r_with_aligned_CF32_magnitude_squared"])


if __name__ == "__main__":
    unittest.main()
