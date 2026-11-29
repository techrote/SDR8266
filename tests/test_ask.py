import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.ask import (  # noqa: E402
    FIXED_FRAME,
    ASK_FRAME_PROFILES,
    ASK_FRAME_PROFILE_NAMES,
    FRAME_DURATION_S,
    HARD_TX_WINDOW_MS,
    SYMBOL_DURATION_S,
    SYMBOL_RATE_BPS,
    byte_bits,
    crc8,
    decode_ask_envelope,
    decode_ask_frame,
    frame_bits,
    get_ask_frame_profile,
    synthesize_ask_capture,
)


class AskTests(unittest.TestCase):
    def test_fixed_frame_crc_and_timing_fit_inside_hard_window(self):
        self.assertEqual(FIXED_FRAME.hex(), "55d301a5f5")
        self.assertEqual(crc8(FIXED_FRAME[1:4]), FIXED_FRAME[4])
        self.assertEqual(len(frame_bits()), 40)
        self.assertEqual(byte_bits(0xA5), [1, 0, 1, 0, 0, 1, 0, 1])
        self.assertAlmostEqual(SYMBOL_RATE_BPS, 100.0 / 3.0)
        self.assertAlmostEqual(FRAME_DURATION_S, 1.2)
        self.assertLess(FRAME_DURATION_S * 1000, HARD_TX_WINDOW_MS)

    def test_allowlisted_profiles_have_independent_crc_and_decode(self):
        self.assertEqual(
            {key: value.hex() for key, value in ASK_FRAME_PROFILES.items()},
            {0: "55d301a5f5", 1: "55d3023c0c", 2: "55d3039646"},
        )
        self.assertEqual(set(ASK_FRAME_PROFILE_NAMES), {0, 1, 2})
        for profile_id, frame in ASK_FRAME_PROFILES.items():
            with self.subTest(profile_id=profile_id):
                iq = synthesize_ask_capture(35700.0, frame=frame, noise_rms=0.002)
                result = decode_ask_frame(iq, 35700.0, expected_frame=frame)
                self.assertEqual(result["result"], "PASS", result)
                self.assertTrue(result["crc_valid"])
                self.assertTrue(result["expected_frame_match"])
                self.assertEqual(result["decoded_bytes"], frame[1:].hex())

    def test_crc_valid_other_profile_is_not_a_match_but_crc_stays_valid(self):
        iq = synthesize_ask_capture(35700.0, frame=ASK_FRAME_PROFILES[1], noise_rms=0.001)
        result = decode_ask_frame(iq, 35700.0, expected_frame=FIXED_FRAME)
        self.assertEqual(result["result"], "INCONCLUSIVE")
        self.assertTrue(result["crc_valid"])
        self.assertFalse(result["expected_frame_match"])

    def test_one_measured_sync_bit_error_can_pass_only_with_exact_profile_and_crc(self):
        frame = ASK_FRAME_PROFILES[0]
        observed = bytes((frame[0], frame[1] ^ 0x01, *frame[2:]))
        iq = synthesize_ask_capture(35700.0, frame=observed, noise_rms=0.0005)
        result = decode_ask_frame(iq, 35700.0, expected_frame=frame)
        self.assertEqual(result["result"], "PASS", result)
        self.assertTrue(result["crc_valid"])
        self.assertTrue(result["expected_frame_match"])
        self.assertEqual(result["sync_errors"], 1)

    def test_profile_lookup_fails_closed(self):
        for profile_id in (-1, 3, True, "1"):
            with self.subTest(profile_id=profile_id), self.assertRaises(ValueError):
                get_ask_frame_profile(profile_id)

    def test_zero_symbols_gate_carrier_off(self):
        iq = synthesize_ask_capture(
            35700.0, sample_count=4096, frame_start_s=0.0,
            carrier_hz=0.0, phase_rad=0.0, noise_rms=0.0,
        )
        samples_per_symbol = round(35700.0 * SYMBOL_DURATION_S)
        space_level = abs(iq[samples_per_symbol // 2])
        mark_level = abs(iq[samples_per_symbol + samples_per_symbol // 2])
        self.assertEqual(space_level, 0.0)
        self.assertGreater(mark_level, 0.0)

    def test_fixed_payload_survives_carrier_phase_noise_and_clock_offset(self):
        for seed, symbol_duration, carrier, phase, noise in (
            (1, 0.02910, -9100.0, 2.4, 0.005),
            (2, 0.03000, 7200.0, -0.8, 0.008),
            (3, 0.03090, 14200.0, 0.3, 0.010),
        ):
            with self.subTest(seed=seed):
                iq = synthesize_ask_capture(
                    35700.0,
                    frame_start_s=0.0037,
                    symbol_duration_s=symbol_duration,
                    carrier_hz=carrier,
                    phase_rad=phase,
                    noise_rms=noise,
                    seed=seed,
                )
                result = decode_ask_frame(iq, 35700.0)
                self.assertEqual(result["result"], "PASS", result)
                self.assertTrue(result["crc_valid"])
                self.assertTrue(result["preamble_fully_captured"])
                self.assertTrue(result["fixed_frame_match"])
                self.assertEqual(result["decoded_bytes"], "d301a5f5")

    def test_corrupted_crc_cannot_pass(self):
        bad_frame = FIXED_FRAME[:-1] + bytes((FIXED_FRAME[-1] ^ 0x80,))
        iq = synthesize_ask_capture(35700.0, frame=bad_frame, noise_rms=0.0005)
        result = decode_ask_frame(iq, 35700.0)
        self.assertEqual(result["result"], "INCONCLUSIVE")
        self.assertTrue(result["frame_detected"])
        self.assertFalse(result["crc_valid"])

    def test_real_envelope_decoder_handles_sparse_receiver_cadence(self):
        sample_rate_hz = 511.443549418233
        iq = synthesize_ask_capture(
            sample_rate_hz,
            sample_count=1024,
            frame_start_s=0.05,
            symbol_duration_s=0.03012,
            carrier_hz=0.0,
            amplitude=1.0,
            noise_rms=0.015,
            seed=112,
        )
        result = decode_ask_envelope(np.abs(iq), sample_rate_hz)
        self.assertEqual(result["result"], "PASS", result)
        self.assertEqual(result["metric_source"], "real_envelope")
        self.assertEqual(result["decoded_bytes"], "d301a5f5")

    def test_incomplete_frame_and_noise_only_do_not_pass(self):
        short = synthesize_ask_capture(35700.0, sample_count=2200, noise_rms=0.0005)
        self.assertNotEqual(decode_ask_frame(short, 35700.0)["result"], "PASS")

        rng = np.random.default_rng(44)
        noise = (rng.normal(0, 0.0005, 4096) + 1j * rng.normal(0, 0.0005, 4096))
        noise_result = decode_ask_frame(noise, 35700.0)
        self.assertNotEqual(noise_result["result"], "PASS")
        self.assertFalse(noise_result["crc_valid"])

    def test_decoder_rejects_invalid_rate_and_nonfinite_or_short_iq(self):
        with self.assertRaises(ValueError):
            decode_ask_frame(np.ones(128, dtype=np.complex64), 0)
        with self.assertRaises(ValueError):
            decode_ask_frame(np.ones(63, dtype=np.complex64), 35700.0)
        bad = np.ones(128, dtype=np.complex64)
        bad[4] = complex(float("nan"), 0)
        with self.assertRaises(ValueError):
            decode_ask_frame(bad, 35700.0)


if __name__ == "__main__":
    unittest.main()
