from __future__ import annotations

import unittest

from tools.qualify_ask_profile_matrix import profile_result, validate_schedule


class AskProfileMatrixTests(unittest.TestCase):
    def test_profile_pass_requires_three_active_matches_and_clean_controls(self):
        self.assertEqual(profile_result(3, 0, True), "PASS")

    def test_partial_active_recovery_is_inconclusive(self):
        self.assertEqual(profile_result(2, 0, True), "INCONCLUSIVE")
        self.assertEqual(profile_result(1, 0, True), "INCONCLUSIVE")

    def test_zero_active_or_baseline_crc_is_a_failure(self):
        self.assertEqual(profile_result(0, 0, True), "FAIL")
        self.assertEqual(profile_result(3, 1, True), "FAIL")

    def test_integrity_failure_is_inconclusive_for_signal_interpretation(self):
        self.assertEqual(profile_result(3, 0, False), "INCONCLUSIVE")

    def test_schedule_must_be_three_balanced_permutations(self):
        self.assertEqual(
            validate_schedule([[1, 2, 0], [0, 2, 1], [2, 1, 0]]),
            [(1, 1), (1, 2), (1, 0), (2, 0), (2, 2), (2, 1),
             (3, 2), (3, 1), (3, 0)],
        )
        with self.assertRaisesRegex(ValueError, "exactly once"):
            validate_schedule([[0, 0, 2], [0, 1, 2], [0, 1, 2]])
        with self.assertRaisesRegex(ValueError, "exactly once"):
            validate_schedule([[0, "1", 2], [0, 1, 2], [0, 1, 2]])


if __name__ == "__main__":
    unittest.main()
