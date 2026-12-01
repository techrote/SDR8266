import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.ask import ASK_FRAME_PROFILES  # noqa: E402
from sdr8266.askiq_train import decode_complex_ask_training  # noqa: E402


def _fixture(*, frame=ASK_FRAME_PROFILES[0], rate=1115.0, start=173.4,
             period=33.58, phase=1.7, cfo_hz=0.0, drift_hz_s=0.0,
             dc=0.12 - 0.21j, noise_rms=0.02, seed=8266,
             sample_count=2048):
    rng = np.random.default_rng(seed)
    sample = np.arange(sample_count, dtype=np.float64)
    relative = (sample - start) / period
    symbol = np.floor(relative).astype(np.int64)
    inside = (symbol >= 0) & (symbol < 40)
    frame_bits = np.asarray(
        [(byte >> shift) & 1 for byte in frame for shift in range(7, -1, -1)],
        dtype=np.uint8,
    )
    amplitude = np.full(sample_count, 0.0, dtype=np.float64)
    levels = np.where(frame_bits == 1, 1.0, 0.32)
    amplitude[inside] = levels[symbol[inside]]
    time_s = sample / rate
    phase_axis = phase + 2.0 * np.pi * (
        cfo_hz * time_s + 0.5 * drift_hz_s * time_s * time_s
    )
    signal = amplitude * np.exp(1j * phase_axis)
    noise = (rng.standard_normal(sample_count) + 1j * rng.standard_normal(sample_count))
    iq = dc + signal + noise * noise_rms / np.sqrt(2.0)
    baseline_noise = (
        rng.standard_normal(sample_count) + 1j * rng.standard_normal(sample_count)
    )
    baseline = dc + baseline_noise * noise_rms / np.sqrt(2.0)
    return iq.astype(np.complex128), baseline.astype(np.complex128)


class ComplexAskTrainingDecoderTests(unittest.TestCase):
    def test_decodes_profiles_from_training_only_and_held_out_crc(self):
        for profile_id, frame in ASK_FRAME_PROFILES.items():
            with self.subTest(profile=profile_id):
                iq, baseline = _fixture(frame=frame, seed=100 + profile_id)
                result = decode_complex_ask_training(
                    iq, 1115.0, baseline_iq=baseline, expected_frame=frame,
                )
                self.assertEqual(result["result"], "PASS")
                self.assertTrue(result["crc_valid"])
                self.assertTrue(result["expected_frame_match"])
                self.assertFalse(result["payload_used_for_fit"])
                self.assertEqual(result["training_symbols"]["count"], 16)
                self.assertEqual(result["training_symbols"]["preamble_errors"], 0)
                self.assertLessEqual(result["training_symbols"]["sync_errors"], 1)

    def test_global_phase_and_dc_offset_are_removed_with_matched_control(self):
        iq, baseline = _fixture(phase=-2.3, dc=-0.31 + 0.27j, seed=110)
        result = decode_complex_ask_training(
            iq, 1115.0, baseline_iq=baseline, expected_frame=ASK_FRAME_PROFILES[0],
        )
        self.assertEqual(result["result"], "PASS")
        self.assertAlmostEqual(result["baseline_mean_removed"]["i"], -0.31, delta=0.01)
        self.assertAlmostEqual(result["baseline_mean_removed"]["q"], 0.27, delta=0.01)

    def test_cfo_and_linear_phase_drift_are_fitted_from_training_marks(self):
        iq, baseline = _fixture(
            phase=0.41, cfo_hz=2.0, drift_hz_s=0.45,
            noise_rms=0.035, seed=120,
        )
        result = decode_complex_ask_training(
            iq, 1115.0, baseline_iq=baseline, expected_frame=ASK_FRAME_PROFILES[0],
        )
        self.assertEqual(result["result"], "PASS")
        self.assertAlmostEqual(result["phase_fit"]["cfo_hz_at_frame_start"], 2.0,
                               delta=0.35)
        self.assertAlmostEqual(result["phase_fit"]["linear_frequency_drift_hz_per_s"],
                               0.45, delta=0.8)

    def test_fractional_start_and_symbol_rate_error_are_searched(self):
        iq, baseline = _fixture(
            start=181.45, period=33.88, cfo_hz=-1.1, drift_hz_s=0.2,
            noise_rms=0.04, seed=130,
        )
        result = decode_complex_ask_training(
            iq, 1115.0, baseline_iq=baseline, expected_frame=ASK_FRAME_PROFILES[1],
        )
        self.assertEqual(result["result"], "PASS")
        self.assertLess(abs(result["frame_start_sample_estimate"] - 181.45), 2.0)
        self.assertLess(abs(result["period_samples"] - 33.88), 0.08)

    def test_training_solution_is_identical_when_payload_changes(self):
        seed = 140
        iq0, baseline = _fixture(frame=ASK_FRAME_PROFILES[0], seed=seed)
        iq1, _ = _fixture(frame=ASK_FRAME_PROFILES[1], seed=seed)
        result0 = decode_complex_ask_training(iq0, 1115.0, baseline_iq=baseline)
        result1 = decode_complex_ask_training(iq1, 1115.0, baseline_iq=baseline)
        self.assertEqual(result0["result"], "PASS")
        self.assertEqual(result1["result"], "PASS")
        self.assertEqual(result0["frame_start_sample_estimate"],
                         result1["frame_start_sample_estimate"])
        self.assertEqual(result0["period_samples"], result1["period_samples"])
        self.assertEqual(result0["phase_fit"], result1["phase_fit"])
        self.assertEqual(result0["decoded_bytes"], ASK_FRAME_PROFILES[0].hex())
        self.assertEqual(result1["decoded_bytes"], ASK_FRAME_PROFILES[1].hex())

    def test_noise_only_control_does_not_produce_crc_frame(self):
        iq, baseline = _fixture(frame=ASK_FRAME_PROFILES[0], noise_rms=0.5, seed=150)
        # Remove the frame while retaining the same complex offset/noise scale.
        rng = np.random.default_rng(151)
        no_frame = baseline + (
            rng.standard_normal(baseline.size) + 1j * rng.standard_normal(baseline.size)
        ) * 0.5
        result = decode_complex_ask_training(
            no_frame, 1115.0, baseline_iq=baseline,
        )
        self.assertFalse(result["crc_valid"])
        self.assertNotEqual(result["result"], "PASS")

    def test_corrupted_held_out_crc_is_rejected(self):
        bad_frame = bytearray(ASK_FRAME_PROFILES[0])
        bad_frame[-1] ^= 0x01
        iq, baseline = _fixture(frame=bytes(bad_frame), seed=160)
        result = decode_complex_ask_training(
            iq, 1115.0, baseline_iq=baseline,
        )
        self.assertEqual(result["result"], "CRC_FAIL")
        self.assertFalse(result["crc_valid"])

    def test_validation_rejects_bad_rate_and_expected_frame(self):
        iq, baseline = _fixture(seed=170)
        for rate in (0.0, float("nan"), True):
            with self.subTest(rate=rate), self.assertRaises(ValueError):
                decode_complex_ask_training(iq, rate, baseline_iq=baseline)
        bad = bytes((0x55, 0xD3, 0x01, 0xA5, 0x00))
        with self.assertRaises(ValueError):
            decode_complex_ask_training(iq, 1115.0, expected_frame=bad)


if __name__ == "__main__":
    unittest.main()
