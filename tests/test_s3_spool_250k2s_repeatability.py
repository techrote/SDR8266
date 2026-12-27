import unittest
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "specimens" / "s3-spool"))
import analyze_250k2s_repeatability as REPEAT  # noqa: E402


class S3Spool250k2sRepeatabilityTests(unittest.TestCase):
    def row(self, board, port, cpu_pairs, cpu_duration, gdma_pairs, gdma_duration, image="A" * 64):
        return {
            "board_id": board,
            "port": port,
            "candidate_image_sha256": image,
            "attempt_path": f"evidence/{board}/run{gdma_pairs}",
            "physical_receipt_sha256": f"{gdma_pairs:064X}",
            "capture_receipt_sha256": f"{cpu_pairs:064X}",
            "sample_analysis_sha256": f"{gdma_duration:064X}",
            "restoration": {
                "restore_receipt_result": "PASS",
                "final_radio_off_preflight": "PASS_PREFLIGHT",
            },
            "cpu_reference": {
                "capture": {
                    "complex_samples": cpu_pairs,
                    "duration_us": cpu_duration,
                    "frames": 978,
                    "dropped_samples": 0,
                    "overflow_count": 0,
                    "guard_flags": 7,
                },
            },
            "capture": {
                "spool_path": "gdma",
                "configured_complex_sample_rate_hz": 250000,
                "component_bits": 8,
                "complex_samples": gdma_pairs,
                "duration_us": gdma_duration,
                "frames": 977,
                "iqs_bytes": 1_027_520,
                "dropped_samples": 0,
                "overflow_count": 0,
                "guard_flags": 7,
                "export_host_elapsed_s": 4.0,
                "gdma_path_metrics": {
                    "batches": 122,
                    "live_batches": 122,
                    "dma_failures": 0,
                    "queue_hwm": 1,
                    "dma_max_cycles": 135000,
                    "cpu_tail_bytes": 768,
                },
            },
        }

    def test_reports_observed_counter_deltas_without_claiming_reliability(self):
        result = REPEAT.compare_records(
            self.row("S3-A", "COM16", 500266, 2001070, 500082, 2000333),
            self.row("S3-A", "COM16", 500266, 2001069, 500084, 2000342),
            self.row("S3-B", "COM27", 500270, 2001085, 500086, 2000348),
            self.row("S3-B", "COM27", 500267, 2001073, 500083, 2000338),
        )
        self.assertEqual(result["disposition"], "PASS_TWO_LOSS_FREE_RUNS_PER_BOARD")
        self.assertEqual(result["boards"][0]["gdma_capture"]["delta_complex_samples"], 2)
        self.assertEqual(result["boards"][0]["gdma_capture"]["delta_duration_us"], 9)
        self.assertEqual(result["boards"][1]["cpu_reference"]["delta_complex_samples"], -3)
        self.assertTrue(result["checks"]["all_four_physical_receipts_passed_and_restored"])
        self.assertIn("not a statistical", " ".join(result["limitations"]))

    def test_rejects_repeats_with_different_image(self):
        a1 = self.row("S3-A", "COM16", 1, 2, 3, 4)
        a2 = self.row("S3-A", "COM16", 1, 2, 3, 4, image="B" * 64)
        b1 = self.row("S3-B", "COM27", 1, 2, 3, 4)
        b2 = self.row("S3-B", "COM27", 1, 2, 3, 4)
        with self.assertRaises(REPEAT.RepeatabilityError):
            REPEAT.compare_records(a1, a2, b1, b2)


if __name__ == "__main__":
    unittest.main()
