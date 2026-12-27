import importlib.util
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SUMMARY_PATH = ROOT / "specimens" / "s3-psram-probe" / "summarize_v426_local_history_order.py"
SUMMARY_SPEC = importlib.util.spec_from_file_location("s3_v426_local_history_summary", SUMMARY_PATH)
SUMMARY = importlib.util.module_from_spec(SUMMARY_SPEC)
assert SUMMARY_SPEC is not None and SUMMARY_SPEC.loader is not None
SUMMARY_SPEC.loader.exec_module(SUMMARY)


class V426LocalHistoryOrderSummaryTests(unittest.TestCase):
    def test_all_four_physical_cells_validate_and_restore(self):
        summary = SUMMARY.build_summary()
        self.assertEqual(
            [(cell["board_id"], cell["cell"], cell["disposition"])
             for cell in summary["cells"]],
            [("S3-A", "grouped", "PASS_PREFIX"),
             ("S3-A", "alternating", "PASS_PREFIX"),
             ("S3-B", "grouped", "PASS_PREFIX"),
             ("S3-B", "alternating", "PASS_PREFIX")],
        )
        self.assertEqual({cell["operation_651_address"] for cell in summary["cells"]},
                         {"0x3c0de0c0"})
        self.assertEqual({cell["operation_652_address"] for cell in summary["cells"]},
                         {"0x3c0de4fc"})
        self.assertTrue(all(cell["crc32"] == "76C6B656" and
                            cell["restore_radio_off_verified"] and
                            cell["radio_off_before_and_after"] for cell in summary["cells"]))

    def test_timing_deltas_are_reported_as_descriptive_not_as_effect(self):
        summary = SUMMARY.build_summary()
        self.assertEqual(
            {board: values["alternating_minus_grouped_elapsed_us"]
             for board, values in summary["paired_timing_differences"].items()},
            {"S3-A": 14, "S3-B": 19},
        )
        self.assertIn("not evidence of a performance effect", summary["interpretation"])
        self.assertTrue(any("fixed grouped-then-alternating order" in limit
                            for limit in summary["limitations"]))

    def test_initial_cli_rejection_is_separate_and_guaranteed_no_write(self):
        summary = SUMMARY.build_summary()
        rejected = summary["initial_host_rejection"]
        self.assertEqual(rejected["result"], "HOST_CLI_REJECTED_BEFORE_DEVICE_PREFLIGHT")
        self.assertEqual(rejected["device_query_or_flash"], "NOT-RUN")
        self.assertFalse(rejected["candidate_flash_attempted"])


if __name__ == "__main__":
    unittest.main()
