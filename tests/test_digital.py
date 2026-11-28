import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.digital import channel, decode_frame, encode_frame


class DigitalLinkTests(unittest.TestCase):
    def test_seeded_bpsk_frame_survives_noise_cfo_phase_and_timing(self):
        payload = bytes(range(64)) + b"SDR8266"
        tx = encode_frame(payload, sequence=0x8266, samples_per_symbol=8)
        rx = channel(tx, 24000, snr_db=22, cfo_hz=0.4, phase_rad=1.2,
                     timing_offset_samples=3, seed=17)
        result = decode_frame(rx, samples_per_symbol=8)
        self.assertTrue(result.frame_valid)
        self.assertEqual(result.sequence, 0x8266)
        self.assertEqual(result.payload, payload)
        self.assertEqual(result.bit_errors, 0)
        self.assertEqual(result.sample_offset, 3)

    def test_corrupted_frame_is_rejected_by_crc(self):
        tx = encode_frame(b"integrity", sequence=12, samples_per_symbol=6)
        rx = channel(tx, 24000, snr_db=50, seed=12)
        # Damage the middle of the payload while retaining valid framing timing.
        sps = 6
        symbol_index = (len(tx) // sps) // 2
        start = 3 + symbol_index * sps
        rx[start:start + sps] *= -1
        result = decode_frame(rx, samples_per_symbol=6)
        self.assertFalse(result.frame_valid)


if __name__ == "__main__":
    unittest.main()
