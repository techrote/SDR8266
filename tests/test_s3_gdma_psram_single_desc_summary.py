import importlib.util
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = (ROOT / "specimens" / "s3-psram-probe" / "gdma-eof-memory-domain" /
          "summarize_gdma_psram_single_desc.py")
SPEC = importlib.util.spec_from_file_location("s3_gdma_psram_single_desc_summary", SCRIPT)
SUMMARY = importlib.util.module_from_spec(SPEC)
assert SPEC is not None and SPEC.loader is not None
SPEC.loader.exec_module(SUMMARY)


class GdmaPsramSingleDescriptorSummaryTests(unittest.TestCase):
    def test_paired_receipts_validate_and_split_sram_psram_trials(self):
        report = SUMMARY.build_comparison(ROOT)
        self.assertEqual(report["result"], "PASS_SINGLE_DESCRIPTOR_SRAM_AND_PSRAM")
        self.assertEqual(report["aggregate"]["physical_trials"], 36)
        self.assertEqual(report["aggregate"]["sram_pass_trials"], 18)
        self.assertEqual(report["aggregate"]["psram_pass_trials"], 18)
        for board in report["boards"].values():
            self.assertEqual(board["passing_trials"], 18)
            self.assertTrue(board["radio_off_baseline_restored"])
            self.assertEqual(len(board["cells"]), 6)
            self.assertTrue(all(cell["passing_trials"] == 3 for cell in board["cells"]))

    def test_markdown_keeps_timing_and_claim_scope_qualified(self):
        report = SUMMARY.build_comparison(ROOT)
        text = SUMMARY.render_markdown(report)
        self.assertIn("task-context observation", text)
        self.assertIn("not isolated DMA bus time", text)
        self.assertIn("not RF acquisition", text)


if __name__ == "__main__":
    unittest.main()
