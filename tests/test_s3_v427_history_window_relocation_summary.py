import importlib.util
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SUMMARY_PATH = ROOT / "specimens" / "s3-psram-probe" / "summarize_v427_history_window_relocation.py"
SUMMARY_SPEC = importlib.util.spec_from_file_location("s3_v427_history_window_summary", SUMMARY_PATH)
SUMMARY = importlib.util.module_from_spec(SUMMARY_SPEC)
assert SUMMARY_SPEC is not None and SUMMARY_SPEC.loader is not None
SUMMARY_SPEC.loader.exec_module(SUMMARY)


class V427HistoryWindowRelocationSummaryTests(unittest.TestCase):
    def test_all_four_physical_cells_validate_and_restore(self):
        summary = SUMMARY.build_summary()
        self.assertEqual(
            [(cell["board_id"], cell["cell"], cell["disposition"])
             for cell in summary["cells"]],
            [("S3-A", "early", "PASS_PREFIX"),
             ("S3-A", "late", "PASS_PREFIX"),
             ("S3-B", "early", "PASS_PREFIX"),
             ("S3-B", "late", "PASS_PREFIX")],
        )
        self.assertEqual({cell["operation_651_address"] for cell in summary["cells"]},
                         {"0x3c0de0c0"})
        self.assertEqual({cell["operation_652_address"] for cell in summary["cells"]},
                         {"0x3c0de4fc"})
        self.assertTrue(all(cell["crc32"] == "76C6B656" and
                            cell["restore_radio_off_verified"] and
                            cell["radio_off_before_and_after"] for cell in summary["cells"]))

    def test_timing_deltas_are_descriptive_and_schedule_scope_is_precise(self):
        summary = SUMMARY.build_summary()
        self.assertEqual(
            {board: values["late_minus_early_elapsed_us"]
             for board, values in summary["paired_timing_differences"].items()},
            {"S3-A": -265, "S3-B": -270},
        )
        self.assertIn("not evidence of a performance effect", summary["interpretation"])
        self.assertEqual(
            summary["preregistered_configuration"]["address_histories_differ_at_operation_indices"],
            list(range(109, 636)),
        )

    def test_failed_verifier_and_host_ack_attempts_remain_separate(self):
        failed = SUMMARY.build_summary()["retained_failed_attempts"]
        self.assertEqual(failed["flash_verifier_failure"]["prefix_dma"], "NOT-RUN")
        self.assertEqual(failed["flash_verifier_failure"]["restore"], "PASS")
        self.assertEqual(failed["host_ack_timeout"]["device_error_stage"], "op651_host_ack_timeout")
        self.assertEqual(failed["host_ack_timeout"]["mapped_trials"], 0)
        self.assertEqual(failed["host_ack_timeout"]["restore"], "PASS")

    def test_host_ack_order_deviation_is_explicit(self):
        amendment = SUMMARY.build_summary()["execution_protocol_amendment"]
        self.assertEqual(amendment["deviation_status"].split(";")[0], "DOCUMENTED")
        self.assertIn("before sending the exact GO", amendment["preregistered_order"])
        self.assertIn("before DMA", amendment["executed_order"])
        self.assertIn("command ordering only", amendment["scope"].lower())


if __name__ == "__main__":
    unittest.main()
