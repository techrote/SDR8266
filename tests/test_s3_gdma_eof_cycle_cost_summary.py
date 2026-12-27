import importlib.util
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = (ROOT / "specimens" / "s3-psram-probe" / "gdma-eof-cycle-cost" /
          "summarize_gdma_eof_cost.py")
SPEC = importlib.util.spec_from_file_location("s3_gdma_eof_cycle_cost_summary", SCRIPT)
SUMMARY = importlib.util.module_from_spec(SPEC)
assert SPEC is not None and SPEC.loader is not None
SPEC.loader.exec_module(SUMMARY)


class GdmaEofCycleCostSummaryTests(unittest.TestCase):
    def test_pairs_same_board_trial_repeat_and_callback_ordinal(self):
        samples = {}
        for board in SUMMARY.BOARD_PORTS:
            samples[board] = {}
            for repetition in range(3):
                for trial in SUMMARY.TRIALS:
                    base = 100 + repetition + (10 if trial == "final" else 0)
                    samples[board][(repetition, trial, "count")] = {
                        "cycles": [base + ordinal for ordinal in range(16)],
                    }
                    samples[board][(repetition, trial, "observe")] = {
                        "cycles": [base + ordinal + 25 for ordinal in range(16)],
                    }

        paired, deltas = SUMMARY.paired_cycle_statistics(samples)
        self.assertEqual(len(paired), 4)
        self.assertEqual(len(deltas), 192)
        self.assertEqual(set(deltas), {25})
        self.assertEqual(paired["S3-A/nonfinal"]["paired_observer_minus_count_cycles"]["median"], 25)

    def test_rejects_unmatched_callback_series(self):
        samples = {}
        for board in SUMMARY.BOARD_PORTS:
            samples[board] = {}
            for repetition in range(3):
                for trial in SUMMARY.TRIALS:
                    samples[board][(repetition, trial, "count")] = {"cycles": [1] * 16}
                    samples[board][(repetition, trial, "observe")] = {"cycles": [2] * 15}
        with self.assertRaisesRegex(ValueError, "expected 16 paired callbacks"):
            SUMMARY.paired_cycle_statistics(samples)


if __name__ == "__main__":
    unittest.main()
