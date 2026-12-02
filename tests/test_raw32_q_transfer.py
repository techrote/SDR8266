from __future__ import annotations

import copy
import math
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.raw32_q_transfer import (
    CONDITIONS,
    Q_THRESHOLD,
    QTransferError,
    analyze_q_transfer,
    analyze_run,
    classify_q,
    make_schedule,
    q_from_payload,
    validate_schedule,
)


def _rows(seed: int = 20261202) -> tuple[list[dict], list[dict]]:
    schedule = make_schedule(seed)
    rows = []
    for row in schedule:
        rows.append({
            **row,
            "receiver_identity_sha256": "A" * 64 if row["receiver_alias"] == "A"
            else "C" * 64,
            "sample_count": 2048,
            "q_rms": (0.40 if row["condition"] == "bounded-active" else 0.02),
        })
    return schedule, rows


class Raw32QTransferTests(unittest.TestCase):
    def test_schedule_is_seeded_balanced_and_has_24_unique_cells(self):
        schedule = make_schedule(71)
        self.assertEqual(schedule, make_schedule(71))
        self.assertNotEqual(schedule, make_schedule(72))
        self.assertEqual(len(schedule), 24)
        self.assertEqual([row["sequence"] for row in schedule], list(range(1, 25)))

        expected = {(receiver, condition)
                    for receiver in ("A", "C") for condition in CONDITIONS}
        for block in range(1, 5):
            rows = [row for row in schedule if row["block"] == block]
            self.assertEqual([row["position_in_block"] for row in rows], list(range(1, 7)))
            self.assertEqual({(row["receiver_alias"], row["condition"]) for row in rows},
                             expected)
        for previous, current in zip(schedule[5::6], schedule[6::6]):
            self.assertNotEqual(previous["receiver_alias"], current["receiver_alias"])

    def test_schedule_validator_accepts_extra_identity_provenance(self):
        schedule = make_schedule(9001)
        enriched = [{**row, "receiver_identity_sha256": "B" * 64,
                     "source_identity_sha256": "D" * 64} for row in schedule]
        validate_schedule(enriched, 9001)

    def test_schedule_validator_rejects_changed_seed_or_cell(self):
        schedule = make_schedule(17)
        with self.assertRaisesRegex(QTransferError, "seeded order"):
            validate_schedule(schedule, 18)
        altered = copy.deepcopy(schedule)
        altered[0]["condition"] = "arm-only"
        with self.assertRaises(QTransferError):
            validate_schedule(altered, 17)

    def test_q_from_payload_matches_fixed_signed10_reference_for_complete_bank(self):
        word = (0xABC << 20) | 0x100 | (0x300 << 10)
        payload = struct.pack("<2048I", *([word] * 2048))
        self.assertAlmostEqual(q_from_payload(payload), math.sqrt(0.5), places=14)
        with self.assertRaisesRegex(QTransferError, "exactly 8,192 bytes"):
            q_from_payload(payload[:-4])

    def test_fixed_threshold_includes_control_equality_but_excludes_active_equality(self):
        self.assertEqual(classify_q(Q_THRESHOLD, "source-off"), "PASS")
        self.assertEqual(classify_q(Q_THRESHOLD, "arm-only"), "PASS")
        self.assertEqual(classify_q(Q_THRESHOLD, "bounded-active"), "FAIL")
        self.assertEqual(classify_q(Q_THRESHOLD + 1e-9, "bounded-active"), "PASS")
        self.assertEqual(classify_q(Q_THRESHOLD + 1e-9, "source-off"), "FAIL")

    def test_q_value_and_condition_validation_is_fail_closed(self):
        for value in (True, -0.01, float("nan"), float("inf"), "0.2"):
            with self.subTest(value=value):
                with self.assertRaises(QTransferError):
                    classify_q(value, "source-off")
        with self.assertRaises(QTransferError):
            classify_q(0.1, "unknown")

    def test_balanced_complete_run_passes_each_receiver_separately(self):
        schedule, rows = _rows()
        result = analyze_q_transfer(rows, schedule=schedule)
        self.assertEqual(result["q_transfer_gate"], "PASS")
        self.assertEqual(result["measurement_result"], "PASS")
        self.assertEqual(result["scheduled_bank_count"], 24)
        self.assertEqual(result["observed_bank_count"], 24)
        self.assertEqual(result["missing_sequences"], [])
        self.assertEqual(len(result["per_capture_classifications"]), 24)
        self.assertEqual({key: value["result"] for key, value in
                          result["receiver_dispositions"].items()},
                         {"A": "PASS", "C": "PASS"})
        self.assertNotIn("pooled_receiver_q", result)
        self.assertNotIn("pooled_disposition", result)

    def test_standalone_analysis_accepts_randomized_order_and_validates_block_balance(self):
        _, rows = _rows(151)
        result = analyze_q_transfer(rows)
        self.assertEqual(result["result"], "PASS")
        invalid = copy.deepcopy(rows)
        invalid[0]["condition"] = invalid[1]["condition"]
        with self.assertRaisesRegex(QTransferError, "repeats a receiver/condition"):
            analyze_q_transfer(invalid)

    def test_active_counterexample_fails_only_its_receiver(self):
        schedule, rows = _rows(29)
        active_a = next(row for row in rows
                        if row["receiver_alias"] == "A" and
                        row["condition"] == "bounded-active")
        active_a["q_rms"] = Q_THRESHOLD
        result = analyze_q_transfer(rows, schedule=schedule)
        self.assertEqual(result["result"], "FAIL")
        self.assertEqual(result["receiver_dispositions"]["A"]["result"], "FAIL")
        self.assertEqual(result["receiver_dispositions"]["C"]["result"], "PASS")
        self.assertEqual(result["receiver_dispositions"]["A"]["active_banks_above_threshold"], 3)

    def test_control_counterexample_fails_only_its_receiver(self):
        schedule, rows = _rows(30)
        control_a = next(row for row in rows
                         if row["receiver_alias"] == "A" and
                         row["condition"] == "arm-only")
        control_a["q_rms"] = Q_THRESHOLD + 0.01
        result = analyze_q_transfer(rows, schedule=schedule)
        self.assertEqual(result["result"], "FAIL")
        self.assertEqual(result["receiver_dispositions"]["A"]["result"], "FAIL")
        self.assertEqual(result["receiver_dispositions"]["C"]["result"], "PASS")
        self.assertEqual(result["receiver_dispositions"]["A"][
            "control_banks_at_or_below_threshold"], 7)

    def test_missing_bank_is_incomplete_without_replacing_or_pooling(self):
        schedule, rows = _rows(44)
        missing_sequence = next(row["sequence"] for row in schedule
                                if row["receiver_alias"] == "C")
        partial = [row for row in rows if row["sequence"] != missing_sequence]
        result = analyze_q_transfer(partial, schedule=schedule)
        self.assertEqual(result["result"], "INCOMPLETE")
        self.assertEqual(result["missing_sequences"], [missing_sequence])
        self.assertEqual(result["receiver_dispositions"]["A"]["result"], "PASS")
        self.assertEqual(result["receiver_dispositions"]["C"]["result"], "INCOMPLETE")
        self.assertEqual(result["replacement_or_pooling"], "NOT-ALLOWED")

    def test_duplicate_sequence_and_schedule_mismatch_are_rejected(self):
        schedule, rows = _rows(87)
        duplicate = copy.deepcopy(rows)
        duplicate[1] = copy.deepcopy(duplicate[0])
        with self.assertRaisesRegex(QTransferError, "duplicate bank result sequence"):
            analyze_q_transfer(duplicate, schedule=schedule)

        mismatched = copy.deepcopy(rows)
        mismatched[0]["receiver_alias"] = "C" if mismatched[0]["receiver_alias"] == "A" else "A"
        with self.assertRaisesRegex(QTransferError, "frozen schedule field receiver_alias"):
            analyze_q_transfer(mismatched, schedule=schedule)

    def test_short_window_sample_count_and_invalid_q_are_rejected(self):
        schedule, rows = _rows(91)
        rows[0]["sample_count"] = 64
        with self.assertRaisesRegex(QTransferError, "complete 2,048-word bank"):
            analyze_q_transfer(rows, schedule=schedule)

        rows[0]["sample_count"] = 2048
        rows[0]["q_rms"] = float("nan")
        with self.assertRaisesRegex(QTransferError, "within the signed-10-bit"):
            analyze_q_transfer(rows, schedule=schedule)

    def test_analyze_run_binds_rows_to_frozen_plan_schedule(self):
        schedule, rows = _rows(2024)
        plan = {"schedule_seed": 2024, "schedule": schedule}
        run = {"bank_results": rows}
        result = analyze_run(plan, run)
        self.assertEqual(result["q_transfer_gate"], "PASS")

        altered_plan = copy.deepcopy(plan)
        altered_plan["schedule"][0]["condition"] = "arm-only"
        with self.assertRaises(QTransferError):
            analyze_run(altered_plan, run)

    def test_analyze_run_reports_incomplete_when_bank_results_missing(self):
        schedule, rows = _rows(2025)
        result = analyze_run({"schedule_seed": 2025, "schedule": schedule},
                             {"bank_results": rows[:-1]})
        self.assertEqual(result["result"], "INCOMPLETE")
        self.assertEqual(result["observed_bank_count"], 23)


if __name__ == "__main__":
    unittest.main()
