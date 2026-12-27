from __future__ import annotations

import importlib.util
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "specimens" / "s3-spool" / "tools" / "run_s3_spool_pair.py"
SPEC = importlib.util.spec_from_file_location("s3_spool_concurrent_pair", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
PAIR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PAIR)


class ConcurrentSpoolPairTests(unittest.TestCase):
    def test_capture_interval_requires_ordered_host_monotonic_times(self) -> None:
        receipt = {
            "capture_window_host": {
                "capture_started_ack_received_monotonic_ns": 100,
                "rxidle_received_monotonic_ns": 200,
            }
        }
        self.assertEqual(PAIR.capture_interval(receipt), (100, 200))

        for malformed in (
            {},
            {"capture_window_host": {"capture_started_ack_received_monotonic_ns": 5}},
            {"capture_window_host": {
                "capture_started_ack_received_monotonic_ns": 20,
                "rxidle_received_monotonic_ns": 20,
            }},
            {"capture_window_host": {
                "capture_started_ack_received_monotonic_ns": True,
                "rxidle_received_monotonic_ns": 25,
            }},
        ):
            with self.subTest(malformed=malformed), self.assertRaises(PAIR.PairError):
                PAIR.capture_interval(malformed)

    def test_overlap_uses_intersection_not_total_capture_duration(self) -> None:
        self.assertEqual(PAIR.overlap_ms((0, 4_500_000_000), (10_000_000, 4_510_000_000)), 4_490.0)
        self.assertEqual(PAIR.overlap_ms((0, 4_000_000), (4_000_000, 8_000_000)), 0.0)
        with self.assertRaises(PAIR.PairError):
            PAIR.overlap_ms((10, 10), (20, 30))

    def test_event_skews_preserve_all_four_timing_comparisons(self) -> None:
        base = 1_000_000_000
        results = {
            "S3-A": {
                "capture_window_host": {
                    "capture_command_sent_monotonic_ns": base,
                    "capture_started_ack_received_monotonic_ns": base + 1_000,
                    "rxidle_received_monotonic_ns": base + 4_501_000_000,
                },
                "capture": {"duration_us": 4_500_100},
            },
            "S3-B": {
                "capture_window_host": {
                    "capture_command_sent_monotonic_ns": base + 5_000,
                    "capture_started_ack_received_monotonic_ns": base + 7_000,
                    "rxidle_received_monotonic_ns": base + 4_501_003_000,
                },
                "capture": {"duration_us": 4_500_095},
            },
        }
        self.assertEqual(PAIR.event_skews(results), {
            "capture_command_send_skew_us": 5.0,
            "capture_started_ack_receive_skew_us": 6.0,
            "rxidle_receive_skew_us": 3.0,
            "firmware_reported_duration_difference_us": 5.0,
        })


if __name__ == "__main__":
    unittest.main()
