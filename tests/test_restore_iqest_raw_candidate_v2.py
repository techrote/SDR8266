from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools import restore_iqest_raw_candidate_v2 as restore_tool


def _device(firmware: str, version: str, cpu_mhz: int, baud: int) -> dict[str, object]:
    return {
        "status_result": "PASS",
        "radio_off_verified": True,
        "firmware_status": {
            "firmware": firmware,
            "version": version,
            "cpu_mhz": cpu_mhz,
            "serial_baud": baud,
            "chip": "ESP8266EX",
            "flash_bytes": 4 * 1024 * 1024,
            "radio": "off",
        },
    }


def _restored_info() -> dict[str, object]:
    return {
        "firmware": "sdr8266-rawburst",
        "version": "0.1.5",
        "chip": "ESP8266EX",
        "flash_bytes": 4 * 1024 * 1024,
        "cpu_mhz": 160,
        "serial_baud": 460800,
        "radio": "off",
        "map_safe": True,
        "rx_pll_offset_units": 0,
    }


def _source_off(_baseline: dict[str, object]) -> dict[str, object]:
    return {"schema": "sdr8266-iqest-rawreg-restore-source-off-check-v1",
            "result": "PASS", "ports_by_board": {}}


class RestoreIqestRawCandidateTests(unittest.TestCase):
    def make_inputs(self, directory: Path, *, candidate_environment: str = "rxrawreg160accept",
                    candidate_version: str = "0.2.2-rawreg") -> tuple[
                        Path, Path, Path, Path, Path, Path, Path, bytes, bytes, Path
                    ]:
        restore_bytes = b"R" * restore_tool.RESTORE_BYTES
        restore_image = directory / "rawburst.bin"
        restore_image.write_bytes(restore_bytes)
        restore_sha = hashlib.sha256(restore_bytes).hexdigest().upper()
        restore_build = directory / "restore-build.json"
        restore_build.write_text(json.dumps({
            "result": "PASS",
            "specimen": "rx-rawburst-460800-0.1.5",
            "bytes": len(restore_bytes),
            "sha256": restore_sha,
        }), encoding="utf-8")

        candidate_bytes = b"C" * 8192
        candidate_sha = hashlib.sha256(candidate_bytes).hexdigest().upper()
        candidate_build = directory / "candidate-build.json"
        candidate_build.write_text(json.dumps({
            "schema": "sdr8266-iqest-raw-register-build-v1",
            "result": "PASS",
            "environment": candidate_environment,
            "cpu_mhz": 160,
            "firmware_version": candidate_version,
            **({"serial_baud": 460800} if candidate_version == "0.2.3-rawreg" else {}),
            "image": {"bytes": len(candidate_bytes), "sha256": candidate_sha},
        }), encoding="utf-8")

        identity = directory / "identity.json"
        baseline_devices = {
            "Board A": _device("sdr8266-rawburst", "0.1.3", 80, 115200),
            "Board B": _device("sdr8266-tx-fixed-2412", "0.1.18", 80, 115200),
            "Board C": _device("sdr8266-rawburst", "0.1.5", 160, 460800),
        }
        baseline_devices["Board B"]["firmware_status"]["tx_window_ms"] = 0
        baseline_devices["Board B"]["firmware_status"].update({
            "shutdown_checks_passed": True,
            "tone_gate_off_readback": True,
            "pbus_teardown_ok": True,
            "manual_mode_off_readback": True,
            "wifi_off_readback": True,
            "tx_clock_disable_issued": True,
            "tx_clock_readback": False,
        })
        identity.write_text(json.dumps({
            "schema": restore_tool.PREFLIGHT_SCHEMA,
            "result": "PASS",
            "ports_by_board": {"Board A": "COM21", "Board B": "COM12", "Board C": "COM24"},
            "devices_by_board": baseline_devices,
        }), encoding="utf-8")

        status_by_board = {
            "Board A": _device("sdr8266-rawburst", "0.1.3", 80, 115200)["firmware_status"],
            "Board B": _device("sdr8266-tx-fixed-2412", "0.1.18", 80, 115200)["firmware_status"],
            "Board C": _device(
                "sdr8266-rx-iqest", candidate_version, 160,
                460800 if candidate_version == "0.2.3-rawreg" else 115200,
            )["firmware_status"],
        }
        status_by_board["Board B"]["tx_window_ms"] = 0
        for board, status in status_by_board.items():
            if board != "Board C" or candidate_version != "0.2.3-rawreg":
                status.pop("serial_baud", None)
        candidate_preflight = directory / "candidate-role-preflight.json"
        candidate_preflight.write_text(json.dumps({
            "schema": restore_tool.ROLE_PREFLIGHT_SCHEMA,
            "result": "PASS",
            "completed_utc": datetime.now(timezone.utc).isoformat(),
            "ports_by_board": {"Board A": "COM21", "Board B": "COM12", "Board C": "COM24"},
            "serial_ports_opened": ["COM21", "COM12", "COM24"],
            "s3_endpoints_opened": False,
            "devices_by_board": {
                board: {
                    "radio_off_verified": True,
                    "firmware_status": status,
                    "port_locator": {"Board A": "COM21", "Board B": "COM12",
                                     "Board C": "COM24"}[board],
                    **({"gate_response": "TG 0 0 0 0"} if board == "Board B" else {}),
                }
                for board, status in status_by_board.items()
            },
        }), encoding="utf-8")

        flash = directory / "candidate-flash.json"
        flash.write_text(json.dumps({
            "schema": restore_tool.FLASH_SCHEMA,
            "result": "PASS",
            "port": "COM24",
            "board": "Board C/right Wemos D1 mini",
            "firmware_version": candidate_version,
            "cpu_mhz": 160,
            **({"serial_baud": 460800} if candidate_version == "0.2.3-rawreg" else {}),
            "flash_bytes": 4 * 1024 * 1024,
            "preflight_result": "PASS",
            "preflight_radio_off": True,
            "readback_result": "PASS",
            "image_sha256": candidate_sha,
            "image_bytes": len(candidate_bytes),
            "readback_sha256": candidate_sha,
            "identity_preflight_sha256": hashlib.sha256(identity.read_bytes()).hexdigest().upper(),
            "build_receipt_sha256": hashlib.sha256(candidate_build.read_bytes()).hexdigest().upper(),
        }), encoding="utf-8")
        rom_identity = directory / "rom-identity.json"
        rom_identity.write_text(json.dumps({
            "schema": restore_tool.ROM_IDENTITY_SCHEMA,
            "result": "PASS",
            "board": "Board C/right Wemos D1 mini",
            "port": "COM24",
            "chip_family": "ESP8266EX",
            "live_board_c_status_result": "PASS",
            "identity_preflight_sha256": hashlib.sha256(identity.read_bytes()).hexdigest().upper(),
            "rom_chip_id_sha256": hashlib.sha256(b"abcdef").hexdigest().upper(),
            "completed_utc": datetime.now(timezone.utc).isoformat(),
        }), encoding="utf-8")
        return (restore_image, restore_build, candidate_build, identity, flash,
                candidate_preflight, directory / "restore.json", restore_bytes, candidate_bytes,
                rom_identity)

    def restore_recovery(self, args: tuple[Path, Path, Path, Path, Path, Path, Path, bytes, bytes, Path],
                         *, runner: object, status_reader: object,
                         source_off_reader: object = _source_off,
                         esptool_version: str = "4.14.0") -> dict[str, object]:
        image, restore_build, candidate_build, identity, flash, _candidate_preflight, output, _restore_bytes, _candidate_bytes, rom_identity = args
        def runner_with_rom_identity(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
            if command[-1:] == ["chip_id"]:
                return subprocess.CompletedProcess(
                    command, 0, "Chip is ESP8266EX\nChip ID: 0xABCDEF\n", "",
                )
            return runner(command, **kwargs)
        with patch.object(restore_tool, "RESTORE_SHA256", hashlib.sha256(image.read_bytes()).hexdigest().upper()):
            return restore_tool.restore_candidate(
                "COM24", image, restore_build, candidate_build, identity, flash,
                None, rom_identity, output,
                runner=runner_with_rom_identity, status_reader=status_reader,
                source_off_reader=source_off_reader, recovery_mode=True,
                esptool_version=esptool_version,
            )

    def restore(self, args: tuple[Path, Path, Path, Path, Path, Path, Path, bytes, bytes, Path],
                *, runner: object, status_reader: object, esptool_version: str = "4.14.0",
                rom_chip_id: str = "ABCDEF") -> dict[str, object]:
        image, restore_build, candidate_build, identity, flash, candidate_preflight, output, _restore_bytes, _candidate_bytes, rom_identity = args
        def runner_with_rom_identity(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
            if command[-1:] == ["chip_id"]:
                return subprocess.CompletedProcess(
                    command, 0, f"Chip is ESP8266EX\nChip ID: 0x{rom_chip_id}\n", "",
                )
            return runner(command, **kwargs)
        with patch.object(restore_tool, "RESTORE_SHA256", hashlib.sha256(image.read_bytes()).hexdigest().upper()):
            return restore_tool.restore_candidate(
                "COM24", image, restore_build, candidate_build, identity, flash,
                candidate_preflight, rom_identity, output,
                runner=runner_with_rom_identity, status_reader=status_reader,
                source_off_reader=_source_off,
                esptool_version=esptool_version,
            )

    def test_restore_readback_and_radio_off_status_are_saved(self) -> None:
        with tempfile.TemporaryDirectory(dir=restore_tool.EVIDENCE_DIR) as temp:
            args = self.make_inputs(Path(temp))
            commands: list[list[str]] = []
            status_calls: list[tuple[str, int]] = []

            def fake_runner(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                commands.append(command)
                if "read_flash" in command:
                    Path(command[-1]).write_bytes(args[7])
                return subprocess.CompletedProcess(command, 0, "ok", "")

            def fake_status(port: str, baud: int) -> dict[str, object]:
                status_calls.append((port, baud))
                return _restored_info()

            receipt = self.restore(args, runner=fake_runner, status_reader=fake_status)
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["readback_result"], "PASS")
            self.assertTrue(receipt["radio_off_verified"])
            self.assertEqual(status_calls, [("COM24", 460800)])
            self.assertEqual(len(commands), 3)
            saved = json.loads(args[6].read_text(encoding="utf-8"))
            self.assertEqual(saved["candidate_build_receipt_sha256"],
                             hashlib.sha256(args[2].read_bytes()).hexdigest().upper())
            self.assertEqual(saved["candidate_role_preflight_sha256"],
                             hashlib.sha256(args[5].read_bytes()).hexdigest().upper())
            saved_text = json.dumps(saved)
            self.assertNotIn("Chip ID: 0xABCDEF", saved_text)
            self.assertNotIn("MAC:", saved_text)

    def test_restore_rom_mismatch_stops_before_image_or_flash_write(self) -> None:
        with tempfile.TemporaryDirectory(dir=restore_tool.EVIDENCE_DIR) as temp:
            args = self.make_inputs(Path(temp))
            commands: list[list[str]] = []

            def runner(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                commands.append(command)
                return subprocess.CompletedProcess(command, 0, "ok", "")

            receipt = self.restore(
                args, runner=runner, status_reader=lambda _port, _baud: _restored_info(),
                rom_chip_id="ABCDEF0",
            )
            self.assertEqual(receipt["result"], "INCONCLUSIVE")
            self.assertEqual(receipt["rom_identity_match"], "FAIL")
            self.assertEqual(commands, [])
            self.assertEqual(receipt["commands"][0]["step"], "rom_identity_chip_id")
            self.assertEqual(receipt["write_flash_result"], "NOT-RUN")

    def test_restore_requires_fresh_all_off_candidate_role_preflight(self) -> None:
        with tempfile.TemporaryDirectory(dir=restore_tool.EVIDENCE_DIR) as temp:
            args = self.make_inputs(Path(temp))
            current = json.loads(args[5].read_text(encoding="utf-8"))
            current["devices_by_board"]["Board B"]["radio_off_verified"] = False
            args[5].write_text(json.dumps(current), encoding="utf-8")
            calls: list[list[str]] = []

            def should_not_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                calls.append(command)
                return subprocess.CompletedProcess(command, 0, "", "")

            with patch.object(restore_tool, "RESTORE_SHA256", hashlib.sha256(args[0].read_bytes()).hexdigest().upper()):
                with self.assertRaisesRegex(ValueError, "Board B lacks"):
                    restore_tool.restore_candidate(
                        "COM24", args[0], args[1], args[2], args[3], args[4], args[5], args[9], args[6],
                        runner=should_not_run, esptool_version="4.14.0",
                    )
            self.assertEqual(calls, [])
            self.assertFalse(args[6].exists())

    def test_restore_rejects_stale_candidate_role_preflight(self) -> None:
        with tempfile.TemporaryDirectory(dir=restore_tool.EVIDENCE_DIR) as temp:
            args = self.make_inputs(Path(temp))
            current = json.loads(args[5].read_text(encoding="utf-8"))
            current["completed_utc"] = "2020-01-01T00:00:00+00:00"
            args[5].write_text(json.dumps(current), encoding="utf-8")
            restore_sha = hashlib.sha256(args[0].read_bytes()).hexdigest().upper()
            with patch.object(restore_tool, "RESTORE_SHA256", restore_sha):
                with self.assertRaisesRegex(ValueError, "older than ten minutes"):
                    restore_tool.validate_inputs(
                        "COM24", args[0], args[1], args[2], args[3], args[4], args[6], args[5], args[9],
                    )

    def test_restore_input_validation_accepts_pinned_rawreg_profiles(self) -> None:
        for environment, version in (
            ("rxrawreg160", "0.2.0-rawreg"),
            ("rxrawreg160timing", "0.2.1-rawreg"),
            ("rxrawreg160accept", "0.2.2-rawreg"),
            ("rxrawreg160diag460800", "0.2.3-rawreg"),
        ):
            with self.subTest(environment=environment), tempfile.TemporaryDirectory(
                    dir=restore_tool.EVIDENCE_DIR) as temp:
                args = self.make_inputs(
                    Path(temp), candidate_environment=environment,
                    candidate_version=version,
                )
                restore_sha = hashlib.sha256(args[0].read_bytes()).hexdigest().upper()
                with patch.object(restore_tool, "RESTORE_SHA256", restore_sha):
                    restore_tool.validate_inputs(
                        "COM24", args[0], args[1], args[2], args[3], args[4], args[6], args[5], args[9],
                    )

    def test_restore_baseline_uses_identity_shutdown_fields_not_gate_echo(self) -> None:
        with tempfile.TemporaryDirectory(dir=restore_tool.EVIDENCE_DIR) as temp:
            args = self.make_inputs(Path(temp))
            baseline = json.loads(args[3].read_text(encoding="utf-8"))
            board_b = baseline["devices_by_board"]["Board B"]
            self.assertNotIn("gate_response", board_b)
            self.assertTrue(restore_tool._safe_shutdown(board_b["firmware_status"]))

            board_b["firmware_status"]["tone_gate_off_readback"] = False
            args[3].write_text(json.dumps(baseline), encoding="utf-8")
            restore_sha = hashlib.sha256(args[0].read_bytes()).hexdigest().upper()
            with patch.object(restore_tool, "RESTORE_SHA256", restore_sha):
                with self.assertRaisesRegex(ValueError, "pinned TX 0.1.18/gate-off profile"):
                    restore_tool.validate_inputs(
                        "COM24", args[0], args[1], args[2], args[3], args[4],
                        args[6], args[5], args[9],
                    )

    def test_restore_validator_accepts_actual_r5_preflight_v1_schema(self) -> None:
        actual = ROOT / "evidence/physical/iqest-source-association-001/preflight-before-c-restore-20261204T232145Z.json"
        actual_completed = json.loads(actual.read_text(encoding="utf-8"))["completed_utc"]
        actual_timestamp = datetime.fromisoformat(actual_completed.replace("Z", "+00:00"))
        checked = restore_tool._validate_candidate_role_preflight(
            actual, "COM24", "0.2.1-rawreg", now=actual_timestamp,
        )
        self.assertEqual(checked["devices_by_board"]["Board B"]["gate_response"], "TG 0 0 0 0")

    def test_restore_rejects_present_but_wrong_query_baud(self) -> None:
        with tempfile.TemporaryDirectory(dir=restore_tool.EVIDENCE_DIR) as temp:
            args = self.make_inputs(Path(temp))
            current = json.loads(args[5].read_text(encoding="utf-8"))
            current["devices_by_board"]["Board C"]["firmware_status"]["serial_baud"] = 460800
            args[5].write_text(json.dumps(current), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "candidate-session identity"):
                restore_tool._validate_candidate_role_preflight(
                    args[5], "COM24", "0.2.2-rawreg",
                )

    def test_restore_rejects_candidate_role_port_locator_mismatch(self) -> None:
        with tempfile.TemporaryDirectory(dir=restore_tool.EVIDENCE_DIR) as temp:
            args = self.make_inputs(Path(temp))
            current = json.loads(args[5].read_text(encoding="utf-8"))
            current["devices_by_board"]["Board C"]["port_locator"] = "COM21"
            args[5].write_text(json.dumps(current), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "port locators"):
                restore_tool._validate_candidate_role_preflight(
                    args[5], "COM24", "0.2.2-rawreg",
                )

    def test_restore_rejects_boolean_tx_window(self) -> None:
        with tempfile.TemporaryDirectory(dir=restore_tool.EVIDENCE_DIR) as temp:
            args = self.make_inputs(Path(temp))
            current = json.loads(args[5].read_text(encoding="utf-8"))
            current["devices_by_board"]["Board B"]["firmware_status"]["tx_window_ms"] = False
            args[5].write_text(json.dumps(current), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "gate off"):
                restore_tool._validate_candidate_role_preflight(
                    args[5], "COM24", "0.2.2-rawreg",
                )

    def test_inconclusive_flash_attempt_can_still_be_restored(self) -> None:
        with tempfile.TemporaryDirectory(dir=restore_tool.EVIDENCE_DIR) as temp:
            args = self.make_inputs(Path(temp))
            flash_data = json.loads(args[4].read_text(encoding="utf-8"))
            flash_data["result"] = "INCONCLUSIVE"
            flash_data["readback_result"] = "NOT-RUN"
            flash_data["readback_sha256"] = None
            args[4].write_text(json.dumps(flash_data), encoding="utf-8")

            def fake_runner(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                if "read_flash" in command:
                    Path(command[-1]).write_bytes(args[7])
                return subprocess.CompletedProcess(command, 0, "ok", "")

            receipt = self.restore(args, runner=fake_runner,
                                   status_reader=lambda _port, _baud: _restored_info())
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["readback_result"], "PASS")

    def test_candidate_flash_readback_fail_can_still_be_restored(self) -> None:
        with tempfile.TemporaryDirectory(dir=restore_tool.EVIDENCE_DIR) as temp:
            args = self.make_inputs(Path(temp))
            flash_data = json.loads(args[4].read_text(encoding="utf-8"))
            flash_data["result"] = "FAIL"
            flash_data["readback_result"] = "FAIL"
            flash_data["readback_sha256"] = "0" * 64
            args[4].write_text(json.dumps(flash_data), encoding="utf-8")

            def fake_runner(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                if "read_flash" in command:
                    Path(command[-1]).write_bytes(args[7])
                return subprocess.CompletedProcess(command, 0, "ok", "")

            receipt = self.restore(args, runner=fake_runner,
                                   status_reader=lambda _port, _baud: _restored_info())
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["readback_result"], "PASS")

    def test_failed_flash_recovery_does_not_require_candidate_app_preflight(self) -> None:
        with tempfile.TemporaryDirectory(dir=restore_tool.EVIDENCE_DIR) as temp:
            args = self.make_inputs(Path(temp))
            flash_data = json.loads(args[4].read_text(encoding="utf-8"))
            flash_data.update({"result": "INCONCLUSIVE", "readback_result": "NOT-RUN",
                               "readback_sha256": None})
            args[4].write_text(json.dumps(flash_data), encoding="utf-8")

            def fake_runner(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                if "read_flash" in command:
                    Path(command[-1]).write_bytes(args[7])
                return subprocess.CompletedProcess(command, 0, "ok", "")

            receipt = self.restore_recovery(
                args, runner=fake_runner,
                status_reader=lambda _port, _baud: _restored_info(),
            )
            self.assertEqual(receipt["result"], "PASS")
            self.assertTrue(receipt["recovery_mode"])
            self.assertIsNone(receipt["candidate_role_preflight_file"])
            self.assertEqual(receipt["prewrite_source_off_check"]["result"], "PASS")

    def test_recovery_mode_restores_pass_flash_when_candidate_app_preflight_is_unavailable(self) -> None:
        with tempfile.TemporaryDirectory(dir=restore_tool.EVIDENCE_DIR) as temp:
            args = self.make_inputs(Path(temp))

            def fake_runner(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                if "read_flash" in command:
                    Path(command[-1]).write_bytes(args[7])
                return subprocess.CompletedProcess(command, 0, "ok", "")

            receipt = self.restore_recovery(
                args, runner=fake_runner,
                status_reader=lambda _port, _baud: _restored_info(),
            )
            self.assertEqual(receipt["result"], "PASS")
            self.assertTrue(receipt["recovery_mode"])
            self.assertIsNone(receipt["candidate_role_preflight_file"])
            self.assertIsNone(receipt["candidate_role_preflight_sha256"])
            self.assertEqual(receipt["prewrite_source_off_check"]["result"], "PASS")

    def test_failed_flash_recovery_blocks_before_write_when_source_is_not_off(self) -> None:
        with tempfile.TemporaryDirectory(dir=restore_tool.EVIDENCE_DIR) as temp:
            args = self.make_inputs(Path(temp))
            flash_data = json.loads(args[4].read_text(encoding="utf-8"))
            flash_data.update({"result": "FAIL", "readback_result": "FAIL",
                               "readback_sha256": "0" * 64})
            args[4].write_text(json.dumps(flash_data), encoding="utf-8")
            commands: list[list[str]] = []

            def fake_runner(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                commands.append(command)
                return subprocess.CompletedProcess(command, 0, "ok", "")

            receipt = self.restore_recovery(
                args, runner=fake_runner,
                status_reader=lambda _port, _baud: _restored_info(),
                source_off_reader=lambda _baseline: {"result": "FAIL"},
            )
            self.assertEqual(receipt["result"], "BLOCKED")
            self.assertEqual(receipt["write_flash_result"], "NOT-RUN")
            self.assertFalse(any("write_flash" in command for command in commands))
            saved = json.loads(args[6].read_text(encoding="utf-8"))
            self.assertEqual(saved["prewrite_source_off_check"]["result"], "FAIL")

    def test_esptool_startup_oserror_is_redacted(self) -> None:
        with tempfile.TemporaryDirectory(dir=restore_tool.EVIDENCE_DIR) as temp:
            args = self.make_inputs(Path(temp))

            def fail_start(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                raise OSError("could not open C:\\Users\\Alice\\private\\adapter-123 MAC: aa:bb:cc:dd:ee:ff")

            receipt = self.restore(args, runner=fail_start,
                                   status_reader=lambda _port, _baud: _restored_info())
            serialized = json.dumps(receipt)
            self.assertEqual(receipt["result"], "INCONCLUSIVE")
            self.assertNotIn("C:\\Users\\Alice", serialized)
            self.assertNotIn("aa:bb:cc:dd:ee:ff", serialized)

    def test_restore_persists_interrupted_flash_attempt(self) -> None:
        with tempfile.TemporaryDirectory(dir=restore_tool.EVIDENCE_DIR) as temp:
            args = self.make_inputs(Path(temp))

            def interrupt_write(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                if "write_flash" in command:
                    saved = json.loads(args[6].read_text(encoding="utf-8"))
                    self.assertEqual(saved["result"], "IN_PROGRESS")
                    self.assertEqual(saved["commands"][-1]["result"], "IN_PROGRESS")
                    raise KeyboardInterrupt
                return subprocess.CompletedProcess(command, 0, "ok", "")

            with self.assertRaises(KeyboardInterrupt):
                self.restore(args, runner=interrupt_write,
                             status_reader=lambda _port, _baud: _restored_info())
            saved = json.loads(args[6].read_text(encoding="utf-8"))
            self.assertEqual(saved["result"], "INTERRUPTED")
            self.assertEqual(saved["write_flash_result"], "INCONCLUSIVE")
            self.assertEqual(saved["commands"][-1]["result"], "INTERRUPTED")

    def test_wrong_board_port_fails_before_esptool(self) -> None:
        with tempfile.TemporaryDirectory(dir=restore_tool.EVIDENCE_DIR) as temp:
            args = self.make_inputs(Path(temp))
            calls: list[list[str]] = []

            def should_not_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                calls.append(command)
                return subprocess.CompletedProcess(command, 0, "", "")

            with patch.object(restore_tool, "RESTORE_SHA256", hashlib.sha256(args[0].read_bytes()).hexdigest().upper()):
                with self.assertRaisesRegex(ValueError, "does not match Board C"):
                    restore_tool.restore_candidate(
                        "COM21", args[0], args[1], args[2], args[3], args[4], args[5], args[9], args[6],
                        runner=should_not_run, esptool_version="4.14.0",
                    )
            self.assertEqual(calls, [])
            self.assertFalse(args[6].exists())

    def test_pass_flash_receipt_must_have_matching_readback(self) -> None:
        with tempfile.TemporaryDirectory(dir=restore_tool.EVIDENCE_DIR) as temp:
            args = self.make_inputs(Path(temp))
            flash_data = json.loads(args[4].read_text(encoding="utf-8"))
            flash_data["readback_sha256"] = "0" * 64
            args[4].write_text(json.dumps(flash_data), encoding="utf-8")
            calls: list[list[str]] = []

            def should_not_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                calls.append(command)
                return subprocess.CompletedProcess(command, 0, "", "")

            with patch.object(restore_tool, "RESTORE_SHA256", hashlib.sha256(args[0].read_bytes()).hexdigest().upper()):
                with self.assertRaisesRegex(ValueError, "lacks matching exact readback"):
                    restore_tool.restore_candidate(
                        "COM24", args[0], args[1], args[2], args[3], args[4], args[5], args[9], args[6],
                        runner=should_not_run, esptool_version="4.14.0",
                    )
            self.assertEqual(calls, [])

    def test_restore_mismatch_is_inconclusive_with_actionable_redacted_diagnostic(self) -> None:
        with tempfile.TemporaryDirectory(dir=restore_tool.EVIDENCE_DIR) as temp:
            args = self.make_inputs(Path(temp))

            def bad_runner(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                if "read_flash" in command:
                    Path(command[-1]).write_bytes(b"different image")
                return subprocess.CompletedProcess(command, 0, "ok", "")

            receipt = self.restore(args, runner=bad_runner,
                                   status_reader=lambda _port, _baud: _restored_info())
            self.assertEqual(receipt["result"], "INCONCLUSIVE")
            self.assertEqual(receipt["readback_result"], "FAIL")
            self.assertFalse(receipt["radio_off_verified"])

    def test_esptool_failure_receipt_keeps_redacted_diagnostic(self) -> None:
        with tempfile.TemporaryDirectory(dir=restore_tool.EVIDENCE_DIR) as temp:
            args = self.make_inputs(Path(temp))

            def fail_write(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                if "write_flash" in command:
                    return subprocess.CompletedProcess(
                        command, 1, "write failed after block 2", "MAC: aa:bb:cc:dd:ee:ff\nChip ID: 123456",
                    )
                return subprocess.CompletedProcess(command, 0, "ok", "")

            receipt = self.restore(args, runner=fail_write,
                                   status_reader=lambda _port, _baud: _restored_info())
            self.assertEqual(receipt["result"], "INCONCLUSIVE")
            diag = receipt["commands"][-1]["diagnostic_excerpt"]
            self.assertIn("write failed after block 2", diag)
            self.assertNotIn("aa:bb:cc:dd:ee:ff", diag)
            self.assertNotIn("123456", diag)

    def test_successful_read_command_without_output_is_inconclusive(self) -> None:
        with tempfile.TemporaryDirectory(dir=restore_tool.EVIDENCE_DIR) as temp:
            args = self.make_inputs(Path(temp))

            def missing_readback(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                return subprocess.CompletedProcess(command, 0, "ok", "")

            receipt = self.restore(args, runner=missing_readback,
                                   status_reader=lambda _port, _baud: _restored_info())
            self.assertEqual(receipt["result"], "INCONCLUSIVE")
            self.assertEqual(receipt["readback_result"], "INCONCLUSIVE")
            self.assertIn("FileNotFoundError", receipt["failure"])


if __name__ == "__main__":
    unittest.main()
