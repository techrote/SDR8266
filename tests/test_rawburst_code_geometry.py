from __future__ import annotations

import sys
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from sdr8266.rawburst_code_geometry_batch import analyze_run_order
from sdr8266.rawburst_quality import summarize_code_geometry
from verify_rawburst_code_geometry import verify_report


def _cap20_iq(a_codes: np.ndarray, b_codes: np.ndarray) -> np.ndarray:
    return np.asarray(a_codes, dtype=np.float64) / 512.0 - 1j * (
        np.asarray(b_codes, dtype=np.float64) / 512.0
    )


class RawBurstCodeGeometryTests(unittest.TestCase):
    def test_exact_proper_square_is_circular_and_has_no_preferred_axis(self) -> None:
        iq = _cap20_iq(np.array([100, 100, -100, -100]),
                       np.array([-100, 100, -100, 100]))
        report = summarize_code_geometry(iq)
        self.assertAlmostEqual(report["circularity_coefficient"], 0.0)
        self.assertAlmostEqual(report["ellipse_eigenvalue_ratio_major_minor"], 1.0)
        self.assertIsNone(report["major_axis_orientation_radians_iq_modulo_pi"])
        self.assertEqual(report["orientation_status"], "undefined_isotropic_covariance")

    def test_short_complex_arc_is_elongated_without_tone_claim(self) -> None:
        phase = np.linspace(-0.35, 0.35, 101)
        tone = 0.25 * np.exp(1j * phase) + 0.1 - 0.05j
        a = np.clip(np.rint(tone.real * 512.0), -512, 511).astype(np.int16)
        b = np.clip(np.rint(-tone.imag * 512.0), -512, 511).astype(np.int16)
        report = summarize_code_geometry(_cap20_iq(a, b))
        self.assertGreater(report["circularity_coefficient"], 0.95)
        self.assertGreater(report["ellipse_eigenvalue_ratio_major_minor"], 10.0)
        self.assertIn("does not establish", report["scope"])

    def test_real_axis_record_reports_rank_one_shape(self) -> None:
        iq = _cap20_iq(np.array([-120, -40, 0, 70, 150]), np.zeros(5, dtype=int))
        report = summarize_code_geometry(iq)
        self.assertEqual(report["circularity_coefficient"], 1.0)
        self.assertIsNone(report["ellipse_eigenvalue_ratio_major_minor"])
        self.assertEqual(report["ellipse_ratio_status"], "infinite_rank_one")
        self.assertAlmostEqual(report["major_axis_orientation_radians_iq_modulo_pi"], 0.0)

    def test_quadrature_rotation_preserves_shape_and_rotates_orientation(self) -> None:
        base = _cap20_iq(np.array([-120, -40, 0, 70, 150]), np.zeros(5, dtype=int))
        original = summarize_code_geometry(base)
        rotated = summarize_code_geometry(1j * base)
        self.assertAlmostEqual(rotated["circularity_coefficient"],
                               original["circularity_coefficient"])
        self.assertEqual(rotated["covariance_eigenvalues_normalized_squared_minor_major"],
                         original["covariance_eigenvalues_normalized_squared_minor_major"])
        self.assertAlmostEqual(rotated["major_axis_orientation_radians_iq_modulo_pi"],
                               np.pi / 2.0)

    def test_constant_dc_has_undefined_shape_without_nan(self) -> None:
        report = summarize_code_geometry(_cap20_iq(np.array([128] * 8), np.array([-64] * 8)))
        self.assertIsNone(report["circularity_coefficient"])
        self.assertIsNone(report["ellipse_eigenvalue_ratio_major_minor"])
        self.assertIsNone(report["major_axis_orientation_radians_iq_modulo_pi"])
        self.assertEqual(report["ellipse_ratio_status"], "undefined_zero_variance")
        self.assertEqual(report["component_mean_normalized"], {"I": 0.25, "Q": 0.125})

    def test_encoded_signed_endpoints_are_counted_not_called_clipping(self) -> None:
        report = summarize_code_geometry(
            _cap20_iq(np.array([-512, 511]), np.array([-512, 511]))
        )
        occupancy = report["encoded_component_code_occupancy"]
        self.assertEqual(occupancy["signed_10_bit_endpoint_counts"]["minus_512"],
                         {"A": 1, "B": 1})
        self.assertEqual(occupancy["signed_10_bit_endpoint_counts"]["plus_511"],
                         {"A": 1, "B": 1})
        self.assertEqual(occupancy["endpoint_component_code_count"], 4)
        self.assertIn("does not establish clipping", report["scope"])

    def test_quantized_seeded_proper_noise_remains_near_circular(self) -> None:
        rng = np.random.default_rng(731)
        a = np.clip(np.rint(rng.normal(0, 70, 8192)), -512, 511).astype(np.int16)
        b = np.clip(np.rint(rng.normal(0, 70, 8192)), -512, 511).astype(np.int16)
        report = summarize_code_geometry(_cap20_iq(a, b))
        self.assertLess(report["circularity_coefficient"], 0.05)

    def test_rejects_invalid_dimension_nonfinite_nonquantized_and_range(self) -> None:
        with self.assertRaisesRegex(ValueError, "nonempty one-dimensional"):
            summarize_code_geometry(np.ones((2, 2), dtype=np.complex128))
        with self.assertRaisesRegex(ValueError, "nonempty one-dimensional"):
            summarize_code_geometry(np.array([], dtype=np.complex128))
        with self.assertRaisesRegex(ValueError, "non-finite"):
            summarize_code_geometry(np.array([np.nan + 0j]))
        with self.assertRaisesRegex(ValueError, "exact normalized"):
            summarize_code_geometry(np.array([0.1 + 0.2j]))
        with self.assertRaisesRegex(ValueError, "outside the signed 10-bit range"):
            summarize_code_geometry(np.array([1.0 + 0j]))

    def test_hash_validates_all_56_saved_captures_and_preserves_registered_result(self) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        run_order = repo_root / "evidence/physical/esp8266-matched-rx-replication-20261130/run-001/run-order.json"
        report = analyze_run_order(run_order, repo_root)
        self.assertEqual(report["capture_count"], 56)
        self.assertEqual(report["pair_count"], 28)
        self.assertEqual(report["registered_parent_result"], "INCONCLUSIVE")
        self.assertEqual(report["by_receiver"]["A"]["source_on"]["capture_count"], 14)
        self.assertEqual(report["by_receiver"]["C"]["source_off"]["capture_count"], 14)
        self.assertEqual(report["by_receiver"]["A"]["source_on_circularity_higher_pair_count"], 12)
        self.assertFalse(report["hardware_accessed"])
        verification = verify_report(
            repo_root / "evidence/offline/esp8266-matched-rx-replication-20261130-code-geometry.json",
            repo_root,
        )
        self.assertEqual(verification["result"], "PASS")
        self.assertEqual(verification["maximum_absolute_numeric_difference"], 0.0)

    def test_batch_rejects_run_order_hash_substitution(self) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        source_dir = repo_root / "evidence/physical/esp8266-matched-rx-replication-20261130/run-001"
        with tempfile.TemporaryDirectory(dir=repo_root) as temp_name:
            temp_dir = Path(temp_name)
            for name in ("run-summary.json", "analysis.json"):
                (temp_dir / name).write_bytes((source_dir / name).read_bytes())
            run_order = json.loads((source_dir / "run-order.json").read_text(encoding="utf-8"))
            run_order["captures"][0]["payload_sha256"] = "0" * 64
            copied = temp_dir / "run-order.json"
            copied.write_text(json.dumps(run_order), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "run-order payload SHA-256 mismatch"):
                analyze_run_order(copied, repo_root)


if __name__ == "__main__":
    unittest.main()
