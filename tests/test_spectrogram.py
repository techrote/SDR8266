from __future__ import annotations

import unittest
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.spectrogram import finite_spectrogram


class FiniteSpectrogramTests(unittest.TestCase):
    def test_time_centres_and_tone_change_follow_sample_indices(self):
        rate = 24_000.0
        count = 8192
        split = count // 2
        index = np.arange(count, dtype=np.float64)
        samples = np.empty(count, dtype=np.complex128)
        samples[:split] = np.exp(2j * np.pi * 1000.0 * index[:split] / rate)
        samples[split:] = np.exp(2j * np.pi * 4000.0 * index[split:] / rate)

        frequencies, times, levels = finite_spectrogram(
            samples, rate, segment_length=256, overlap=128,
        )

        self.assertEqual(levels.shape, (63, 256))
        self.assertEqual(times.size, levels.shape[0])
        self.assertAlmostEqual(times[0], 127.5 / rate)
        self.assertAlmostEqual(times[-1], (count - 128.5) / rate)
        self.assertAlmostEqual(float(np.median(np.diff(times))), 128.0 / rate)
        early_peak = frequencies[int(np.argmax(levels[2]))]
        late_peak = frequencies[int(np.argmax(levels[-3]))]
        self.assertAlmostEqual(early_peak, 1000.0, delta=50.0)
        self.assertAlmostEqual(late_peak, 4000.0, delta=50.0)

    def test_frame_budget_keeps_latest_rows_with_absolute_capture_times(self):
        rate = 2_000_000.0
        samples = np.ones(20_000, dtype=np.complex128)
        frequencies, times, levels = finite_spectrogram(
            samples, rate, segment_length=256, overlap=128, max_frames=10,
        )

        frame_count = 1 + (samples.size - 256) // 128
        first_kept_start = (frame_count - 10) * 128
        last_start = (frame_count - 1) * 128
        self.assertEqual(levels.shape, (10, 256))
        self.assertEqual(frequencies.size, 256)
        self.assertAlmostEqual(times[0], (first_kept_start + 127.5) / rate)
        self.assertAlmostEqual(times[-1], (last_start + 127.5) / rate)
        self.assertLess(times[-1], samples.size / rate)

    def test_short_record_uses_one_full_record_frame(self):
        rate = 40_000_000.0
        samples = np.exp(2j * np.pi * 3 * np.arange(37) / 37.0)

        frequencies, times, levels = finite_spectrogram(samples, rate)

        self.assertEqual(levels.shape, (1, samples.size))
        self.assertEqual(frequencies.size, samples.size)
        self.assertAlmostEqual(times[0], (samples.size - 1) / (2 * rate))

    def test_invalid_shape_rate_settings_and_nonfinite_samples_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "at least two samples"):
            finite_spectrogram(np.asarray([1.0 + 0j]), 1.0)
        with self.assertRaisesRegex(ValueError, "sample rate"):
            finite_spectrogram(np.ones(8, dtype=np.complex128), float("nan"))
        with self.assertRaisesRegex(ValueError, "overlap"):
            finite_spectrogram(np.ones(8, dtype=np.complex128), 1.0,
                               segment_length=4, overlap=4)
        with self.assertRaisesRegex(ValueError, "finite"):
            finite_spectrogram(np.asarray([1.0 + 0j, complex(float("nan"), 0)]), 1.0)


if __name__ == "__main__":
    unittest.main()
