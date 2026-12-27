import argparse
import json
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "specimens" / "s3-psram-probe"
sys.path.insert(0, str(SPECIMEN))
import plan_v437_tx_pre_unlock_rx_fifo_1752 as plan  # noqa: E402
import run_op651_prefix_crossover as runner  # noqa: E402


class V437TxPreUnlockRxFifoTests(unittest.TestCase):
    def test_plan_records_preunlock_sample_and_physical_calibration(self):
        result = plan.build_plan()
        self.assertEqual(
            result["schema"],
            "sdr8266.s3-v437-runtime-history-tx-pre-unlock-rx-fifo-1752-plan.v1",
        )
        self.assertEqual(result["fixed_operation_652_address"], "0x3c0ee4fc")
        self.assertEqual(result["target_recalibration"]["calibration_scope"][:5], "PASS:")
        self.assertTrue(result["target_recalibration"]["pre_dma_guard_required"])
        self.assertEqual(result["tx_pre_unlock_rx_fifo_snapshot_contract"]["sample_stage"], 3)
        self.assertIn(
            "immediately before portEXIT_CRITICAL_SAFE",
            result["tx_pre_unlock_rx_fifo_snapshot_contract"]["capture_point"],
        )
        self.assertEqual(result["tx_unlock_rx_fifo_snapshot_contract"]["sample_stage"], 4)
        self.assertEqual(result["post_start_snapshot_contract"]["sample_stage"], 7)
        self.assertEqual(plan.PROFILE, runner.RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_RX_FIFO_1752_PROFILE)

    def test_runner_selects_v437_and_preserves_inherited_stage_controls(self):
        args = argparse.Namespace(
            fixed_target_address=runner.RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_FIXED_TARGET_ADDRESS,
            matched_predecessor=False,
            local_history_order=None,
            history_window="head",
            runtime_history_window_crossover=False,
            runtime_history_window_prestart_1752_crossover=False,
            runtime_history_window_poststart_1752_crossover=False,
            runtime_history_window_pretx_rx_fifo_1752_crossover=False,
            runtime_history_window_tx_start_rx_fifo_1752_crossover=False,
            runtime_history_window_tx_unlock_rx_fifo_1752_crossover=False,
            runtime_history_window_tx_return_rx_fifo_1752_crossover=False,
            runtime_history_window_tx_pre_return_rx_fifo_1752_crossover=False,
            runtime_history_window_tx_pre_unlock_rx_fifo_1752_crossover=True,
        )
        self.assertEqual(
            runner.selected_profile(args),
            (
                runner.RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_RX_FIFO_1752_PROFILE,
                runner.RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_RX_FIFO_1752_CAPS_TOKEN,
                True,
            ),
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
            "runtime_history_window_tx_pre_return_rx_fifo_1752_control",
            "runtime_history_window_tx_pre_unlock_rx_fifo_1752_control",
        ):
            with self.subTest(field=field):
                self.assertTrue(flags[field])

    def test_runner_rejects_wrong_target_and_mixed_capture_selection(self):
        base = dict(
            fixed_target_address=runner.RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_FIXED_TARGET_ADDRESS,
            matched_predecessor=False,
            local_history_order=None,
            history_window="early",
            runtime_history_window_crossover=False,
            runtime_history_window_prestart_1752_crossover=False,
            runtime_history_window_poststart_1752_crossover=False,
            runtime_history_window_pretx_rx_fifo_1752_crossover=False,
            runtime_history_window_tx_start_rx_fifo_1752_crossover=False,
            runtime_history_window_tx_unlock_rx_fifo_1752_crossover=False,
            runtime_history_window_tx_return_rx_fifo_1752_crossover=False,
            runtime_history_window_tx_pre_return_rx_fifo_1752_crossover=False,
            runtime_history_window_tx_pre_unlock_rx_fifo_1752_crossover=True,
        )
        wrong_target = argparse.Namespace(**{**base, "fixed_target_address": 0x3C0DE4FC})
        with self.assertRaisesRegex(ValueError, "registered operation-652 target"):
            runner.selected_profile(wrong_target)
        mixed = argparse.Namespace(**{
            **base,
            "runtime_history_window_tx_pre_return_rx_fifo_1752_crossover": True,
        })
        with self.assertRaisesRegex(ValueError, "distinct from prior crossover modes"):
            runner.selected_profile(mixed)

    def test_receipt_validated_summary_keeps_results_and_temporal_limit(self):
        path = ROOT / "evidence" / "physical" / "auxiliary" / (
            "s3-psram-copybench-20261203-v437-runtime-history-tx-pre-unlock-rx-fifo-1752-"
            "confirmed-target-comparison.json"
        )
        summary = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(summary["physical_disposition"].split(";")[0], "MIXED: 8 PASS_PREFIX")
        self.assertEqual(summary["fifo_stage_comparison"]["first_stage_with_head_vs_early_late_difference"], 4)
        self.assertEqual(summary["v436_comparison"]["result"], "PASS_EXISTING_STAGE_SIGNATURES_MATCH")
        for mode in ("head", "early", "late"):
            with self.subTest(mode=mode):
                self.assertEqual(summary["mode_outcomes"][mode]["cells"], 4)
        self.assertIn("not establish a cause", summary["fifo_stage_comparison"]["interpretation_limit"])


if __name__ == "__main__":
    unittest.main()
