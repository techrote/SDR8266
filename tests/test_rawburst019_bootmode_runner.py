from __future__ import annotations

import json
import sys
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "python"))

import run_rawburst019_bootmode as runner  # noqa: E402
from preregister_rawburst019_bootmode import expected_schedule  # noqa: E402


class Rawburst019BootmodeRunnerTests(unittest.TestCase):
    def _fixture(self, root: Path):
        seed = "0123456789ABCDEF"
        schedule = expected_schedule(seed)
        outputs = {
            "root": "evidence/test-bootmode",
            "preregistration": "evidence/test-bootmode/preregistration.json",
            "installation_checkpoint": "evidence/test-bootmode/installation.json",
            "run_order": "evidence/test-bootmode/run/run-order.json",
            "analysis": "evidence/test-bootmode/run/analysis.json",
            "independent_verification": "evidence/test-bootmode/run/independent-verification.json",
            "restoration_checkpoint": "evidence/test-bootmode/restoration.json",
        }
        plan = {
            "schema": "sdr8266-rawburst019-bootmode-preregistration/1",
            "mission": "SDR8266-RX-001",
            "randomization": {
                "seed_hex": seed,
                "block_order": [schedule[0]["receiver_connection_mode"],
                                schedule[4]["receiver_connection_mode"]],
            },
            "schedule": schedule,
            "outputs": outputs,
            "artifacts": {"rawburst019_target": {"image_sha256": "T" * 64}},
            "fixed_analysis": {"acquisition_integrity": {
                "required_sample_count_each": 2048}},
            "interpretation_boundary": "test only",
        }
        plan_path = root / outputs["preregistration"]
        plan_path.parent.mkdir(parents=True)
        plan_path.write_text(json.dumps(plan), encoding="utf-8")
        install_path = root / outputs["installation_checkpoint"]
        install_path.parent.mkdir(parents=True, exist_ok=True)
        installation = {
            "schema": "sdr8266-rawburst019-bootmode-installation/1",
            "result": "PASS",
            "preregistration_sha256": runner.sha256(plan_path),
            "target_image_sha256": "T" * 64,
            "ports": {"A": "A", "B": "B", "C": "C"},
            "usb_identity_sha256_by_alias": {"A": "1" * 64, "B": "2" * 64,
                                                "C": "3" * 64},
            "steps": [{"board_alias": "C"}],
            "installed_profiles_verified": True,
            "all_devices_radio_off_verified": True,
        }
        install_path.write_text(json.dumps(installation), encoding="utf-8")
        ports = {"A": "A", "B": "B", "C": "C"}
        identities = {"A": "1" * 64, "B": "2" * 64, "C": "3" * 64}
        return plan, plan_path, install_path, ports, identities

    def _run_with_mocks(self, temp_root: Path, *, fail_sequence: int | None = None,
                        precreate_run_dir: bool = False,
                        fail_terminal_checkpoint: bool = False):
        plan, plan_path, install_path, ports, identities = self._fixture(temp_root)
        if precreate_run_dir:
            (temp_root / plan["outputs"]["run_order"]).parent.mkdir(parents=True)
        source_sequences = {"persistent": 0}
        capture_modes: list[str] = []
        open_calls: list[str] = []

        def make_capture(mode: str):
            def capture(*args, **kwargs):
                row_path = Path(args[1] if mode == "fresh" else args[2])
                if mode == "fresh":
                    options = kwargs
                    sequence = 1
                else:
                    options = kwargs
                    source_sequences["persistent"] += 1
                    sequence = source_sequences["persistent"]
                row_sequence = int(row_path.name.split("-")[1])
                capture_modes.append(mode)
                if fail_sequence == row_sequence:
                    raise RuntimeError("synthetic capture failure")
                payload = b"\x00\x00\x00\x00" * 2048
                row_path.write_bytes(payload)
                sidecar = Path(f"{row_path}.capture.json")
                sidecar.write_text(json.dumps({"result": "PASS"}), encoding="utf-8")
                return {
                    "result": "PASS",
                    "payload_sha256": runner.sha256(row_path),
                    "capture_sequence": sequence,
                }
            return capture

        def fake_status(*args, **kwargs):
            version = "0.1.3" if args and args[0] == "A" else "0.1.9"
            return {"result": "PASS", "radio_off_verified": True,
                    "firmware": {"version": version}}

        def fake_source(*args, **kwargs):
            return {"result": "PASS", "radio_off_verified": True,
                    "firmware": {"version": "0.1.18"}}

        def fake_connect(port, *args, **kwargs):
            open_calls.append(port)
            return nullcontext(object())

        def fake_checkpoint(path, value):
            if fail_terminal_checkpoint and value.get("phase") in {"COMPLETE", "STOPPED"}:
                raise OSError("synthetic terminal checkpoint failure")
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            Path(path).write_text(json.dumps(value), encoding="utf-8")

        with (
            patch.object(runner, "ROOT", temp_root),
            patch.object(runner, "validate_plan", return_value=(plan, ports, identities)),
            patch.object(runner, "read_json", side_effect=lambda path: json.loads(Path(path).read_text(encoding="utf-8"))),
            patch.object(runner, "receiver_status", side_effect=fake_status),
            patch.object(runner, "source_status", side_effect=fake_source),
            patch.object(runner, "safe_all_off", return_value={
                alias: {"result": "PASS", "radio_off_verified": True}
                for alias in "ABC"}),
            patch.object(runner, "write_checkpoint", side_effect=fake_checkpoint),
            patch.object(runner, "probe_rawburst019_rejections", return_value={
                "result": "PASS", "valid_go_sent": False}),
            patch.object(runner.rawburst_capture, "_connect", side_effect=fake_connect),
            patch.object(runner, "capture_raw32_019_port", side_effect=make_capture("fresh")),
            patch.object(runner, "capture_raw32_019_serial", side_effect=make_capture("persistent")),
            patch.object(runner, "read_raw32", return_value=(np.zeros(2048, dtype=np.complex64),
                                                               {"source_capture_receipt": {}})),
            patch.object(runner, "_validate_capture", return_value=None),
            patch.object(runner, "restore", return_value={"result": "PASS"}) as restore_mock,
        ):
            result, restoration = runner.run(plan_path, install_path)

        return result, restoration, capture_modes, open_calls, restore_mock

    def test_run_uses_one_persistent_open_and_four_fresh_opens(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            result, restoration, capture_modes, open_calls, restore_mock = self._run_with_mocks(
                Path(temp).resolve())

        self.assertEqual(result["result"], "PASS", result.get("failure"))
        self.assertEqual(result["completed_sequence_count"], 8)
        self.assertEqual(restoration["result"], "PASS")
        self.assertEqual(capture_modes.count("fresh"), 4)
        self.assertEqual(capture_modes.count("persistent"), 4)
        self.assertEqual(len(open_calls), 1)
        self.assertEqual(result["connection_manipulation_check"]["overall_result"], "PASS")
        restore_mock.assert_called_once()

    def test_first_capture_error_stops_schedule_and_still_restores(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            result, restoration, capture_modes, _, restore_mock = self._run_with_mocks(
                Path(temp).resolve(), fail_sequence=1)

        self.assertEqual(result["result"], "FAIL")
        self.assertEqual(result["completed_sequence_count"], 0)
        self.assertEqual(len(capture_modes), 1)
        self.assertEqual(result["failure"]["message"], "synthetic capture failure")
        self.assertEqual(restoration["result"], "PASS")
        restore_mock.assert_called_once()

    def test_setup_failure_after_install_still_attempts_restoration(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            result, restoration, capture_modes, _, restore_mock = self._run_with_mocks(
                Path(temp).resolve(), precreate_run_dir=True)

        self.assertEqual(result["result"], "FAIL")
        self.assertEqual(result["phase"], "SETUP-FAILED-RECOVERY-REQUIRED")
        self.assertIn("existing directory", result["failure"]["message"])
        self.assertEqual(capture_modes, [])
        self.assertEqual(restoration["result"], "PASS")
        restore_mock.assert_called_once()
        self.assertIsNone(restore_mock.call_args.args[2])
        self.assertEqual(
            restore_mock.call_args.kwargs["recovery_failure"]["type"],
            "FileExistsError")

    def test_terminal_checkpoint_failure_still_attempts_restoration(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            result, restoration, capture_modes, _, restore_mock = self._run_with_mocks(
                Path(temp).resolve(), fail_terminal_checkpoint=True)

        self.assertEqual(len(capture_modes), 8)
        self.assertEqual(result["result"], "FAIL")
        self.assertEqual(
            result["failure"]["message"],
            "terminal run-order checkpoint failed: synthetic terminal checkpoint failure")
        self.assertEqual(restoration["result"], "PASS")
        restore_mock.assert_called_once()


if __name__ == "__main__":
    unittest.main()
