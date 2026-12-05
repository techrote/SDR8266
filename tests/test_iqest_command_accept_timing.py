from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools import qualify_iqest_command_accept_timing as timing_tool


def _preflight(ports: dict[str, str], *, board_c_version: str = "0.2.2-rawreg") -> dict:
    devices = {
        "Board A": {
            "port_locator": ports["Board A"], "radio_off_verified": True,
            "firmware_status": {"firmware": "sdr8266-rawburst", "version": "0.1.3",
                                "cpu_mhz": 80, "chip": "ESP8266EX",
                                "flash_bytes": 4 * 1024 * 1024, "radio": "off"},
        },
        "Board B": {
            "port_locator": ports["Board B"], "radio_off_verified": True,
            "gate_response": "TG 0 0 0 0",
            "firmware_status": {"firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18",
                                "cpu_mhz": 80, "chip": "ESP8266EX",
                                "flash_bytes": 4 * 1024 * 1024, "radio": "off",
                                "tx_window_ms": 0},
        },
        "Board C": {
            "port_locator": ports["Board C"], "radio_off_verified": True,
            "firmware_status": {"firmware": "sdr8266-rx-iqest", "version": board_c_version,
                                "cpu_mhz": 160, "chip": "ESP8266EX",
                                "flash_bytes": 4 * 1024 * 1024, "radio": "off"},
        },
    }
    return {"schema": "sdr8266-iqest-source-association-preflight-v1",
            "result": "PASS", "ports_by_board": ports,
            "devices_by_board": devices, "s3_endpoints_opened": False}


def _capture_receipt() -> dict:
    host_timing = {
        "clock_domain": "host time.perf_counter_ns; serial API and host-read observations",
        "timestamps_are_wire_times": False,
        "frame_transfer_timeout_s": 5.0,
        "capture_request_write_api_start_perf_counter_ns": 1_000_000_000,
        "rx_accept_line_complete_perf_counter_ns": 1_001_000_000,
        "capture_request_write_start_to_accept_line_complete_ns": 1_000_000,
        "acceptance_deadline_passed": True,
        "rx_begin_line_complete_perf_counter_ns": 1_002_000_000,
        "accept_line_complete_to_begin_line_complete_ns": 1_000_000,
    }
    return {
        "result": "PASS", "acquisition_integrity": "PASS",
        "terminal_acknowledgment_received": True,
        "radio_off_before_serial_transfer": True,
        "receiver_prepared_before_capture": True,
        "firmware_identity_expected": {"version": "0.2.2-rawreg", "cpu_mhz": 160,
                                       "flash_bytes": 4 * 1024 * 1024,
                                       "chip": "ESP8266EX"},
        "frame_stats": {"valid": 27, "expected": 27, "iq_valid": 1, "iq_expected": 1,
                        "e4_valid": 1, "e4_expected": 1, "raw_register_valid": 25,
                        "raw_register_expected": 25,
                        "raw_register_bytes_received": 12288,
                        "raw_register_bytes_expected": 12288,
                        "crc_errors": 0, "sequence_gaps": 0,
                        "dropped_samples_estimate": 0},
        "received_samples": 64, "sample_decimation": 16,
        "raw_acquisition_sample_count": 1024,
        "raw_register_replay": {"result": "PASS"},
        "measurements": {
            "host_capture_timing": host_timing,
            "capture_acceptance_state": "accepted", "rx_begin_received": True,
            "rx_accept_ccount": 0xFFFFFF00,
            "cycle_interval_count": 63, "cycle_intervals_invalid": 0,
            "command_accept_to_first_iq_cycles": 256,
            "command_accept_to_first_iq_s_from_cycles": 0.0000016,
            "capture_duration_s_from_cycles": 0.000039375,
            "frame_transfer_elapsed_s": 0.1,
        },
    }


def _replay_receipt() -> dict:
    return {"result": "PASS", "capture_time_offline_agreement": True,
            "frames_valid": 27, "raw_register_count": 1024,
            "cycle_timing": {"command_accept_cycle_counter_u32": 0xFFFFFF00}}


class CommandAcceptTimingRunnerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.evidence_root = self.root / "evidence/physical/iqest-command-accept-timing-001"
        self.evidence_root.mkdir(parents=True)
        self.plan_path = self.root / "research/iqest-command-accept-timing-001/PLAN.json"
        self.plan_path.parent.mkdir(parents=True)
        self.plan_path.write_bytes(timing_tool.PLAN_PATH.read_bytes())
        self.plan_sha = hashlib.sha256(self.plan_path.read_bytes()).hexdigest().upper()
        self.build = self.root / "build.json"
        self.build.write_text("{}\n", encoding="utf-8")
        self.flash = self.root / "flash.json"
        self.flash.write_text(json.dumps({
            "image_sha256": "A" * 64, "image_bytes": 4096,
        }), encoding="utf-8")
        self.ports = {"Board A": "COM21", "Board B": "COM12", "Board C": "COM24"}
        self.output = self.evidence_root / "session-test"

    def _run(self, *, capture_runner=None, preflight_runner=None, disarm_runner=None) -> dict:
        preflight = preflight_runner or self._fake_preflight
        capture = capture_runner or self._fake_capture
        return timing_tool.run_session(
            "COM21", "COM12", "COM24", self.build, self.flash, self.output,
            preflight_runner=preflight,
            capture_runner=capture,
            replay_runner=self._fake_replay,
            disarm_runner=disarm_runner or (
                lambda _port: {"result": "PASS", "sdk_opmode_readback": "off"}
            ),
            flash_validator=lambda *_args: (
                "A" * 64,
                {"image_sha256": "A" * 64, "image_bytes": 4096},
                "0.2.2-rawreg",
            ),
        )

    def _patched_root(self):
        return (
            patch.object(timing_tool, "ROOT", self.root),
            patch.object(timing_tool, "PLAN_PATH", self.plan_path),
            patch.object(timing_tool, "PLAN_SHA256", self.plan_sha),
            patch.object(timing_tool, "EVIDENCE_ROOT", self.evidence_root),
            patch.object(timing_tool.subprocess, "check_output", return_value="a" * 40 + "\n"),
        )

    def _fake_preflight(self, port_a: str, port_b: str, port_c: str, output: Path) -> dict:
        value = _preflight({"Board A": port_a, "Board B": port_b, "Board C": port_c})
        output.write_text(json.dumps(value), encoding="utf-8")
        return value

    def _fake_capture(self, port: str, prefix: Path, build: Path, flash: Path,
                      *, timeout_s: float) -> dict:
        self.assertEqual(port, "COM24")
        self.assertEqual(timeout_s, 5.0)
        value = _capture_receipt()
        Path(f"{prefix}.capture.json").write_text(json.dumps(value), encoding="utf-8")
        Path(f"{prefix}.s26wire").write_bytes(b"synthetic-wire-hash-bound-by-test")
        return value

    def _fake_replay(self, capture_path: Path, output_path: Path) -> dict:
        value = _replay_receipt()
        output_path.write_text(json.dumps(value), encoding="utf-8")
        return value

    def test_runs_fixed_twelve_rows_and_leaves_restoration_for_finalizer(self) -> None:
        with self._patched_root()[0], self._patched_root()[1], self._patched_root()[2], \
                self._patched_root()[3], self._patched_root()[4]:
            receipt = self._run()
        self.assertEqual(receipt["capture_gate_result"], "PASS")
        self.assertEqual(receipt["result"], "IN_PROGRESS")
        self.assertEqual(receipt["restoration_result"], "REQUIRED")
        self.assertFalse(receipt["controlled_tx_commanded"])
        self.assertEqual(len(receipt["captures"]), 12)
        self.assertTrue(all(row["result"] == "PASS" for row in receipt["captures"]))
        self.assertTrue((self.output / "session.json").is_file())

    def test_capture_gate_uses_all_25_raw_register_frames(self) -> None:
        capture = _capture_receipt()
        replay = _replay_receipt()
        self.assertEqual(timing_tool._capture_gate_problems(capture, replay), [])

        for field, invalid_count in (
            ("valid", 4), ("expected", 4),
            ("raw_register_valid", 2), ("raw_register_expected", 2),
        ):
            with self.subTest(field=field):
                capture["frame_stats"][field] = invalid_count
                self.assertIn(
                    "frame, payload, CRC, sequence, or drop counts differ from the fixed profile",
                    timing_tool._capture_gate_problems(capture, replay),
                )
                capture["frame_stats"][field] = (
                    27 if field in {"valid", "expected"} else 25
                )

    def test_first_late_ack_is_preserved_and_stops_without_retry(self) -> None:
        calls = 0

        def fail_second(port: str, prefix: Path, build: Path, flash: Path,
                        *, timeout_s: float) -> dict:
            nonlocal calls
            calls += 1
            if calls == 1:
                return self._fake_capture(port, prefix, build, flash, timeout_s=timeout_s)
            attempt = Path(f"{prefix}.attempt.json")
            attempt.write_text(json.dumps({
                "host_capture_timing": {"acceptance_deadline_passed": False},
                "error": "RX_ACCEPT_RAWREG line exceeded the frozen 200 ms host receipt gate",
            }), encoding="utf-8")
            raise TimeoutError("bounded ACK gate")

        with self._patched_root()[0], self._patched_root()[1], self._patched_root()[2], \
                self._patched_root()[3], self._patched_root()[4]:
            receipt = self._run(capture_runner=fail_second)
        self.assertEqual(calls, 2)
        self.assertEqual(receipt["capture_gate_result"], "FAIL")
        self.assertEqual([row["capture_id"] for row in receipt["captures"]],
                         ["capture-01", "capture-02"])
        self.assertEqual(receipt["captures"][1]["attempt_artifact"]["file"],
                         "capture-02.attempt.json")

    def test_candidate_preflight_mismatch_blocks_before_capture(self) -> None:
        calls = 0

        def wrong_preflight(port_a: str, port_b: str, port_c: str, output: Path) -> dict:
            value = _preflight({"Board A": port_a, "Board B": port_b, "Board C": port_c},
                               board_c_version="0.2.1-rawreg")
            output.write_text(json.dumps(value), encoding="utf-8")
            return value

        def capture(*_args, **_kwargs):
            nonlocal calls
            calls += 1
            raise AssertionError("capture must not start")

        with self._patched_root()[0], self._patched_root()[1], self._patched_root()[2], \
                self._patched_root()[3], self._patched_root()[4]:
            receipt = self._run(capture_runner=capture, preflight_runner=wrong_preflight)
        self.assertEqual(calls, 0)
        self.assertEqual(receipt["capture_gate_result"], "BLOCKED")
        self.assertEqual(receipt["finalization"]["candidate_preflight"], "BLOCKED")

    def test_final_off_failure_overrides_capture_pass(self) -> None:
        calls = 0

        def disarm(_port: str) -> dict:
            nonlocal calls
            calls += 1
            return {"result": "FAIL", "sdk_opmode_readback": "unknown"}

        with self._patched_root()[0], self._patched_root()[1], self._patched_root()[2], \
                self._patched_root()[3], self._patched_root()[4]:
            receipt = self._run(disarm_runner=disarm)
        self.assertEqual(calls, 1)
        self.assertEqual(receipt["capture_gate_result"], "BLOCKED")
        self.assertEqual(len(receipt["captures"]), 12)


if __name__ == "__main__":
    unittest.main()
