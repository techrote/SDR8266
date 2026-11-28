import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from qualify_dsp_impairments import MODES, run


class DSPImpairmentQualificationTests(unittest.TestCase):
    def test_independent_modes_pass_recovery_gates_and_keep_unsupported_cases_scoped(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            receipt_path = root / "qualification.json"
            report = run(root / "fixtures", receipt_path)

            self.assertEqual(report["result"], "PASS")
            self.assertFalse(report["rf_or_hardware_used"])
            self.assertEqual(set(report["modes"]), set(MODES))
            self.assertEqual(report["receipt_file"], str(receipt_path.resolve()))
            saved = json.loads(receipt_path.read_text(encoding="utf-8"))
            self.assertEqual(saved["receipt_file"], report["receipt_file"])

            gated = [
                scenario
                for details in report["modes"].values()
                for scenario in details["scenarios"]
                if scenario["gate"] is not None
            ]
            self.assertEqual(len(gated), 23)
            self.assertTrue(all(scenario["gate_pass"] for scenario in gated))
            self.assertTrue(all(scenario["metrics"]["correlation"] >= 0.98
                                for scenario in gated))
            self.assertTrue(all(scenario["metrics"]["snr_db_after_gain_fit"] >= 20.0
                                for scenario in gated))

            for mode in MODES:
                oracle = report["modes"][mode]["oracle"]["oracle"]
                self.assertEqual(
                    oracle,
                    "independent closed-form construction; no fixtures.make_fixture or *_modulate call",
                )

            for mode in ("AM", "NFM"):
                dc_case = next(
                    item for item in report["modes"][mode]["scenarios"]
                    if item["scenario"] == "dc_offset_corrected_mild_iq_imbalance"
                )
                self.assertEqual(dc_case["expected_disposition"], "MEASURE_ONLY")
                self.assertIsNone(dc_case["gate"])
                self.assertIn("overlap DC", dc_case["disposition_reason"])

            for mode in ("USB", "LSB", "CW"):
                dc_case = next(
                    item for item in report["modes"][mode]["scenarios"]
                    if item["scenario"] == "dc_offset_corrected_mild_iq_imbalance"
                )
                self.assertTrue(dc_case["gate_pass"])

            self.assertLess(
                report["modes"]["USB"]["ideal_opposite_sideband_to_desired_dBc"],
                -200.0,
            )
            self.assertLess(
                report["modes"]["LSB"]["ideal_opposite_sideband_to_desired_dBc"],
                -200.0,
            )

    def test_analytic_capture_and_audio_artifacts_are_deterministic(self):
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            a = run(Path(first) / "fixtures", Path(first) / "qualification.json")
            b = run(Path(second) / "fixtures", Path(second) / "qualification.json")
            hashes_a = {name: item["sha256"] for name, item in a["artifacts"].items()}
            hashes_b = {name: item["sha256"] for name, item in b["artifacts"].items()}
            self.assertEqual(hashes_a, hashes_b)
            self.assertEqual(len(hashes_a), len(MODES) * 4)


if __name__ == "__main__":
    unittest.main()
