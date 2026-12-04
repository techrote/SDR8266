"""Focused tests for fixed-offset E4/CF32 temporal-specificity diagnostics."""

from __future__ import annotations

import hashlib
import json
import math
import pathlib
import shutil
import subprocess
import struct
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]
RESEARCH = ROOT / "research/receiver-inference-002"
SCRIPT = RESEARCH / "e4_iq_energy_fixed_lag_diagnostic.mjs"
BASE_SCRIPT = RESEARCH / "e4_iq_energy_coupling_replay.mjs"
METHOD = RESEARCH / "E4-IQ-FIXED-LAG-DIAGNOSTIC-METHOD.md"
RECEIPT = RESEARCH / "e4-iq-energy-fixed-lag-diagnostic-receipt.json"
OFFSETS = [0, 1, 2, 3, 4, 16, 64, 256]
EXPECTED_COUNTS = [1024, 1024, 1024, 1024, 1023, 1020, 1008, 960]
MANIFEST_REL = pathlib.PurePosixPath(
    "evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/capture-manifest.final.json"
)
PLAN_REL = pathlib.PurePosixPath("research/receiver-inference-002/e4-prospective-holdout-plan.json")
MANIFEST_SHA256 = "e45d227f3123916faf10b226dce028572fe9acd8696717a6edebcbc3c56660b5"
PLAN_SHA256 = "b99b5ad9bb196fb96f7b4df80e744ae4b48f4ea8ea9fd833818963a8502c3acf"
SCHEDULE_SHA256 = "1551360a64d63a2fcd4f68105d5ea6960cb6d426f54aca4d8d9cfab75246e5e9"


def _read_hashed(relative: pathlib.PurePosixPath | str, expected: str) -> bytes:
    data = (ROOT / pathlib.PurePosixPath(relative)).read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise AssertionError(f"independent input SHA-256 mismatch: {relative}")
    return data


def _pearson(left: list[float], right: list[float]) -> float:
    mean_left = math.fsum(left) / len(left)
    mean_right = math.fsum(right) / len(right)
    sum_left = math.fsum((value - mean_left) ** 2 for value in left)
    sum_right = math.fsum((value - mean_right) ** 2 for value in right)
    cross = math.fsum((a - mean_left) * (b - mean_right) for a, b in zip(left, right))
    return cross / math.sqrt(sum_left * sum_right)


def _independent_fixed_lag_recompute() -> dict[str, dict[int, float]]:
    manifest_bytes = _read_hashed(MANIFEST_REL, MANIFEST_SHA256)
    plan_bytes = _read_hashed(PLAN_REL, PLAN_SHA256)
    manifest = json.loads(manifest_bytes)
    plan = json.loads(plan_bytes)
    schedule_bytes = json.dumps(plan["schedule"], separators=(",", ":"), ensure_ascii=False).encode()
    if hashlib.sha256(schedule_bytes).hexdigest() != SCHEDULE_SHA256:
        raise AssertionError("independent schedule digest mismatch")
    if manifest["plan_sha256"] != PLAN_SHA256 or manifest["schedule_sha256"] != SCHEDULE_SHA256:
        raise AssertionError("independent manifest plan identity mismatch")

    correlations: dict[str, dict[int, float]] = {}
    for row in manifest["records"]:
        binding = json.loads(_read_hashed(row["binding"]["path"], row["binding"]["sha256"]))
        sidecar = json.loads(_read_hashed(row["sidecar"]["path"], row["sidecar"]["sha256"]))
        e4_meta = json.loads(_read_hashed(row["metadata"]["path"], row["metadata"]["sha256"]))
        _read_hashed(row["source_state"]["path"], row["source_state"]["sha256"])
        if binding["capture_id"] != row["capture_id"] or binding["plan_sha256"] != PLAN_SHA256:
            raise AssertionError("independent capture binding mismatch")

        e4_bytes = _read_hashed(row["raw"]["path"], row["raw"]["sha256"])
        e4_values = [float(value[0]) for value in struct.iter_unpack("<I", e4_bytes)]
        if len(e4_values) != 1024:
            raise AssertionError("independent E4 sample count mismatch")
        cf32_rel = pathlib.PurePosixPath(row["sidecar"]["path"]).parent / sidecar["complex_file"]
        cf32_bytes = _read_hashed(cf32_rel, sidecar["complex_sha256"])
        cf32 = list(struct.iter_unpack("<ff", cf32_bytes))
        if len(cf32) != 4096:
            raise AssertionError("independent CF32 sample count mismatch")
        cf32_meta_rel = pathlib.PurePosixPath(row["sidecar"]["path"]).parent / sidecar["metadata_file"]
        cf32_meta = json.loads(_read_hashed(cf32_meta_rel, sidecar["metadata_sha256"]))
        if (e4_meta["sample_count"] != 1024 or e4_meta["iq_sample_stride"] != 4
                or e4_meta["paired_iq_file"] != sidecar["complex_file"]
                or cf32_meta["sample_count"] != 4096 or cf32_meta["iq_order"] != "I,Q"):
            raise AssertionError("independent E4/CF32 mapping metadata mismatch")

        log_e4 = [math.log1p(value) for value in e4_values]
        log_power = [math.log1p(real * real + imag * imag) for real, imag in cf32]
        row_values = {}
        for delta, count in zip(OFFSETS, EXPECTED_COUNTS):
            paired = [log_power[4 * n + delta] for n in range(count)]
            row_values[delta] = _pearson(log_e4[:count], paired)
        correlations[row["capture_id"]] = row_values
    if len(correlations) != 36:
        raise AssertionError("independent manifest capture count mismatch")
    return correlations


def run_json(*args: str) -> dict:
    result = subprocess.run(
        ["node", str(SCRIPT), *args],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if result.returncode != 0:
        raise AssertionError(result.stdout + result.stderr)
    value = json.loads(result.stdout)
    if not isinstance(value, dict):
        raise AssertionError("diagnostic must emit a JSON object")
    return value


@unittest.skipUnless(shutil.which("node"), "Node.js is required for the replay")
class E4IqFixedLagDiagnosticTests(unittest.TestCase):
    def test_synthetic_smooth_and_independent_controls(self) -> None:
        result = run_json("--self-test")
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["tests"], 2)
        self.assertEqual(result["fixed_offsets"], OFFSETS)

        smooth = result["smooth_common_envelope"]
        self.assertEqual(smooth["status"], "PASS")
        smooth_values = {row["cf32_index_offset"]: row["pearson_r"] for row in smooth["correlations"]}
        self.assertGreater(smooth_values[0], 0.98)
        self.assertGreater(smooth_values[1], 0.98)
        self.assertLess(smooth_values[256], smooth_values[0] - 0.15)

        independent = result["independent_innovations"]
        self.assertEqual(independent["status"], "PASS")
        self.assertTrue(independent["all_fixed_offsets_below_0_15"])
        self.assertLess(independent["maximum_absolute_correlation"], 0.15)

    def test_hash_verified_replay_has_every_capture_pair_and_offset(self) -> None:
        result = run_json()
        self.assertEqual(json.loads(RECEIPT.read_text(encoding="utf-8")), result)
        independent = _independent_fixed_lag_recompute()
        self.assertEqual(result["schema"], "sdr8266-e4-iq-energy-fixed-lag-diagnostic-v1")
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["claim_class"], "RETROSPECTIVE_DESCRIPTIVE_ONLY")
        self.assertFalse(result["hardware_accessed"])
        self.assertFalse(result["radio_emission"])
        self.assertEqual(result["inference"],
                         "No p-values, assignment tests, confidence intervals, or lag-selection claims are computed.")
        self.assertEqual(result["method"]["fixed_cf32_index_offsets"], OFFSETS)
        self.assertEqual(
            [row["count"] for row in result["method"]["sample_counts"]["paired_per_offset"]],
            EXPECTED_COUNTS,
        )
        self.assertEqual(result["inputs"]["capture_count"], 36)
        self.assertEqual(result["inputs"]["matched_pair_count"], 18)
        self.assertEqual(result["inputs"]["geometry"], {
            "antenna_center_spacing_cm": 31,
            "pcb_edge_gap_cm": 29,
        })
        self.assertEqual(len(result["records"]), 36)
        self.assertEqual(len(result["pairs"]), 18)
        self.assertEqual(len(result["summary_by_fixed_offset"]), len(OFFSETS))
        self.assertEqual(len(result["profile_block_summaries"]), len(OFFSETS))

        for record in result["records"]:
            self.assertEqual(len(record["offsets"]), len(OFFSETS))
            self.assertEqual([row["cf32_index_offset"] for row in record["offsets"]], OFFSETS)
            self.assertEqual([row["paired_sample_count"] for row in record["offsets"]], EXPECTED_COUNTS)
            for offset in record["offsets"]:
                self.assertAlmostEqual(
                    offset["pearson_r"],
                    independent[record["capture_id"]][offset["cf32_index_offset"]],
                    delta=1e-12,
                )
            for input_ref in (record["inputs"]["e4_raw"], record["inputs"]["cf32_raw"]):
                self.assertEqual(
                    hashlib.sha256((ROOT / pathlib.PurePosixPath(input_ref["path"])).read_bytes()).hexdigest(),
                    input_ref["sha256"],
                )

        for pair in result["pairs"]:
            self.assertEqual(len(pair["offsets"]), len(OFFSETS))
            self.assertEqual([row["cf32_index_offset"] for row in pair["offsets"]], OFFSETS)
            self.assertTrue(all("active_minus_off_fisher_z" in row for row in pair["offsets"]))

        for summary, delta, count in zip(result["summary_by_fixed_offset"], OFFSETS, EXPECTED_COUNTS):
            self.assertEqual(summary["cf32_index_offset"], delta)
            self.assertEqual(summary["paired_sample_count_per_capture"], count)
            self.assertEqual(summary["capture_count"], 36)
            self.assertEqual(summary["active_capture_count"], 18)
            self.assertEqual(summary["off_capture_count"], 18)
            self.assertEqual(summary["matched_pair_count"], 18)
            self.assertTrue(-1 <= summary["active_median_r"] <= 1)
            self.assertTrue(-1 <= summary["off_median_r"] <= 1)

        for grouped_summary, delta in zip(result["profile_block_summaries"], OFFSETS):
            self.assertEqual(grouped_summary["cf32_index_offset"], delta)
            self.assertEqual(len(grouped_summary["by_profile"]), 3)
            self.assertEqual(len(grouped_summary["by_block"]), 6)
            self.assertEqual(len(grouped_summary["by_profile_and_block"]), 18)
            for group in grouped_summary["by_profile"]:
                self.assertEqual(group["active_capture_count"], 6)
                self.assertEqual(group["off_capture_count"], 6)
                self.assertEqual(group["matched_pair_count"], 6)
                self.assertIsNotNone(group["mean_matched_pair_active_minus_off_fisher_z"])
                self.assertIsNotNone(group["median_matched_pair_active_minus_off_fisher_z"])
            for group in grouped_summary["by_block"]:
                self.assertEqual(group["active_capture_count"], 3)
                self.assertEqual(group["off_capture_count"], 3)
                self.assertEqual(group["matched_pair_count"], 3)
            for group in grouped_summary["by_profile_and_block"]:
                self.assertEqual(group["active_capture_count"], 1)
                self.assertEqual(group["off_capture_count"], 1)
                self.assertEqual(group["matched_pair_count"], 1)

    def test_zero_offset_matches_frozen_exact_alignment_replay(self) -> None:
        diagnostic = run_json()
        base = subprocess.run(
            ["node", str(BASE_SCRIPT)], cwd=ROOT, check=True, capture_output=True,
            text=True, encoding="utf-8",
        )
        base_report = json.loads(base.stdout)
        expected = {row["capture_id"]: row for row in base_report["records"]}
        for record in diagnostic["records"]:
            zero = record["offsets"][0]
            self.assertEqual(zero["cf32_index_offset"], 0)
            self.assertEqual(zero["paired_sample_count"], 1024)
            self.assertAlmostEqual(
                zero["pearson_r"],
                expected[record["capture_id"]]["pearson_r_log1p_e4_vs_log1p_cf32_power"],
                delta=1e-12,
            )

    def test_source_hashes_bind_new_method_and_script(self) -> None:
        result = run_json()
        by_path = {item["path"]: item for item in result["source_hashes"]}
        for relative, path in (
            ("research/receiver-inference-002/e4_iq_energy_fixed_lag_diagnostic.mjs", SCRIPT),
            ("research/receiver-inference-002/E4-IQ-FIXED-LAG-DIAGNOSTIC-METHOD.md", METHOD),
        ):
            self.assertIn(relative, by_path)
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), by_path[relative]["sha256"])


if __name__ == "__main__":
    unittest.main()
