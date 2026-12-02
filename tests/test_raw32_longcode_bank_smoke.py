"""Fault-injection tests for the one-shot Board C long-code bank smoke."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "python"))

import run_raw32_longcode_bank_smoke as smoke  # noqa: E402
import freeze_raw32_longcode_bank_smoke as freezer  # noqa: E402


def _source_status(*, radio: str = "off", gate_off: bool = True) -> dict:
    return {
        "result": "PASS", "action": "status", "device_alias": "Board B",
        "radio_off_verified": radio == "off", "shutdown_checks_passed": True,
        "firmware": {
            "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18",
            "protocol": 1, "chip": "ESP8266EX", "flash_bytes": 4_194_304,
            "cpu_mhz": 80, "channel": 0, "center_mhz": 0,
            "tx_pll_offset_units": 0, "radio": radio,
            "tone_gate_off_readback": gate_off, "tx_clock_readback": False,
            "tx_clock_disable_issued": True, "wifi_off_readback": True,
            "shutdown_checks_passed": True, "tx_window_ms": 0,
            "ask": 63, "apwr_code": 32,
            "capabilities": "fixed-toneburst,rawburst-window,fixed-long-code-pilot",
        },
    }


class LongcodeBankSmokeRunnerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="longcode-bank-smoke-", dir=ROOT)
        self.directory = Path(self.temp.name)
        self.plan_path = self.directory / "preregistration.json"
        self.outputs = {
            "installation_checkpoint": smoke._relative(self.directory / "installation.json"),
            "capture_payload": smoke._relative(self.directory / "capture" / "bank.raw32"),
            "capture_metadata": smoke._relative(self.directory / "capture" / "bank.metadata.bin"),
            "capture_receipt": smoke._relative(self.directory / "capture" / "bank.bank.json"),
            "run_receipt": smoke._relative(self.directory / "run.json"),
            "restoration_receipt": smoke._relative(self.directory / "restoration.json"),
        }
        self.ports = {"A": "COM71", "B": "COM72", "C": "COM73"}
        self.identities = {alias: alias * 64 for alias in "ABC"}
        self.plan = {
            "schema": smoke.PLAN_SCHEMA,
            "result": "NOT-RUN",
            "ports": self.ports,
            "usb_identity_sha256_by_alias": self.identities,
            "outputs": self.outputs,
            "artifacts": {
                "bank_target": {
                    "image_file": "dist/fake-longcode-bank.bin",
                    "image_sha256": "A" * 64, "image_bytes": 512,
                },
                "restore_C": {
                    "image_file": "dist/fake-restore.bin",
                    "image_sha256": "B" * 64, "image_bytes": 768,
                },
                "source_off_B": {
                    "image_sha256": "C" * 64,
                },
            },
        }
        self.plan_path.write_text(json.dumps(self.plan), encoding="utf-8")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_freezer_binds_target_map_restore_and_source_off_profile_artifacts(self) -> None:
        artifacts = freezer._validate_artifacts()
        self.assertEqual(artifacts["bank_target"]["settings"]["reported_version"],
                         "BANK32-0.1.2")
        self.assertEqual(artifacts["bank_target"]["settings"]["row_period_us"],
                         100000)
        self.assertEqual(artifacts["source_off_B"]["image_sha256"],
                         "B09CF8EA83371D79746EE87E174FBE67F44F33D3C161A09EBB7F877424F93A2C")
        self.assertIn("NOT-READ", artifacts["source_off_B"]["installed_image_readback"])
        for relative in freezer.IMPLEMENTATION_FILES:
            self.assertTrue((ROOT / relative).is_file(), relative)

    def _preflash_pass(self, *_args):
        return {alias: {"result": "PASS", "radio_off_verified": True}
                for alias in "ABC"}

    def _capture_pass(self, *_args, **_kwargs):
        return {"result": "PASS", "radio_off_verified": True}

    def _restoration_pass(self, *_args, **kwargs):
        checkpoint_path = kwargs.get("installation_checkpoint_path")
        self.assertIsNotNone(checkpoint_path)
        self.assertTrue(checkpoint_path.is_file())
        receipt = {
            "schema": smoke.RESTORE_SCHEMA, "result": "PASS",
            "installation_checkpoint_file": smoke._relative(checkpoint_path),
            "installation_checkpoint_sha256": smoke._sha256(checkpoint_path),
            "restored_profile_verified": True,
            "all_devices_radio_off_verified": True,
            "all_board_safe_off": {
                "all_off": True,
                "B": {"result": "PASS", "radio_off_verified": True,
                      "status": _source_status()},
            },
        }
        (self.directory / "restoration.json").write_text(
            json.dumps(receipt), encoding="utf-8")
        return receipt

    def test_target_profile_requires_exact_100ms_sync_longcode_marker(self) -> None:
        info = {
            "firmware": "sdr8266-rawburst", "version": "BANK32-0.1.2",
            "chip": "ESP8266EX", "flash_bytes": 4_194_304, "cpu_mhz": 80,
            "serial_baud": 115200, "serial_format": "8N1", "map_safe": True,
            "heap_free": 28000, "rx_pll_offset_units": 0,
            "rx_pll_offset_readback_available": False,
            "encoding": "CAP20-LSB20-S10", "raw32_capable": True,
            "raw32_encoding": "raw32-le-u32", "max_samples": 2048,
            "raw32_bank_capable": True, "raw32_bank_rows": 32,
            "raw32_bank_samples_per_row": 64, "raw32_bank_first_us": 1000,
            "raw32_bank_period_us": 100000, "raw32_bank_metadata_bytes": 640,
            "raw32_bank_time_sync": True,
            "raw32_bank_longcode_profile": True,
            "radio": "off",
        }
        smoke._validate_bank32_info(info, require_off=True)
        with self.assertRaisesRegex(RuntimeError, "BANK32-0.1.2"):
            smoke._validate_bank32_info(
                {**info, "raw32_bank_longcode_profile": False}, require_off=True)
        with self.assertRaisesRegex(RuntimeError, "radio=off"):
            smoke._validate_bank32_info({**info, "radio": "rx-idle"}, require_off=True)

    def test_source_off_receipt_needs_two_live_stopped_statuses_and_no_start(self) -> None:
        receipt = smoke._source_state_receipt(
            "COM72", self.identities["B"], _source_status(), _source_status(),
            self.plan["artifacts"]["source_off_B"])
        self.assertEqual(receipt["schema"], "sdr8266-raw32-source-state/1")
        self.assertEqual(receipt["condition"], "source-off")
        self.assertEqual(receipt["result"], "PASS")
        self.assertFalse(receipt["arm_command_attempted"])
        self.assertFalse(receipt["start_command_attempted"])
        self.assertIsNone(receipt["start_ack"])
        self.assertTrue(receipt["radio_off_verified"])
        self.assertFalse(receipt["tx_clock_readback"])

        invalid = smoke._source_state_receipt(
            "COM72", self.identities["B"], _source_status(),
            _source_status(radio="tx-active", gate_off=False),
            self.plan["artifacts"]["source_off_B"])
        self.assertEqual(invalid["result"], "FAIL")
        self.assertFalse(invalid["radio_off_verified"])

    def _run_patches(self, *, capture_side_effect=None,
                     prior_readback=None, profile_side_effect=None,
                     source_side_effect=None):
        prior = prior_readback or {
            "readback_bytes": 768, "readback_sha256": "B" * 64,
        }
        statuses = source_side_effect or _source_status()
        return (
            patch.object(smoke, "_validate_plan", return_value=(self.ports, self.identities)),
            patch.object(smoke, "_check_live_profiles",
                         side_effect=profile_side_effect or self._preflash_pass),
            patch.object(smoke, "_read_flash_hash", return_value=prior),
            patch.object(smoke, "_flash_image", return_value={"readback_sha256_check": "PASS"}),
            patch.object(smoke, "identify_bank32", return_value={"version": smoke.BANK32_VERSION}),
            patch.object(smoke, "capture_raw32_bank_port",
                         side_effect=capture_side_effect or self._capture_pass),
            patch.object(smoke, "operate_tx_fixture", return_value=statuses),
            patch.object(smoke, "validate_candidate_fingerprint"),
            patch.object(smoke, "_restore_after_attempt", side_effect=self._restoration_pass),
            patch.object(smoke, "_safe_all_off", return_value={"all_off": True}),
        )

    def test_success_is_source_off_once_and_restores_exact_receiver_image(self) -> None:
        events: list[str] = []

        def profiles(*_args):
            events.append("profiles")
            return self._preflash_pass()

        def readback(*_args):
            events.append("prior-readback")
            return {"readback_bytes": 768, "readback_sha256": "B" * 64}

        def flash(*_args):
            events.append("target-flash")
            return {"readback_sha256_check": "PASS"}

        def capture(*_args, **_kwargs):
            events.append("capture")
            return self._capture_pass()

        def restore(*args, **kwargs):
            events.append("restore")
            return self._restoration_pass(*args, **kwargs)

        with (
            patch.object(smoke, "_validate_plan", return_value=(self.ports, self.identities)),
            patch.object(smoke, "_check_live_profiles", side_effect=profiles),
            patch.object(smoke, "_read_flash_hash", side_effect=readback),
            patch.object(smoke, "_flash_image", side_effect=flash),
            patch.object(smoke, "identify_bank32", return_value={"version": smoke.BANK32_VERSION}),
            patch.object(smoke, "capture_raw32_bank_port", side_effect=capture) as capture_mock,
            patch.object(smoke, "operate_tx_fixture", return_value=_source_status()) as source_mock,
            patch.object(smoke, "validate_candidate_fingerprint"),
            patch.object(smoke, "_restore_after_attempt", side_effect=restore) as restore_mock,
            patch.object(smoke, "_safe_all_off", return_value={"all_off": True}),
        ):
            result = smoke.run_smoke(self.plan_path)

        self.assertEqual(result["result"], "PASS")
        self.assertEqual(events, ["profiles", "prior-readback", "target-flash", "capture", "restore"])
        self.assertEqual(result["source_state"]["result"], "PASS")
        self.assertFalse(result["source_state"]["start_command_attempted"])
        self.assertEqual(source_mock.call_count, 2)
        self.assertTrue(all(call.args[2] == "status" for call in source_mock.call_args_list))
        capture_mock.assert_called_once()
        restore_mock.assert_called_once()
        self.assertEqual(restore_mock.call_args.kwargs["installation_checkpoint_path"],
                         self.directory / "installation.json")

    def test_live_profile_failure_prevents_flash_and_safe_off_still_runs(self) -> None:
        def reject(*_args):
            raise RuntimeError("profile gate failed")

        with (
            patch.object(smoke, "_validate_plan", return_value=(self.ports, self.identities)),
            patch.object(smoke, "_check_live_profiles", side_effect=reject),
            patch.object(smoke, "_read_flash_hash") as readback,
            patch.object(smoke, "_flash_image") as flash,
            patch.object(smoke, "_restore_after_attempt") as restore,
            patch.object(smoke, "_safe_all_off", return_value={"all_off": True}) as safe_off,
        ):
            result = smoke.run_smoke(self.plan_path)

        self.assertEqual(result["result"], "FAIL")
        self.assertIn("profile gate failed", result["failure"]["message"])
        readback.assert_not_called()
        flash.assert_not_called()
        restore.assert_not_called()
        safe_off.assert_called_once()
        checkpoint = json.loads((self.directory / "installation.json").read_text())
        self.assertIs(checkpoint["target_flash_attempted"], False)

    def test_capture_exception_still_restores_target_and_keeps_source_attempts_false(self) -> None:
        def fail_capture(*_args, **_kwargs):
            raise RuntimeError("injected capture fault")

        patches = self._run_patches(capture_side_effect=fail_capture)
        for item in patches:
            item.start()
        try:
            result = smoke.run_smoke(self.plan_path)
        finally:
            for item in reversed(patches):
                item.stop()

        self.assertEqual(result["result"], "FAIL")
        self.assertIn("injected capture fault", result["failure"]["message"])
        self.assertEqual(result["restoration"]["result"], "PASS")
        self.assertEqual(result["source_state"]["result"], "PASS")
        self.assertFalse(result["source_state"]["start_command_attempted"])
        install = self.directory / "installation.json"
        restoration = json.loads((self.directory / "restoration.json").read_text())
        self.assertEqual(restoration["installation_checkpoint_sha256"], smoke._sha256(install))

    def test_failed_bank_off_attempt_does_not_skip_exact_restore_flash(self) -> None:
        install_path = self.directory / "installation.json"
        install_path.write_text(json.dumps({"target_flash_attempted": True}), encoding="utf-8")
        restoration_path = self.directory / "restoration.json"
        restored_info = {
            "firmware": "sdr8266-rawburst", "version": "0.1.5",
            "chip": "ESP8266EX", "flash_bytes": 4_194_304, "cpu_mhz": 160,
            "serial_baud": 460800, "channel": 0, "radio": "off",
            "rx_pll_offset_units": 0, "map_safe": True,
        }
        with (
            patch.object(smoke, "validate_candidate_fingerprint"),
            patch.object(smoke, "emergency_bank32_off",
                         side_effect=RuntimeError("OFF acknowledgement missing")) as off,
            patch.object(smoke, "_flash_image", return_value={
                "readback_sha256_check": "PASS"}) as restore_flash,
            patch.object(smoke, "identify_rawburst_port", return_value=restored_info),
            patch.object(smoke, "_safe_all_off", return_value={"all_off": True}),
        ):
            receipt = smoke._restore_after_attempt(
                self.plan, self.plan_path,
                {"target_flash_attempted": True}, restoration_path,
                installation_checkpoint_path=install_path,
                ports_override=self.ports)

        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(receipt["failures"][0]["phase"], "BANK32-OFF")
        off.assert_called_once()
        restore_flash.assert_called_once_with(
            "COM73", self.identities["C"], "dist/fake-restore.bin",
            "B" * 64, 768)

    def test_crash_restore_resolves_ports_from_frozen_identities(self) -> None:
        checkpoint_path = self.directory / "installation.json"
        checkpoint = {
            "schema": smoke.INSTALL_SCHEMA,
            "preregistration_sha256": smoke._sha256(self.plan_path),
            "ports": self.ports,
            "usb_identity_sha256_by_alias": self.identities,
            "restore_image_sha256": "B" * 64,
            "target_flash_attempted": True,
        }
        checkpoint_path.write_text(json.dumps(checkpoint), encoding="utf-8")
        output_path = self.directory / "restoration.json"
        current = {"A": "COM81", "B": "COM82", "C": "COM83"}
        with (
            patch.object(smoke, "_validate_plan", return_value=(self.ports, self.identities)),
            patch.object(smoke, "_resolve_current_ports", return_value=current) as resolve,
            patch.object(smoke, "operate_tx_fixture", return_value={
                "radio_off_verified": True, "shutdown_checks_passed": True}),
            patch.object(smoke, "_restore_after_attempt", return_value={"result": "PASS"}) as restore,
        ):
            receipt = smoke._restore_only(
                self.plan_path, checkpoint_path, output_path)

        self.assertEqual(receipt["result"], "PASS")
        resolve.assert_called_once_with(self.identities)
        self.assertEqual(restore.call_args.kwargs["ports_override"], current)


if __name__ == "__main__":
    unittest.main()
