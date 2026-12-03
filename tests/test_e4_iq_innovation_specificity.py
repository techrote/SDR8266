"""Tests for retrospective E4/CF32 innovation-specificity analysis."""

from __future__ import annotations

import hashlib
import json
import math
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]
RESEARCH = ROOT / "research/receiver-inference-002"
SCRIPT = RESEARCH / "e4_iq_innovation_specificity.mjs"
ORACLE = RESEARCH / "e4_iq_innovation_specificity_oracle.py"
RECEIPT = RESEARCH / "e4-iq-innovation-specificity-receipt.json"
LAGS = [0, 1, 4, 16, 64]
COUNTS = [1023, 1022, 1019, 1007, 959]
MANIFEST_SHA256 = "e45d227f3123916faf10b226dce028572fe9acd8696717a6edebcbc3c56660b5"
PLAN_SHA256 = "b99b5ad9bb196fb96f7b4df80e744ae4b48f4ea8ea9fd833818963a8502c3acf"


def _run_json(command: list[str], *, input_text: str | None = None) -> dict:
    completed = subprocess.run(
        command,
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        input=input_text,
    )
    if completed.returncode != 0:
        raise AssertionError(completed.stdout + completed.stderr)
    value = json.loads(completed.stdout)
    if not isinstance(value, dict):
        raise AssertionError("command did not emit a JSON object")
    return value


def _compare(left, right, label="report"):
    if isinstance(left, bool) or isinstance(right, bool):
        if type(left) is not type(right) or left != right:
            raise AssertionError(f"boolean mismatch at {label}")
        return
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        if not math.isclose(float(left), float(right), rel_tol=0.0, abs_tol=1e-12):
            raise AssertionError(f"numeric mismatch at {label}: {left!r} != {right!r}")
        return
    if type(left) is not type(right):
        raise AssertionError(f"type mismatch at {label}")
    if isinstance(left, dict):
        if left.keys() != right.keys():
            raise AssertionError(f"field mismatch at {label}")
        for key in left:
            _compare(left[key], right[key], label + "." + key)
        return
    if isinstance(left, list):
        if len(left) != len(right):
            raise AssertionError(f"length mismatch at {label}")
        for index, (a, b) in enumerate(zip(left, right)):
            _compare(a, b, label + f"[{index}]")
        return
    if left != right:
        raise AssertionError(f"value mismatch at {label}: {left!r} != {right!r}")


@unittest.skipUnless(shutil.which("node"), "Node.js is required for the independent replay")
class E4IqInnovationSpecificityTests(unittest.TestCase):
    def setUp(self):
        self.node_report = _run_json(["node", str(SCRIPT)])

    def test_hash_bound_node_python_replay_and_saved_receipt(self):
        self.assertTrue(RECEIPT.is_file(), "generated retrospective receipt must be retained")
        receipt = json.loads(RECEIPT.read_text(encoding="utf-8"))
        _compare(receipt, self.node_report, "checked-in receipt")

        python_report = _run_json([sys.executable, str(ORACLE)])
        _compare(self.node_report, python_report, "independent oracle")

        self.assertEqual(self.node_report["schema"], "sdr8266-e4-iq-innovation-specificity-v1")
        self.assertEqual(self.node_report["status"], "PASS")
        self.assertEqual(self.node_report["claim_class"], "RETROSPECTIVE_EXPLORATORY")
        self.assertFalse(self.node_report["hardware_accessed"])
        self.assertFalse(self.node_report["radio_emission"])
        self.assertEqual(self.node_report["physical_operations"], "NOT_RUN_IN_THIS_ANALYSIS")
        self.assertIn("no p-values", self.node_report["inference"])

        sources = {item["path"]: item["sha256"] for item in self.node_report["source_hashes"]}
        for relative, path in (
            ("research/receiver-inference-002/e4_iq_innovation_specificity.mjs", SCRIPT),
            ("research/receiver-inference-002/e4_iq_innovation_specificity_oracle.py", ORACLE),
        ):
            self.assertIn(relative, sources)
            source_bytes = path.read_bytes()
            self.assertNotIn(
                b"\r", source_bytes,
                f"{relative} is byte-pinned by the receipt and must check out with LF endings",
            )
            self.assertEqual(hashlib.sha256(source_bytes).hexdigest(), sources[relative])

        inputs = self.node_report["inputs"]
        self.assertEqual(inputs["final_manifest"]["sha256"], MANIFEST_SHA256)
        self.assertEqual(inputs["plan"]["sha256"], PLAN_SHA256)
        self.assertEqual(inputs["capture_count"], 36)
        self.assertEqual(inputs["matched_pair_count"], 18)
        self.assertEqual(inputs["geometry"], {
            "antenna_center_spacing_cm": 31,
            "pcb_edge_gap_cm": 29,
        })

    def test_fixed_difference_lags_counts_and_all_schedule_rows(self):
        report = self.node_report
        self.assertEqual(report["method"]["fixed_positive_lags_e4_samples"], LAGS)
        self.assertEqual(report["method"]["equivalent_fixed_cf32_offsets"], [0, 4, 16, 64, 256])
        self.assertEqual(
            [row["count"] for row in report["method"]["counts"]["differences_by_lag"]],
            COUNTS,
        )
        self.assertEqual(len(report["records"]), 36)
        self.assertEqual(len(report["pairs"]), 18)
        self.assertEqual(
            sum(row["role"] == "active" for row in report["records"]),
            18,
        )
        self.assertEqual(
            sum(row["role"] == "off" for row in report["records"]),
            18,
        )
        self.assertEqual(
            [(row["profile"], row["matched_pair_count"])
             for row in report["summaries"]["by_profile"]],
            [(0, 6), (1, 6), (2, 6)],
        )
        self.assertEqual(
            [(row["block"], row["matched_pair_count"])
             for row in report["summaries"]["by_block"]],
            [(1, 3), (2, 3), (3, 3), (4, 3), (5, 3), (6, 3)],
        )
        self.assertEqual(len(report["summaries"]["by_profile_and_block"]), 18)
        for row in report["records"]:
            self.assertEqual(
                [item["lag_e4_samples"] for item in row["lag_correlations"]],
                LAGS,
            )
            self.assertEqual(
                [item["paired_difference_count"] for item in row["lag_correlations"]],
                COUNTS,
            )
            for value in row["lag_correlations"]:
                self.assertTrue(math.isfinite(value["pearson_r"]))
                self.assertTrue(-1 < value["pearson_r"] < 1)
                self.assertTrue(math.isfinite(value["fisher_z"]))
            for key in ("e4_raw", "cf32_raw", "capture_sidecar", "e4_metadata",
                        "cf32_metadata", "capture_binding", "source_state"):
                self.assertEqual(len(row["inputs"][key]["sha256"]), 64)
        self.assertTrue(all("active_minus_off_specificity_score" in pair for pair in report["pairs"]))

        serialized = json.dumps(report).lower()
        self.assertNotIn('"p_value"', serialized)
        self.assertNotIn('"p-value"', serialized)

    def test_oracle_parity_cli_and_tamper_rejection(self):
        with tempfile.TemporaryDirectory(prefix="sdr8266-e4-innovation-") as directory:
            node_path = pathlib.Path(directory) / "node-report.json"
            node_path.write_text(json.dumps(self.node_report), encoding="utf-8")
            parity = _run_json([sys.executable, str(ORACLE), "--node-report", str(node_path)])
            self.assertEqual(parity["schema"], "sdr8266-e4-iq-innovation-specificity-oracle-check-v1")
            self.assertEqual(parity["status"], "PASS")
            self.assertEqual(parity["capture_count"], 36)
            self.assertEqual(parity["matched_pair_count"], 18)
            self.assertGreater(parity["numeric_fields_compared"], 1000)
            self.assertTrue(parity["independent_raw_hash_validation"])
            self.assertFalse(parity["hardware_accessed"])

            altered = json.loads(json.dumps(self.node_report))
            altered["records"][0]["specificity_score"] += 0.01
            tampered_path = pathlib.Path(directory) / "altered-node-report.json"
            tampered_path.write_text(json.dumps(altered), encoding="utf-8")
            rejected = subprocess.run(
                [sys.executable, str(ORACLE), "--node-report", str(tampered_path)],
                cwd=ROOT,
                check=False,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn("Node/Python numeric parity mismatch", rejected.stderr)

    def test_three_deterministic_synthetic_controls_in_both_languages(self):
        node = _run_json(["node", str(SCRIPT), "--self-test"])
        python = _run_json([sys.executable, str(ORACLE), "--self-test"])
        _compare(node, python, "synthetic controls")
        self.assertEqual(node["status"], "PASS")
        self.assertEqual(node["fixed_lags_e4_samples"], LAGS)
        slow = node["slow_shared_envelope_independent_innovations"]
        fast = node["exact_aligned_fast_innovations"]
        delayed = node["known_four_sample_positive_delay"]
        independent = node["independent_streams"]
        self.assertEqual(slow["status"], "PASS")
        self.assertEqual(fast["status"], "PASS")
        self.assertEqual(delayed["status"], "PASS")
        self.assertEqual(independent["status"], "PASS")
        self.assertLess(abs(slow["specificity_score"]), 0.4)
        self.assertGreater(fast["specificity_score"], 1.5)
        delayed_by_lag = {
            row["lag_e4_samples"]: row["pearson_r"]
            for row in delayed["lag_correlations"]
        }
        self.assertLess(abs(delayed_by_lag[0]), 0.15)
        self.assertGreater(delayed_by_lag[4], 0.98)
        self.assertGreater(
            delayed_by_lag[4],
            max(value for lag, value in delayed_by_lag.items() if lag != 4) + 0.5,
        )
        self.assertTrue(delayed["zero_lag_near_zero"])
        self.assertTrue(delayed["registered_lag_four_strongest"])
        self.assertLess(independent["maximum_absolute_correlation"], 0.15)


if __name__ == "__main__":
    unittest.main()
