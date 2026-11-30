from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from verify_matched_rawburst_phase import (
    estimate_phase_metrics,
    fit_group_medians,
    verify_run,
)


RUN_DIR = ROOT / "evidence/physical/esp8266-matched-rx-replication-20261130/run-001"


class IndependentPhaseEstimatorTests(unittest.TestCase):
    def test_mean_removed_complex_tone_reports_sample_domain_phase(self) -> None:
        count = 2048
        expected = -37 / count
        index = np.arange(count, dtype=np.float64)
        iq = 0.6 * np.exp(2j * np.pi * expected * index) + (0.21 - 0.13j)

        result = estimate_phase_metrics(iq)

        self.assertAlmostEqual(result["phase_slope_cycles_per_sample"], expected, places=11)
        self.assertGreater(result["lag1_coherence"], 0.999999999)
        self.assertAlmostEqual(result["dc_i_relative"], 0.21, places=3)
        self.assertAlmostEqual(result["dc_q_relative"], -0.13, places=3)

    def test_constant_record_has_invalid_zero_energy_coherence(self) -> None:
        result = estimate_phase_metrics(np.full(16, 0.3 + 0.2j, dtype=np.complex64))
        self.assertEqual(result["phase_slope_cycles_per_sample"], 0.0)
        self.assertEqual(result["lag1_coherence"], 0.0)
        self.assertAlmostEqual(result["centered_rms_relative"], 0.0, places=14)

    def test_manual_group_fit_returns_sample_domain_slope_and_monotonicity(self) -> None:
        by_offset = {offset: [0.0002 * offset + 0.001,
                              0.0002 * offset + 0.001] for offset in (-12, -9, -6, -3, 0, 3, 6)}
        fit = fit_group_medians(by_offset)
        self.assertIsNotNone(fit)
        self.assertAlmostEqual(fit["slope_cycles_per_sample_per_unit"], 0.0002, places=15)
        self.assertEqual(fit["r_squared"], 1.0)
        self.assertTrue(fit["monotonic_increasing"])
        self.assertFalse(fit["monotonic_decreasing"])


class MatchedRunIndependentReplayTests(unittest.TestCase):
    def _inputs(self) -> tuple[Path, Path]:
        return RUN_DIR / "run-order.json", RUN_DIR / "analysis.json"

    def test_all_retained_cap20_metrics_and_gates_match_record(self) -> None:
        run_order, analysis = self._inputs()

        report = verify_run(run_order, analysis)

        self.assertEqual(report["validator_result"], "PASS")
        self.assertEqual(report["physical_experiment_result"], "INCONCLUSIVE")
        self.assertEqual(report["comparison"]["per_capture_comparison_count"], 56)
        self.assertEqual(report["comparison"]["per_capture_metric_mismatches"], 0)
        self.assertTrue(report["comparison"]["disposition_matches_record"])
        self.assertEqual(report["receivers"]["A"]["active_gate_recomputed"], "FAIL")
        self.assertEqual(report["receivers"]["C"]["active_gate_recomputed"], "PASS")
        self.assertEqual(report["receivers"]["A"]["conditions"]["source_off"]["captures"], 14)
        self.assertEqual(report["receivers"]["C"]["conditions"]["source_on"]["captures"], 14)
        self.assertFalse(report["method"]["sample_rate_is_calibrated"])

    def test_reference_metric_change_is_detected(self) -> None:
        run_order, analysis_path = self._inputs()
        recorded = json.loads(analysis_path.read_text(encoding="utf-8"))
        altered = copy.deepcopy(recorded)
        altered["receivers"]["A"]["captures"][0]["phase_slope_cycles_per_sample"] += 0.01
        with tempfile.TemporaryDirectory() as directory:
            altered_path = Path(directory) / "altered-analysis.json"
            altered_path.write_text(json.dumps(altered), encoding="utf-8")

            report = verify_run(run_order, altered_path)

        self.assertEqual(report["validator_result"], "FAIL")
        self.assertGreater(report["comparison"]["per_capture_metric_mismatches"], 0)
        self.assertEqual(report["physical_experiment_result"], "INCONCLUSIVE")

    def test_changed_experiment_disposition_is_rejected(self) -> None:
        run_order, analysis_path = self._inputs()
        altered = json.loads(analysis_path.read_text(encoding="utf-8"))
        altered["result"] = "PASS"
        with tempfile.TemporaryDirectory() as directory:
            altered_path = Path(directory) / "altered-analysis.json"
            altered_path.write_text(json.dumps(altered), encoding="utf-8")

            report = verify_run(run_order, altered_path)

        self.assertEqual(report["validator_result"], "FAIL")
        self.assertFalse(report["comparison"]["recorded_experiment_disposition_preserved"])


if __name__ == "__main__":
    unittest.main()
