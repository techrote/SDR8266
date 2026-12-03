from __future__ import annotations

import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from preregister_rawburst019_bootmode import (  # noqa: E402
    build_plan,
    expected_schedule,
    validate_schedule,
    validate_preflight_freshness,
)
import preregister_rawburst019_acqdiag_v2 as acqdiag_v2  # noqa: E402


class Rawburst019BootmodeScheduleTests(unittest.TestCase):
    def test_schedule_is_deterministic_and_counterbalances_each_mode(self) -> None:
        rows = expected_schedule("0123456789ABCDEF")

        self.assertEqual(rows, expected_schedule("0123456789ABCDEF"))
        self.assertEqual([row["sequence"] for row in rows], list(range(1, 9)))
        self.assertEqual(
            rows[0]["receiver_connection_mode"],
            rows[3]["receiver_connection_mode"])
        self.assertEqual(
            rows[4]["receiver_connection_mode"],
            rows[7]["receiver_connection_mode"])
        self.assertNotEqual(
            rows[0]["receiver_connection_mode"],
            rows[4]["receiver_connection_mode"])
        self.assertEqual(sum(row["source_mode"] == "bounded-active" for row in rows), 4)

        for start in (0, 4):
            block = rows[start:start + 4]
            self.assertEqual(len({row["receiver_connection_mode"] for row in block}), 1)
            self.assertEqual(block[0]["pair_id"], block[1]["pair_id"])
            self.assertEqual(block[2]["pair_id"], block[3]["pair_id"])
            self.assertNotEqual(block[0]["pair_id"], block[2]["pair_id"])
            for pair in (block[:2], block[2:]):
                self.assertEqual({row["source_mode"] for row in pair},
                                 {"bounded-active", "source-off"})
                self.assertEqual(len({row["pair_order"] for row in pair}), 1)
            self.assertEqual({block[0]["pair_order"], block[2]["pair_order"]},
                             {"active-first", "off-first"})

        validate_schedule(rows, "0123456789ABCDEF")

    def test_validation_rejects_row_reordering_and_seed_changes(self) -> None:
        rows = expected_schedule("0123456789ABCDEF")
        reordered = list(rows)
        reordered[0], reordered[1] = reordered[1], reordered[0]

        with self.assertRaisesRegex(ValueError, "seeded two-mode crossover"):
            validate_schedule(reordered, "0123456789ABCDEF")
        with self.assertRaisesRegex(ValueError, "seeded two-mode crossover"):
            validate_schedule(rows, "FEDCBA9876543210")

    def test_invalid_seeds_and_row_counts_fail_closed(self) -> None:
        for seed in ("", "0123", "0123456789abcdeg", "0123456789abcdef"):
            with self.subTest(seed=seed):
                with self.assertRaises(ValueError):
                    expected_schedule(seed)
        with self.assertRaisesRegex(ValueError, "exactly eight"):
            validate_schedule([], "0123456789ABCDEF")

    def test_installation_rechecks_preflight_age_against_current_time(self) -> None:
        preflight_dir = ROOT / (
            "evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/"
            "preflight-20261201T0618Z")
        collection = json.loads((preflight_dir / "collection.json").read_text(
            encoding="utf-8"))
        collected = datetime.fromisoformat(collection["created_utc"])
        frozen_plan = json.loads((ROOT / (
            "evidence/physical/rawburst-0.1.9-bootmode-crossover/"
            "run-20261201T082159Z-A1CE0E3AAE/preregistration.json"
        )).read_text(encoding="utf-8"))
        # The plan-design test uses pinned artifact metadata. Exact ELF/image
        # bytes are qualified by the dedicated build-receipt tests and firmware job.
        with patch.object(acqdiag_v2, "_target_artifacts",
                          return_value=frozen_plan["artifacts"]):
            plan = build_plan(
                preflight_dir, seed_hex="0123456789ABCDEF",
                now_utc=collected + timedelta(minutes=1))

        validate_preflight_freshness(
            plan, now_utc=collected + timedelta(minutes=29))
        with self.assertRaisesRegex(ValueError, "no more than 30 minutes old"):
            validate_preflight_freshness(
                plan, now_utc=collected + timedelta(minutes=31))


if __name__ == "__main__":
    unittest.main()
