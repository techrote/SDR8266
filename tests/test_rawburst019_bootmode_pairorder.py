from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from analyze_rawburst019_bootmode_pairorder import add_pair_order  # noqa: E402


class Rawburst019BootmodePairOrderTests(unittest.TestCase):
    def test_carries_frozen_pair_order_without_changing_decoder_metrics(self) -> None:
        decoded = {"normalized_complex_arithmetic_mean_magnitude": 0.125,
                   "unique_lower20_sample_code_count": 2}
        result = add_pair_order(decoded, {"pair_order": "off-first"})
        self.assertEqual(result["pair_order"], "off-first")
        self.assertEqual(result["normalized_complex_arithmetic_mean_magnitude"], 0.125)
        self.assertEqual(result["unique_lower20_sample_code_count"], 2)
        self.assertNotIn("pair_order", decoded)

    def test_rejects_missing_or_conflicting_schedule_metadata(self) -> None:
        with self.assertRaisesRegex(ValueError, "recognized pair_order"):
            add_pair_order({}, {})
        with self.assertRaisesRegex(ValueError, "unexpectedly supplied"):
            add_pair_order({"pair_order": "active-first"}, {"pair_order": "off-first"})


if __name__ == "__main__":
    unittest.main()
