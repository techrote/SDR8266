from __future__ import annotations

import importlib.util
import math
import sys
import struct
import unittest
import zlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ANALYSIS_PATH = ROOT / "tools" / "analyze_cross_family_iqs_tx_pilot.py"
SPEC = importlib.util.spec_from_file_location("cross_family_iqs_analysis", ANALYSIS_PATH)
analysis = importlib.util.module_from_spec(SPEC)
assert SPEC is not None and SPEC.loader is not None
sys.modules[SPEC.name] = analysis
SPEC.loader.exec_module(analysis)


def make_frame(payload: bytes, *, sequence: int = 0, sample_index: int = 0) -> tuple[bytes, dict]:
    count = len(payload) // 2
    header = analysis.IQS_HEADER.pack(b"IQS1", sequence, sample_index, count, 8, 0, 128, 70, 7)
    crc = zlib.crc32(header + payload) & 0xFFFFFFFF
    record = {
        "sequence": sequence,
        "sample_index": sample_index,
        "count": count,
        "bits": 8,
        "flags": 0,
        "decimation": 128,
        "gain": 70,
        "shift": 7,
        "crc32_actual": f"{crc:08X}",
        "host_complete_ns": 4_096_000,
        "valid": True,
        "issues": [],
    }
    return header + payload + struct.pack("<I", crc), record


class IqsAnalysisTests(unittest.TestCase):
    def test_parse_rechecks_crc_and_signed_iq_power(self) -> None:
        raw, record = make_frame(bytes((1, 2, 255, 254)))
        frames = analysis.parse_iqs_frames(raw, [record])
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0].mean_power_code2, 5.0)
        self.assertEqual(frames[0].mean_i_code, 0.0)
        self.assertEqual(frames[0].mean_q_code, 0.0)
        self.assertEqual(frames[0].duration_ns, 16_000)

        corrupted = bytearray(raw)
        corrupted[analysis.IQS_HEADER.size] ^= 1
        with self.assertRaises(analysis.AnalysisError):
            analysis.parse_iqs_frames(bytes(corrupted), [record])

    def test_only_wholly_interior_sample_windows_are_selected(self) -> None:
        frames = [
            analysis.FrameMetric(
                sequence=i,
                sample_index=i * 512,
                count=512,
                host_complete_ns=(i + 1) * 4_096_000,
                duration_ns=4_096_000,
                mean_i_code=0.0,
                mean_q_code=0.0,
                mean_power_code2=100.0,
            )
            for i in range(8)
        ]
        stats = analysis.frame_window_stats(frames, 0, 30_000_000, 0)
        self.assertEqual(stats["frame_count"], 7)
        self.assertEqual(stats["frame_sequences"], list(range(7)))

    def test_host_receipt_axis_rejects_bursty_frame_delivery(self) -> None:
        frames = [
            analysis.FrameMetric(
                sequence=i,
                sample_index=i * 512,
                count=512,
                host_complete_ns=10_000_000 + i * 700_000,
                duration_ns=4_096_000,
                mean_i_code=0.0,
                mean_q_code=0.0,
                mean_power_code2=100.0,
            )
            for i in range(3)
        ]
        audit = analysis.host_receipt_timing_audit(frames)
        self.assertEqual(audit["adjacent_frame_pairs"], 2)
        self.assertEqual(audit["shorter_than_next_nominal_frame_count"], 2)
        self.assertFalse(audit["host_receipt_axis_physically_consistent"])

    def test_host_receipt_axis_accepts_nonoverlapping_delivery(self) -> None:
        frames = [
            analysis.FrameMetric(
                sequence=i,
                sample_index=i * 512,
                count=512,
                host_complete_ns=10_000_000 + i * 4_096_000,
                duration_ns=4_096_000,
                mean_i_code=0.0,
                mean_q_code=0.0,
                mean_power_code2=100.0,
            )
            for i in range(3)
        ]
        audit = analysis.host_receipt_timing_audit(frames)
        self.assertEqual(audit["shorter_than_next_nominal_frame_count"], 0)
        self.assertTrue(audit["host_receipt_axis_physically_consistent"])

    def test_balanced_exact_randomization_uses_all_ten_maxima(self) -> None:
        observed = (
            ("OFF", "ON"),
            ("OFF", "ON"),
            ("ON", "OFF"),
            ("ON", "OFF"),
            ("OFF", "ON"),
        )
        pair_windows = []
        for order in observed:
            first = {"frame_count": 4, "median_frame_power_code2": 100.0 if order[0] == "OFF" else 200.0}
            second = {"frame_count": 4, "median_frame_power_code2": 100.0 if order[1] == "OFF" else 200.0}
            pair_windows.append((first, second))

        result = analysis.exact_randomization_search(
            {12_000_000: pair_windows},
            [12_000_000],
            observed,
            minimum_frames=3,
            on_off_count=2,
        )
        self.assertEqual(len(result["permutation_maxima"]), 10)
        self.assertTrue(result["lag_grid_complete"])
        self.assertEqual(result["lag_adjusted_exact_p"], 0.1)
        self.assertTrue(math.isclose(result["selected_mean_delta_db"], 10.0 * math.log10(2.0)))

    def test_no_lag_with_three_complete_frames_is_inconclusive(self) -> None:
        observed = (("OFF", "ON"), ("OFF", "ON"), ("ON", "OFF"), ("ON", "OFF"), ("OFF", "ON"))
        empty_windows = [
            ({"frame_count": 2, "median_frame_power_code2": 100.0},
             {"frame_count": 2, "median_frame_power_code2": 200.0})
            for _ in range(5)
        ]
        result = analysis.exact_randomization_search(
            {0: empty_windows}, [0], observed, minimum_frames=3, on_off_count=2
        )
        self.assertIsNone(result["selected_lag_ms"])
        self.assertIsNone(result["lag_adjusted_exact_p"])
        self.assertEqual(result["permutation_maxima"], [])


if __name__ == "__main__":
    unittest.main()
