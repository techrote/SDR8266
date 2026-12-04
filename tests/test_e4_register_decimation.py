from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "research/receiver-inference-002/e4_register_decimation.mjs"
ORACLE = ROOT / "research/receiver-inference-002/e4_register_decimation_oracle.py"


class E4RegisterDecimationTests(unittest.TestCase):
    def test_source_bound_cadence_and_arithmetic_controls(self) -> None:
        completed = subprocess.run(
            ["node", str(SCRIPT), "self-test"], cwd=ROOT, capture_output=True,
            text=True, encoding="utf-8", check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        report = json.loads(completed.stdout)
        self.assertEqual(report["status"], "PASS")
        controls = report["controls"]
        self.assertEqual(controls["constant_mean_retained_count"], 4)
        self.assertEqual(controls["selected_impulse_mean"], 1)
        self.assertEqual(controls["omitted_impulse_mean"], 0)
        self.assertEqual(controls["boundary_retained_count"], 1024)
        self.assertEqual(controls["direct_ask"]["best_rotation"], 0)
        self.assertGreater(controls["direct_ask"]["exact_order_score"], 0)
        self.assertLessEqual(abs(controls["state_only"]["exact_order_score"]), 1e-12)
        self.assertNotEqual(controls["permuted"]["best_rotation"], 0)

    def test_frozen_holdout_and_independent_python_replay(self) -> None:
        with tempfile.TemporaryDirectory(prefix="e4-register-decimation-") as directory:
            report_path = Path(directory) / "result.json"
            node = subprocess.run(
                ["node", str(SCRIPT), "run", str(report_path)], cwd=ROOT,
                capture_output=True, text=True, encoding="utf-8", check=False,
            )
            self.assertEqual(node.returncode, 0, node.stdout + node.stderr)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["claim_class"], "SYNTHETIC_ONLY")
            self.assertEqual(report["status"], "COMPLETED_SYNTHETIC_ONLY")
            self.assertFalse(report["hardware_accessed"])
            self.assertFalse(report["serial_ports_opened"])
            self.assertFalse(report["radio_emission"])
            self.assertEqual(len(report["calibration_scores"]), 2 * 2 * 3 * 24)
            self.assertEqual(len(report["holdout_summaries"]), 12)
            artifact = report["holdout_trial_artifact"]
            self.assertEqual(artifact["format"], "jsonl")
            self.assertEqual(artifact["rows"], 2 * 6 * 3 * 96)
            sidecar = report_path.with_name(artifact["filename"])
            self.assertEqual(hashlib.sha256(sidecar.read_bytes()).hexdigest(), artifact["sha256"])
            self.assertEqual(len(sidecar.read_text(encoding="utf-8").splitlines()), artifact["rows"])
            for row in report["holdout_summaries"]:
                self.assertEqual(row["order_score"]["count"], 288)
                self.assertEqual(len(row["reporting_blocks"]), 6)
                self.assertTrue(all(block["records"] == 48 for block in row["reporting_blocks"]))
            self.assertEqual(len(report["baseline_reference"]["summaries"]), 12)

            oracle = subprocess.run(
                [sys.executable, str(ORACLE), "--node-report", str(report_path)],
                cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=False,
            )
            self.assertEqual(oracle.returncode, 0, oracle.stdout + oracle.stderr)
            parity = json.loads(oracle.stdout)
            self.assertEqual(parity["status"], "PASS")
            self.assertEqual(parity["conditions"], 12)
            self.assertEqual(parity["holdout_trials"], 3456)
            self.assertEqual(parity["calibration_scores"], 288)
            self.assertGreater(parity["numeric_fields"], 10000)

    def test_timing_aperture_phase_controls(self) -> None:
        completed = subprocess.run(
            ["node", str(SCRIPT), "timing-aperture-self-test"], cwd=ROOT,
            capture_output=True, text=True, encoding="utf-8", check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        controls = json.loads(completed.stdout)["controls"]
        self.assertEqual(controls["cadence_ramp_phase_floors"], [7, 23, 39, 55])
        self.assertEqual(controls["analysis_apertures"], [0.4, 0.6, 0.8])
        self.assertEqual(controls["raw_window_phase_offsets"], [0, 16, 32, 48])
        self.assertEqual(controls["calibration_seeds_per_phase"], [36, 36, 36, 36])
        self.assertEqual(controls["holdout_seeds_per_phase"], [72, 72, 72, 72])
        self.assertEqual(controls["calibration_repetitions_per_phase_start_period_cell"], 4)
        self.assertEqual(controls["holdout_repetitions_per_phase_start_period_cell"], 8)
        self.assertTrue(controls["phase_changes_synthetic_transition_alignment"])

    def test_frozen_timing_aperture_grid_and_independent_replay(self) -> None:
        with tempfile.TemporaryDirectory(prefix="e4-timing-aperture-grid-") as directory:
            report_path = Path(directory) / "grid.json"
            node = subprocess.run(
                ["node", str(SCRIPT), "timing-aperture-run", str(report_path)], cwd=ROOT,
                capture_output=True, text=True, encoding="utf-8", check=False,
            )
            self.assertEqual(node.returncode, 0, node.stdout + node.stderr)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["schema"], "sdr8266-e4-timing-aperture-phase-grid-result-v1")
            self.assertEqual(report["claim_class"], "SYNTHETIC_ONLY")
            self.assertEqual(report["status"], "COMPLETED_SYNTHETIC_ONLY")
            self.assertFalse(report["hardware_accessed"])
            self.assertFalse(report["serial_ports_opened"])
            self.assertFalse(report["radio_emission"])
            self.assertEqual(len(report["calibration_scores"]), 5184)
            self.assertEqual(len(report["calibration_thresholds"]), 24)
            self.assertTrue(all(cell["records"] == 216 for cell in report["calibration_thresholds"].values()))
            self.assertTrue(all(all(count == 108 for count in cell["null_model_records"].values())
                                for cell in report["calibration_thresholds"].values()))
            self.assertEqual(report["phase_seed_counts"]["calibration"], {"0": 36, "16": 36, "32": 36, "48": 36})
            self.assertEqual(report["phase_seed_counts"]["holdout"], {"0": 72, "16": 72, "32": 72, "48": 72})
            for partition, expected in (("calibration", 4), ("holdout", 8)):
                for starts in report["residual_timing_balance"][partition].values():
                    for periods in starts.values():
                        self.assertTrue(all(count == expected for count in periods.values()))
            self.assertEqual(len(report["holdout_summaries"]), 144)
            artifact = report["holdout_trial_artifact"]
            self.assertEqual(artifact["rows"], 31104)
            sidecar = report_path.with_name(artifact["filename"])
            self.assertEqual(hashlib.sha256(sidecar.read_bytes()).hexdigest(), artifact["sha256"])
            self.assertEqual(len(sidecar.read_text(encoding="utf-8").splitlines()), artifact["rows"])
            for row in report["holdout_summaries"]:
                self.assertEqual(row["order_score"]["count"], 216)
                self.assertEqual(row["calibration_records"], 216)
                self.assertEqual(len(row["reporting_blocks"]), 6)
                self.assertTrue(all(block["records"] == 36 for block in row["reporting_blocks"]))
            self.assertEqual(len(report["baseline_reference"]["summaries"]), 12)

            oracle = subprocess.run(
                [sys.executable, str(ORACLE), "--timing-aperture-grid", "--node-report", str(report_path)],
                cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=False,
            )
            self.assertEqual(oracle.returncode, 0, oracle.stdout + oracle.stderr)
            parity = json.loads(oracle.stdout)
            self.assertEqual(parity["status"], "PASS")
            self.assertEqual(parity["conditions"], 144)
            self.assertEqual(parity["threshold_cells"], 24)
            self.assertEqual(parity["holdout_trials"], 31104)
            self.assertEqual(parity["calibration_scores"], 5184)
            self.assertGreater(parity["numeric_fields"], 0)


if __name__ == "__main__":
    unittest.main()
