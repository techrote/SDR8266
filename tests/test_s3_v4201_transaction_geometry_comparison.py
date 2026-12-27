"""Regression checks for the retained v4.20.1 geometry comparison receipts."""

import importlib.util
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "specimens/s3-psram-probe/compare_v4201_transaction_geometry.py"
SPEC = importlib.util.spec_from_file_location("v4201_transaction_geometry", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
COMPARISON = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(COMPARISON)


class TransactionGeometryComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = COMPARISON.collect()

    def test_pair_is_bound_to_one_radio_off_image_and_build(self):
        report = self.report
        self.assertTrue(report["same_image_used_for_both_cells"])
        self.assertEqual(
            report["builds"]["pass_control"]["sha256"],
            report["builds"]["timeout_anchor"]["sha256"],
        )
        for build in report["builds"].values():
            self.assertEqual(build["radio_initialization"], "absent")
            self.assertEqual(build["safety"]["radio_state"], "off_before_during_and_after")

    def test_same_split_passes_and_times_out_without_integrity_promotion(self):
        report = self.report
        self.assertEqual(
            report["comparison"]["same_rx_head_body_tail_lengths"], [4, 1024, 24]
        )
        self.assertTrue(report["comparison"]["same_phase_at_target_operation"])
        self.assertEqual(report["cells"]["phase28_pass_control"]["result"], "PASS")
        timeout = report["cells"]["timeout_anchor"]
        self.assertEqual(timeout["result"], "INCONCLUSIVE")
        self.assertEqual(timeout["operation_index"], 652)
        self.assertEqual(report["comparison"]["prior_v421_timeout_geometry_exactly_matches"], True)

    def test_preceding_operation_phase_split_is_explicitly_model_scoped(self):
        timeout = self.report["cells"]["timeout_anchor"]["operations_651_652"]
        passed = self.report["cells"]["phase28_pass_control"]["operations_651_652"]
        self.assertEqual(timeout[0]["destination_phase_mod32"], 0)
        self.assertEqual(timeout[0]["modeled_rx_head_body_tail_bytes"], [0, 1024, 28])
        self.assertEqual(passed[0]["destination_phase_mod32"], 31)
        self.assertEqual(passed[0]["modeled_rx_head_body_tail_bytes"], [1, 1024, 27])
        self.assertIn("source-derived projection", timeout[0]["status"])
        self.assertIn("physically measured", timeout[1]["status"])

    def test_rejected_setup_attempts_are_not_measurements_and_were_restored(self):
        rejected = self.report["rejected_attempts"]
        self.assertEqual(len(rejected), 3)
        for item in rejected:
            with self.subTest(attempt=item["attempt"]):
                self.assertFalse(item["accepted_as_measurement"])
                self.assertEqual(item["baseline_restore_result"], "PASS")
                self.assertEqual(item["radio_after_restore"], "off")


if __name__ == "__main__":
    unittest.main()
