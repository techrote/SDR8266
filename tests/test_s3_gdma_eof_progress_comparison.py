import importlib.util
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = (ROOT / "specimens" / "s3-psram-probe" / "gdma-eof-progress" /
          "summarize_gdma_eof_progress.py")
SPEC = importlib.util.spec_from_file_location("s3_gdma_eof_progress_summary", SCRIPT)
SUMMARY = importlib.util.module_from_spec(SPEC)
assert SPEC is not None and SPEC.loader is not None
SPEC.loader.exec_module(SUMMARY)


class GdmaEofProgressComparisonTests(unittest.TestCase):
    def test_receipts_validate_all_observer_and_control_cells(self):
        report = SUMMARY.build_comparison(ROOT)
        self.assertEqual(
            report["result"],
            "PASS_TRANSFER_RESTORATION_AND_REPRODUCIBLE_CALLBACK_PROGRESS; TIMING_EFFECT_UNBOUNDED",
        )
        self.assertEqual(report["campaign"]["physical_runs"], 24)
        self.assertEqual(report["aggregate"]["transfer_integrity_pass"], 24)
        self.assertEqual(report["aggregate"]["observed_runs"], 12)
        self.assertEqual(report["aggregate"]["observer_control_runs"], 12)
        self.assertTrue(report["campaign"][
            "callback_progression_identical_across_boards_trials_and_repeats"])
        for board in report["campaign"]["boards"]:
            self.assertTrue(board["radio_off_after_restore"])
            self.assertEqual(board["restored_application_sha256"], SUMMARY.BASELINE_SHA256)
            self.assertEqual(len(board["groups"]), 4)

    def test_callback_pointer_trace_is_bounded_and_reproducible(self):
        report = SUMMARY.build_comparison(ROOT)
        traces = [group["pointer_progression"]
                  for board in report["campaign"]["boards"]
                  for group in board["groups"] if group["observer_mode"] == "observe"]
        self.assertEqual(len(traces), 4)
        self.assertTrue(all(trace == traces[0] for trace in traces[1:]))
        self.assertEqual(len(traces[0]), 16)
        pointers = [row["pointer_to_known_descriptor_indices"] for row in traces[0]]
        self.assertEqual(pointers[0]["in_state_low18"], [2])
        self.assertEqual(pointers[13]["in_state_low18"], [15])
        self.assertEqual(pointers[14]["in_state_low18"], [15])
        self.assertEqual(pointers[15]["in_suc_eof_des_addr"], [15])
        self.assertEqual(pointers[14]["in_suc_eof_des_addr"], [])

    def test_count_control_has_no_pointer_samples_and_same_callback_totals(self):
        report = SUMMARY.build_comparison(ROOT)
        groups = [group for board in report["campaign"]["boards"]
                  for group in board["groups"]]
        controls = [group for group in groups if group["observer_mode"] == "count"]
        self.assertEqual(len(controls), 4)
        self.assertTrue(all(group["pointer_snapshots_per_run"] == 0 for group in controls))
        self.assertTrue(all(group["rx_done_callbacks_per_run"] == 16 for group in controls))


if __name__ == "__main__":
    unittest.main()
