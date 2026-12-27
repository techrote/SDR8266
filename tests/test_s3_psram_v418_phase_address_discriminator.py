from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import unittest

MODULE_PATH = (Path(__file__).parents[1] / "specimens" / "s3-psram-probe"
               / "compare_v418_phase_address_discriminator.py")
SPEC = importlib.util.spec_from_file_location("s3_psram_v418_phase_address", MODULE_PATH)
assert SPEC and SPEC.loader
analysis = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = analysis
SPEC.loader.exec_module(analysis)


class V418PhaseAddressDiscriminatorTests(unittest.TestCase):
    def setUp(self):
        self.arms = [
            {"runtime_shift_bytes": 84, "target_trial1_operation652_address": "0x3c0dd17c",
             "target_phase_mod32": 28, "disposition": "REGISTERED_TIMEOUT_REPRODUCED"},
            {"runtime_shift_bytes": 116, "target_trial1_operation652_address": "0x3c0dd19c",
             "target_phase_mod32": 28, "disposition": "REGISTERED_TIMEOUT_REPRODUCED"},
            {"runtime_shift_bytes": 85, "target_trial1_operation652_address": "0x3c0dd17d",
             "target_phase_mod32": 29, "disposition": "PASS_TWO_TRIAL_EPOCH"},
            {"runtime_shift_bytes": 117, "target_trial1_operation652_address": "0x3c0dd19d",
             "target_phase_mod32": 29, "disposition": "PASS_TWO_TRIAL_EPOCH"},
        ]

    def test_equal_phase_pairs_hold_phase_and_outcome_across_32_bytes(self):
        result = analysis.compare_equal_phase_pairs(self.arms)
        self.assertEqual([pair["absolute_address_delta_bytes"]
                          for pair in result["equal_phase_pairs"]], [32, 32])
        self.assertEqual([pair["target_phase_mod32"]
                          for pair in result["equal_phase_pairs"]], [28, 29])
        self.assertEqual(result["assessment"],
                         "ADDRESS_MOD32_ASSOCIATION; MECHANISM_NOT_ESTABLISHED")

    def test_address_displacement_must_be_exactly_one_32_byte_period(self):
        self.arms[1]["target_trial1_operation652_address"] = "0x3c0dd1a0"
        with self.assertRaisesRegex(ValueError, "not 32 bytes apart"):
            analysis.compare_equal_phase_pairs(self.arms)

    def test_equal_phase_pair_must_repeat_disposition(self):
        self.arms[3]["disposition"] = "REGISTERED_TIMEOUT_REPRODUCED"
        with self.assertRaisesRegex(ValueError, "equal-phase outcomes differ"):
            analysis.compare_equal_phase_pairs(self.arms)


if __name__ == "__main__":
    unittest.main()
