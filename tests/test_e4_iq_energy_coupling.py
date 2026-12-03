"""Focused tests for the frozen exploratory E4/CF32 co-observation replay."""

from __future__ import annotations

import hashlib
import json
import pathlib
import shutil
import subprocess
import sys
import unittest
from typing import Any


ROOT = pathlib.Path(__file__).resolve().parents[1]
NODE_SCRIPT = ROOT / "research/receiver-inference-002/e4_iq_energy_coupling_replay.mjs"
PYTHON_ORACLE = ROOT / "research/receiver-inference-002/e4_iq_energy_coupling_oracle.py"
RECEIPT_FILE = ROOT / "research/receiver-inference-002/e4-iq-energy-coupling-receipt.json"


def run_json(command: list[str]) -> dict[str, Any]:
    result = subprocess.run(
        command,
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if result.returncode != 0:
        raise AssertionError(
            "command failed: " + " ".join(command) + "\n"
            + result.stdout + result.stderr
        )
    try:
        value = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise AssertionError("command did not emit JSON: " + " ".join(command)) from exc
    if not isinstance(value, dict):
        raise AssertionError("command output must be a JSON object")
    return value


@unittest.skipUnless(shutil.which("node"), "Node.js is required for the independent replay")
class E4IqEnergyCouplingTests(unittest.TestCase):
    def assert_tree_matches(self, left: Any, right: Any, label: str = "root") -> None:
        if isinstance(left, dict) and isinstance(right, dict):
            self.assertEqual(set(left), set(right), label)
            for key in left:
                self.assert_tree_matches(left[key], right[key], label + "." + str(key))
        elif isinstance(left, list) and isinstance(right, list):
            self.assertEqual(len(left), len(right), label)
            for index, (left_item, right_item) in enumerate(zip(left, right)):
                self.assert_tree_matches(left_item, right_item, label + "[" + str(index) + "]")
        elif isinstance(left, float) and isinstance(right, (float, int)):
            self.assertAlmostEqual(left, float(right), delta=1e-12, msg=label)
        else:
            self.assertEqual(left, right, label)

    def test_independent_synthetic_self_tests(self) -> None:
        node = run_json(["node", str(NODE_SCRIPT), "--self-test"])
        python = run_json([sys.executable, str(PYTHON_ORACLE), "--self-test"])
        for result in (node, python):
            self.assertEqual(result["status"], "PASS")
            self.assertEqual(result["tests"], 2)
            self.assertEqual(result["balanced_assignments"], 8000)
            self.assertEqual(result["unique_maximum_rank"], 1)
            self.assertAlmostEqual(result["exact_p"], 1 / 8000, places=15)
            self.assertGreater(result["correlation"], 0.9)
            self.assertLess(result["correlation"], 1.0)
        self.assertAlmostEqual(node["correlation"], python["correlation"], places=14)

    def test_hash_pinned_full_replay_matches_independent_oracle(self) -> None:
        node = run_json(["node", str(NODE_SCRIPT)])
        python = run_json([sys.executable, str(PYTHON_ORACLE)])
        receipt = json.loads(RECEIPT_FILE.read_text(encoding="utf-8"))

        self.assertEqual(node["schema"], "sdr8266-e4-iq-aligned-energy-coupling-exploratory-v1")
        self.assertEqual(node["claim_class"], "EXPLORATORY_POSTHOC")
        self.assertEqual(node["physical_operations"], "NOT_RUN_IN_THIS_ANALYSIS")
        self.assertFalse(node["hardware_accessed"])
        self.assertFalse(node["radio_emission"])
        self.assertEqual(node["inputs"]["capture_count"], 36)
        self.assertEqual(node["inputs"]["matched_pair_count"], 18)
        self.assertEqual(node["inputs"]["geometry"], {
            "antenna_center_spacing_cm": 31,
            "pcb_edge_gap_cm": 29,
        })
        self.assertEqual(len(node["records"]), 36)
        self.assertEqual(len(python["records"]), 36)

        expected = {
            "active_median_r": 0.713601079199693,
            "off_median_r": -0.08949501507998657,
            "mean_active_minus_off_fisher_z": 0.9473198530260147,
        }
        for key, value in expected.items():
            self.assertAlmostEqual(node["summary"][key], value, places=12)
            self.assertAlmostEqual(python["summary"][key], value, places=12)

        randomization = node["summary"]["exact_balanced_order_test"]
        self.assertEqual(randomization["assignments"], 8000)
        self.assertEqual(randomization["upper_tail_rank"], 1)
        self.assertEqual(randomization["ties_at_observed"], 1)
        self.assertEqual(randomization["one_sided_p"], 1 / 8000)

        for key in ("summary", "inputs", "pairs", "records", "source_hashes"):
            self.assert_tree_matches(node[key], python[key], key)
            self.assert_tree_matches(node[key], receipt[key], "receipt." + key)
        self.assertEqual(node["source_hashes"], python["source_hashes"])
        self.assertEqual(node["inputs"], python["inputs"])

        node_records = {row["capture_id"]: row for row in node["records"]}
        python_records = {row["capture_id"]: row for row in python["records"]}
        self.assertEqual(set(node_records), set(python_records))
        self.assertEqual(len(node_records), 36)
        for capture_id, left in node_records.items():
            right = python_records[capture_id]
            for field in ("pair_id", "profile", "block", "sequence", "role", "active_first",
                          "mapping", "e4_sample_count", "cf32_sample_count", "paired_sample_count",
                          "inputs"):
                self.assertEqual(left[field], right[field], capture_id + ": " + field)
            self.assertEqual(left["mapping"], "E4[n] ↔ CF32[4n]")
            self.assertEqual(left["e4_sample_count"], 1024)
            self.assertEqual(left["cf32_sample_count"], 4096)
            self.assertEqual(left["paired_sample_count"], 1024)
            self.assertAlmostEqual(
                left["pearson_r_log1p_e4_vs_log1p_cf32_power"],
                right["pearson_r_log1p_e4_vs_log1p_cf32_power"],
                delta=1e-12,
            )
            self.assertAlmostEqual(left["fisher_z"], right["fisher_z"], delta=1e-12)
            for file_ref in left["inputs"].values():
                self.assertEqual(len(file_ref["sha256"]), 64, capture_id)

    def test_source_hashes_match_checked_files(self) -> None:
        result = run_json(["node", str(NODE_SCRIPT)])
        for source in result["source_hashes"]:
            path = ROOT / pathlib.PurePosixPath(source["path"])
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), source["sha256"])


if __name__ == "__main__":
    unittest.main()
