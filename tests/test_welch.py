from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.formats import write_cf32
from sdr8266.welch import analyze_capture_welch, welch_psd


class WelchPsdTests(unittest.TestCase):
    def test_tone_peak_and_integrated_power_are_correct_with_overlap_and_zero_padding(self):
        rate = 2048.0
        amplitude = 0.7
        count = 8192
        time_s = np.arange(count) / rate
        tone_hz = 320.0
        samples = amplitude * np.exp(2j * np.pi * tone_hz * time_s)

        frequencies, density = welch_psd(
            samples, rate, segment_length=256, overlap=128, nfft=512,
        )
        self.assertAlmostEqual(
            float(frequencies[int(np.argmax(density))]), tone_hz,
            delta=rate / 512,
        )
        integrated = float(np.sum(density) * (rate / 512))
        self.assertAlmostEqual(integrated, amplitude ** 2, delta=1e-12)

    def test_seeded_complex_white_noise_integrates_to_sample_power(self):
        rng = np.random.default_rng(8266)
        samples = (rng.standard_normal(65_536) + 1j * rng.standard_normal(65_536)) / np.sqrt(2)
        frequencies, density = welch_psd(
            samples, 96_000.0, segment_length=512, overlap=256,
        )
        self.assertEqual(frequencies.size, density.size)
        self.assertAlmostEqual(
            float(np.sum(density) * (96_000.0 / 512)),
            float(np.mean(np.abs(samples) ** 2)), delta=0.02,
        )

    def test_segment_mean_removal_removes_constant_complex_power(self):
        rate = 8000.0
        samples = np.full(4096, 0.5 + 0.25j, dtype=np.complex128)
        _, preserved = welch_psd(
            samples, rate, segment_length=128, overlap=64,
        )
        _, removed = welch_psd(
            samples, rate, segment_length=128, overlap=64,
            remove_segment_mean=True,
        )
        self.assertAlmostEqual(float(np.sum(preserved) * (rate / 128)), 0.3125, places=12)
        self.assertEqual(float(np.sum(removed)), 0.0)

    def test_validation_rejects_bad_sizes_rates_samples_and_flags(self):
        samples = np.ones(32, dtype=np.complex128)
        invalid = (
            (0.0, {}, "sample rate"),
            (float("nan"), {}, "sample rate"),
            (1000.0, {"segment_length": 7}, "at least 8"),
            (1000.0, {"segment_length": 16, "overlap": 16}, "overlap"),
            (1000.0, {"segment_length": 16, "nfft": 8}, "at least segment_length"),
            (1000.0, {"segment_length": 16, "nfft": 65_537}, "resource limit"),
            (1000.0, {"segment_length": 16, "remove_segment_mean": 1}, "boolean"),
        )
        for rate, options, message in invalid:
            with self.subTest(rate=rate, options=options):
                with self.assertRaisesRegex(ValueError, message):
                    welch_psd(samples, rate, **options)
        with self.assertRaisesRegex(ValueError, "at least segment_length"):
            welch_psd(samples[:8], 1000.0, segment_length=16)
        bad = samples.copy()
        bad[0] = complex(float("inf"), 0.0)
        with self.assertRaisesRegex(ValueError, "finite"):
            welch_psd(bad, 1000.0, segment_length=16)

    def test_capture_report_requires_explicit_rate_and_binds_payload_metadata(self):
        rate = 16_000.0
        samples = 0.25 * np.exp(2j * np.pi * 1000 * np.arange(4096) / rate)
        with tempfile.TemporaryDirectory() as temporary:
            path, sidecar = write_cf32(
                Path(temporary) / "fixture.cf32", samples, rate,
                {"sample_rate_basis": "generated fixture"},
            )
            report = analyze_capture_welch(
                path, 32_000.0, segment_length=256, overlap=128,
            )
            self.assertEqual(report["input"]["sample_rate_hz"], 32_000.0)
            self.assertEqual(report["input"]["sample_rate_from_metadata_ignored"], rate)
            self.assertEqual(report["input"]["receipt_or_metadata_sha256"],
                             __import__("hashlib").sha256(sidecar.read_bytes()).hexdigest().upper())
            self.assertEqual(report["transform"]["segment_count"], 31)
            self.assertEqual(report["scientific_disposition"], "DESCRIPTIVE_ONLY")

    def test_cli_writes_a_portable_report_without_overwriting_inputs(self):
        rate = 8000.0
        samples = np.exp(2j * np.pi * 1000 * np.arange(1024) / rate)
        with tempfile.TemporaryDirectory() as temporary:
            path, _ = write_cf32(Path(temporary) / "fixture.cf32", samples, rate)
            output = Path(temporary) / "fixture.psd.json"
            result = subprocess.run(
                [sys.executable, str(ROOT / "tools" / "analyze_capture_welch.py"),
                 str(path), "--sample-rate-hz", str(rate), "--segment-length", "128",
                 "--output", str(output)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            summary = json.loads(result.stdout)
            report = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(summary["result"], "PASS")
            self.assertEqual(report["input"]["payload_file"], path.name)
            self.assertEqual(report["transform"]["segment_count"], 15)
            self.assertEqual(len(report["transform"]["bins"]), 128)
            preserved = output.read_bytes()
            repeated = subprocess.run(
                [sys.executable, str(ROOT / "tools" / "analyze_capture_welch.py"),
                 str(path), "--sample-rate-hz", str(rate), "--segment-length", "128",
                 "--output", str(output)],
                capture_output=True, text=True, check=False,
            )
            self.assertNotEqual(repeated.returncode, 0)
            self.assertIn("output exists", repeated.stderr)
            self.assertEqual(output.read_bytes(), preserved)


if __name__ == "__main__":
    unittest.main()
