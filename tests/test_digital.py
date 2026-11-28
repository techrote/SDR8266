import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.digital import HEADER, PREAMBLE, channel, decode_frame, encode_frame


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

    def test_crc_valid_full_frame_refines_small_cfo_estimate(self):
        payload = bytes(range(64)) + b"SDR8266 experimental synthetic link"
        sample_rate = 24000.0
        sps = 8
        tx = encode_frame(payload, sequence=7, samples_per_symbol=sps,
                          sample_rate_hz=sample_rate)
        rx = channel(tx, sample_rate, snr_db=22.0, cfo_hz=0.4, phase_rad=1.2,
                     timing_offset_samples=3, seed=8266)

        result = decode_frame(rx, samples_per_symbol=sps)

        self.assertTrue(result.frame_valid)
        self.assertEqual(result.payload, payload)
        self.assertEqual(result.sample_offset, 3)
        estimated_hz = result.cfo_cycles_per_symbol * sample_rate / sps
        self.assertAlmostEqual(estimated_hz, 0.4, delta=0.02)

    def test_positive_and_negative_cfo_are_estimated_and_corrected(self):
        payload = b"carrier offset survives"
        sample_rate = 24000.0
        sps = 8
        tx = encode_frame(payload, sequence=0xC0F0, samples_per_symbol=sps,
                          sample_rate_hz=sample_rate)
        for cfo_hz in (360.0, -360.0):
            with self.subTest(cfo_hz=cfo_hz):
                rx = channel(tx, sample_rate, snr_db=28, cfo_hz=cfo_hz,
                             phase_rad=0.83, seed=19)
                result = decode_frame(rx, samples_per_symbol=sps)
                self.assertTrue(result.frame_valid)
                self.assertEqual(result.payload, payload)
                expected_cycles_per_symbol = cfo_hz * sps / sample_rate
                self.assertAlmostEqual(result.cfo_cycles_per_symbol,
                                       expected_cycles_per_symbol, delta=0.004)

    def test_cfo_correction_resolves_phase_ambiguity_and_sample_timing(self):
        payload = b"phase and symbol timing"
        sample_rate = 24000.0
        sps = 8
        cfo_hz = -420.0
        tx = encode_frame(payload, sequence=0x180, samples_per_symbol=sps,
                          sample_rate_hz=sample_rate)
        rx = channel(tx, sample_rate, snr_db=27, cfo_hz=cfo_hz,
                     phase_rad=np.pi + 0.41, timing_offset_samples=5, seed=23)
        result = decode_frame(rx, samples_per_symbol=sps)
        self.assertTrue(result.frame_valid)
        self.assertEqual(result.payload, payload)
        self.assertEqual(result.sample_offset, 5)
        self.assertAlmostEqual(result.cfo_cycles_per_symbol,
                               cfo_hz * sps / sample_rate, delta=0.004)

    def test_short_high_snr_frame_sync_uses_normalized_preamble_score(self):
        # The payload contains the preamble a second time. A score-only search
        # can select that later duplicate after a tiny noise-driven amplitude
        # change and then fail to recover the actual frame header.
        payload = bytes.fromhex("d39100000000")
        tx = encode_frame(payload, sequence=0, samples_per_symbol=6)
        rx = channel(tx, 24000, snr_db=50, phase_rad=0.7, seed=31)
        for cfo_limit in (0.25, 0.0):
            with self.subTest(max_cfo_cycles_per_symbol=cfo_limit):
                result = decode_frame(rx, samples_per_symbol=6,
                                      max_cfo_cycles_per_symbol=cfo_limit)
                self.assertTrue(result.frame_valid)
                self.assertEqual(result.payload, payload)
                self.assertEqual(result.sequence, 0)
                self.assertEqual(result.sample_offset, 0)
                if cfo_limit == 0.0:
                    self.assertEqual(result.cfo_cycles_per_symbol, 0.0)

    def test_out_of_range_cfo_is_not_accepted_as_a_valid_frame(self):
        payload = b"outside acquisition range"
        sample_rate = 24000.0
        sps = 8
        tx = encode_frame(payload, sequence=7, samples_per_symbol=sps,
                          sample_rate_hz=sample_rate)
        # 750 Hz is 0.25 cycles/symbol, beyond this deliberately narrowed search.
        rx = channel(tx, sample_rate, snr_db=38, cfo_hz=750, phase_rad=0.2,
                     timing_offset_samples=2, seed=41)
        result = decode_frame(rx, samples_per_symbol=sps,
                              max_cfo_cycles_per_symbol=0.12)
        self.assertFalse(result.frame_valid)

    def test_crc_rejects_corruption_after_cfo_correction(self):
        payload = b"integrity"
        sample_rate = 24000.0
        sps = 6
        cfo_hz = -275.0
        timing_offset = 2
        tx = encode_frame(payload, sequence=12, samples_per_symbol=sps,
                          sample_rate_hz=sample_rate)
        rx = channel(tx, sample_rate, snr_db=50, cfo_hz=cfo_hz,
                     phase_rad=0.6, timing_offset_samples=timing_offset, seed=12)
        payload_bit = len(PREAMBLE) * 8 + HEADER.size * 8 + 3
        sample_start = timing_offset + payload_bit * sps
        rx[sample_start:sample_start + sps] *= -1
        result = decode_frame(rx, samples_per_symbol=sps)
        self.assertFalse(result.frame_valid)
        self.assertAlmostEqual(result.cfo_cycles_per_symbol,
                               cfo_hz * sps / sample_rate, delta=0.004)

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

    def test_decoder_rejects_invalid_configuration_and_nonfinite_samples(self):
        with self.assertRaisesRegex(ValueError, "samples per symbol"):
            decode_frame(np.zeros(32), samples_per_symbol=1)
        with self.assertRaisesRegex(ValueError, "max timing offset"):
            decode_frame(np.zeros(512), samples_per_symbol=8, max_timing_offset=0)
        with self.assertRaisesRegex(ValueError, "max CFO"):
            decode_frame(np.zeros(512), samples_per_symbol=8,
                         max_cfo_cycles_per_symbol=0.5)
        values = np.ones(512, dtype=np.complex128)
        values[3] = complex(float("nan"), 0.0)
        with self.assertRaisesRegex(ValueError, "finite"):
            decode_frame(values, samples_per_symbol=8)


if __name__ == "__main__":
    unittest.main()
