from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

from analyze_tx022_raw32_shape import analyze, write_report  # noqa: E402
from sdr8266.tx022_shape import summarize_raw32_shape  # noqa: E402


RUN_ORDER = ROOT / (
    "evidence/physical/tx022-geometry-transfer-20261203/"
    "run-20261203T032053Z-6707EBEBC0A0CFC1/run-order.json")


class Tx022Raw32ShapeTests(unittest.TestCase):
    def test_shape_metrics_separate_dc_and_recover_a_normalized_tone(self) -> None:
        count = 256
        sample = np.arange(count, dtype=np.float64)
        values = 0.25 - 0.125j + 0.25 * np.exp(2j * np.pi * 5 * sample / count)

        result = summarize_raw32_shape(values)

        self.assertAlmostEqual(result["dc_magnitude_normalized_code"], np.hypot(.25, .125))
        self.assertAlmostEqual(result["mean_removed_ac_rms_normalized_code"], .25)
        self.assertAlmostEqual(result["phase_slope_cycles_per_sample"], 5 / count)
        self.assertAlmostEqual(result["lag1_coherence_mean_removed"], 1.0)
        self.assertLess(result["lag1_coherence_including_dc"], 1.0)
        self.assertEqual(result["spectrum"]["peak_fft_bin"], 5)
        self.assertAlmostEqual(result["spectrum"]["peak_cycles_per_sample"], 5 / count)
        self.assertEqual(result["spectrum"]["near_dc_roi_fft_bins"], [-2, -1, 0, 1, 2])
        self.assertIn("exploratory", result["spectrum"]["near_dc_roi_selection"])

    def test_constant_and_invalid_records_have_explicit_outputs(self) -> None:
        constant = summarize_raw32_shape(np.full(8, 0.2 + 0.1j))
        self.assertIsNone(constant["spectrum"]["peak_fft_bin"])
        self.assertIsNone(constant["spectrum"]["near_dc_pm2_power_fraction"])
        with self.assertRaisesRegex(ValueError, "at least four"):
            summarize_raw32_shape(np.ones(3, dtype=np.complex128))
        invalid = np.asarray([1 + 1j, 2 + 0j, complex(float("nan"), 0), 0j])
        with self.assertRaisesRegex(ValueError, "non-finite"):
            summarize_raw32_shape(invalid)

    def test_committed_tx022_run_is_revalidated_without_rewriting_its_analysis(self) -> None:
        analysis_path = RUN_ORDER.parent / "analysis.json"
        before = hashlib.sha256(analysis_path.read_bytes()).hexdigest().upper()

        report = analyze(RUN_ORDER)

        after = hashlib.sha256(analysis_path.read_bytes()).hexdigest().upper()
        self.assertEqual(before, after)
        self.assertEqual(report["result"], "PASS")
        self.assertEqual(report["scientific_disposition"], "DESCRIPTIVE_ONLY")
        self.assertEqual(report["record_count"], 24)
        self.assertEqual(report["tx022_validation"]["restoration_result"], "PASS")
        summaries = report["group_summaries_by_receiver_and_condition"]
        self.assertEqual(
            summaries["A"]["bounded-active"]["metrics"]["spectrum"]["peak_fft_bin_counts"],
            {"1": 4})
        self.assertEqual(
            summaries["C"]["bounded-active"]["metrics"]["spectrum"]["peak_fft_bin_counts"],
            {"-1": 4})
        self.assertGreater(
            summaries["A"]["bounded-active"]["metrics"]["spectrum"][
                "near_dc_pm2_power_fraction_median"],
            summaries["A"]["source-off"]["metrics"]["spectrum"][
                "near_dc_pm2_power_fraction_median"])
        self.assertTrue(all(row["upper_word_bits_interpretation"].startswith("opaque bits")
                            for row in report["records"]))

        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            output = Path(temp) / "shape.json"
            write_report(report, output)
            saved = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(saved["run_order_sha256"], report["run_order_sha256"])
            with self.assertRaises(FileExistsError):
                write_report(report, output)


if __name__ == "__main__":
    unittest.main()
