from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
import base64
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "python"))

import run_rawburst019canary as runner  # noqa: E402


IDENTITIES = {
    "A": "A" * 64,
    "B": "B" * 64,
    "C": "C" * 64,
}
PORTS = {"A": "COM31", "B": "COM32", "C": "COM33"}
COMMIT = "1234567890abcdef1234567890abcdef12345678"
EXPECTED_PAYLOAD = b"".join(word.to_bytes(4, "little") for word in runner.EXPECTED_WORDS)


class CanarySerialOpenTests(unittest.TestCase):
    def test_deasserts_control_lines_before_opening_target_port(self) -> None:
        events = []

        class SerialProbe:
            def __init__(self, **kwargs):
                events.append(("init", kwargs))
                self._dtr = True
                self._rts = True
                self._port = None

            @property
            def dtr(self):
                return self._dtr

            @dtr.setter
            def dtr(self, value):
                self._dtr = value
                events.append(("dtr", value))

            @property
            def rts(self):
                return self._rts

            @rts.setter
            def rts(self, value):
                self._rts = value
                events.append(("rts", value))

            @property
            def port(self):
                return self._port

            @port.setter
            def port(self, value):
                self._port = value
                events.append(("port", value))

            def open(self):
                self.is_open = True
                events.append(("open", self._dtr, self._rts, self._port))

        module = type("SerialModule", (), {"Serial": SerialProbe})
        opened = runner._open_canary_serial(module, "COM31")

        self.assertIsInstance(opened, SerialProbe)
        self.assertEqual(events[0][0], "init")
        self.assertIsNone(events[0][1]["port"])
        self.assertEqual(events[1:], [
            ("dtr", False), ("rts", False), ("port", "COM31"),
            ("open", False, False, "COM31"),
        ])


def _firmware(alias: str, *, radio: str = "off") -> dict:
    if alias == "A":
        return {"firmware": "sdr8266-rawburst", "version": "0.1.3", "cpu_mhz": 80,
                "chip": "ESP8266EX", "flash_bytes": 4_194_304, "channel": 0,
                "rx_pll_offset_units": 0, "map_safe": True, "radio": radio,
                "serial_baud": 115200}
    if alias == "C":
        return {"firmware": "sdr8266-rawburst", "version": "0.1.5", "cpu_mhz": 160,
                "chip": "ESP8266EX", "flash_bytes": 4_194_304, "channel": 0,
                "rx_pll_offset_units": 0, "map_safe": True, "radio": radio,
                "serial_baud": 460800}
    return {"firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18",
            "chip": "ESP8266EX", "flash_bytes": 4_194_304, "channel": 0,
            "center_mhz": 0, "tx_pll_offset_units": 0, "radio": radio,
            "tone_gate_off_readback": True, "tx_clock_readback": False,
            "wifi_off_readback": True, "shutdown_checks_passed": True,
            "capabilities": "fixed-toneburst,rawburst-window"}


def _source_status():
    return {"result": "PASS", "action": "status", "radio_off_verified": True,
            "shutdown_checks_passed": True, "firmware": _firmware("B")}


def _receiver_status(alias: str):
    version, baud = (("0.1.3", 115200) if alias == "A" else ("0.1.5", 460800))
    return {"result": "PASS", "device_alias": f"Board {alias}", "port": PORTS[alias],
            "usb_identity_sha256": IDENTITIES[alias], "host_baud": baud,
            "firmware": _firmware(alias), "radio_off_verified": True}


def _preflight_fixture(root: Path, now: datetime):
    directory = root / "evidence" / "preflight"
    directory.mkdir(parents=True)
    receipts: dict[str, str] = {}
    committed: dict[Path, bytes] = {}
    for alias in "ABC":
        if alias == "B":
            row = {
                "result": "PASS", "device_alias": "Board B", "port": PORTS[alias],
                "usb_identity_sha256": IDENTITIES[alias], "created_utc": now.isoformat(),
                "action": "status", "capture_started": False, "rf_stimulus_used": False,
                "radio_off_verified_at_collection_end": True,
                "preflight_safe_off": {"result": "PASS", "radio_off_verified": True},
                "firmware": _firmware("B"), "radio_off_verified": True,
                "shutdown_checks_passed": True,
            }
        else:
            baud = 115200 if alias == "A" else 460800
            row = {
                "result": "PASS", "device_alias": f"Board {alias}", "port": PORTS[alias],
                "usb_identity_sha256": IDENTITIES[alias], "created_utc": now.isoformat(),
                "host_serial": {"baud": baud, "format": "8N1"},
                "firmware": _firmware(alias), "capture_started": False,
                "rf_stimulus_used": False, "radio_off_verified_at_collection_end": True,
                "preflight_safe_off": {"result": "PASS", "radio_off_verified": True},
            }
        filename = f"board-{alias.lower()}.json"
        child = directory / filename
        child.write_text(json.dumps(row), encoding="utf-8")
        committed[child.resolve()] = child.read_bytes()
        receipts[alias] = filename
    safe_off = {
        alias: {"result": "PASS", "radio_off_verified": True,
                "port": PORTS[alias], "usb_identity_sha256": IDENTITIES[alias]}
        for alias in "ABC"
    }
    collection = {
        "schema": "sdr8266-raw32-preflight-collection/1", "result": "PASS",
        "created_utc": now.isoformat(), "selected_ports": PORTS,
        "usb_identity_sha256_by_alias": IDENTITIES, "receipts": receipts,
        "preflight_profiles_passed": True, "all_devices_radio_off_verified": True,
        "preflight_safe_off": safe_off,
    }
    path = directory / "collection.json"
    path.write_text(json.dumps(collection), encoding="utf-8")
    committed[path.resolve()] = path.read_bytes()
    return path, committed


class PreflightValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "repo"
        self.root.mkdir()
        self.now = datetime(2026, 12, 2, 18, 0, tzinfo=timezone.utc)
        self.collection, self.committed = _preflight_fixture(self.root, self.now)
        self.root_patch = mock.patch.object(runner, "ROOT", self.root)
        self.root_patch.start()

    def tearDown(self) -> None:
        self.root_patch.stop()
        self.temp.cleanup()

    def _committed_bytes(self, path: Path, commit: str) -> bytes:
        self.assertEqual(commit, COMMIT)
        return self.committed[path.resolve()]

    def test_committed_fresh_a_b_c_profiles_bind_ports_and_receipts(self) -> None:
        binding = runner.validate_preflight(
            self.collection, now=self.now + timedelta(minutes=4), commit=COMMIT,
            committed_bytes=self._committed_bytes)
        self.assertEqual(binding["ports"], PORTS)
        self.assertEqual(binding["usb_identity_sha256_by_alias"], IDENTITIES)
        self.assertEqual(set(binding["board_receipts"]), set("ABC"))
        self.assertEqual(binding["age_seconds"], 240.0)

    def test_preflight_older_than_thirty_minutes_fails_closed(self) -> None:
        with self.assertRaisesRegex(ValueError, "30 minutes"):
            runner.validate_preflight(
                self.collection, now=self.now + timedelta(minutes=31), commit=COMMIT,
                committed_bytes=self._committed_bytes)

    def test_changed_uncommitted_receipt_fails_closed(self) -> None:
        board_a = self.collection.parent / "board-a.json"
        board_a.write_text(board_a.read_text(encoding="utf-8") + " ", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "committed bytes"):
            runner.validate_preflight(
                self.collection, now=self.now, commit=COMMIT,
                committed_bytes=self._committed_bytes)

    def test_wrong_board_profile_fails_closed(self) -> None:
        collection = json.loads(self.collection.read_text(encoding="utf-8"))
        board_c_path = self.collection.parent / "board-c.json"
        board_c = json.loads(board_c_path.read_text(encoding="utf-8"))
        board_c["firmware"]["cpu_mhz"] = 80
        board_c_path.write_text(json.dumps(board_c), encoding="utf-8")
        self.committed[board_c_path.resolve()] = board_c_path.read_bytes()
        with self.assertRaisesRegex(ValueError, "RAWBURST 0.1.5"):
            runner.validate_preflight(
                self.collection, now=self.now, commit=COMMIT,
                committed_bytes=self._committed_bytes)


class FakeOps:
    def __init__(self, *, fail_at: str | None = None):
        self.actions: list[str] = []
        self.fail_at = fail_at

    def validate(self, port: str, identity: str) -> None:
        self.actions.append(f"fingerprint:{port}")
        if self.fail_at == f"fingerprint:{port}":
            raise RuntimeError("fingerprint mismatch")

    def receiver(self, alias: str, port: str, identity: str, version: str, baud: int):
        self.actions.append(f"status:{alias}:{version}")
        if self.fail_at == f"status:{alias}":
            raise RuntimeError(f"status failed on {alias}")
        return _receiver_status(alias)

    def source(self, port: str, identity: str):
        self.actions.append("status:B")
        if self.fail_at == "status:B":
            raise RuntimeError("Board B status failed")
        return _source_status()

    def install(self, port: str, artifact: dict, identity: str):
        action = "restore:A" if artifact.get("image_sha256") == runner.RESTORE_SHA256 else "install:A"
        self.actions.append(action)
        if self.fail_at == action:
            raise RuntimeError(f"{action} failed")
        return {"write_verify": "PASS", "readback_sha256_check": "PASS",
                "readback_bytes": artifact["image_bytes"],
                "readback_sha256": artifact["image_sha256"]}

    def read_app_image(self, port: str, artifact: dict, identity: str):
        self.actions.append("readback:A")
        mismatch = self.fail_at == "readback-mismatch"
        observed_hash = "0" * 64 if mismatch else runner.RESTORE_SHA256
        return {
            "result": "FAIL" if mismatch else "PASS",
            "operation": "read-only app-image readback", "read_only": True,
            "device_alias": "Board A", "port": port,
            "usb_identity_sha256": identity,
            "image_file": artifact["image_file"],
            "expected_sha256": runner.RESTORE_SHA256,
            "expected_bytes": runner.RESTORE_BYTES,
            "readback_sha256": observed_hash,
            "readback_bytes": runner.RESTORE_BYTES,
            "match_expected": not mismatch, "esptool_result": "PASS",
            "command": [sys.executable, "-m", "esptool", "--chip", "esp8266",
                        "--port", port, "--baud", "115200", "read_flash", "0x0",
                        f"0x{runner.RESTORE_BYTES:X}",
                        r"C:\Temp\board-a-app-image.bin"],
        }

    def canary(self, port: str, identity: str, output_dir: Path, timeout_s: float):
        self.actions.append("CANARY")
        if self.fail_at == "CANARY":
            raise RuntimeError("CANARY transport rejected")
        payload = EXPECTED_PAYLOAD
        crc = zlib.crc32(payload) & 0xFFFFFFFF
        identity_info = {
            "firmware": "sdr8266-rawburst", "version": runner.TARGET_VERSION,
            "cpu_mhz": 80, "serial_baud": 115200, "serial_format": "8N1",
            "radio": "off", "channel": 0, "rx_pll_offset_units": 0,
            "raw32_capable": True, "raw32_encoding": "raw32-le-u32", "map_safe": True,
        }
        target_rx = (
            b"INFO " + json.dumps(identity_info).encode("ascii") + b"\n" +
            f"RAW32DATA 5 {crc:08x} 0 0\n".encode("ascii") + payload +
            f"CANARYEND count=5 crc32={crc:08x} radio_off=1\n".encode("ascii")
        )
        host_tx = b"INFO?\nCANARY\n"
        events = []
        for direction, content in (("host-tx", b"INFO?\n"), ("host-tx", b"CANARY\n"),
                                   ("target-rx", target_rx)):
            events.append({"monotonic_ns": 1, "direction": direction,
                           "bytes": len(content),
                           "sha256": hashlib.sha256(content).hexdigest().upper(),
                           "base64": base64.b64encode(content).decode("ascii")})
        transcript = "".join(json.dumps(event, sort_keys=True) + "\n" for event in events).encode()
        artifacts = {
            "canary-payload.raw32": payload,
            "canary-host-tx.bin": host_tx,
            "canary-target-rx.bin": target_rx,
            "canary-transcript.jsonl": transcript,
        }
        for name, value in artifacts.items():
            (output_dir / name).write_bytes(value)
        return {
            "result": "PASS", "transport_qualified": True,
            "physical_sample_field_semantics": "not qualified", "count": 5,
            "crc32": f"{crc:08X}", "radio_off": True,
            "host_commands": ["INFO?", "CANARY"], "payload_file": "canary-payload.raw32",
            "payload_bytes": len(payload), "capture_started": False, "tx_started": False,
            "rf_stimulus_used": False,
            "hashes": {
                "payload_sha256": hashlib.sha256(artifacts["canary-payload.raw32"]).hexdigest().upper(),
                "host_tx_sha256": hashlib.sha256(artifacts["canary-host-tx.bin"]).hexdigest().upper(),
                "target_rx_sha256": hashlib.sha256(artifacts["canary-target-rx.bin"]).hexdigest().upper(),
                "transcript_sha256": hashlib.sha256(artifacts["canary-transcript.jsonl"]).hexdigest().upper(),
            },
        }

    def safe_off(self, alias: str, port: str, identity: str, baud: int):
        self.actions.append(f"OFF:{alias}")
        return {"result": "PASS", "radio_off_verified": True,
                "firmware": _firmware(alias)}

    def resolve(self, identities: dict[str, str]):
        return dict(PORTS)

    def as_runner_ops(self):
        return runner.HardwareOps(
            validate_fingerprint=self.validate,
            receiver_status=self.receiver,
            source_status=self.source,
            read_app_image=self.read_app_image,
            install_image=self.install,
            run_canary=self.canary,
            safe_receiver_off=self.safe_off,
            resolve_ports=self.resolve,
        )


class OneShotRunnerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "repo"
        self.root.mkdir()
        self.specimen = self.root / "specimens" / "rawburst019canary"
        self.runs = self.specimen / "runs"
        self.runs.mkdir(parents=True)
        self.build_receipt = self.specimen / "qualification-build-receipt.json"
        self.build_receipt.write_text("{}", encoding="utf-8")
        self.root_patch = mock.patch.object(runner, "ROOT", self.root)
        self.specimen_patch = mock.patch.object(runner, "SPECIMEN", self.specimen)
        self.build_patch = mock.patch.object(runner, "BUILD_RECEIPT", self.build_receipt)
        self.root_patch.start()
        self.specimen_patch.start()
        self.build_patch.start()
        self.now = datetime(2026, 12, 2, 18, 0, tzinfo=timezone.utc)
        self.preflight = {
            "file": "evidence/preflight/collection.json", "sha256": "F" * 64,
            "commit": COMMIT, "ports": dict(PORTS),
            "usb_identity_sha256_by_alias": dict(IDENTITIES),
            "board_receipts": {},
        }
        self.target = {"image_file": "target.bin", "image_sha256": "TARGET",
                       "image_bytes": 300000}
        self.restore = {"image_file": runner.RESTORE_IMAGE.as_posix(),
                        "image_sha256": runner.RESTORE_SHA256,
                        "image_bytes": runner.RESTORE_BYTES}

    def tearDown(self) -> None:
        self.build_patch.stop()
        self.specimen_patch.stop()
        self.root_patch.stop()
        self.temp.cleanup()

    def test_one_shot_installs_only_a_then_canary_then_restores_and_checks_all_off(self) -> None:
        ops = FakeOps()
        run_dir = self.runs / "run-success"
        run_dir.mkdir()
        state = runner.execute_one_shot(
            self.preflight, self.target, self.restore, run_dir, ops.as_runner_ops())
        self.assertEqual(state["result"], "PASS")
        self.assertTrue(state["restore_verified"])
        self.assertTrue(state["all_devices_radio_off_verified"])
        self.assertEqual(state["pre_target_app_image_check"]["result"], "PASS")
        self.assertTrue(state["pre_target_app_image_check"]["read_only"])
        self.assertEqual(state["pre_target_app_image_check"]["readback_sha256"],
                         runner.RESTORE_SHA256)
        self.assertIn("read_flash", state["pre_target_app_image_check"]["command"])
        self.assertNotIn("write_flash", state["pre_target_app_image_check"]["command"])
        self.assertEqual([action for action in ops.actions if action.startswith("install:") or
                          action.startswith("restore:")], ["install:A", "restore:A"])
        self.assertLess(ops.actions.index("readback:A"), ops.actions.index("install:A"))
        self.assertEqual(ops.actions.count("CANARY"), 1)
        self.assertIn("OFF:A", ops.actions)
        self.assertIn("OFF:C", ops.actions)
        self.assertIn("status:B", ops.actions)
        self.assertFalse(any("CAPTURE" in action or "TX START" in action or
                             "TX ARM" in action or "INIT" in action for action in ops.actions))

    def test_canary_failure_stops_data_path_but_still_restores_a(self) -> None:
        ops = FakeOps(fail_at="CANARY")
        run_dir = self.runs / "run-canary-failure"
        run_dir.mkdir()
        state = runner.execute_one_shot(
            self.preflight, self.target, self.restore, run_dir, ops.as_runner_ops())
        self.assertEqual(state["result"], "FAIL")
        self.assertTrue(state["restore_verified"])
        self.assertFalse(state["restore_required"])
        self.assertIn("restore:A", ops.actions)
        self.assertEqual(ops.actions.count("CANARY"), 1)

    def test_partial_target_install_failure_still_restores_a_and_skips_canary(self) -> None:
        ops = FakeOps(fail_at="install:A")
        run_dir = self.runs / "run-install-failure"
        run_dir.mkdir()
        state = runner.execute_one_shot(
            self.preflight, self.target, self.restore, run_dir, ops.as_runner_ops())
        self.assertEqual(state["result"], "FAIL")
        self.assertTrue(state["restore_verified"])
        self.assertEqual(ops.actions.count("CANARY"), 0)
        self.assertEqual(ops.actions.count("restore:A"), 1)

    def test_pre_install_failure_does_not_flash_or_require_restore(self) -> None:
        ops = FakeOps(fail_at="status:A")
        run_dir = self.runs / "run-preinstall-failure"
        run_dir.mkdir()
        state = runner.execute_one_shot(
            self.preflight, self.target, self.restore, run_dir, ops.as_runner_ops())
        self.assertEqual(state["result"], "FAIL")
        self.assertFalse(state["install_attempted"])
        self.assertFalse(state["restore_required"])
        self.assertNotIn("install:A", ops.actions)
        self.assertNotIn("CANARY", ops.actions)

    def test_original_image_mismatch_fails_before_flash_without_overwriting_a(self) -> None:
        ops = FakeOps(fail_at="readback-mismatch")
        run_dir = self.runs / "run-original-image-mismatch"
        run_dir.mkdir()
        state = runner.execute_one_shot(
            self.preflight, self.target, self.restore, run_dir, ops.as_runner_ops())
        self.assertEqual(state["result"], "FAIL")
        self.assertEqual(state["pre_target_app_image_check"]["result"], "FAIL")
        self.assertFalse(state["install_attempted"])
        self.assertFalse(state["restore_required"])
        self.assertFalse(state["restore_verified"])
        self.assertNotIn("install:A", ops.actions)
        self.assertNotIn("restore:A", ops.actions)
        self.assertNotIn("CANARY", ops.actions)
        self.assertNotIn("preflight_consumption_file", state)

    def test_restore_only_recovery_does_not_repeat_install_or_canary(self) -> None:
        run_dir = self.runs / "run-recovery"
        run_dir.mkdir()
        state = {
            "schema": runner.SCHEMA, "result": "FAIL", "install_attempted": True,
            "restore_required": True, "restore_verified": False,
            "canary": None, "preflight": self.preflight,
        }
        (run_dir / "run-state.json").write_text(json.dumps(state), encoding="utf-8")
        ops = FakeOps()
        with mock.patch.object(runner, "validate_preflight", return_value=self.preflight), \
             mock.patch.object(runner, "validate_restore_artifact", return_value=self.restore):
            result = runner.restore_only(run_dir, ops=ops.as_runner_ops())
        self.assertEqual(result["recovery_result"], "PASS")
        self.assertEqual(ops.actions.count("restore:A"), 1)
        self.assertNotIn("install:A", ops.actions)
        self.assertNotIn("CANARY", ops.actions)


if __name__ == "__main__":
    unittest.main()
