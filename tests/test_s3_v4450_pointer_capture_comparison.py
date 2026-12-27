import json
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "specimens" / "s3-psram-probe"
sys.path.insert(0, str(SPECIMEN))

import summarize_v4450_rx_done_pointer_capture as comparison  # noqa: E402


class V4450PointerCaptureComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = json.loads(comparison.PLAN.read_text(encoding="utf-8-sig"))
        cls.report = comparison.analyze(cls.plan)

    def test_all_eight_cells_restore_and_have_matched_timeout_outcomes(self):
        self.assertEqual(self.report["capture_cell_count"], 8)
        self.assertTrue(all(cell["restore_verified"] for cell in self.report["cells"]))
        self.assertTrue(all(cell["strict_idle_reset_api_result"] == 259 for cell in self.report["cells"]))
        self.assertTrue(all(cell["strict_idle_reset_api_issued"] is False for cell in self.report["cells"]))
        self.assertTrue(self.report["ab_effect"]["all_cells_have_same_callback_counts"])
        self.assertTrue(self.report["ab_effect"]["all_cells_have_same_timeout_outcome"])
        self.assertTrue(self.report["ab_effect"]["active_rx_descriptor_addresses_identical_across_cells"])
        self.assertEqual(
            self.report["ab_effect"]["per_cell_completion"]["device"],
            "DMA_COMPLETION_TIMEOUT_IN_PREFIX",
        )

    def test_enabled_attempt_1_samples_are_repeatable_and_report_literal_relations(self):
        attempt1 = self.report["raw_register_relations"]["attempt1"]
        self.assertTrue(attempt1["records_identical_across_boards_and_repeats"])
        self.assertEqual(len(attempt1["records"]), 2)
        self.assertEqual(attempt1["records"][0]["event_rx_eof_desc_addr"], "0x0")
        self.assertEqual(attempt1["records"][1]["event_rx_eof_desc_addr"], "0x3FCECA80")
        self.assertTrue(attempt1["records"][1]["event_eof_equals_suc_eof"])
        self.assertTrue(attempt1["records"][1]["event_eof_equals_bf0"])

    def test_attempt_1752_matches_active_address_observations_without_ownership_claims(self):
        result = self.report["raw_register_relations"]["attempt1752"]
        record = result["record"]
        self.assertTrue(result["records_identical_across_boards_and_repeats"])
        self.assertTrue(record["in_state_low18_equals_bf0_low18"])
        self.assertTrue(record["bf0_equals_active_descriptor_entry_2"])
        self.assertTrue(record["bf1_equals_active_descriptor_entry_1"])
        self.assertTrue(record["success_eof_register_matches_last_success_log"])
        self.assertFalse(record["success_eof_register_in_current_active_list"])
        self.assertTrue(record["event_eof_address_is_zero"])
        self.assertIn("does not prove descriptor ownership", self.report["meaning_limit"])


if __name__ == "__main__":
    unittest.main()
