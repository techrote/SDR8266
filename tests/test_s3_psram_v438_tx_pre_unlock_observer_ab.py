import argparse
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "specimens" / "s3-psram-probe"
sys.path.insert(0, str(SPECIMEN))
import run_op651_prefix_crossover as runner  # noqa: E402


def observer_args(**overrides):
    values = {
        "fixed_target_address": runner.RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_FIXED_TARGET_ADDRESS,
        "matched_predecessor": False,
        "local_history_order": None,
        "history_window": "head",
        "runtime_history_window_crossover": False,
        "runtime_history_window_prestart_1752_crossover": False,
        "runtime_history_window_poststart_1752_crossover": False,
        "runtime_history_window_pretx_rx_fifo_1752_crossover": False,
        "runtime_history_window_tx_start_rx_fifo_1752_crossover": False,
        "runtime_history_window_tx_unlock_rx_fifo_1752_crossover": False,
        "runtime_history_window_tx_return_rx_fifo_1752_crossover": False,
        "runtime_history_window_tx_pre_return_rx_fifo_1752_crossover": False,
        "runtime_history_window_tx_pre_unlock_rx_fifo_1752_crossover": False,
        "runtime_history_window_tx_pre_unlock_observer_ab_1752_crossover": True,
        "tx_pre_unlock_observer": "enabled",
    }
    values.update(overrides)
    return argparse.Namespace(**values)


class V438TxPreUnlockObserverAbTests(unittest.TestCase):
    def test_selects_v438_and_requires_new_capability_token(self):
        self.assertEqual(
            runner.selected_profile(observer_args()),
            (
                runner.RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_OBSERVER_AB_1752_PROFILE,
                runner.RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_OBSERVER_AB_1752_CAPS_TOKEN,
                True,
            ),
        )

    def test_disabled_arm_is_a_valid_same_image_configuration(self):
        args = observer_args(tx_pre_unlock_observer="disabled", history_window="late")
        self.assertEqual(
            runner.selected_profile(args)[0],
            runner.RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_OBSERVER_AB_1752_PROFILE,
        )
        flags = runner.history_control_flags(args)
        self.assertTrue(flags["runtime_history_window_tx_pre_unlock_observer_ab_1752_control"])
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

    def test_rejects_missing_state_wrong_target_and_mixed_capture_mode(self):
        with self.assertRaisesRegex(ValueError, "requires --tx-pre-unlock-observer"):
            runner.selected_profile(observer_args(tx_pre_unlock_observer=None))
        with self.assertRaisesRegex(ValueError, "registered operation-652 target"):
            runner.selected_profile(observer_args(fixed_target_address=0x3C0DE4FC))
        with self.assertRaisesRegex(ValueError, "distinct from prior crossover modes"):
            runner.selected_profile(observer_args(runtime_history_window_tx_pre_unlock_rx_fifo_1752_crossover=True))


if __name__ == "__main__":
    unittest.main()
