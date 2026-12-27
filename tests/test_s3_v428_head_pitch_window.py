import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "specimens" / "s3-psram-probe"))


def load_module(name: str, relative_path: str):
    path = ROOT / relative_path
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


PLAN = load_module(
    "s3_v428_head_pitch_window_plan",
    "specimens/s3-psram-probe/plan_v428_head_pitch_window.py",
)
PLAN429 = load_module(
    "s3_v429_runtime_history_window_plan",
    "specimens/s3-psram-probe/plan_v429_runtime_history_window.py",
)
HELPER = load_module(
    "s3_v428_head_pitch_window_helper",
    "specimens/s3-psram-probe/op651_prefix_crossover.py",
)
RUNNER = load_module(
    "s3_v428_head_pitch_window_runner",
    "specimens/s3-psram-probe/run_op651_prefix_crossover.py",
)


class V428HeadPitchWindowTests(unittest.TestCase):
    def test_offline_oracle_preserves_pitch_counts_capacity_and_targets(self):
        plan = PLAN.build_plan()
        cell = plan["cell"]
        self.assertEqual(plan["result"], "PASS_OFFLINE_ADDRESS_ORACLE")
        self.assertEqual(plan["intervention"]["selected_window_step_range"], [0, 15])
        self.assertEqual(plan["intervention"]["selected_window_steps"].count(1084), 8)
        self.assertEqual(plan["intervention"]["selected_window_steps"].count(1085), 8)
        self.assertEqual(cell["mapped_base_address"], "0x3c031c24")
        self.assertEqual(cell["selected_operation_addresses"]["651"], "0x3c0de0c0")
        self.assertEqual(cell["selected_operation_addresses"]["652"], "0x3c0de4fc")
        self.assertEqual(cell["operation_651_rx_split"], [0, 1024, 28])
        self.assertEqual(cell["operation_652_rx_split"], [4, 1024, 24])
        self.assertEqual(cell["gap_before_operation_652_bytes"], 32)
        self.assertEqual(plan["allocation"]["capacity_margin_bytes"], 38)

    def test_head_address_divergence_is_confined_to_preregistered_intervals(self):
        plan = PLAN.build_plan()
        comparisons = plan["historical_address_comparisons"]
        self.assertEqual(comparisons["head_vs_v4_27_early_changed_operations"], list(range(9, 116)))
        self.assertEqual(comparisons["head_vs_v4_27_late_changed_operations"], list(range(9, 636)))
        head = PLAN.addresses(PLAN.HEAD_FIRST_STEP)
        early = PLAN.addresses(PLAN.V427_EARLY_FIRST_STEP)
        late = PLAN.addresses(PLAN.V427_LATE_FIRST_STEP)
        self.assertEqual(head[0], early[0])
        self.assertEqual(head[651:], early[651:])
        self.assertEqual(head[636:], late[636:])

    def test_independent_host_oracle_models_head_layout_and_go_line(self):
        mapped_base = PLAN.addresses(PLAN.HEAD_FIRST_STEP)[0]
        actual = [mapped_base + slot * 1084 + HELPER._history_extra_before_slot(slot, "head")
                  for slot in range(653)]
        self.assertEqual(actual, PLAN.addresses(PLAN.HEAD_FIRST_STEP))
        HELPER.validate_cell(5068, 1084, 0, 0, fixed_target=True, history_order="head")
        layout = HELPER.layout_for_base(
            mapped_base, 5068, 1084, 0, 0,
            fixed_target=True, history_order="head",
        )
        self.assertEqual(layout.op651_address, PLAN.OP651_TARGET)
        self.assertEqual(layout.op652_address, PLAN.OP652_TARGET)
        self.assertEqual(layout.op651_split.as_list(), [0, 1024, 28])
        self.assertEqual(layout.op652_split.as_list(), [4, 1024, 24])
        self.assertIn("history=head", HELPER.expected_host_go_command(layout))
        event = {
            "type": "op651_layout",
            "mapped_base_address": f"0x{mapped_base:08x}",
            "destination_base_shift_bytes": 5068,
            "destination_stride_bytes": 1084,
            "pre_boundary_rotation": 0,
            "operation_651_bias_bytes": 0,
            "operation_651_address": f"0x{layout.op651_address:08x}",
            "operation_652_address": f"0x{layout.op652_address:08x}",
            "operation_651_rx_split": [0, 1024, 28],
            "operation_652_rx_split": [4, 1024, 24],
            "gap_before_operation_652_bytes": 32,
            "host_ack_required": True,
            "radio_initialized": False,
            "history_order": "head",
        }
        HELPER.validate_layout_event(
            event, shift=5068, stride=1084, pre_rotation=0, bias=0,
            fixed_target=True, history_order="head",
        )

    def test_runner_selects_distinct_v428_profile_and_requires_fixed_target(self):
        class Args:
            fixed_target_address = HELPER.FIXED_TARGET_ADDRESS
            matched_predecessor = False
            local_history_order = None
            history_window = "head"

        self.assertEqual(RUNNER.selected_profile(Args()), (
            RUNNER.HEAD_PITCH_WINDOW_PROFILE,
            RUNNER.HEAD_PITCH_WINDOW_CAPS_TOKEN,
            True,
        ))
        Args.fixed_target_address = None
        with self.assertRaisesRegex(ValueError, "fixed operation-652 target"):
            RUNNER.selected_profile(Args())

    def test_runner_reports_head_and_relocation_control_flags_separately(self):
        class Args:
            history_window = "head"

        self.assertEqual(RUNNER.history_control_flags(Args()), {
            "history_window_relocation_control": False,
            "head_pitch_window_control": True,
            "runtime_history_window_crossover_control": False,
        })
        Args.history_window = "early"
        self.assertEqual(RUNNER.history_control_flags(Args()), {
            "history_window_relocation_control": True,
            "head_pitch_window_control": False,
            "runtime_history_window_crossover_control": False,
        })

    def test_v429_runner_selects_one_image_for_all_three_history_modes(self):
        class Args:
            fixed_target_address = HELPER.FIXED_TARGET_ADDRESS
            matched_predecessor = False
            local_history_order = None
            history_window = "early"
            runtime_history_window_crossover = True

        self.assertEqual(RUNNER.selected_profile(Args()), (
            RUNNER.RUNTIME_HISTORY_WINDOW_CROSSOVER_PROFILE,
            RUNNER.RUNTIME_HISTORY_WINDOW_CROSSOVER_CAPS_TOKEN,
            True,
        ))
        self.assertEqual(RUNNER.history_control_flags(Args()), {
            "history_window_relocation_control": False,
            "head_pitch_window_control": False,
            "runtime_history_window_crossover_control": True,
        })
        Args.history_window = None
        with self.assertRaisesRegex(ValueError, "requires head, early, or late"):
            RUNNER.selected_profile(Args())

    def test_v429_same_image_plan_preserves_endpoints_and_counterbalances_modes(self):
        plan = PLAN429.build_plan()
        self.assertEqual(plan["result"], "PASS_OFFLINE_RUNTIME_HISTORY_ORACLE")
        self.assertEqual(plan["common_mapping"]["operation_651_address"], "0x3c0de0c0")
        self.assertEqual(plan["common_mapping"]["operation_652_address"], "0x3c0de4fc")
        self.assertEqual(plan["common_mapping"]["destination_capacity_margin_bytes"], 38)
        self.assertEqual(plan["address_history_differences"]["head_vs_early"], list(range(9, 116)))
        self.assertEqual(plan["address_history_differences"]["head_vs_late"], list(range(9, 636)))
        self.assertEqual(plan["address_history_differences"]["early_vs_late"], list(range(109, 636)))
        for board, order in plan["counterbalanced_execution_order"].items():
            self.assertEqual(len(order), 6)
            self.assertEqual({mode: order.count(mode) for mode in ("head", "early", "late")},
                             {"head": 2, "early": 2, "late": 2})

    def test_runner_requires_exact_v428_build_receipt_fields(self):
        class Args:
            fixed_target_address = HELPER.FIXED_TARGET_ADDRESS
            matched_predecessor = False
            local_history_order = None
            history_window = "head"

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            image = root / "head.bin"
            image.write_bytes(b"radio-off-v428-image")
            receipt = root / "build.json"
            fields = {
                "profile": RUNNER.HEAD_PITCH_WINDOW_PROFILE,
                "artifact": image.name,
                "sha256": hashlib.sha256(image.read_bytes()).hexdigest().upper(),
                "target": "esp32s3",
                "radio_initialization": "absent",
                "psram_mode": "quad",
                "psram_clock_mhz": 40,
                "op651_prefix_crossover_control_instrumentation": True,
                "op651_prefix_crossover_compile_definition_verified": True,
                "op651_prefix_crossover_ack_polling_control_instrumentation": True,
                "op651_prefix_crossover_ack_polling_compile_definition_verified": True,
                "runtime_stride_rotation_1084_1085_control_instrumentation": True,
                "transaction_geometry_instrumentation": True,
                "transaction_geometry_compile_definition_verified": True,
                "op651_fixed_target_crossover_control_instrumentation": True,
                "op651_fixed_target_crossover_compile_definition_verified": True,
                "op651_head_pitch_window_control_instrumentation": True,
                "op651_head_pitch_window_compile_definition_verified": True,
            }
            receipt.write_text(json.dumps(fields), encoding="utf-8")
            args = Args()
            args.image = image
            args.build_receipt = receipt
            _, digest = RUNNER.validate_build(args)
            self.assertEqual(digest, fields["sha256"])

            fields["op651_head_pitch_window_compile_definition_verified"] = False
            receipt.write_text(json.dumps(fields), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "exact verified radio-off"):
                RUNNER.validate_build(args)

    def test_runner_requires_exact_v429_runtime_window_build_fields(self):
        class Args:
            fixed_target_address = HELPER.FIXED_TARGET_ADDRESS
            matched_predecessor = False
            local_history_order = None
            history_window = "early"
            runtime_history_window_crossover = True

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            image = root / "runtime.bin"
            image.write_bytes(b"radio-off-v429-image")
            receipt = root / "build.json"
            fields = {
                "profile": RUNNER.RUNTIME_HISTORY_WINDOW_CROSSOVER_PROFILE,
                "artifact": image.name,
                "sha256": hashlib.sha256(image.read_bytes()).hexdigest().upper(),
                "target": "esp32s3",
                "radio_initialization": "absent",
                "psram_mode": "quad",
                "psram_clock_mhz": 40,
                "op651_prefix_crossover_control_instrumentation": True,
                "op651_prefix_crossover_compile_definition_verified": True,
                "op651_prefix_crossover_ack_polling_control_instrumentation": True,
                "op651_prefix_crossover_ack_polling_compile_definition_verified": True,
                "runtime_stride_rotation_1084_1085_control_instrumentation": True,
                "transaction_geometry_instrumentation": True,
                "transaction_geometry_compile_definition_verified": True,
                "op651_fixed_target_crossover_control_instrumentation": True,
                "op651_fixed_target_crossover_compile_definition_verified": True,
                "op651_history_window_relocation_control_instrumentation": True,
                "op651_history_window_relocation_compile_definition_verified": True,
                "op651_runtime_history_window_crossover_control_instrumentation": True,
                "op651_runtime_history_window_crossover_compile_definition_verified": True,
            }
            receipt.write_text(json.dumps(fields), encoding="utf-8")
            args = Args()
            args.image = image
            args.build_receipt = receipt
            _, digest = RUNNER.validate_build(args)
            self.assertEqual(digest, fields["sha256"])

            fields["op651_runtime_history_window_crossover_compile_definition_verified"] = False
            receipt.write_text(json.dumps(fields), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "exact verified radio-off"):
                RUNNER.validate_build(args)


if __name__ == "__main__":
    unittest.main()
