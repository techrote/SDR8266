from __future__ import annotations

import copy
import hashlib
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.extend((str(ROOT / "python"), str(ROOT / "tools")))

import preregister_rawburst019_acqdiag as preregistration  # noqa: E402
import run_rawburst019_acqdiag as runner  # noqa: E402
from rawburst019_acqdiag_common import (  # noqa: E402
    _validate_frozen_parameters, validate_restore_plan,
)


class Rawburst019AcquisitionDiagnosticWorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.schedule = preregistration._schedule()

    def test_seeded_schedule_is_repeatable_and_balanced(self) -> None:
        self.assertEqual(self.schedule, preregistration._schedule())
        preregistration._validate_schedule(self.schedule)
        for offset in (0, 12):
            selected = [row for row in self.schedule
                        if row["receiver_pll_offset_units"] == offset]
            self.assertEqual(len(selected), 4)
            self.assertEqual(
                {row["pair_order"] for row in selected[::2]},
                {"on-first", "off-first"})

    def test_schedule_order_cannot_be_rewritten_after_seeded_freeze(self) -> None:
        changed = copy.deepcopy(self.schedule)
        changed[0:4] = changed[2:4] + changed[0:2]
        for index, row in enumerate(changed, start=1):
            row["sequence"] = index
        with self.assertRaisesRegex(ValueError, "seeded order"):
            preregistration._validate_schedule(changed)

    def test_fixed_profile_and_analyzer_thresholds_must_agree(self) -> None:
        ports = {"A": "COM21", "B": "COM24", "C": "COM12"}
        identities = {alias: f"{ord(alias):064X}" for alias in "ABC"}
        plan = {
            "receiver_profile_during_run": {
                "board_alias": "C", "firmware": "sdr8266-rawburst", "version": "0.1.9",
                "cpu_mhz": 80, "serial_baud": 115200, "serial_format": "8N1",
                "channel": 1, "sample_count": 2048, "prefill": "0x5AA",
                "receiver_pll_offset_units": [0, 12], "source_pll_offset_units": 0,
                "capture_encoding": "raw32-le-u32", "radio_off_after_each_capture": True,
                "ready_lease_ms": 1500, "sample_rate_hz_user_supplied": 40_000_000,
                "sample_rate_is_physical_measurement": False,
            },
            "source_profile": {
                "board_alias": "B", "firmware": "sdr8266-tx-fixed-2412",
                "version": "0.1.18", "cpu_mhz": 80, "serial_baud": 115200,
                "channel": 1, "nominal_channel_center_mhz": 2412,
                "tone_k": 0, "apwr_code": 32, "ask_code": 63,
                "pulse_duration_ms": 30, "maximum_bounded_events": 4,
                "start_disabled": True, "absolute_rf_output_calibrated": False,
                "port_at_preflight": ports["B"],
                "usb_identity_sha256": identities["B"],
            },
            "device_scope": {
                "esp32_s3_operation": False, "pico_or_esp8285_operation": False,
                "unassigned_ports_opened": False, "ports_are_locators": True,
            },
            "randomization": {
                "seed": 0xACD019, "captures": 8, "matched_pairs": 4,
                "bounded_active_events": 4,
            },
            "fixed_analysis": {
                "control_rms_floor_normalized": 0.001,
                "positive_control_offset_units": 12,
                "positive_control_minimum_lag1_coherence": 0.8,
                "minimum_active_to_off_rms_ratio": 3.0,
            },
        }
        _validate_frozen_parameters(plan, ports, identities)
        plan["fixed_analysis"]["minimum_active_to_off_rms_ratio"] = 2.0
        with self.assertRaisesRegex(ValueError, "thresholds differ"):
            _validate_frozen_parameters(plan, ports, identities)

    def test_physical_capture_gate_binds_receiver_source_and_condition(self) -> None:
        receipt = {
            "payload_sha256": "D" * 64,
            "capture_port_usb_identity_sha256": "C" * 64,
            "source_port_usb_identity_sha256": "B" * 64,
            "sample_count": 2048, "channel": 1,
            "device": {"version": "0.1.9"},
            "receiver_preparation": {"prefill": "5AA"},
            "receiver_pll_offset_units_requested": 12,
            "source_pll_offset_units_requested": 0,
            "source_off_control": False,
        }
        row = {"source_mode": "bounded-active", "receiver_pll_offset_units": 12}
        self.assertTrue(runner._capture_matches(
            receipt, row, "D" * 64,
            receiver_identity="C" * 64, source_identity="B" * 64))
        self.assertFalse(runner._capture_matches(
            receipt, row, "D" * 64,
            receiver_identity="A" * 64, source_identity="B" * 64))
        self.assertFalse(runner._capture_matches(
            receipt, row, "D" * 64,
            receiver_identity="C" * 64, source_identity="A" * 64))

    def test_restore_validation_needs_only_plan_identity_and_exact_recovery_artifact(self) -> None:
        baseline_path = ROOT / preregistration.BASELINE_PLAN
        baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
        identities = {
            "A": baseline["receivers"]["A"]["usb_identity_sha256"],
            "B": baseline["source_profile"]["usb_identity_sha256"],
            "C": baseline["receivers"]["C"]["usb_identity_sha256"],
        }
        restore_image = ROOT / preregistration.RESTORE_C_IMAGE
        restore_receipt = ROOT / preregistration.RESTORE_C_RECEIPT
        image_bytes = restore_image.read_bytes()
        receipt_bytes = restore_receipt.read_bytes()
        plan = {
            "schema": preregistration.SCHEMA,
            "result": "NOT-RUN",
            "device_scope": {"selected_ports": {"A": "COM21", "B": "COM24", "C": "COM12"}},
            "usb_identity_sha256_by_alias": identities,
            "identity_baseline_plan": {
                "file": baseline_path.relative_to(ROOT).as_posix(),
                "sha256": hashlib.sha256(baseline_path.read_bytes()).hexdigest().upper(),
            },
            "artifacts": {"restore_C": {
                "image_file": preregistration.RESTORE_C_IMAGE,
                "image_sha256": hashlib.sha256(image_bytes).hexdigest().upper(),
                "image_bytes": len(image_bytes),
                "receipt_file": preregistration.RESTORE_C_RECEIPT,
                "receipt_sha256": hashlib.sha256(receipt_bytes).hexdigest().upper(),
            }},
        }
        ports, checked_identities = validate_restore_plan(
            ROOT / "tools" / "recovery-plan.json", plan)
        self.assertEqual(ports["C"], "COM12")
        self.assertEqual(checked_identities, identities)
        plan["artifacts"]["restore_C"]["image_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "changed or is missing"):
            validate_restore_plan(ROOT / "tools" / "recovery-plan.json", plan)


if __name__ == "__main__":
    unittest.main()
