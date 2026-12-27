import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "specimens" / "s3-psram-probe"))

from op651_prefix_crossover import (
    ALLOWED_TUPLES,
    BASELINE_OPERATION_COUNT,
    PREFIX_OPERATION_COUNT,
    expected_baseline_crc32,
    expected_host_go_command,
    expected_prefix_crc32,
    layout_for_base,
    split_geometry,
    validate_host_ack_event,
    validate_layout_event,
    validate_prefix_baseline_trial,
    validate_prefix_setup,
    verify_prefix_trial,
)


class Op651PrefixCrossoverTests(unittest.TestCase):
    BASE = 0x3C0308AC

    def test_registered_biases_cross_predecessor_split_and_preserve_targets(self):
        timeout_control = layout_for_base(self.BASE, 84, 1084, 0, 0)
        timeout_cross = layout_for_base(self.BASE, 84, 1084, 0, -1)
        passing_control = layout_for_base(self.BASE, 84, 1085, 4, 0)
        passing_cross = layout_for_base(self.BASE, 84, 1085, 4, 1)

        self.assertEqual(timeout_control.op651_address, 0x3C0DCD40)
        self.assertEqual(timeout_cross.op651_split.as_list(), [1, 1024, 27])
        self.assertEqual(timeout_cross.op652_address, timeout_control.op652_address)
        self.assertEqual(timeout_cross.gap_before_op652, 33)
        self.assertEqual(passing_control.op651_address, 0x3C0DE0BF)
        self.assertEqual(passing_cross.op651_split.as_list(), [0, 1024, 28])
        self.assertEqual(passing_cross.op652_address, passing_control.op652_address)
        self.assertEqual(passing_cross.gap_before_op652, 32)

    def test_only_two_exact_cells_and_biases_are_admitted(self):
        self.assertEqual(ALLOWED_TUPLES, {(84, 1084, 0), (84, 1085, 4)})
        for values in ((87, 1084, 0, 0), (84, 1084, 4, 0), (84, 1084, 0, 1),
                       (84, 1085, 4, -1), (84, 1085, 3, 0)):
            with self.subTest(values=values), self.assertRaises(ValueError):
                layout_for_base(self.BASE, *values)

    def test_split_helper_handles_aligned_and_unaligned_addresses(self):
        self.assertEqual(split_geometry(0x1000).as_list(), [0, 1024, 28])
        self.assertEqual(split_geometry(0x101F).as_list(), [1, 1024, 27])
        self.assertEqual(split_geometry(0x101C).as_list(), [4, 1024, 24])

    def test_host_go_command_binds_base_targets_splits_and_gap(self):
        layout = layout_for_base(self.BASE, 84, 1084, 0, -1)
        self.assertEqual(
            expected_host_go_command(layout),
            "OP651GO bias=-1 base=0x3c0308ac op651=0x3c0dcd3f op652=0x3c0dd17c "
            "split651=1/1024/27 split652=4/1024/24 gap=33",
        )

    def test_device_layout_must_match_before_host_ack(self):
        layout = layout_for_base(self.BASE, 84, 1084, 0, -1)
        record = {
            "type": "op651_layout",
            "mapped_base_address": f"0x{self.BASE:08x}",
            "destination_base_shift_bytes": 84,
            "destination_stride_bytes": 1084,
            "pre_boundary_rotation": 0,
            "operation_651_bias_bytes": -1,
            "operation_651_address": f"0x{layout.op651_address:08x}",
            "operation_652_address": f"0x{layout.op652_address:08x}",
            "operation_651_rx_split": [1, 1024, 27],
            "operation_652_rx_split": [4, 1024, 24],
            "gap_before_operation_652_bytes": 33,
            "host_ack_required": True,
            "radio_initialized": False,
        }
        self.assertEqual(validate_layout_event(record, shift=84, stride=1084,
                                               pre_rotation=0, bias=-1), layout)
        record["operation_652_address"] = "0x3c0dd17d"
        with self.assertRaises(ValueError):
            validate_layout_event(record, shift=84, stride=1084, pre_rotation=0, bias=-1)

    def test_setup_is_a_653_copy_gate_before_boundary_reset(self):
        record = {
            "type": "setup", "mode": "frame_phasecycle_gap_source1_rotate8_destination",
            "trials": 2, "bytes": PREFIX_OPERATION_COUNT * 1052,
            "operations": PREFIX_OPERATION_COUNT, "destination_bytes": 1_192_238,
            "destination_stride_bytes": 1084, "destination_origin_mod32": 24,
            "destination_prefix_canary_bytes": 56, "destination_prefix_guard_bytes": 32,
            "destination_prefix_alignment_padding_bytes": 24,
            "destination_trailing_guard_bytes": 32, "destination_allocation_bytes": 1_192_443,
            "source_period_bytes": 67_328, "radio_initialized": False,
            "runtime_destination_stride_rotation_control": True,
            "destination_base_shift_bytes": 84, "trial0_destination_stride_bytes": 1084,
            "pre_boundary_destination_rotation": 0, "post_reset_destination_rotation": 3,
            "post_reset_destination_rotation_start_operation": 655,
            "destination_rotation_scope": "runtime_pre_boundary_and_post_reset",
            "destination_allocation_capacity_bytes": 1_192_443,
            "trial0_logical_destination_span_bytes": 1098 * 1084 + 908,
            "mapped_trial1_logical_destination_span_bytes": 1098 * 1084 + 908,
            "op651_prefix_crossover": True, "baseline_operations": 1099,
            "mapped_prefix_operations": 653, "operation_651_bias_bytes": -1,
            "reset_events_planned": 0, "global_mapped_attempt_range": [1100, 1752],
            "next_boundary_start_attempt": 1755, "boundary_reached": False,
            "frame_dma_backlog": 4, "batch_dma_install_us": 0,
            "state_bytes": 6000, "frame_dma_install_us": 180,
            "internal_free_after_dma_install": 100_000, "psram_largest_after_alloc": 500_000,
            "mapped_trial_1_destination_base_address": "0x3c0308ac",
            "mapped_trial_1_destination_base_phase_mod32": 12,
        }
        self.assertEqual(validate_prefix_setup(record, shift=84, stride=1084,
                                               pre_rotation=0, bias=-1), 0x3C0308AC)
        record["reset_events_planned"] = 2
        with self.assertRaises(ValueError):
            validate_prefix_setup(record, shift=84, stride=1084,
                                  pre_rotation=0, bias=-1)

    def test_baseline_and_device_ack_are_independently_bound(self):
        baseline_crc = expected_baseline_crc32()
        record = {
            "type": "trial", "trial": 0, "result": "PASS", "operations": 1099,
            "dma_operations": 1099, "bytes": 1098 * 1052 + 908,
            "destination_stride_bytes": 1084, "destination_rotation_before_boundary": 0,
            "destination_base_shift_bytes": 0, "data_errors": 0, "guards_ok": True,
            "application_callbacks": BASELINE_OPERATION_COUNT, "semaphore_give_failures": 0,
            "radio_initialized": False, "expected_crc32": baseline_crc,
            "actual_crc32": baseline_crc,
        }
        validate_prefix_baseline_trial(record)
        command = "OP651GO bias=-1 base=0x3c0308ac op651=0x3c0dcd3f op652=0x3c0dd17c split651=1/1024/27 split652=4/1024/24 gap=33"
        validate_host_ack_event({"type": "op651_ack", "command": command,
                                 "verified": True, "radio_initialized": False}, command)

    def test_prefix_disposition_checks_653_copies_without_full_epoch_promotion(self):
        crc = expected_prefix_crc32()
        self.assertEqual(len(crc), 8)
        record = {
            "type": "trial", "trial": 1, "result": "PASS",
            "operations": PREFIX_OPERATION_COUNT, "dma_operations": PREFIX_OPERATION_COUNT,
            "bytes": PREFIX_OPERATION_COUNT * 1052, "verified_prefix": True,
            "verified_through_operation_index": 652, "complete_mapped_epoch": False,
            "operation_651_bias_bytes": -1, "destination_stride_bytes": 1084,
            "destination_base_shift_bytes": 84, "destination_rotation_before_boundary": 0,
            "planned_destination_rotation_after_boundary": 3,
            "destination_mapping": "runtime_op651_one_byte_crossover_verified_prefix",
            "expected_crc32": crc, "actual_crc32": crc, "data_errors": 0,
            "guards_ok": True, "prefix_canary_errors": 0, "trailing_canary_errors": 0,
            "application_callbacks": 1099 + PREFIX_OPERATION_COUNT, "semaphore_give_failures": 0,
            "boundary_reached": False, "boundary_reset_calls": 0, "boundary_canary_count": 0,
            "radio_initialized": False,
        }
        verify_prefix_trial(record, shift=84, stride=1084, pre_rotation=0, bias=-1)
        record["complete_mapped_epoch"] = True
        with self.assertRaises(ValueError):
            verify_prefix_trial(record, shift=84, stride=1084, pre_rotation=0, bias=-1)


if __name__ == "__main__":
    unittest.main()
