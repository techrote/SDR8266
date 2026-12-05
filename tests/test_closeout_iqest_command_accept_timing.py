from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from tools import closeout_iqest_command_accept_timing as closeout
from tools import qualify_iqest_command_accept_timing as qualification


class StoppedSessionTests(unittest.TestCase):
    def _session(self) -> dict:
        return {
            "schema": qualification.SESSION_SCHEMA,
            "experiment": "TEST",
            "plan_sha256": "A" * 64,
            "result": "INCONCLUSIVE",
            "capture_gate_result": "INCONCLUSIVE",
            "restoration_result": "REQUIRED",
            "controlled_tx_commanded": False,
            "captures": [
                {"capture_id": "capture-01", "result": "INCONCLUSIVE",
                 "error": "host parser could not read nested ACK"}
            ],
        }

    def test_stopped_inconclusive_session_is_accepted_without_becoming_pass(self) -> None:
        session = self._session()
        self.assertEqual(closeout._stopped_session_problems(
            session, {"experiment": "TEST", "receiver_profile": {"captures": 12}},
            "A" * 64), [])
        self.assertEqual(session["result"], "INCONCLUSIVE")

    def test_closeout_rejects_rows_after_the_first_stop(self) -> None:
        session = self._session()
        session["captures"].append({"capture_id": "capture-02", "result": "PASS"})
        self.assertTrue(closeout._stopped_session_problems(
            session, {"experiment": "TEST", "receiver_profile": {"captures": 12}},
            "A" * 64))

    def test_stopped_capture_artifact_hashes_are_preserved(self) -> None:
        with tempfile.TemporaryDirectory(dir=closeout.ROOT) as temp:
            directory = Path(temp)
            wire = directory / "capture-01.s26wire"
            wire.write_bytes(b"bounded raw wire")
            wire_hash = hashlib.sha256(wire.read_bytes()).hexdigest().upper()
            capture = {"raw_wire_file": wire.name, "raw_wire_sha256": wire_hash}
            capture_path = directory / "capture-01.capture.json"
            capture_path.write_text(json.dumps(capture), encoding="utf-8")
            capture_hash = hashlib.sha256(capture_path.read_bytes()).hexdigest().upper()
            session = self._session()
            session["captures"][0]["capture_artifact"] = {
                "file": capture_path.name, "sha256": capture_hash}

            records = closeout._validate_stopped_rows(session, directory)

        self.assertEqual(records[0]["result"], "INCONCLUSIVE")
        self.assertEqual(records[0]["raw_wire_sha256"], wire_hash)
        self.assertIsNone(records[0]["replay_receipt_sha256"])

    def test_closeout_rejects_a_capture_artifact_hash_mismatch(self) -> None:
        with tempfile.TemporaryDirectory(dir=closeout.ROOT) as temp:
            directory = Path(temp)
            capture_path = directory / "capture-01.capture.json"
            capture_path.write_text("{}", encoding="utf-8")
            session = self._session()
            session["captures"][0]["capture_artifact"] = {
                "file": capture_path.name, "sha256": "0" * 64}
            with self.assertRaisesRegex(ValueError, "capture receipt hash"):
                closeout._validate_stopped_rows(session, directory)

    def test_closeout_source_is_in_build_provenance(self) -> None:
        from tools import qualify_iqest_raw_register_build as build

        self.assertIn("tools/closeout_iqest_command_accept_timing.py", build.SOURCE_PATHS)


if __name__ == "__main__":
    unittest.main()
