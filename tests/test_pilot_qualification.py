import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.pilot_qualification import run_vector_null_screen


class PilotVectorQualificationTests(unittest.TestCase):
    def test_screen_is_seeded_and_reports_synthetic_only_scope(self):
        first = run_vector_null_screen(trials=2, seed=8266, sample_count=1024)
        second = run_vector_null_screen(trials=2, seed=8266, sample_count=1024)

        self.assertEqual(first, second)
        self.assertEqual(first["physical_claim"], "NONE_SYNTHETIC_QUALIFICATION_ONLY")
        self.assertEqual(first["trials_per_case"], 2)
        self.assertEqual(
            set(first["negative_controls"]),
            {
                "complex_white_noise",
                "slow_complex_drift",
                "tone_plus_noise",
                "unrelated_eight_state_ask",
            },
        )
        for result in first["negative_controls"].values():
            self.assertGreaterEqual(result["false_any_pattern_count"], 0)
            self.assertLessEqual(result["false_any_pattern_count"], result["trial_count"])


if __name__ == "__main__":
    unittest.main()
