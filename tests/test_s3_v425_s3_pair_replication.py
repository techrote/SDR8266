import importlib.util
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = ROOT / "specimens" / "s3-psram-probe" / "compare_v425_s3_pair_replication.py"
SPEC = importlib.util.spec_from_file_location("s3_v425_s3_pair_replication", SCRIPT_PATH)
PAIR = importlib.util.module_from_spec(SPEC)
assert SPEC is not None and SPEC.loader is not None
SPEC.loader.exec_module(PAIR)


class V425S3PairReplicationTests(unittest.TestCase):
    def test_four_registered_dispositions_replicate_across_both_boards(self):
        summary = PAIR.build_pair_summary()
        self.assertEqual(summary["comparison_result"], "PASS_REPLICATED_CONFIGURATION_DISPOSITION")
        self.assertEqual(summary["boards"]["S3-A"]["port"], "COM16")
        self.assertEqual(summary["boards"]["S3-B"]["port"], "COM27")
        self.assertTrue(all(cell["replicated"] for cell in summary["cells"]))
        self.assertEqual(
            [(cell["stride"], cell["pre_boundary_rotation"], cell["S3-A_COM16"], cell["S3-B_COM27"])
             for cell in summary["cells"]],
            [(1084, 0, "INCONCLUSIVE", "INCONCLUSIVE"),
             (1084, 4, "INCONCLUSIVE", "INCONCLUSIVE"),
             (1085, 0, "PASS_PREFIX", "PASS_PREFIX"),
             (1085, 4, "PASS_PREFIX", "PASS_PREFIX")],
        )

    def test_pair_receipt_does_not_promote_prefix_or_timeouts(self):
        summary = PAIR.build_pair_summary()
        self.assertIn("not the complete 5,920-operation epoch", summary["limits"][1])
        self.assertTrue(any("INCONCLUSIVE" in item for item in summary["limits"]))
        self.assertIn("not the underlying hardware mechanism", summary["interpretation"])


if __name__ == "__main__":
    unittest.main()
