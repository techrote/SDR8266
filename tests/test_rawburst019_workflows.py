from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT / "tools"))

import preregister_rawburst019_ready_go as preregistration  # noqa: E402
import run_rawburst019_ready_go as runner  # noqa: E402


class Rawburst019WorkflowTests(unittest.TestCase):
    def test_frozen_schedule_is_deterministic_and_valid_in_both_stages(self) -> None:
        schedule = preregistration._schedule()
        self.assertEqual(schedule, preregistration._schedule())
        preregistration._validate_schedule(schedule)
        self.assertEqual(len(runner._verify_schedule(schedule)), 16)

        self.assertEqual(len({row["pair_id"] for row in schedule}), 8)
        for alias in ("A", "C"):
            rows = [row for row in schedule if row["receiver_alias"] == alias]
            self.assertEqual(len(rows), 8)
            self.assertEqual(
                len({row["pair_id"] for row in rows if row["pair_order"] == "on-first"}),
                2,
            )
            self.assertEqual(
                len({row["pair_id"] for row in rows if row["pair_order"] == "off-first"}),
                2,
            )

    def test_schedule_rejects_pair_order_disagreement(self) -> None:
        schedule = preregistration._schedule()
        schedule[1]["pair_order"] = "off-first" if schedule[1]["pair_order"] == "on-first" else "on-first"
        with self.assertRaises(ValueError):
            preregistration._validate_schedule(schedule)
        with self.assertRaises(ValueError):
            runner._verify_schedule(schedule)


if __name__ == "__main__":
    unittest.main()
