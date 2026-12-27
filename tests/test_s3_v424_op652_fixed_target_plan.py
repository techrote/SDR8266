import importlib.util
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
PLAN_PATH = ROOT / "specimens" / "s3-psram-probe" / "plan_v424_op652_fixed_target.py"
PLAN_SPEC = importlib.util.spec_from_file_location("s3_v424_fixed_target_plan", PLAN_PATH)
PLAN = importlib.util.module_from_spec(PLAN_SPEC)
assert PLAN_SPEC is not None and PLAN_SPEC.loader is not None
PLAN_SPEC.loader.exec_module(PLAN)


class Op652FixedTargetPlanTests(unittest.TestCase):
    def test_crosses_stride_and_rotation_at_one_target_geometry(self):
        plan = PLAN.build_plan()
        self.assertEqual(
            [(cell["stride"], cell["pre_boundary_rotation"]) for cell in plan["cells"]],
            [(1084, 0), (1084, 4), (1085, 0), (1085, 4)],
        )
        self.assertEqual(
            [cell["shift"] for cell in plan["cells"]],
            [5076, 740, 4424, 84],
        )
        self.assertEqual(
            {cell["operation_652_address"] for cell in plan["cells"]},
            {"0x3C0DE4FC"},
        )
        self.assertEqual(
            {(cell["operation_652_phase_mod32"],
              tuple(cell["operation_652_rx_split"])) for cell in plan["cells"]},
            {(28, (4, 1024, 24))},
        )

    def test_allocation_preserves_existing_offset_and_canary_margin(self):
        memory = PLAN.build_plan()["memory"]
        self.assertEqual(memory["required_post_canary_slack_bytes"], 5106)
        self.assertEqual(memory["required_capacity_bytes"], 1_197_432)
        self.assertEqual(memory["capacity_increase_bytes"], 4_989)
        self.assertEqual(memory["trailing_guard_bytes"], 32)

    def test_operation_651_shape_tracks_stride_at_fixed_target(self):
        cells = PLAN.build_plan()["cells"]
        self.assertEqual(cells[0]["operation_651_address"], cells[1]["operation_651_address"])
        self.assertEqual(cells[2]["operation_651_address"], cells[3]["operation_651_address"])
        self.assertEqual(cells[0]["operation_651_rx_split"], [0, 1024, 28])
        self.assertEqual(cells[2]["operation_651_rx_split"], [1, 1024, 27])


if __name__ == "__main__":
    unittest.main()
