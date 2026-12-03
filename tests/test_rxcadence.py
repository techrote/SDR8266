from __future__ import annotations

import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.protocol import KIND_IQ_CF32, encode_frame  # noqa: E402
from sdr8266.rxcadence import IQ_RECORD_DTYPE, analyze_iq_est_cadence, analyze_iq_est_wire_file  # noqa: E402


def independent_unwrap(cycles: list[int]) -> tuple[list[int], list[int]]:
    deltas = [((right - left) & 0xFFFFFFFF) for left, right in zip(cycles, cycles[1:])]
    elapsed = [0]
    for delta in deltas:
        elapsed.append(elapsed[-1] + delta)
    return elapsed, deltas


def independent_slope(values: list[int]) -> float:
    x = list(range(len(values)))
    x_mean = sum(x) / len(x)
    y_mean = sum(values) / len(values)
    numerator = sum((xi - x_mean) * (yi - y_mean) for xi, yi in zip(x, values))
    denominator = sum((xi - x_mean) ** 2 for xi in x)
    return numerator / denominator


class RxCadenceTests(unittest.TestCase):
    def test_rollover_and_timing_deviation_match_independent_reference(self) -> None:
        deltas = [1000, 1000, 1001, 1000, 1000, 1300, 1000, 999, 1000, 1000]
        cycles = [0xFFFF_FF00]
        for delta in deltas:
            cycles.append((cycles[-1] + delta) & 0xFFFF_FFFF)

        elapsed, reference_deltas = independent_unwrap(cycles)
        expected_slope = independent_slope(elapsed)
        result = analyze_iq_est_cadence(cycles, 80.0)

        self.assertEqual(result["cycle_counter_wrap_count"], 1)
        self.assertEqual(result["interval_cycles"]["minimum"], min(reference_deltas))
        self.assertEqual(result["interval_cycles"]["maximum"], max(reference_deltas))
        self.assertAlmostEqual(result["linear_fit"]["fitted_cycles_per_sample"], expected_slope)
        self.assertAlmostEqual(result["rate_hz"]["from_linear_fit"], 80_000_000 / expected_slope)
        self.assertEqual(result["deviation_screen"]["count"], 1)
        self.assertEqual(result["deviation_screen"]["events"][0]["interval_index"], 5)
        self.assertEqual(result["deviation_screen"]["events"][0]["direction"], "long")

    def test_wire_analysis_hashes_capture_and_accepts_trailing_terminal_text(self) -> None:
        cycles = [0xFFFF_FFF0 + i * 1000 for i in range(64)]
        cycles = [value & 0xFFFF_FFFF for value in cycles]
        records = np.zeros(64, dtype=IQ_RECORD_DTYPE)
        records["cycles"] = np.asarray(cycles, dtype=np.uint32)
        wire = encode_frame(KIND_IQ_CF32, 0, 0, records.tobytes()) + b"RX_END radio=off\r\n"

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "capture.s26wire"
            path.write_bytes(wire)
            result = analyze_iq_est_wire_file(path, 80.0, expected_samples=64)

        self.assertEqual(result["capture_integrity"], "PASS")
        self.assertEqual(result["sample_count"], 64)
        self.assertEqual(result["cycle_counter_wrap_count"], 1)
        self.assertGreater(result["frame_parser"]["resync_bytes"], 0)
        self.assertEqual(result["source_wire_sha256"], hashlib.sha256(wire).hexdigest())

    def test_wire_analysis_marks_corrupt_frame_incomplete(self) -> None:
        cycles = np.arange(64, dtype=np.uint32) * 1000
        records = np.zeros(64, dtype=IQ_RECORD_DTYPE)
        records["cycles"] = cycles
        frame = bytearray(encode_frame(KIND_IQ_CF32, 0, 0, records.tobytes()))
        frame[-1] ^= 0x40
        good = encode_frame(KIND_IQ_CF32, 1, 1, records.tobytes())

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "corrupt.s26wire"
            path.write_bytes(bytes(frame) + good)
            result = analyze_iq_est_wire_file(path, 80.0)

        self.assertEqual(result["frame_parser"]["crc_errors"], 1)
        self.assertEqual(result["capture_integrity"], "INCOMPLETE")
        self.assertEqual(result["sample_count"], 64)

    def test_rejects_ambiguous_counter_jump_and_duplicate(self) -> None:
        with self.assertRaisesRegex(ValueError, "ambiguous or moves backwards"):
            analyze_iq_est_cadence([1000, 900], 80.0)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            analyze_iq_est_cadence([1000, 1000], 80.0)

    def test_rejects_invalid_cpu_and_threshold(self) -> None:
        with self.assertRaisesRegex(ValueError, "CPU clock"):
            analyze_iq_est_cadence([0, 1000], 0.0)
        with self.assertRaisesRegex(ValueError, "threshold"):
            analyze_iq_est_cadence([0, 1000], 80.0, relative_deviation_threshold=1.0)


if __name__ == "__main__":
    unittest.main()
