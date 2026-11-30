from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst_tonefit_batch import summarize_pair_metrics


def _rows() -> list[dict[str, object]]:
    result = []
    sequence = 0
    for block in range(1, 5):
        for offset in (6, -6, 12):
            pair_id = f"b{block:02d}-{offset:+d}"
            for condition, fraction in (("source_on", 0.4), ("source_off", 0.02)):
                sequence += 1
                result.append({
                    "sequence_index": sequence,
                    "pair_id": pair_id,
                    "block": block,
                    "condition": condition,
                    "receiver_pll_offset_units_requested": offset,
                    "relative_tx_to_rx_pll_offset_units_requested": -offset,
                    "explained_fraction_of_centered_power": fraction,
                    "frequency_cycles_per_sample": 0.0004 if condition == "source_on" else -0.25,
                    "frequency_search_edge_limited": condition == "source_on",
                })
    return result


class RawburstTonefitBatchTests(unittest.TestCase):
    def test_summarizes_pairs_and_blocks_without_classification(self):
        summary = summarize_pair_metrics(_rows())
        self.assertEqual(summary["pair_count"], 12)
        self.assertEqual(summary["source_on_fraction_higher_pair_count"], 12)
        self.assertAlmostEqual(summary["median_paired_fraction_difference"], 0.38)
        self.assertEqual([row["positive_pair_count"] for row in summary["block_summaries"]],
                         [3, 3, 3, 3])
        self.assertEqual(summary["source_on_frequency_edge_limited_count"], 12)
        self.assertEqual(summary["source_off_frequency_edge_limited_count"], 0)
        self.assertEqual(summary["disposition"], "DESCRIPTIVE_POSTHOC")
        self.assertEqual(summary["registered_rxlo_result_unchanged"], "INCONCLUSIVE")

    def test_rejects_missing_pair(self):
        with self.assertRaisesRegex(ValueError, "exactly 24"):
            summarize_pair_metrics(_rows()[:-1])

    def test_rejects_duplicate_condition(self):
        rows = _rows()
        rows[1]["condition"] = "source_on"
        with self.assertRaisesRegex(ValueError, "duplicate condition"):
            summarize_pair_metrics(rows)

    def test_rejects_mismatched_pair_settings(self):
        rows = _rows()
        rows[1]["receiver_pll_offset_units_requested"] = 9
        with self.assertRaisesRegex(ValueError, "mismatched receiver_pll"):
            summarize_pair_metrics(rows)

    def test_rejects_tone_fraction_outside_physical_range(self):
        rows = _rows()
        rows[0]["explained_fraction_of_centered_power"] = 1.01
        with self.assertRaisesRegex(ValueError, r"outside \[0, 1\]"):
            summarize_pair_metrics(rows)

    def test_rejects_nonfinite_metric(self):
        rows = _rows()
        rows[0]["frequency_cycles_per_sample"] = float("nan")
        with self.assertRaisesRegex(ValueError, "invalid frequency_cycles"):
            summarize_pair_metrics(rows)


if __name__ == "__main__":
    unittest.main()
