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

from analyze_rawburst_tonefit import analyze  # noqa: E402
from sdr8266.rawburst_replay import (  # noqa: E402
    CAP20_CONVENTION,
    CAP20_ENCODING,
    CAP20_NORMALIZATION,
)
from sdr8266.rawburst_tonefit import fit_complex_tone  # noqa: E402


def _pack_cap20(iq: np.ndarray) -> bytes:
    words: list[int] = []
    for value in iq:
        i = int(np.clip(np.rint(value.real * 512), -512, 511))
        b = int(np.clip(np.rint(-value.imag * 512), -512, 511))
        words.append(((b & 0x3FF) << 10) | (i & 0x3FF))
    packed = sum(word << (20 * index) for index, word in enumerate(words))
    return packed.to_bytes((20 * len(words) + 7) // 8, "little")


class RawburstToneFitTests(unittest.TestCase):
    def test_recovers_fractional_bin_tone_with_large_dc(self) -> None:
        count = 4096
        frequency = 0.13712345
        index = np.arange(count, dtype=np.float64)
        iq = 1.2 - 0.7j + 0.04 * np.exp(1j * (2 * np.pi * frequency * index + 0.8))

        report = fit_complex_tone(iq, 40_000_000.0)

        self.assertAlmostEqual(report["single_tone_model"]["frequency_cycles_per_sample"],
                               frequency, delta=1e-9)
        self.assertAlmostEqual(report["fit"]["explained_fraction_of_centered_power"],
                               1.0, delta=1e-10)
        self.assertFalse(report["sample_rate_is_physical_measurement"])

    def test_stronger_of_two_orthogonal_tones_is_selected(self) -> None:
        count = 2048
        index = np.arange(count, dtype=np.float64)
        dominant = 128 / count
        weaker = -333 / count
        iq = (0.3 + 0.2j
              + 0.7 * np.exp(2j * np.pi * dominant * index)
              + 0.35j * np.exp(2j * np.pi * weaker * index))

        report = fit_complex_tone(iq, 24_000.0)

        self.assertAlmostEqual(report["single_tone_model"]["frequency_cycles_per_sample"],
                               dominant, delta=2e-7)
        self.assertAlmostEqual(report["fit"]["explained_fraction_of_centered_power"],
                               0.8, delta=3e-7)

    def test_signed_frequency_and_nyquist_edge(self) -> None:
        count = 2048
        frequency = -0.4997
        index = np.arange(count, dtype=np.float64)
        iq = -0.13j + 0.6 * np.exp(2j * np.pi * frequency * index)
        report = fit_complex_tone(iq, 1.0, oversample=8)
        self.assertAlmostEqual(report["single_tone_model"]["frequency_cycles_per_sample"],
                               frequency, delta=2e-7)

    def test_noise_only_returns_descriptive_fit_without_detection_claim(self) -> None:
        rng = np.random.default_rng(4302)
        iq = rng.normal(size=2048) + 1j * rng.normal(size=2048)
        report = fit_complex_tone(iq, 40_000_000.0)
        self.assertIn("search bias", report["interpretation"])
        self.assertGreaterEqual(report["fit"]["explained_fraction_of_centered_power"], 0.0)
        self.assertLess(report["fit"]["explained_fraction_of_centered_power"], 0.03)

    def test_rejects_invalid_inputs_and_unidentifiable_near_dc_search(self) -> None:
        tone = np.exp(2j * np.pi * np.arange(32) / 8)
        with self.assertRaisesRegex(ValueError, "at least 16"):
            fit_complex_tone(tone[:15], 1000.0)
        with self.assertRaisesRegex(ValueError, "sample rate"):
            fit_complex_tone(tone, float("inf"))
        with self.assertRaisesRegex(ValueError, "oversample"):
            fit_complex_tone(tone, 1000.0, oversample=True)
        with self.assertRaisesRegex(ValueError, "at least 1/sample_count"):
            fit_complex_tone(tone, 1000.0, minimum_frequency_cycles_per_sample=0.001)
        with self.assertRaisesRegex(ValueError, "nonzero finite AC"):
            fit_complex_tone(np.ones(32, dtype=np.complex128), 1000.0)

    def test_refinement_respects_caller_minimum_frequency_bound(self) -> None:
        count = 2048
        minimum = 0.05
        index = np.arange(count, dtype=np.float64)
        for frequency in (0.05001, -0.05001):
            with self.subTest(frequency=frequency):
                iq = 0.2j + 0.7 * np.exp(2j * np.pi * frequency * index)
                report = fit_complex_tone(
                    iq, 1.0,
                    minimum_frequency_cycles_per_sample=minimum,
                )
                fitted = report["single_tone_model"]["frequency_cycles_per_sample"]
                self.assertGreaterEqual(abs(fitted), minimum)
                self.assertAlmostEqual(fitted, frequency, delta=3e-6)

    def test_cap20_analysis_requires_receipt_and_binds_hashes(self) -> None:
        count = 256
        index = np.arange(count, dtype=np.float64)
        frequency = 17 / count
        iq = 0.12 + 0.1j + 0.5 * np.exp(2j * np.pi * frequency * index)
        payload = _pack_cap20(iq)
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            payload_path = directory / "capture.cap20"
            receipt_path = Path(f"{payload_path}.capture.json")
            payload_path.write_bytes(payload)
            receipt = {
                "result": "PASS",
                "encoding": CAP20_ENCODING,
                "complex_convention": CAP20_CONVENTION,
                "normalization": CAP20_NORMALIZATION,
                "sample_rate_hz_user_supplied": 40_000_000.0,
                "sample_rate_is_physical_measurement": False,
                "sample_count": count,
                "payload_bytes": len(payload),
                "payload_sha256": hashlib.sha256(payload).hexdigest().upper(),
                "radio_state_after_capture": "off",
                "continuity_status": "finite test record; sample clock unmeasured",
                "claim_class": "PHYSICAL-FINITE-RAWBURST",
            }
            receipt_path.write_text(json.dumps(receipt), encoding="utf-8")

            report = analyze(payload_path)

        self.assertEqual(report["result"], "DESCRIPTIVE")
        self.assertFalse(report["hardware_accessed"])
        self.assertEqual(report["input"]["payload_sha256"], receipt["payload_sha256"])
        self.assertAlmostEqual(report["analysis"]["single_tone_model"][
            "frequency_cycles_per_sample"], frequency, delta=2e-7)

    def test_cli_analyzer_rejects_missing_capture_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "capture.cap20"
            path.write_bytes(b"\x00" * 40)
            with self.assertRaisesRegex(ValueError, "receipt is required"):
                analyze(path)


if __name__ == "__main__":
    unittest.main()
