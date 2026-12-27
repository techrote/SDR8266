"""Preregistered operation-651 one-byte crossover arithmetic."""

import importlib.util
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "specimens/s3-psram-probe/plan_v4201_op651_alignment_crossover.py"
SPEC = importlib.util.spec_from_file_location("op651_alignment_plan", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
PLAN = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PLAN)


class Op651AlignmentCrossoverPlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = PLAN.derive()

    def test_only_predecessor_moves_while_each_target_address_is_fixed(self):
        arms = {arm["cell"]: arm for arm in self.plan["arms"]}
        timeout = arms["timeout_anchor"]["intervention"]
        passed = arms["phase28_pass_control"]["intervention"]
        self.assertEqual(timeout["destination_address_bias_bytes"], -1)
        self.assertEqual(passed["destination_address_bias_bytes"], 1)
        self.assertEqual(timeout["target_operation_652"]["address"], "0x3C0DD17C")
        self.assertEqual(passed["target_operation_652"]["address"], "0x3C0DE4FC")
        self.assertTrue(timeout["target_operation_652"]["preserved"])
        self.assertTrue(passed["target_operation_652"]["preserved"])

    def test_predecessor_split_shapes_cross_without_transfer_overlap(self):
        arms = {arm["cell"]: arm for arm in self.plan["arms"]}
        timeout = arms["timeout_anchor"]["intervention"]
        passed = arms["phase28_pass_control"]["intervention"]
        self.assertEqual(timeout["before"]["rx_head_body_tail_bytes"], [0, 1024, 28])
        self.assertEqual(timeout["after"]["rx_head_body_tail_bytes"], [1, 1024, 27])
        self.assertEqual(passed["before"]["rx_head_body_tail_bytes"], [1, 1024, 27])
        self.assertEqual(passed["after"]["rx_head_body_tail_bytes"], [0, 1024, 28])
        for arm in arms.values():
            self.assertGreaterEqual(arm["intervention"]["intervening_gap_bytes"], 0)


if __name__ == "__main__":
    unittest.main()
