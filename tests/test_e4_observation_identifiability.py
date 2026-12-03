from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "research/receiver-inference-002/e4_observation_identifiability.mjs"
ORACLE = ROOT / "research/receiver-inference-002/e4_observation_identifiability_oracle.py"


class E4ObservationIdentifiabilityTests(unittest.TestCase):
    def test_registered_arithmetic_controls(self) -> None:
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
        self.assertLessEqual(abs(result["controls"]["state_only"]["exact_order_score"]), 1e-12)
        self.assertGreater(result["controls"]["state_only"]["source_level_rms_ratio"], 1.0)
        self.assertEqual(result["controls"]["ask_direct"]["best_rotation"], 0)
        self.assertNotEqual(result["controls"]["permuted"]["best_rotation"], 0)

    def test_holdout_replay_and_independent_python_oracle(self) -> None:
        with tempfile.TemporaryDirectory(prefix="e4-observation-identifiability-") as directory:
            report_path = Path(directory) / "result.json"
            node = subprocess.run(
                ["node", str(SCRIPT), "run", str(report_path)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(node.returncode, 0, node.stdout + node.stderr)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["claim_class"], "SYNTHETIC_ONLY")
            self.assertEqual(report["status"], "COMPLETED_SYNTHETIC_ONLY")
            self.assertFalse(report["hardware_accessed"])
            self.assertFalse(report["serial_ports_opened"])
            self.assertEqual(len(report["holdout_summaries"]), 36)
            for row in report["holdout_summaries"]:
                self.assertEqual(row["order_score"]["count"], 288)
                self.assertEqual(len(row["reporting_blocks"]), 6)
                self.assertTrue(all(block["records"] == 48 for block in row["reporting_blocks"]))
            for domain in ("e4", "cf32_log_power"):
                for sigma in ("0.1", "0.25", "0.5"):
                    self.assertEqual(report["calibration_thresholds"][domain][sigma]["records"], 144)
            state_e4 = next(
                row for row in report["holdout_summaries"]
                if row["domain"] == "e4" and row["sigma_over_mark_space"] == 0.1 and row["model"] == "state_only"
            )
            ask_e4 = next(
                row for row in report["holdout_summaries"]
                if row["domain"] == "e4" and row["sigma_over_mark_space"] == 0.1 and row["model"] == "ask_direct"
            )
            self.assertGreater(state_e4["source_level_rms_ratio_median"], 2.0)
            self.assertGreater(ask_e4["order_score"]["median"], state_e4["order_score"]["median"])

            oracle = subprocess.run(
                [sys.executable, str(ORACLE), "--node-report", str(report_path)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(oracle.returncode, 0, oracle.stdout + oracle.stderr)
            parity = json.loads(oracle.stdout)
            self.assertEqual(parity["status"], "PASS")
            self.assertEqual(parity["conditions"], 36)
            self.assertGreater(parity["numeric_fields"], 500)


if __name__ == "__main__":
    unittest.main()
