from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import unittest

MODULE_PATH = Path(__file__).parents[1] / "specimens" / "s3-spool" / "analyze_comparison.py"
SPEC = importlib.util.spec_from_file_location("s3_spool_comparison", MODULE_PATH)
assert SPEC and SPEC.loader
analysis = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = analysis
SPEC.loader.exec_module(analysis)


class PhysicalComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary = analysis.analyze(Path("unused-output-path"))

    def test_run_order_and_candidate_identity_are_frozen(self):
        summary = self.summary
        self.assertEqual(
            summary["capture_order"],
            ["stream", "spool", "spool", "stream", "stream", "spool"],
        )
        self.assertTrue(all(run["firmware_sha256"] == analysis.IMAGE_SHA256 for run in summary["runs"]))
        self.assertEqual(summary["deployment"]["baseline_image_sha256"],
                         "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA")

    def test_spool_artifacts_redecode_and_live_queue_loss_is_counted(self):
        metrics = self.summary["summary"]
        self.assertEqual((metrics["spool_passes"], metrics["spool_runs"]), (3, 3))
        self.assertEqual(metrics["spool_zero_drop_runs"], 3)
        self.assertEqual((metrics["stream_passes"], metrics["stream_runs"]), (2, 3))
        self.assertEqual(metrics["stream_drop_total"], 2)
        self.assertIn(16_384, metrics["stream_queue_high_water_bytes"])

    def test_small_ambient_sample_is_not_overclaimed(self):
        self.assertEqual(self.summary["comparison_result"], "INCONCLUSIVE")
        self.assertIn("not establish a statistically reliable improvement", self.summary["conclusion"])
        self.assertGreaterEqual(len(self.summary["limits"]), 4)


if __name__ == "__main__":
    unittest.main()
