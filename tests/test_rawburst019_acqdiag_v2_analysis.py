from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst019_acqdiag_v2 import (  # noqa: E402
    analyze_pair_rows,
    capture_metrics,
)


class Rawburst019AcqdiagV2AnalysisTests(unittest.TestCase):
    @staticmethod
    def _capture(pair_id: str, receiver: str, mode: str, amplitude: float):
        samples = np.where(np.arange(2048) % 2, amplitude, -amplitude).astype(np.complex128)
        return {
            "pair_id": pair_id,
            "receiver_alias": receiver,
            "source_mode": mode,
            "metrics": capture_metrics(samples),
        }

    def test_capture_metrics_remove_dc_and_report_normalized_rms(self) -> None:
        samples = 0.25 + np.where(np.arange(2048) % 2, 0.02, -0.02)
        metrics = capture_metrics(samples.astype(np.complex128))
        self.assertEqual(metrics["sample_count"], 2048)
        self.assertAlmostEqual(metrics["normalized_complex_mean"]["real"], 0.25)
        self.assertAlmostEqual(metrics["mean_removed_rms_normalized_code_units"], 0.02)

    def test_receiver_pair_gates_are_separate_and_never_averaged(self) -> None:
        rows = [
            self._capture("A-P1", "A", "bounded-active", 0.06),
            self._capture("A-P1", "A", "source-off", 0.01),
            self._capture("C-P1", "C", "source-off", 0.01),
            self._capture("C-P1", "C", "bounded-active", 0.05),
            self._capture("C-P2", "C", "bounded-active", 0.08),
            self._capture("C-P2", "C", "source-off", 0.01),
            self._capture("A-P2", "A", "source-off", 0.01),
            self._capture("A-P2", "A", "bounded-active", 0.04),
        ]
        report = analyze_pair_rows(rows)
        self.assertEqual(report["scientific_disposition"], "PASS")
        self.assertEqual(report["receiver_results"]["A"]["result"], "PASS")
        self.assertEqual(report["receiver_results"]["C"]["result"], "PASS")
        self.assertTrue(report["no_cross_receiver_averaging"])
        self.assertNotIn("mean_receiver_ratio", report)

    def test_failure_and_low_control_floor_remain_distinct(self) -> None:
        fail_rows = [
            self._capture("A-P1", "A", "bounded-active", 0.015),
            self._capture("A-P1", "A", "source-off", 0.01),
            self._capture("A-P2", "A", "source-off", 0.01),
            self._capture("A-P2", "A", "bounded-active", 0.06),
            self._capture("C-P1", "C", "bounded-active", 0.06),
            self._capture("C-P1", "C", "source-off", 0.01),
            self._capture("C-P2", "C", "source-off", 0.01),
            self._capture("C-P2", "C", "bounded-active", 0.06),
        ]
        failed = analyze_pair_rows(fail_rows)
        self.assertEqual(failed["receiver_results"]["A"]["result"], "FAIL")
        self.assertEqual(failed["receiver_results"]["C"]["result"], "PASS")
        self.assertEqual(failed["scientific_disposition"], "FAIL")

        inconclusive_rows = []
        for pair_id, receiver in (("A-P1", "A"), ("A-P2", "A"),
                                  ("C-P1", "C"), ("C-P2", "C")):
            inconclusive_rows.extend((
                self._capture(pair_id, receiver, "bounded-active", 0.2),
                self._capture(pair_id, receiver, "source-off", 0.0005),
            ))
        inconclusive = analyze_pair_rows(inconclusive_rows)
        self.assertEqual(inconclusive["scientific_disposition"], "INCONCLUSIVE")
        self.assertIsNone(inconclusive["pair_results"][0]["active_to_off_rms_ratio"])

    def test_invalid_sample_vector_or_pair_inventory_fails(self) -> None:
        with self.assertRaises(ValueError):
            capture_metrics([0j, 1j])
        rows = [self._capture("A-P1", "A", "source-off", 0.01)] * 7
        with self.assertRaises(ValueError):
            analyze_pair_rows(rows)


if __name__ == "__main__":
    unittest.main()
