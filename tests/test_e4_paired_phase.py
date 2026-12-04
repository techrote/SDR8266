from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "research/receiver-inference-002/e4_paired_phase.mjs"
ORACLE = ROOT / "research/receiver-inference-002/e4_paired_phase_oracle.py"


class E4PairedPhaseTests(unittest.TestCase):
    def test_oracle_compares_integer_fields_exactly(self) -> None:
        spec = importlib.util.spec_from_file_location("paired_phase_oracle", ORACLE)
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        oracle = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(oracle)
        oracle.deep_compare({"count": 23}, {"count": 23})
        oracle.deep_compare({"count": 23}, {"count": 23.0})
        with self.assertRaisesRegex(ValueError, "exact numeric mismatch"):
            oracle.deep_compare({"count": 23}, {"count": 23.000000001})
        with self.assertRaisesRegex(ValueError, "exact numeric mismatch"):
            oracle.deep_compare(
                {"calibration_timing_balance": {"0": 8}},
                {"calibration_timing_balance": {"0": 8.000000001}},
            )
        oracle.deep_compare({"median": 0}, {"median": -2.688821387764051e-17})

    def test_synthetic_pairing_controls(self) -> None:
        completed = subprocess.run(
            ["node", str(SCRIPT), "self-test"], cwd=ROOT,
            capture_output=True, text=True, encoding="utf-8", check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        report = json.loads(completed.stdout)
        self.assertEqual(report["status"], "PASS")
        controls = report["controls"]
        self.assertEqual(controls["cadence_phase_ramp_floors"], [7, 23, 39, 55])
        self.assertEqual(controls["phase_offsets_ticks"], [0, 16, 32, 48])
        self.assertEqual(
            controls["drift_phase_probe"],
            [5.513966526198358, 5.093743095805745, 2.0094052917502507],
        )
        self.assertTrue(controls["off_scores_identical_across_phases"])
        self.assertTrue(controls["active_signal_moves_across_phases"])
        self.assertEqual(controls["holdout_block_jitter_repetitions"], 2)
        self.assertEqual(len(controls["common_noise_hash"]), 64)

    def test_frozen_paired_replay_and_independent_python_oracle(self) -> None:
        with tempfile.TemporaryDirectory(prefix="e4-paired-phase-") as directory:
            result_path = Path(directory) / "paired.json"
            node = subprocess.run(
                ["node", str(SCRIPT), "run", str(result_path)], cwd=ROOT,
                capture_output=True, text=True, encoding="utf-8", check=False,
            )
            self.assertEqual(node.returncode, 0, node.stdout + node.stderr)
            report = json.loads(result_path.read_text(encoding="utf-8"))
            self.assertEqual(report["claim_class"], "SYNTHETIC_ONLY")
            self.assertEqual(report["status"], "COMPLETED_SYNTHETIC_ONLY")
            self.assertEqual(report["config"]["sign_zero_tolerance"], 1e-8)
            self.assertFalse(report["hardware_accessed"])
            self.assertFalse(report["serial_ports_opened"])
            self.assertFalse(report["radio_emission"])
            self.assertEqual(len(report["calibration_scores"]), 10368)
            self.assertEqual(len(report["calibration_thresholds"]), 24)
            self.assertEqual(len(report["holdout_summaries"]), 144)
            self.assertEqual(len(report["phase_pair_diagnostics"]), 108)
            self.assertEqual(len(report["primary_contrasts"]), 2)
            self.assertEqual(report["phase_invariant_off_control"]["status"], "PASS")
            self.assertEqual(report["phase_invariant_off_control"]["equal_off_score_and_common_random_identity_comparisons"], 34992)
            self.assertEqual(len(report["common_random_stream_identities"]), 648)
            self.assertNotIn("p_value", json.dumps(report).lower())

            artifact = report["holdout_trial_artifact"]
            self.assertEqual(artifact["rows"], 46656)
            rows_path = result_path.with_name(artifact["filename"])
            self.assertEqual(len(rows_path.read_text(encoding="utf-8").splitlines()), artifact["rows"])
            for summary in report["holdout_summaries"]:
                self.assertEqual(summary["records"], 324)
                self.assertEqual([row["records"] for row in summary["reporting_blocks"]], [54] * 6)
            for diagnostic in report["phase_pair_diagnostics"]:
                self.assertEqual(diagnostic["paired_units"], 324)
                self.assertEqual(diagnostic["off_score_equal_pairs"], 324)
                self.assertEqual(diagnostic["identical_active_noise_hash_pairs"], 324)
                self.assertEqual(diagnostic["identical_off_noise_hash_pairs"], 324)
            for contrast in report["primary_contrasts"]:
                self.assertEqual(contrast["paired_units"], 324)
                self.assertEqual(contrast["classification"], "DESCRIPTIVE_SYNTHETIC_ONLY")
                self.assertEqual([row["paired_units"] for row in contrast["reporting_blocks"]], [54] * 6)

            oracle = subprocess.run(
                [sys.executable, str(ORACLE), "--node-report", str(result_path)],
                cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=False,
            )
            self.assertEqual(oracle.returncode, 0, oracle.stdout + oracle.stderr)
            parity = json.loads(oracle.stdout)
            self.assertEqual(parity["status"], "PASS")
            self.assertEqual(parity["holdout_rows"], 46656)
            self.assertEqual(parity["calibration_scores"], 10368)
            self.assertEqual(parity["threshold_cells"], 24)
            self.assertEqual(parity["paired_phase_diagnostics"], 108)
            self.assertEqual(len(parity["primary_contrasts"]), 2)
            self.assertGreater(parity["numeric_fields"], 100000)
            self.assertFalse(parity["hardware_accessed"])
            self.assertFalse(parity["serial_ports_opened"])
            self.assertFalse(parity["radio_emission"])


if __name__ == "__main__":
    unittest.main()
