import importlib.util
from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
RUNNER_PATH = ROOT / "specimens" / "s3-psram-probe" / "run_op651_prefix_crossover.py"
RUNNER_SPEC = importlib.util.spec_from_file_location("s3_v426_op651_runner", RUNNER_PATH)
RUNNER = importlib.util.module_from_spec(RUNNER_SPEC)
assert RUNNER_SPEC is not None and RUNNER_SPEC.loader is not None
RUNNER_SPEC.loader.exec_module(RUNNER)

HELPER_PATH = ROOT / "specimens" / "s3-psram-probe" / "op651_prefix_crossover.py"
HELPER_SPEC = importlib.util.spec_from_file_location("s3_v426_op651_helper", HELPER_PATH)
HELPER = importlib.util.module_from_spec(HELPER_SPEC)
assert HELPER_SPEC is not None and HELPER_SPEC.loader is not None
sys.modules[HELPER_SPEC.name] = HELPER
HELPER_SPEC.loader.exec_module(HELPER)

PLAN_PATH = ROOT / "specimens" / "s3-psram-probe" / "plan_v426_local_history_order.py"
PLAN_SPEC = importlib.util.spec_from_file_location("s3_v426_local_history_plan", PLAN_PATH)
PLAN = importlib.util.module_from_spec(PLAN_SPEC)
assert PLAN_SPEC is not None and PLAN_SPEC.loader is not None
PLAN_SPEC.loader.exec_module(PLAN)


class V426LocalHistoryOrderRunnerTests(unittest.TestCase):
    MAPPED_BASE = PLAN.RAW_BASE + 5068

    def test_both_runtime_orders_preserve_fixed_adjacent_targets(self):
        for order in ("grouped", "alternating"):
            with self.subTest(order=order):
                layout = HELPER.layout_for_base(
                    self.MAPPED_BASE, 5068, 1084, 0, 0,
                    fixed_target=True, history_order=order,
                )
                self.assertEqual(layout.history_order, order)
                self.assertEqual(layout.op651_address, PLAN.OP651_TARGET)
                self.assertEqual(layout.op652_address, PLAN.OP652_TARGET)
                self.assertEqual(layout.op651_split.as_list(), [0, 1024, 28])
                self.assertEqual(layout.op652_split.as_list(), [4, 1024, 24])
                self.assertEqual(layout.gap_before_op652, 32)
                self.assertEqual(
                    HELPER.expected_host_go_command(layout),
                    f"OP651GO history={order} bias=0 base=0x{self.MAPPED_BASE:08x} "
                    "op651=0x3c0de0c0 op652=0x3c0de4fc split651=0/1024/28 "
                    "split652=4/1024/24 gap=32",
                )

    def test_host_oracle_matches_all_653_local_destination_addresses(self):
        plan_grouped, plan_alternating = PLAN.addresses("grouped"), PLAN.addresses("alternating")
        for order, expected_addresses in (("grouped", plan_grouped),
                                         ("alternating", plan_alternating)):
            actual = [self.MAPPED_BASE + i * 1084 + HELPER._history_extra_before_slot(i, order)
                      for i in range(653)]
            self.assertEqual(actual, expected_addresses)
        differing = [i for i, pair in enumerate(zip(plan_grouped, plan_alternating))
                     if pair[0] != pair[1]]
        self.assertEqual(differing, list(range(622, 635)))

    def test_only_the_preregistered_v426_cell_is_accepted(self):
        for order in ("grouped", "alternating"):
            HELPER.validate_cell(5068, 1084, 0, 0, fixed_target=True,
                                 history_order=order)
        for values in ((5076, 1084, 0, 0), (5068, 1085, 0, 0),
                       (5068, 1084, 4, 0), (5068, 1084, 0, 1)):
            with self.subTest(values=values), self.assertRaises(ValueError):
                HELPER.validate_cell(*values, history_order="grouped")
        with self.assertRaisesRegex(ValueError, "grouped or alternating"):
            HELPER.validate_cell(5068, 1084, 0, 0, history_order="random")

    def test_live_layout_event_requires_history_mode_and_target_addresses(self):
        for order in ("grouped", "alternating"):
            layout = HELPER.layout_for_base(
                self.MAPPED_BASE, 5068, 1084, 0, 0,
                fixed_target=True, history_order=order,
            )
            record = {
                "type": "op651_layout",
                "mapped_base_address": f"0x{self.MAPPED_BASE:08x}",
                "destination_base_shift_bytes": 5068,
                "destination_stride_bytes": 1084,
                "pre_boundary_rotation": 0,
                "operation_651_bias_bytes": 0,
                "operation_651_address": f"0x{layout.op651_address:08x}",
                "operation_652_address": f"0x{layout.op652_address:08x}",
                "operation_651_rx_split": [0, 1024, 28],
                "operation_652_rx_split": [4, 1024, 24],
                "gap_before_operation_652_bytes": 32,
                "history_order": order,
                "host_ack_required": True,
                "radio_initialized": False,
            }
            HELPER.validate_layout_event(
                record, shift=5068, stride=1084, pre_rotation=0, bias=0,
                fixed_target=True, history_order=order,
            )
            record["history_order"] = "other"
            with self.assertRaisesRegex(ValueError, "history_order"):
                HELPER.validate_layout_event(
                    record, shift=5068, stride=1084, pre_rotation=0, bias=0,
                    fixed_target=True, history_order=order,
                )

    def test_v426_profile_is_distinct_and_requires_fixed_target(self):
        class Args:
            fixed_target_address = HELPER.FIXED_TARGET_ADDRESS
            matched_predecessor = False
            local_history_order = "grouped"

        self.assertEqual(RUNNER.selected_profile(Args()), (
            RUNNER.LOCAL_HISTORY_ORDER_PROFILE,
            RUNNER.LOCAL_HISTORY_ORDER_CAPS_TOKEN,
            True,
        ))
        Args.fixed_target_address = None
        with self.assertRaisesRegex(ValueError, "requires the fixed operation-652 target"):
            RUNNER.selected_profile(Args())
        Args.fixed_target_address = HELPER.FIXED_TARGET_ADDRESS
        Args.matched_predecessor = True
        with self.assertRaisesRegex(ValueError, "distinct from matched-predecessor"):
            RUNNER.selected_profile(Args())


if __name__ == "__main__":
    unittest.main()
