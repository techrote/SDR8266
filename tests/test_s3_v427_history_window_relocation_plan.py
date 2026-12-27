import importlib.util
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
PLAN_PATH = ROOT / "specimens" / "s3-psram-probe" / "plan_v427_history_window_relocation.py"
PLAN_SPEC = importlib.util.spec_from_file_location("s3_v427_history_window_plan", PLAN_PATH)
PLAN = importlib.util.module_from_spec(PLAN_SPEC)
assert PLAN_SPEC is not None and PLAN_SPEC.loader is not None
PLAN_SPEC.loader.exec_module(PLAN)


class V427HistoryWindowRelocationPlanTests(unittest.TestCase):
    def test_relocating_window_preserves_base_and_fixed_targets(self):
        summary = PLAN.build_plan()
        early = PLAN.addresses(PLAN.EARLY_FIRST_STEP)
        late = PLAN.addresses(PLAN.LATE_FIRST_STEP)
        self.assertEqual(early[0], late[0])
        self.assertEqual(early[651], late[651])
        self.assertEqual(early[652], late[652])
        self.assertEqual(early[651], PLAN.OP651_TARGET)
        self.assertEqual(early[652], PLAN.OP652_TARGET)
        self.assertEqual(summary["result"], "PASS_OFFLINE_ADDRESS_ORACLE")

    def test_only_the_intervening_address_history_moves(self):
        early = PLAN.addresses(PLAN.EARLY_FIRST_STEP)
        late = PLAN.addresses(PLAN.LATE_FIRST_STEP)
        differing = [i for i, pair in enumerate(zip(early, late)) if pair[0] != pair[1]]
        self.assertEqual(differing, list(range(109, 636)))
        self.assertEqual(early[108], late[108])
        self.assertEqual(early[636], late[636])
        self.assertEqual(early[651:], late[651:])

    def test_both_schedules_retain_safe_gaps_and_fit_existing_allocation(self):
        summary = PLAN.build_plan()
        for window in (PLAN.EARLY_FIRST_STEP, PLAN.LATE_FIRST_STEP):
            step_pitches = PLAN.pitches(window)[window:window + PLAN.BLOCK_STEPS]
            gaps = [pitch - PLAN.FRAME_BYTES for pitch in step_pitches]
            self.assertEqual(gaps.count(32), 8)
            self.assertEqual(gaps.count(33), 8)
        self.assertEqual(summary["allocation"]["required_allocation_bytes"], 1_197_394)
        self.assertEqual(summary["allocation"]["capacity_margin_bytes"], 38)
        self.assertEqual(summary["intervention"]["changed_destination_operation_indices"],
                         list(range(109, 636)))

    def test_final_transaction_split_and_gap_match_v426(self):
        summary = PLAN.build_plan()
        for cell in summary["cells"]:
            self.assertEqual(cell["operation_651_address"], "0x3c0de0c0")
            self.assertEqual(cell["operation_651_rx_split"], [0, 1024, 28])
            self.assertEqual(cell["operation_652_address"], "0x3c0de4fc")
            self.assertEqual(cell["operation_652_rx_split"], [4, 1024, 24])
            self.assertEqual(cell["gap_before_operation_652_bytes"], 32)


if __name__ == "__main__":
    unittest.main()
