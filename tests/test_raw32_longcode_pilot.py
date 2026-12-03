from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import raw32_longcode_bank as method
import preregister_raw32_longcode_pilot as prereg
from preregister_raw32_longcode_pilot import (
    CONDITIONS,
    IMPLEMENTATION_FILES,
    PLAN_SCHEMA,
    _artifacts,
    _relative,
    expected_schedule,
    _source_sha256,
)
import analyze_raw32_longcode_pilot_campaign as campaign
import run_raw32_longcode_pilot as runner


def _source_info() -> dict:
    return {
        "type": "info",
        "firmware": "sdr8266-tx-fixed-2412",
        "version": "0.1.21",
        "protocol": 1,
        "chip": "ESP8266EX",
        "flash_bytes": 4_194_304,
        "cpu_mhz": 80,
        "capabilities": "fixed-long-code-pilot",
        "radio": "off",
        "channel": 0,
        "center_mhz": 0,
        "ask": 63,
        "apwr_code": 32,
        "tx_pll_offset_units": 0,
        "shutdown_checks_passed": True,
        "tone_gate_off_readback": True,
        "pbus_teardown_ok": True,
        "manual_mode_off_readback": True,
        "wifi_off_readback": True,
        "tx_clock_disable_issued": True,
        "tx_clock_readback": False,
        "tx_clock_readback_available": False,
    }


def _status() -> dict:
    return {
        "result": "PASS",
        "claim_class": "PHYSICAL",
        "device_alias": "Board B",
        "action": "status",
        "firmware": _source_info(),
        "response": None,
        "radio_off_verified": True,
        "shutdown_checks_passed": True,
        "tx_clock_readback_available": False,
        "scope": "Status/ESTOP only.",
    }


def _valid_source_off() -> dict:
    info = _status()
    return {
        "schema": method.SOURCE_STATE_SCHEMA,
        "result": "PASS",
        "condition": "source-off",
        "board_alias": "B",
        "port": "COM99",
        "usb_identity_sha256": "A" * 64,
        "firmware_profile": dict(method._LONG_CODE_TX_PROFILE_021),
        "installed_image_readback_sha256": method.TX_FIRMWARE_IMAGE_021_SHA256,
        "status_before": info,
        "status_after": json.loads(json.dumps(info)),
        "arm_command_attempted": False,
        "arm_command": None,
        "arm_ack": None,
        "start_command_attempted": False,
        "start_command": None,
        "start_ack": None,
        "stop_command_attempted": False,
        "stop_command": None,
        "done_ack": None,
        "natural_completion": False,
        "tone_gate_off_readback": True,
        "tx_clock_readback": False,
        "tx_clock_disable_issued": True,
        "wifi_off_readback": True,
        "shutdown_checks_passed": True,
        "radio_off_verified": True,
        "host_timing": {},
    }


def _bank_host(go_to_bankstart_ns: int = 15_000_000) -> dict:
    start = 5_000_000_000
    return {
        "go_write_start_monotonic_ns": start,
        "go_write_complete_monotonic_ns": start + 1_000_000,
        "bankstart_line_received_monotonic_ns": start + go_to_bankstart_ns,
    }


def _timed_active_state(*, ack_to_go_ns: int = 50_000_000,
                        start_write_to_ack_ns: int = 40_000_000,
                        go_to_bankstart_ns: int = 15_000_000) -> tuple[dict, dict]:
    start_write = 1_000_000_000
    start_ack = start_write + start_write_to_ack_ns
    go_start = start_ack + ack_to_go_ns
    source_state = {
        "condition": "bounded-active",
        "host_timing": {
            "arm_ack_received_monotonic_ns": start_write - 100,
            "start_command_write_start_monotonic_ns": start_write,
            "start_ack_received_monotonic_ns": start_ack,
        },
    }
    bank = {"host_timing": {
        "go_write_start_monotonic_ns": go_start,
        "go_write_complete_monotonic_ns": go_start + 1,
        "bankstart_line_received_monotonic_ns": go_start + go_to_bankstart_ns,
    }}
    return source_state, bank


class _SourceSerial:
    def __init__(self, arm_ack: bytes):
        self.arm_ack = arm_ack
        self.pending = b""
        self.closed = False
        self.writes: list[bytes] = []
        self.dtr = False
        self.rts = False

    def reset_input_buffer(self):
        self.pending = b""

    def write(self, data: bytes) -> int:
        self.writes.append(data)
        if data == runner.ARM_COMMAND:
            self.pending = self.arm_ack
        return len(data)

    def flush(self):
        return None

    def readline(self) -> bytes:
        value, self.pending = self.pending, b""
        return value

    def close(self):
        self.closed = True

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()


class _Context:
    def __init__(self, value):
        self.value = value

    def __enter__(self):
        return self.value

    def __exit__(self, *_exc):
        return False


class Raw32LongCodePilotTests(unittest.TestCase):
    def test_source_serial_uses_shared_no_reset_opener_and_pinned_uart_profile(self):
        source_ser = object()
        with mock.patch.object(runner, "_connect_serial", return_value=source_ser) as connect:
            observed = runner._connect_source_serial("COM24")

        self.assertIs(observed, source_ser)
        connect.assert_called_once_with(
            "COM24", runner.SOURCE_BAUD, timeout=0.05, write_timeout=1.0)

    def test_schedule_is_seeded_and_four_per_receiver_condition_cell(self):
        first = expected_schedule(0x8266C0DE)
        self.assertEqual(first, expected_schedule(0x8266C0DE))
        self.assertEqual(len(first), 24)
        self.assertEqual([row["sequence"] for row in first], list(range(1, 25)))
        for receiver in ("A", "C"):
            for condition in CONDITIONS:
                self.assertEqual(sum(row["receiver_alias"] == receiver and
                                     row["condition"] == condition for row in first), 4)
        for block in range(1, 5):
            rows = [row for row in first if row["block"] == block]
            self.assertEqual(len(rows), 6)
            self.assertEqual(len({(row["receiver_alias"], row["condition"])
                                  for row in rows}), 6)

    def test_freezer_refuses_stale_preflight_without_writing_plan(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "evidence" / "physical") as temp:
            directory = Path(temp)
            output_dir = directory / "run"
            output_dir.mkdir()
            output = output_dir / "preregistration.json"
            preflight_dir = directory / "preflight"
            preflight_dir.mkdir()
            preflight = preflight_dir / "stale-collection.json"
            preflight.write_text("{}", encoding="utf-8")
            with mock.patch.object(prereg, "_validate_preflight",
                                   side_effect=ValueError("stale status-only A/B/C preflight")):
                with self.assertRaisesRegex(ValueError, "stale status-only"):
                    prereg.freeze(output, preflight, seed=1)
            self.assertFalse(output.exists())

    def test_active_start_to_go_and_ack_to_go_boundary_contract(self):
        state, bank = _timed_active_state()
        runner._check_source_event_timing(state, bank)
        self.assertEqual(state["host_timing"]["ack_to_go_ms"], 50.0)
        self.assertEqual(state["host_timing"]["start_write_to_go_ms"], 90.0)
        self.assertEqual(state["host_timing"]["go_write_to_bankstart_ms"], 15.0)

        state, bank = _timed_active_state(ack_to_go_ns=10_000_000,
                                          start_write_to_ack_ns=28_385_000,
                                          go_to_bankstart_ns=15_000_000)
        runner._check_source_event_timing(state, bank)
        state, bank = _timed_active_state(ack_to_go_ns=9_999_999)
        with self.assertRaisesRegex(RuntimeError, "ACK-to-BANK GO"):
            runner._check_source_event_timing(state, bank)
        state, bank = _timed_active_state(ack_to_go_ns=50_000_000,
                                          start_write_to_ack_ns=40_000_001)
        with self.assertRaisesRegex(RuntimeError, "exceeds 90 ms"):
            runner._check_source_event_timing(state, bank)

    def test_control_bankstart_bound_is_checked_without_source_event(self):
        state = {"condition": "source-off", "host_timing": {}}
        runner._check_source_event_timing(state, {"host_timing": _bank_host(15_000_000)})
        with self.assertRaisesRegex(RuntimeError, "exceeds 15 ms"):
            runner._check_source_event_timing(
                state, {"host_timing": _bank_host(15_000_001)})

    def test_false_arm_ack_stops_before_any_bank_go_or_start(self):
        spec = {"sequence": 1, "block": 1, "capture_id": "LC01",
                "receiver_alias": "A", "condition": "arm-only"}
        plan = {
            "usb_identity_sha256_by_alias": {"A": "A" * 64, "B": "B" * 64,
                                              "C": "C" * 64},
            "artifacts": {"source_target": {"image_sha256": method.TX_FIRMWARE_IMAGE_021_SHA256}},
        }
        false_ack = b"TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32\n"
        source_ser = _SourceSerial(false_ack)
        safe_stop = (
            "TX_STOPPED reason=emergency-stop radio=off shutdown_checks_passed=1 "
            "gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 "
            "wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false "
            "previous_active=0 previous_gate_active=0 tx_mode=none frame_profile_id=0 "
            "frame_bits_started=0 frame_symbol_updates=0 frame_max_symbol_lateness_us=0 "
            "pilot_pattern_bits=none long_code_pilot_bits=none long_code_pilot_symbols=0 "
            "previous_pll_offset_units=0 pll_offset_center_restore_issued=1"
        )

        def fake_capture(_rx, _path, **callbacks):
            try:
                callbacks["before_go"]({}, 1_000_000_000)
            except RuntimeError:
                callbacks["on_failure"](RuntimeError("false ARM ACK"))
                raise
            self.fail("false ARM ACK unexpectedly reached BANK GO")

        with tempfile.TemporaryDirectory(dir=ROOT / "evidence" / "physical") as temp:
            with (
                mock.patch.object(runner, "_source_status", side_effect=[_status(), _status()]),
                mock.patch.object(runner, "_read_info21", return_value=_source_info()),
                mock.patch.object(runner, "_connect_source_serial", return_value=source_ser) as connect_source,
                mock.patch.object(runner.rawburst_capture, "_connect", return_value=_Context(object())),
                mock.patch.object(runner, "capture_raw32_bank_on_serial", side_effect=fake_capture),
                mock.patch.object(runner, "_source_estop", return_value=safe_stop) as estop,
                mock.patch.object(runner, "validate_candidate_fingerprint"),
            ):
                outcome = runner._capture_one(spec, plan, {"A": "COM1", "B": "COM2", "C": "COM3"},
                                              Path(temp) / "bank-01.raw32")
        self.assertEqual(outcome["result"], "FAIL")
        state = outcome["source_state"]
        self.assertTrue(state["arm_command_attempted"])
        self.assertEqual(state["arm_ack"], false_ack.decode().strip())
        self.assertFalse(state["start_command_attempted"])
        self.assertTrue(state["stop_command_attempted"])
        connect_source.assert_called_once_with("COM2")
        self.assertEqual(source_ser.writes.count(runner.ARM_COMMAND), 1)
        self.assertEqual(source_ser.writes.count(runner.START_COMMAND), 0)
        estop.assert_called_once()

    def test_source_state_analyzer_rejects_start_leak_in_source_off_control(self):
        state = _valid_source_off()
        bank = {"host_timing": _bank_host(15_000_000)}
        method.source_state_eligibility(state, "source-off", bank)
        state["start_command_attempted"] = True
        state["start_command"] = "TX START LONG_CODE_PILOT"
        with self.assertRaisesRegex(method.LongCodeBankError, "source-off control"):
            method.source_state_eligibility(state, "source-off", bank)

    def test_campaign_analyzer_marks_schedule_control_mismatch(self):
        seed = 0x8266C0DE
        schedule = expected_schedule(seed)
        with tempfile.TemporaryDirectory(dir=ROOT / "evidence" / "physical") as temp:
            directory = Path(temp)
            hashes = {relative: _source_sha256(ROOT / relative)
                      for relative in IMPLEMENTATION_FILES}
            artifacts = _artifacts()
            identities = {alias: alias * 64 for alias in "ABC"}
            plan_path = directory / "preregistration.json"
            plan = {
                "schema": PLAN_SCHEMA,
                "result": "NOT-RUN",
                "schedule_seed": f"{seed:016X}",
                "schedule": schedule,
                "artifacts": artifacts,
                "usb_identity_sha256_by_alias": identities,
                "implementation_file_sha256_normalized_lf": hashes,
                "analysis": {"threshold": method.CORRELATION_THRESHOLD},
            }
            plan_path.write_text(json.dumps(plan), encoding="utf-8")
            record = {**schedule[0], "source_state_file": "bank-01.source.json",
                      "payload_file": "missing.raw32", "metadata_file": "missing.metadata.bin",
                      "bank_receipt_file": "missing.bank.json"}
            bad_state = {
                "capture_id": schedule[0]["capture_id"],
                "sequence": schedule[0]["sequence"],
                "block": schedule[0]["block"],
                "receiver_alias": schedule[0]["receiver_alias"],
                "condition": "bounded-active" if schedule[0]["condition"] != "bounded-active"
                else "source-off",
                "schedule_condition": schedule[0]["condition"],
            }
            (directory / record["source_state_file"]).write_text(
                json.dumps(bad_state), encoding="utf-8")
            restored = {}
            final_safe_off = {}
            for alias in "ABC":
                target = artifacts[f"restore_{alias}"]
                restored[alias] = {"result": "PASS", "flash": {
                    "image_sha256": target["image_sha256"],
                    "readback_sha256_check": "PASS",
                    "readback": {"readback_sha256": target["image_sha256"],
                                 "readback_bytes": target["image_bytes"]},
                }}
                if alias in "AC":
                    version = "0.1.3" if alias == "A" else "0.1.5"
                    status = {"radio_off_verified": True,
                              "firmware": {"firmware": "sdr8266-rawburst",
                                           "version": version, "radio": "off"}}
                else:
                    status = {"radio_off_verified": True, "shutdown_checks_passed": True,
                              "firmware": {"firmware": "sdr8266-tx-fixed-2412",
                                           "version": "0.1.18", "radio": "off"}}
                final_safe_off[alias] = {"result": "PASS", "status": status}
            (directory / "restoration.json").write_text(json.dumps({
                "schema": runner.RESTORE_SCHEMA,
                "result": "PASS",
                "preregistration_sha256": hashlib.sha256(plan_path.read_bytes()).hexdigest().upper(),
                "usb_identity_sha256_by_alias": identities,
                "all_restored": True,
                "all_board_radio_off": True,
                "restored": restored,
                "final_safe_off": final_safe_off,
            }), encoding="utf-8")
            run_path = directory / "run.json"
            run_path.write_text(json.dumps({
                "schema": runner.RUN_SCHEMA,
                "preregistration_sha256": hashlib.sha256(plan_path.read_bytes()).hexdigest().upper(),
                "schedule": schedule,
                "banks": [record],
                "restoration_receipt": "restoration.json",
                "restoration_result": "PASS",
                "all_restored": True,
                "all_restored_radios_off": True,
            }), encoding="utf-8")
            result = campaign.analyze(plan_path, run_path)
        self.assertEqual(result["per_capture"][0]["result"], "FAIL")
        self.assertIn("event/control identity",
                      result["per_capture"][0]["source_event_error"]["message"])
        self.assertEqual(result["result"], "INCONCLUSIVE")
        self.assertEqual(result["restoration_gate"], "PASS")

    def test_campaign_analyzer_rejects_post_freeze_source_hash_change(self):
        seed = 17
        schedule = expected_schedule(seed)
        with tempfile.TemporaryDirectory(dir=ROOT / "evidence" / "physical") as temp:
            directory = Path(temp)
            hashes = {relative: _source_sha256(ROOT / relative)
                      for relative in IMPLEMENTATION_FILES}
            analyzer_path = "tools/analyze_raw32_longcode_pilot_campaign.py"
            self.assertIn(analyzer_path, hashes)
            hashes[analyzer_path] = "0" * 64
            plan_path = directory / "preregistration.json"
            plan_path.write_text(json.dumps({
                "schema": PLAN_SCHEMA,
                "result": "NOT-RUN",
                "schedule_seed": f"{seed:016X}",
                "schedule": schedule,
                "implementation_file_sha256_normalized_lf": hashes,
                "analysis": {"threshold": method.CORRELATION_THRESHOLD},
            }), encoding="utf-8")
            run_path = directory / "run.json"
            run_path.write_text(json.dumps({
                "schema": runner.RUN_SCHEMA,
                "preregistration_sha256": hashlib.sha256(plan_path.read_bytes()).hexdigest().upper(),
                "schedule": schedule,
                "banks": [],
            }), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "implementation source changed"):
                campaign.analyze(plan_path, run_path)

    def test_campaign_score_pass_still_fails_when_restoration_failed(self):
        seed = 0xBAD8266
        schedule = expected_schedule(seed)
        with tempfile.TemporaryDirectory(dir=ROOT / "evidence" / "physical") as temp:
            directory = Path(temp)
            hashes = {relative: _source_sha256(ROOT / relative)
                      for relative in IMPLEMENTATION_FILES}
            plan_path = directory / "preregistration.json"
            plan_path.write_text(json.dumps({
                "schema": PLAN_SCHEMA,
                "result": "NOT-RUN",
                "schedule_seed": f"{seed:016X}",
                "schedule": schedule,
                "implementation_file_sha256_normalized_lf": hashes,
                "analysis": {"threshold": method.CORRELATION_THRESHOLD},
            }), encoding="utf-8")
            banks = []
            for row in schedule:
                tag = row["capture_id"]
                filenames = {
                    "source_state_file": f"{tag}.source.json",
                    "payload_file": f"{tag}.raw32",
                    "metadata_file": f"{tag}.metadata.bin",
                    "bank_receipt_file": f"{tag}.bank.json",
                }
                (directory / filenames["source_state_file"]).write_text(json.dumps({
                    "capture_id": row["capture_id"],
                    "sequence": row["sequence"],
                    "block": row["block"],
                    "receiver_alias": row["receiver_alias"],
                    "condition": row["condition"],
                    "schedule_condition": row["condition"],
                }), encoding="utf-8")
                for key in ("payload_file", "metadata_file", "bank_receipt_file"):
                    if key == "bank_receipt_file":
                        (directory / filenames[key]).write_text("{}", encoding="utf-8")
                    else:
                        (directory / filenames[key]).write_bytes(b"x")
                banks.append({**row, **filenames, "result": "PASS",
                              "capture_result": "PASS", "source_state_result": "PASS"})
            plan_hash = hashlib.sha256(plan_path.read_bytes()).hexdigest().upper()
            restoration_path = directory / "restoration.json"
            restoration_path.write_text(json.dumps({
                "schema": runner.RESTORE_SCHEMA,
                "result": "FAIL",
                "preregistration_sha256": plan_hash,
                "all_restored": False,
                "all_board_radio_off": False,
            }), encoding="utf-8")
            run_path = directory / "run.json"
            run_path.write_text(json.dumps({
                "schema": runner.RUN_SCHEMA,
                "preregistration_sha256": plan_hash,
                "schedule": schedule,
                "banks": banks,
                "restoration_receipt": restoration_path.name,
                "restoration_result": "FAIL",
                "all_restored": False,
                "all_restored_radios_off": False,
            }), encoding="utf-8")

            score_iter = iter(0.95 if row["condition"] == "bounded-active" else 0.12
                              for row in schedule)
            with (
                mock.patch.object(campaign.method, "_validate_bank_capture",
                                  return_value={"payload": b"fixture"}),
                mock.patch.object(campaign.method, "row_q_values", return_value=[0.1] * 32),
                mock.patch.object(campaign.method, "matched_code_correlation", side_effect=lambda _q: {
                    "absolute_correlation": next(score_iter),
                    "signed_correlation": 0.8,
                }),
                mock.patch.object(campaign.method, "source_state_eligibility",
                                  return_value={"result": "PASS"}),
            ):
                result = campaign.analyze(plan_path, run_path)
        self.assertEqual(result["scientific_score_gate"], "PASS")
        self.assertEqual(result["source_association"], "PASS")
        self.assertEqual(result["restoration_gate"], "FAIL")
        self.assertEqual(result["result"], "FAIL")

    def test_original_application_readback_uses_bank_smoke_flash_reader(self):
        ports = {alias: f"COM{index}" for index, alias in enumerate("ABC", start=1)}
        identities = {alias: alias * 64 for alias in "ABC"}
        artifacts = {
            f"restore_{alias}": {
                "image_bytes": 100 + index,
                "image_sha256": hashlib.sha256(f"original-{alias}".encode()).hexdigest().upper(),
            }
            for index, alias in enumerate("ABC", start=1)
        }
        plan = {"usb_identity_sha256_by_alias": identities, "artifacts": artifacts}

        def readback(_port, identity, length):
            alias = identity[0]
            artifact = artifacts[f"restore_{alias}"]
            self.assertEqual(length, artifact["image_bytes"])
            return {"readback_bytes": length, "readback_sha256": artifact["image_sha256"]}

        with (
            mock.patch.object(runner, "_refresh_ports") as refresh,
            mock.patch.object(runner.bank_smoke, "_read_flash_hash",
                              side_effect=readback) as flash_reader,
        ):
            result = runner._validate_original_applications(ports, plan)

        self.assertEqual(refresh.call_count, 3)
        self.assertEqual(flash_reader.call_args_list, [
            mock.call(ports[alias], identities[alias], artifacts[f"restore_{alias}"]["image_bytes"])
            for alias in "ABC"
        ])
        self.assertEqual({alias: result[alias]["result"] for alias in "ABC"},
                         {alias: "PASS" for alias in "ABC"})

    def test_target_installation_uses_bank_smoke_flash_writer(self):
        ports = {alias: f"COM{index}" for index, alias in enumerate("ABC", start=1)}
        identities = {alias: alias * 64 for alias in "ABC"}
        artifacts = {
            "receiver_target": {
                "image_file": "receiver.bin", "image_sha256": "A" * 64, "image_bytes": 1200,
            },
            "source_target": {
                "image_file": "source.bin", "image_sha256": "B" * 64, "image_bytes": 1300,
            },
        }
        plan = {"usb_identity_sha256_by_alias": identities, "artifacts": artifacts}
        installation = {}
        path = ROOT / "evidence" / "physical" / "pilot-installation-test.json"

        with (
            mock.patch.object(runner, "_refresh_ports"),
            mock.patch.object(runner, "_write_json"),
            mock.patch.object(runner.bank_smoke, "_flash_image",
                              return_value={"result": "PASS"}) as flash_writer,
            mock.patch.object(runner, "_verify_receiver_target", return_value={"result": "PASS"}),
            mock.patch.object(runner, "_verify_target_tx", return_value={"result": "PASS"}),
        ):
            installed = runner._install_targets(ports, plan, installation, path)

        self.assertTrue(installed)
        self.assertEqual(flash_writer.call_args_list, [
            mock.call(ports["A"], identities["A"], "receiver.bin", "A" * 64, 1200),
            mock.call(ports["C"], identities["C"], "receiver.bin", "A" * 64, 1200),
            mock.call(ports["B"], identities["B"], "source.bin", "B" * 64, 1300),
        ])

    def test_restoration_uses_bank_smoke_flash_writer(self):
        ports = {alias: f"COM{index}" for index, alias in enumerate("ABC", start=1)}
        identities = {alias: alias * 64 for alias in "ABC"}
        with tempfile.TemporaryDirectory(dir=ROOT / "evidence" / "physical") as temp:
            directory = Path(temp)
            artifacts = {}
            for alias in "ABC":
                image = directory / f"restore-{alias}.bin"
                image.write_bytes(f"original-{alias}".encode())
                artifacts[f"restore_{alias}"] = {
                    "image_file": _relative(image),
                    "image_sha256": hashlib.sha256(image.read_bytes()).hexdigest().upper(),
                    "image_bytes": image.stat().st_size,
                }
            plan = {"usb_identity_sha256_by_alias": identities, "artifacts": artifacts}
            receipt_path = directory / "restoration.json"
            tx_status = {
                "result": "PASS", "radio_off_verified": True,
                "shutdown_checks_passed": True,
                "firmware": {"firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18",
                             "chip": "ESP8266EX", "cpu_mhz": 80, "radio": "off"},
            }

            def receiver_off(port, *, baud):
                alias = "A" if port == ports["A"] else "C"
                return {
                    "radio_off_verified": True,
                    "firmware": {"firmware": "sdr8266-rawburst",
                                 "version": "0.1.3" if alias == "A" else "0.1.5",
                                 "chip": "ESP8266EX", "radio": "off"},
                }

            with (
                mock.patch.object(runner, "_target_safe_off", return_value={"all_off": True}),
                mock.patch.object(runner, "_refresh_ports"),
                mock.patch.object(runner, "_write_json"),
                mock.patch.object(runner, "validate_candidate_fingerprint"),
                mock.patch.object(runner.bank_smoke, "_flash_image",
                                  return_value={"write_verify": "PASS"}) as flash_writer,
                mock.patch.object(runner.rawburst_capture, "emergency_rawburst_off",
                                  side_effect=receiver_off),
                mock.patch.object(runner, "operate_tx_fixture", return_value=tx_status),
            ):
                result = runner._restore_all(ports, plan, receipt_path, plan_hash="D" * 64)

        self.assertEqual(flash_writer.call_args_list, [
            mock.call(ports[alias], identities[alias], artifacts[f"restore_{alias}"]["image_file"],
                      artifacts[f"restore_{alias}"]["image_sha256"], artifacts[f"restore_{alias}"]["image_bytes"])
            for alias in "BAC"
        ])
        self.assertEqual(result["result"], "PASS")
        self.assertTrue(result["all_restored"])
        self.assertTrue(result["all_board_radio_off"])

    def test_target_safe_off_supports_original_tx018_restore_profile(self):
        ports = {alias: f"COM{index}" for index, alias in enumerate("ABC", start=1)}
        identities = {alias: alias * 64 for alias in "ABC"}
        plan = {"usb_identity_sha256_by_alias": identities}

        def receiver_off(port, *, baud):
            alias = "A" if port == ports["A"] else "C"
            return {
                "radio_off_verified": True,
                "firmware": {"firmware": "sdr8266-rawburst",
                             "version": "0.1.3" if alias == "A" else "0.1.5",
                             "cpu_mhz": 80 if alias == "A" else 160,
                             "radio": "off"},
            }

        def tx_action(_port, _device_alias, action):
            return {"radio_off_verified": True, "shutdown_checks_passed": True,
                    "action": action}

        with (
            mock.patch.object(runner, "_refresh_ports", return_value={}),
            mock.patch.object(runner.bank_smoke, "emergency_bank32_off",
                              side_effect=RuntimeError("original firmware, not BANK32")),
            mock.patch.object(runner, "validate_candidate_fingerprint"),
            mock.patch.object(runner.rawburst_capture, "emergency_rawburst_off",
                              side_effect=receiver_off),
            mock.patch.object(runner, "_connect_source_serial",
                              side_effect=RuntimeError("not the TX 0.1.21 profile")),
            mock.patch.object(runner, "operate_tx_fixture", side_effect=tx_action) as tx,
        ):
            result = runner._target_safe_off(ports, plan)

        self.assertTrue(result["all_off"])
        self.assertEqual([call.args[2] for call in tx.call_args_list], ["estop", "status"])
        self.assertTrue(result["B"]["radio_off_verified"])

    def test_preflash_setup_failure_persists_profile_and_radio_off_receipts(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "evidence" / "physical") as temp:
            directory = Path(temp)
            plan_path = directory / "preregistration.json"
            plan_path.write_text("{}", encoding="utf-8")
            identities = {alias: alias * 64 for alias in "ABC"}
            profiles = {alias: {"result": "PASS", "radio_off_verified": True}
                        for alias in "ABC"}
            plan = {"schedule": [], "schedule_seed": "1",
                    "usb_identity_sha256_by_alias": identities}
            ports = {alias: f"COM{index}" for index, alias in enumerate("ABC", start=1)}

            with (
                mock.patch.object(runner, "_verify_plan", return_value=(plan, "D" * 64)),
                mock.patch.object(runner, "_resolve_ports", return_value=ports),
                mock.patch.object(runner.restore_helpers, "_live_restore_profiles",
                                  return_value=profiles),
                mock.patch.object(runner, "_validate_original_applications",
                                  side_effect=AttributeError("simulated readback setup failure")),
                mock.patch.object(runner, "_target_safe_off", return_value={"all_off": True}),
            ):
                result = runner.run(plan_path,
                                    operator_confirmation=runner.OPERATOR_CONFIRMATION)

            installation = json.loads((directory / "installation.json").read_text(encoding="utf-8"))
            restoration = json.loads((directory / "restoration.json").read_text(encoding="utf-8"))

        self.assertEqual(result["result"], "SETUP-FAIL")
        self.assertEqual(result["restoration_result"], "NOT-REQUIRED_NO-FLASH")
        self.assertTrue(result["all_restored_radios_off"])
        self.assertEqual(installation["initial_restore_profiles"], profiles)
        self.assertFalse(installation["target_flash_attempted"])
        self.assertFalse(installation["flash_attempted_any"])
        self.assertEqual(restoration["final_safe_off"], {"all_off": True})
        self.assertTrue(restoration["all_board_radio_off"])

    def test_run_stops_after_first_failure_and_restores_all_boards(self):
        seed = 0x1234
        schedule = expected_schedule(seed)
        with tempfile.TemporaryDirectory(dir=ROOT / "evidence" / "physical") as temp:
            directory = Path(temp)
            plan_path = directory / "preregistration.json"
            plan_path.write_text("{}", encoding="utf-8")
            plan = {
                "schedule": schedule,
                "schedule_seed": f"{seed:016X}",
                "usb_identity_sha256_by_alias": {alias: alias * 64 for alias in "ABC"},
                "artifacts": {"source_target": {"image_sha256": "B" * 64}},
            }
            calls = {"capture": 0, "restore": 0}

            def fail_first(spec, _plan, _ports, _payload):
                calls["capture"] += 1
                return {"result": "FAIL", "source_state": {
                    "result": "FAIL", "condition": spec["condition"],
                    "arm_command_attempted": False, "start_command_attempted": False,
                }, "failure": {"type": "RuntimeError", "message": "fixed test failure"}}

            def restore(_ports, _plan, path, *, plan_hash):
                calls["restore"] += 1
                return {"schema": runner.RESTORE_SCHEMA, "result": "PASS",
                        "all_restored": True, "all_board_radio_off": True,
                        "preregistration_sha256": plan_hash}

            with (
                mock.patch.object(runner, "_verify_plan", return_value=(plan, "D" * 64)),
                mock.patch.object(runner, "_resolve_ports", return_value={
                    "A": "COM1", "B": "COM2", "C": "COM3"}),
                mock.patch.object(runner, "_refresh_ports", return_value={}),
                mock.patch.object(runner.restore_helpers, "_live_restore_profiles", return_value={}),
                mock.patch.object(runner, "_validate_original_applications", return_value={}),
                mock.patch.object(runner, "_install_targets", return_value=True),
                mock.patch.object(runner, "_verify_receiver_target", return_value={"result": "PASS"}),
                mock.patch.object(runner, "_verify_target_tx", return_value={"result": "PASS"}),
                mock.patch.object(runner, "_capture_one", side_effect=fail_first),
                mock.patch.object(runner, "_restore_all", side_effect=restore),
            ):
                result = runner.run(plan_path,
                                    operator_confirmation=runner.OPERATOR_CONFIRMATION)
        self.assertEqual(calls["capture"], 1)
        self.assertEqual(calls["restore"], 1)
        self.assertEqual(result["result"], "STOPPED_FIRST_FAILURE")
        self.assertEqual(result["restoration_result"], "PASS")
        self.assertTrue(result["all_restored"])
        self.assertTrue(result["all_restored_radios_off"])

    def test_restore_only_rejects_checkpoint_with_wrong_board_identity(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "evidence" / "physical") as temp:
            directory = Path(temp)
            plan_path = directory / "preregistration.json"
            checkpoint_path = directory / "installation.json"
            identities = {alias: alias * 64 for alias in "ABC"}
            plan = {
                "schema": PLAN_SCHEMA,
                "result": "NOT-RUN",
                "usb_identity_sha256_by_alias": identities,
                "outputs": {"installation": _relative(checkpoint_path),
                            "restoration_recovery": _relative(directory / "restoration-recovery.json")},
            }
            plan_path.write_text(json.dumps(plan), encoding="utf-8")
            checkpoint_path.write_text(json.dumps({
                "schema": runner.INSTALL_SCHEMA,
                "preregistration_sha256": hashlib.sha256(plan_path.read_bytes()).hexdigest().upper(),
                "usb_identity_sha256_by_alias": {**identities, "B": "D" * 64},
                "target_flash_attempted": True,
                "flash_attempted_any": True,
            }), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "checkpoint does not prove"):
                runner.restore_only(plan_path, checkpoint_path)

    def test_restore_only_retries_failed_checkpoint_and_continues_if_source_unresponsive(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "evidence" / "physical") as temp:
            directory = Path(temp)
            plan_path = directory / "preregistration.json"
            checkpoint_path = directory / "installation.json"
            identities = {alias: alias * 64 for alias in "ABC"}
            artifacts = _artifacts()
            outputs = {"installation": _relative(checkpoint_path),
                       "restoration_recovery": _relative(directory / "restoration-recovery.json"),
                       "run": _relative(directory / "run.json")}
            plan = {
                "schema": PLAN_SCHEMA,
                "result": "NOT-RUN",
                "usb_identity_sha256_by_alias": identities,
                "artifacts": artifacts,
                "outputs": outputs,
            }
            plan_path.write_text(json.dumps(plan), encoding="utf-8")
            checkpoint = {
                "schema": runner.INSTALL_SCHEMA,
                "preregistration_sha256": hashlib.sha256(plan_path.read_bytes()).hexdigest().upper(),
                "usb_identity_sha256_by_alias": identities,
                "target_flash_attempted": True,
                "flash_attempted_any": True,
                "boards": {alias: {"flash_attempted": alias == "B"} for alias in "ABC"},
            }
            checkpoint_path.write_text(json.dumps(checkpoint), encoding="utf-8")
            checkpoint_binding = {
                "file": _relative(checkpoint_path),
                "sha256": hashlib.sha256(checkpoint_path.read_bytes()).hexdigest().upper(),
                "flash_attempted_aliases": ["B"],
            }
            failed_receipt = {
                "schema": runner.RESTORE_SCHEMA,
                "result": "FAIL",
                "preregistration_sha256": checkpoint["preregistration_sha256"],
                "recovery_checkpoint": checkpoint_binding,
                "all_restored": False,
                "all_board_radio_off": False,
            }
            first_receipt = directory / "restoration-recovery.json"
            first_receipt.write_text(json.dumps(failed_receipt), encoding="utf-8")
            original = first_receipt.read_bytes()

            def restore_mock(_ports, _plan, _receipt, *, plan_hash, recovery_checkpoint):
                return {
                    "schema": runner.RESTORE_SCHEMA,
                    "result": "PASS",
                    "preregistration_sha256": plan_hash,
                    "recovery_checkpoint": recovery_checkpoint,
                    "all_restored": True,
                    "all_board_radio_off": True,
                    "restored": {alias: {"result": "PASS"} for alias in "ABC"},
                    "final_safe_off": {alias: {"result": "PASS"} for alias in "ABC"},
                }

            with (
                mock.patch.object(runner, "_resolve_ports", return_value={
                    "A": "COM1", "B": "COM2", "C": "COM3"}),
                mock.patch.object(runner, "_force_source_off_for_recovery",
                                  side_effect=RuntimeError("Board B TX did not answer during flash")),
                mock.patch.object(runner, "_target_safe_off", return_value={"all_off": False}),
                mock.patch.object(runner, "_restore_all", side_effect=restore_mock) as restore,
            ):
                result = runner.restore_only(plan_path, checkpoint_path)
            self.assertEqual(result["result"], "PASS")
            self.assertEqual(result["pre_recovery_source_estop"]["result"], "FAIL")
            self.assertEqual(first_receipt.read_bytes(), original)
            self.assertTrue((directory / "restoration-recovery-02.json").is_file())
            restore.assert_called_once()


if __name__ == "__main__":
    unittest.main()
