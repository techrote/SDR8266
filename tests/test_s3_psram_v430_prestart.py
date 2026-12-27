import argparse
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "specimens" / "s3-psram-probe"
sys.path.insert(0, str(SPECIMEN))
import plan_v430_runtime_history_prestart_1752 as plan  # noqa: E402
import run_op651_prefix_crossover as runner  # noqa: E402
import summarize_v430_runtime_history_prestart_1752 as summary  # noqa: E402


def snapshot_record():
    address_fields = summary.SNAPSHOT_ADDRESS_FIELDS
    record = {
        "valid": True,
        "completed_start_attempts_before": 1751,
        "current_start_attempt": 1752,
    }
    for field in summary.SNAPSHOT_FIELDS:
        record[field] = "0x3fcec3f4" if field in address_fields else 0
    record["rx_mount_result"] = 0
    record["tx_mount_result"] = 0
    return record


def snapshot_array():
    return [
        snapshot_record(),
        {"valid": False},
        {"valid": False},
        {"valid": False},
    ]


class V430PreStartTests(unittest.TestCase):
    def test_offline_plan_keeps_shared_targets_and_adds_attempt_1752(self):
        result = plan.build_plan()
        self.assertEqual(result["schema"], "sdr8266.s3-v430-runtime-history-prestart-1752-plan.v1")
        self.assertEqual(result["candidate_profile"], runner.RUNTIME_HISTORY_WINDOW_PRESTART_1752_PROFILE)
        self.assertEqual(result["pre_start_snapshot_contract"]["current_start_attempt"], 1752)
        self.assertEqual(result["pre_start_snapshot_contract"]["array_order"], [1752, 1755, 1757, 2854])
        self.assertEqual(result["common_mapping"]["operation_652_address"], "0x3c0de4fc")

    def test_runner_selects_unique_v430_profile(self):
        args = argparse.Namespace(
            fixed_target_address=runner.FIXED_TARGET_ADDRESS,
            matched_predecessor=False,
            local_history_order=None,
            history_window="head",
            runtime_history_window_crossover=False,
            runtime_history_window_prestart_1752_crossover=True,
        )
        self.assertEqual(
            runner.selected_profile(args),
            (runner.RUNTIME_HISTORY_WINDOW_PRESTART_1752_PROFILE,
             runner.RUNTIME_HISTORY_WINDOW_PRESTART_1752_CAPS_TOKEN, True),
        )
        flags = runner.history_control_flags(args)
        self.assertFalse(flags["history_window_relocation_control"])
        self.assertFalse(flags["head_pitch_window_control"])
        self.assertTrue(flags["runtime_history_window_prestart_1752_control"])

    def test_shared_cell_validator_accepts_v430_session_schema(self):
        self.assertIn(
            "sdr8266.s3-v430-runtime-history-prestart-1752-session-cell.v1",
            summary.base.SESSION_CELL_SCHEMAS,
        )

    def test_snapshot_validator_requires_attempt_1752_and_retained_slots(self):
        snapshot = {"pre_start_snapshots": snapshot_array()}
        snapshot["pre_start_snapshots"][0]["rx_prefetched_desc_addr"] = 0
        captured = summary.validate_snapshot(snapshot, "synthetic")
        self.assertEqual(captured["current_start_attempt"], 1752)
        self.assertEqual(captured["rx_prefetched_desc_addr"], 0)
        snapshot["pre_start_snapshots"][0]["current_start_attempt"] = 1755
        with self.assertRaisesRegex(ValueError, "attempt-1752"):
            summary.validate_snapshot(snapshot, "synthetic")
        snapshot["pre_start_snapshots"] = snapshot_array()
        snapshot["pre_start_snapshots"][2]["valid"] = True
        with self.assertRaisesRegex(ValueError, "retained snapshot slot 1757"):
            summary.validate_snapshot(snapshot, "synthetic")


if __name__ == "__main__":
    unittest.main()
