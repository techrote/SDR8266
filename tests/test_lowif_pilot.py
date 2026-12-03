from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT))

from research.lowif_pilot import (  # noqa: E402
    DEFAULT_SAMPLE_COUNT,
    DEFAULT_SAMPLE_RATE_HZ,
    run_lowif_envelope_screen,
)
from sdr8266.pilot import (  # noqa: E402
    FIXED_VECTOR_PILOT_CODE_BITS,
    analyze_iq_magnitude_code_sequence,
)


class LowIfPilotTests(unittest.TestCase):
    def test_magnitude_fit_recovers_timing_with_residual_phase_rotation(self) -> None:
        sample_rate_hz = DEFAULT_SAMPLE_RATE_HZ
        sample_count = DEFAULT_SAMPLE_COUNT
        time_s = np.arange(sample_count, dtype=np.float64) / sample_rate_hz
        start_s = 0.183
        period_s = 0.1002
        indices = np.floor((time_s - start_s) / period_s).astype(np.int64)
        code = np.fromiter((int(bit) for bit in FIXED_VECTOR_PILOT_CODE_BITS), dtype=np.float64)
        inside = (indices >= 0) & (indices < code.size)
        envelope = np.ones(sample_count, dtype=np.float64)
        envelope[inside] = np.where(code[indices[inside]] == 1.0, 0.70, 1.0)
        rng = np.random.default_rng(8266)
        phase = 2.0 * np.pi * 317.0 * time_s - 1.1
        iq = envelope * np.exp(1j * phase)
        iq += 0.08 * (rng.normal(size=sample_count) + 1j * rng.normal(size=sample_count))

        fit = analyze_iq_magnitude_code_sequence(iq, sample_rate_hz)

        self.assertGreater(fit["absolute_correlation"], 0.98)
        self.assertEqual(
            fit["metric_source"],
            "iq_magnitude_envelope_known_binary_code_central_window",
        )
        self.assertGreaterEqual(fit["start_offset_s"], 0.0)
        self.assertLessEqual(fit["start_offset_s"], 0.5)

    def test_envelope_screen_is_deterministic_and_labeled_synthetic(self) -> None:
        first = run_lowif_envelope_screen(trials=2, seed=8266)
        second = run_lowif_envelope_screen(trials=2, seed=8266)
        self.assertEqual(first, second)
        self.assertEqual(first["physical_claim"], "NONE_SYNTHETIC_QUALIFICATION_ONLY")
        self.assertEqual(first["result"], "PASS")
        self.assertEqual(first["sample_rate_hz"], DEFAULT_SAMPLE_RATE_HZ)
        self.assertEqual(first["sample_count"], DEFAULT_SAMPLE_COUNT)
        self.assertEqual(first["positive_control"]["pass_count"], 2)
        self.assertEqual(set(first["negative_controls"]), {
            "complex_white_noise",
            "slow_complex_drift",
            "narrowband_tone_plus_noise",
            "unrelated_balanced_31_chip_envelope",
            "repeated_8_chip_envelope",
        })

    def test_envelope_screen_requires_room_for_search_and_full_code(self) -> None:
        with self.assertRaisesRegex(ValueError, "full code and start-search"):
            run_lowif_envelope_screen(
                trials=1, sample_rate_hz=DEFAULT_SAMPLE_RATE_HZ, sample_count=3000,
            )


if __name__ == "__main__":
    unittest.main()
