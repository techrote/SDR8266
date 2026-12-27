import argparse
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "specimens" / "s3-psram-probe"
sys.path.insert(0, str(SPECIMEN))
import plan_v433_tx_start_fifo_1752 as plan  # noqa: E402
import run_op651_prefix_crossover as runner  # noqa: E402
import summarize_v433_tx_start_rx_fifo_1752 as summary  # noqa: E402


class V433TxStartRxFifoTests(unittest.TestCase):
    def test_plan_registers_post_start_request_sample_and_stage_three_followup(self):
        result = plan.build_plan()
        contract = result["tx_start_rx_fifo_snapshot_contract"]
        self.assertEqual(result["schema"], "sdr8266.s3-v433-runtime-history-tx-start-rx-fifo-1752-plan.v1")
        self.assertEqual(contract["current_start_attempt"], 1752)
        self.assertEqual(contract["sample_stage"], 2)
        self.assertIn("writes the TX start state", contract["capture_point"])
        self.assertIn("not atomic", contract["timing_limit"])
        self.assertEqual(result["post_start_snapshot_contract"]["sample_stage"], 3)
        self.assertEqual(plan.PROFILE, runner.RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_PROFILE)

    def test_runner_selects_unique_v433_profile_and_inherited_snapshot_flags(self):
        args = argparse.Namespace(
            fixed_target_address=runner.FIXED_TARGET_ADDRESS,
            matched_predecessor=False,
            local_history_order=None,
            history_window="late",
            runtime_history_window_crossover=False,
            runtime_history_window_prestart_1752_crossover=False,
            runtime_history_window_poststart_1752_crossover=False,
            runtime_history_window_pretx_rx_fifo_1752_crossover=False,
            runtime_history_window_tx_start_rx_fifo_1752_crossover=True,
        )
        self.assertEqual(
            runner.selected_profile(args),
            (runner.RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_PROFILE,
             runner.RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_CAPS_TOKEN, True),
        )
        flags = runner.history_control_flags(args)
        self.assertTrue(flags["runtime_history_window_crossover_control"])
        self.assertTrue(flags["runtime_history_window_prestart_1752_control"])
        self.assertTrue(flags["runtime_history_window_poststart_1752_control"])
        self.assertTrue(flags["runtime_history_window_pre_tx_rx_fifo_1752_control"])
        self.assertTrue(flags["runtime_history_window_tx_start_rx_fifo_1752_control"])

    def test_runner_rejects_v433_selected_with_another_runtime_capture(self):
        args = argparse.Namespace(
            fixed_target_address=runner.FIXED_TARGET_ADDRESS,
            matched_predecessor=False,
            local_history_order=None,
            history_window="late",
            runtime_history_window_crossover=False,
            runtime_history_window_prestart_1752_crossover=False,
            runtime_history_window_poststart_1752_crossover=False,
            runtime_history_window_pretx_rx_fifo_1752_crossover=True,
            runtime_history_window_tx_start_rx_fifo_1752_crossover=True,
        )
        with self.assertRaisesRegex(ValueError, "distinct from prior crossover modes"):
            runner.selected_profile(args)

    def test_tx_start_snapshot_requires_attempt_stage_success_and_uint32_status(self):
        snapshot = {
            "valid": True,
            "completed_start_attempts_before": 1751,
            "current_start_attempt": 1752,
            "sample_stage": 2,
            "rx_start_result": 0,
            "tx_start_result": 0,
            "rx_fifo_status": 0x0F810615,
        }
        self.assertEqual(summary.validate_tx_start_snapshot(snapshot, "synthetic"), snapshot)
        self.assertEqual(summary.decode_rx_l1_fifo_status(snapshot["rx_fifo_status"]),
                         {"byte_count": 24, "full": True, "empty": False})
        for field, value in (("sample_stage", 3), ("current_start_attempt", 1751),
                             ("tx_start_result", -1), ("rx_fifo_status", 1 << 32)):
            bad = dict(snapshot, **{field: value})
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "sample"):
                summary.validate_tx_start_snapshot(bad, "synthetic")


if __name__ == "__main__":
    unittest.main()
