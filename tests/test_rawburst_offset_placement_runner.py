from __future__ import annotations

import sys
import json
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(1, str(ROOT / "tools"))

from run_rawburst_offset_placement import (  # noqa: E402
    IMPLEMENTATION_FILES, _restore_image, _source_estop, _validate_capture_receipt,
    _validate_fixed_plan_definition, run_experiment,
)
from sdr8266.rawburst_placement import (  # noqa: E402
    INTERPRETATION_BOUNDARY, QUESTION, build_schedule, limitations_spec,
    method_spec, registered_gates_spec, stop_criteria_spec,
)


def receipt_for(schedule_row: dict[str, object]) -> dict[str, object]:
    source_offset = int(schedule_row["source_pll_offset_units_requested"])
    receiver_offset = int(schedule_row["receiver_pll_offset_units_requested"])
    active = schedule_row["condition"] == "active"
    receipt: dict[str, object] = {
        "result": "PASS",
        "device": {
            "firmware": "sdr8266-rawburst", "version": "0.1.6", "chip": "ESP8266EX",
            "cpu_mhz": 80, "flash_bytes": 4_194_304, "capture_map_safe": True,
        },
        "sample_count": 2048, "channel": 1,
        "source_pll_offset_units_requested": source_offset,
        "receiver_pll_offset_units_requested": receiver_offset,
        "receiver_phy_xtal_selector_sampled": 1,
        "receiver_requested_offset_helper_called": receiver_offset != 0,
        "capture_integrity_gates": {
            "firmware_success_path": True, "crc32_match": True,
            "exact_sample_count": True, "outside_buffer_zero": True,
            "guard_zero": True, "target_unwritten_and_overrun_error_gates_passed": True,
            "radio_off": True,
        },
        "capture_end_checks": {"changed": 2048, "outside": 0, "guard": 0, "radio_off": 1},
        "payload_bytes": 5120,
        "source_off_control": not active,
        "source_rf_stimulus_commanded_by_capture_host": active,
    }
    if active:
        receipt["source_control"] = {
            "start": {
                "source_pll_offset_units_requested": source_offset,
                "phy_xtal_selector_sampled": 1,
                "requested_offset_helper_called": source_offset != 0,
            },
            "finish": {
                "shutdown_checks_passed": True,
                "pll_offset_center_restore_verified": True,
            },
            "capture_gate_check": {
                "tx_active_readback": True,
                "tone_gate_register_readback": True,
                "remaining_us_lower_bound_at_host_reply": 24_000,
            },
            "capture_timing": {"gate_readback_reply_to_cap20_write_ms": 0.015},
        }
    return receipt


class RawburstOffsetPlacementRunnerTests(unittest.TestCase):
    def test_frozen_plan_requires_fixed_method_gates_hash_coverage_and_seed(self) -> None:
        plan = {
            "schedule": build_schedule(8266),
            "schedule_seed": 8266,
            "question": QUESTION,
            "interpretation_boundary": INTERPRETATION_BOUNDARY,
            "method": method_spec(),
            "registered_gates": registered_gates_spec(),
            "stop_criteria": stop_criteria_spec(),
            "limitations": limitations_spec(),
            "implementation_files_sha256": {path: "0" * 64 for path in IMPLEMENTATION_FILES},
        }
        _validate_fixed_plan_definition(plan)

        incomplete = dict(plan)
        incomplete["implementation_files_sha256"] = dict(plan["implementation_files_sha256"])
        incomplete["implementation_files_sha256"].pop(IMPLEMENTATION_FILES[0])
        with self.assertRaisesRegex(ValueError, "complete fixed implementation file set"):
            _validate_fixed_plan_definition(incomplete)

        altered = dict(plan)
        altered["schedule"] = build_schedule(8267)
        with self.assertRaisesRegex(ValueError, "randomization seed"):
            _validate_fixed_plan_definition(altered)

        altered = dict(plan)
        altered["registered_gates"] = dict(plan["registered_gates"])
        altered["registered_gates"]["source_association"] = {}
        with self.assertRaisesRegex(ValueError, "registered_gates"):
            _validate_fixed_plan_definition(altered)

    def test_active_receipt_requires_offset_helper_and_gate_margin(self) -> None:
        row = next(row for row in build_schedule(8266)
                   if row["condition"] == "active" and
                   row["source_pll_offset_units_requested"] != 0)
        _validate_capture_receipt(receipt_for(row), row)

        bad_helper = receipt_for(row)
        bad_helper["source_control"]["start"]["requested_offset_helper_called"] = False
        with self.assertRaisesRegex(RuntimeError, "selector/helper telemetry"):
            _validate_capture_receipt(bad_helper, row)

        bad_margin = receipt_for(row)
        bad_margin["source_control"]["capture_timing"][
            "gate_readback_reply_to_cap20_write_ms"] = 30.0
        with self.assertRaisesRegex(RuntimeError, "margin"):
            _validate_capture_receipt(bad_margin, row)

        boundary = receipt_for(row)
        boundary["source_control"]["capture_gate_check"][
            "remaining_us_lower_bound_at_host_reply"] = 2500
        boundary["source_control"]["capture_timing"][
            "gate_readback_reply_to_cap20_write_ms"] = 0.0
        _validate_capture_receipt(boundary, row)

        below_boundary = receipt_for(row)
        below_boundary["source_control"]["capture_gate_check"][
            "remaining_us_lower_bound_at_host_reply"] = 2499
        below_boundary["source_control"]["capture_timing"][
            "gate_readback_reply_to_cap20_write_ms"] = 0.0
        with self.assertRaisesRegex(RuntimeError, "margin"):
            _validate_capture_receipt(below_boundary, row)

    def test_source_off_receipt_cannot_claim_source_control(self) -> None:
        row = next(row for row in build_schedule(8266)
                   if row["condition"] == "source_off")
        receipt = receipt_for(row)
        _validate_capture_receipt(receipt, row)
        receipt["source_control"] = {}
        with self.assertRaisesRegex(RuntimeError, "source-off control"):
            _validate_capture_receipt(receipt, row)

    def test_receiver_restoration_requires_full_expected_profile_before_flash(self) -> None:
        plan = {
            "restoration": {
                "artifacts": {
                    "receiver": {"image": "dist/example.bin", "image_sha256": "A" * 64},
                },
            },
        }
        with patch("run_rawburst_offset_placement._repo_path", return_value=Path("fake.bin")), \
                patch("run_rawburst_offset_placement._hash_file", return_value="A" * 64), \
                patch("run_rawburst_offset_placement.identify_rawburst_port",
                      return_value={"firmware": "other", "version": "0.1.6"}), \
                patch("run_rawburst_offset_placement.validate_candidate") as validate_candidate, \
                patch("run_rawburst_offset_placement._esptool") as esptool:
            with self.assertRaisesRegex(RuntimeError, "receiver restoration"):
                _restore_image("receiver", "COM21", plan)
        validate_candidate.assert_not_called()
        esptool.assert_not_called()

    def test_estop_checks_firmware_identity_before_writing(self) -> None:
        class FakeSerial:
            def __init__(self) -> None:
                self.commands: list[bytes] = []

            def reset_input_buffer(self) -> None:
                pass

            def write(self, command: bytes) -> int:
                self.commands.append(command)
                return len(command)

        fake = FakeSerial()
        wrong = {"firmware": "sdr8266-rawburst", "version": "0.1.6", "chip": "ESP8266EX"}
        with patch("run_rawburst_offset_placement.validate_candidate"), \
                patch("run_rawburst_offset_placement._connect", return_value=nullcontext(fake)), \
                patch("run_rawburst_offset_placement._read_tx_info", return_value=wrong):
            with self.assertRaisesRegex(RuntimeError, "refusing TX ESTOP"):
                _source_estop("COM99")
        self.assertEqual(fake.commands, [])

    def test_estop_stops_only_the_identified_profile_and_checks_offset_restore(self) -> None:
        class FakeSerial:
            def __init__(self) -> None:
                self.commands: list[bytes] = []

            def reset_input_buffer(self) -> None:
                pass

            def write(self, command: bytes) -> int:
                self.commands.append(command)
                return len(command)

        fake = FakeSerial()
        common = {
            "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.20",
            "chip": "ESP8266EX", "cpu_mhz": 80, "flash_bytes": 4_194_304,
            "capabilities": "fixed-toneburst,rawburst-window",
            "tx_pll_offset_supported": True, "tx_pll_offset_max_units": 12,
        }
        active = {**common, "radio": "tx", "channel": 1, "center_mhz": 2412,
                  "tx_pll_offset_units": 6}
        final = {
            **common, "radio": "off", "channel": 0, "center_mhz": 0,
            "tx_pll_offset_units": 0, "shutdown_checks_passed": True,
            "tone_gate_off_readback": True, "pbus_teardown_ok": True,
            "manual_mode_off_readback": True, "wifi_off_readback": True,
            "tx_clock_disable_issued": True, "tx_clock_readback": False,
            "phy_xtal_selector_known": True, "phy_xtal_selector": 1,
            "tx_pll_offset_center_restore_issued": True,
        }
        ack = (
            "TX_STOPPED reason=emergency-stop radio=off shutdown_checks_passed=1 "
            "gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 "
            "wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false "
            "previous_pll_offset_units=6 pll_offset_center_restore_issued=1"
        )
        with patch("run_rawburst_offset_placement.validate_candidate"), \
                patch("run_rawburst_offset_placement._connect", return_value=nullcontext(fake)), \
                patch("run_rawburst_offset_placement._read_tx_info", side_effect=[active, final]), \
                patch("run_rawburst_offset_placement._read_tx_line", return_value=ack):
            status = _source_estop("COM99")
        self.assertEqual(fake.commands, [b"TX ESTOP\n"])
        self.assertTrue(status["radio_off_verified"])
        self.assertTrue(status["pll_offset_center_restore_verified"])

    def test_estop_rejects_missing_previous_offset_telemetry(self) -> None:
        class FakeSerial:
            def __init__(self) -> None:
                self.commands: list[bytes] = []

            def reset_input_buffer(self) -> None:
                pass

            def write(self, command: bytes) -> int:
                self.commands.append(command)
                return len(command)

        fake = FakeSerial()
        common = {
            "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.20",
            "chip": "ESP8266EX", "cpu_mhz": 80, "flash_bytes": 4_194_304,
            "capabilities": "fixed-toneburst,rawburst-window",
            "tx_pll_offset_supported": True, "tx_pll_offset_max_units": 12,
        }
        active = {**common, "radio": "tx", "channel": 1, "center_mhz": 2412,
                  "tx_pll_offset_units": 6}
        final = {
            **common, "radio": "off", "channel": 0, "center_mhz": 0,
            "tx_pll_offset_units": 0, "shutdown_checks_passed": True,
            "tone_gate_off_readback": True, "pbus_teardown_ok": True,
            "manual_mode_off_readback": True, "wifi_off_readback": True,
            "tx_clock_disable_issued": True, "tx_clock_readback": False,
            "phy_xtal_selector_known": True, "phy_xtal_selector": 1,
            "tx_pll_offset_center_restore_issued": True,
        }
        ack = (
            "TX_STOPPED reason=emergency-stop radio=off shutdown_checks_passed=1 "
            "gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 "
            "wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false"
        )
        with patch("run_rawburst_offset_placement.validate_candidate"), \
                patch("run_rawburst_offset_placement._connect", return_value=nullcontext(fake)), \
                patch("run_rawburst_offset_placement._read_tx_info", side_effect=[active, final]), \
                patch("run_rawburst_offset_placement._read_tx_line", return_value=ack):
            with self.assertRaisesRegex(RuntimeError, "omitted valid previous-offset"):
                _source_estop("COM99")
        self.assertEqual(fake.commands, [b"TX ESTOP\n"])

    def test_keyboard_interrupt_runs_safe_off_and_both_restore_attempts(self) -> None:
        receiver_info = {
            "firmware": "sdr8266-rawburst", "version": "0.1.6",
            "chip": "ESP8266EX", "cpu_mhz": 80, "flash_bytes": 4_194_304,
            "radio": "off", "channel": 0, "rx_pll_offset_units": 0,
            "map_safe": True, "encoding": "CAP20-LSB20-S10",
            "serial_baud": 115200, "serial_format": "8N1",
        }
        source_info = {
            "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.20",
            "chip": "ESP8266EX", "cpu_mhz": 80, "flash_bytes": 4_194_304,
            "radio": "off", "channel": 0, "center_mhz": 0,
            "tx_pll_offset_supported": True, "tx_pll_offset_max_units": 12,
            "tx_pll_offset_units": 0, "capabilities": "rawburst-window",
        }
        source_status = {
            "result": "PASS", "device_alias": "Board B",
            "radio_off_verified": True, "shutdown_checks_passed": True,
            "firmware": source_info,
        }
        restore_calls: list[str] = []

        def restore(role: str, port: str, plan: dict[str, object]) -> dict[str, object]:
            restore_calls.append(role)
            if role == "receiver":
                raise RuntimeError("simulated receiver restoration failure")
            return {"result": "PASS", "radio_off_verified": True}

        with tempfile.TemporaryDirectory(dir=ROOT) as temporary:
            temporary_root = Path(temporary)
            plan_path = temporary_root / "preregistration.json"
            plan_path.write_text(json.dumps({
                "schedule": build_schedule(8266),
                "firmware_artifacts": {},
                "source_commit": "synthetic-test-commit",
                "experiment_id": "synthetic-offset-placement-test",
            }), encoding="utf-8")
            output_dir = temporary_root / "run"
            with patch("run_rawburst_offset_placement._verify_plan_inputs", return_value="A" * 64), \
                    patch("run_rawburst_offset_placement.identify_rawburst_port",
                          return_value=receiver_info), \
                    patch("run_rawburst_offset_placement._source_status",
                          return_value=source_status), \
                    patch("run_rawburst_offset_placement.capture_port",
                          side_effect=KeyboardInterrupt()), \
                    patch("run_rawburst_offset_placement._receiver_off", return_value={
                        "radio_off_verified": True, "receiver_centered": True}), \
                    patch("run_rawburst_offset_placement._source_estop", return_value={
                        "radio_off_verified": True, "shutdown_checks_passed": True}), \
                    patch("run_rawburst_offset_placement._restore_image", side_effect=restore):
                with self.assertRaisesRegex(RuntimeError, "physical run failed"):
                    run_experiment(plan_path, "COM21", "COM24", output_dir)

            run_order = json.loads((output_dir / "run-order.json").read_text(encoding="utf-8"))
            self.assertTrue(run_order["failure"].startswith("KeyboardInterrupt"))
            self.assertEqual(run_order["postflight"]["restoration"]["receiver"]["result"], "FAIL")
            self.assertEqual(run_order["postflight"]["restoration"]["source"]["result"], "PASS")
            self.assertEqual(restore_calls, ["receiver", "source"])


if __name__ == "__main__":
    unittest.main()
