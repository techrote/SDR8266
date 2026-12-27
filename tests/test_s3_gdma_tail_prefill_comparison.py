from __future__ import annotations

from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "specimens" / "s3-psram-probe" / "gdma-eof-geometry-1052-tail-prefill-crossover"
sys.path.insert(0, str(PROJECT))

import compare_prefill_crossover as COMPARE


def rows_for_board() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for extension in COMPARE.EXTENSIONS:
        for fill in COMPARE.PREFILLS:
            for repeat in range(1, COMPARE.REPETITIONS + 1):
                suffix_len = 31 - extension
                zeros = 4 if extension == 0 else 26 if extension == 5 else 0
                prefill_count = 27 if extension in (0, 4) else 0
                rows.append({
                    "extension_bytes": extension,
                    "prefill_byte": fill,
                    "repeat": repeat,
                    "result": "FAIL",
                    "target_result": "FAIL",
                    "validation_issues": [],
                    "exact_marker_prefix_bytes": extension,
                    "suffix_zero_bytes": zeros,
                    "suffix_prefill_bytes": prefill_count,
                    "suffix_after_marker_hex": ("00" * zeros) + (f"{fill:02X}" * prefill_count),
                    "observed_tail_hex": f"{extension:02X}" * 31,
                    "full_allocation_sha256": f"{extension:02X}" * 32,
                    "allocation_tail_prefill_bytes": 69 if extension < 5 else 64,
                    "suffix_length": suffix_len,
                })
    return rows


class TailPrefillComparisonTests(unittest.TestCase):
    def test_summarizer_requires_complete_eight_by_three_matrix(self):
        summary = COMPARE.summarize_rows(rows_for_board(), "S3-A")
        self.assertEqual(summary["trial_count"], 24)
        self.assertEqual(len(summary["cells"]), 8)
        ext4 = [row for row in summary["cells"] if row["extension_bytes"] == 4]
        ext5 = [row for row in summary["cells"] if row["extension_bytes"] == 5]
        self.assertTrue(all(row["suffix_prefill_byte_counts"] == [27] for row in ext4))
        self.assertTrue(all(row["suffix_zero_byte_counts"] == [26] for row in ext5))
        with self.assertRaisesRegex(ValueError, "expected 24"):
            COMPARE.summarize_rows(rows_for_board()[:-1], "S3-A")

    def test_paired_comparison_detects_full_allocation_divergence(self):
        rows_a = rows_for_board()
        rows_b = rows_for_board()
        key = (5, 0x5A, 2)
        row_b = next(row for row in rows_b if (
            row["extension_bytes"], row["prefill_byte"], row["repeat"]
        ) == key)
        row_b["full_allocation_sha256"] = "FF" * 32
        a = COMPARE.summarize_rows(rows_a, "S3-A")["runs_by_key"]
        b = COMPARE.summarize_rows(rows_b, "S3-B")["runs_by_key"]
        result = COMPARE.compare_board_runs(a, b)
        self.assertEqual(result["paired_trial_count"], 24)
        self.assertTrue(result["all_observed_tails_match"])
        self.assertFalse(result["all_full_allocation_hashes_match"])


if __name__ == "__main__":
    unittest.main()
