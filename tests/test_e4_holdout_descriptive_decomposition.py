from __future__ import annotations

import copy
import hashlib
import json
import unittest
from pathlib import Path
from statistics import mean

from tools.e4_holdout_descriptive_decomposition import analyze_report


ROOT = Path(__file__).resolve().parents[1]
CAPTURE = ROOT / "evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture"


def _fixture() -> tuple[dict, dict]:
    rows = []
    for block in range(1, 7):
        for profile in range(3):
            pair_id = f"b{block:02d}-p{profile}"
            wrong_profiles = [str(value) for value in range(3) if value != profile]
            own_active = 0.7 + 0.01 * profile + 0.001 * block
            active_wrong = {
                wrong_profiles[0]: 0.2 + 0.001 * block,
                wrong_profiles[1]: 0.25 + 0.001 * profile,
            }
            rows.append({
                "capture_id": pair_id + "-on",
                "pair_id": pair_id,
                "profile": profile,
                "block": block,
                "role": "active",
                "exact_expected_frame_and_crc": (block + profile) % 2 == 0,
                "shape_correlation_to_profile_template": own_active,
                "shape_correlation_to_wrong_profile_templates": active_wrong,
            })
            rows.append({
                "capture_id": pair_id + "-off",
                "pair_id": pair_id,
                "profile": profile,
                "block": block,
                "role": "off",
                "exact_expected_frame_and_crc": False,
                "shape_correlation_to_profile_template": 0.1 + 0.001 * block,
                "shape_correlation_to_wrong_profile_templates": {
                    wrong_profiles[0]: 0.15,
                    wrong_profiles[1]: 0.2,
                },
            })
    active_margin = mean(
        row["shape_correlation_to_profile_template"]
        - max(row["shape_correlation_to_wrong_profile_templates"].values())
        for row in rows if row["role"] == "active"
    )
    report = {
        "schema": "sdr8266-e4-prospective-holdout-replay-v1",
        "physical_operations": "NONE",
        "hardware_accessed_by_replay": False,
        "radio_emission_by_replay": False,
        "plan_sha256": "plan-fixture",
        "template_artifact_sha256": "templates-fixture",
        "integrity_gate": "PASS",
        "source_state_gate": "PASS",
        "shape_gate": {"status": "PASS"},
        "records": rows,
    }
    invocation = {
        "schema": "sdr8266-e4-prospective-replay-invocation-v1",
        "result": "PASS",
        "scientific_gate_status": "PASS",
        "physical_operations": "NONE",
        "serial_accessed": False,
        "profile_specificity_randomization": {
            "statistic_mean_active_profile_margin": active_margin,
        },
        "artifacts": {
            "node_replay_report": {"path": "capture/report.json", "sha256": "0" * 64},
            "plan": {"sha256": "plan-fixture"},
            "templates": {"sha256": "templates-fixture"},
        },
        "_path": "capture/invocation.json",
        "_sha256": "invocation-fixture",
    }
    return report, invocation


class E4HoldoutDescriptiveDecompositionTests(unittest.TestCase):
    def test_actual_hash_bound_physical_report_reproduces_audited_decomposition(self):
        report_path = CAPTURE / "e4-prospective-replay.json"
        invocation_path = CAPTURE / "e4-prospective-replay-invocation.json"
        report_bytes = report_path.read_bytes()
        invocation = json.loads(invocation_path.read_text(encoding="utf-8"))
        self.assertEqual(
            hashlib.sha256(report_bytes).hexdigest(),
            invocation["artifacts"]["node_replay_report"]["sha256"],
        )
        invocation["_path"] = invocation_path.relative_to(ROOT).as_posix()
        invocation["_sha256"] = hashlib.sha256(invocation_path.read_bytes()).hexdigest()

        result = analyze_report(json.loads(report_bytes), invocation)

        self.assertEqual(result["analysis_class"], "POST_HOC_DESCRIPTIVE_ONLY")
        self.assertFalse(result["primary_gate_modified"])
        self.assertFalse(result["new_p_values_computed"])
        self.assertAlmostEqual(result["overall"]["active_correct_minus_best_wrong_mean"], 0.027216408294623764)
        self.assertEqual(
            [result["profiles"][str(p)]["active_exact_frame_and_crc"] for p in range(3)],
            [3, 1, 5],
        )
        self.assertEqual(result["profiles"]["1"]["active_correct_minus_best_wrong_negative_pairs"], 6)
        self.assertEqual(
            [result["blocks"][str(b)]["active_exact_frame_and_crc"] for b in range(1, 7)],
            [1, 1, 1, 1, 3, 2],
        )
        self.assertAlmostEqual(result["leave_one_block_out_active_margin_mean"]["5"], -0.03983, places=4)
        self.assertAlmostEqual(result["leave_one_block_out_active_margin_mean"]["6"], -0.04363, places=4)

    def test_synthetic_profile_block_matrix_produces_six_leave_one_out_values(self):
        report, invocation = _fixture()

        result = analyze_report(report, invocation)

        self.assertEqual(result["overall"]["active_exact_frame_and_crc"], 9)
        self.assertEqual(result["overall"]["off_exact_frame_and_crc"], 0)
        self.assertEqual(len(result["leave_one_block_out_active_margin_mean"]), 6)
        self.assertEqual(result["profiles"]["0"]["active_records"], 6)

    def test_rejects_bad_report_gate_and_noninteger_design_labels(self):
        report, invocation = _fixture()
        bad_gate = copy.deepcopy(report)
        bad_gate["integrity_gate"] = "FAIL"
        with self.assertRaisesRegex(ValueError, "integrity, source-state and shape gates"):
            analyze_report(bad_gate, invocation)

        bool_profile = copy.deepcopy(report)
        bool_profile["records"][0]["profile"] = True
        with self.assertRaisesRegex(ValueError, "invalid profile or block"):
            analyze_report(bool_profile, invocation)

    def test_rejects_duplicate_pair_cell_and_nonfinite_correlation(self):
        report, invocation = _fixture()
        duplicate_cell = copy.deepcopy(report)
        # Preserve row, pair, profile and block totals while making two cells
        # repeat and two cells disappear.
        for row in duplicate_cell["records"]:
            if row["pair_id"] == "b01-p1":
                row["profile"] = 0
            elif row["pair_id"] == "b02-p0":
                row["profile"] = 1
        with self.assertRaisesRegex(ValueError, "one matched pair for every profile/block cell"):
            analyze_report(duplicate_cell, invocation)

        nonfinite = copy.deepcopy(report)
        nonfinite["records"][0]["shape_correlation_to_profile_template"] = float("nan")
        with self.assertRaisesRegex(ValueError, "invalid own-template correlation"):
            analyze_report(nonfinite, invocation)

    def test_rejects_nonpassing_frozen_invocation(self):
        report, invocation = _fixture()
        invocation["scientific_gate_status"] = "FAIL"
        with self.assertRaisesRegex(ValueError, "primary scientific gate must have passed"):
            analyze_report(report, invocation)

    def test_rejects_hardware_access_or_emission_claims(self):
        report, invocation = _fixture()
        emission = copy.deepcopy(report)
        emission["radio_emission_by_replay"] = True
        with self.assertRaisesRegex(ValueError, "no hardware or RF emission"):
            analyze_report(emission, invocation)

        serial = copy.deepcopy(invocation)
        serial["serial_accessed"] = True
        with self.assertRaisesRegex(ValueError, "offline replay"):
            analyze_report(report, serial)


if __name__ == "__main__":
    unittest.main()
