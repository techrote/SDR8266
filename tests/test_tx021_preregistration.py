from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import preregister_tx021_source_attribution as prereg  # noqa: E402


PREFLIGHT = ROOT / "evidence/physical/tx021-source-state-20261201/preflight-20261201T1011Z"


class TX021PreregistrationTests(unittest.TestCase):
    def test_seeded_plan_balances_all_orders_prefills_and_nonce_tokens(self) -> None:
        plan = prereg.build_plan(
            PREFLIGHT, seed_hex="1234ABCDEF567890",
            now_utc=datetime(2026, 12, 1, 10, 15, tzinfo=timezone.utc))
        rows = plan["schedule"]
        self.assertEqual(len(rows), 18)
        self.assertEqual({row["receiver_alias"] for row in rows}, {"C"})
        self.assertEqual(
            {tuple(row["condition"] for row in rows[index:index + 3])
             for index in range(0, 18, 3)},
            {tuple(row) for row in prereg.permutations(prereg.CONDITIONS)})
        self.assertTrue(all(row["receiver_identity_sha256"] ==
                            plan["device_scope"]["usb_identity_sha256_by_alias"]["C"]
                            for row in rows))
        self.assertEqual(len({row["nonce"] for row in rows}), 18)
        prefills = plan["randomization"]["prefill_by_block"]
        self.assertEqual(prefills, ["5AA"] * 6)
        self.assertEqual(plan["design"]["active_windows"], 6)
        self.assertEqual(plan["design"]["fixed_threshold"], 0.16)
        self.assertEqual(plan["design"]["receiver"], "C")
        self.assertFalse(any(alias in plan["installation_order"] for alias in ["A"]))
        self.assertEqual(plan["identity_baseline"]["sha256"],
                         prereg._sha256(ROOT / plan["identity_baseline"]["file"]))
        self.assertEqual(plan["identity_baseline"]["usb_identity_sha256_by_alias"],
                         plan["device_scope"]["usb_identity_sha256_by_alias"])
        self.assertEqual(plan["device_scope"]["excluded"][-1], "unmatched CH340 candidates")
        self.assertFalse(plan["design"]["sample_rate_physically_calibrated"])
        self.assertIn("not validation", plan["prior_art"]["findings"][
            "rawburst_0_1_9_board_c_retrospective"])
        self.assertIn("not an independent", plan["prior_art"]["experiment_relation"])
        self.assertEqual(set(plan["artifacts"]), {"target_B", "target_C", "restore_B", "restore_C"})
        self.assertIn("tools/prepare_raw32_preflight.py", plan["implementation_file_sha256"])
        self.assertIn("python/sdr8266/tx021_reference.py", plan["implementation_file_sha256"])

    def test_collection_rf_field_is_derived_from_each_board_receipt(self) -> None:
        collection, board_receipts = prereg._collection_inputs(PREFLIGHT, ROOT)
        self.assertNotIn("rf_stimulus_used", collection)
        self.assertEqual(set(board_receipts), set("ABC"))
        self.assertEqual(collection["enumerated_ch340_ports"][-1], "COM28")

    def test_fresh_fingerprint_mismatch_against_archived_baseline_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            copied = Path(temp) / "preflight"
            shutil.copytree(PREFLIGHT, copied)
            collection_path = copied / "collection.json"
            collection = json.loads(collection_path.read_text(encoding="utf-8"))
            collection["usb_identity_sha256_by_alias"]["C"] = "F" * 64
            (copied / "board-c.json").write_text(
                json.dumps({**json.loads((copied / "board-c.json").read_text()),
                            "usb_identity_sha256": "F" * 64}), encoding="utf-8")
            collection_path.write_text(json.dumps(collection), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "archived identity baseline"):
                prereg._collection_inputs(copied, ROOT)


if __name__ == "__main__":
    unittest.main()
