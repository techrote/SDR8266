from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import unittest

REPO_ROOT = Path(__file__).parents[1]
MODULE_PATH = REPO_ROOT / "specimens" / "s3-spool" / "analyze_txq_timing.py"
SPEC = importlib.util.spec_from_file_location("s3_txq_timing_analysis", MODULE_PATH)
assert SPEC and SPEC.loader
analysis = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = analysis
SPEC.loader.exec_module(analysis)


class S3TxqTimingEvidenceTests(unittest.TestCase):
    def test_physical_crossover_artifacts_and_restoration_reconcile(self):
        evidence = REPO_ROOT / "evidence" / "physical" / "auxiliary" / "s3-txq-timing-r8-20261130"
        result = analysis.analyze(evidence)
        self.assertEqual(len(result["trials"]), 8)
        self.assertEqual(result["profile_summary"]["r6"]["run_count"], 4)
        self.assertEqual(result["profile_summary"]["r8"]["run_count"], 4)
        self.assertTrue(result["profile_summary"]["r6"]["all_zero_drop_crc_gap"])
        self.assertTrue(result["profile_summary"]["r8"]["all_zero_drop_crc_gap"])
        self.assertEqual(result["baseline_restore"]["image_sha256"], analysis.EXPECTED_RESTORE_IMAGE)
        self.assertLess(
            result["instrumentation_overhead_observations"]["pump_nonempty_calls_median_delta_percent_r8_vs_r6"],
            -10,
        )


if __name__ == "__main__":
    unittest.main()
