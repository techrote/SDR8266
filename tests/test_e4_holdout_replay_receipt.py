from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from tools.e4_holdout_replay_adapter import adapt_replay_manifest
from tools.e4_holdout_replay_receipt import (
    NODE_REPLAY_SCHEMA,
    RECEIPT_SCHEMA,
    ReplayReceiptError,
    create_replay_invocation_receipt,
)


def _write_json(path: Path, value: dict) -> bytes:
    data = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return data


class E4HoldoutReplayReceiptTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.plan_path = self.root / "research/receiver-inference-002/plan.json"
        self.templates_path = self.root / "research/receiver-inference-002/templates.json"
        self.original_path = self.root / "capture/capture-manifest.final.json"
        self.adapted_path = self.root / "capture/capture-manifest.replay-adapter.json"
        self.node_source_path = self.root / "research/receiver-inference-002/e4_prospective_holdout.mjs"
        self.oracle_source_path = self.root / "tests/e4_prospective_replay_oracle.py"
        self.adapter_source_path = self.root / "tools/e4_holdout_replay_adapter.py"
        self.node_report_path = self.root / "capture/node-replay.json"
        self.python_report_path = self.root / "capture/python-oracle.json"
        self.output_path = self.root / "capture/invocation.json"

        self.node_source_path.parent.mkdir(parents=True, exist_ok=True)
        self.node_source_path.write_bytes(b"pinned Node reader test source\n")
        self.oracle_source_path.parent.mkdir(parents=True, exist_ok=True)
        self.oracle_source_path.write_bytes(b"pinned Python oracle test source\n")
        actual_adapter = Path(__import__(
            "tools.e4_holdout_replay_adapter", fromlist=["__file__"]
        ).__file__)
        self.adapter_source_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(actual_adapter, self.adapter_source_path)
        source_entries = [
            {"path": "research/receiver-inference-002/e4_prospective_holdout.mjs",
             "sha256": hashlib.sha256(self.node_source_path.read_bytes()).hexdigest()},
            {"path": "tests/e4_prospective_replay_oracle.py",
             "sha256": hashlib.sha256(self.oracle_source_path.read_bytes()).hexdigest()},
        ]
        self.templates = {"source_files": source_entries}
        templates_bytes = _write_json(self.templates_path, self.templates)
        template_hash = hashlib.sha256(templates_bytes).hexdigest()

        schedule = []
        records = []
        for sequence in range(1, 37):
            role = "active" if sequence % 2 else "off"
            capture_id = f"fixture-{sequence:02d}"
            phase = "post_active" if role == "active" else "off_capture"
            schedule.append({"sequence": sequence, "capture_id": capture_id, "role": role})
            state_path = self.root / "capture/states" / f"{capture_id}.json"
            state_bytes = _write_json(state_path, {
                "schema": "sdr8266-e4-holdout-row-source-state-v1",
                "capture_id": capture_id,
                "role": role,
                "sequence": sequence,
                "phase": phase,
                "device_alias": "Board B",
                "result": "PASS",
            })
            records.append({
                "capture_id": capture_id,
                "role": role,
                "sequence": sequence,
                "source_state": {
                    "path": state_path.relative_to(self.root).as_posix(),
                    "sha256": hashlib.sha256(state_bytes).hexdigest(),
                },
            })
        self.plan = {
            "schema": "sdr8266-e4-prospective-holdout-plan-v1",
            "reference_template_sha256": template_hash,
            "schedule": schedule,
        }
        plan_bytes = _write_json(self.plan_path, self.plan)
        self.plan_hash = hashlib.sha256(plan_bytes).hexdigest()
        self.manifest = {
            "schema": "sdr8266-e4-prospective-holdout-captures-v1",
            "result": "PASS",
            "plan_sha256": self.plan_hash,
            "records": records,
        }
        self.original_bytes = _write_json(self.original_path, self.manifest)
        adapt_replay_manifest(self.root, self.plan_path, self.original_path, self.adapted_path)
        self.node_report = {
            "schema": NODE_REPLAY_SCHEMA,
            "plan_sha256": self.plan_hash,
            "template_artifact_sha256": template_hash,
            "hardware_accessed_by_replay": False,
            "radio_emission_by_replay": False,
            "integrity_gate": "PASS",
            "source_state_gate": "PASS",
            "input_counts": {"records": 36, "active": 18, "off": 18},
            "exact_frame_recovery": {
                "active_exact_frame_and_crc": 9,
                "active_records": 18,
                "off_exact_expected_frame_and_crc": 0,
                "off_records": 18,
            },
            "shape_gate": {
                "status": "PASS",
                "profile_specificity_randomization": {
                    "assignments": 720,
                    "statistic_mean_active_profile_margin": 0.25,
                    "p_value_active_profile_margin_one_sided": 0.04,
                    "statistic_mean_active_minus_off_profile_margin": 0.35,
                    "p_value_one_sided": 0.03,
                },
                "secondary_source_state_association": {
                    "assignments": 8000,
                    "statistic_mean_active_minus_off": 0.45,
                    "p_value_one_sided": 0.001,
                },
            },
        }
        self.python_report = {
            "status": "PASS", "records": 36, "pairs": 18,
            "active_exact_frame_and_crc": 9,
            "off_exact_expected_frame_and_crc": 0,
            "profile_randomization_assignments": 720,
            "profile_randomization_statistic": 0.35,
            "profile_randomization_p_value": 0.03,
            "profile_active_specificity_statistic": 0.25,
            "profile_active_specificity_p_value": 0.04,
            "source_state_randomization_assignments": 8000,
            "source_state_randomization_statistic": 0.45,
            "source_state_randomization_p_value": 0.001,
        }
        _write_json(self.node_report_path, self.node_report)
        _write_json(self.python_report_path, self.python_report)

    def _create(self):
        return create_replay_invocation_receipt(
            self.root,
            plan_path=self.plan_path,
            templates_path=self.templates_path,
            original_manifest_path=self.original_path,
            adapted_manifest_path=self.adapted_path,
            adapter_source_path=self.adapter_source_path,
            node_analyzer_path=self.node_source_path,
            node_report_path=self.node_report_path,
            python_oracle_path=self.oracle_source_path,
            python_report_path=self.python_report_path,
            output_path=self.output_path,
        )

    def test_binds_original_adapter_analyzers_and_agreeing_reports(self):
        receipt = self._create()

        self.assertEqual(receipt["schema"], RECEIPT_SCHEMA)
        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(receipt["scientific_gate_status"], "PASS")
        self.assertEqual(receipt["artifacts"]["original_capture_manifest"]["sha256"],
                         hashlib.sha256(self.original_bytes).hexdigest())
        self.assertEqual(receipt["input_counts"]["records"], 36)
        self.assertTrue(self.output_path.is_file())

    def test_rejects_report_difference(self):
        self.python_report["profile_randomization_p_value"] = 0.2
        _write_json(self.python_report_path, self.python_report)

        with self.assertRaisesRegex(ReplayReceiptError, "profile difference p value"):
            self._create()
        self.assertFalse(self.output_path.exists())

    def test_rejects_adapter_change_outside_two_derived_fields(self):
        adapted = json.loads(self.adapted_path.read_text(encoding="utf-8"))
        adapted["records"][0]["capture_id"] = "changed"
        _write_json(self.adapted_path, adapted)

        with self.assertRaisesRegex(ReplayReceiptError, "changed fields beyond"):
            self._create()
        self.assertFalse(self.output_path.exists())


if __name__ == "__main__":
    unittest.main()
