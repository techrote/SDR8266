import argparse
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "specimens" / "s3-psram-probe"
sys.path.insert(0, str(SPECIMEN))

import plan_v4410_post_result_descriptors as plan  # noqa: E402
import run_op651_prefix_crossover as runner  # noqa: E402
import summarize_v4410_post_result_descriptors as summary  # noqa: E402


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


def descriptor_snapshot():
    return {
        "valid": True,
        "active_transaction": False,
        "current_start_attempt": 1752,
        "rx": descriptor_list(),
        "tx": descriptor_list(),
    }


def empty_descriptor_list():
    return {
        "valid": False,
        "truncated": False,
        "repeated_read_equal": False,
        "item_count": 0,
        "stored_item_count": 0,
        "capture_error": 0,
        "read_pass": [[], []],
    }


def empty_descriptor_snapshot(*, active_transaction=False, start_attempt=0):
    return {
        "valid": False,
        "active_transaction": active_transaction,
        "current_start_attempt": start_attempt,
        "rx": empty_descriptor_list(),
        "tx": empty_descriptor_list(),
    }


def set_control_words(snapshot, direction, control_words):
    descriptor_list = snapshot[direction]
    base_address = 0x3C041C24 if direction == "rx" else 0x3C041C80
    for pass_index in range(2):
        descriptor_list["read_pass"][pass_index] = [
            {
                "descriptor_address": f"0x{base_address + index * 0x20:08X}",
                "control_word": control_word,
            }
            for index, control_word in enumerate(control_words)
        ]
    descriptor_list["item_count"] = len(control_words)
    descriptor_list["stored_item_count"] = len(control_words)


def sample(index, *, include_descriptors=True):
    requested = runner.POST_RESULT_GDMA_SNAPSHOT_REQUESTS_MS[index]
    snapshot = {
        "snapshot_error": 0,
        "rx_state_register_raw": "0xA5C12340",
        "rx_state_desc_addr_low18": "0x12340",
        "tx_state_register_raw": "0x5A034560",
        "tx_state_desc_addr_low18": "0x34560",
    }
    if include_descriptors:
        snapshot["completed_op652_descriptor_snapshot"] = descriptor_snapshot()
        snapshot["active_descriptor_snapshot"] = descriptor_snapshot()
    return {
        "type": "post_result_gdma_snapshot",
        "sample_index": index,
        "requested_elapsed_ms": requested,
        "actual_elapsed_us": requested * 1000,
        "capture_result": "OK",
        "radio_initialized": False,
        "gdma_snapshot": snapshot,
    }


class V4410PostResultDescriptorTests(unittest.TestCase):
    def test_profile_and_exact_caps_contract(self):
        args = argparse.Namespace(
            fixed_target_address=runner.RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_FIXED_TARGET_ADDRESS,
            matched_predecessor=False,
            local_history_order=None,
            history_window="head",
            runtime_history_window_state_registers_1752_post_result_descriptors_crossover=True,
            tx_pre_unlock_observer="disabled",
        )
        profile, token, fixed = runner.selected_profile(args)
        self.assertEqual(profile, plan.PROFILE)
        self.assertEqual(token, runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_DESCRIPTORS_CAPS_TOKEN)
        self.assertTrue(fixed)
        caps = " ".join(sorted(runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_DESCRIPTORS_CAPS_WORDS))
        runner.validate_v4410_post_result_descriptor_capabilities(caps, token)
        with self.assertRaisesRegex(ValueError, "CAPS token"):
            runner.validate_v4410_post_result_descriptor_capabilities(
                caps, "COPYBENCH_V4404_GDMA_STATE_REGISTERS_1752_POST_RESULT_STATE_ONLY_V318_CONTROL"
            )

    def test_validator_requires_two_pass_descriptor_words(self):
        for index in range(4):
            runner.validate_post_result_gdma_snapshot(sample(index), index, require_descriptors=True)
        missing = sample(0, include_descriptors=False)
        with self.assertRaisesRegex(ValueError, "descriptor snapshot metadata"):
            runner.validate_post_result_gdma_snapshot(missing, 0, require_descriptors=True)

        malformed = sample(0)
        malformed["gdma_snapshot"]["active_descriptor_snapshot"]["rx"]["read_pass"] = [[]]
        with self.assertRaisesRegex(ValueError, "two bounded read passes"):
            runner.validate_post_result_gdma_snapshot(malformed, 0, require_descriptors=True)

    def test_setup_calibration_requires_descriptors_at_every_scheduled_delay(self):
        valid = [sample(index) for index in range(4)]
        self.assertTrue(plan.setup_samples_valid(valid))
        valid[2] = sample(2, include_descriptors=False)
        self.assertFalse(plan.setup_samples_valid(valid))

    def test_summary_preserves_both_descriptor_lists_and_rejects_missing_lists(self):
        parsed = summary.validate_sample(sample(3), 3, "S3-A", "head-r1")
        descriptor = parsed["descriptor_snapshots"]["completed_op652"]["rx"]["read_pass"][0][0]
        self.assertEqual(descriptor["descriptor_address"], "0x3C041C24")
        self.assertEqual(descriptor["control_word"], "0x00000420")
        with self.assertRaisesRegex(ValueError, "invalid delayed descriptor/state snapshot"):
            summary.validate_sample(sample(0, include_descriptors=False), 0, "S3-A", "head-r1")

    def test_summary_counts_completed_and_driver_current_observations_separately(self):
        completed = descriptor_snapshot()
        set_control_words(completed, "rx", ["0x00004004", "0x00400400", "0x40018018", "0x00000000"])
        set_control_words(completed, "tx", ["0x4041C41C"])
        no_active = empty_descriptor_snapshot()
        no_completed = empty_descriptor_snapshot()
        active = descriptor_snapshot()
        active["active_transaction"] = True
        set_control_words(active, "rx", ["0x00004004", "0x80400400", "0x80018018", "0x00000000"])
        set_control_words(active, "tx", ["0xC041C41C"])
        pass_cell = {
            "board_id": "S3-A",
            "cell": "early-r1",
            "disposition": "PASS_PREFIX_RESTORED",
            "post_result_samples": [{"descriptor_snapshots": {
                "completed_op652": completed,
                "active": no_active,
            }}],
        }
        timeout_cell = {
            "board_id": "S3-B",
            "cell": "head-r1",
            "disposition": "INCONCLUSIVE_RESTORED",
            "post_result_samples": [{"descriptor_snapshots": {
                "completed_op652": no_completed,
                "active": active,
            }}],
        }
        result = summary.summarize_descriptor_observations([pass_cell, timeout_cell])
        self.assertEqual(result["snapshot_metadata"]["completed_op652"]["valid_samples"], 1)
        self.assertEqual(result["snapshot_metadata"]["active"]["valid_samples"], 1)
        self.assertEqual(result["snapshot_metadata"]["active"]["active_transaction_true_samples"], 1)
        self.assertEqual(result["valid_list_observations"], 4)
        self.assertTrue(result["all_valid_lists_two_pass_equal"])
        self.assertEqual(result["per_cell"][0]["completed_op652_valid_samples"], 1)
        self.assertEqual(result["per_cell"][1]["active_snapshot_valid_samples"], 1)
        completed_pattern = result["control_word_patterns_by_disposition"]["PASS_PREFIX_RESTORED"]["completed_op652"]["rx"][0]
        self.assertEqual(completed_pattern["control_words"], ["0x00004004", "0x00400400", "0x40018018", "0x00000000"])
        self.assertEqual(completed_pattern["owner_sequence"], ["CPU", "CPU", "CPU", "CPU"])
        self.assertEqual(completed_pattern["suc_eof_indices"], [2])
        active_pattern = result["control_word_patterns_by_disposition"]["INCONCLUSIVE_RESTORED"]["active"]["rx"][0]
        self.assertEqual(active_pattern["control_words"], ["0x00004004", "0x80400400", "0x80018018", "0x00000000"])
        self.assertEqual(active_pattern["owner_sequence"], ["CPU", "DMA", "DMA", "CPU"])
        self.assertEqual(active_pattern["suc_eof_indices"], [])
        tx_active = result["control_word_patterns_by_disposition"]["INCONCLUSIVE_RESTORED"]["active"]["tx"][0]
        self.assertEqual(tx_active["owner_sequence"], ["DMA"])


if __name__ == "__main__":
    unittest.main()
