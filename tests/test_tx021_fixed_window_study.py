from __future__ import annotations

import math
import struct
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "python"))

from sdr8266.tx021_fixed_window_study import (  # noqa: E402
    WINDOW_SIZES,
    analyze_tx021_fixed_window_study,
    window_q_values,
)


def _encoded_word(a: int, b: int, opaque: int) -> bytes:
    word = ((opaque & 0xFFF) << 20) | ((b & 0x3FF) << 10) | (a & 0x3FF)
    return struct.pack("<I", word)


def _fixture_payload() -> bytes:
    levels = ((3, 4), (-512, 511), (1, -2), (120, -80), (-17, 31), (0, 0),
              (255, -256), (-1, 1))
    words = []
    for index in range(2048):
        a, b = levels[(index // 32) % len(levels)]
        words.append(_encoded_word(a, b, opaque=(index * 37) & 0xFFF))
    return b"".join(words)


def _direct_slice_oracle(payload: bytes, window_size: int) -> list[tuple[int, int, float]]:
    """Test-only direct byte indexing, independent of production iteration code."""
    output = []
    for start in range(0, 2048, window_size):
        stop = start + window_size
        square_sum = 0
        for sample_index in range(start, stop):
            offset = sample_index * 4
            word = int.from_bytes(payload[offset:offset + 4], "little")
            a = word & 0x3FF
            b = (word >> 10) & 0x3FF
            if a >= 512:
                a -= 1024
            if b >= 512:
                b -= 1024
            square_sum += a * a + b * b
        output.append((start, stop, math.sqrt(square_sum / window_size) / 512.0))
    return output


class TX021FixedWindowStudyTests(unittest.TestCase):
    def test_all_window_boundaries_and_q_match_direct_byte_oracle(self) -> None:
        payload = _fixture_payload()
        for size in WINDOW_SIZES:
            with self.subTest(window_size=size):
                actual = window_q_values(payload, size)
                expected = _direct_slice_oracle(payload, size)
                self.assertEqual(len(actual), 2048 // size)
                self.assertEqual(actual[0]["start_sample"], 0)
                self.assertEqual(actual[0]["stop_sample_exclusive"], size)
                self.assertEqual(actual[-1]["start_sample"], 2048 - size)
                self.assertEqual(actual[-1]["stop_sample_exclusive"], 2048)
                for observed, (start, stop, q_expected) in zip(actual, expected):
                    self.assertEqual(observed["start_sample"], start)
                    self.assertEqual(observed["stop_sample_exclusive"], stop)
                    self.assertTrue(math.isclose(
                        float(observed["q_rms_signed10"]), q_expected,
                        rel_tol=2e-15, abs_tol=1e-15,
                    ))

    def test_rejects_unsupported_window_and_wrong_capture_length(self) -> None:
        with self.assertRaisesRegex(ValueError, "window size"):
            window_q_values(_fixture_payload(), 16)
        with self.assertRaisesRegex(ValueError, "2,048"):
            window_q_values(b"\x00" * 4, 32)

    def test_actual_tx021_corpus_is_integrity_valid_and_descriptive(self) -> None:
        report = analyze_tx021_fixed_window_study(repo_root=REPO_ROOT)
        repeated = analyze_tx021_fixed_window_study(repo_root=REPO_ROOT)
        self.assertEqual(report, repeated)
        self.assertEqual(report["result"], "PASS")
        self.assertEqual(report["disposition"], "DESCRIPTIVE_ONLY")
        self.assertEqual(report["input_validation"]["capture_count"], 18)
        self.assertEqual(report["input_validation"]["capture_counts_by_condition"], {
            "source-off": 6, "arm-only": 6, "bounded-active": 6,
        })
        self.assertEqual(len(report["captures"]), 18)
        for capture in report["captures"]:
            self.assertLessEqual(
                capture["independent_window_q_max_abs_difference_from_reference"],
                1e-15,
            )
        self.assertEqual(len(report["condition_summaries"]), 12)
        self.assertFalse(report["independence"]["window_independence_claim"])
        self.assertEqual(report["metric"]["fixed_q_threshold"], "not applied")
        self.assertEqual(report["metric"]["symbol_or_chip_recovery"], "not attempted")
        self.assertEqual(len(report["input_validation"]["source_hashes"]), 5)

        for size in WINDOW_SIZES:
            for control in ("source-off", "arm-only"):
                contrast = next(row for row in report["matched_block_contrasts"]
                                if row["receiver_alias"] == "C"
                                and row["window_size_samples"] == size
                                and row["contrast"] == f"bounded-active minus {control}")
                self.assertEqual(contrast["positive_blocks"], 6)
                self.assertFalse(contrast["capture_median_envelopes_overlap"])
                self.assertFalse(contrast["nested_window_envelopes_overlap"])

        candidate = report["candidate_window_assessment"]
        self.assertEqual(candidate["candidate_window_size_samples"], 64)
        self.assertIn("long-code recovery", candidate["interpretation"])


if __name__ == "__main__":
    unittest.main()
