from __future__ import annotations

import math
import struct
import sys
import unittest

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst019_bootmode_analysis import (  # noqa: E402
    decode_rawburst019,
    summarize_active_off_pair,
)


def _signed10_bits(value: int) -> int:
    return value & 0x3FF


def _pack_codes(a: int, b: int, *, upper12: int = 0) -> bytes:
    if not -512 <= a <= 511 or not -512 <= b <= 511:
        raise ValueError("fixture A/B code outside signed 10-bit range")
    word = ((upper12 & 0xFFF) << 20) | (_signed10_bits(b) << 10) | _signed10_bits(a)
    return struct.pack("<I", word)


def _repeat(a: int, b: int, count: int, *, upper12: int = 0) -> bytes:
    return _pack_codes(a, b, upper12=upper12) * count


def _sinusoid(sample_count: int, bin_index: int, amplitude_codes: int) -> bytes:
    payload = bytearray()
    for index in range(sample_count):
        phase = 2.0 * math.pi * bin_index * index / sample_count
        i_code = round(amplitude_codes * math.cos(phase))
        q_code = round(amplitude_codes * math.sin(phase))
        # Q=-B/512, so the stored B code has the opposite sign of Q.
        payload.extend(_pack_codes(i_code, -q_code))
    return bytes(payload)


class Rawburst019BootmodeAnalysisTests(unittest.TestCase):
    def test_constant_tone_like_vector_has_mean_but_zero_ac_rms(self) -> None:
        report = decode_rawburst019(_repeat(128, -64, 32), expected_sample_count=32)

        self.assertEqual(report["unique_full_u32_word_count"], 1)
        self.assertEqual(report["unique_lower20_sample_code_count"], 1)
        self.assertEqual(report["longest_full_u32_identical_run"]["sample_count"], 32)
        self.assertEqual(
            report["longest_lower20_sample_code_identical_run"]["sample_count"], 32)
        self.assertAlmostEqual(report["normalized_complex_arithmetic_mean"]["real"], 0.25)
        self.assertAlmostEqual(report["normalized_complex_arithmetic_mean"]["imag"], 0.125)
        self.assertAlmostEqual(
            report["normalized_complex_arithmetic_mean_magnitude"], math.hypot(0.25, 0.125))
        self.assertEqual(report["mean_removed_complex_rms_normalized"], 0.0)
        self.assertIn("opaque", report["upper_12_bits"])

    def test_periodic_nonzero_bin_complex_sinusoid_has_ac_but_near_zero_mean(self) -> None:
        sample_count = 64
        report = decode_rawburst019(_sinusoid(sample_count, bin_index=7,
                                              amplitude_codes=128))

        self.assertLess(report["normalized_complex_arithmetic_mean_magnitude"], 1e-15)
        self.assertAlmostEqual(report["mean_removed_complex_rms_normalized"], 0.25, delta=0.003)
        self.assertGreater(report["unique_lower20_sample_code_count"], 1)
        self.assertLess(
            report["longest_lower20_sample_code_identical_run"]["sample_count"], sample_count)

    def test_signed_a_b_fields_follow_i_equals_a_and_q_equals_negative_b(self) -> None:
        report = decode_rawburst019(_repeat(-512, -256, 5))

        self.assertEqual(report["complex_convention"], "I=A/512, Q=-B/512")
        self.assertEqual(report["normalized_complex_arithmetic_mean"],
                         {"real": -1.0, "imag": 0.5})
        self.assertAlmostEqual(
            report["normalized_complex_arithmetic_mean_magnitude"], math.hypot(1.0, 0.5))

    def test_opaque_upper_bits_affect_full_words_but_not_sample_codes_or_runs(self) -> None:
        payload = b"".join(
            _pack_codes(17, -9, upper12=upper)
            for upper in (0x123, 0x123, 0xABC, 0xABC, 0xABC)
        )
        report = decode_rawburst019(payload)

        self.assertEqual(report["unique_full_u32_word_count"], 2)
        self.assertEqual(report["unique_lower20_sample_code_count"], 1)
        self.assertEqual(report["longest_full_u32_identical_run"], {
            "start_sample_index": 2,
            "sample_count": 3,
            "value": struct.unpack_from("<I", payload, 8)[0],
        })
        self.assertEqual(report["longest_lower20_sample_code_identical_run"], {
            "start_sample_index": 0,
            "sample_count": 5,
            "value": struct.unpack_from("<I", payload, 0)[0] & 0xFFFFF,
        })

    def test_active_off_pair_reports_direction_difference_and_ratio_only(self) -> None:
        report = summarize_active_off_pair(
            _repeat(64, 0, 16), _repeat(32, 0, 16), expected_sample_count=16)

        self.assertEqual(report["active_mean_magnitude_normalized"], 0.125)
        self.assertEqual(report["source_off_mean_magnitude_normalized"], 0.0625)
        self.assertEqual(report["active_minus_source_off_mean_magnitude_normalized"], 0.0625)
        self.assertEqual(report["active_minus_source_off_sign"], 1)
        self.assertEqual(report["active_to_source_off_mean_magnitude_ratio"], 2.0)
        self.assertNotIn("result", report)
        self.assertNotIn("disposition", report)

    def test_pair_ratio_is_undefined_for_exactly_zero_source_off_mean(self) -> None:
        active = _repeat(64, 0, 8)
        source_off = b"".join(_pack_codes(32 if i % 2 == 0 else -32, 0)
                               for i in range(8))

        report = summarize_active_off_pair(active, source_off)

        self.assertEqual(report["active_minus_source_off_sign"], 1)
        self.assertEqual(report["source_off_mean_magnitude_normalized"], 0.0)
        self.assertIsNone(report["active_to_source_off_mean_magnitude_ratio"])
        self.assertTrue(report["ratio_undefined_when_source_off_mean_is_zero"])

    def test_decoder_rejects_malformed_payloads_and_invalid_expected_counts(self) -> None:
        for payload, error in ((b"", ValueError), (b"\0\0\0", ValueError),
                               (bytearray(b"\0\0\0\0"), TypeError)):
            with self.subTest(payload=payload):
                with self.assertRaises(error):
                    decode_rawburst019(payload)  # type: ignore[arg-type]
        with self.assertRaisesRegex(ValueError, "has 1 words; expected 2"):
            decode_rawburst019(_pack_codes(0, 0), expected_sample_count=2)
        for count in (0, -1, True, 1.5):
            with self.subTest(expected_sample_count=count):
                with self.assertRaises(ValueError):
                    decode_rawburst019(_pack_codes(0, 0),
                                       expected_sample_count=count)  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
