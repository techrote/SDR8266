import unittest
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "specimens" / "s3-spool"))
import analyze_250k2s_pair as PAIR  # noqa: E402


class S3Spool250k2sPairTests(unittest.TestCase):
    def test_reports_independent_pass_without_claiming_synchronization(self):
        def row(board, samples, duration):
            return {
                "board_id": board,
                "candidate_image_sha256": "A" * 64,
                "capture": {
                    "complex_samples": samples,
                    "duration_us": duration,
                    "frames": 978,
                    "dropped_samples": 0,
                    "overflow_count": 0,
                    "guard_flags": 7,
                    "iqs_bytes": 1_027_930,
                },
                "digital_sample_statistics": {
                    "complex_ac_rms_lsb": 3.0,
                    "rail_pair_count": 0,
                    "strongest_non_dc_bin": {"frequency_hz": 122.07, "power_dbfs_per_bin": -47.0},
                },
                "restoration": {"app_sha256": PAIR.BASELINE_SHA},
            }

        result = PAIR.compare_records(row("S3-A", 500_271, 2_001_092), row("S3-B", 500_273, 2_001_097))
        self.assertEqual(result["disposition"], "PASS_BOTH_INDEPENDENT_FINITE_CAPTURES")
        self.assertEqual(result["measurements"]["sample_count_delta_b_minus_a"], 2)
        self.assertEqual(result["measurements"]["duration_us_delta_b_minus_a"], 5)
        self.assertIn("not simultaneous", result["comparison_scope"])
        self.assertIn("calibrated", " ".join(result["limitations"]))

    def test_rejects_different_candidate_images(self):
        a = {"board_id": "S3-A", "candidate_image_sha256": "A", "capture": {}, "digital_sample_statistics": {}}
        b = {"board_id": "S3-B", "candidate_image_sha256": "B", "capture": {}, "digital_sample_statistics": {}}
        with self.assertRaises(PAIR.PairAnalysisError):
            PAIR.compare_records(a, b)


if __name__ == "__main__":
    unittest.main()
