from __future__ import annotations

import importlib.util
from fractions import Fraction
from pathlib import Path
import random
import sys
import unittest


MODULE_PATH = (
    Path(__file__).parents[1]
    / "specimens"
    / "s3-rabbit-hole"
    / "tools"
    / "clock_brackets.py"
)
SPEC = importlib.util.spec_from_file_location("s3_clock_brackets", MODULE_PATH)
assert SPEC and SPEC.loader
clock = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = clock
SPEC.loader.exec_module(clock)


def bracket(sequence: int, target_us: int, expected_host_ns: int, *, before: int = 10, after: int = 10):
    send_ns = expected_host_ns - before
    receive_ns = expected_host_ns + after
    return clock.ClockBracket(
        sequence=sequence,
        target_us=target_us,
        host_send_ns=send_ns,
        host_write_return_ns=send_ns + before // 2,
        host_receive_ns=receive_ns,
    )


class ClockBracketTests(unittest.TestCase):
    def test_parser_requires_exact_reply_and_matching_sequence(self):
        self.assertEqual(clock.parse_clock_reply("CLOCK 12 345678\n", 12), 345678)
        for line in ("CLOCK 13 345678", "CLOCK 12 -4", "CLOCK 12 4 extra", "TIME 12 4"):
            with self.subTest(line=line), self.assertRaises(ValueError):
                clock.parse_clock_reply(line, 12)

    def test_affine_bounds_contain_known_clock_without_symmetric_delay_assumption(self):
        # H = 1000*T + 110000, with deliberately asymmetric host brackets.
        observations = [
            bracket(0, 100, 210000, before=2, after=21),
            bracket(1, 150, 260000, before=15, after=3),
            bracket(2, 200, 310000, before=4, after=25),
            bracket(3, 250, 360000, before=20, after=1),
        ]
        result = clock.analyze_affine_clock(observations, {"event": 175})
        rate = result["rate_interval_ns_per_target_us"]
        self.assertLessEqual(Fraction(rate["lower"]), 1000)
        self.assertGreaterEqual(Fraction(rate["upper"]), 1000)
        interval = result["mapped_events"]["event"]["host_time_interval_ns"]
        self.assertLessEqual(interval[0], 285000)
        self.assertGreaterEqual(interval[1], 285000)
        self.assertGreater(interval[1], interval[0])
        self.assertIn("No symmetric", result["delay_model"])

    def test_deterministic_jittered_brackets_keep_the_true_affine_clock(self):
        rng = random.Random(20261205)
        rate_ns_per_us = 1001
        offset_ns = 9_000_000_000
        observations = []
        for sequence in range(16):
            target_us = 1_000_000 + sequence * 100_000
            expected_host_ns = offset_ns + rate_ns_per_us * target_us
            before_ns = rng.randint(1, 20_000)
            after_ns = rng.randint(1, 20_000)
            send_ns = expected_host_ns - before_ns
            receive_ns = expected_host_ns + after_ns
            observations.append(
                clock.ClockBracket(
                    sequence,
                    target_us,
                    send_ns,
                    send_ns + before_ns // 2,
                    receive_ns,
                )
            )
        event_us = 1_750_000
        result = clock.analyze_affine_clock(observations, {"event": event_us})
        rate = result["rate_interval_ns_per_target_us"]
        self.assertLessEqual(Fraction(rate["lower"]), rate_ns_per_us)
        self.assertGreaterEqual(Fraction(rate["upper"]), rate_ns_per_us)
        expected = offset_ns + rate_ns_per_us * event_us
        interval = result["mapped_events"]["event"]["host_time_interval_ns"]
        self.assertLessEqual(interval[0], expected)
        self.assertGreaterEqual(interval[1], expected)

    def test_event_must_be_inside_observed_target_interval(self):
        observations = [bracket(0, 100, 210000), bracket(1, 200, 310000)]
        with self.assertRaisesRegex(ValueError, "outside the observed"):
            clock.analyze_affine_clock(observations, {"extrapolated": 201})

    def test_same_tick_disjoint_brackets_are_inconsistent(self):
        observations = [
            bracket(0, 100, 1000, before=1, after=1),
            bracket(1, 100, 1100, before=1, after=1),
            bracket(2, 200, 1200, before=1, after=1),
        ]
        with self.assertRaisesRegex(ValueError, "same-tick"):
            clock.analyze_affine_clock(observations, {"event": 150})

    def test_duplicate_sequence_and_reversed_host_interval_are_rejected(self):
        duplicate = [bracket(0, 100, 210000), bracket(0, 200, 310000)]
        with self.assertRaisesRegex(ValueError, "sequence identifiers"):
            clock.analyze_affine_clock(duplicate, {"event": 150})
        with self.assertRaisesRegex(ValueError, "causally ordered"):
            clock.ClockBracket(0, 10, 100, 100, 100)


if __name__ == "__main__":
    unittest.main()
