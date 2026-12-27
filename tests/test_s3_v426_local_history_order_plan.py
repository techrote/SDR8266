import importlib.util
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
PLAN_PATH = ROOT / "specimens" / "s3-psram-probe" / "plan_v426_local_history_order.py"
SPEC = importlib.util.spec_from_file_location("s3_v426_local_history_order_plan", PLAN_PATH)
PLAN = importlib.util.module_from_spec(SPEC)
assert SPEC is not None and SPEC.loader is not None
SPEC.loader.exec_module(PLAN)


class V426LocalHistoryOrderPlanTests(unittest.TestCase):
    def test_patterns_have_equal_totals_and_only_change_the_window_interior(self):
        summary = PLAN.build_plan()
        grouped = PLAN.addresses("grouped")
        alternating = PLAN.addresses("alternating")
        differing = [i for i, pair in enumerate(zip(grouped, alternating)) if pair[0] != pair[1]]
        self.assertEqual(differing, list(range(622, 635)))
        self.assertEqual(grouped[620], alternating[620])
        self.assertEqual(grouped[636], alternating[636])
        self.assertEqual(grouped[651], alternating[651])
        self.assertEqual(grouped[652], alternating[652])
        self.assertEqual(grouped[651], PLAN.OP651_TARGET)
        self.assertEqual(grouped[652], PLAN.OP652_TARGET)
        self.assertEqual(summary["result"], "PASS_OFFLINE_ADDRESS_ORACLE")

    def test_every_step_keeps_32_or_33_byte_gaps_and_fits_allocation(self):
        summary = PLAN.build_plan()
        for cell in summary["cells"]:
            gaps = [stride - PLAN.FRAME_BYTES for stride in cell["window_steps"]]
            self.assertEqual(gaps.count(32), 8)
            self.assertEqual(gaps.count(33), 8)
            self.assertLessEqual(cell["maximum_prefix_end_offset_bytes"], PLAN.ALLOCATED_SPAN_BYTES)
        self.assertEqual(summary["allocation"]["required_allocation_bytes"], 1_197_394)
        self.assertEqual(summary["allocation"]["capacity_margin_bytes"], 38)

    def test_target_geometry_and_rx_split_are_unchanged(self):
        summary = PLAN.build_plan()
        for cell in summary["cells"]:
            self.assertEqual(cell["operation_651_address"], "0x3c0de0c0")
            self.assertEqual(cell["operation_651_rx_split"], [0, 1024, 28])
            self.assertEqual(cell["operation_652_address"], "0x3c0de4fc")
            self.assertEqual(cell["operation_652_rx_split"], [4, 1024, 24])
            self.assertEqual(cell["gap_before_operation_652_bytes"], 32)


if __name__ == "__main__":
    unittest.main()
