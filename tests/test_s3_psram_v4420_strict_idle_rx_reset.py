import argparse
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "specimens" / "s3-psram-probe"
sys.path.insert(0, str(SPECIMEN))

import run_op651_prefix_crossover as runner  # noqa: E402


def descriptor_list():
    records = [{"descriptor_address": "0x3C041C24", "control_word": "0x00000420"}]
    return {
        "valid": True,
        "truncated": False,
        "repeated_read_equal": True,
        "item_count": 1,
        "stored_item_count": 1,
        "capture_error": 0,
        "read_pass": [records, records],
    }


def descriptor_snapshot(*, active=False):
    return {
        "valid": True,
        "active_transaction": active,
        "current_start_attempt": 1752,
        "rx": descriptor_list(),
        "tx": descriptor_list(),
    }


def gdma_snapshot(*, active=False):
    return {
        "snapshot_error": 0,
        "rx_state_register_raw": "0xA5C12340",
        "rx_state_desc_addr_low18": "0x12340",
        "tx_state_register_raw": "0x5A034560",
        "tx_state_desc_addr_low18": "0x34560",
        "completed_op652_descriptor_snapshot": descriptor_snapshot(active=False),
        "active_descriptor_snapshot": descriptor_snapshot(active=active),
    }


class V4420StrictIdleRxResetTests(unittest.TestCase):
    def test_selects_distinct_profile_and_exact_caps_contract(self):
        args = argparse.Namespace(
            fixed_target_address=runner.RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_FIXED_TARGET_ADDRESS,
            matched_predecessor=False,
            local_history_order=None,
            history_window="head",
            runtime_history_window_state_registers_1752_post_result_strict_idle_rx_reset_crossover=True,
            tx_pre_unlock_observer="disabled",
        )
        profile, token, fixed = runner.selected_profile(args)
        self.assertEqual(profile, runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_STRICT_IDLE_RX_RESET_PROFILE)
        self.assertEqual(token, runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_STRICT_IDLE_RX_RESET_CAPS_TOKEN)
        self.assertTrue(fixed)
        caps = " ".join(sorted(runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_STRICT_IDLE_RX_RESET_CAPS_WORDS))
        runner.validate_v4420_post_result_strict_idle_reset_capabilities(caps, token)
        with self.assertRaisesRegex(ValueError, "CAPS token"):
            runner.validate_v4420_post_result_strict_idle_reset_capabilities(
                caps, runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_DESCRIPTORS_CAPS_TOKEN
            )

    def test_strict_idle_rejection_reports_both_channels_untouched(self):
        event = {
            "type": "post_result_strict_idle_reset",
            "channel": "RX",
            "selected_mask": 1,
            "api_result": 259,
            "rx_result": -2147483648,
            "tx_result": -2147483648,
            "reset_api_issued": False,
            "pre_reset_sample_index": 3,
            "radio_initialized": False,
        }
        runner.validate_post_result_strict_idle_reset(event)
        malformed = dict(event, rx_result=0)
        with self.assertRaisesRegex(ValueError, "both directions untouched"):
            runner.validate_post_result_strict_idle_reset(malformed)

    def test_idle_success_records_only_the_selected_rx_result(self):
        event = {
            "type": "post_result_strict_idle_reset",
            "channel": "RX",
            "selected_mask": 1,
            "api_result": 0,
            "rx_result": 0,
            "tx_result": -2147483648,
            "reset_api_issued": True,
            "pre_reset_sample_index": 3,
            "radio_initialized": False,
        }
        runner.validate_post_result_strict_idle_reset(event)
        malformed = dict(event, tx_result=0)
        with self.assertRaisesRegex(ValueError, "selected/unselected"):
            runner.validate_post_result_strict_idle_reset(malformed)

    def test_post_reset_snapshot_requires_timing_radio_off_and_bounded_descriptor_data(self):
        event = {
            "type": "post_reset_gdma_snapshot",
            "channel": "RX",
            "elapsed_since_reset_call_us": 17,
            "radio_initialized": False,
            "capture_result": "OK",
            "gdma_snapshot": gdma_snapshot(),
        }
        runner.validate_post_reset_gdma_snapshot(event)
        malformed = dict(event, elapsed_since_reset_call_us=-1)
        with self.assertRaisesRegex(ValueError, "timing"):
            runner.validate_post_reset_gdma_snapshot(malformed)
        malformed = dict(event, radio_initialized=True)
        with self.assertRaisesRegex(ValueError, "metadata"):
            runner.validate_post_reset_gdma_snapshot(malformed)


if __name__ == "__main__":
    unittest.main()
