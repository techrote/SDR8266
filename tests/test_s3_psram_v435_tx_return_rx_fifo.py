import argparse
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "specimens" / "s3-psram-probe"
sys.path.insert(0, str(SPECIMEN))
import plan_v435_tx_return_rx_fifo_1752 as plan  # noqa: E402
import run_op651_prefix_crossover as runner  # noqa: E402


class V435TxReturnRxFifoTests(unittest.TestCase):
    def test_plan_orders_caller_return_sample_before_after_both_snapshot(self):
        result = plan.build_plan()
        self.assertEqual(result["schema"], "sdr8266.s3-v435-runtime-history-tx-return-rx-fifo-1752-plan.v1")
        self.assertEqual(result["fixed_operation_652_address"], "0x3c0ee4fc")
        self.assertTrue(result["target_recalibration"]["pre_dma_guard_required"])
        self.assertEqual(result["tx_return_rx_fifo_snapshot_contract"]["sample_stage"], 4)
        self.assertIn("returns successfully to its caller",
                      result["tx_return_rx_fifo_snapshot_contract"]["capture_point"])
        self.assertEqual(result["post_start_snapshot_contract"]["sample_stage"], 5)
        self.assertEqual(plan.PROFILE, runner.RUNTIME_HISTORY_WINDOW_TX_RETURN_RX_FIFO_1752_PROFILE)

    def test_runner_selects_v435_and_retains_prior_sample_contracts(self):
        args = argparse.Namespace(
            fixed_target_address=runner.RUNTIME_HISTORY_WINDOW_TX_RETURN_FIXED_TARGET_ADDRESS,
            matched_predecessor=False,
            local_history_order=None,
            history_window="head",
            runtime_history_window_crossover=False,
            runtime_history_window_prestart_1752_crossover=False,
            runtime_history_window_poststart_1752_crossover=False,
            runtime_history_window_pretx_rx_fifo_1752_crossover=False,
            runtime_history_window_tx_start_rx_fifo_1752_crossover=False,
            runtime_history_window_tx_unlock_rx_fifo_1752_crossover=False,
            runtime_history_window_tx_return_rx_fifo_1752_crossover=True,
        )
        self.assertEqual(
            runner.selected_profile(args),
            (runner.RUNTIME_HISTORY_WINDOW_TX_RETURN_RX_FIFO_1752_PROFILE,
             runner.RUNTIME_HISTORY_WINDOW_TX_RETURN_RX_FIFO_1752_CAPS_TOKEN, True),
        )
        flags = runner.history_control_flags(args)
        for field in (
            "runtime_history_window_crossover_control",
            "runtime_history_window_prestart_1752_control",
            "runtime_history_window_poststart_1752_control",
            "runtime_history_window_pre_tx_rx_fifo_1752_control",
            "runtime_history_window_tx_start_rx_fifo_1752_control",
            "runtime_history_window_tx_unlock_rx_fifo_1752_control",
            "runtime_history_window_tx_return_rx_fifo_1752_control",
        ):
            with self.subTest(field=field):
                self.assertTrue(flags[field])

    def test_runner_rejects_wrong_target_and_mixed_capture_selection(self):
        base = dict(
            fixed_target_address=runner.RUNTIME_HISTORY_WINDOW_TX_RETURN_FIXED_TARGET_ADDRESS,
            matched_predecessor=False,
            local_history_order=None,
            history_window="early",
            runtime_history_window_crossover=False,
            runtime_history_window_prestart_1752_crossover=False,
            runtime_history_window_poststart_1752_crossover=False,
            runtime_history_window_pretx_rx_fifo_1752_crossover=False,
            runtime_history_window_tx_start_rx_fifo_1752_crossover=False,
            runtime_history_window_tx_unlock_rx_fifo_1752_crossover=False,
            runtime_history_window_tx_return_rx_fifo_1752_crossover=True,
        )
        wrong_target = argparse.Namespace(**{**base, "fixed_target_address": 0x3C0DE4FC})
        with self.assertRaisesRegex(ValueError, "registered operation-652 target"):
            runner.selected_profile(wrong_target)
        mixed = argparse.Namespace(**{
            **base,
            "runtime_history_window_tx_unlock_rx_fifo_1752_crossover": True,
        })
        with self.assertRaisesRegex(ValueError, "distinct from prior crossover modes"):
            runner.selected_profile(mixed)


if __name__ == "__main__":
    unittest.main()
