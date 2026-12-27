import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "specimens" / "s3-psram-probe"
sys.path.insert(0, str(SPECIMEN))
import summarize_v438_tx_pre_unlock_observer_ab_1752 as summary  # noqa: E402


class V438ObserverAbSummaryTests(unittest.TestCase):
    def test_physical_receipts_validate_as_24_counterbalanced_radio_off_cells(self):
        result = summary.build_summary()
        self.assertEqual(len(result["cells"]), 24)
        self.assertEqual(
            result["physical_disposition"].split(";")[0],
            "MIXED: 16 PASS_PREFIX",
        )
        self.assertIn("8 INCONCLUSIVE", result["physical_disposition"])
        self.assertEqual(
            result["observer_pair_comparison"]["matched_pairs"], 12,
        )
        self.assertEqual(
            result["observer_pair_comparison"]["same_outcome_pairs"], 12,
        )
        for stage in ("2", "4", "5", "6", "7"):
            with self.subTest(stage=stage):
                self.assertEqual(
                    result["observer_pair_comparison"][
                        "exact_fifo_status_and_stage_match_counts"
                    ][stage],
                    {"matches": 12, "pairs": 12},
                )

    def test_optional_stage_three_is_observed_only_in_enabled_arm(self):
        result = summary.build_summary()
        self.assertEqual(
            result["observer_pair_comparison"]["enabled_stage_3_fifo_signature_counts"],
            {"(24, True, False)": 12},
        )
        for cell in result["cells"]:
            sample = cell["fifo_samples"]["3"]
            if cell["observer"] == "enabled":
                self.assertTrue(sample["valid"])
                self.assertEqual(sample["rx_l1_fifo"]["byte_count"], 24)
                self.assertTrue(sample["rx_l1_fifo"]["full"])
            else:
                self.assertFalse(sample["valid"])

    def test_head_timeout_is_retained_as_inconclusive_in_both_arms(self):
        result = summary.build_summary()
        for board in ("S3-A", "S3-B"):
            for repeat in (1, 2):
                for observer in ("enabled", "disabled"):
                    name = f"head-r{repeat}-{'on' if observer == 'enabled' else 'off'}"
                    cell = next(
                        c for c in result["cells"]
                        if c["board_id"] == board and c["cell"] == name
                    )
                    self.assertEqual(cell["disposition"], "INCONCLUSIVE")
                    self.assertEqual(cell["timeout"]["operation_index"], 652)
                    self.assertTrue(cell["restore_radio_off_verified"])

    def test_full_stage_seven_history_snapshots_only_diverge_at_rx_fifo_status(self):
        result = summary.build_summary()
        comparison = result["stage7_history_register_comparison"]
        self.assertEqual(comparison["comparisons"], 16)
        self.assertEqual(
            comparison["comparisons_by_history"],
            {"head_to_early": 8, "head_to_late": 8},
        )
        self.assertTrue(comparison["non_fifo_register_fields_identical"])
        self.assertEqual(comparison["only_differing_raw_register_field"], "rx_fifo_status")
        self.assertEqual(comparison["raw_register_difference_count"], {"rx_fifo_status": 16})

    def test_disabled_stage_three_validator_rejects_an_unexpected_read(self):
        with self.assertRaisesRegex(ValueError, "disabled observer"):
            summary.validate_disabled_stage3(
                {"valid": True, "sample_stage": 3, "current_start_attempt": 1752,
                 "rx_fifo_status": 3728897},
                "synthetic/off-arm",
            )


if __name__ == "__main__":
    unittest.main()
