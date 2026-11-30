from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst_subcycle import fit_subcycle_components  # noqa: E402


def _tone_fixture(count: int, cycles_per_record: float, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    index = np.arange(count, dtype=np.float64)
    dc = 0.28 - 0.19j
    amplitude = 0.55 * np.exp(0.4j)
    frequency = cycles_per_record / count
    noise = 0.0015 * (rng.normal(size=count) + 1j * rng.normal(size=count))
    return dc + amplitude * np.exp(2j * np.pi * frequency * index) + noise


class RawburstSubcycleTests(unittest.TestCase):
    def test_profile_recovers_both_signed_subcycle_tones(self) -> None:
        count = 1024
        for cycles_per_record in (-0.78, -0.35, -0.10, 0.10, 0.35, 0.78):
            with self.subTest(cycles_per_record=cycles_per_record):
                report = fit_subcycle_components(
                    _tone_fixture(count, cycles_per_record, 9000 + int(abs(cycles_per_record) * 1000)),
                    grid_points=1025,
                    cv_folds=4,
                )
                model = report["model_comparison"]["profiled_subcycle_tone"]
                fitted_cycles = model["frequency_in_cycles_per_record"]
                self.assertAlmostEqual(fitted_cycles, cycles_per_record, delta=0.003)
                self.assertFalse(model["edge_limited"])
                self.assertFalse(model["dc_tone_identifiability"][
                    "condition_status"].startswith("rank-deficient"))
                self.assertAlmostEqual(
                    report["model_comparison"]["residual_fraction_of_centered_ac_energy"][
                        "profiled_subcycle_tone"],
                    0.0,
                    delta=6e-4,
                )

    def test_linear_complex_drift_beats_dc_on_held_out_contiguous_blocks(self) -> None:
        count = 1024
        index = np.arange(count, dtype=np.float64)
        axis = (index - (count - 1) / 2.0) / count
        rng = np.random.default_rng(431)
        noise = 0.001 * (rng.normal(size=count) + 1j * rng.normal(size=count))
        iq = 0.3 + 0.2j + (0.8 - 0.3j) * axis + noise
        report = fit_subcycle_components(iq, grid_points=513, cv_folds=4)
        cv = report["held_out_contiguous_block_residuals"][
            "mean_squared_complex_code_error_by_model"]
        self.assertLess(cv["linear_trend"], cv["dc_only"] * 0.01)
        self.assertTrue(np.isfinite(cv["profiled_subcycle_tone"]))
        self.assertEqual(len(report["held_out_contiguous_block_residuals"][
            "mean_squared_complex_code_error_by_fold"]), 4)

    def test_zero_tone_noise_and_dc_drift_remain_descriptive(self) -> None:
        count = 1024
        index = np.arange(count, dtype=np.float64)
        axis = (index - (count - 1) / 2.0) / count
        rng = np.random.default_rng(1808)
        noise = 0.01 * (rng.normal(size=count) + 1j * rng.normal(size=count))
        iq = 0.4 - 0.1j + (0.08 + 0.03j) * axis + noise
        report = fit_subcycle_components(iq, grid_points=513, cv_folds=4)
        self.assertEqual(len(report["profile"]["frequency_grid_cycles_per_sample"]), 513)
        self.assertEqual(len(report["profile"][
            "residual_fraction_of_centered_ac_energy"]), 513)
        self.assertEqual(report["profile"]["frequency_is_physical_hz"], False)
        self.assertGreaterEqual(report["independent_standard_library_grid_check"][
            "maximum_absolute_rss_fraction_difference"], 0.0)
        self.assertLess(report["independent_standard_library_grid_check"][
            "maximum_absolute_rss_fraction_difference"], 1e-10)

    def test_out_of_band_one_and_a_half_cycle_controls_hit_profile_edge(self) -> None:
        count = 1024
        index = np.arange(count, dtype=np.float64)
        for cycles_per_record in (-1.5, 1.5):
            with self.subTest(cycles_per_record=cycles_per_record):
                iq = (0.2 + 0.3j + 0.7 * np.exp(
                    2j * np.pi * cycles_per_record * index / count))
                report = fit_subcycle_components(iq, grid_points=1025, cv_folds=4)
                model = report["model_comparison"]["profiled_subcycle_tone"]
                self.assertTrue(model["edge_limited"])
                self.assertAlmostEqual(abs(model["frequency_in_cycles_per_record"]),
                                       1.0, delta=0.003)

    def test_standard_library_grid_check_matches_vectorized_profile(self) -> None:
        iq = _tone_fixture(512, -0.43, 771)
        report = fit_subcycle_components(iq, grid_points=257, cv_folds=4,
                                         scalar_grid_stride=4)
        check = report["independent_standard_library_grid_check"]
        self.assertEqual(check["checked_grid_point_count"], 65)
        self.assertLess(check["maximum_absolute_rss_fraction_difference"], 1e-10)

    def test_rejects_degenerate_and_invalid_inputs(self) -> None:
        with self.assertRaisesRegex(ValueError, "at least 32"):
            fit_subcycle_components(np.ones(16, dtype=np.complex128))
        with self.assertRaisesRegex(ValueError, "nonzero finite AC"):
            fit_subcycle_components(np.ones(64, dtype=np.complex128))
        with self.assertRaisesRegex(ValueError, "divide evenly"):
            fit_subcycle_components(np.arange(65, dtype=np.complex128), cv_folds=4)
        with self.assertRaisesRegex(ValueError, "grid_points"):
            fit_subcycle_components(np.arange(64, dtype=np.complex128), grid_points=17)
        with self.assertRaisesRegex(ValueError, "odd integer"):
            fit_subcycle_components(np.arange(64, dtype=np.complex128), grid_points=64)
        bad = np.ones(64, dtype=np.complex128)
        bad[0] = complex(float("nan"), 0)
        with self.assertRaisesRegex(ValueError, "non-finite"):
            fit_subcycle_components(bad)


if __name__ == "__main__":
    unittest.main()
