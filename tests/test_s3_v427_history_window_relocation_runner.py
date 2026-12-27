import importlib.util
from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
RUNNER_PATH = ROOT / "specimens" / "s3-psram-probe" / "run_op651_prefix_crossover.py"
RUNNER_SPEC = importlib.util.spec_from_file_location("s3_v427_history_window_runner", RUNNER_PATH)
RUNNER = importlib.util.module_from_spec(RUNNER_SPEC)
assert RUNNER_SPEC is not None and RUNNER_SPEC.loader is not None
RUNNER_SPEC.loader.exec_module(RUNNER)

HELPER_PATH = ROOT / "specimens" / "s3-psram-probe" / "op651_prefix_crossover.py"
HELPER_SPEC = importlib.util.spec_from_file_location("s3_v427_history_window_helper", HELPER_PATH)
HELPER = importlib.util.module_from_spec(HELPER_SPEC)
assert HELPER_SPEC is not None and HELPER_SPEC.loader is not None
sys.modules[HELPER_SPEC.name] = HELPER
HELPER_SPEC.loader.exec_module(HELPER)

PLAN_PATH = ROOT / "specimens" / "s3-psram-probe" / "plan_v427_history_window_relocation.py"
PLAN_SPEC = importlib.util.spec_from_file_location("s3_v427_history_window_plan", PLAN_PATH)
PLAN = importlib.util.module_from_spec(PLAN_SPEC)
assert PLAN_SPEC is not None and PLAN_SPEC.loader is not None
PLAN_SPEC.loader.exec_module(PLAN)


class V427HistoryWindowRelocationRunnerTests(unittest.TestCase):
    MAPPED_BASE = PLAN.addresses(PLAN.EARLY_FIRST_STEP)[0]

    def test_early_and_late_match_the_independent_address_oracle(self):
        early = PLAN.addresses(PLAN.EARLY_FIRST_STEP)
        late = PLAN.addresses(PLAN.LATE_FIRST_STEP)
        for name, expected in (("early", early), ("late", late)):
            with self.subTest(name=name):
                actual = [self.MAPPED_BASE + i * 1084 + HELPER._history_extra_before_slot(i, name)
                          for i in range(653)]
                self.assertEqual(actual, expected)
                layout = HELPER.layout_for_base(
                    self.MAPPED_BASE, 5068, 1084, 0, 0,
                    fixed_target=True, history_order=name,
                )
                self.assertEqual(layout.op651_address, PLAN.OP651_TARGET)
                self.assertEqual(layout.op652_address, PLAN.OP652_TARGET)
                self.assertEqual(layout.op651_split.as_list(), [0, 1024, 28])
                self.assertEqual(layout.op652_split.as_list(), [4, 1024, 24])
                self.assertEqual(layout.gap_before_op652, 32)
                self.assertIn(f"history={name}", HELPER.expected_host_go_command(layout))
                predicted, command = RUNNER.predicted_host_go_from_setup(
                    self.MAPPED_BASE, shift=5068, stride=1084,
                    pre_rotation=0, bias=0, fixed_target=True,
                    history_order=name,
                )
                self.assertEqual(predicted.op651_address, layout.op651_address)
                self.assertEqual(predicted.op652_address, layout.op652_address)
                self.assertEqual(predicted.history_order, layout.history_order)
                self.assertEqual(command, HELPER.expected_host_go_command(layout))

    def test_different_history_interval_is_explicit(self):
        early = PLAN.addresses(PLAN.EARLY_FIRST_STEP)
        late = PLAN.addresses(PLAN.LATE_FIRST_STEP)
        differing = [i for i, pair in enumerate(zip(early, late)) if pair[0] != pair[1]]
        self.assertEqual(differing, list(range(109, 636)))
        self.assertEqual(early[0], late[0])
        self.assertEqual(early[636:], late[636:])

    def test_v427_requires_fixed_target_and_selects_a_distinct_profile(self):
        class Args:
            fixed_target_address = HELPER.FIXED_TARGET_ADDRESS
            matched_predecessor = False
            local_history_order = None
            history_window = "early"

        self.assertEqual(RUNNER.selected_profile(Args()), (
            RUNNER.HISTORY_WINDOW_RELOCATION_PROFILE,
            RUNNER.HISTORY_WINDOW_RELOCATION_CAPS_TOKEN,
            True,
        ))
        Args.fixed_target_address = None
        with self.assertRaisesRegex(ValueError, "requires the fixed operation-652 target"):
            RUNNER.selected_profile(Args())
        Args.fixed_target_address = HELPER.FIXED_TARGET_ADDRESS
        Args.matched_predecessor = True
        with self.assertRaisesRegex(ValueError, "distinct from matched-predecessor"):
            RUNNER.selected_profile(Args())

    def test_only_the_preregistered_schedule_and_fixed_tuple_are_accepted(self):
        for mode in ("early", "late"):
            HELPER.validate_cell(5068, 1084, 0, 0, fixed_target=True, history_order=mode)
        for values in ((5076, 1084, 0, 0), (5068, 1085, 0, 0),
                       (5068, 1084, 4, 0), (5068, 1084, 0, 1)):
            with self.subTest(values=values), self.assertRaises(ValueError):
                HELPER.validate_cell(*values, history_order="early")


if __name__ == "__main__":
    unittest.main()
