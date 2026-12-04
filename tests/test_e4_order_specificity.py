from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "research/receiver-inference-002/e4_order_specificity.mjs"
ORACLE = ROOT / "research/receiver-inference-002/e4_order_specificity_oracle.py"

SPEC = importlib.util.spec_from_file_location("e4_order_specificity_oracle_for_tests", ORACLE)
assert SPEC is not None and SPEC.loader is not None
oracle = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(oracle)


class E4OrderSpecificityTests(unittest.TestCase):
    def test_scalar_only_correct_ask_shift_and_shuffled_controls(self) -> None:
        controls = oracle.synthetic_controls()
        self.assertEqual(controls["scalar_only"]["ties_with_zero"], 24)
        self.assertAlmostEqual(controls["scalar_only"]["structure_score"], 0.0, places=12)
        self.assertEqual(controls["correct_ask"]["best_rotation"], 0)
        self.assertGreater(controls["correct_ask"]["exact_order_score"], 0.0)
        self.assertEqual(controls["one_symbol_shift"]["best_rotation"], 1)
        self.assertAlmostEqual(controls["one_symbol_shift"]["structure_score"], 0.0, places=12)
        self.assertLess(controls["one_symbol_shift"]["exact_order_score"], 0.0)
        self.assertNotEqual(controls["fixed_shuffled_order"]["best_rotation"], 0)

    def test_aperture_and_bit_order_are_fixed(self) -> None:
        frame = oracle.PROFILE_FRAMES["0"]
        bits = oracle.frame_bits(frame)
        self.assertEqual(len(bits), 40)
        self.assertEqual(oracle.TRAIN_INDICES, tuple(range(1, 15)))
        self.assertEqual(oracle.TAIL_FIRST, 16)
        self.assertEqual(oracle.TAIL_COUNT, 24)
        self.assertAlmostEqual(oracle.APERTURE, 0.6)

    def test_node_report_matches_independent_python_replay(self) -> None:
        with tempfile.TemporaryDirectory(prefix="e4-order-specificity-") as directory:
            node_path = Path(directory) / "node-report.json"
            node = subprocess.run(
                ["node", str(SCRIPT), "run", str(node_path)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(node.returncode, 0, node.stdout + node.stderr)
            report = json.loads(node_path.read_text(encoding="utf-8"))
            self.assertEqual(report["summary"]["e4"]["structure_vs_typical_rotation"]["active"]["records"], 18)
            self.assertEqual(report["summary"]["e4"]["structure_vs_typical_rotation"]["matched_off_placebo"]["records"], 18)
            self.assertEqual(report["summary"]["e4"]["active_recovery_strata"]["baseline_recovered"]["records"], 9)
            self.assertEqual(report["summary"]["e4"]["active_recovery_strata"]["baseline_failed"]["records"], 9)
            self.assertEqual(len(report["records"]), 36)
            self.assertEqual(len(report["pairs"]), 18)
            for row in report["records"]:
                self.assertEqual(len(row["observables"]["e4"]["sse_by_rotation"]), 24)
                self.assertEqual(len(row["observables"]["cf32_log_power_at_e4_stride"]["sse_by_rotation"]), 24)
                self.assertEqual(row["fixed_fit"]["training_indices"], list(range(1, 15)))
                self.assertEqual(row["fixed_fit"]["evaluation_indices"], list(range(16, 40)))
                if row["role"] == "off":
                    self.assertIsNone(row["expected_frame_hex"])
                    self.assertTrue(row["analysis_frame_is_placebo"])
                else:
                    self.assertFalse(row["analysis_frame_is_placebo"])
            python = subprocess.run(
                [sys.executable, str(ORACLE), "--node-report", str(node_path)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(python.returncode, 0, python.stdout + python.stderr)
            parity = json.loads(python.stdout)
            self.assertEqual(parity["status"], "PASS")
            self.assertEqual(parity["records"], 36)
            self.assertEqual(parity["pairs"], 18)
            self.assertGreater(parity["numeric_fields"], 5000)

    def test_node_synthetic_self_test(self) -> None:
        completed = subprocess.run(
            ["node", str(SCRIPT), "self-test"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        result = json.loads(completed.stdout)
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["controls"]["one_symbol_shift"]["observed"]["best_rotation"], 1)


if __name__ == "__main__":
    unittest.main()
