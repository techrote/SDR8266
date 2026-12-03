from __future__ import annotations

import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.verify_rawburst019_acqdiag import (  # noqa: E402
    _claimed_file,
    _compare_number,
    _json,
    _run_file,
    _source_admission_passes,
    independent_metrics,
    verify,
)


class Rawburst019IndependentVerifierTests(unittest.TestCase):
    def test_run_paths_and_nonfinite_values_fail_closed(self) -> None:
        run_dir = (ROOT / "evidence" / "physical" /
                   "rawburst-0.1.9-acqdiag-20261201" / "attempt-03" / "run")
        with self.assertRaises(ValueError):
            _run_file("../preregistration.json", run_dir=run_dir, label="escape")
        with self.assertRaises(ValueError):
            _compare_number(1.0, float("nan"), "NaN comparison")
        with tempfile.TemporaryDirectory() as temporary:
            malformed = Path(temporary) / "nonfinite.json"
            malformed.write_text('{"value": NaN}', encoding="utf-8")
            with self.assertRaises(ValueError):
                _json(malformed)
            malformed.write_text('{"value": 1e999}', encoding="utf-8")
            with self.assertRaises(ValueError):
                _json(malformed)

    def test_source_admission_rejects_noninteger_and_infinite_margins(self) -> None:
        self.assertTrue(_source_admission_passes({
            "result": "PASS",
            "estimated_remaining_after_go_line_us": 22_000,
            "required_remaining_after_go_line_us": 10_000,
        }))
        for estimate in (float("inf"), True, 9999):
            with self.subTest(estimate=estimate):
                self.assertFalse(_source_admission_passes({
                    "result": "PASS",
                    "estimated_remaining_after_go_line_us": estimate,
                    "required_remaining_after_go_line_us": 10_000,
                }))
        self.assertFalse(_source_admission_passes({
            "result": "PASS",
            "estimated_remaining_after_go_line_us": 22_000,
            "required_remaining_after_go_line_us": float("-inf"),
        }))

    def test_claimed_external_path_must_match_repository_artifact(self) -> None:
        expected = (ROOT / "evidence" / "physical" /
                    "rawburst-0.1.9-acqdiag-20261201" / "attempt-03" /
                    "run" / "capture-01-C-rx12-bounded-active.raw32")
        with self.assertRaises(ValueError):
            _claimed_file("C:/outside/payload.raw32", label="external payload",
                          expected_path=expected)

    def test_signed_lower_twenty_bit_fields_and_complex_convention(self) -> None:
        codes = [(0, 0), (511, -512), (-512, 511), (1, -1)]
        payload = b"".join(
            struct.pack(
                "<I",
                0xABC00000 | ((b & 0x3FF) << 10) | (a & 0x3FF),
            )
            for a, b in codes
        )

        metrics = independent_metrics(payload, expected_samples=len(codes))

        self.assertEqual(metrics["sample_count"], 4)
        self.assertEqual(metrics["unique_signed_ab_pair_count"], 4)
        self.assertEqual(metrics["signed_a_code_min"], -512)
        self.assertEqual(metrics["signed_a_code_max"], 511)
        self.assertEqual(metrics["signed_b_code_min"], -512)
        self.assertEqual(metrics["signed_b_code_max"], 511)
        # Q is deliberately the negated B field in the CAP20 replay convention.
        self.assertAlmostEqual(
            metrics["normalized_complex_mean"]["imag"],
            sum(-b / 512.0 for _, b in codes) / len(codes),
        )

    def test_attempt_03_receipt_chain_replays_without_primary_analyzer(self) -> None:
        batch = ROOT / "evidence" / "physical" / "rawburst-0.1.9-acqdiag-20261201"
        attempt = batch / "attempt-03"
        run = attempt / "run"

        report = verify(
            run / "run-order.json",
            run / "analysis.json",
            attempt / "preregistration.json",
            attempt / "installation.json",
            attempt / "restoration.json",
        )

        self.assertEqual(report["result"], "PASS")
        self.assertEqual(report["gates"]["all_eight_payload_hashes_and_crc32"], "PASS")
        self.assertEqual(report["gates"]["all_eight_metric_rows_match_primary_analysis"], "PASS")
        self.assertEqual(report["gates"]["installation_exact_target_readback"], "PASS")
        self.assertEqual(report["gates"]["restoration_exact_c_image_readback"], "PASS")
        self.assertEqual(report["gates"]["final_a_b_c_radio_off"], "PASS")
        self.assertEqual(len(report["capture_results"]), 8)
        self.assertEqual(len(report["pair_results"]), 4)
        self.assertEqual(
            {row["primary_analysis_max_abs_float_difference"]
             for row in report["capture_results"]},
            {0.0},
        )


if __name__ == "__main__":
    unittest.main()
