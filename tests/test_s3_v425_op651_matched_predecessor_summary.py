import importlib.util
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SUMMARY_PATH = ROOT / "specimens" / "s3-psram-probe" / "summarize_v425_op651_matched_predecessor.py"
SUMMARY_SPEC = importlib.util.spec_from_file_location("s3_v425_matched_predecessor_summary", SUMMARY_PATH)
SUMMARY = importlib.util.module_from_spec(SUMMARY_SPEC)
assert SUMMARY_SPEC is not None and SUMMARY_SPEC.loader is not None
SUMMARY_SPEC.loader.exec_module(SUMMARY)


class Op651MatchedPredecessorSummaryTests(unittest.TestCase):
    def test_all_physical_cells_validate_with_both_adjacent_destinations_matched(self):
        summary = SUMMARY.build_summary()
        self.assertEqual(
            [(cell["stride"], cell["pre_boundary_rotation"], cell["result"])
             for cell in summary["cells"]],
            [(1084, 0, "INCONCLUSIVE"), (1084, 4, "INCONCLUSIVE"),
             (1085, 0, "PASS_PREFIX"), (1085, 4, "PASS_PREFIX")],
        )
        self.assertEqual({cell["operation_651_address"] for cell in summary["cells"]},
                         {"0x3c0de0c0"})
        self.assertEqual({cell["operation_652_address"] for cell in summary["cells"]},
                         {"0x3c0de4fc"})
        self.assertTrue(all(cell["restore_radio_off_verified"] for cell in summary["cells"]))

    def test_prefix_pass_timeout_and_host_rejection_keep_distinct_scopes(self):
        summary = SUMMARY.build_summary()
        passes = [cell for cell in summary["cells"] if cell["result"] == "PASS_PREFIX"]
        timeouts = [cell for cell in summary["cells"] if cell["result"] == "INCONCLUSIVE"]
        self.assertTrue(all(cell["mapped_prefix_operations"] == 653 and
                            cell["mapped_prefix_through_index"] == 652 for cell in passes))
        self.assertTrue(all(cell["mapped_prefix_operations"] is None for cell in timeouts))
        rejected = summary["host_rejected_pre_dma_attempt"]
        self.assertEqual(rejected["result"], "HOST_REJECTED_BEFORE_DMA_AND_RESTORED")
        self.assertFalse(rejected["host_go_sent"])
        self.assertFalse(rejected["mapped_dma_started"])
        self.assertEqual(rejected["copy_integrity"], "NOT-RUN")
        self.assertTrue(rejected["restore_radio_off_verified"])

    def test_summary_does_not_claim_a_specific_hardware_mechanism(self):
        summary = SUMMARY.build_summary()
        self.assertIn("no single DMA, cache, PSRAM", summary["interpretation"])
        self.assertIn("mechanism is established", summary["interpretation"])

    def test_s3a_replication_validates_on_its_enrolled_port(self):
        summary = SUMMARY.build_summary(
            SUMMARY.EVIDENCE / SUMMARY.DEFAULT_RUN_ROOTS["S3-A"], board_id="S3-A"
        )
        self.assertEqual(summary["board"], {"id": "S3-A", "chip": "ESP32-S3", "port": "COM16"})
        self.assertEqual([cell["result"] for cell in summary["cells"]],
                         ["INCONCLUSIVE", "INCONCLUSIVE", "PASS_PREFIX", "PASS_PREFIX"])
        self.assertIsNone(summary["host_rejected_pre_dma_attempt"])


if __name__ == "__main__":
    unittest.main()
