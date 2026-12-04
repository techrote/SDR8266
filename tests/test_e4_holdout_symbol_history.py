from __future__ import annotations

import json
import hashlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "research/receiver-inference-002/e4_holdout_symbol_history.mjs"
ORACLE = ROOT / "research/receiver-inference-002/e4_holdout_symbol_history_oracle.py"
ADAPTER = ROOT / "tools/e4_holdout_replay_adapter.py"
PLAN_REL = "research/receiver-inference-002/e4-prospective-holdout-plan.json"
MANIFEST_REL = "evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/capture-manifest.final.json"
ADAPTED_REL = "evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/capture-manifest.replay-adapter.json"

import importlib.util

SPEC = importlib.util.spec_from_file_location("e4_holdout_symbol_history_oracle_for_tests", ORACLE)
assert SPEC is not None and SPEC.loader is not None
oracle = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(oracle)


class E4HoldoutSymbolHistoryTests(unittest.TestCase):
    def test_schedule_freezes_one_frame_per_profile_and_allows_off_placebo_assignment(self):
        schedule = [
            {"capture_id": "a0", "profile": 0, "role": "active", "expected_frame_hex": "55D301A5F5"},
            {"capture_id": "o0", "profile": 0, "role": "off", "expected_frame_hex": None},
            {"capture_id": "a1", "profile": 1, "role": "active", "expected_frame_hex": "55D3023C0C"},
            {"capture_id": "o1", "profile": 1, "role": "off", "expected_frame_hex": None},
            {"capture_id": "a2", "profile": 2, "role": "active", "expected_frame_hex": "55D3039646"},
            {"capture_id": "o2", "profile": 2, "role": "off", "expected_frame_hex": None},
        ]
        self.assertEqual(
            oracle.profile_frames_from_schedule(schedule),
            {"0": "55d301a5f5", "1": "55d3023c0c", "2": "55d3039646"},
        )
        off = next(row for row in schedule if row["role"] == "off" and row["profile"] == 1)
        self.assertIsNone(off["expected_frame_hex"])
        self.assertEqual(oracle.profile_frames_from_schedule(schedule)[str(off["profile"])], "55d3023c0c")

    def test_rejects_conflicting_profile_frames_off_expected_frame_and_missing_profile(self):
        valid = [
            {"capture_id": "a0", "profile": 0, "role": "active", "expected_frame_hex": "55d301a5f5"},
            {"capture_id": "a1", "profile": 1, "role": "active", "expected_frame_hex": "55d3023c0c"},
            {"capture_id": "a2", "profile": 2, "role": "active", "expected_frame_hex": "55d3039646"},
        ]
        conflict = valid + [{"capture_id": "a0b", "profile": 0, "role": "active", "expected_frame_hex": "55d3023c0c"}]
        with self.assertRaisesRegex(oracle.VerificationError, "multiple active frames"):
            oracle.profile_frames_from_schedule(conflict)
        with self.assertRaisesRegex(oracle.VerificationError, "source-off schedule row"):
            oracle.profile_frames_from_schedule(valid + [{"capture_id": "o0", "profile": 0, "role": "off", "expected_frame_hex": "55d301a5f5"}])
        with self.assertRaisesRegex(oracle.VerificationError, "exactly profiles"):
            oracle.profile_frames_from_schedule(valid[:2])

    def test_pair_summary_rejects_role_order_mismatch(self):
        rows = [
            {"pair_id": "b01-p0", "block": 1, "profile": 0, "role": "active", "active_first": True,
             "models": {"predecessor": {"relative_sse_reduction": 0.2}, "successor": {"relative_sse_reduction": 0.1}}},
            {"pair_id": "b01-p0", "block": 1, "profile": 0, "role": "off", "active_first": True,
             "models": {"predecessor": {"relative_sse_reduction": 0.1}, "successor": {"relative_sse_reduction": -0.1}}},
        ]
        pairs = oracle._make_pairs(rows, expected_pair_count=1)
        summary = oracle._gain_summary(pairs, "predecessor")
        self.assertEqual(summary["pairs_active_gain_gt_off_gain"], 1)
        self.assertAlmostEqual(pairs[0]["predecessor_active_minus_off"], 0.1)
        rows[1]["active_first"] = False
        with self.assertRaisesRegex(oracle.VerificationError, "invalid active/off pair"):
            oracle._make_pairs(rows, expected_pair_count=1)

    def test_node_replay_matches_independent_numpy_replay(self):
        with tempfile.TemporaryDirectory(prefix=".e4-holdout-history-adapter-", dir=ROOT) as directory:
            generated_adapter = Path(directory) / "capture-manifest.replay-adapter.json"
            adapted = subprocess.run(
                [sys.executable, str(ADAPTER), "--synthesis-root", str(ROOT),
                 "--plan", PLAN_REL, "--capture-manifest", MANIFEST_REL,
                 "--output", str(generated_adapter)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(adapted.returncode, 0, adapted.stdout + adapted.stderr)
            self.assertEqual(
                hashlib.sha256(generated_adapter.read_bytes()).hexdigest(),
                hashlib.sha256((ROOT / ADAPTED_REL).read_bytes()).hexdigest(),
            )

        with tempfile.TemporaryDirectory(prefix="sdr8266-holdout-history-") as directory:
            node_path = Path(directory) / "node-report.json"
            node = subprocess.run(
                ["node", str(SCRIPT), "run", str(node_path)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(node.returncode, 0, node.stdout + node.stderr)
            report = json.loads(node_path.read_text(encoding="utf-8"))
            self.assertEqual(report["summary"]["record_count"], 36)
            self.assertEqual(report["summary"]["pair_count"], 18)
            records_by_pair = {}
            for row in report["records"]:
                records_by_pair.setdefault(row["pair_id"], []).append(row)
            for pair in report["pairs"]:
                members = records_by_pair[pair["pair_id"]]
                active = next(row for row in members if row["role"] == "active")
                off = next(row for row in members if row["role"] == "off")
                self.assertEqual(active["analysis_frame_hex"], off["analysis_frame_hex"])
                self.assertIsNone(off["expected_frame_hex"])

            python = subprocess.run(
                [sys.executable, str(ORACLE), "--node-report", str(node_path)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(python.returncode, 0, python.stdout + python.stderr)
            parity = json.loads(python.stdout)
            self.assertEqual(parity["status"], "PASS")
            self.assertGreater(parity["numeric_fields"], 500)
            self.assertEqual(parity["summary"]["pair_count"], 18)


if __name__ == "__main__":
    unittest.main()
