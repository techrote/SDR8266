from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools import prepare_iqest_raw_candidate_rom_identity as prepare_tool
from tools import recover_iqest_raw_candidate_rom as recovery_tool


def _status(firmware: str, version: str, cpu_mhz: int, baud: int | None = None) -> dict[str, object]:
    value: dict[str, object] = {
        "firmware": firmware,
        "version": version,
        "cpu_mhz": cpu_mhz,
        "chip": "ESP8266EX",
        "flash_bytes": 4 * 1024 * 1024,
        "radio": "off",
    }
    if baud is not None:
        value["serial_baud"] = baud
    return value


def _baseline(path: Path, *, completed: datetime | None = None,
              c_port: str = "COM24", c_version: str = "0.1.5") -> Path:
    completed = completed or datetime.now(timezone.utc)
    ports = {"Board A": "COM21", "Board B": "COM12", "Board C": c_port}
    devices = {
        "Board A": {
            "status_result": "PASS",
            "radio_off_verified": True,
            "firmware_status": _status("sdr8266-rawburst", "0.1.3", 80, 115200),
        },
        "Board B": {
            "status_result": "PASS",
            "radio_off_verified": True,
            "firmware_status": _status("sdr8266-tx-fixed-2412", "0.1.18", 80, 115200),
        },
        "Board C": {
            "status_result": "PASS",
            "radio_off_verified": True,
            "firmware_status": _status("sdr8266-rawburst", c_version, 160, 460800),
        },
    }
    receipt = {
        "schema": prepare_tool.BASELINE_SCHEMA,
        "result": "PASS",
        "created_utc": completed.isoformat().replace("+00:00", "Z"),
        "completed_utc": completed.isoformat().replace("+00:00", "Z"),
        "ports_by_board": ports,
        "devices_by_board": devices,
        "enumeration": {
            "selected_endpoints": {
                board: {
                    "port_locator": port,
                    "ch340_verified": True,
                    "usb_vid_pid": "1A86:7523",
                }
                for board, port in ports.items()
            },
            "unique_values_persisted": False,
        },
        "physical_operations": {
            "flash_read": False,
            "flash_write": False,
            "capture": False,
            "tx_arm": False,
            "tx_start": False,
            "tx_stop": False,
        },
    }
    path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return path


def _chip_output(chip_id: str = "0x000ABCDE") -> str:
    return (
        "Detecting chip type... ESP8266\n"
        "Chip is ESP8266EX\n"
        "MAC: aa:bb:cc:dd:ee:ff\n"
        f"Chip ID: {chip_id}\n"
    )


def _rawburst_status() -> dict[str, object]:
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
        "chip_id": "SHOULD_NOT_BE_RECORDED",
    }


class IqestRawCandidateRomRecoveryTests(unittest.TestCase):
    def _prepare(self, directory: Path, baseline: Path,
                 *, chip_id: str = "0x000ABCDE",
                 output_name: str = "rom-identity.json") -> tuple[Path, dict[str, object]]:
        output = directory / output_name
        calls: list[list[str]] = []
        events: list[str] = []

        def fake_runner(command: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
            calls.append(command)
            events.append("chip_id")
            return subprocess.CompletedProcess(command, 0, _chip_output(chip_id), "")

        def fake_port_validator(port: str) -> None:
            self.assertEqual(port, "COM24")
            events.append("ch340")

        def fake_status_reader(port: str, baud: int) -> dict[str, object]:
            self.assertEqual((port, baud), ("COM24", 460800))
            events.append("live_status")
            return _rawburst_status()

        receipt = prepare_tool.prepare_rom_identity(
            "COM24", baseline, output, runner=fake_runner,
            port_validator=fake_port_validator, status_reader=fake_status_reader,
            esptool_version="4.14.0",
        )
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][-1], "chip_id")
        self.assertIn("COM24", calls[0])
        self.assertEqual(events, ["ch340", "live_status", "chip_id"])
        return output, receipt

    def test_rom_identity_and_exact_recovery_succeed_with_sanitized_receipts(self) -> None:
        with tempfile.TemporaryDirectory(dir=prepare_tool.EVIDENCE_ROOT) as temp:
            directory = Path(temp)
            baseline = _baseline(directory / "baseline.json")
            rom_receipt_path, rom_receipt = self._prepare(directory, baseline)

            expected_identity = hashlib.sha256(b"abcde").hexdigest().upper()
            self.assertEqual(rom_receipt["result"], "PASS")
            self.assertEqual(rom_receipt["rom_chip_id_sha256"], expected_identity)
            self.assertEqual(rom_receipt["identity_preflight_sha256"],
                             hashlib.sha256(baseline.read_bytes()).hexdigest().upper())
            self.assertEqual(len(rom_receipt["commands"]), 1)
            rendered_rom_receipt = json.dumps(rom_receipt)
            self.assertNotIn("aa:bb:cc:dd:ee:ff", rendered_rom_receipt)
            self.assertNotIn("000ABCDE", rendered_rom_receipt)
            self.assertNotIn("chip_id\": \"SHOULD_NOT_BE_RECORDED", rendered_rom_receipt)

            commands: list[list[str]] = []
            status_calls: list[tuple[str, int]] = []

            def fake_runner(command: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
                commands.append(command)
                if command[-1] == "chip_id":
                    return subprocess.CompletedProcess(command, 0, _chip_output(), "")
                if "read_flash" in command:
                    Path(command[-1]).write_bytes(recovery_tool.RESTORE_IMAGE.read_bytes())
                return subprocess.CompletedProcess(command, 0, "ok", "")

            def fake_status(port: str, baud: int) -> dict[str, object]:
                status_calls.append((port, baud))
                return _rawburst_status()

            recovery_path = directory / "recovery.json"
            recovery = recovery_tool.recover_candidate_rom(
                "COM24", baseline, rom_receipt_path, recovery_path,
                runner=fake_runner, status_reader=fake_status, esptool_version="4.14.0",
            )
            self.assertEqual(recovery["result"], "PASS")
            self.assertEqual(recovery["write_flash_result"], "PASS")
            self.assertEqual(recovery["readback_result"], "PASS")
            self.assertEqual(recovery["restore_image_sha256"], recovery["readback_sha256"])
            self.assertTrue(recovery["radio_off_verified"])
            self.assertEqual(recovery["status"]["radio"], "off")
            self.assertEqual(recovery["status_result"], "PASS")
            self.assertNotIn("chip_id", json.dumps(recovery["status"]))
            self.assertEqual(status_calls, [("COM24", 460800)])
            self.assertEqual(len(commands), 5)
            self.assertEqual(sum(command[-1] == "chip_id" for command in commands), 2)
            self.assertTrue(all("COM24" in command for command in commands
                                if "--port" in command))
            saved = json.loads(recovery_path.read_text(encoding="utf-8"))
            self.assertEqual(saved["result"], "PASS")
            self.assertNotIn("aa:bb:cc:dd:ee:ff", json.dumps(saved))

    def test_wrong_rom_identity_blocks_before_any_flash_command(self) -> None:
        with tempfile.TemporaryDirectory(dir=prepare_tool.EVIDENCE_ROOT) as temp:
            directory = Path(temp)
            baseline = _baseline(directory / "baseline.json")
            rom_receipt_path, _rom_receipt = self._prepare(directory, baseline)
            calls: list[list[str]] = []

            def wrong_rom(command: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
                calls.append(command)
                return subprocess.CompletedProcess(command, 0, _chip_output("0x123456"), "")

            output = directory / "blocked-recovery.json"
            receipt = recovery_tool.recover_candidate_rom(
                "COM24", baseline, rom_receipt_path, output, runner=wrong_rom,
                esptool_version="4.14.0",
            )
            self.assertEqual(receipt["result"], "BLOCKED")
            self.assertEqual(receipt["failure"],
                             "selected ESP8266 ROM chip ID does not match prepared Board C identity")
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0][-1], "chip_id")
            self.assertNotIn("write_flash", json.dumps(receipt["commands"]))
            self.assertEqual(receipt["write_flash_result"], "NOT-RUN")
            self.assertFalse(receipt["radio_off_verified"])

    def test_write_failure_is_persisted_as_fail_without_readback(self) -> None:
        with tempfile.TemporaryDirectory(dir=prepare_tool.EVIDENCE_ROOT) as temp:
            directory = Path(temp)
            baseline = _baseline(directory / "baseline.json")
            rom_receipt_path, _rom_receipt = self._prepare(directory, baseline)

            def failing_write(command: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
                if command[-1] == "chip_id":
                    return subprocess.CompletedProcess(command, 0, _chip_output(), "")
                if "write_flash" in command:
                    return subprocess.CompletedProcess(command, 2, "", "write failed")
                return subprocess.CompletedProcess(command, 0, "ok", "")

            output = directory / "write-failure.json"
            result = recovery_tool.recover_candidate_rom(
                "COM24", baseline, rom_receipt_path, output,
                runner=failing_write, esptool_version="4.14.0",
            )
            saved = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(result["result"], "FAIL")
            self.assertEqual(result["write_flash_result"], "FAIL")
            self.assertEqual(result["readback_result"], "NOT-RUN")
            self.assertEqual(saved["write_flash_result"], "FAIL")
            write = next(item for item in saved["commands"]
                         if item["step"] == "write_flash_verify")
            self.assertEqual(write["state"], "COMPLETE")
            self.assertEqual(write["returncode"], 2)

    def test_interrupted_write_persists_phase_and_command_as_inconclusive(self) -> None:
        with tempfile.TemporaryDirectory(dir=prepare_tool.EVIDENCE_ROOT) as temp:
            directory = Path(temp)
            baseline = _baseline(directory / "baseline.json")
            rom_receipt_path, _rom_receipt = self._prepare(directory, baseline)

            def interrupt_write(command: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
                if command[-1] == "chip_id":
                    return subprocess.CompletedProcess(command, 0, _chip_output(), "")
                if "write_flash" in command:
                    raise KeyboardInterrupt
                return subprocess.CompletedProcess(command, 0, "ok", "")

            output = directory / "interrupted-write.json"
            result = recovery_tool.recover_candidate_rom(
                "COM24", baseline, rom_receipt_path, output,
                runner=interrupt_write, esptool_version="4.14.0",
            )
            saved = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(result["result"], "INTERRUPTED")
            self.assertEqual(result["write_flash_result"], "INCONCLUSIVE")
            self.assertEqual(saved["write_flash_result"], "INCONCLUSIVE")
            write = next(item for item in saved["commands"]
                         if item["step"] == "write_flash_verify")
            self.assertEqual(write["state"], "INTERRUPTED")
            self.assertEqual(saved["readback_result"], "NOT-RUN")

    def test_readback_and_final_status_gates_fail_closed(self) -> None:
        cases = (
            ("readback-command-failure", "readback-command-failure",
             "INCONCLUSIVE", "INCONCLUSIVE", "NOT-RUN"),
            ("readback-hash-mismatch", "readback-hash-mismatch",
             "FAIL", "FAIL", "NOT-RUN"),
            ("unsafe-final-status", "unsafe-final-status",
             "FAIL", "PASS", "FAIL"),
        )
        for label, mode, expected_result, expected_readback, expected_status in cases:
            with self.subTest(label=label), tempfile.TemporaryDirectory(
                    dir=prepare_tool.EVIDENCE_ROOT) as temp:
                directory = Path(temp)
                baseline = _baseline(directory / "baseline.json")
                rom_receipt_path, _rom_receipt = self._prepare(directory, baseline)
                status_calls: list[tuple[str, int]] = []

                def runner(command: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
                    if command[-1] == "chip_id":
                        return subprocess.CompletedProcess(command, 0, _chip_output(), "")
                    if "read_flash" in command:
                        if mode == "readback-command-failure":
                            return subprocess.CompletedProcess(command, 2, "", "read failed")
                        payload = (b"different image" if mode == "readback-hash-mismatch"
                                   else recovery_tool.RESTORE_IMAGE.read_bytes())
                        Path(command[-1]).write_bytes(payload)
                    return subprocess.CompletedProcess(command, 0, "ok", "")

                def status_reader(port: str, baud: int) -> dict[str, object]:
                    status_calls.append((port, baud))
                    status = _rawburst_status()
                    if mode == "unsafe-final-status":
                        status["map_safe"] = False
                    return status

                output = directory / f"{label}.json"
                result = recovery_tool.recover_candidate_rom(
                    "COM24", baseline, rom_receipt_path, output, runner=runner,
                    status_reader=status_reader, esptool_version="4.14.0",
                )
                saved = json.loads(output.read_text(encoding="utf-8"))
                self.assertEqual(result["result"], expected_result,
                                 msg=json.dumps(result, sort_keys=True))
                self.assertEqual(saved["readback_result"], expected_readback)
                self.assertEqual(saved["status_result"], expected_status)
                self.assertFalse(saved["radio_off_verified"])
                self.assertEqual(status_calls, (
                    [("COM24", 460800)] if mode == "unsafe-final-status" else []
                ))

    def test_wrong_live_board_c_profile_blocks_before_rom_chip_id(self) -> None:
        with tempfile.TemporaryDirectory(dir=prepare_tool.EVIDENCE_ROOT) as temp:
            directory = Path(temp)
            baseline = _baseline(directory / "baseline.json")
            events: list[str] = []
            commands: list[list[str]] = []

            def port_validator(port: str) -> None:
                self.assertEqual(port, "COM24")
                events.append("ch340")

            def status_reader(port: str, baud: int) -> dict[str, object]:
                self.assertEqual((port, baud), ("COM24", 460800))
                events.append("live_status")
                status = _rawburst_status()
                status["version"] = "0.1.4"
                return status

            def should_not_run(command: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
                commands.append(command)
                return subprocess.CompletedProcess(command, 0, _chip_output(), "")

            receipt = prepare_tool.prepare_rom_identity(
                "COM24", baseline, directory / "wrong-live-profile.json",
                runner=should_not_run, port_validator=port_validator,
                status_reader=status_reader, esptool_version="4.14.0",
            )
            self.assertEqual(receipt["result"], "BLOCKED")
            self.assertEqual(receipt["live_board_c_status_result"], "FAIL")
            self.assertIn("live Board C status does not match", str(receipt["failure"]))
            self.assertEqual(events, ["ch340", "live_status"])
            self.assertEqual(commands, [])

    def test_future_dated_prepared_identity_is_rejected_before_probe(self) -> None:
        with tempfile.TemporaryDirectory(dir=prepare_tool.EVIDENCE_ROOT) as temp:
            directory = Path(temp)
            baseline = _baseline(directory / "baseline.json")
            rom_receipt_path, _rom_receipt = self._prepare(directory, baseline)
            receipt_data = json.loads(rom_receipt_path.read_text(encoding="utf-8"))
            future = datetime.now(timezone.utc) + timedelta(minutes=5)
            receipt_data["completed_utc"] = future.isoformat(
                timespec="milliseconds").replace("+00:00", "Z")
            rom_receipt_path.write_text(json.dumps(receipt_data), encoding="utf-8")
            calls: list[list[str]] = []

            def should_not_run(command: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
                calls.append(command)
                return subprocess.CompletedProcess(command, 0, _chip_output(), "")

            result = recovery_tool.recover_candidate_rom(
                "COM24", baseline, rom_receipt_path, directory / "future-recovery.json",
                runner=should_not_run, esptool_version="4.14.0",
            )
            self.assertEqual(result["result"], "BLOCKED")
            self.assertEqual(result["failure"], "prepared Board C ROM identity is future-dated")
            self.assertEqual(calls, [])

    def test_invalid_stale_and_wrong_role_identity_inputs_are_rejected_before_probe(self) -> None:
        with tempfile.TemporaryDirectory(dir=prepare_tool.EVIDENCE_ROOT) as temp:
            directory = Path(temp)
            calls: list[list[str]] = []

            def should_not_run(command: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
                calls.append(command)
                return subprocess.CompletedProcess(command, 0, _chip_output(), "")

            invalid = _baseline(directory / "invalid.json", c_version="0.1.4")
            invalid_receipt = prepare_tool.prepare_rom_identity(
                "COM24", invalid, directory / "invalid-rom.json", runner=should_not_run,
                esptool_version="4.14.0",
            )
            self.assertEqual(invalid_receipt["result"], "BLOCKED")
            self.assertIn("Board C identity does not match", str(invalid_receipt["failure"]))

            stale = _baseline(directory / "stale.json",
                              completed=datetime.now(timezone.utc) - timedelta(hours=2))
            stale_receipt = prepare_tool.prepare_rom_identity(
                "COM24", stale, directory / "stale-rom.json", runner=should_not_run,
                esptool_version="4.14.0",
            )
            self.assertEqual(stale_receipt["result"], "BLOCKED")
            self.assertIn("older than one hour", str(stale_receipt["failure"]))

            baseline = _baseline(directory / "wrong-role.json")
            wrong_role_receipt = prepare_tool.prepare_rom_identity(
                "COM21", baseline, directory / "wrong-role-rom.json", runner=should_not_run,
                esptool_version="4.14.0",
            )
            self.assertEqual(wrong_role_receipt["result"], "BLOCKED")
            self.assertIn("does not match Board C", str(wrong_role_receipt["failure"]))
            self.assertEqual(calls, [])

    def test_invalid_baseline_creation_time_blocks_before_selected_port_access(self) -> None:
        with tempfile.TemporaryDirectory(dir=prepare_tool.EVIDENCE_ROOT) as temp:
            directory = Path(temp)
            calls: list[str] = []

            def should_not_run(command: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
                calls.append("rom")
                return subprocess.CompletedProcess(command, 0, _chip_output(), "")

            def should_not_validate_port(_port: str) -> None:
                calls.append("port")

            now = datetime.now(timezone.utc)
            future_created = _baseline(directory / "future-created.json", completed=now)
            future_data = json.loads(future_created.read_text(encoding="utf-8"))
            future_data["created_utc"] = (now + timedelta(minutes=5)).isoformat().replace(
                "+00:00", "Z")
            future_created.write_text(json.dumps(future_data), encoding="utf-8")
            future_result = prepare_tool.prepare_rom_identity(
                "COM24", future_created, directory / "future-created-rom.json",
                runner=should_not_run, port_validator=should_not_validate_port,
                status_reader=lambda _port, _baud: calls.append("status") or _rawburst_status(),
                esptool_version="4.14.0",
            )
            self.assertEqual(future_result["result"], "BLOCKED")
            self.assertIn("created_utc is future-dated", str(future_result["failure"]))

            inverted = _baseline(directory / "inverted-time.json", completed=now)
            inverted_data = json.loads(inverted.read_text(encoding="utf-8"))
            inverted_data["created_utc"] = (now - timedelta(minutes=5)).isoformat().replace(
                "+00:00", "Z")
            inverted_data["completed_utc"] = (now - timedelta(minutes=10)).isoformat().replace(
                "+00:00", "Z")
            inverted.write_text(json.dumps(inverted_data), encoding="utf-8")
            inverted_result = prepare_tool.prepare_rom_identity(
                "COM24", inverted, directory / "inverted-time-rom.json",
                runner=should_not_run, port_validator=should_not_validate_port,
                status_reader=lambda _port, _baud: calls.append("status") or _rawburst_status(),
                esptool_version="4.14.0",
            )
            self.assertEqual(inverted_result["result"], "BLOCKED")
            self.assertIn("completed before it was created", str(inverted_result["failure"]))
            self.assertEqual(calls, [])

    def test_stale_but_valid_identity_still_recovers_and_changed_source_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory(dir=prepare_tool.EVIDENCE_ROOT) as temp:
            directory = Path(temp)
            baseline = _baseline(directory / "baseline.json")
            rom_receipt_path, _rom_receipt = self._prepare(directory, baseline)
            calls: list[list[str]] = []

            old_preparation = datetime.now(timezone.utc) - timedelta(hours=2)
            old_baseline = old_preparation - timedelta(minutes=10)
            baseline_receipt = json.loads(baseline.read_text(encoding="utf-8"))
            baseline_time = old_baseline.isoformat(
                timespec="milliseconds").replace("+00:00", "Z")
            baseline_receipt["created_utc"] = baseline_time
            baseline_receipt["completed_utc"] = baseline_time
            baseline.write_text(json.dumps(baseline_receipt), encoding="utf-8")
            prepared = json.loads(rom_receipt_path.read_text(encoding="utf-8"))
            prepared["created_utc"] = (old_preparation - timedelta(seconds=1)).isoformat(
                timespec="milliseconds").replace("+00:00", "Z")
            prepared["completed_utc"] = old_preparation.isoformat(
                timespec="milliseconds").replace("+00:00", "Z")
            prepared["identity_preflight_completed_utc"] = baseline_time
            prepared["identity_preflight_sha256"] = hashlib.sha256(
                baseline.read_bytes()).hexdigest().upper()
            rom_receipt_path.write_text(json.dumps(prepared), encoding="utf-8")
            self.assertGreater(datetime.now(timezone.utc) - old_preparation,
                               timedelta(hours=1))

            def matching_rom(command: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
                calls.append(command)
                if "read_flash" in command:
                    Path(command[-1]).write_bytes(recovery_tool.RESTORE_IMAGE.read_bytes())
                return subprocess.CompletedProcess(command, 0, _chip_output(), "")

            stale_output = directory / "stale-but-valid-recovery.json"
            stale_result = recovery_tool.recover_candidate_rom(
                "COM24", baseline, rom_receipt_path, stale_output,
                runner=matching_rom, status_reader=lambda _port, _baud: _rawburst_status(),
                esptool_version="4.14.0",
            )
            self.assertEqual(stale_result["result"], "PASS")
            self.assertEqual(stale_result["readback_result"], "PASS")
            self.assertEqual(len(calls), 5)
            self.assertEqual(calls[0][-1], "chip_id")

            fresh_path, _fresh = self._prepare(
                directory, _baseline(directory / "fresh.json"),
                output_name="fresh-rom-identity.json",
            )
            changed_source = directory / "fresh.json"
            source = json.loads(changed_source.read_text(encoding="utf-8"))
            source["scope"] = "baseline was changed after ROM identity preparation"
            changed_source.write_text(json.dumps(source), encoding="utf-8")
            changed_calls: list[list[str]] = []

            def should_not_run(command: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
                changed_calls.append(command)
                return subprocess.CompletedProcess(command, 0, _chip_output(), "")

            changed_result = recovery_tool.recover_candidate_rom(
                "COM24", changed_source, fresh_path, directory / "changed-source-recovery.json",
                runner=should_not_run, esptool_version="4.14.0",
            )
            self.assertEqual(changed_result["result"], "BLOCKED")
            self.assertIn("does not match the supplied baseline identity receipt/hash",
                          str(changed_result["failure"]))
            self.assertEqual(changed_calls, [])


if __name__ == "__main__":
    unittest.main()
