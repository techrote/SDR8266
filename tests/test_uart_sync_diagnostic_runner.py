from __future__ import annotations

import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import run_uart_sync_diagnostic as runner  # noqa: E402


class _FakeSerial:
    def __init__(self, baud: int) -> None:
        self.baud = baud
        self.lines: list[bytes] = []
        self.binary = bytearray()
        self.commands: list[bytes] = []

    def reset_input_buffer(self) -> None:
        self.lines.clear()
        self.binary.clear()

    def write(self, data: bytes) -> int:
        self.commands.append(data)
        if data == b"INFO?\n":
            self.lines.append(
                f"INFO SYNC-DIAG-0.1.0 baud={self.baud} reply_bytes=9 "
                "radio=framework-boot-off-no-readback\n".encode("ascii"))
        elif data in (b"LEN 9\n", b"LEN 41\n", b"LEN 73\n"):
            self.lines.append(b"LEN " + data[4:-1] + b"\n")
        elif data == b"SYNC\n":
            self.binary.extend(b"R" + struct.pack("<II", 101, 107))
            self.binary.extend(bytes(0xA0 | ((i - 9) & 0x1F) for i in range(9, 41)))
        return len(data)

    def flush(self) -> None:
        pass

    def readline(self) -> bytes:
        return self.lines.pop(0) if self.lines else b""

    def read(self, count: int) -> bytes:
        data = bytes(self.binary[:count])
        del self.binary[:count]
        return data


class _StartupRaceFakeSerial(_FakeSerial):
    def __init__(self, baud: int, clock: list[float],
                 respond_on_attempt: int | None) -> None:
        super().__init__(baud)
        self.clock = clock
        self.respond_on_attempt = respond_on_attempt
        self.info_attempts = 0

    def write(self, data: bytes) -> int:
        if data != b"INFO?\n":
            return super().write(data)
        self.commands.append(data)
        self.info_attempts += 1
        if self.info_attempts == self.respond_on_attempt:
            self.lines.append(
                f"INFO SYNC-DIAG-0.1.0 baud={self.baud} reply_bytes=9 "
                "radio=framework-boot-off-no-readback\n".encode("ascii"))
        else:
            # Model garbled ESP8266 ROM output after port-open reset, with the
            # first command lost before the application is ready.
            self.lines.append(b"\x00\xffROM boot noise\n")
        return len(data)

    def readline(self) -> bytes:
        if self.lines:
            return self.lines.pop(0)
        # Advance a patched monotonic clock to the INFO timeout without making
        # the regression test wait for real wall-clock time.
        self.clock[0] += 2.1
        return b""


class UartSyncDiagnosticRunnerTests(unittest.TestCase):
    def test_live_target_recheck_rejects_frozen_artifact_tampering(self) -> None:
        artifact = runner._validated_target(
            "evidence/build/uart-sync-diagnostic-0.1.0-115200.json", 115_200)
        self.assertEqual(runner._validate_target_artifact(artifact, 115_200), artifact)
        altered = dict(artifact, source_sha256="0" * 64)
        with self.assertRaisesRegex(ValueError, "frozen artifact record"):
            runner._validate_target_artifact(altered, 115_200)

    def test_serial_protocol_uses_exact_ack_and_fixed_sync_command(self) -> None:
        serial = _FakeSerial(460800)

        self.assertEqual(runner._query_info(serial, 460800)["reply_bytes"], "9")
        self.assertEqual(runner._set_reply_length(serial, 41), "LEN 41")
        result = runner._measure_exchange(serial, 41, 1)

        self.assertEqual(result["command"], "SYNC\\n")
        self.assertEqual(len(bytes.fromhex(result["reply_hex"])), 41)
        self.assertEqual(serial.commands, [b"INFO?\n", b"LEN 41\n", b"SYNC\n"])
        self.assertFalse(any(b"TX START" in command or b"TX ARM" in command
                             for command in serial.commands))

    def test_info_query_retries_after_boot_noise_and_first_command_loss(self) -> None:
        clock = [0.0]
        serial = _StartupRaceFakeSerial(115200, clock, respond_on_attempt=2)
        outcomes: list[dict] = []
        with (mock.patch.object(runner.time, "monotonic",
                                side_effect=lambda: clock[0]),
              mock.patch.object(runner.time, "sleep") as sleep):
            info = runner._query_info(serial, 115200, outcomes)

        self.assertEqual(info["baud"], "115200")
        self.assertEqual(serial.commands, [b"INFO?\n", b"INFO?\n"])
        self.assertEqual([item["result"] for item in outcomes], ["TIMEOUT", "PASS"])
        self.assertIn("ROM boot noise", outcomes[0]["error"])
        self.assertEqual(outcomes[1]["attempt"], 2)
        sleep.assert_called_once_with(runner.INFO_QUERY_RETRY_BACKOFF_S)

    def test_info_query_stops_after_fixed_attempt_bound_on_permanent_timeout(self) -> None:
        clock = [0.0]
        serial = _StartupRaceFakeSerial(115200, clock, respond_on_attempt=None)
        outcomes: list[dict] = []
        with (mock.patch.object(runner.time, "monotonic",
                                side_effect=lambda: clock[0]),
              mock.patch.object(runner.time, "sleep") as sleep):
            with self.assertRaisesRegex(TimeoutError, "after 3 attempts"):
                runner._query_info(serial, 115200, outcomes)

        self.assertEqual(serial.commands, [b"INFO?\n"] * runner.INFO_QUERY_MAX_ATTEMPTS)
        self.assertEqual(len(outcomes), runner.INFO_QUERY_MAX_ATTEMPTS)
        self.assertEqual([item["result"] for item in outcomes],
                         ["TIMEOUT"] * runner.INFO_QUERY_MAX_ATTEMPTS)
        self.assertEqual(sleep.call_count, runner.INFO_QUERY_MAX_ATTEMPTS - 1)
        self.assertTrue(all(item["attempt"] == index
                            for index, item in enumerate(outcomes, start=1)))

    def test_identity_resolution_leaves_unmatched_candidate_unopened(self) -> None:
        identities = {board: f"{board}" * 64 for board in "ABC"}
        discovered = [
            {"port": "COM21", "hardware_id": "bridge-a"},
            {"port": "COM24", "hardware_id": "bridge-b"},
            {"port": "COM12", "hardware_id": "bridge-c"},
            {"port": "COM28", "hardware_id": "unmatched"},
        ]
        identity_by_id = {
            "bridge-a": identities["A"], "bridge-b": identities["B"],
            "bridge-c": identities["C"], "unmatched": "F" * 64,
        }
        validated: list[str] = []
        with (mock.patch.object(runner, "candidates", return_value=discovered),
              mock.patch.object(runner, "hardware_id_fingerprint",
                                side_effect=lambda value: identity_by_id[value]),
              mock.patch.object(runner, "validate_candidate_fingerprint",
                                side_effect=lambda port, _identity: validated.append(port))):
            ports = runner._resolve_ports(identities)

        self.assertEqual(ports, {"A": "COM21", "B": "COM24", "C": "COM12"})
        self.assertEqual(set(validated), {"COM21", "COM24", "COM12"})
        self.assertNotIn("COM28", validated)

    def test_restore_continues_after_receipt_write_failure_and_board_failure(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT / "tests") as directory:
            root = Path(directory)
            installation_path = root / "installation.json"
            restoration_path = root / "restoration.json"
            installation = {
                "preregistration_file": (ROOT / "evidence" / "test-plan.json").as_posix(),
                "preregistration_sha256": "1" * 64,
                "target_flash_attempted_by_board": {board: False for board in "ABC"},
                "original_application_readbacks": {
                    "A": {"result": "FAIL"},
                    "B": {"result": "PASS", "readback_bytes": 256,
                          "readback_sha256": "A" * 64},
                    "C": {"result": "PASS", "readback_bytes": 256,
                          "readback_sha256": "A" * 64},
                },
            }
            installation_path.write_text(json.dumps(installation), encoding="utf-8")
            identities = {board: board * 64 for board in "ABC"}
            ports = {"A": "COM21", "B": "COM24", "C": "COM12"}
            plan = {
                "boards": {board: {"usb_identity_sha256": identities[board]}
                           for board in "ABC"},
                "artifacts": {"restore_by_board": {
                    board: {"image_file": f"restore-{board}.bin",
                            "image_sha256": "A" * 64, "image_bytes": 256}
                    for board in "ABC"}},
                "outputs": {"postflight_dir": "evidence/test-postflight"},
            }
            write_calls = 0
            original_write = runner._write_json_atomic

            def write_with_one_failure(path: Path, value: dict, **kwargs: object) -> None:
                nonlocal write_calls
                if path == restoration_path and write_calls == 0:
                    write_calls += 1
                    raise OSError("simulated one-time receipt write failure")
                if path == restoration_path:
                    write_calls += 1
                original_write(path, value, **kwargs)

            flashed: list[str] = []

            def flash(port: str, _identity: str, image_file: str,
                      expected_sha256: str, expected_bytes: int) -> dict:
                flashed.append(port)
                if port == "COM21":
                    raise RuntimeError("simulated Board A restore failure")
                return {"result": "PASS", "image_file": image_file,
                        "image_sha256": expected_sha256,
                        "image_bytes": expected_bytes}

            with (mock.patch.object(runner, "validate_candidate_fingerprint"),
                  mock.patch.object(runner, "_flash_image", side_effect=flash),
                  mock.patch.object(runner, "_profile_status", return_value={
                      "result": "PASS", "radio_off_verified": True}),
                  mock.patch.object(runner, "_write_json_atomic",
                                    side_effect=write_with_one_failure)):
                receipt = runner._restore_images(
                    plan, installation, ports, installation_path,
                    restoration_path, postflight=False)

            self.assertEqual(flashed, ["COM21"])
            self.assertEqual(receipt["result"], "FAIL")
            self.assertTrue(receipt["receipt_persisted"])
            self.assertFalse(receipt["exact_app_images_restored"])
            self.assertTrue(receipt["checkpoint_errors"])
            self.assertTrue(restoration_path.exists())
            self.assertEqual(set(receipt["final_safe_off"]), {"A", "B", "C"})
            self.assertFalse(receipt["final_safe_off"]["A"]["radio_off_verified"])
            self.assertTrue(receipt["final_safe_off"]["B"]["radio_off_verified"])
            self.assertTrue(receipt["final_safe_off"]["C"]["radio_off_verified"])


if __name__ == "__main__":
    unittest.main()
