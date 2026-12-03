from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from research.lowif_model import (  # noqa: E402
    make_synthetic_profile0,
    nco_phase_step,
    realized_if_hz,
)
from sdr8266.ask import decode_ask_frame  # noqa: E402


class LowIfModelTests(unittest.TestCase):
    def test_phase_step_tracks_realized_pll_offset(self) -> None:
        cpu_hz = 80_000_000
        pll_units = -102
        phase_step = nco_phase_step(cpu_hz, pll_units)
        represented_hz = phase_step * cpu_hz / (1 << 32)
        self.assertLess(abs(represented_hz - realized_if_hz(pll_units)), 0.03)
        self.assertTrue(math.isfinite(represented_hz))

    def test_profile0_roundtrips_across_cycle_counter_wrap(self) -> None:
        iq, rate, metadata = make_synthetic_profile0(counter_start=0xFFFFFF00)
        decoded = decode_ask_frame(iq, rate)
        self.assertTrue(decoded["crc_valid"])
        self.assertTrue(decoded["expected_frame_match"])
        self.assertEqual(decoded["sequence"], 1)
        self.assertEqual(decoded["payload_byte"], 0xA5)
        self.assertEqual(metadata["frame_hex"], "55d301a5f5")
        self.assertGreater(metadata["sample_count"], 64)

    def test_large_residual_if_does_not_decode_the_profile(self) -> None:
        iq, rate, _metadata = make_synthetic_profile0(frequency_error_hz=40_000.0)
        decoded = decode_ask_frame(iq, rate)
        self.assertFalse(decoded["crc_valid"])
        self.assertFalse(decoded["frame_detected"])


if __name__ == "__main__":
    unittest.main()
