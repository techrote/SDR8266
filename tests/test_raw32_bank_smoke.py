"""Fault-injection tests for the one-shot Board C RAW32 bank smoke."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "python"))

import run_raw32_bank_smoke as smoke  # noqa: E402


class BankSmokeRunnerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="raw32-bank-smoke-", dir=ROOT)
        self.directory = Path(self.temp.name)
        self.plan_path = self.directory / "preregistration.json"
        self.outputs = {
            "installation_checkpoint": smoke._relative(self.directory / "installation.json"),
            "capture_payload": smoke._relative(self.directory / "capture" / "bank.raw32"),
            "run_receipt": smoke._relative(self.directory / "run.json"),
            "restoration_receipt": smoke._relative(self.directory / "restoration.json"),
        }
        self.ports = {"A": "COM71", "B": "COM72", "C": "COM73"}
        self.identities = {alias: (alias * 64)[:64] for alias in "ABC"}
        self.plan = {
            "schema": smoke.PLAN_SCHEMA,
            "result": "NOT-RUN",
            "ports": self.ports,
            "usb_identity_sha256_by_alias": self.identities,
            "outputs": self.outputs,
            "artifacts": {
                "bank_target": {
                    "image_file": "dist/fake-bank.bin",
                    "image_sha256": "A" * 64,
                    "image_bytes": 512,
                },
                "restore_C": {
                    "image_file": "dist/fake-restore.bin",
                    "image_sha256": "B" * 64,
                    "image_bytes": 768,
                },
            },
        }
        self.plan_path.write_text(json.dumps(self.plan), encoding="utf-8")

    def tearDown(self) -> None:
        self.temp.cleanup()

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
            "schema": smoke.RESTORE_SCHEMA,
            "result": "PASS",
            "installation_checkpoint_file": smoke._relative(checkpoint_path),
            "installation_checkpoint_sha256": smoke._sha256(checkpoint_path),
            "restored_profile_verified": True,
            "all_devices_radio_off_verified": True,
            "all_board_safe_off": {"all_off": True},
        }
        output_path = self.directory / "restoration.json"
        output_path.write_text(json.dumps(receipt), encoding="utf-8")
        return receipt

    def test_cli_summary_reports_restoration_safe_off_even_when_capture_failed(self) -> None:
        self.assertTrue(smoke._summary_radio_off_verified({
            "result": "FAIL",
            "restoration": {
                "result": "PASS",
                "all_devices_radio_off_verified": True,
                "all_board_safe_off": {"all_off": True},
            },
        }))
        self.assertFalse(smoke._summary_radio_off_verified({
            "result": "FAIL",
            "restoration": {
                "result": "FAIL",
                "all_devices_radio_off_verified": True,
                "all_board_safe_off": {"all_off": False},
            },
        }))
        self.assertFalse(smoke._summary_radio_off_verified({
            "result": "FAIL",
            "restoration": {
                "result": "FAIL",
                "all_devices_radio_off_verified": True,
                "all_board_safe_off": None,
            },
        }))
        self.assertTrue(smoke._summary_radio_off_verified({
            "result": "FAIL",
            "final_all_board_safe_off": {"all_off": True},
        }))

    def _run_patches(self, *, profile_side_effect=None, capture_side_effect=None,
                     prior_readback=None, restore_side_effect=None):
        capture = capture_side_effect or self._capture_pass
        restore = restore_side_effect or self._restoration_pass
        prior = prior_readback or {
            "readback_bytes": 768,
            "readback_sha256": "B" * 64,
        }
        return (
            patch.object(smoke, "_validate_plan", return_value=(self.ports, self.identities)),
            patch.object(smoke, "_check_live_profiles", side_effect=profile_side_effect or self._preflash_pass),
            patch.object(smoke, "_read_flash_hash", return_value=prior),
            patch.object(smoke, "_flash_image", return_value={"readback_sha256_check": "PASS"}),
            patch.object(smoke, "identify_bank32", return_value={"version": smoke.BANK32_VERSION}),
            patch.object(smoke, "capture_raw32_bank_port", side_effect=capture),
            patch.object(smoke, "_restore_after_attempt", side_effect=restore),
            patch.object(smoke, "_safe_all_off", return_value={"all_off": True}),
        )

    def test_flash_waits_for_safe_profiles_and_exact_prior_image(self) -> None:
        events: list[str] = []

        def profiles(*_args):
            events.append("profiles")
            return self._preflash_pass()

        def readback(*_args):
            events.append("prior-readback")
            return {"readback_bytes": 768, "readback_sha256": "B" * 64}

        def flash(*_args):
            events.append("flash")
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
            patch.object(smoke, "_restore_after_attempt", side_effect=restore) as restore_mock,
            patch.object(smoke, "_safe_all_off", return_value={"all_off": True}),
            patch.object(smoke, "operate_tx_fixture") as source_mock,
        ):
            result = smoke.run_smoke(self.plan_path)

        self.assertEqual(result["result"], "PASS")
        self.assertEqual(events, ["profiles", "prior-readback", "flash", "capture", "restore"])
        capture_mock.assert_called_once()
        restore_mock.assert_called_once()
        self.assertEqual(restore_mock.call_args.kwargs["installation_checkpoint_path"],
                         self.directory / "installation.json")
        source_mock.assert_not_called()

    def test_profile_failure_prevents_flash_and_still_runs_safe_off(self) -> None:
        def reject_profiles(*_args):
            raise RuntimeError("profile gate failed")

        with (
            patch.object(smoke, "_validate_plan", return_value=(self.ports, self.identities)),
            patch.object(smoke, "_check_live_profiles", side_effect=reject_profiles),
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

    def test_prior_image_mismatch_prevents_flash(self) -> None:
        with (
            patch.object(smoke, "_validate_plan", return_value=(self.ports, self.identities)),
            patch.object(smoke, "_check_live_profiles", return_value=self._preflash_pass()),
            patch.object(smoke, "_read_flash_hash", return_value={
                "readback_bytes": 768, "readback_sha256": "C" * 64}),
            patch.object(smoke, "_flash_image") as flash,
            patch.object(smoke, "_restore_after_attempt") as restore,
            patch.object(smoke, "_safe_all_off", return_value={"all_off": True}),
        ):
            result = smoke.run_smoke(self.plan_path)

        self.assertEqual(result["result"], "FAIL")
        self.assertIn("current app-image readback", result["failure"]["message"])
        flash.assert_not_called()
        restore.assert_not_called()

    def test_capture_failure_restores_and_checkpoint_hash_stays_bound(self) -> None:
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
        installation = self.directory / "installation.json"
        restoration = json.loads((self.directory / "restoration.json").read_text())
        self.assertEqual(restoration["installation_checkpoint_sha256"], smoke._sha256(installation))

    def test_keyboard_interrupt_after_flash_still_restores(self) -> None:
        def interrupt_capture(*_args, **_kwargs):
            raise KeyboardInterrupt

        values = self._run_patches(capture_side_effect=interrupt_capture)
        with values[0], values[1], values[2], values[3], values[4], values[5], values[6], values[7]:
            result = smoke.run_smoke(self.plan_path)

        self.assertEqual(result["result"], "FAIL")
        self.assertTrue(result["interrupted"])
        self.assertEqual(result["restoration"]["result"], "PASS")

    def test_unexpected_restore_exception_still_attempts_final_safe_off(self) -> None:
        def fail_restore(*_args, **_kwargs):
            raise RuntimeError("injected executor restore fault")

        patches = self._run_patches(restore_side_effect=fail_restore)
        for item in patches:
            item.start()
        try:
            result = smoke.run_smoke(self.plan_path)
        finally:
            for item in reversed(patches):
                item.stop()

        self.assertEqual(result["result"], "FAIL")
        self.assertIn("injected executor restore fault",
                      result["restoration"]["failures"][-1]["message"])
        self.assertTrue(result["restoration"]["all_board_safe_off"]["all_off"])
        restoration = json.loads((self.directory / "restoration.json").read_text())
        self.assertEqual(restoration["phase"], "COMPLETE")

    def test_restore_only_reidentifies_current_fingerprints_without_live_gates(self) -> None:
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
        hardware_ids = {alias: f"USB bridge {alias}" for alias in "ABC"}
        identity_map = {alias: smoke.hardware_id_fingerprint(hardware_ids[alias])
                        for alias in "ABC"}
        self.identities = identity_map
        self.plan["usb_identity_sha256_by_alias"] = identity_map
        self.plan_path.write_text(json.dumps(self.plan), encoding="utf-8")
        checkpoint["preregistration_sha256"] = smoke._sha256(self.plan_path)
        checkpoint["usb_identity_sha256_by_alias"] = identity_map
        checkpoint_path.write_text(json.dumps(checkpoint), encoding="utf-8")
        moved = {"A": "COM81", "B": "COM82", "C": "COM83"}
        candidates = [
            {"port": moved[alias], "hardware_id": hardware_ids[alias]}
            for alias in "ABC"
        ] + [{"port": "COM99", "hardware_id": "unrelated bridge"}]

        def restored(*_args, **kwargs):
            self.assertEqual(kwargs["ports_override"], moved)
            self.assertEqual(kwargs["installation_checkpoint_path"], checkpoint_path)
            return {"result": "PASS", "phase": "COMPLETE"}

        with (
            patch.object(smoke, "_validate_plan", return_value=(self.ports, identity_map)) as validate,
            patch.object(smoke, "candidates", return_value=candidates),
            patch.object(smoke, "validate_candidate_fingerprint"),
            patch.object(smoke, "operate_tx_fixture", return_value={
                "result": "PASS", "radio_off_verified": True,
                "shutdown_checks_passed": True}),
            patch.object(smoke, "_restore_after_attempt", side_effect=restored),
        ):
            result = smoke._restore_only(
                self.plan_path, checkpoint_path, self.directory / "restoration.json")

        self.assertEqual(result["result"], "PASS")
        validate.assert_called_once_with(self.plan_path, self.plan, live=False)

    def test_restore_only_rejects_missing_or_duplicate_identity_before_restore(self) -> None:
        hardware_ids = {alias: f"Recovery bridge {alias}" for alias in "ABC"}
        self.identities = {alias: smoke.hardware_id_fingerprint(hardware_ids[alias])
                           for alias in "ABC"}
        self.plan["usb_identity_sha256_by_alias"] = self.identities
        self.plan_path.write_text(json.dumps(self.plan), encoding="utf-8")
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
        base = [{"port": f"COM{number}", "hardware_id": hardware_ids[alias]}
                for alias, number in zip("ABC", (91, 92, 93))]
        with (
            patch.object(smoke, "_validate_plan", return_value=(self.ports, self.identities)),
            patch.object(smoke, "candidates", return_value=base[:2]),
            patch.object(smoke, "validate_candidate_fingerprint"),
            patch.object(smoke, "_restore_after_attempt") as restore,
        ):
            with self.assertRaisesRegex(RuntimeError, "C: missing"):
                smoke._restore_only(
                    self.plan_path, checkpoint_path, self.directory / "restoration.json")
        restore.assert_not_called()

        # A duplicated fingerprint is rejected before any board command is sent.
        duplicate = base + [{"port": "COM94", "hardware_id": base[2]["hardware_id"]}]
        with (
            patch.object(smoke, "_validate_plan", return_value=(self.ports, self.identities)),
            patch.object(smoke, "candidates", return_value=duplicate),
            patch.object(smoke, "validate_candidate_fingerprint"),
            patch.object(smoke, "_restore_after_attempt") as restore,
            patch.object(smoke, "operate_tx_fixture") as source,
        ):
            with self.assertRaisesRegex(RuntimeError, "C: duplicated"):
                smoke._restore_only(
                    self.plan_path, checkpoint_path, self.directory / "restoration.json")
        restore.assert_not_called()
        source.assert_not_called()

    def test_safe_off_remaps_ports_and_attempts_unique_boards_when_one_is_missing(self) -> None:
        hardware_ids = {alias: f"Safe-off bridge {alias}" for alias in "ABC"}
        identities = {alias: smoke.hardware_id_fingerprint(hardware_ids[alias])
                      for alias in "ABC"}
        current = [
            {"port": "COM101", "hardware_id": hardware_ids["A"]},
            {"port": "COM102", "hardware_id": hardware_ids["B"]},
            {"port": "COM199", "hardware_id": "unassigned bridge"},
        ]
        source_status = {
            "result": "PASS", "radio_off_verified": True,
            "shutdown_checks_passed": True,
            "firmware": {
                "radio": "off", "tone_gate_off_readback": True,
                "tx_clock_readback": False, "wifi_off_readback": True,
            },
        }
        with (
            patch.object(smoke, "candidates", return_value=current),
            patch.object(smoke, "validate_candidate_fingerprint") as fingerprint,
            patch.object(smoke, "emergency_rawburst_off", return_value={
                "radio_off_verified": True, "firmware": {"radio": "off"},
            }) as receiver_off,
            patch.object(smoke, "operate_tx_fixture", return_value=source_status) as source,
            patch.object(smoke, "emergency_bank32_off") as bank_off,
        ):
            states = smoke._safe_all_off(self.ports, identities)

        self.assertFalse(states["all_off"])
        self.assertEqual(states["A"]["result"], "PASS")
        self.assertEqual(states["A"]["port"], "COM101")
        self.assertIn("unique", states["C"]["error"])
        receiver_off.assert_called_once_with("COM101", 115200)
        source.assert_called_once_with("COM102", "Board B", "status")
        bank_off.assert_not_called()
        self.assertEqual(
            [(call.args[0], call.args[1]) for call in fingerprint.call_args_list],
            [("COM101", identities["A"]), ("COM102", identities["B"])],
        )

    def test_normal_restoration_resolves_new_com_locators_by_fingerprint(self) -> None:
        hardware_ids = {alias: f"Restoration bridge {alias}" for alias in "ABC"}
        identities = {alias: smoke.hardware_id_fingerprint(hardware_ids[alias])
                      for alias in "ABC"}
        self.plan["usb_identity_sha256_by_alias"] = identities
        self.plan["artifacts"]["restore_C"] = {
            "image_file": "dist/fake-restore.bin",
            "image_sha256": "B" * 64,
            "image_bytes": 768,
        }
        self.plan_path.write_text(json.dumps(self.plan), encoding="utf-8")
        checkpoint_path = self.directory / "installation.json"
        checkpoint_path.write_text("{}\n", encoding="utf-8")
        output_path = self.directory / "restoration.json"
        moved = {"A": "COM111", "B": "COM112", "C": "COM113"}
        current = [
            {"port": moved[alias], "hardware_id": hardware_ids[alias]}
            for alias in "ABC"
        ]
        restored_info = {
            "firmware": "sdr8266-rawburst", "version": "0.1.5",
            "chip": "ESP8266EX", "flash_bytes": 4_194_304, "cpu_mhz": 160,
            "serial_baud": 460800, "radio": "off", "channel": 0,
            "rx_pll_offset_units": 0, "map_safe": True,
        }
        with (
            patch.object(smoke, "candidates", return_value=current),
            patch.object(smoke, "validate_candidate_fingerprint") as fingerprint,
            patch.object(smoke, "emergency_bank32_off", return_value={
                "radio_off_verified": True, "firmware": {"radio": "off"},
            }) as bank_off,
            patch.object(smoke, "_flash_image", return_value={
                "readback_sha256_check": "PASS",
            }) as flash,
            patch.object(smoke, "identify_rawburst_port", return_value=restored_info),
            patch.object(smoke, "_safe_all_off", return_value={"all_off": True}),
        ):
            result = smoke._restore_after_attempt(
                self.plan, self.plan_path,
                {"target_flash_attempted": True}, output_path,
                installation_checkpoint_path=checkpoint_path,
            )

        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["ports_at_recovery"], moved)
        bank_off.assert_called_once_with("COM113", identities["C"])
        flash.assert_called_once_with(
            "COM113", identities["C"], "dist/fake-restore.bin", "B" * 64, 768)
        self.assertIn(("COM113", identities["C"]),
                      [(call.args[0], call.args[1])
                       for call in fingerprint.call_args_list])

    def test_bank32_off_uses_only_off_and_info_with_fingerprint_gate(self) -> None:
        info = {
            "firmware": "sdr8266-rawburst", "version": smoke.BANK32_VERSION,
            "chip": "ESP8266EX", "flash_bytes": 4_194_304, "cpu_mhz": 80,
            "serial_baud": 115200, "serial_format": "8N1", "map_safe": True,
            "rx_pll_offset_units": 0, "rx_pll_offset_readback_available": False,
            "encoding": "CAP20-LSB20-S10", "raw32_capable": True,
            "raw32_encoding": "raw32-le-u32", "max_samples": 2048,
            "raw32_bank_capable": True, "raw32_bank_rows": 32,
            "raw32_bank_samples_per_row": 64, "raw32_bank_first_us": 1000,
            "raw32_bank_period_us": 2200, "heap_free": 4096,
            "radio": "off",
        }

        class FakeSerial:
            def __init__(self):
                self.writes: list[bytes] = []

            def __enter__(self):
                return self

            def __exit__(self, *_exc):
                return False

            def write(self, payload):
                self.writes.append(payload)
                return len(payload)

            def flush(self):
                return None

        fake = FakeSerial()
        with (
            patch.object(smoke, "validate_candidate_fingerprint"),
            patch.object(smoke, "_connect", return_value=fake),
            patch.object(smoke, "_request_rawburst_info", side_effect=[info, {**info, "radio": "off"}]),
            patch.object(smoke, "_read_line", return_value=b"OFF ok"),
            patch.object(smoke, "_parse_info", return_value={**info, "radio": "off"}),
        ):
            result = smoke.emergency_bank32_off("COM73", self.identities["C"])

        self.assertTrue(result["radio_off_verified"])
        self.assertEqual(fake.writes, [b"\n", b"OFF\n", b"INFO?\n"])

    def test_esptool_write_and_readback_are_injected_without_hardware(self) -> None:
        image = self.directory / "candidate.bin"
        image_bytes = bytes(range(128))
        image.write_bytes(image_bytes)
        digest = hashlib.sha256(image_bytes).hexdigest().upper()
        invocations: list[list[str]] = []

        def fake_run(command, **_kwargs):
            invocations.append(list(command))
            if "read_flash" in command:
                Path(command[-1]).write_bytes(image_bytes)
            return SimpleNamespace(returncode=0, stdout="", stderr="")

        relative = smoke._relative(image)
        with (
            patch.object(smoke, "validate_candidate_fingerprint"),
            patch.object(smoke.subprocess, "run", side_effect=fake_run),
        ):
            result = smoke._flash_image("COM73", self.identities["C"], relative,
                                        digest, len(image_bytes))

        self.assertEqual(result["readback_sha256_check"], "PASS")
        self.assertEqual(len(invocations), 2)
        self.assertIn("write_flash", invocations[0])
        self.assertIn("--verify", invocations[0])
        self.assertIn("read_flash", invocations[1])
        self.assertEqual(invocations[0][invocations[0].index("--port") + 1], "COM73")


if __name__ == "__main__":
    unittest.main()
