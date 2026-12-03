from __future__ import annotations

import sys
import json
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "python"))

import run_rawburst019_bootmode_v2 as runner_v2  # noqa: E402
from run_rawburst019_bootmode_v2 import (  # noqa: E402
    FRESH_MODE,
    PERSISTENT_MODE,
    _scheduled_open_counts,
)
from verify_rawburst019_bootmode_v2 import (  # noqa: E402
    validate_connection_open_counts,
)
from preregister_rawburst019_bootmode import _canonical_source_sha256  # noqa: E402


def _schedule(first: str) -> tuple[list[dict[str, int | str]], list[str]]:
    second = PERSISTENT_MODE if first == FRESH_MODE else FRESH_MODE
    order = [first, second]
    rows = []
    sequence = 0
    for mode in order:
        for pair in range(2):
            for source_mode in ("bounded-active", "source-off"):
                sequence += 1
                rows.append({
                    "sequence": sequence,
                    "pair_id": f"{mode}-{pair}",
                    "pair_order": "active-first",
                    "source_mode": source_mode,
                    "receiver_alias": "C",
                    "receiver_connection_mode": mode,
                })
    return rows, order


def _run_mocked(block_order: list[str]) -> dict:
    temp = tempfile.TemporaryDirectory()
    root = Path(temp.name).resolve()
    schedule, _ = _schedule(block_order[0])
    outputs = {
        "root": "evidence/test-bootmode-v2",
        "preregistration": "evidence/test-bootmode-v2/preregistration.json",
        "installation_checkpoint": "evidence/test-bootmode-v2/installation.json",
        "run_order": "evidence/test-bootmode-v2/run/run-order.json",
        "restoration_checkpoint": "evidence/test-bootmode-v2/restoration.json",
    }
    plan = {
        "schema": "sdr8266-rawburst019-bootmode-preregistration/2",
        "mission": "SDR8266-RX-001",
        "randomization": {"seed_hex": "0123456789ABCDEF", "block_order": block_order},
        "schedule": schedule,
        "outputs": outputs,
        "artifacts": {"rawburst019_target": {"image_sha256": "T" * 64}},
        "interpretation_boundary": "test only",
        "implementation_file_sha256": {
            runner_v2.RUNNER_REPO_PATH: _canonical_source_sha256(Path(runner_v2.__file__)),
        },
    }
    plan_path = root / outputs["preregistration"]
    plan_path.parent.mkdir(parents=True)
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    ports = {"A": "A", "B": "B", "C": "C"}
    identities = {"A": "1" * 64, "B": "2" * 64, "C": "3" * 64}
    installation_path = root / outputs["installation_checkpoint"]
    installation_path.write_text(json.dumps({
        "schema": "sdr8266-rawburst019-bootmode-installation/1",
        "result": "PASS",
        "preregistration_sha256": runner_v2.sha256(plan_path),
        "target_image_sha256": "T" * 64,
        "ports": ports,
        "usb_identity_sha256_by_alias": identities,
        "steps": [{"board_alias": "C"}],
        "installed_profiles_verified": True,
        "all_devices_radio_off_verified": True,
    }), encoding="utf-8")

    persistent_sequence = 0

    def make_capture(mode: str):
        def capture(*args, **kwargs):
            nonlocal persistent_sequence
            payload_path = Path(args[1] if mode == "fresh" else args[2])
            if mode == "persistent":
                persistent_sequence += 1
                sequence = persistent_sequence
            else:
                sequence = 1
            payload_path.write_bytes(b"\x00\x00\x00\x00" * 2048)
            Path(f"{payload_path}.capture.json").write_text(
                json.dumps({"result": "PASS"}), encoding="utf-8")
            return {
                "result": "PASS",
                "payload_sha256": runner_v2.sha256(payload_path),
                "capture_sequence": sequence,
            }
        return capture

    def status(*args, **kwargs):
        version = "0.1.3" if args and args[0] == "A" else "0.1.9"
        return {"result": "PASS", "radio_off_verified": True,
                "firmware": {"version": version}}

    def source(*args, **kwargs):
        return {"result": "PASS", "radio_off_verified": True,
                "firmware": {"version": "0.1.18"}}

    def checkpoint(path, value):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value), encoding="utf-8")

    try:
        with (
            patch.object(runner_v2, "ROOT", root),
            patch.object(runner_v2, "validate_plan", return_value=(plan, ports, identities)),
            patch.object(runner_v2, "validate_schedule", return_value=None),
            patch.object(runner_v2, "write_checkpoint", side_effect=checkpoint),
            patch.object(runner_v2, "receiver_status", side_effect=status),
            patch.object(runner_v2, "source_status", side_effect=source),
            patch.object(runner_v2, "safe_all_off", return_value={
                alias: {"result": "PASS", "radio_off_verified": True}
                for alias in "ABC"}),
            patch.object(runner_v2, "probe_rawburst019_rejections", return_value={
                "result": "PASS", "valid_go_sent": False}),
            patch.object(runner_v2.rawburst_capture, "_connect",
                         return_value=nullcontext(object())),
            patch.object(runner_v2, "capture_raw32_019_port",
                         side_effect=make_capture("fresh")),
            patch.object(runner_v2, "capture_raw32_019_serial",
                         side_effect=make_capture("persistent")),
            patch.object(runner_v2, "read_raw32", return_value=(
                np.zeros(2048, dtype=np.complex64),
                {"source_capture_receipt": {}})),
            patch.object(runner_v2, "_validate_capture", return_value=None),
            patch.object(runner_v2, "restore", return_value={"result": "PASS"}),
        ):
            result, _ = runner_v2.run(plan_path, installation_path)
        if result["result"] != "PASS":
            raise AssertionError(result.get("failure"))
        return result
    finally:
        temp.cleanup()


class Rawburst019BootmodeRunnerV2Tests(unittest.TestCase):
    def test_fresh_first_has_cumulative_and_local_counts(self) -> None:
        schedule, block_order = _schedule(FRESH_MODE)

        counts = _scheduled_open_counts(schedule, block_order)

        self.assertEqual(
            [counts[sequence] for sequence in range(1, 5)],
            [{"total": sequence, "block": sequence} for sequence in range(1, 5)])
        self.assertEqual(
            [counts[sequence] for sequence in range(5, 9)],
            [{"total": 5, "block": 1}] * 4)

    def test_persistent_first_keeps_fresh_block_count_local(self) -> None:
        schedule, block_order = _schedule(PERSISTENT_MODE)

        counts = _scheduled_open_counts(schedule, block_order)

        self.assertEqual(
            [counts[sequence] for sequence in range(1, 5)],
            [{"total": 1, "block": 1}] * 4)
        self.assertEqual(
            [counts[sequence] for sequence in range(5, 9)],
            [{"total": sequence, "block": position}
             for position, sequence in enumerate(range(2, 6), start=1)])

    def test_run_receipts_are_correct_for_both_block_orders(self) -> None:
        for first_mode in (FRESH_MODE, PERSISTENT_MODE):
            with self.subTest(first_mode=first_mode):
                result = _run_mocked([first_mode,
                                      PERSISTENT_MODE if first_mode == FRESH_MODE else FRESH_MODE])
                self.assertIn("capture-session opens only",
                              result["scheduled_capture_session_open_count_scope"])
                sessions = {
                    row["receiver_connection_session_id"]: row
                    for row in result["connection_sessions"]
                }
                for mode in (FRESH_MODE, PERSISTENT_MODE):
                    captures = [row for row in result["captures"]
                                if row["receiver_connection_mode"] == mode]
                    expected_local = [1, 2, 3, 4] if mode == FRESH_MODE else [1] * 4
                    self.assertEqual(
                        [sessions[row["receiver_connection_session_id"]]["open_count_for_block"]
                         for row in captures],
                        expected_local)
                _, summary = validate_connection_open_counts({
                    "schedule": result["expected_schedule"],
                    "randomization": {"block_order": [
                        first_mode,
                        PERSISTENT_MODE if first_mode == FRESH_MODE else FRESH_MODE]},
                }, result)
                self.assertEqual(summary["result"], "PASS")
                self.assertIn("scheduled_capture_session_open_count_by_mode", summary)
                self.assertIn("initial status", summary["scope"])

    def test_rejects_duplicate_sequences_and_invalid_block_order(self) -> None:
        schedule, block_order = _schedule(PERSISTENT_MODE)
        schedule[-1]["sequence"] = schedule[-2]["sequence"]
        with self.assertRaisesRegex(ValueError, "unique positive integers"):
            _scheduled_open_counts(schedule, block_order)

        schedule, _ = _schedule(FRESH_MODE)
        with self.assertRaisesRegex(ValueError, "exactly once"):
            _scheduled_open_counts(schedule, [FRESH_MODE, FRESH_MODE])

    def test_requires_preregistration_to_pin_successor_runner(self) -> None:
        exact_hash = _canonical_source_sha256(Path(runner_v2.__file__))

        runner_v2._validate_runner_pin({
            "implementation_file_sha256": {
                runner_v2.RUNNER_REPO_PATH: exact_hash,
            },
        })
        with self.assertRaisesRegex(ValueError, "does not pin this boot-mode runner"):
            runner_v2._validate_runner_pin({"implementation_file_sha256": {}})


if __name__ == "__main__":
    unittest.main()
