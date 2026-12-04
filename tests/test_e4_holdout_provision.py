from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

import sdr8266.e4_holdout_provision as provision
import sdr8266.rxwire as rxwire
import sdr8266.txcontrol as txcontrol


PORTS = {"Board A": "A-port", "Board B": "B-port", "Board C": "C-port"}


def _image_path(alias: str, kind: str) -> Path:
    if kind == "original":
        return provision.BOARD_ORIGINAL_IMAGES[alias]
    return provision.BOARD_TARGET_IMAGES[alias]


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _tx_info(version: str, radio: str) -> dict:
    return {
        "type": "info", "chip": "ESP8266EX", "firmware": "sdr8266-tx-fixed-2412",
        "version": version, "radio": radio, "tx_window_ms": 0,
        "tone_gate_off_readback": True, "tx_clock_disable_issued": True,
        "tx_clock_readback": False, "manual_mode_off_readback": True,
        "pbus_teardown_ok": True, "wifi_off_readback": True,
        "shutdown_checks_passed": True, "ask": 63, "apwr_code": 32,
        "capabilities": "fixed-ask-frame,fixed-ask-frame-profiles-0-1-2",
        "chip_id": "private-fake-id", "flash_chip_id": "private-fake-flash-id",
    }


def _rawburst_info(alias: str, version: str, baud: int, radio: str) -> dict:
    return {
        "type": "info", "chip": "ESP8266EX", "firmware": "sdr8266-rawburst",
        "version": version, "serial_baud": baud, "serial_format": "8N1",
        "flash_bytes": provision.FLASH_BYTES, "radio": radio,
        "chip_id": f"private-{alias}", "flash_chip_id": "private-flash-id",
    }


def _rx_info(radio: str) -> dict:
    return {
        "type": "info", "chip": "ESP8266EX", "firmware": "sdr8266-rx-iqest",
        "version": "0.1.10", "radio": radio,
        "rx_gain_capture_profile": "sp8esa-rf0-vga0",
        "rx_gain_capture_rf": 0, "rx_gain_capture_vga": 0,
        "rx_pll_offset_units": 0, "chip_id": "private-rx-id",
    }


class FakeBoardState:
    def __init__(self):
        self.images = {PORTS[alias]: _image_path(alias, "original").read_bytes()
                       for alias in PORTS}
        self.radios = {alias: "off" for alias in PORTS}
        self.version_override: dict[str, str] = {}
        self.writes: list[tuple[str, bytes]] = []
        self.unknown_runtime = set()

    def alias_for(self, port: str) -> str:
        if port == "A-new-port":
            return "Board A"
        return next(alias for alias, candidate in PORTS.items() if candidate == port)

    def image_kind(self, alias: str) -> str | None:
        current = _sha(self.images[PORTS[alias]])
        for kind in ("original", "target"):
            if kind == "target" and alias not in provision.BOARD_TARGET_IMAGES:
                continue
            if current == _sha(_image_path(alias, kind).read_bytes()):
                return kind
        return None

    def info(self, alias: str) -> dict:
        kind = self.image_kind(alias)
        if alias in self.unknown_runtime or kind is None:
            raise RuntimeError("synthetic runtime identity unavailable")
        version = self.version_override.get(alias)
        if alias == "Board B":
            if version is None:
                version = "0.1.18" if kind == "original" else "0.1.16"
            return _tx_info(version, self.radios[alias])
        if alias == "Board C":
            return _rawburst_info(alias, "0.1.5", 460800, self.radios[alias])
        if kind == "original":
            return _rawburst_info(alias, version or "0.1.3", 115200, self.radios[alias])
        return _rx_info(self.radios[alias])


class FakeSerial:
    def __init__(self, state: FakeBoardState, port: str):
        self.state = state
        self.port = port
        self.alias = state.alias_for(port)
        self.lines: list[bytes] = []
        self.writes: list[bytes] = []
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.closed = True
        return False

    def reset_input_buffer(self):
        self.lines.clear()

    def _queue_info(self, prefix: bytes = b""):
        value = self.state.info(self.alias)
        self.lines.append(prefix + json.dumps(value).encode("utf-8") + b"\r\n")

    def write(self, payload: bytes):
        self.writes.append(payload)
        self.state.writes.append((self.alias, payload))
        if payload in (b"INFO?\n", b"INFO\n"):
            if self.alias in self.state.unknown_runtime:
                return
            if self.alias == "Board B":
                if payload == b"INFO\n":
                    self._queue_info()
                return
            if self.alias == "Board A" and self.state.image_kind(self.alias) == "target":
                if payload == b"INFO\n":
                    self._queue_info()
                else:
                    self.lines.append(b"ERR unknown command\r\n")
                return
            if payload == b"INFO?\n":
                self._queue_info(b"INFO ")
            elif payload == b"INFO\n":
                # This response makes the wrong protocol probe fail immediately;
                # the real profile-aware query then retries with INFO?.
                self._queue_info()
            return
        if payload == b"TX ESTOP\n" and self.alias == "Board B":
            self.state.radios[self.alias] = "off"
            self.lines.append(
                b"TX_STOPPED reason=emergency-stop radio=off shutdown_checks_passed=1 "
                b"gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 "
                b"wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false\r\n"
            )
            return
        if payload == b"RX DISARM\n" and self.alias == "Board A":
            self.state.radios[self.alias] = "off"
            self.lines.append(b"RX_DISARMED radio=off\r\n")
            return
        if payload == b"OFF\n" and self.alias in {"Board A", "Board C"}:
            self.state.radios[self.alias] = "off"
            self.lines.append(b"OFF ok\r\n")

    def readline(self) -> bytes:
        if self.lines:
            return self.lines.pop(0)
        if self.alias in self.state.unknown_runtime:
            raise TimeoutError("synthetic firmware INFO timeout")
        # Match a pyserial timeout without introducing wall-clock waits.
        return b""


class FakeEsptool:
    def __init__(self, state: FakeBoardState):
        self.state = state
        self.commands: list[list[str]] = []
        self.fail_next_target_write = False

    @staticmethod
    def _result(command: list[str], stdout: str = "", returncode: int = 0):
        return subprocess.CompletedProcess(command, returncode, stdout=stdout, stderr="")

    def __call__(self, command, **_kwargs):
        command = [str(item) for item in command]
        self.commands.append(command)
        if command[-1:] == ["version"]:
            return self._result(command, "esptool.py v4.14.0\n4.14.0\n")
        if "image_info" in command:
            return self._result(command, "Checksum: 0x01 (valid)\n")
        if "flash_id" in command:
            return self._result(command, "Detected flash size: 4MB\n")
        port = command[command.index("--port") + 1]
        alias = self.state.alias_for(port)
        if "read_flash" in command:
            index = command.index("read_flash")
            length = int(command[index + 2], 0)
            path = Path(command[index + 3])
            data = self.state.images[port][:length]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            return self._result(command, f"Read {len(data)} bytes from flash\n")
        if "write_flash" in command:
            image_path = Path(command[-1])
            if self.fail_next_target_write and image_path == provision.BOARD_TARGET_IMAGES.get(alias):
                self.fail_next_target_write = False
                self.state.images[port] = b"interrupted-image"
                self.state.unknown_runtime.add(alias)
                return self._result(command, "synthetic interrupted write\n", returncode=1)
            self.state.images[port] = image_path.read_bytes()
            self.state.unknown_runtime.discard(alias)
            return self._result(command, "Hash of data verified.\n")
        raise AssertionError(f"unexpected fake esptool command: {command}")


class E4HoldoutProvisionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "synthesis"
        self.root.mkdir()
        self.state = FakeBoardState()
        self.runner = FakeEsptool(self.state)

    def _connector(self, port, _baud, **_kwargs):
        return FakeSerial(self.state, port)

    @staticmethod
    def _no_port_validation(_port):
        return None

    def _patch_serial(self):
        return (
            patch.object(provision, "_connect", self._connector),
            patch.object(txcontrol, "_connect", self._connector),
            patch.object(rxwire, "_connect", self._connector),
            patch.object(txcontrol, "validate_candidate", self._no_port_validation),
            patch.object(rxwire, "validate_candidate", self._no_port_validation),
        )

    def test_legacy_board_a_accepts_known_default_baud_without_info_field(self):
        info = _rawburst_info("Board A", "0.1.3", 115200, "off")
        info.pop("serial_baud")
        info.pop("serial_format")

        self.assertTrue(provision._info_is_off("Board A", info, "original"))

    def test_board_c_requires_reported_460800_baud(self):
        info = _rawburst_info("Board C", "0.1.5", 460800, "off")
        self.assertTrue(provision._info_is_off("Board C", info, "original"))

        info.pop("serial_baud")
        self.assertFalse(provision._info_is_off("Board C", info, "original"))

    def test_prepare_and_restore_emit_validator_compatible_receipts(self):
        contexts = self._patch_serial()
        for context in contexts:
            context.start()
            self.addCleanup(context.stop)

        prepared = provision.prepare_e4_holdout(
            self.root, "session-prepare", PORTS,
            "USB leads descend together; the nearby high-current cable route is unchanged and not separately measured",
            command_runner=self.runner,
            serial_connector=self._connector,
            candidate_validator=self._no_port_validation,
        )
        session_path = self.root / "session-prepare" / "session.json"
        self.assertTrue(session_path.is_file())
        self.assertEqual(prepared["schema"], "sdr8266-e4-holdout-session-v1")
        self.assertEqual(prepared["plan_sha256"], txcontrol.E4_HOLDOUT_PLAN_SHA256)
        self.assertTrue(prepared["session"]["preflight_all_radios_off"])
        self.assertEqual(prepared["provisioning"]["port_locators"], PORTS)
        self.assertEqual(prepared["session"]["geometry"]["antenna_center_spacing_cm"], 31)
        self.assertEqual(prepared["session"]["geometry"]["pcb_edge_gap_cm"], 29)
        self.assertEqual(prepared["session"]["geometry"]["cable_route"],
                         "USB leads descend together; the nearby high-current cable route is unchanged and not separately measured")
        txcontrol._validate_holdout_preflight_session(
            prepared["session"], self.root, txcontrol.E4_HOLDOUT_PLAN_SHA256,
        )
        self.assertEqual(
            json.loads((self.root / "session-prepare" / "preflight-device-state.json").read_text())[
                "boards"]["Board B"]["tx_status"]["tx_clock_readback_available"],
            False,
        )
        self.assertEqual(
            json.loads((self.root / "session-prepare" / "board-a-install.json").read_text())[
                "readback_image_sha256"],
            txcontrol.E4_HOLDOUT_TARGET_IMAGES["receiver"],
        )
        self.assertEqual(
            json.loads((self.root / "session-prepare" / "board-b-install.json").read_text())[
                "readback_image_sha256"],
            txcontrol.E4_HOLDOUT_TARGET_IMAGES["source"],
        )
        self.assertEqual(self.state.images[PORTS["Board A"]], provision.BOARD_TARGET_IMAGES["Board A"].read_bytes())
        self.assertEqual(self.state.images[PORTS["Board B"]], provision.BOARD_TARGET_IMAGES["Board B"].read_bytes())
        self.assertEqual(self.state.images[PORTS["Board C"]], provision.BOARD_ORIGINAL_IMAGES["Board C"].read_bytes())

        completed = provision.restore_e4_holdout(
            self.root, session_path, "session-restore", PORTS,
            command_runner=self.runner,
            serial_connector=self._connector,
            candidate_validator=self._no_port_validation,
        )
        self.assertEqual(completed["schema"], "sdr8266-e4-holdout-session-v1")
        self.assertTrue(completed["session"]["postrun_all_radios_off"])
        self.assertTrue(completed["session"]["original_images_restored_and_read_back"])
        self.assertTrue(completed["restoration"]["all_original_application_images_verified"])
        self.assertFalse(completed["restoration"]["board_c_flashed"])
        for alias in PORTS:
            self.assertEqual(self.state.images[PORTS[alias]], provision.BOARD_ORIGINAL_IMAGES[alias].read_bytes())
        preflight_time, postrun_time = txcontrol._validate_holdout_completed_session(
            completed["session"], self.root, txcontrol.E4_HOLDOUT_PLAN_SHA256,
        )
        self.assertLess(preflight_time, postrun_time)
        tx_starts = [payload for _alias, payload in self.state.writes if payload.startswith(b"TX START")]
        self.assertEqual(tx_starts, [])
        self.assertTrue(any("--verify" in cmd for cmd in self.runner.commands if "write_flash" in cmd))
        self.assertTrue(any("--flash_mode" in cmd and "keep" in cmd for cmd in self.runner.commands if "write_flash" in cmd))

    def test_wrong_original_profile_writes_durable_failure_and_never_flashes(self):
        self.state.version_override["Board A"] = "0.1.2"
        with self.assertRaises(provision.E4HoldoutProvisioningError) as raised:
            provision.prepare_e4_holdout(
                self.root, "bad-preflight", PORTS, "unchanged cable route",
                command_runner=self.runner,
                serial_connector=self._connector,
                candidate_validator=self._no_port_validation,
            )
        receipt = json.loads(raised.exception.receipt_path.read_text(encoding="utf-8"))
        self.assertEqual(receipt["schema"], "sdr8266-e4-holdout-preflight-failure-v1")
        self.assertFalse(receipt["target_writes_started"])
        self.assertFalse(any("write_flash" in cmd for cmd in self.runner.commands))
        self.assertEqual(raised.exception.receipt_path.name, "preflight-failure.json")

    def test_failed_target_write_attempts_pinned_original_rollback_after_runtime_loss(self):
        self.runner.fail_next_target_write = True
        contexts = self._patch_serial()
        for context in contexts:
            context.start()
            self.addCleanup(context.stop)
        with self.assertRaises(provision.E4HoldoutProvisioningError) as raised:
            provision.prepare_e4_holdout(
                self.root, "rollback", PORTS, "unchanged cable route",
                command_runner=self.runner,
                serial_connector=self._connector,
                candidate_validator=self._no_port_validation,
            )
        receipt = json.loads(raised.exception.receipt_path.read_text(encoding="utf-8"))
        self.assertEqual(receipt["result"], "FAIL")
        self.assertTrue(receipt["all_attempted_boards_restored_and_off"])
        self.assertEqual(self.state.images[PORTS["Board A"]], provision.BOARD_ORIGINAL_IMAGES["Board A"].read_bytes())
        write_commands = [cmd for cmd in self.runner.commands if "write_flash" in cmd]
        self.assertGreaterEqual(len(write_commands), 2)
        self.assertEqual(Path(write_commands[-1][-1]), provision.BOARD_ORIGINAL_IMAGES["Board A"])
        self.assertEqual(receipt["rollback"]["Board A"]["runtime_identity_before_recovery"],
                         "UNAVAILABLE; pinned app recovery was attempted")

    def test_install_failure_receipt_redacts_serial_port_and_usb_identifiers(self):
        contexts = self._patch_serial()
        for context in contexts:
            context.start()
            self.addCleanup(context.stop)
        injected = False

        def connector(port, baud, **kwargs):
            nonlocal injected
            if (port == PORTS["Board A"] and not injected
                    and self.state.image_kind("Board A") == "target"):
                injected = True
                raise RuntimeError(
                    "serial open failed for A-port USB\\VID_1A86&PID_7523\\private-usb-serial "
                    "serial_number=SECRET123"
                )
            return self._connector(port, baud, **kwargs)

        with self.assertRaises(provision.E4HoldoutProvisioningError) as raised:
            provision.prepare_e4_holdout(
                self.root, "redacted-install-failure", PORTS, "unchanged cable route",
                command_runner=self.runner,
                serial_connector=connector,
                candidate_validator=self._no_port_validation,
            )
        receipt = json.loads(raised.exception.receipt_path.read_text(encoding="utf-8"))
        self.assertEqual(receipt["schema"], "sdr8266-e4-holdout-provision-failure-v1")
        message = receipt["failure"]["message"]
        self.assertNotIn("A-port", message)
        self.assertNotIn("VID_1A86", message)
        self.assertNotIn("private-usb-serial", message)
        self.assertNotIn("SECRET123", message)
        self.assertIn("<current-port>", message)
        self.assertIn("<usb-device-id>", message)
        self.assertIn("serial=<redacted>", message)

    def test_restore_runtime_loss_rejects_wrong_target_image_before_recovery_write(self):
        contexts = self._patch_serial()
        for context in contexts:
            context.start()
            self.addCleanup(context.stop)
        provision.prepare_e4_holdout(
            self.root, "session-prepare", PORTS, "unchanged cable route",
            command_runner=self.runner,
            serial_connector=self._connector,
            candidate_validator=self._no_port_validation,
        )
        write_count_before_restore = sum("write_flash" in cmd for cmd in self.runner.commands)
        # Simulate a remapped locator: INFO is unavailable and this port now
        # reaches a different ESP8266 with the same 4 MiB flash capacity.
        self.state.images[PORTS["Board A"]] = provision.BOARD_TARGET_IMAGES["Board B"].read_bytes()
        self.state.unknown_runtime.add("Board A")

        with self.assertRaises(provision.E4HoldoutProvisioningError) as raised:
            provision.restore_e4_holdout(
                self.root, self.root / "session-prepare" / "session.json", "wrong-target-image",
                PORTS,
                command_runner=self.runner,
                serial_connector=self._connector,
                candidate_validator=self._no_port_validation,
            )
        failure = json.loads(raised.exception.receipt_path.read_text(encoding="utf-8"))
        self.assertEqual(failure["schema"], "sdr8266-e4-holdout-restore-preflight-failure-v1")
        self.assertFalse(failure["original_image_writes_started"])
        write_count_after_restore = sum("write_flash" in cmd for cmd in self.runner.commands)
        self.assertEqual(write_count_after_restore, write_count_before_restore)
        self.assertEqual(
            self.state.images[PORTS["Board A"]],
            provision.BOARD_TARGET_IMAGES["Board B"].read_bytes(),
        )

    def test_restore_runtime_loss_fails_closed_on_corrupt_target_app(self):
        contexts = self._patch_serial()
        for context in contexts:
            context.start()
            self.addCleanup(context.stop)
        provision.prepare_e4_holdout(
            self.root, "session-prepare", PORTS, "unchanged cable route",
            command_runner=self.runner,
            serial_connector=self._connector,
            candidate_validator=self._no_port_validation,
        )
        write_count_before_restore = sum("write_flash" in cmd for cmd in self.runner.commands)
        corrupt = bytearray(provision.BOARD_TARGET_IMAGES["Board A"].read_bytes())
        corrupt[0] ^= 0x01
        self.state.images[PORTS["Board A"]] = bytes(corrupt)
        self.state.unknown_runtime.add("Board A")

        with self.assertRaises(provision.E4HoldoutProvisioningError) as raised:
            provision.restore_e4_holdout(
                self.root, self.root / "session-prepare" / "session.json", "corrupt-target",
                PORTS,
                command_runner=self.runner,
                serial_connector=self._connector,
                candidate_validator=self._no_port_validation,
            )
        failure = json.loads(raised.exception.receipt_path.read_text(encoding="utf-8"))
        self.assertFalse(failure["original_image_writes_started"])
        self.assertEqual(
            sum("write_flash" in cmd for cmd in self.runner.commands),
            write_count_before_restore,
        )
        self.assertEqual(self.state.images[PORTS["Board A"]], bytes(corrupt))
        self.assertIn("differs from its pinned target image", failure["failure"]["message"])

    def test_restore_runtime_loss_uses_matching_prepared_port_map_and_emits_recovery_receipt(self):
        contexts = self._patch_serial()
        for context in contexts:
            context.start()
            self.addCleanup(context.stop)
        prepared = provision.prepare_e4_holdout(
            self.root, "session-prepare", PORTS, "unchanged cable route",
            command_runner=self.runner,
            serial_connector=self._connector,
            candidate_validator=self._no_port_validation,
        )
        self.state.unknown_runtime.add("Board A")

        completed = provision.restore_e4_holdout(
            self.root, self.root / "session-prepare" / "session.json", "session-restore", PORTS,
            command_runner=self.runner,
            serial_connector=self._connector,
            candidate_validator=self._no_port_validation,
        )
        recovery = completed["restoration"]["runtime_loss_recovery_receipts"]["Board A"]
        receipt_path = self.root / recovery["path"]
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        self.assertEqual(receipt["schema"], "sdr8266-e4-holdout-runtime-loss-recovery-v1")
        self.assertEqual(receipt["result"], "PASS")
        self.assertTrue(receipt["port_locator_map_matched"])
        self.assertEqual(receipt["esptool_chip"], "esp8266")
        self.assertEqual(receipt["flash_bytes"], provision.FLASH_BYTES)
        self.assertEqual(
            receipt["target_image_before_recovery_sha256"],
            txcontrol.E4_HOLDOUT_TARGET_IMAGES["receiver"],
        )
        self.assertEqual(
            receipt["target_image_before_recovery_readback"]["sha256"],
            txcontrol.E4_HOLDOUT_TARGET_IMAGES["receiver"],
        )
        self.assertTrue(receipt["readback_verified"])
        self.assertTrue(receipt["radio_off_verified"])
        self.assertEqual(
            self.state.images[PORTS["Board A"]],
            provision.BOARD_ORIGINAL_IMAGES["Board A"].read_bytes(),
        )
        txcontrol._validate_holdout_completed_session(
            completed["session"], self.root, txcontrol.E4_HOLDOUT_PLAN_SHA256,
        )

    def test_restore_runtime_loss_with_changed_port_map_fails_without_recovery_write(self):
        contexts = self._patch_serial()
        for context in contexts:
            context.start()
            self.addCleanup(context.stop)
        provision.prepare_e4_holdout(
            self.root, "session-prepare", PORTS, "unchanged cable route",
            command_runner=self.runner,
            serial_connector=self._connector,
            candidate_validator=self._no_port_validation,
        )
        write_count_before_restore = sum("write_flash" in cmd for cmd in self.runner.commands)
        self.state.unknown_runtime.add("Board A")
        changed_ports = {**PORTS, "Board A": "A-new-port"}

        with self.assertRaises(provision.E4HoldoutProvisioningError) as raised:
            provision.restore_e4_holdout(
                self.root, self.root / "session-prepare" / "session.json", "restore-mismatch",
                changed_ports,
                command_runner=self.runner,
                serial_connector=self._connector,
                candidate_validator=self._no_port_validation,
            )
        failure = json.loads(raised.exception.receipt_path.read_text(encoding="utf-8"))
        self.assertEqual(failure["schema"], "sdr8266-e4-holdout-restore-preflight-failure-v1")
        self.assertFalse(failure["original_image_writes_started"])
        write_count_after_restore = sum("write_flash" in cmd for cmd in self.runner.commands)
        self.assertEqual(write_count_after_restore, write_count_before_restore)
        self.assertEqual(
            self.state.images[PORTS["Board A"]],
            provision.BOARD_TARGET_IMAGES["Board A"].read_bytes(),
        )

    def test_duplicate_ports_and_missing_cable_route_fail_before_output_or_serial(self):
        with self.assertRaisesRegex(ValueError, "distinct current ports"):
            provision.prepare_e4_holdout(
                self.root, "duplicate", {"Board A": "same", "Board B": "same", "Board C": "other"},
                "unchanged cable route", candidate_validator=self._no_port_validation,
            )
        with self.assertRaisesRegex(ValueError, "actual cable route"):
            provision.prepare_e4_holdout(
                self.root, "no-route", PORTS, "  ", candidate_validator=self._no_port_validation,
            )
        self.assertFalse((self.root / "duplicate").exists())
        self.assertFalse((self.root / "no-route").exists())


if __name__ == "__main__":
    unittest.main()
