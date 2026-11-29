import json
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.askiq import (  # noqa: E402
    analyze_link_receipt,
    compare_estimator_mode_analyses,
    complex_vector_separation,
    estimator_spectrum,
    lag_correlation,
    symbol_level_separation,
)


class AskIqAnalysisTests(unittest.TestCase):
    def test_mode_comparison_summarizes_equal_count_physical_receipts(self):
        def load(name):
            return json.loads((ROOT / name).read_text(encoding="utf-8"))

        mode0 = [
            load("evidence/offline/board-b-profile0-rxmom-rx0111-spectrum-analysis.json"),
            load("evidence/offline/board-b-profile0-rxmode0-rx0111-rep2-spectrum-analysis.json"),
        ]
        mode1 = [
            load("evidence/offline/board-b-profile0-rxmode1-rx0112-spectrum-analysis.json"),
            load("evidence/offline/board-b-profile0-rxmode1-rx0112-rep2-spectrum-analysis.json"),
        ]
        result = compare_estimator_mode_analyses(mode0, mode1)
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["mode_0"]["capture_pair_count"], 5)
        self.assertEqual(result["mode_1"]["capture_pair_count"], 5)
        self.assertEqual(result["mode_0"]["e4_crc_valid_frames"], 5)
        self.assertEqual(result["mode_1"]["e4_crc_valid_frames"], 5)
        self.assertEqual(result["mode_0"]["cf32_magnitude_crc_valid_frames"], 0)
        self.assertEqual(result["mode_1"]["cf32_magnitude_crc_valid_frames"], 0)
        self.assertIn("not held-out decodes", result["mode_1_minus_mode_0"]["interpretation"])

    def test_direct_physical_link_receipt_reports_separate_estimator_spectra(self):
        receipt = ROOT / (
            "evidence/physical/link/"
            "board-b-profile0-rxmom-rx0111-20261129T1136Z.ask-link.json"
        )
        analysis = analyze_link_receipt(receipt)
        self.assertEqual(analysis["result"], "PASS")
        self.assertFalse(analysis["hardware_accessed"])
        self.assertEqual(analysis["pair_count"], 2)
        self.assertFalse(Path(analysis["link_receipt"]).is_absolute())
        for pair in analysis["pairs"]:
            self.assertEqual(pair["active_replay"]["e4_result"], "PASS")
            self.assertEqual(pair["active_replay"]["cf32_magnitude_result"], "FAIL")
            spectra = pair["spectral_characterization"]
            self.assertFalse(Path(pair["inputs"]["active_capture"]).is_absolute())
            self.assertIn("not RF carrier offset", spectra["frequency_axis_basis"])
            self.assertEqual(
                spectra["active"]["cf32_complex_iqest"]["sample_count"], 2048,
            )
            self.assertEqual(
                spectra["active"]["e4_raw_statistic"]["sample_count"], 512,
            )
            self.assertAlmostEqual(
                spectra["active"]["cf32_complex_iqest"]["sample_rate_hz"]
                / spectra["active"]["e4_raw_statistic"]["sample_rate_hz"],
                4.0,
            )
            self.assertIn(
                "below_1_symbol_rate",
                spectra["active"]["cf32_complex_iqest"]["symbol_rate_bands"],
            )

    def test_estimator_spectrum_finds_complex_tone_and_conserves_power(self):
        count = 1024
        rate = 1024.0
        frequency = 37.0
        n = np.arange(count)
        signal = 0.25 - 0.5j + 2.0 * np.exp(2j * np.pi * frequency * n / rate)
        result = estimator_spectrum(signal, rate, symbol_rate_hz=32.0)
        self.assertAlmostEqual(result["sample_mean"]["i"], 0.25, places=12)
        self.assertAlmostEqual(result["sample_mean"]["q"], -0.5, places=12)
        self.assertAlmostEqual(result["mean_removed_power"], 4.0, places=12)
        self.assertAlmostEqual(result["periodogram_integrated_power"], 4.0, places=10)
        self.assertEqual(result["power_units"], "input sample units squared")
        self.assertEqual(result["peak_non_dc_frequency_hz"], frequency)
        self.assertAlmostEqual(result["frequency_resolution_hz"], 1.0)
        generated = estimator_spectrum((value for value in signal), rate)
        self.assertEqual(generated["peak_non_dc_frequency_hz"], frequency)
        band_power = sum(
            band["integrated_power"]
            for band in result["symbol_rate_bands"].values()
        )
        self.assertAlmostEqual(band_power, result["periodogram_integrated_power"], places=12)

    def test_estimator_spectrum_handles_constant_and_rejects_invalid_input(self):
        constant = estimator_spectrum(np.full(64, 3.0), 100.0)
        self.assertIsNone(constant["peak_non_dc_frequency_hz"])
        self.assertEqual(constant["mean_removed_power"], 0.0)
        for samples, rate, symbol_rate in (
                (np.ones(15), 100.0, None),
                (np.ones(32), 0.0, None),
                (np.full(32, np.nan), 100.0, None),
                (np.ones(32), 100.0, 0.0)):
            with self.subTest(rate=rate, symbol_rate=symbol_rate), self.assertRaises(ValueError):
                estimator_spectrum(samples, rate, symbol_rate)

    def test_symbol_level_measurement_uses_nonintegral_sample_timing(self):
        rate = 1103.7
        duration = 0.0304
        start = 0.137
        bits = np.asarray(([1, 0] * 20), dtype=np.uint8)
        count = int(np.ceil((start + bits.size * duration + 0.1) * rate))
        x = np.full(count, 0.2, dtype=np.float64)
        for index, bit in enumerate(bits):
            left = int(np.floor((start + index * duration) * rate))
            right = int(np.floor((start + (index + 1) * duration) * rate))
            x[left:right] = 1.0 if bit else 0.25
        result = symbol_level_separation(x, rate, start, duration, bits)
        self.assertEqual(result["mark_symbol_count"], 20)
        self.assertEqual(result["space_symbol_count"], 20)
        self.assertAlmostEqual(result["mark_median"], 1.0)
        self.assertAlmostEqual(result["space_median"], 0.25)
        self.assertEqual(result["classification_accuracy_in_sample"], 1.0)

    def test_symbol_levels_reject_truncated_frame_and_invalid_bits(self):
        with self.assertRaises(ValueError):
            symbol_level_separation(np.ones(120), 1000.0, 0.1, 0.03, [1, 0, 1])
        with self.assertRaises(ValueError):
            symbol_level_separation(np.ones(512), 1000.0, 0.1, 0.03, [0, 2])

    def test_lag_correlation_reports_exact_alignment(self):
        rng = np.random.default_rng(8266)
        x = rng.normal(size=128)
        y = np.zeros_like(x)
        y[3:] = x[:-3]
        result = lag_correlation(x, y, 8)
        self.assertEqual(result["best_lag_samples"], 3)
        self.assertAlmostEqual(result["best_pearson"], 1.0)

    def test_lag_correlation_rejects_invalid_bounds(self):
        with self.assertRaises(ValueError):
            lag_correlation([1, 2, 3], [1, 2], 0)
        with self.assertRaises(ValueError):
            lag_correlation([1, 2, 3], [1, 2, 3], 1)

    def test_complex_vector_fit_finds_rotated_synthetic_ask_direction(self):
        rate = 1200.0
        duration = 0.0304
        start = 0.12
        bits = np.asarray([1, 0] * 20, dtype=np.uint8)
        count = int(np.ceil((start + bits.size * duration + 0.1) * rate))
        rng = np.random.default_rng(8266)
        dc = 0.3 - 0.2j
        phase = 1.15
        off = dc + (rng.normal(0, 0.002, count) + 1j * rng.normal(0, 0.002, count))
        active = off.copy()
        for index, bit in enumerate(bits):
            left = int(np.floor((start + index * duration) * rate))
            right = int(np.floor((start + (index + 1) * duration) * rate))
            level = 1.0 if bit else 0.12
            active[left:right] += level * np.exp(1j * phase)
        result = complex_vector_separation(
            active, off, rate, rate, start, duration, bits,
        )
        self.assertEqual(result["result"], "EXPLORATORY")
        self.assertAlmostEqual(result["mark_minus_space_vector"]["phase_degrees"],
                               np.degrees(phase), delta=1.0)
        self.assertGreater(result["active_projection"]["classification_accuracy_in_sample"], 0.98)
        self.assertGreater(result["active_projection"]["d_prime_in_sample"], 20.0)
        self.assertAlmostEqual(
            result["radio_off_projection_same_frame_timing"]["classification_accuracy_in_sample"],
            0.5,
            delta=0.1,
        )

    def test_complex_vector_fit_rejects_zero_separation(self):
        rate = 1000.0
        count = 2048
        x = np.ones(count, dtype=np.complex128) * (0.2 + 0.3j)
        result = complex_vector_separation(
            x, x, rate, rate, 0.1, 0.03, [1, 0] * 20,
        )
        self.assertEqual(result["result"], "INCONCLUSIVE")

    def test_complex_vector_fit_rejects_nonbinary_and_single_class_bits(self):
        x = np.ones(4096, dtype=np.complex128)
        for bits in ([1, 0, 256], [1, 1, 1]):
            with self.subTest(bits=bits), self.assertRaises(ValueError):
                complex_vector_separation(x, x, 1000.0, 1000.0, 0.1, 0.03, bits)

    def test_scalar_symbol_measurement_rejects_wrapping_bit_values(self):
        with self.assertRaises(ValueError):
            symbol_level_separation(np.ones(512), 1000.0, 0.1, 0.03, [256, 0])


if __name__ == "__main__":
    unittest.main()
