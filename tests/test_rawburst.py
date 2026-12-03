from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

from sdr8266.rawburst import decode_cap20, decode_raw32


def _signed10(code: int) -> int:
    code &= 0x3FF
    return code if code < 512 else code - 1024


def _word(a: int, b: int, upper: int = 0) -> int:
    return (upper << 20) | ((b & 0x3FF) << 10) | (a & 0x3FF)


def _pack_cap20_reference(words: list[int]) -> bytes:
    value = 0
    for index, word in enumerate(words):
        value |= (word & 0xFFFFF) << (20 * index)
    return value.to_bytes((20 * len(words) + 7) // 8, "little")


class RawBurstTests(unittest.TestCase):
    def test_raw32_signed_components_and_a_minus_jb_convention(self) -> None:
        values = [(-512, -512), (-1, 1), (0, 0), (511, -1)]
        words = [_word(a, b) for a, b in values]
        payload = b"".join(struct.pack("<I", word) for word in words)
        iq, info = decode_raw32(payload, len(words))
        expected = np.array([
            complex(_signed10(a) / 512.0, -_signed10(b) / 512.0)
            for a, b in values
        ])
        np.testing.assert_allclose(iq, expected, atol=0, rtol=0)
        self.assertEqual(info["upper_twelve_bits_nonzero_words"], 0)

    def test_raw32_reports_nonzero_unused_upper_bits(self) -> None:
        iq, info = decode_raw32(struct.pack("<I", _word(-32, 48, upper=0xA5)), 1)
        self.assertAlmostEqual(float(iq[0].real), -32 / 512)
        self.assertAlmostEqual(float(iq[0].imag), -48 / 512)
        self.assertEqual(info["upper_twelve_bits_nonzero_words"], 1)
        self.assertEqual(info["upper_twelve_bits_value_histogram"], [
            {"value_hex": "0x0A5", "count": 1},
        ])
        self.assertEqual(info["pre_capture_sentinel_upper_twelve_bits_match_count"], 0)
        self.assertEqual(info["pre_capture_sentinel_upper_twelve_bits_match_fraction"], 0.0)
        self.assertIn("opaque", info["upper_word_bits_interpretation"])

    def test_raw32_reports_pre_capture_sentinel_upper_bits_without_interpreting_them(self) -> None:
        payload = b"".join(struct.pack("<I", _word(i, -i, upper=0x5AA))
                           for i in range(3))
        _iq, info = decode_raw32(payload, 3)
        self.assertEqual(info["pre_capture_sentinel_upper_twelve_bits_match_count"], 3)
        self.assertEqual(info["pre_capture_sentinel_upper_twelve_bits_match_fraction"], 1.0)
        self.assertEqual(info["upper_twelve_bits_value_histogram"], [
            {"value_hex": "0x5AA", "count": 3},
        ])
        self.assertEqual(len(info["upper_twelve_bits_set_count_by_bit"]), 12)

    def test_raw32_accepts_maximum_finite_capture_size(self) -> None:
        payload = (struct.pack("<I", _word(7, -13, upper=0x5AA)) * 2048)
        iq, info = decode_raw32(payload, 2048)
        self.assertEqual(iq.size, 2048)
        self.assertEqual(info["payload_bytes"], 8192)
        self.assertEqual(info["pre_capture_sentinel_upper_twelve_bits_match_count"], 2048)

    def test_cap20_matches_raw32_for_odd_and_even_counts(self) -> None:
        for values in ([(-512, 511)], [(-512, 511), (7, -13)],
                       [(12, -21), (-90, 88), (511, -512)]):
            with self.subTest(count=len(values)):
                words = [_word(a, b, upper=0x321) for a, b in values]
                raw = b"".join(struct.pack("<I", word) for word in words)
                compact = _pack_cap20_reference(words)
                decoded_raw, _ = decode_raw32(raw, len(words))
                decoded_compact, info = decode_cap20(compact, len(words))
                np.testing.assert_array_equal(decoded_compact, decoded_raw)
                self.assertEqual(info["padding_bits"], (8 - (20 * len(words)) % 8) % 8)

    def test_cap20_rejects_nonzero_padding_and_trailing_bytes(self) -> None:
        payload = bytearray(_pack_cap20_reference([_word(1, -1)]))
        payload[-1] |= 0x80
        with self.assertRaisesRegex(ValueError, "pad bits"):
            decode_cap20(payload, 1)
        with self.assertRaisesRegex(ValueError, "exactly"):
            decode_cap20(b"\x00\x00\x00\x00\x00", 1)

    def test_wrong_sizes_and_counts_fail_closed(self) -> None:
        with self.assertRaisesRegex(ValueError, "exactly"):
            decode_raw32(b"\x00\x00\x00", 1)
        for invalid in (0, -1, 2049, True, 1.5):
            with self.subTest(sample_count=invalid):
                with self.assertRaises(ValueError):
                    decode_raw32(b"\x00" * 4, invalid)


if __name__ == "__main__":
    unittest.main()
