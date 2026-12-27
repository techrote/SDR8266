import importlib.util
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "specimens" / "s3-psram-probe" / "gdma-eof-long-chain" / "summarize_gdma_eof_long_chain.py"
SPEC = importlib.util.spec_from_file_location("s3_gdma_eof_long_chain_summary", SCRIPT)
SUMMARY = importlib.util.module_from_spec(SPEC)
assert SPEC is not None and SPEC.loader is not None
SPEC.loader.exec_module(SUMMARY)


class GdmaLongChainComparisonTests(unittest.TestCase):
    def test_physical_receipts_split_transfer_pass_from_callback_pointer_mismatch(self):
        report = SUMMARY.build_comparison(ROOT)
        self.assertEqual(
            report["result"],
            "PASS_TRANSFER_AND_RESTORATION; INCONCLUSIVE_EOF_EDGE_ASSOCIATION",
        )
        self.assertEqual(report["attempt01"]["disposition"], "NOT-RUN")
        self.assertEqual(report["aggregate"]["physical_trials"], 12)
        self.assertEqual(report["aggregate"]["transfer_integrity_pass"], 12)
        self.assertEqual(report["aggregate"]["nonfinal_callback_terminal_pointer_mismatches"], 6)
        self.assertEqual(report["aggregate"]["final_callback_terminal_pointer_matches"], 6)
        self.assertTrue(report["campaign"]["paired_run_signatures_identical"])
        for board in report["campaign"]["boards"]:
            self.assertTrue(board["radio_off_after_restore"])
            self.assertEqual(board["restored_application_sha256"], SUMMARY.BASELINE_SHA256)
            self.assertEqual(len(board["runs"]), 6)


if __name__ == "__main__":
    unittest.main()
