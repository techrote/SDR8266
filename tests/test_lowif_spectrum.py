from __future__ import annotations

import unittest

import numpy as np

from research.lowif_spectrum import spectral_band_fractions


class LowIfSpectrumTests(unittest.TestCase):
    def test_low_frequency_tone_is_in_low_band(self) -> None:
        sample_rate = 1024.0
        time = np.arange(2048) / sample_rate
        samples = 1.0 + 0.4 * np.exp(2j * np.pi * 4.0 * time)
        result = spectral_band_fractions(samples, sample_rate, 32.0)
        self.assertGreater(result["complex"]["below_1x_symbol_fraction"], 0.999)
        self.assertLess(result["complex"]["above_4x_symbol_fraction"], 1e-10)
        self.assertGreater(result["magnitude"]["below_1x_symbol_fraction"], 0.999)

    def test_high_frequency_tone_is_in_high_band(self) -> None:
        sample_rate = 1024.0
        time = np.arange(2048) / sample_rate
        samples = 1.0 + 0.4 * np.exp(2j * np.pi * 256.0 * time)
        result = spectral_band_fractions(samples, sample_rate, 32.0)
        self.assertLess(result["magnitude"]["below_1x_symbol_fraction"], 1e-10)
        self.assertGreater(result["magnitude"]["above_4x_symbol_fraction"], 0.999)

    def test_rejects_silent_or_invalid_streams(self) -> None:
        with self.assertRaisesRegex(ValueError, "no finite AC energy"):
            spectral_band_fractions(np.ones(32, dtype=np.complex128), 1000.0, 30.0)
        with self.assertRaisesRegex(ValueError, "finite"):
            spectral_band_fractions(np.full(32, np.nan + 1j, dtype=np.complex128), 1000.0, 30.0)
        with self.assertRaisesRegex(ValueError, "at least 16"):
            spectral_band_fractions(np.ones(15, dtype=np.complex128), 1000.0, 30.0)
        with self.assertRaisesRegex(ValueError, "8x symbol rate"):
            spectral_band_fractions(np.arange(32, dtype=np.complex128), 200.0, 30.0)


if __name__ == "__main__":
    unittest.main()
