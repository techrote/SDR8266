from __future__ import annotations

import json
import sys
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PHYSICAL_ROOT = ROOT / "evidence" / "physical"
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "python"))

import run_raw32_q_transfer as runner  # noqa: E402
import preregister_raw32_q_transfer as prereg  # noqa: E402
from sdr8266 import raw32_q_transfer as method  # noqa: E402
from test_preregister_raw32_q_transfer import (  # noqa: E402
    _temporary_evidence_dir,
    _write_preflight,
)


IDENTITIES = {alias: f"{index:064X}" for index, alias in enumerate("ABC", start=1)}
PORTS = {"A": "COM21", "B": "COM24", "C": "COM12"}


def _plan() -> dict:
    return {"boards": {
        alias: {"usb_identity_sha256": IDENTITIES[alias], "port_at_preflight": PORTS[alias]}
        for alias in "ABC"
    }, "schedule_seed": 20261202,
        "schedule": method.make_schedule(20261202)}


def _target_status(alias: str) -> dict:
    firmware, version, cpu = runner.TARGET_PROFILE[alias]
    status_key = "final" if alias in "AC" else "final_info"
    return {"result": "PASS", "radio_off_verified": True,
            status_key: {"firmware": firmware, "version": version,
                         "chip": "ESP8266EX", "cpu_mhz": cpu, "radio": "off"}}


class Raw32QTransferRunnerTests(unittest.TestCase):
    def test_runner_verifies_read_only_plan_and_complete_provenance(self) -> None:
        now = runner.datetime.now(runner.timezone.utc)
        with _temporary_evidence_dir() as evidence:
            preflight_dir = evidence / "preflight"
            preflight_dir.mkdir()
            collection = _write_preflight(preflight_dir, now)
            plan_path = evidence / "run" / "preregistration.json"
            prereg.freeze(plan_path, collection, 20261202, now_utc=now)
            plan, digest = runner.verify_plan(plan_path)

            self.assertEqual(plan["result"], "NOT-RUN")
            self.assertEqual(digest, runner._sha256(plan_path))
            self.assertEqual(plan["independent_gates"]["clock_alignment"], "NOT-REQUIRED")

    def _capture_with_condition(self, condition: str) -> dict:
        plan = _plan()
        spec = {"sequence": 1, "block": 1, "position_in_block": 1,
                "receiver_alias": "A", "condition": condition}
        with tempfile.TemporaryDirectory() as temporary:
            payload_path = Path(temporary) / "bank.raw32"
            connections = {}

            @contextmanager
            def fake_connect(port, _baud, **_kwargs):
                serial = connections.setdefault(port, object())
                yield serial

            def capture_fake(_receiver_ser, _output, **callbacks):
                callbacks["before_go"]({"nonce": "A1B2C3D4"}, runner.time.perf_counter_ns())
                if condition == "bounded-active":
                    callbacks["after_start"](
                        {"first_us": 1000, "period_us": 3000},
                        runner.time.perf_counter_ns())
                return {"result": "PASS", "radio_off_verified": True}

            def arm_fake(_source_ser, control):
                control["arm_verified"] = True
                control["arm_gate_off_readback"] = True

            def start_fake(_source_ser, control):
                control["start_command_write_start_monotonic_ns"] = runner.time.perf_counter_ns()
                control["start_command_write_complete_monotonic_ns"] = runner.time.perf_counter_ns()
                control["gate_on_readback_ack_received_monotonic_ns"] = runner.time.perf_counter_ns()
                control["gate_on_readback_acknowledged"] = True

            def stop_fake(_source_ser, observed_condition, control, *, force_stop):
                del force_stop
                control["radio_off_verified"] = True
                control["final_info"] = {"radio": "off"}
                control["shutdown_checks_passed"] = True
                control["source_event_passed"] = True
                control["stop_fields"] = {
                    "previous_active": "1" if observed_condition == "bounded-active" else "0",
                    "radio": "off", "gate_off_readback": "1",
                    "pbus_teardown_ok": "1", "manual_mode_off_readback": "1",
                    "wifi_off_readback": "1",
                    "reason": "pattern-complete" if observed_condition == "bounded-active" else "estop",
                    "tx_mode": "toneburst" if observed_condition == "bounded-active" else "none",
                }
                if observed_condition == "bounded-active":
                    control["timing_trace_passed"] = True
                    control["timing_trace"] = {"trace_integrity": "PASS"}

            source_info = {"firmware": "sdr8266-tx-fixed-2412", "version": "0.1.24",
                           "chip": "ESP8266EX", "radio": "off"}
            with patch.object(runner, "validate_candidate_fingerprint"), \
                    patch.object(runner.rawburst_capture, "_connect", side_effect=fake_connect), \
                    patch.object(runner.tx, "_read_info", return_value=source_info), \
                    patch.object(runner.tx, "_validate_source_identity"), \
                    patch.object(runner.tx, "_validate_source_profile"), \
                    patch.object(runner.tx, "_safe_off", return_value=True), \
                    patch.object(runner.tx, "_public_info", side_effect=lambda info: info), \
                    patch.object(runner.tx, "_arm", side_effect=arm_fake) as arm, \
                    patch.object(runner.tx, "_start", side_effect=start_fake) as start, \
                    patch.object(runner.tx, "_stop_source", side_effect=stop_fake), \
                    patch.object(runner.rawburst_bank, "capture_raw32_bank_on_serial",
                                 side_effect=capture_fake), \
                    patch.object(runner.raw32_bank_q, "analyze_bank", return_value={
                        "result": "PASS", "metric": {"full_bank_q": 0.2}}):
                outcome = runner._capture_one(
                    PORTS, plan, spec, payload_path,
                    operator_enabled_tx=True)

        return {"outcome": outcome, "arm_calls": arm.call_count,
                "start_calls": start.call_count}

    def test_source_off_sends_no_arm_or_start(self) -> None:
        value = self._capture_with_condition("source-off")
        self.assertEqual(value["arm_calls"], 0)
        self.assertEqual(value["start_calls"], 0)
        self.assertEqual(value["outcome"]["source_control"]["source_off_no_tx_command_gate"], "PASS")
        self.assertTrue(value["outcome"]["source_control_passed"])

    def test_arm_only_requires_arm_ack_and_never_starts(self) -> None:
        value = self._capture_with_condition("arm-only")
        control = value["outcome"]["source_control"]
        self.assertEqual(value["arm_calls"], 1)
        self.assertEqual(value["start_calls"], 0)
        self.assertTrue(control["arm_verified"])
        self.assertEqual(control["arm_only_no_start_gate"], "PASS")
        self.assertTrue(value["outcome"]["source_control_passed"])

    def test_active_start_is_delayed_and_acknowledged_inside_fixed_window(self) -> None:
        value = self._capture_with_condition("bounded-active")
        control = value["outcome"]["source_control"]
        self.assertEqual(value["arm_calls"], 1)
        self.assertEqual(value["start_calls"], 1)
        self.assertGreaterEqual(control["bankstart_to_start_command_write_ms"], 2.0)
        self.assertLessEqual(control["host_bankstart_to_gate_ack_ms"], 15.0)
        self.assertEqual(control["host_bankstart_to_gate_ack_gate"], "PASS")
        self.assertFalse(control["cross_device_sync_sent"])
        self.assertTrue(value["outcome"]["source_control_passed"])

    def test_bad_arm_ack_estops_source_and_never_sends_start(self) -> None:
        class BadAckSource:
            def __init__(self) -> None:
                self.timeout = 0.25
                self.arm_response = bytearray(
                    b"TX_ARMED channel=1 center_mhz=24 tone_k=0 ask=63 "
                    b"apwr_code=32 arm_ms=5000 radio=armed "
                    b"tx_clock_disable_issued=1 tx_clock_readback_available=false "
                    b"arm_tone_register_readback=0x00030400 "
                    b"arm_tone_gate_off_readback=1 phy_xtal_selector_sampled=1 "
                    b"requested_offset_helper_called=false\r\n")
                self.commands: list[bytes] = []
                self.lines: list[bytes] = []

            def write(self, payload: bytes) -> int:
                self.commands.append(payload)
                if payload == runner.tx.TX_ESTOP:
                    self.lines.append(
                        b"TX_STOPPED reason=emergency-stop radio=off "
                        b"shutdown_checks_passed=1 gate_off_readback=1 "
                        b"pbus_teardown_ok=1 manual_mode_off_readback=1 "
                        b"wifi_off_readback=1 tx_clock_disable_issued=1 "
                        b"tx_clock_readback=false previous_active=0 "
                        b"previous_gate_active=0 tx_mode=none\r\n")
                return len(payload)

            def flush(self) -> None:
                pass

            def read(self, size: int) -> bytes:
                if size != 1:
                    raise AssertionError("ARM response reader must remain one-byte bounded")
                if not self.arm_response:
                    return b""
                result = bytes(self.arm_response[:1])
                del self.arm_response[:1]
                return result

            def readline(self) -> bytes:
                return self.lines.pop(0) if self.lines else b""

        plan = _plan()
        spec = {"sequence": 1, "block": 1, "position_in_block": 1,
                "receiver_alias": "A", "condition": "bounded-active"}
        source = BadAckSource()
        source_info = {
            "type": "info", "firmware": "sdr8266-tx-fixed-2412",
            "version": "0.1.24", "chip": "ESP8266EX", "protocol": 1,
            "radio": "off", "channel": 0, "center_mhz": 0,
            "tx_pll_offset_units": 0, "shutdown_checks_passed": True,
            "tone_gate_off_readback": True, "pbus_teardown_ok": True,
            "manual_mode_off_readback": True, "wifi_off_readback": True,
            "tx_clock_disable_issued": True, "tx_clock_readback": False,
        }

        @contextmanager
        def fake_connect(port, _baud, **_kwargs):
            yield source if port == PORTS["B"] else object()

        def capture_fake(_receiver_ser, _output, **callbacks):
            try:
                callbacks["before_go"]({"nonce": "A1B2C3D4"},
                                        runner.time.perf_counter_ns())
            except Exception as exc:
                callbacks["on_failure"](exc)
                raise
            self.fail("a rejected ARM acknowledgment must stop before BANK GO")

        with tempfile.TemporaryDirectory() as temporary, \
                patch.object(runner, "validate_candidate_fingerprint"), \
                patch.object(runner.rawburst_capture, "_connect", side_effect=fake_connect), \
                patch.object(runner.tx, "_read_info", return_value=source_info), \
                patch.object(runner.tx, "_validate_source_identity"), \
                patch.object(runner.tx, "_validate_source_profile"), \
                patch.object(runner.tx, "_safe_off", return_value=True), \
                patch.object(runner.tx, "_public_info", side_effect=lambda info: info), \
                patch.object(runner.rawburst_bank, "capture_raw32_bank_on_serial",
                             side_effect=capture_fake):
            outcome = runner._capture_one(
                PORTS, plan, spec, Path(temporary) / "bank.raw32",
                operator_enabled_tx=True)

        control = outcome["source_control"]
        self.assertFalse(outcome["capture_passed"])
        self.assertFalse(outcome["source_control_passed"])
        self.assertEqual(outcome["failure"]["type"], "RuntimeError")
        self.assertEqual(source.commands, [runner.tx.TX_ARM, runner.tx.TX_ESTOP])
        self.assertFalse(control["start_command_sent"])
        self.assertFalse(control.get("arm_verified", False))
        self.assertEqual(control["arm_response_capture"]["result"], "FAIL")
        self.assertTrue(control["radio_off_verified"])
        self.assertEqual(control["stop_fields"]["reason"], "emergency-stop")

    def test_runner_stops_after_first_bank_failure_and_restores(self) -> None:
        with tempfile.TemporaryDirectory(dir=PHYSICAL_ROOT) as temporary:
            output_dir = Path(temporary)
            plan_path = output_dir / "preregistration.json"
            plan_path.write_text("{}", encoding="utf-8")
            plan = _plan()
            ports = dict(PORTS)

            def install(_ports, _plan_value, receipt):
                receipt["flash_attempted_any"] = True
                return True

            def fail_bank(*_args, **_kwargs):
                return {"capture_passed": False, "source_control_passed": False,
                        "source_control": {"schema": "sdr8266-raw32-q-transfer-source-control/2",
                                           "condition": plan["schedule"][0]["condition"],
                                           "result": "FAIL", "radio_off_verified": True},
                        "bank_q": None, "failure": {"type": "RuntimeError", "message": "first cell"}}

            restore = {"result": "PASS", "all_restored": True,
                       "all_board_radio_off": True, "restored": {}, "final_safe_off": {}}
            with patch.object(runner, "verify_plan", return_value=(plan, "A" * 64)), \
                    patch.object(runner, "_ports", return_value=ports), \
                    patch.object(runner.restore_helpers, "_live_restore_profiles", return_value={}), \
                    patch.object(runner, "_install_targets", side_effect=install), \
                    patch.object(runner.tx, "verify_bank32_off_port",
                                 side_effect=lambda port, _identity: _target_status(
                                     "A" if port == PORTS["A"] else "C")), \
                    patch.object(runner.tx, "verify_tx_off_port",
                                 return_value=_target_status("B")), \
                    patch.object(runner, "_capture_one", side_effect=fail_bank) as capture, \
                    patch.object(runner.restore_helpers, "_restore_all", return_value=restore) as restore_call, \
                    patch.object(runner, "_postflight", return_value={"result": "PASS"}):
                result = runner.run(plan_path, output_dir,
                                    operator_confirmation=runner.OPERATOR_CONFIRMATION)

        self.assertEqual(capture.call_count, 1)
        self.assertEqual(restore_call.call_count, 1)
        self.assertEqual(result["result"], "STOPPED_FIRST_FAILURE")
        self.assertEqual(result["restoration_result"], "PASS")
        self.assertEqual(len(result["banks"]), 1)
        self.assertEqual(result["banks"][0]["result"], "FAIL")

    def test_successful_run_records_24_independent_measurements_within_gate_cap(self) -> None:
        with tempfile.TemporaryDirectory(dir=PHYSICAL_ROOT) as temporary:
            output_dir = Path(temporary)
            plan_path = output_dir / "preregistration.json"
            plan_path.write_text("{}", encoding="utf-8")
            plan = _plan()
            ports = dict(PORTS)

            def install(_ports, _plan_value, receipt):
                receipt["flash_attempted_any"] = True
                return True

            def capture_one(_ports, _plan_value, spec, payload_path, *, operator_enabled_tx):
                del operator_enabled_tx
                payload_path.write_bytes(b"complete-bank")
                payload_path.with_suffix(".metadata.bin").write_bytes(b"metadata")
                payload_path.with_suffix(".bank.json").write_text("{}", encoding="utf-8")
                active = spec["condition"] == "bounded-active"
                control = {
                    "schema": "sdr8266-raw32-q-transfer-source-control/2",
                    "condition": spec["condition"], "receiver_alias": spec["receiver_alias"],
                    "source_alias": "B", "result": "PASS", "radio_off_verified": True,
                    "source_event_passed": True, "start_command_sent": active,
                }
                return {"capture_passed": True, "source_control_passed": True,
                        "source_control": control, "bank_q": {
                            "result": "PASS", "metric": {
                                "full_bank_q": 0.3 if active else 0.01}}, "failure": None}

            restore = {"result": "PASS", "all_restored": True,
                       "all_board_radio_off": True, "restored": {}, "final_safe_off": {}}
            with patch.object(runner, "verify_plan", return_value=(plan, "B" * 64)), \
                    patch.object(runner, "_ports", return_value=ports), \
                    patch.object(runner.restore_helpers, "_live_restore_profiles", return_value={}), \
                    patch.object(runner, "_install_targets", side_effect=install), \
                    patch.object(runner.tx, "verify_bank32_off_port",
                                 side_effect=lambda port, _identity: _target_status(
                                     "A" if port == PORTS["A"] else "C")), \
                    patch.object(runner.tx, "verify_tx_off_port",
                                 return_value=_target_status("B")), \
                    patch.object(runner, "_capture_one", side_effect=capture_one) as capture, \
                    patch.object(runner.restore_helpers, "_restore_all", return_value=restore), \
                    patch.object(runner, "_postflight", return_value={"result": "PASS"}):
                result = runner.run(plan_path, output_dir,
                                    operator_confirmation=runner.OPERATOR_CONFIRMATION)

        self.assertEqual(capture.call_count, 24)
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(len(result["acquisition_results"]), 24)
        self.assertEqual(len(result["bank_results"]), 24)
        self.assertEqual(result["active_start_command_count"], 8)
        self.assertEqual(result["commanded_gate_on_upper_bound_ms"], 320)
        self.assertEqual(result["gate_on_budget_gate"], "PASS")

    def test_active_plan_requires_operator_confirmation_before_touching_output(self) -> None:
        plan = _plan()
        with tempfile.TemporaryDirectory(dir=PHYSICAL_ROOT) as temporary:
            root = Path(temporary)
            plan_path = root / "preregistration.json"
            plan_path.write_text("{}", encoding="utf-8")
            with patch.object(runner, "verify_plan", return_value=(plan, "A" * 64)):
                with self.assertRaises(PermissionError):
                    runner.run(plan_path, root,
                               operator_confirmation=None)


if __name__ == "__main__":
    unittest.main()
