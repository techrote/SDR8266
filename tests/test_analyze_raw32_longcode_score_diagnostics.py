from __future__ import annotations

import json
import math
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from analyze_raw32_longcode_score_diagnostics import (
    CODE_BITS,
    DiagnosticError,
    _code_contrast,
    _fixed_and_lag_scores,
    analyze_campaign,
    decode_q_rows,
)


class Raw32LongcodeScoreDiagnosticsTests(unittest.TestCase):
    def test_decodes_signed_10_iq_into_normalized_row_magnitude(self) -> None:
        payload = bytearray(32 * 64 * 4)
        for row in range(32):
            for sample in range(64):
                i_lane = 0x200 if row % 2 else 0x1FF
                word = i_lane
                struct.pack_into("<I", payload, (row * 64 + sample) * 4, word)
        rows = decode_q_rows(bytes(payload))
        self.assertEqual(len(rows), 32)
        self.assertEqual(rows[0], 511 / 512)
        self.assertEqual(rows[1], 1.0)

    def test_rejects_wrong_payload_length(self) -> None:
        with self.assertRaises(DiagnosticError):
            decode_q_rows(b"\x00" * 12)

    def test_code_contrast_is_signed_and_normalized_by_scored_mean(self) -> None:
        q_rows = [2.0 if bit == "1" else 1.0 for bit in CODE_BITS] + [9.0]
        stats = _code_contrast(q_rows)
        self.assertEqual(stats["mean_q_code_1"], 2.0)
        self.assertEqual(stats["mean_q_code_0"], 1.0)
        self.assertAlmostEqual(stats["normalized_difference"], 1.0 / math.fsum(
            q_rows[:31]) * 31)
        negative = _code_contrast([1.0 if bit == "1" else 2.0 for bit in CODE_BITS] + [0.0])
        self.assertLess(negative["normalized_difference"], 0.0)
        zero = _code_contrast([0.0] * 32)
        self.assertIsNone(zero["normalized_difference"])

    def test_zero_lag_is_fixed_and_lag_outputs_are_labeled_descriptive(self) -> None:
        q_rows = [1.0 if bit == "1" else 0.0 for bit in CODE_BITS] + [123.0]
        result = _fixed_and_lag_scores(q_rows)
        self.assertAlmostEqual(result["fixed_zero_lag_absolute_correlation"], 1.0)
        self.assertEqual(result["bounded_lag_set"], [-2, -1, 0, 1, 2])
        self.assertEqual(result["bounded_lag_diagnostic_only"][2]["rows_compared"], 31)
        self.assertAlmostEqual(result["bounded_lag_diagnostic_only"][2]["absolute_correlation"], 1.0)

    def test_positive_lag_uses_later_q_row_and_reports_reduced_sample_count(self) -> None:
        q_rows = [0.0] * 32
        for chip, bit in enumerate(CODE_BITS[:-1]):
            q_rows[chip + 1] = 1.0 if bit == "1" else 0.0
        result = _fixed_and_lag_scores(q_rows)
        positive_one = result["bounded_lag_diagnostic_only"][3]
        self.assertEqual(positive_one["row_lag"], 1)
        self.assertEqual(positive_one["rows_compared"], 30)
        self.assertAlmostEqual(positive_one["absolute_correlation"], 1.0)
        self.assertEqual(result["bounded_lag_diagnostic_only"][0]["rows_compared"], 29)
        self.assertEqual(result["bounded_lag_diagnostic_only"][1]["rows_compared"], 30)
        self.assertEqual(result["bounded_lag_diagnostic_only"][4]["rows_compared"], 29)

    def test_archived_campaign_replays_without_changing_scientific_disposition(self) -> None:
        root = ROOT
        run_dir = root / "evidence/physical/raw32-longcode-pilot-20261202/run-20261202T0957Z"
        report = analyze_campaign(
            run_dir / "preregistration.json", run_dir / "run.json",
            run_dir / "analysis.json", run_dir / "score-replay-v2.json")
        self.assertEqual(report["result"], "PASS")
        self.assertEqual(report["disposition"], "DESCRIPTIVE-ONLY")
        self.assertEqual(report["scientific_disposition_preserved"]["campaign_result"], "FAIL")
        self.assertFalse(report["scientific_disposition_preserved"]["threshold_or_classification_changed"])
        self.assertEqual(report["receiver_summaries"]["A"]["conditions"]["bounded-active"]["fixed_gate_hits"], 4)
        self.assertEqual(report["receiver_summaries"]["C"]["conditions"]["bounded-active"]["fixed_gate_hits"], 0)
        self.assertIsNone(report["receiver_summaries"]["A"]["conditions"]["source-off"]["mean_normalized_difference_active_only"])
        active = [row for row in report["per_capture"] if row["condition"] == "bounded-active"]
        controls = [row for row in report["per_capture"] if row["condition"] != "bounded-active"]
        self.assertTrue(all(row["normalized_difference"] is not None for row in active))
        self.assertTrue(all(row["normalized_difference"] is None for row in controls))
        for receiver in ("A", "C"):
            for condition in ("source-off", "arm-only"):
                self.assertIsNone(report["receiver_summaries"][receiver]["conditions"][condition]["mean_normalized_difference_active_only"])
        self.assertEqual(len(report["per_capture"]), 24)


if __name__ == "__main__":
    unittest.main()
