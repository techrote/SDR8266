import argparse
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "specimens" / "s3-psram-probe"
sys.path.insert(0, str(SPECIMEN))
import plan_v431_runtime_history_poststart_1752 as plan  # noqa: E402
import run_op651_prefix_crossover as runner  # noqa: E402
import summarize_v431_runtime_history_poststart_1752 as summary  # noqa: E402


def post_snapshot():
    record = {
        "valid": True,
        "completed_start_attempts_before": 1751,
        "current_start_attempt": 1752,
        "sample_stage": 1,
        "rx_start_result": 0,
        "tx_start_result": 0,
    }
    for field in summary.SNAPSHOT_FIELDS:
        record[field] = (
            0 if field in summary.SNAPSHOT_ADDRESS_FIELDS
            else 0
        )
    record["rx_success_eof_desc_addr"] = "0x3fcec474"
    record["rx_error_eof_desc_addr"] = "0x0"
    record["tx_eof_desc_addr"] = "0x3fcec440"
    record["extmem_reject_address"] = "0x0"
    record["rx_link_head_addr"] = "0x3fcec520"
    record["tx_link_head_addr"] = "0x3fcec4f8"
    record["rx_mount_result"] = 0
    record["tx_mount_result"] = 0
    return record


class V431PostStartTests(unittest.TestCase):
    def test_plan_preregisters_after_both_start_calls(self):
        result = plan.build_plan()
        self.assertEqual(result["schema"], "sdr8266.s3-v431-runtime-history-poststart-1752-plan.v1")
        self.assertEqual(result["pre_start_snapshot_contract"]["current_start_attempt"], 1752)
        self.assertEqual(result["post_start_snapshot_contract"]["current_start_attempt"], 1752)
        self.assertEqual(result["post_start_snapshot_contract"]["sample_stage"], 1)
        self.assertIn("after both gdma_start() calls", result["post_start_snapshot_contract"]["capture_point"])
        self.assertEqual(result["common_mapping"]["operation_652_address"], "0x3c0de4fc")

    def test_runner_selects_unique_v431_profile(self):
        args = argparse.Namespace(
            fixed_target_address=runner.FIXED_TARGET_ADDRESS,
            matched_predecessor=False,
            local_history_order=None,
            history_window="head",
            runtime_history_window_crossover=False,
            runtime_history_window_prestart_1752_crossover=False,
            runtime_history_window_poststart_1752_crossover=True,
        )
        self.assertEqual(
            runner.selected_profile(args),
            (runner.RUNTIME_HISTORY_WINDOW_POSTSTART_1752_PROFILE,
             runner.RUNTIME_HISTORY_WINDOW_POSTSTART_1752_CAPS_TOKEN, True),
        )
        flags = runner.history_control_flags(args)
        self.assertTrue(flags["runtime_history_window_crossover_control"])
        # v4.31 carries forward the v4.30 pre-start sample as well as post-start.
        self.assertTrue(flags["runtime_history_window_prestart_1752_control"])
        self.assertTrue(flags["runtime_history_window_poststart_1752_control"])

    def test_post_start_snapshot_requires_attempt_stage_and_start_results(self):
        snapshot = post_snapshot()
        self.assertEqual(
            summary.validate_post_start_snapshot(snapshot, "synthetic")["sample_stage"],
            1,
        )
        snapshot["current_start_attempt"] = 1755
        with self.assertRaisesRegex(ValueError, "post-start snapshot"):
            summary.validate_post_start_snapshot(snapshot, "synthetic")
        snapshot["current_start_attempt"] = 1752
        snapshot.pop("rx_start_result")
        with self.assertRaisesRegex(ValueError, "start return results"):
            summary.validate_post_start_snapshot(snapshot, "synthetic")

    def test_rx_l1_fifo_status_decodes_the_observed_head_and_early_late_states(self):
        head = summary.decode_rx_l1_fifo_status(0x0F810514)
        successful = summary.decode_rx_l1_fifo_status(0x0F810615)
        self.assertEqual(head, {"byte_count": 20, "full": False, "empty": False})
        self.assertEqual(successful, {"byte_count": 24, "full": True, "empty": False})
        pre_start = summary.decode_rx_l1_fifo_status(0x0F00003A)
        self.assertEqual(pre_start, {"byte_count": 0, "full": False, "empty": True})


if __name__ == "__main__":
    unittest.main()
