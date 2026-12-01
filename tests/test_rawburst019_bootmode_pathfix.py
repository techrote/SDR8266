from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from verify_rawburst019_bootmode_pathfix import (  # noqa: E402
    absolute_path_key,
    compare_with_exact_path_normalization,
    validate_connection_open_counts,
    validate_runner_manipulation_summary,
)


class Rawburst019BootmodePathFixTests(unittest.TestCase):
    def _open_count_fixture(self):
        schedule = []
        captures = []
        sessions = []
        for index in range(4):
            session_id = f"FRESH-{index}"
            schedule.append({"receiver_connection_mode": "fresh-open-per-capture"})
            captures.append({
                "receiver_connection_mode": "fresh-open-per-capture",
                "receiver_connection_session_id": session_id,
                "receiver_connection_open_count": index + 1,
                "sequence": index + 1,
            })
            sessions.append({
                "receiver_connection_session_id": session_id,
                "receiver_connection_mode": "fresh-open-per-capture",
                "open_count_for_block": index + 1,
            })
        for index in range(4):
            schedule.append({"receiver_connection_mode": "persistent-open-session"})
            captures.append({
                "receiver_connection_mode": "persistent-open-session",
                "receiver_connection_session_id": "PERSISTENT",
                "receiver_connection_open_count": 5,
                "sequence": index + 5,
            })
        sessions.append({
            "receiver_connection_session_id": "PERSISTENT",
            "receiver_connection_mode": "persistent-open-session",
            "open_count_for_block": 1,
        })
        return (
            {"schedule": schedule, "randomization": {"block_order": [
                "fresh-open-per-capture", "persistent-open-session"]}},
            {"captures": captures, "connection_sessions": sessions},
        )

    def test_accepts_only_prevalidated_absolute_path_and_expected_basename(self) -> None:
        mapping = {absolute_path_key("C:/captures/row-01.raw32"): "row-01.raw32"}
        self.assertTrue(compare_with_exact_path_normalization(
            "C:/captures/row-01.raw32", "row-01.raw32",
            "capture 1 sidecar payload name", mapping))

    def test_rejects_different_file_name_or_unverified_path(self) -> None:
        mapping = {absolute_path_key("C:/captures/row-01.raw32"): "row-01.raw32"}
        self.assertFalse(compare_with_exact_path_normalization(
            "C:/outside/row-01.raw32", "row-01.raw32",
            "capture 1 sidecar payload name", mapping))
        self.assertFalse(compare_with_exact_path_normalization(
            "C:/captures/row-01.raw32", "row-02.raw32",
            "capture 1 sidecar payload name", mapping))
        self.assertFalse(compare_with_exact_path_normalization(
            "C:/captures/row-01.raw32", "row-01.raw32",
            "capture 1 payload hash", mapping))

    def test_checks_cumulative_opens_separately_from_persistent_block_open(self) -> None:
        plan, run = self._open_count_fixture()
        pairs, report = validate_connection_open_counts(plan, run)
        self.assertEqual(report["result"], "PASS")
        self.assertEqual(report["total_receiver_opens"], 5)
        self.assertEqual(pairs, {(1, 1), (2, 2), (3, 3), (4, 4), (5, 1)})

    def test_rejects_bad_cumulative_receiver_open_count(self) -> None:
        plan, run = self._open_count_fixture()
        run["captures"][4]["receiver_connection_open_count"] = 1
        with self.assertRaisesRegex(ValueError, "total receiver open count"):
            validate_connection_open_counts(plan, run)

    def test_normalizes_runner_manipulation_summary_from_capture_rows(self) -> None:
        rows = []
        for index in range(4):
            rows.append({
                "receiver_connection_mode": "fresh-open-per-capture",
                "receiver_connection_session_id": f"FRESH-{index}",
                "receiver_protocol_sequence": 1,
            })
        for index in range(4):
            rows.append({
                "receiver_connection_mode": "persistent-open-session",
                "receiver_connection_session_id": "PERSISTENT",
                "receiver_protocol_sequence": index + 1,
            })
        runner_summary = {
            "fresh_open_per_capture": {
                "expected_protocol_sequence_each_capture": 1,
                "observed_protocol_sequences": [1, 1, 1, 1],
                "distinct_connection_sessions": 4,
                "result": "PASS",
                "scope": "fresh open sequence check",
            },
            "persistent_open_block": {
                "observed_protocol_sequences": [1, 2, 3, 4],
                "distinct_connection_sessions": 1,
                "result": "PASS",
                "scope": "single persistent session sequence check",
            },
            "overall_result": "PASS",
        }
        observed, report = validate_runner_manipulation_summary({
            "captures": rows,
            "connection_manipulation_check": runner_summary,
        })
        self.assertIs(observed, runner_summary)
        self.assertEqual(report["result"], "PASS")
        self.assertEqual(report["normalized_row_derived_summary"]["overall_result"], "PASS")

        runner_summary["persistent_open_block"]["observed_protocol_sequences"] = [1, 2, 3, 3]
        with self.assertRaisesRegex(ValueError, "disagrees with capture rows"):
            validate_runner_manipulation_summary({
                "captures": rows,
                "connection_manipulation_check": runner_summary,
            })


if __name__ == "__main__":
    unittest.main()
