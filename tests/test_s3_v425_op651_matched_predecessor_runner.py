import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
RUNNER_PATH = ROOT / "specimens" / "s3-psram-probe" / "run_op651_prefix_crossover.py"
RUNNER_SPEC = importlib.util.spec_from_file_location("s3_v425_op651_runner", RUNNER_PATH)
RUNNER = importlib.util.module_from_spec(RUNNER_SPEC)
assert RUNNER_SPEC is not None and RUNNER_SPEC.loader is not None
RUNNER_SPEC.loader.exec_module(RUNNER)

HELPER_PATH = ROOT / "specimens" / "s3-psram-probe" / "op651_prefix_crossover.py"
HELPER_SPEC = importlib.util.spec_from_file_location("s3_v425_op651_helper", HELPER_PATH)
HELPER = importlib.util.module_from_spec(HELPER_SPEC)
assert HELPER_SPEC is not None and HELPER_SPEC.loader is not None
sys.modules[HELPER_SPEC.name] = HELPER
HELPER_SPEC.loader.exec_module(HELPER)


class Op651MatchedPredecessorRunnerTests(unittest.TestCase):
    CELLS = ((5076, 1084, 0, 0), (740, 1084, 4, 0),
             (4424, 1085, 0, 1), (84, 1085, 4, 1))
    RAW_BASE = 0x3C030858

    def test_four_registered_tuples_match_both_adjacent_destinations(self):
        for shift, stride, rotation, bias in self.CELLS:
            with self.subTest(stride=stride, rotation=rotation):
                base = self.RAW_BASE + shift
                layout = HELPER.layout_for_base(
                    base, shift, stride, rotation, bias,
                    fixed_target=True, matched_predecessor=True
                )
                self.assertEqual(layout.op651_address, 0x3C0DE0C0)
                self.assertEqual(layout.op651_split.as_list(), [0, 1024, 28])
                self.assertEqual(layout.gap_before_op652, 32)
                self.assertEqual(layout.op652_address, 0x3C0DE4FC)
                self.assertEqual(layout.op652_split.as_list(), [4, 1024, 24])

    def test_only_registered_bias_and_tuple_pairs_are_accepted(self):
        with self.assertRaisesRegex(ValueError, "four preregistered tuples"):
            HELPER.validate_cell(4424, 1085, 0, 0, matched_predecessor=True)
        with self.assertRaisesRegex(ValueError, "four preregistered tuples"):
            HELPER.validate_cell(5076, 1084, 0, 1, matched_predecessor=True)
        with self.assertRaisesRegex(ValueError, "explicit fixed operation-652"):
            RUNNER.selected_profile(type("Args", (), {"matched_predecessor": True,
                                                       "fixed_target_address": None})())

    def test_profile_and_build_receipt_require_v425_compile_definition(self):
        class Args:
            fixed_target_address = HELPER.FIXED_TARGET_ADDRESS
            matched_predecessor = True
            image = None
            build_receipt = None

        self.assertEqual(RUNNER.selected_profile(Args()), (
            RUNNER.MATCHED_PREDECESSOR_PROFILE,
            RUNNER.MATCHED_PREDECESSOR_CAPS_TOKEN,
            True,
        ))
        with tempfile.TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            image = temp / "v425.bin"
            payload = b"radio-off matched-predecessor profile fixture"
            image.write_bytes(payload)
            receipt = temp / "receipt.json"
            record = {
                "profile": RUNNER.MATCHED_PREDECESSOR_PROFILE,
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
                "op651_matched_predecessor_crossover_control_instrumentation": True,
                "op651_matched_predecessor_crossover_compile_definition_verified": True,
                "runtime_stride_rotation_1084_1085_control_instrumentation": True,
                "transaction_geometry_instrumentation": True,
                "transaction_geometry_compile_definition_verified": True,
            }
            receipt.write_text(json.dumps(record), encoding="utf-8")
            args = Args()
            args.image = image
            args.build_receipt = receipt
            _, image_hash = RUNNER.validate_build(args)
            self.assertEqual(image_hash, hashlib.sha256(payload).hexdigest().upper())

            record["op651_matched_predecessor_crossover_compile_definition_verified"] = False
            receipt.write_text(json.dumps(record), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "exact verified radio-off"):
                RUNNER.validate_build(args)


if __name__ == "__main__":
    unittest.main()
