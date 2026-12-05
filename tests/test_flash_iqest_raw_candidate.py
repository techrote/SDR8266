from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools import flash_iqest_raw_candidate as flash_tool

flash_candidate = flash_tool.flash_candidate


class _FrozenDateTime(datetime):
    frozen_now = datetime(2000, 1, 1, tzinfo=timezone.utc)

    @classmethod
    def now(cls, tz: object = None) -> datetime:
        if tz is None:
            return cls.frozen_now.replace(tzinfo=None)
        return cls.frozen_now.astimezone(tz)


def _status(firmware: str, version: str, cpu_mhz: int) -> dict[str, object]:
    return {
        "status_result": "PASS",
        "radio_off_verified": True,
        "firmware_status": {
            "firmware": firmware,
            "version": version,
            "cpu_mhz": cpu_mhz,
            "chip": "ESP8266EX",
            "flash_bytes": 4 * 1024 * 1024,
            "radio": "off",
        },
    }


class FlashIqestRawCandidateTests(unittest.TestCase):
    def make_inputs(self, directory: Path, *, environment: str = "rxrawreg160",
                    firmware_version: str = "0.2.0-rawreg",
                    completed_utc: datetime | None = None) -> tuple[Path, Path, Path, Path, bytes]:
        image = directory / "candidate.bin"
        raw_image = b"ESP8266 bounded candidate fixture"
        image.write_bytes(raw_image)
        image_sha = hashlib.sha256(raw_image).hexdigest().upper()
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip()
        agent_source = subprocess.check_output(
            ["git", "show", "HEAD:AGENTS.md"], cwd=ROOT
        )
        build = directory / "build.json"
        build.write_text(json.dumps({
            "schema": "sdr8266-iqest-raw-register-build-v1",
            "result": "PASS",
            "source_commit_at_build": commit,
            "environment": environment,
            "cpu_mhz": 160,
            "firmware_version": firmware_version,
            **({"serial_baud": 460800} if environment == "rxrawreg160diag460800" else {}),
            "image": {"bytes": len(raw_image), "sha256": image_sha},
            "source_sha256": {
                "AGENTS.md": hashlib.sha256(agent_source).hexdigest().upper(),
            },
        }), encoding="utf-8")
        identity = directory / "identity.json"
        identity.write_text(json.dumps({
            "schema": "sdr8266-e4-board-c-v2-identity-preflight-v1",
            "result": "PASS",
            "completed_utc": (completed_utc or datetime.now(timezone.utc)).isoformat(),
            "ports_by_board": {"Board A": "COM21", "Board B": "COM12", "Board C": "COM24"},
            "devices_by_board": {
                "Board A": _status("sdr8266-rawburst", "0.1.3", 80),
                "Board B": _status("sdr8266-tx-fixed-2412", "0.1.18", 80),
                "Board C": _status("sdr8266-rawburst", "0.1.5", 160),
            },
        }), encoding="utf-8")
        return image, build, identity, directory / "flash.json", raw_image

    def make_rom_identity(self, directory: Path, identity: Path,
                          completed_utc: datetime | None = None) -> Path:
        path = directory / "rom-identity.json"
        path.write_text(json.dumps({
            "schema": "sdr8266-iqest-raw-candidate-rom-identity-v1",
            "result": "PASS",
            "board": "Board C/right Wemos D1 mini",
            "port": "COM24",
            "chip_family": "ESP8266EX",
            "live_board_c_status_result": "PASS",
            "identity_preflight_sha256": hashlib.sha256(identity.read_bytes()).hexdigest().upper(),
            "rom_chip_id_sha256": hashlib.sha256(b"123456").hexdigest().upper(),
            "completed_utc": (completed_utc or datetime.now(timezone.utc)).isoformat(),
        }), encoding="utf-8")
        return path

    @staticmethod
    def live_ci_state(now: datetime | None = None) -> dict[str, object]:
        completed = ((now or datetime.now(timezone.utc)) - timedelta(seconds=10)).isoformat()
        return {
            "result": "PASS",
            "runs": [{"completed_at_utc": completed} for _ in range(3)],
        }

    def test_flash_readback_receipt_binds_exact_candidate_and_three_board_preflight(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            directory = Path(temp)
            image, build, identity, output, raw_image = self.make_inputs(directory)
            commands: list[list[str]] = []

            def fake_runner(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                commands.append(command)
                if "read_flash" in command:
                    Path(command[-1]).write_bytes(raw_image)
                return subprocess.CompletedProcess(command, 0, "ok", "")

            receipt = flash_candidate(
                "COM24", image, build, identity, output,
                runner=fake_runner, esptool_version="4.14.0",
            )
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["readback_sha256"], receipt["image_sha256"])
            self.assertEqual([command[command.index("image_info")]
                              if "image_info" in command else
                              command[command.index("write_flash")]
                              if "write_flash" in command else "read_flash"
                              for command in commands],
                             ["image_info", "write_flash", "read_flash"])
            saved = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(saved["identity_preflight_sha256"],
                             hashlib.sha256(identity.read_bytes()).hexdigest().upper())

    def test_stale_identity_preflight_fails_before_any_esptool_command(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            directory = Path(temp)
            image, build, identity, output, _raw_image = self.make_inputs(directory)
            stale = json.loads(identity.read_text(encoding="utf-8"))
            stale["completed_utc"] = "2020-01-01T00:00:00Z"
            identity.write_text(json.dumps(stale), encoding="utf-8")
            calls: list[list[str]] = []

            def should_not_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                calls.append(command)
                return subprocess.CompletedProcess(command, 0, "", "")

            with self.assertRaisesRegex(ValueError, "older than one hour"):
                flash_candidate("COM24", image, build, identity, output,
                                runner=should_not_run, esptool_version="4.14.0")
            self.assertEqual(calls, [])
            self.assertFalse(output.exists())

    def test_timing_profile_flash_binds_the_new_firmware_version(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            directory = Path(temp)
            image, build, identity, output, raw_image = self.make_inputs(
                directory, environment="rxrawreg160timing",
                firmware_version="0.2.1-rawreg",
            )

            def fake_runner(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                if "read_flash" in command:
                    Path(command[-1]).write_bytes(raw_image)
                return subprocess.CompletedProcess(command, 0, "ok", "")

            receipt = flash_candidate(
                "COM24", image, build, identity, output,
                runner=fake_runner, esptool_version="4.14.0",
            )
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["firmware_version"], "0.2.1-rawreg")

    def test_diagnostic_profile_flash_binds_460800_baud(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            directory = Path(temp)
            clock_now = datetime.now(timezone.utc) + timedelta(seconds=2)
            image, build, identity, output, raw_image = self.make_inputs(
                directory, environment="rxrawreg160diag460800",
                firmware_version="0.2.3-rawreg",
                completed_utc=clock_now - timedelta(seconds=3),
            )
            commands: list[list[str]] = []
            rom_timeouts: list[object] = []

            def fake_runner(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                commands.append(command)
                if "chip_id" in command:
                    rom_timeouts.append(kwargs.get("timeout"))
                if "read_flash" in command:
                    Path(command[-1]).write_bytes(raw_image)
                output = "Chip ID: 0x123456" if "chip_id" in command else "ok"
                return subprocess.CompletedProcess(command, 0, output, "")

            rom_identity = self.make_rom_identity(
                directory, identity, completed_utc=clock_now - timedelta(seconds=2),
            )
            source_checks: list[dict[str, object]] = []

            def fresh_source_check(_preflight: dict[str, object]) -> dict[str, object]:
                receipt: dict[str, object] = {
                    "result": "PASS",
                    "completed_utc": (clock_now + timedelta(seconds=len(source_checks))).isoformat(),
                    "board_b_gate_response": "TG 0 0 0 0",
                }
                source_checks.append(receipt)
                return receipt

            with patch.object(flash_tool, "datetime", _FrozenDateTime), \
                    patch.object(_FrozenDateTime, "frozen_now", clock_now), \
                    patch.object(
                    flash_tool, "verify_execution_prerequisites",
                    return_value={"verification_result": "PASS", "git_head": "a" * 40}), \
                    patch.object(flash_tool, "verify_live_ci_receipt",
                                 return_value=self.live_ci_state(clock_now)) as live_ci, \
                    patch.object(flash_tool, "validate_candidate"), \
                    patch.object(flash_tool, "_live_board_a_b_off",
                                 side_effect=fresh_source_check):
                receipt = flash_candidate(
                    "COM24", image, build, identity, output,
                    runner=fake_runner, esptool_version="4.14.0",
                    one_shot_freeze_path=ROOT / "freeze.json",
                    ci_qualification_path=ROOT / "ci.json",
                    rom_identity_receipt_path=rom_identity,
                )
            self.assertEqual(receipt["result"], "PASS", receipt.get("failure"))
            self.assertEqual(receipt["firmware_version"], "0.2.3-rawreg")
            self.assertEqual(receipt["serial_baud"], 460800)
            self.assertEqual(receipt["rom_identity_match"], "PASS")
            self.assertEqual(receipt["pre_write_source_off_check"]["result"], "PASS")
            self.assertEqual(receipt["pre_write_source_off_check_freshness"], "PASS")
            self.assertEqual(len(source_checks), 2)
            self.assertEqual(rom_timeouts, [flash_tool.DIAGNOSTIC_ROM_QUERY_TIMEOUT_S])
            self.assertGreater(
                datetime.fromisoformat(
                    receipt["pre_write_source_off_check"]["completed_utc"].replace("Z", "+00:00")
                ),
                datetime.fromisoformat(
                    receipt["rom_chip_id_query_completed_utc"].replace("Z", "+00:00")
                ),
            )
            self.assertTrue(any("write_flash" in command for command in commands))
            live_ci.assert_called_once_with(ROOT / "ci.json", head_sha="a" * 40)

    def test_diagnostic_flash_timeout_on_rom_query_never_starts_write(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            directory = Path(temp)
            clock_now = datetime.now(timezone.utc) + timedelta(seconds=2)
            image, build, identity, output, _raw_image = self.make_inputs(
                directory, environment="rxrawreg160diag460800",
                firmware_version="0.2.3-rawreg",
                completed_utc=clock_now - timedelta(seconds=3),
            )
            rom_identity = self.make_rom_identity(
                directory, identity, completed_utc=clock_now - timedelta(seconds=2),
            )
            commands: list[list[str]] = []

            def fake_runner(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                commands.append(command)
                if "chip_id" in command:
                    self.assertEqual(kwargs.get("timeout"), flash_tool.DIAGNOSTIC_ROM_QUERY_TIMEOUT_S)
                    raise subprocess.TimeoutExpired(command, kwargs.get("timeout"))
                return subprocess.CompletedProcess(command, 0, "ok", "")

            fresh_check = {
                "result": "PASS",
                "completed_utc": clock_now.isoformat(),
                "board_b_gate_response": "TG 0 0 0 0",
            }
            with patch.object(flash_tool, "datetime", _FrozenDateTime), \
                    patch.object(_FrozenDateTime, "frozen_now", clock_now), \
                    patch.object(
                    flash_tool, "verify_execution_prerequisites",
                    return_value={"verification_result": "PASS", "git_head": "a" * 40}), \
                    patch.object(flash_tool, "verify_live_ci_receipt",
                                 return_value=self.live_ci_state(clock_now)), \
                    patch.object(flash_tool, "validate_candidate"), \
                    patch.object(flash_tool, "_live_board_a_b_off", return_value=fresh_check):
                receipt = flash_candidate(
                    "COM24", image, build, identity, output,
                    runner=fake_runner, esptool_version="4.14.0",
                    one_shot_freeze_path=ROOT / "freeze.json",
                    ci_qualification_path=ROOT / "ci.json",
                    rom_identity_receipt_path=rom_identity,
                )

            self.assertEqual(receipt["result"], "INCONCLUSIVE")
            self.assertTrue(receipt["commands"][-1]["timed_out"])
            self.assertFalse(any("write_flash" in command for command in commands))

    def test_diagnostic_flash_refuses_write_when_post_rom_source_off_check_is_stale(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            directory = Path(temp)
            clock_now = datetime.now(timezone.utc) + timedelta(seconds=2)
            image, build, identity, output, raw_image = self.make_inputs(
                directory, environment="rxrawreg160diag460800",
                firmware_version="0.2.3-rawreg",
                completed_utc=clock_now - timedelta(seconds=3),
            )
            rom_identity = self.make_rom_identity(
                directory, identity, completed_utc=clock_now - timedelta(seconds=2),
            )
            commands: list[list[str]] = []
            def fake_runner(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                commands.append(command)
                if "read_flash" in command:
                    Path(command[-1]).write_bytes(raw_image)
                stdout = "Chip ID: 0x123456" if "chip_id" in command else "ok"
                return subprocess.CompletedProcess(command, 0, stdout, "")

            call_count = 0
            def source_check(_preflight: dict[str, object]) -> dict[str, object]:
                nonlocal call_count
                call_count += 1
                completed = clock_now
                if call_count == 2:
                    completed = clock_now - timedelta(seconds=20)
                return {
                    "result": "PASS",
                    "completed_utc": completed.isoformat(),
                    "board_b_gate_response": "TG 0 0 0 0",
                }

            with patch.object(flash_tool, "datetime", _FrozenDateTime), \
                    patch.object(_FrozenDateTime, "frozen_now", clock_now), \
                    patch.object(
                    flash_tool, "verify_execution_prerequisites",
                    return_value={"verification_result": "PASS", "git_head": "a" * 40}), \
                    patch.object(flash_tool, "verify_live_ci_receipt",
                                 return_value=self.live_ci_state(clock_now)), \
                    patch.object(flash_tool, "validate_candidate"), \
                    patch.object(flash_tool, "_live_board_a_b_off", side_effect=source_check):
                receipt = flash_candidate(
                    "COM24", image, build, identity, output,
                    runner=fake_runner, esptool_version="4.14.0",
                    one_shot_freeze_path=ROOT / "freeze.json",
                    ci_qualification_path=ROOT / "ci.json",
                    rom_identity_receipt_path=rom_identity,
                )

            self.assertEqual(receipt["result"], "INCONCLUSIVE")
            self.assertEqual(receipt["pre_write_source_off_check_freshness"], "FAIL")
            self.assertFalse(any("write_flash" in command for command in commands))
            self.assertTrue(any("chip_id" in command for command in commands))
            self.assertEqual(call_count, 2)

    def test_diagnostic_rom_identity_older_than_one_minute_fails_before_esptool(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            directory = Path(temp)
            clock_now = datetime.now(timezone.utc) + timedelta(seconds=2)
            image, build, identity, output, _raw_image = self.make_inputs(
                directory, environment="rxrawreg160diag460800",
                firmware_version="0.2.3-rawreg",
                completed_utc=clock_now - timedelta(seconds=75),
            )
            rom_identity = self.make_rom_identity(
                directory, identity, completed_utc=clock_now - timedelta(seconds=61),
            )
            ci_completed = (clock_now - timedelta(seconds=90)).isoformat()
            ci_state = {
                "result": "PASS",
                "runs": [{"completed_at_utc": ci_completed} for _ in range(3)],
            }
            calls: list[list[str]] = []

            def should_not_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                calls.append(command)
                return subprocess.CompletedProcess(command, 0, "", "")

            with patch.object(
                    flash_tool, "verify_execution_prerequisites",
                    return_value={"verification_result": "PASS", "git_head": "a" * 40}), \
                    patch.object(flash_tool, "verify_live_ci_receipt",
                                 return_value=ci_state):
                with self.assertRaisesRegex(ValueError, "no more than one minute old"):
                    flash_candidate(
                        "COM24", image, build, identity, output,
                        runner=should_not_run, esptool_version="4.14.0",
                        one_shot_freeze_path=ROOT / "freeze.json",
                        ci_qualification_path=ROOT / "ci.json",
                        rom_identity_receipt_path=rom_identity,
                        now=clock_now,
                    )
            self.assertEqual(calls, [])

    def test_diagnostic_baseline_must_postdate_exact_head_ci(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            directory = Path(temp)
            image, build, identity, output, _raw_image = self.make_inputs(
                directory, environment="rxrawreg160diag460800",
                firmware_version="0.2.3-rawreg",
            )
            second = (datetime.now(timezone.utc) - timedelta(seconds=30)).replace(microsecond=0)
            ci_completed = second.replace(microsecond=900_000).isoformat()
            ci_state = {"result": "PASS", "runs": [
                {"completed_at_utc": ci_completed} for _ in range(3)
            ]}
            identity_receipt = json.loads(identity.read_text(encoding="utf-8"))
            identity_receipt["completed_utc"] = second.replace(microsecond=500_000).isoformat()
            identity.write_text(json.dumps(identity_receipt), encoding="utf-8")
            rom_identity = self.make_rom_identity(directory, identity)
            calls: list[list[str]] = []

            def should_not_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                calls.append(command)
                return subprocess.CompletedProcess(command, 0, "", "")

            with patch.object(
                    flash_tool, "verify_execution_prerequisites",
                    return_value={"verification_result": "PASS", "git_head": "a" * 40}), \
                    patch.object(flash_tool, "verify_live_ci_receipt", return_value=ci_state):
                with self.assertRaisesRegex(ValueError, "must be captured after all exact-head CI runs"):
                    flash_candidate(
                        "COM24", image, build, identity, output,
                        runner=should_not_run, esptool_version="4.14.0",
                        one_shot_freeze_path=ROOT / "freeze.json",
                        ci_qualification_path=ROOT / "ci.json",
                        rom_identity_receipt_path=rom_identity,
                    )
            self.assertEqual(calls, [])

    def test_diagnostic_flash_requires_freeze_and_ci_before_esptool(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            directory = Path(temp)
            image, build, identity, output, _raw_image = self.make_inputs(
                directory, environment="rxrawreg160diag460800",
                firmware_version="0.2.3-rawreg",
            )
            calls: list[list[str]] = []

            def should_not_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                calls.append(command)
                return subprocess.CompletedProcess(command, 0, "", "")

            with self.assertRaisesRegex(ValueError, "requires its committed source freeze"):
                flash_candidate("COM24", image, build, identity, output,
                                runner=should_not_run, esptool_version="4.14.0")
            self.assertEqual(calls, [])
            self.assertFalse(output.exists())

    def test_readback_mismatch_is_persisted_as_fail(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            directory = Path(temp)
            image, build, identity, output, _raw_image = self.make_inputs(directory)

            def bad_runner(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                if "read_flash" in command:
                    Path(command[-1]).write_bytes(b"different image")
                return subprocess.CompletedProcess(command, 0, "ok", "")

            receipt = flash_candidate(
                "COM24", image, build, identity, output,
                runner=bad_runner, esptool_version="4.14.0",
            )
            self.assertEqual(receipt["result"], "FAIL")
            self.assertEqual(receipt["readback_result"], "FAIL")
            self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["result"], "FAIL")


if __name__ == "__main__":
    unittest.main()
