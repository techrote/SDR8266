from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).with_name("e4_symbol_history_oracle.py")
SPEC = importlib.util.spec_from_file_location("e4_symbol_history_oracle_for_tests", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
oracle = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(oracle)


class SymbolHistoryModelTests(unittest.TestCase):
    def test_synthetic_controls(self) -> None:
        self.assertEqual(
            oracle.synthetic_self_test(),
            {
                "checks": 6,
                "static_only": "PASS",
                "predecessor_carryover": "PASS",
                "successor_phase_control": "PASS",
            },
        )

    def test_fit_uses_only_the_registered_header_indices(self) -> None:
        bits = oracle.frame_bits(oracle.PROFILE_FRAMES[0])
        levels = [1_000_000.0 + 200_000.0 * bit for bit in bits]
        changed_tail = levels[:]
        for index in range(16, 40):
            changed_tail[index] += (index - 15) * 100_000.0
        original = oracle.model_output(levels, bits)
        changed = oracle.model_output(changed_tail, bits)
        for model_name in ("m0_coefficients", "predecessor_coefficients", "successor_coefficients"):
            self.assertEqual(original[model_name], changed[model_name])

    def test_fixed_prediction_ranges(self) -> None:
        self.assertEqual(oracle.TRAIN_INDICES, tuple(range(1, 15)))
        self.assertEqual(oracle.PRED_EVAL_INDICES, tuple(range(16, 40)))
        self.assertEqual(oracle.SUCC_EVAL_INDICES, tuple(range(16, 39)))

    def test_zero_static_sse_has_undefined_relative_gain(self) -> None:
        bits = oracle.frame_bits(oracle.PROFILE_FRAMES[0])
        levels = [4.0 + 2.0 * bit for bit in bits]
        result = oracle.model_output(levels, bits)
        self.assertLess(result["m0_predecessor_eval_sse"], oracle.SSE_ZERO_FLOOR)
        self.assertIsNone(result["predecessor_relative_sse_reduction"])

    def test_independent_solver_receipt_tolerance(self) -> None:
        stats = {"numeric_fields": 0}
        oracle._compare(1.0 + 1e-9, 1.0, "synthetic-roundoff", stats)
        self.assertEqual(stats["numeric_fields"], 1)
        with self.assertRaises(oracle.VerificationError):
            oracle._compare(1.01, 1.0, "synthetic-mismatch", {"numeric_fields": 0})


if __name__ == "__main__":
    unittest.main()
