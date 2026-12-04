from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from tools.e4_holdout_replay_adapter import (
    ADAPTER_SCHEMA,
    SOURCE_STATE_SCHEMA,
    ReplayAdapterError,
    adapt_replay_manifest,
)


def _write_json(path: Path, value: dict) -> bytes:
    raw = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    return raw


class E4HoldoutReplayAdapterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.plan_path = self.root / "plan.json"
        self.manifest_path = self.root / "capture-manifest.final.json"
        self.output_path = self.root / "capture-manifest.replay-adapter.json"
        self.plan = {
            "schema": "sdr8266-e4-prospective-holdout-plan-v1",
            "schedule": [],
        }
        records = []
        for sequence in range(1, 37):
            role = "active" if sequence % 2 else "off"
            capture_id = f"fixture-{sequence:02d}"
            planned = {"capture_id": capture_id, "role": role}
            self.plan["schedule"].append(planned)
            phase = "post_active" if role == "active" else "off_capture"
            state = {
                "schema": SOURCE_STATE_SCHEMA,
                "capture_id": capture_id,
                "role": role,
                "sequence": sequence,
                "phase": phase,
                "device_alias": "Board B",
                "result": "PASS",
            }
            state_path = self.root / "states" / f"{capture_id}.json"
            state_bytes = _write_json(state_path, state)
            records.append({
                "capture_id": capture_id,
                "role": role,
                "sequence": sequence,
                "source_state": {
                    "path": state_path.relative_to(self.root).as_posix(),
                    "sha256": hashlib.sha256(state_bytes).hexdigest(),
                },
            })
        plan_bytes = _write_json(self.plan_path, self.plan)
        self.manifest = {
            "schema": "sdr8266-e4-prospective-holdout-captures-v1",
            "result": "PASS",
            "capture_complete": True,
            "completed_rows": 36,
            "plan_sha256": hashlib.sha256(plan_bytes).hexdigest(),
            "records": records,
        }
        self.manifest_bytes = _write_json(self.manifest_path, self.manifest)

    def test_adds_only_hash_verified_reference_fields_and_preserves_source(self):
        result = adapt_replay_manifest(
            self.root, self.plan_path, self.manifest_path, self.output_path,
        )

        adapted = json.loads(self.output_path.read_text(encoding="utf-8"))
        original = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(self.manifest_path.read_bytes(), self.manifest_bytes)
        self.assertEqual(result["result"], "PASS")
        self.assertFalse(result["serial_accessed"])
        self.assertEqual(result["records"], 36)
        self.assertEqual(adapted["replay_adapter"]["schema"], ADAPTER_SCHEMA)
        self.assertEqual(adapted["replay_adapter"]["source_capture_manifest"]["sha256"],
                         hashlib.sha256(self.manifest_bytes).hexdigest())

        for before, after in zip(original["records"], adapted["records"]):
            ref_before = before["source_state"]
            ref_after = after["source_state"]
            self.assertEqual(ref_after["path"], ref_before["path"])
            self.assertEqual(ref_after["sha256"], ref_before["sha256"])
            self.assertEqual(set(ref_after) - set(ref_before), {"phase", "device_alias"})
            self.assertEqual(ref_after["phase"],
                             "post_active" if before["role"] == "active" else "off_capture")
            self.assertEqual(ref_after["device_alias"], "Board B")

    def test_rejects_source_receipt_hash_mismatch_before_writing_output(self):
        changed = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        changed["records"][0]["source_state"]["sha256"] = "0" * 64
        changed_bytes = _write_json(self.manifest_path, changed)
        self.addCleanup(self.manifest_path.write_bytes, self.manifest_bytes)
        changed["plan_sha256"] = self.manifest["plan_sha256"]
        _write_json(self.manifest_path, changed)

        with self.assertRaisesRegex(ReplayAdapterError, "hash differs"):
            adapt_replay_manifest(
                self.root, self.plan_path, self.manifest_path, self.output_path,
            )
        self.assertFalse(self.output_path.exists())
        self.assertNotEqual(self.manifest_path.read_bytes(), self.manifest_bytes)
        self.assertNotEqual(changed_bytes, self.manifest_bytes)

    def test_rejects_phase_disagreement_in_hash_verified_receipt(self):
        state_path = self.root / self.manifest["records"][0]["source_state"]["path"]
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state["phase"] = "off_capture"
        state_bytes = _write_json(state_path, state)
        record = self.manifest["records"][0]
        record["source_state"]["sha256"] = hashlib.sha256(state_bytes).hexdigest()
        _write_json(self.manifest_path, self.manifest)

        with self.assertRaisesRegex(ReplayAdapterError, "disagree"):
            adapt_replay_manifest(
                self.root, self.plan_path, self.manifest_path, self.output_path,
            )
        self.assertFalse(self.output_path.exists())

    def test_refuses_to_overwrite_adapter_manifest(self):
        self.output_path.write_text("keep", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            adapt_replay_manifest(
                self.root, self.plan_path, self.manifest_path, self.output_path,
            )
        self.assertEqual(self.output_path.read_text(encoding="utf-8"), "keep")


if __name__ == "__main__":
    unittest.main()
