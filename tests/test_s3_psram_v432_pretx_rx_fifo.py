import argparse
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "specimens" / "s3-psram-probe"
sys.path.insert(0, str(SPECIMEN))
import plan_v432_pretx_rx_fifo_1752 as plan  # noqa: E402
import run_op651_prefix_crossover as runner  # noqa: E402
import summarize_v432_pretx_rx_fifo_1752 as summary  # noqa: E402


class V432PreTxRxFifoTests(unittest.TestCase):
    def test_plan_registers_single_rx_fifo_read_between_start_calls(self):
        result = plan.build_plan()
        contract = result["pre_tx_rx_fifo_snapshot_contract"]
        self.assertEqual(result["schema"], "sdr8266.s3-v432-runtime-history-pretx-rx-fifo-1752-plan.v1")
        self.assertEqual(contract["current_start_attempt"], 1752)
        self.assertEqual(contract["sample_stage"], 1)
        self.assertIn("before the TX gdma_start() call", contract["capture_point"])
        self.assertIn("one read of RX INFIFO_STATUS", contract["register_access"])
        self.assertEqual(result["post_start_snapshot_contract"]["sample_stage"], 2)
        self.assertEqual(plan.PROFILE, runner.RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_PROFILE)

    def test_runner_selects_unique_v432_profile_and_inherited_snapshot_flags(self):
        args = argparse.Namespace(
            fixed_target_address=runner.FIXED_TARGET_ADDRESS,
            matched_predecessor=False,
            local_history_order=None,
            history_window="late",
            runtime_history_window_crossover=False,
            runtime_history_window_prestart_1752_crossover=False,
            runtime_history_window_poststart_1752_crossover=False,
            runtime_history_window_pretx_rx_fifo_1752_crossover=True,
        )
        self.assertEqual(
            runner.selected_profile(args),
            (runner.RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_PROFILE,
             runner.RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_CAPS_TOKEN, True),
        )
        flags = runner.history_control_flags(args)
        self.assertTrue(flags["runtime_history_window_crossover_control"])
        self.assertTrue(flags["runtime_history_window_prestart_1752_control"])
        self.assertTrue(flags["runtime_history_window_poststart_1752_control"])
        self.assertTrue(flags["runtime_history_window_pre_tx_rx_fifo_1752_control"])

    def test_pre_tx_snapshot_requires_stage_attempt_result_and_fifo_register(self):
        snapshot = {
            "valid": True,
            "completed_start_attempts_before": 1751,
            "current_start_attempt": 1752,
            "sample_stage": 1,
            "rx_start_result": 0,
            "rx_fifo_status": 0x0F810615,
        }
        self.assertEqual(summary.validate_pre_tx_snapshot(snapshot, "synthetic"), snapshot)
        self.assertEqual(summary.decode_rx_l1_fifo_status(snapshot["rx_fifo_status"]),
                         {"byte_count": 24, "full": True, "empty": False})
        snapshot["sample_stage"] = 2
        with self.assertRaisesRegex(ValueError, "pre-TX RX FIFO sample"):
            summary.validate_pre_tx_snapshot(snapshot, "synthetic")

    def test_summary_registers_v432_session_schema_for_inherited_cell_validator(self):
        summary.install_configuration()
        self.assertIn(summary.SESSION_CELL_SCHEMA,
                      summary.v431.base.SESSION_CELL_SCHEMAS)


if __name__ == "__main__":
    unittest.main()
