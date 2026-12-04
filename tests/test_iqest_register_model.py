import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.iqest_register_model import (
    I16_MAX,
    I16_MIN,
    arithmetic_shift_i32,
    model_register_words,
    normalize_i16_to_complex,
    reinterpret_i32,
    saturate_i16,
    trunc_div,
)


class IqEstimatorRegisterModelTests(unittest.TestCase):
    def test_twos_complement_reinterpretation_uses_bit_patterns(self) -> None:
        words = (0x00000000, 0x00000001, 0xFFFFFFFF, 0xFFFFFFFE,
                 0x80000000, 0x7FFFFFFF)
        expected = (0, 1, -1, -2, -2147483648, 2147483647)
        self.assertEqual(tuple(reinterpret_i32(word) for word in words), expected)

    def test_arithmetic_shift_vectors_cover_every_firmware_window(self) -> None:
        for k in range(8, 13):
            with self.subTest(window_k=k):
                scale = 1 << k
                vectors = (
                    (0, 0), (1, 0), (scale - 1, 0), (scale + 1, 1),
                    ((1 << 32) - 1, -1),
                    ((-scale + 1) % (1 << 32), -1),
                    ((-scale - 1) % (1 << 32), -2),
                    (0x80000000, -((1 << 31) // scale)),
                    (0x7FFFFFFF, 8388607 >> (k - 8)),
                )
                for word, expected in vectors:
                    self.assertEqual(arithmetic_shift_i32(word, k), expected)

    def test_signed_division_truncates_toward_zero_not_floor(self) -> None:
        self.assertEqual(tuple(trunc_div(n, 4) for n in (-5, -3, -1, 1, 3, 5)),
                         (-1, 0, 0, 0, 0, 1))
        self.assertEqual(trunc_div(-1, 16), 0)
        self.assertEqual(trunc_div(31, 16), 1)

    def test_saturation_edges_are_exact(self) -> None:
        self.assertEqual(tuple(saturate_i16(v) for v in
                               (32767, 32768, -32768, -32769)),
                         (32767, 32767, -32768, -32768))
        self.assertEqual((I16_MIN, I16_MAX), (-32768, 32767))

    def test_postprocess_matches_hand_calculated_int16_edges(self) -> None:
        words = (0x007FFF00, 0x00800000, 0xFF800000, 0xFF7FFF00)
        result = model_register_words(words, words, (0, 0, 0, 0), 8, 1)
        self.assertEqual(result.iq_i16,
                         ((32767, 32767), (32767, 32767),
                          (-32768, -32768), (-32768, -32768)))

    def test_per_window_shift_precedes_decimation_and_negative_average_truncates(self) -> None:
        i_words = (0xFFFFFF00,) + (0,) * 15
        zeros = (0,) * 16
        for decimation, expected in ((1, -1), (4, 0), (16, 0)):
            with self.subTest(decimation=decimation):
                result = model_register_words(i_words[:decimation],
                                             zeros[:decimation],
                                             zeros[:decimation], 8, decimation)
                self.assertEqual(result.iq_i16, ((expected, 0),))

    def test_decimation_one_four_and_sixteen_are_supported(self) -> None:
        for decimation in (1, 4, 16):
            with self.subTest(decimation=decimation):
                words = (0x00000100,) * decimation
                result = model_register_words(words, words, words, 8, decimation)
                self.assertEqual(result.iq_i16, ((1, 1),))
                self.assertEqual(result.e4_decimated_u32, (0x100,))

    def test_window_and_decimation_cross_product(self) -> None:
        for k in range(8, 13):
            for decimation in (1, 4, 16):
                with self.subTest(window_k=k, decimation=decimation):
                    positive = 1 << k
                    negative = (-(1 << k)) % (1 << 32)
                    result = model_register_words(
                        (positive,) * decimation,
                        (negative,) * decimation,
                        (9,) * decimation,
                        k,
                        decimation,
                    )
                    self.assertEqual(result.iq_i16, ((1, -1),))
                    self.assertEqual(result.e4_decimated_u32, (9,))

    def test_unsigned_e4_average_uses_wide_sum_and_floor(self) -> None:
        maxword = 0xFFFFFFFF
        result = model_register_words(
            (0,) * 8, (0,) * 8,
            (maxword, maxword, maxword, maxword, 0, 1, 2, 3),
            window_k=8, decimation=4,
        )
        self.assertEqual(result.e4_decimated_u32,
                         (0xFFFFFFFF, 1))
        self.assertEqual(result.e4_raw_count, 8)
        self.assertEqual(result.e4_raw_mean_u32, 2147483648)
        self.assertEqual(result.e4_raw_min_u32, 0)
        self.assertEqual(result.e4_raw_max_u32, 0xFFFFFFFF)

    def test_e4_series_is_phase_zero_stride_four_after_decimation(self) -> None:
        group_values = tuple(range(10, 20))
        result = model_register_words((0,) * 10, (0,) * 10,
                                      group_values, 8, 1)
        self.assertEqual(result.e4_decimated_u32, group_values)
        self.assertEqual(result.e4_series_u32, (10, 14, 18))

    def test_e4_series_length_uses_ceiling_for_odd_sample_counts(self) -> None:
        for count, expected_count in ((1, 1), (3, 1), (4, 1), (5, 2),
                                      (9, 3), (10, 3)):
            with self.subTest(count=count):
                words = tuple(range(count))
                result = model_register_words((0,) * count, (0,) * count,
                                              words, 8, 1)
                self.assertEqual(len(result.e4_series_u32), expected_count)
                self.assertEqual(result.e4_series_u32,
                                 tuple(range(count))[::4])

    def test_host_complex_normalization_is_code_scaling_only(self) -> None:
        samples = normalize_i16_to_complex((-32768, 32767), (32767, -32768))
        self.assertEqual(samples[0], complex(-1.0, 32767 / 32768.0))
        self.assertEqual(samples[1], complex(32767 / 32768.0, -1.0))

    def test_invalid_profiles_words_and_shapes_fail_closed(self) -> None:
        for k in (7, 13):
            with self.subTest(window_k=k), self.assertRaises(ValueError):
                model_register_words((0,), (0,), (0,), k, 1)
        for decimation in (0, 2, 8):
            with self.subTest(decimation=decimation), self.assertRaises(ValueError):
                model_register_words((0,), (0,), (0,), 8, decimation)
        for bad in (-1, 0x100000000, True):
            with self.subTest(word=bad), self.assertRaises(ValueError):
                model_register_words((bad,), (0,), (0,), 8, 1)
        with self.assertRaisesRegex(ValueError, "counts must match"):
            model_register_words((0,), (0, 0), (0,), 8, 1)
        with self.assertRaisesRegex(ValueError, "divisible"):
            model_register_words((0, 0, 0), (0, 0, 0), (0, 0, 0), 8, 4)
        with self.assertRaisesRegex(ValueError, "nonzero"):
            model_register_words((), (), (), 8, 1)
        with self.assertRaisesRegex(ValueError, "4096-sample"):
            model_register_words((0,) * 4097, (0,) * 4097,
                                 (0,) * 4097, 8, 1)

    def test_normalization_rejects_unrepresentable_iq_codes(self) -> None:
        with self.assertRaisesRegex(ValueError, "counts differ"):
            normalize_i16_to_complex((0,), ())
        with self.assertRaisesRegex(ValueError, "outside int16"):
            normalize_i16_to_complex((32768,), (0,))


if __name__ == "__main__":
    unittest.main()
