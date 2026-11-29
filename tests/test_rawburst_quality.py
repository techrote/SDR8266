from __future__ import annotations

import unittest
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

from sdr8266.rawburst_quality import (
    estimate_multilag,
    summarize_short_record,
    synthetic_amplitude_controls,
)


class RawBurstQualityTests(unittest.TestCase):
    def test_multilag_estimates_track_a_quantized_near_dc_tone(self) -> None:
        samples = np.arange(2048, dtype=np.float64)
        frequency = 6 * 976.5625 / 40_000_000
        tone = 0.05 * np.exp(2j * np.pi * frequency * samples) + 0.2 + 0.1j
        i = np.clip(np.rint(tone.real * 512), -512, 511) / 512
        q = np.clip(np.rint(tone.imag * 512), -512, 511) / 512
        estimate = estimate_multilag(i + 1j * q, (1, 2, 4, 8, 16))
        for row in estimate["lag_estimates"]:
            self.assertAlmostEqual(row["phase_slope_cycles_per_sample"], frequency,
                                   delta=8e-6)
        self.assertGreater(estimate["lag_estimates"][0]["lag_coherence"], 0.99)
        self.assertAlmostEqual(estimate["centered_rms_relative"], 0.0257, delta=0.002)

    def test_spectrum_summary_records_resolution_and_segment_variation(self) -> None:
        samples = np.arange(2048, dtype=np.float64)
        iq = 0.2 * np.exp(2j * np.pi * 0.002 * samples) + 0.15 + 0.1j
        report = summarize_short_record(iq, lags=(1, 2, 4), segment_count=4)
        self.assertEqual(report["full_record_spectrum"]["fft_length"], 2048)
        self.assertEqual(report["segmented_spectrum"]["samples_per_segment"], 512)
        self.assertAlmostEqual(
            report["segmented_spectrum"]["per_segment"][0]["bin_spacing_cycles_per_sample"],
            1 / 512,
        )
        self.assertIn("not a physical", report["scope"])

    def test_low_energy_clean_tone_is_not_inherently_unstable(self) -> None:
        report = synthetic_amplitude_controls()
        low, high = report["fixtures"]
        self.assertLess(low["median_centered_rms_relative"], 0.03)
        self.assertLess(low["median_absolute_error_cycles_per_sample"], 5e-6)
        self.assertGreater(low["minimum_lag1_coherence"], 0.99)
        self.assertGreater(high["median_centered_rms_relative"], 0.15)
        self.assertFalse(report["sample_rate_is_physical_measurement"])

    def test_multilag_rejects_invalid_offsets(self) -> None:
        with self.assertRaisesRegex(ValueError, "lags must be unique"):
            estimate_multilag(np.ones(20, dtype=np.complex128), (1, 1))
        with self.assertRaisesRegex(ValueError, "record length"):
            estimate_multilag(np.ones(20, dtype=np.complex128), (20,))


if __name__ == "__main__":
    unittest.main()
