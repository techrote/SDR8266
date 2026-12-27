import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
RUNNER_PATH = ROOT / "specimens" / "s3-psram-probe" / "run_op651_prefix_crossover.py"
RUNNER_SPEC = importlib.util.spec_from_file_location("s3_v424_op651_runner", RUNNER_PATH)
RUNNER = importlib.util.module_from_spec(RUNNER_SPEC)
assert RUNNER_SPEC is not None and RUNNER_SPEC.loader is not None
RUNNER_SPEC.loader.exec_module(RUNNER)

HELPER_PATH = ROOT / "specimens" / "s3-psram-probe" / "op651_prefix_crossover.py"
HELPER_SPEC = importlib.util.spec_from_file_location("s3_v424_op651_helper", HELPER_PATH)
HELPER = importlib.util.module_from_spec(HELPER_SPEC)
assert HELPER_SPEC is not None and HELPER_SPEC.loader is not None
sys.modules[HELPER_SPEC.name] = HELPER
HELPER_SPEC.loader.exec_module(HELPER)


class Op652FixedTargetRunnerTests(unittest.TestCase):
    CELLS = ((5076, 1084, 0), (740, 1084, 4), (4424, 1085, 0), (84, 1085, 4))
    RAW_BASE = 0x3C030858

    def test_every_preregistered_tuple_projects_to_the_same_operation_652_target(self):
        layouts = []
        for shift, stride, rotation in self.CELLS:
            with self.subTest(shift=shift, stride=stride, rotation=rotation):
                base = self.RAW_BASE + shift
                layout = HELPER.layout_for_base(
                    base, shift, stride, rotation, 0, fixed_target=True
                )
                self.assertEqual(layout.op652_address, HELPER.FIXED_TARGET_ADDRESS)
                self.assertEqual(layout.op652_split.as_list(), [4, 1024, 24])
                self.assertEqual(layout.op651_split.as_list(), [0, 1024, 28] if stride == 1084 else [1, 1024, 27])
                layouts.append(layout)
        self.assertEqual(len({layout.op652_address for layout in layouts}), 1)

    def test_invalid_tuple_or_nonzero_bias_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "four preregistered"):
            HELPER.validate_cell(84, 1084, 0, 0, fixed_target=True)
        with self.assertRaisesRegex(ValueError, "bias zero"):
            HELPER.validate_cell(5076, 1084, 0, 1, fixed_target=True)

    def test_live_layout_requires_fixed_target_before_host_go_can_be_formed(self):
        shift, stride, rotation = self.CELLS[0]
        base = self.RAW_BASE + shift
        layout = HELPER.layout_for_base(base, shift, stride, rotation, 0, fixed_target=True)
        record = {
            "type": "op651_layout",
            "mapped_base_address": f"0x{base:08x}",
            "destination_base_shift_bytes": shift,
            "destination_stride_bytes": stride,
            "pre_boundary_rotation": rotation,
            "operation_651_bias_bytes": 0,
            "operation_651_address": f"0x{layout.op651_address:08x}",
            "operation_652_address": f"0x{layout.op652_address:08x}",
            "operation_651_rx_split": layout.op651_split.as_list(),
            "operation_652_rx_split": layout.op652_split.as_list(),
            "gap_before_operation_652_bytes": layout.gap_before_op652,
            "host_ack_required": True,
            "radio_initialized": False,
        }
        admitted = HELPER.validate_layout_event(
            record, shift=shift, stride=stride, pre_rotation=rotation,
            bias=0, fixed_target=True,
        )
        self.assertEqual(HELPER.expected_host_go_command(admitted),
                         f"OP651GO bias=0 base=0x{base:08x} op651=0x{layout.op651_address:08x} "
                         f"op652=0x{HELPER.FIXED_TARGET_ADDRESS:08x} split651=0/1024/28 "
                         "split652=4/1024/24 gap=32")

        moved = {**record, "mapped_base_address": f"0x{base + 32:08x}"}
        with self.assertRaisesRegex(ValueError, "moved from fixed target"):
            HELPER.validate_layout_event(
                moved, shift=shift, stride=stride, pre_rotation=rotation,
                bias=0, fixed_target=True,
            )

    def test_fixed_target_setup_requires_expanded_allocation_capacity(self):
        shift, stride, rotation = self.CELLS[0]
        base = self.RAW_BASE + shift
        setup = {
            "type": "setup",
            "mode": "frame_phasecycle_gap_source1_rotate8_destination",
            "trials": 2,
            "bytes": HELPER.PREFIX_OPERATION_COUNT * HELPER.FRAME_BYTES,
            "operations": HELPER.PREFIX_OPERATION_COUNT,
            "destination_bytes": 1_192_238,
            "destination_stride_bytes": stride,
            "destination_origin_mod32": 24,
            "destination_prefix_canary_bytes": 56,
            "destination_prefix_guard_bytes": 32,
            "destination_prefix_alignment_padding_bytes": 24,
            "destination_trailing_guard_bytes": 32,
            "destination_allocation_bytes": HELPER.FIXED_TARGET_CAPACITY_BYTES,
            "state_bytes": 1000,
            "source_period_bytes": HELPER.SOURCE_PERIOD,
            "frame_dma_install_us": 1,
            "frame_dma_backlog": 4,
            "batch_dma_install_us": 0,
            "internal_free_after_dma_install": 1000,
            "psram_largest_after_alloc": 2_000_000,
            "radio_initialized": False,
            "runtime_destination_stride_rotation_control": True,
            "destination_base_shift_bytes": shift,
            "trial0_destination_stride_bytes": 1084,
            "pre_boundary_destination_rotation": rotation,
            "post_reset_destination_rotation": 3,
            "post_reset_destination_rotation_start_operation": 655,
            "destination_rotation_scope": "runtime_pre_boundary_and_post_reset",
            "destination_allocation_capacity_bytes": HELPER.FIXED_TARGET_CAPACITY_BYTES,
            "mapped_trial_1_destination_base_address": f"0x{base:08x}",
            "mapped_trial_1_destination_base_phase_mod32": base % 32,
            "trial0_logical_destination_span_bytes": HELPER.FULL_FRAME_COUNT * 1084 + 908,
            "mapped_trial1_logical_destination_span_bytes": HELPER.FULL_FRAME_COUNT * stride + 908,
            "op651_prefix_crossover": True,
            "baseline_operations": HELPER.BASELINE_OPERATION_COUNT,
            "mapped_prefix_operations": HELPER.PREFIX_OPERATION_COUNT,
            "operation_651_bias_bytes": 0,
            "reset_events_planned": 0,
            "global_mapped_attempt_range": [1100, 1752],
            "next_boundary_start_attempt": 1755,
            "boundary_reached": False,
            "frame_dma_backlog": 4,
            "batch_dma_install_us": 0,
        }
        self.assertEqual(HELPER.validate_prefix_setup(
            setup, shift=shift, stride=stride, pre_rotation=rotation,
            bias=0, fixed_target=True,
        ), base)
        underallocated = {**setup, "destination_allocation_bytes": 1_192_443}
        with self.assertRaisesRegex(ValueError, "destination_allocation_bytes"):
            HELPER.validate_prefix_setup(
                underallocated, shift=shift, stride=stride, pre_rotation=rotation,
                bias=0, fixed_target=True,
            )

    def test_profile_selection_and_build_receipt_are_bound_to_v424_and_compile_definition(self):
        class Args:
            fixed_target_address = HELPER.FIXED_TARGET_ADDRESS
            image = None
            build_receipt = None

        with tempfile.TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            image = temp / "v424.bin"
            payload = b"radio-off fixed-target build fixture"
            image.write_bytes(payload)
            receipt = temp / "receipt.json"
            receipt.write_text(json.dumps({
                "profile": RUNNER.FIXED_TARGET_PROFILE,
                "artifact": image.name,
                "sha256": hashlib.sha256(payload).hexdigest().upper(),
                "target": "esp32s3",
                "radio_initialization": "absent",
                "psram_mode": "quad",
                "psram_clock_mhz": 40,
                "op651_prefix_crossover_control_instrumentation": True,
                "op651_prefix_crossover_compile_definition_verified": True,
                "op651_prefix_crossover_ack_polling_control_instrumentation": True,
                "op651_prefix_crossover_ack_polling_compile_definition_verified": True,
                "op651_fixed_target_crossover_control_instrumentation": True,
                "op651_fixed_target_crossover_compile_definition_verified": True,
                "runtime_stride_rotation_1084_1085_control_instrumentation": True,
                "transaction_geometry_instrumentation": True,
                "transaction_geometry_compile_definition_verified": True,
            }), encoding="utf-8")
            args = Args()
            args.image = image
            args.build_receipt = receipt
            self.assertEqual(RUNNER.selected_profile(args), (
                RUNNER.FIXED_TARGET_PROFILE, RUNNER.FIXED_TARGET_CAPS_TOKEN, True
            ))
            build, image_hash = RUNNER.validate_build(args)
            self.assertEqual(build["profile"], RUNNER.FIXED_TARGET_PROFILE)
            self.assertEqual(image_hash, hashlib.sha256(payload).hexdigest().upper())

            broken = json.loads(receipt.read_text(encoding="utf-8"))
            broken["op651_fixed_target_crossover_compile_definition_verified"] = False
            receipt.write_text(json.dumps(broken), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "exact verified radio-off"):
                RUNNER.validate_build(args)

    def test_unregistered_fixed_address_is_rejected(self):
        class Args:
            fixed_target_address = HELPER.FIXED_TARGET_ADDRESS + 32

        with self.assertRaisesRegex(ValueError, "only fixed operation-652 target"):
            RUNNER.selected_profile(Args())


if __name__ == "__main__":
    unittest.main()
