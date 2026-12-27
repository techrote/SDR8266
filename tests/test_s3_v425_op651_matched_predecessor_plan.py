import importlib.util
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
PLAN_PATH = ROOT / "specimens" / "s3-psram-probe" / "plan_v425_op651_matched_predecessor.py"
PLAN_SPEC = importlib.util.spec_from_file_location("s3_v425_op651_matched_predecessor_plan", PLAN_PATH)
PLAN = importlib.util.module_from_spec(PLAN_SPEC)
assert PLAN_SPEC is not None and PLAN_SPEC.loader is not None
PLAN_SPEC.loader.exec_module(PLAN)


class Op651MatchedPredecessorPlanTests(unittest.TestCase):
    def test_all_cells_match_both_last_destinations_and_cache_geometry(self):
        plan = PLAN.build_plan()
        self.assertEqual(
            {(cell["stride"], cell["pre_boundary_rotation"]) for cell in plan["cells"]},
            {(1084, 0), (1084, 4), (1085, 0), (1085, 4)},
        )
        self.assertEqual(
            {cell["operation_651_address"] for cell in plan["cells"]},
            {"0x3C0DE0C0"},
        )
        self.assertEqual(
            {tuple(cell["operation_651_rx_split"]) for cell in plan["cells"]},
            {(0, 1024, 28)},
        )
        self.assertEqual(
            {cell["gap_before_operation_652_bytes"] for cell in plan["cells"]},
            {32},
        )
        self.assertEqual(
            {cell["operation_652_address"] for cell in plan["cells"]},
            {"0x3C0DE4FC"},
        )
        self.assertEqual(
            {tuple(cell["operation_652_rx_split"]) for cell in plan["cells"]},
            {(4, 1024, 24)},
        )

    def test_bias_is_specific_to_stride_and_capacity_covers_all_shifts(self):
        plan = PLAN.build_plan()
        self.assertEqual(
            {(cell["stride"], cell["operation_651_bias_bytes"]) for cell in plan["cells"]},
            {(1084, 0), (1085, 1)},
        )
        self.assertEqual(plan["memory"]["maximum_shift_bytes"], 5076)
        self.assertLessEqual(plan["memory"]["required_capacity_bytes"],
                             plan["memory"]["allocation_capacity_bytes"])


if __name__ == "__main__":
    unittest.main()
