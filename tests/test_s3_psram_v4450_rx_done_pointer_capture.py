import argparse
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "specimens" / "s3-psram-probe"
sys.path.insert(0, str(SPECIMEN))

import run_op651_prefix_crossover as runner  # noqa: E402


def pointer_record() -> dict:
    return {
        "group_id": 0,
        "pair_id": 0,
        "raw_intr_status": "0x21",
        "masked_intr_status": "0x1",
        "event_rx_eof_desc_addr": "0x3fc91a20",
        "in_state_raw": "0x00000004",
        "in_suc_eof_desc_addr_raw": "0x3fc91a20",
        "in_dscr_raw": "0x3fc91a40",
        "in_dscr_bf0_raw": "0x3fc91a20",
        "in_dscr_bf1_raw": "0x3fc91a00",
    }


def pointer_snapshot(*, enabled: bool) -> dict:
    attempt1_records = [pointer_record(), pointer_record()] if enabled else []
    attempt1752_records = [pointer_record()] if enabled else []
    return {
        "rx_done_observer": {
            "enabled": 1,
            "event_count": 3,
            "attempt_1752_event_count": 1,
        },
        "rx_done_pointer_capture": {
            "enabled": int(enabled),
            "record_limit_per_attempt": 3,
            "attempt1": {
                "callback_count": 2,
                "record_count": len(attempt1_records),
                "records": attempt1_records,
            },
            "attempt1752": {
                "callback_count": 1,
                "record_count": len(attempt1752_records),
                "records": attempt1752_records,
            },
        },
    }


def profile_args(**overrides) -> argparse.Namespace:
    values = {
        "fixed_target_address": runner.RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_FIXED_TARGET_ADDRESS,
        "matched_predecessor": False,
        "local_history_order": None,
        "history_window": "head",
        "runtime_history_window_state_registers_1752_post_result_rx_done_pointer_capture_ab_crossover": True,
        "runtime_history_window_state_registers_1752_post_result_rx_done_observer_ab_crossover": False,
        "rx_done_observer": "enabled",
        "rx_done_pointer_capture": "disabled",
        "tx_pre_unlock_observer": "disabled",
    }
    values.update(overrides)
    return argparse.Namespace(**values)


class V4450RxDonePointerCaptureTests(unittest.TestCase):
    def test_selects_exact_profile_and_caps_contract(self):
        args = profile_args()
        profile, token, fixed = runner.selected_profile(args)
        self.assertEqual(
            profile,
            runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_RX_DONE_POINTER_CAPTURE_AB_PROFILE,
        )
        self.assertEqual(
            token,
            runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_RX_DONE_POINTER_CAPTURE_AB_CAPS_TOKEN,
        )
        self.assertTrue(fixed)
        caps = " ".join(sorted(
            runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_RX_DONE_POINTER_CAPTURE_AB_CAPS_WORDS
        ))
        runner.validate_v4450_rx_done_pointer_capture_capabilities(caps, token)
        with self.assertRaisesRegex(ValueError, "CAPS words"):
            runner.validate_v4450_rx_done_pointer_capture_capabilities(caps + " EXTRA", token)

    def test_pointer_capture_requires_observer_enabled_in_both_arms(self):
        with self.assertRaisesRegex(ValueError, "requires --rx-done-observer enabled"):
            runner.selected_profile(profile_args(rx_done_observer="disabled"))

    def test_pointer_mode_requires_an_explicit_capture_state(self):
        with self.assertRaisesRegex(ValueError, "requires --rx-done-pointer-capture"):
            runner.selected_profile(profile_args(rx_done_pointer_capture=None))

    def test_v444_and_v445_selectors_are_mutually_exclusive(self):
        with self.assertRaisesRegex(ValueError, "select only the v4.45"):
            runner.selected_profile(profile_args(
                runtime_history_window_state_registers_1752_post_result_rx_done_observer_ab_crossover=True,
            ))

    def test_enabled_and_disabled_pointer_records_are_bounded_and_consistent(self):
        runner.validate_rx_done_pointer_capture(pointer_snapshot(enabled=False), enabled=False)
        runner.validate_rx_done_pointer_capture(pointer_snapshot(enabled=True), enabled=True)

    def test_disabled_pointer_capture_keeps_callback_count_but_records_nothing(self):
        snapshot = pointer_snapshot(enabled=False)
        snapshot["rx_done_pointer_capture"]["attempt1"]["records"] = [pointer_record()]
        snapshot["rx_done_pointer_capture"]["attempt1"]["record_count"] = 1
        with self.assertRaisesRegex(ValueError, "captured-record count"):
            runner.validate_rx_done_pointer_capture(snapshot, enabled=False)

    def test_record_count_cannot_exceed_three_descriptor_bound(self):
        snapshot = pointer_snapshot(enabled=True)
        attempt = snapshot["rx_done_pointer_capture"]["attempt1752"]
        attempt["callback_count"] = 4
        with self.assertRaisesRegex(ValueError, "three RX descriptors"):
            runner.validate_rx_done_pointer_capture(snapshot, enabled=True)

    def test_masked_status_must_be_subset_of_raw_status(self):
        snapshot = pointer_snapshot(enabled=True)
        snapshot["rx_done_pointer_capture"]["attempt1752"]["records"][0]["masked_intr_status"] = "0x40"
        with self.assertRaisesRegex(ValueError, "masked status"):
            runner.validate_rx_done_pointer_capture(snapshot, enabled=True)

    def test_raw_register_values_must_fit_esp32s3_address_width(self):
        snapshot = pointer_snapshot(enabled=True)
        snapshot["rx_done_pointer_capture"]["attempt1"]["records"][0]["in_dscr_raw"] = "0x100000000"
        with self.assertRaisesRegex(ValueError, "register/address width"):
            runner.validate_rx_done_pointer_capture(snapshot, enabled=True)


if __name__ == "__main__":
    unittest.main()
