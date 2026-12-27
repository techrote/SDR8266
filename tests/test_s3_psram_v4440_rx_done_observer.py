import argparse
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "specimens" / "s3-psram-probe"
sys.path.insert(0, str(SPECIMEN))

import run_op651_prefix_crossover as runner  # noqa: E402


def observer_snapshot(*, enabled: bool) -> dict:
    return {
        "rx_start_attempt_count": 1752,
        "rx_done_observer": {
            "count_unit": "rx_descriptor_done_callback",
            "enabled": int(enabled),
            "event_count": 1751 if enabled else 0,
            "last_start_attempt": 1751 if enabled else 0,
            "last_raw_intr_status": 3 if enabled else 0,
            "last_masked_intr_status": 1 if enabled else 0,
            "attempt_1752_event_count": 1 if enabled else 0,
            "attempt_1752_first_raw_intr_status": 33 if enabled else 0,
            "attempt_1752_first_masked_intr_status": 1 if enabled else 0,
            "attempt_1752_last_raw_intr_status": 33 if enabled else 0,
            "attempt_1752_last_masked_intr_status": 1 if enabled else 0,
        },
    }


class V4440RxDoneObserverTests(unittest.TestCase):
    def test_selects_exact_profile_and_caps_contract(self):
        args = argparse.Namespace(
            fixed_target_address=runner.RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_FIXED_TARGET_ADDRESS,
            matched_predecessor=False,
            local_history_order=None,
            history_window="head",
            runtime_history_window_state_registers_1752_post_result_rx_done_observer_ab_crossover=True,
            rx_done_observer="disabled",
            tx_pre_unlock_observer="disabled",
        )
        profile, token, fixed = runner.selected_profile(args)
        self.assertEqual(
            profile,
            runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_RX_DONE_OBSERVER_AB_PROFILE,
        )
        self.assertEqual(
            token,
            runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_RX_DONE_OBSERVER_AB_CAPS_TOKEN,
        )
        self.assertTrue(fixed)
        caps = " ".join(sorted(
            runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_RX_DONE_OBSERVER_AB_CAPS_WORDS
        ))
        runner.validate_v4440_rx_done_observer_capabilities(caps, token)
        with self.assertRaisesRegex(ValueError, "CAPS words"):
            runner.validate_v4440_rx_done_observer_capabilities(caps + " UNREGISTERED", token)

    def test_bounded_callback_receipts_accept_enabled_and_disabled_states(self):
        runner.validate_rx_done_observer(observer_snapshot(enabled=False), enabled=False)
        runner.validate_rx_done_observer(observer_snapshot(enabled=True), enabled=True)

    def test_disabled_observer_cannot_report_events(self):
        snapshot = observer_snapshot(enabled=False)
        snapshot["rx_done_observer"]["event_count"] = 1
        with self.assertRaisesRegex(ValueError, "disabled observer recorded"):
            runner.validate_rx_done_observer(snapshot, enabled=False)

    def test_attempt_1752_status_must_include_enabled_in_done_bit(self):
        snapshot = observer_snapshot(enabled=True)
        snapshot["rx_done_observer"]["attempt_1752_last_masked_intr_status"] = 0
        with self.assertRaisesRegex(ValueError, "enabled IN_DONE bit"):
            runner.validate_rx_done_observer(snapshot, enabled=True)

    def test_multiple_descriptor_callbacks_per_attempt_are_valid(self):
        snapshot = observer_snapshot(enabled=True)
        observer = snapshot["rx_done_observer"]
        observer["event_count"] = 3503
        observer["last_start_attempt"] = 1752
        observer["attempt_1752_event_count"] = 3
        runner.validate_rx_done_observer(snapshot, enabled=True)

    def test_attempt_1752_callback_count_is_bounded_by_three_descriptors(self):
        snapshot = observer_snapshot(enabled=True)
        observer = snapshot["rx_done_observer"]
        observer["event_count"] = 1755
        observer["attempt_1752_event_count"] = 4
        with self.assertRaisesRegex(ValueError, "three linked RX descriptors"):
            runner.validate_rx_done_observer(snapshot, enabled=True)

    def test_callback_count_unit_is_explicit(self):
        snapshot = observer_snapshot(enabled=True)
        snapshot["rx_done_observer"]["count_unit"] = "logical_memcpy_completion"
        with self.assertRaisesRegex(ValueError, "count unit"):
            runner.validate_rx_done_observer(snapshot, enabled=True)

    def test_callback_start_attempt_tag_cannot_exceed_attempt_count(self):
        snapshot = observer_snapshot(enabled=True)
        snapshot["rx_done_observer"]["last_start_attempt"] = 1753
        with self.assertRaisesRegex(ValueError, "tag exceeds RX start attempts"):
            runner.validate_rx_done_observer(snapshot, enabled=True)


if __name__ == "__main__":
    unittest.main()
