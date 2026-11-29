from __future__ import annotations

import random
import unittest


_MASK32 = (1 << 32) - 1
_SIGN32 = 1 << 31
_MAX_MIXED_INPUT = 4096


def _signed32(value: int) -> int:
    value &= _MASK32
    return value - (1 << 32) if value & _SIGN32 else value


def _compare_modulo_and_wide_cic(samples: list[int], decimation: int) -> list[int]:
    """Compare bounded 32-bit CIC state to an unbounded integer oracle."""
    i1 = i2 = previous_i2 = previous_ci = 0
    reference_i1 = reference_i2 = reference_i2_at_decimation = 0
    reference_ci = 0
    count = 0
    outputs: list[int] = []

    for sample in samples:
        if not -_MAX_MIXED_INPUT <= sample <= _MAX_MIXED_INPUT:
            raise ValueError("sample exceeds the firmware's low-IF CIC input bound")
        i1 = (i1 + sample) & _MASK32
        i2 = (i2 + i1) & _MASK32
        reference_i1 += sample
        reference_i2 += reference_i1
        count += 1
        if count == decimation:
            count = 0
            ci = (i2 - previous_i2) & _MASK32
            diff = (ci - previous_ci) & _MASK32
            previous_i2 = i2
            previous_ci = ci

            wide_ci = reference_i2 - reference_i2_at_decimation
            wide_diff = wide_ci - reference_ci
            reference_i2_at_decimation = reference_i2
            reference_ci = wide_ci
            if abs(wide_diff) >= _SIGN32:
                raise AssertionError("the chosen input bound must keep comb output signed-32 safe")
            outputs.append(_signed32(diff))
            if outputs[-1] != wide_diff:
                raise AssertionError("32-bit modulo state diverged from the wide CIC oracle")
    return outputs


class LowIfCicArithmeticTests(unittest.TestCase):
    def test_modulo_integrators_match_wide_reference_at_supported_decimations(self) -> None:
        for decimation in (32, 64, 256, 512):
            with self.subTest(decimation=decimation):
                positive = [4096] * (4 * decimation)
                rng = random.Random(8266 + decimation)
                varied = [rng.randint(-4096, 4096) for _ in range(4 * decimation)]
                for samples in (positive, varied):
                    self.assertEqual(
                        len(_compare_modulo_and_wide_cic(samples, decimation)), 4
                    )

                steady_output = _compare_modulo_and_wide_cic(positive, decimation)[-1]
                self.assertEqual(steady_output, 4096 * decimation * decimation)
                scaled = (steady_output * 512) // (decimation * decimation)
                self.assertEqual(scaled, 4096 * 512)

    def test_maximum_second_difference_remains_inside_signed_32_bit_range(self) -> None:
        bound = _MAX_MIXED_INPUT * 512 * 512
        self.assertEqual(bound, 1 << 30)
        self.assertLess(bound, _SIGN32)


if __name__ == "__main__":
    unittest.main()
