from __future__ import annotations

import json
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "python"), str(ROOT / "tools")]

from tools import (  # noqa: E402
    analyze_rawburst019_acqdiag_v2 as analyzer,
    install_rawburst019_acqdiag_v2 as installer,
    restore_rawburst019_acqdiag_v2 as restorer,
    run_rawburst019_acqdiag_v2 as runner,
)
from tools.preregister_rawburst019_acqdiag_v2 import expected_schedule  # noqa: E402


class Rawburst019AcqdiagV2WorkflowTests(unittest.TestCase):
    @staticmethod
    def _reject_pre_safe_off_checkpoint(writer):
        def checked(path, value):
            if value.get("phase") == "FINAL-SAFE-OFF":
                raise OSError("checkpoint attempted before final safe-off")
            return writer(path, value)
        return checked

    def test_runner_source_admission_is_typed_and_fixed(self) -> None:
        checked = {
            "source_control": {
                "start": {
                    "start_ack": "TX_STARTING mode=rawburst-window pulse_ms=30 sdk_timer_gate_deadline_ms=100 channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 measured_rf_power=false",
                    "source_pll_offset_units_requested": 0,
                },
                "capture_gate_check": {
                    "pulse_duration_ms": 30,
                    "tx_active_readback": True,
                    "tone_gate_register_readback": True,
                },
                "capture_gate_go_admission": {
                    "result": "PASS",
                    "estimated_remaining_after_go_line_us": 22000,
                    "required_remaining_after_go_line_us": 10000,
                },
                "finish": {
                    "shutdown_checks_passed": True,
                    "pll_offset_center_restore_verified": True,
                    "stop_ack": "TX_STOPPED reason=rawburst-window-complete tx_mode=rawburst-window",
                    "final_firmware": {"radio": "off", "shutdown_checks_passed": True},
                },
            }
        }
        self.assertTrue(runner._source_state_passes(checked, active=True))
        checked["source_control"]["capture_gate_go_admission"][
            "estimated_remaining_after_go_line_us"] = float("inf")
        self.assertFalse(runner._source_state_passes(checked, active=True))
        checked["source_control"]["capture_gate_go_admission"][
            "estimated_remaining_after_go_line_us"] = 22000
        checked["source_control"]["capture_gate_go_admission"][
            "required_remaining_after_go_line_us"] = 9999
        self.assertFalse(runner._source_state_passes(checked, active=True))
        checked["source_control"]["capture_gate_go_admission"][
            "required_remaining_after_go_line_us"] = 10000
        checked["source_control"]["start"]["start_ack"] = checked[
            "source_control"]["start"]["start_ack"].replace(
                "sdk_timer_gate_deadline_ms=100 ", "")
        self.assertFalse(runner._source_state_passes(checked, active=True))

    @staticmethod
    def _safe_off():
        return {alias: {"result": "PASS", "radio_off_verified": True}
                for alias in "ABC"}

    @staticmethod
    def _capture_sidecar(payload: Path, *, active: bool, receiver_identity: str,
                         source_identity: str) -> dict:
        sidecar = payload.with_name(payload.name + ".capture.json")
        checked = {
            "result": "PASS",
            "payload_file": str(payload),
            "receipt_file": str(sidecar),
            "payload_sha256": hashlib.sha256(payload.read_bytes()).hexdigest().upper(),
            "capture_port_usb_identity_sha256": receiver_identity,
            "source_port_usb_identity_sha256": source_identity,
            "sample_count": 2048,
            "channel": 1,
            "device": {"version": "0.1.9"},
            "receiver_preparation": {"prefill": "5AA"},
            "receiver_pll_offset_units_requested": 0,
            "source_pll_offset_units_requested": 0,
            "source_off_control": not active,
            "raw32_prepare_go": {"ready": {"sequence": 1, "nonce": "A1B2C3D4"}},
        }
        if active:
            checked["source_control"] = {
                "start": {
                    "start_ack": "TX_STARTING mode=rawburst-window pulse_ms=30 sdk_timer_gate_deadline_ms=100 channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 measured_rf_power=false",
                    "source_pll_offset_units_requested": 0,
                },
                "capture_gate_check": {
                    "pulse_duration_ms": 30,
                    "tx_active_readback": True,
                    "tone_gate_register_readback": True,
                },
                "capture_gate_go_admission": {
                    "result": "PASS",
                    "estimated_remaining_after_go_line_us": 22000,
                    "required_remaining_after_go_line_us": 10000,
                },
                "finish": {
                    "shutdown_checks_passed": True,
                    "pll_offset_center_restore_verified": True,
                    "stop_ack": "TX_STOPPED reason=rawburst-window-complete tx_mode=rawburst-window",
                    "final_firmware": {"radio": "off", "shutdown_checks_passed": True},
                },
            }
        else:
            checked["source_state_gate"] = {"result": "PASS"}
            checked["source_off_status"] = {
                "radio_off_verified": True,
                "before_receiver_init": {"radio": "off"},
                "after_receiver_prepare": {"radio": "off"},
                "after_capture": {"radio_off_verified": True},
            }
        sidecar.write_text(json.dumps(checked), encoding="utf-8")
        return checked

    def test_mocked_install_run_restore_analyze_complete_v2_without_hardware(self) -> None:
        ports = {"A": "COM91", "B": "COM92", "C": "COM93"}
        identities = {"A": "A" * 64, "B": "B" * 64, "C": "C" * 64}
        with tempfile.TemporaryDirectory(dir=ROOT) as temporary:
            base = Path(temporary)
            run_dir = base / "run"
            plan_path = base / "preregistration.json"
            install_path = base / "installation.json"
            restoration_path = base / "restoration.json"
            analysis_path = run_dir / "analysis.json"
            plan = {
                "schema": "sdr8266-rawburst019-acqdiag-v2-preregistration/1",
                "mission": "SDR8266-RX-001",
                "result": "NOT-RUN",
                "outputs": {
                    "installation_checkpoint": install_path.relative_to(ROOT).as_posix(),
                    "run_order": (run_dir / "run-order.json").relative_to(ROOT).as_posix(),
                    "analysis": analysis_path.relative_to(ROOT).as_posix(),
                    "restoration_checkpoint": restoration_path.relative_to(ROOT).as_posix(),
                },
                "device_scope": {"selected_ports": ports},
                "usb_identity_sha256_by_alias": identities,
                "schedule": expected_schedule(),
                "artifacts": {
                    "rawburst019_target": {
                        "image_file": "target.bin", "image_sha256": "1" * 64,
                        "image_bytes": 287216,
                    },
                    "restore_A": {
                        "image_file": "restore-a.bin", "image_sha256": "2" * 64,
                        "image_bytes": 280000,
                    },
                    "restore_C": {
                        "image_file": "restore-c.bin", "image_sha256": "3" * 64,
                        "image_bytes": 284288,
                    },
                },
                "source_profile": {"version": "0.1.18"},
                "interpretation_boundary": "code-domain screen only",
            }
            plan_path.write_text(json.dumps(plan), encoding="utf-8")
            plan_hash = hashlib.sha256(plan_path.read_bytes()).hexdigest().upper()
            restore_hashes = {alias: plan["artifacts"][f"restore_{alias}"]["image_sha256"]
                              for alias in ("A", "C")}
            status = {"result": "PASS", "radio_off_verified": True,
                      "firmware": {"version": "0.1.9"}}
            tx_status = {"result": "PASS", "radio_off_verified": True,
                         "firmware": {"version": "0.1.18"}}

            with patch.object(installer, "validate_plan", return_value=(ports, identities)), \
                    patch.object(installer, "receiver_status", return_value=status), \
                    patch.object(installer, "_source_status", return_value=tx_status), \
                    patch.object(installer, "_install_image", side_effect=lambda p, art, ident: {
                        "image_file": art["image_file"],
                        "image_sha256": art["image_sha256"],
                        "readback_sha256": art["image_sha256"],
                        "readback_bytes": art["image_bytes"],
                        "write_verify": "PASS",
                        "readback_sha256_check": "PASS",
                    }), patch.object(installer, "safe_all_off", side_effect=lambda *a: self._safe_off()), \
                    patch.object(installer, "write_checkpoint",
                                 side_effect=self._reject_pre_safe_off_checkpoint(
                                     installer.write_checkpoint)):
                install = installer.install(plan_path, install_path)
            self.assertEqual(install["result"], "PASS")
            self.assertTrue(install["installed_profiles_verified"])
            self.assertEqual([x["board_alias"] for x in install["steps"]], ["A", "C"])

            def fake_capture(port, payload, **kwargs):
                payload.write_bytes(bytes(8192))
                active = kwargs["source_active"]
                self._capture_sidecar(
                    payload, active=active,
                    receiver_identity=kwargs["receiver_usb_identity_sha256"],
                    source_identity=kwargs["source_usb_identity_sha256"])
                return {"result": "PASS", "payload_file": str(payload)}

            def fake_read_raw32(payload):
                sidecar = Path(f"{payload}.capture.json")
                checked = json.loads(sidecar.read_text(encoding="utf-8"))
                amplitude = 0.06 if not checked["source_off_control"] else 0.01
                samples = np.where(np.arange(2048) % 2, amplitude, -amplitude).astype(np.complex128)
                return samples, {"source_capture_receipt": checked}

            install_receipt = {
                "schema": "sdr8266-rawburst019-acqdiag-v2-installation/1",
                "result": "PASS", "preregistration_sha256": plan_hash,
                "target_image_sha256": plan["artifacts"]["rawburst019_target"]["image_sha256"],
                "restore_image_sha256_by_alias": restore_hashes,
                "ports": ports, "usb_identity_sha256_by_alias": identities,
                "steps": [{"board_alias": "A"}, {"board_alias": "C"}],
                "installed_profiles_verified": True,
                "all_devices_radio_off_verified": True,
            }
            install_path.write_text(json.dumps(install_receipt), encoding="utf-8")
            with patch.object(runner, "validate_plan", return_value=(ports, identities)), \
                    patch.object(runner, "receiver_status", return_value=status), \
                    patch.object(runner, "source_status", return_value=tx_status), \
                    patch.object(runner, "safe_all_off", side_effect=lambda *a: self._safe_off()), \
                    patch.object(runner, "probe_rawburst019_rejections", return_value={
                        "result": "PASS", "valid_go_sent": False}), \
                    patch.object(runner, "probe_rawburst019_duplicate_go", return_value={
                        "result": "PASS", "radio_off_verified": True}), \
                    patch.object(runner, "capture_raw32_019_port", side_effect=fake_capture), \
                    patch.object(runner, "read_raw32", side_effect=fake_read_raw32), \
                    patch.object(runner, "write_checkpoint",
                                 side_effect=self._reject_pre_safe_off_checkpoint(
                                     runner.write_checkpoint)):
                run = runner.run(plan_path, install_path, run_dir)
            self.assertEqual(run["result"], "PASS")
            self.assertEqual(run["completed_sequence_count"], 8)
            self.assertEqual(run["active_event_count"], 4)
            first_capture = run["captures"][0]
            stored_sidecar = json.loads(
                (run_dir / first_capture["capture_receipt_file"]).read_text(encoding="utf-8"))
            self.assertEqual(first_capture["capture_result"], stored_sidecar)

            run_path = run_dir / "run-order.json"
            with patch.object(restorer, "validate_restore_plan", return_value=(ports, identities)), \
                    patch.object(restorer, "receiver_status", return_value={
                        "result": "PASS", "radio_off_verified": True}), \
                    patch.object(restorer, "_install_image", side_effect=lambda p, art, ident: {
                    "image_file": art["image_file"],
                        "image_sha256": art["image_sha256"],
                        "readback_sha256": art["image_sha256"],
                        "readback_bytes": art["image_bytes"],
                    "write_verify": "PASS",
                        "readback_sha256_check": "PASS",
                }), patch.object(restorer, "safe_all_off", side_effect=lambda *a: self._safe_off()), \
                    patch.object(restorer, "write_checkpoint",
                                 side_effect=self._reject_pre_safe_off_checkpoint(
                                     restorer.write_checkpoint)):
                restored = restorer.restore(
                    plan_path, install_path, run_path, restoration_path)
            self.assertEqual(restored["result"], "PASS")
            self.assertEqual(restored["restored_profile_verified_by_alias"], {"A": True, "C": True})
            self.assertTrue(restored["restored_profile_verified"])

            with patch.object(analyzer, "read_raw32", side_effect=fake_read_raw32):
                result = analyzer.analyze(
                    plan_path, install_path, run_path, restoration_path, analysis_path)
            self.assertEqual(result["analysis_result"], "PASS")
            self.assertEqual(result["scientific_disposition"], "PASS")
            self.assertEqual({key: value["result"]
                              for key, value in result["receiver_results"].items()},
                             {"A": "PASS", "C": "PASS"})

    def test_first_capture_failure_stops_without_retry_and_runs_safe_off(self) -> None:
        ports = {"A": "COM91", "B": "COM92", "C": "COM93"}
        identities = {"A": "A" * 64, "B": "B" * 64, "C": "C" * 64}
        with tempfile.TemporaryDirectory(dir=ROOT) as temporary:
            base = Path(temporary)
            run_dir = base / "run"
            plan_path = base / "preregistration.json"
            install_path = base / "installation.json"
            plan = {
                "schema": "sdr8266-rawburst019-acqdiag-v2-preregistration/1",
                "mission": "SDR8266-RX-001",
                "result": "NOT-RUN",
                "outputs": {
                    "installation_checkpoint": install_path.relative_to(ROOT).as_posix(),
                    "run_order": (run_dir / "run-order.json").relative_to(ROOT).as_posix(),
                },
                "device_scope": {"selected_ports": ports},
                "usb_identity_sha256_by_alias": identities,
                "schedule": expected_schedule(),
                "artifacts": {
                    "rawburst019_target": {"image_sha256": "1" * 64},
                    "restore_A": {"image_sha256": "2" * 64},
                    "restore_C": {"image_sha256": "3" * 64},
                },
                "interpretation_boundary": "code-domain screen only",
            }
            plan_path.write_text(json.dumps(plan), encoding="utf-8")
            plan_hash = hashlib.sha256(plan_path.read_bytes()).hexdigest().upper()
            install_path.write_text(json.dumps({
                "schema": "sdr8266-rawburst019-acqdiag-v2-installation/1",
                "result": "PASS",
                "preregistration_sha256": plan_hash,
                "target_image_sha256": "1" * 64,
                "restore_image_sha256_by_alias": {"A": "2" * 64, "C": "3" * 64},
                "ports": ports,
                "usb_identity_sha256_by_alias": identities,
                "steps": [{"board_alias": "A"}, {"board_alias": "C"}],
                "installed_profiles_verified": True,
                "all_devices_radio_off_verified": True,
            }), encoding="utf-8")
            status = {"result": "PASS", "radio_off_verified": True,
                      "firmware": {"version": "0.1.9"}}
            tx_status = {"result": "PASS", "radio_off_verified": True}
            with patch.object(runner, "validate_plan", return_value=(ports, identities)), \
                    patch.object(runner, "receiver_status", return_value=status), \
                    patch.object(runner, "source_status", return_value=tx_status), \
                    patch.object(runner, "probe_rawburst019_rejections", return_value={
                        "result": "PASS", "valid_go_sent": False}), \
                    patch.object(runner, "capture_raw32_019_port",
                                 side_effect=RuntimeError("injected first capture failure")) as capture, \
                    patch.object(runner, "safe_all_off",
                                 side_effect=lambda *a: self._safe_off()) as safe_off:
                result = runner.run(plan_path, install_path, run_dir)
            self.assertEqual(result["result"], "FAIL")
            self.assertEqual(result["completed_sequence_count"], 0)
            self.assertEqual(result["active_event_attempt_count"], 1)
            self.assertEqual(result["active_event_count"], 0)
            self.assertTrue(result["all_devices_radio_off_verified"])
            capture.assert_called_once()
            safe_off.assert_called_once()

    def test_restore_continues_exact_images_and_safe_off_when_checkpoint_writes_fail(self) -> None:
        ports = {"A": "COM91", "B": "COM92", "C": "COM93"}
        identities = {"A": "A" * 64, "B": "B" * 64, "C": "C" * 64}
        with tempfile.TemporaryDirectory(dir=ROOT) as temporary:
            base = Path(temporary)
            plan_path = base / "preregistration.json"
            installation_path = base / "installation.json"
            restoration_path = base / "restoration.json"
            plan = {
                "schema": "sdr8266-rawburst019-acqdiag-v2-preregistration/1",
                "mission": "SDR8266-RX-001",
                "result": "NOT-RUN",
                "outputs": {
                    "installation_checkpoint": installation_path.relative_to(ROOT).as_posix(),
                    "restoration_checkpoint": restoration_path.relative_to(ROOT).as_posix(),
                },
                "artifacts": {
                    "restore_A": {"image_file": "restore-a.bin", "image_sha256": "2" * 64},
                    "restore_C": {"image_file": "restore-c.bin", "image_sha256": "3" * 64},
                },
            }
            plan_path.write_text(json.dumps(plan), encoding="utf-8")
            install = {
                "schema": "sdr8266-rawburst019-acqdiag-v2-installation/1",
                "preregistration_sha256": hashlib.sha256(plan_path.read_bytes()).hexdigest().upper(),
                "ports": ports,
                "usb_identity_sha256_by_alias": identities,
            }
            installation_path.write_text(json.dumps(install), encoding="utf-8")

            def fail_every_checkpoint(path, value):
                raise OSError(f"injected checkpoint failure during {value.get('phase')}")

            with patch.object(restorer, "validate_restore_plan",
                              return_value=(ports, identities)), \
                    patch.object(restorer, "receiver_status", return_value={
                        "result": "PASS", "radio_off_verified": True}), \
                    patch.object(restorer, "_install_image", side_effect=lambda p, art, ident: {
                        "image_file": art["image_file"],
                        "image_sha256": art["image_sha256"],
                        "readback_bytes": 1,
                        "readback_sha256": art["image_sha256"],
                        "write_verify": "PASS",
                        "readback_sha256_check": "PASS",
                    }) as install_image, \
                    patch.object(restorer, "safe_all_off",
                                 side_effect=lambda *a: self._safe_off()) as safe_off, \
                    patch.object(restorer, "write_checkpoint", side_effect=fail_every_checkpoint):
                receipt = restorer.restore(
                    plan_path, installation_path, None, restoration_path)

            self.assertEqual(receipt["result"], "FAIL")
            self.assertEqual([step["board_alias"] for step in receipt["steps"]], ["A", "C"])
            self.assertEqual(receipt["restored_profile_verified_by_alias"], {"A": True, "C": True})
            self.assertTrue(receipt["all_devices_radio_off_verified"])
            self.assertTrue(receipt["checkpoint_failures"])
            self.assertEqual(install_image.call_count, 2)
            safe_off.assert_called_once()


if __name__ == "__main__":
    unittest.main()
