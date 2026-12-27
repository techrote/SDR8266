import importlib.util
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SUMMARY_PATH = ROOT / "specimens" / "s3-psram-probe" / "summarize_v424_op652_fixed_target.py"
SUMMARY_SPEC = importlib.util.spec_from_file_location("s3_v424_fixed_target_summary", SUMMARY_PATH)
SUMMARY = importlib.util.module_from_spec(SUMMARY_SPEC)
assert SUMMARY_SPEC is not None and SUMMARY_SPEC.loader is not None
SUMMARY_SPEC.loader.exec_module(SUMMARY)


class Op652FixedTargetSummaryTests(unittest.TestCase):
    def test_all_physical_cells_validate_and_repeat_by_stride_across_rotations(self):
        summary = SUMMARY.build_summary()
        self.assertEqual(len(summary["cells"]), 4)
        self.assertEqual(
            [(cell["stride"], cell["pre_boundary_rotation"], cell["result"])
             for cell in summary["cells"]],
            [(1084, 0, "INCONCLUSIVE"), (1084, 4, "INCONCLUSIVE"),
             (1085, 0, "PASS_PREFIX"), (1085, 4, "PASS_PREFIX")],
        )
        self.assertEqual(
            {cell["operation_652_address"] for cell in summary["cells"]},
            {"0x3c0de4fc"},
        )
        self.assertTrue(all(cell["restore_radio_off_verified"] for cell in summary["cells"]))

    def test_prefix_pass_and_timeout_are_not_promoted_to_full_epoch_results(self):
        summary = SUMMARY.build_summary()
        passing = [cell for cell in summary["cells"] if cell["result"] == "PASS_PREFIX"]
        inconclusive = [cell for cell in summary["cells"] if cell["result"] == "INCONCLUSIVE"]
        self.assertTrue(all(cell["mapped_prefix_operations"] == 653 for cell in passing))
        self.assertTrue(all(cell["mapped_prefix_through_index"] == 652 for cell in passing))
        self.assertTrue(all(cell["mapped_prefix_operations"] is None for cell in inconclusive))
        self.assertTrue(any("INCONCLUSIVE" in item for item in summary["limits"]))

    def test_initial_capacity_mismatch_is_recorded_as_pre_dma_rejection(self):
        summary = SUMMARY.build_summary()
        gate = summary["initial_capacity_gate_rejection"]
        self.assertEqual(gate["result"], "PRE_DMA_REJECTED_AND_RESTORED")
        self.assertFalse(gate["host_ack_sent"])
        self.assertFalse(gate["mapped_dma_started"])
        self.assertEqual(gate["copy_integrity"], "NOT-RUN")
        self.assertTrue(gate["restore_radio_off_verified"])


if __name__ == "__main__":
    unittest.main()
