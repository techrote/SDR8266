from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT / "tools"))

import install_raw32_matched_receivers as installer
import prepare_raw32_preflight as raw32_preflight
from verify_raw32_restoration import verify as verify_restoration
from sdr8266.serialbench import hardware_id_fingerprint, validate_candidate_fingerprint


PORTS = {"A": "COM21", "B": "COM24", "C": "COM12"}
IDENTITIES = {"A": "A" * 64, "B": "B" * 64, "C": "C" * 64}


class Raw32InstallRestoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(dir=ROOT, prefix=".raw32-test-")
        self.root = Path(self.temp.name)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def artifact(self, base: Path, name: str, data: bytes) -> dict:
        base.mkdir(parents=True, exist_ok=True)
        image = base / f"{name}.bin"
        image.write_bytes(data)
        image_hash = hashlib.sha256(data).hexdigest().upper()
        receipt_path = base / f"{name}.json"
        receipt_path.write_text(json.dumps({
            "result": "PASS", "image_header_and_checksum": "PASS",
            "sha256": image_hash, "bytes": len(data),
        }), encoding="utf-8")
        return {
            "image_file": image.relative_to(ROOT).as_posix(),
            "image_sha256": image_hash,
            "image_bytes": len(data),
            "receipt_file": receipt_path.relative_to(ROOT).as_posix(),
            "receipt_sha256": hashlib.sha256(receipt_path.read_bytes()).hexdigest().upper(),
        }

    @staticmethod
    def firmware(alias: str, version: str) -> dict:
        cpu = 160 if alias == "C" and version == "0.1.5" else 80
        raw32 = version == "0.1.7"
        return {
            "firmware": "sdr8266-rawburst", "version": version,
            "chip": "ESP8266EX", "flash_bytes": 4_194_304,
            "cpu_mhz": cpu, "channel": 0, "rx_pll_offset_units": 0,
            "map_safe": True, "radio": "off",
            "raw32_capable": raw32,
            "raw32_encoding": "raw32-le-u32" if raw32 else None,
        }

    def plan_for_install(self) -> tuple[Path, dict]:
        evidence = self.root / "evidence"
        artifacts = {
            "raw32_target": self.artifact(evidence, "raw32", b"raw32-image"),
            "restore_A": self.artifact(evidence, "restore-a", b"restore-a"),
            "restore_C": self.artifact(evidence, "restore-c", b"restore-c"),
        }
        map_path = evidence / "map.json"
        map_path.write_text(json.dumps({"result": "PASS"}), encoding="utf-8")
        plan = {
            "schema": "sdr8266-raw32-matched-receiver-preregistration/1",
            "result": "NOT-RUN",
            "implementation_file_sha256": {},
            "preflight_receipts": {},
            "artifacts": artifacts,
            "raw32_map_receipt": {
                "file": map_path.relative_to(ROOT).as_posix(),
                "sha256": hashlib.sha256(map_path.read_bytes()).hexdigest().upper(),
            },
            "receivers": {
                "A": {"port_at_preflight": PORTS["A"], "usb_identity_sha256": IDENTITIES["A"],
                      "serial_baud_at_preflight": 115200},
                "C": {"port_at_preflight": PORTS["C"], "usb_identity_sha256": IDENTITIES["C"],
                      "serial_baud_at_preflight": 460800},
            },
            "source_profile": {"port_at_preflight": PORTS["B"],
                               "usb_identity_sha256": IDENTITIES["B"]},
        }
        path = self.root / "preregistration.json"
        path.write_text(json.dumps(plan), encoding="utf-8")
        return path, plan

    def test_installer_flashes_A_then_C_with_intermediate_identity_checkpoints(self) -> None:
        plan_path, plan = self.plan_for_install()
        current = {"A": "0.1.3", "C": "0.1.5"}

        def receiver_status(alias: str, port: str, baud: int,
                            identity_sha256: str | None = None) -> dict:
            return {
                "result": "PASS", "device_alias": f"Board {alias}",
                "port": port, "host_baud": baud, "radio_off_verified": True,
                "usb_identity_sha256": identity_sha256,
                "firmware": self.firmware(alias, current[alias]),
            }

        def install_image(port: str, artifact: dict,
                          identity_sha256: str | None = None) -> dict:
            alias = next(alias for alias, selected in PORTS.items() if selected == port)
            current[alias] = "0.1.7"
            return {
                "image_file": artifact["image_file"],
                "image_sha256": artifact["image_sha256"],
                "readback_bytes": artifact["image_bytes"],
                "readback_sha256": artifact["image_sha256"],
                "write_verify": "PASS", "readback_sha256_check": "PASS",
            }

        source_receipt = {
            "result": "PASS", "radio_off_verified": True,
            "shutdown_checks_passed": True,
            "usb_identity_sha256": IDENTITIES["B"],
            "firmware": {"version": "0.1.18", "radio": "off"},
        }
        safe = {
            "A": {"result": "PASS", "radio_off_verified": True,
                  "usb_identity_sha256": IDENTITIES["A"],
                  "firmware": self.firmware("A", "0.1.7")},
            "C": {"result": "PASS", "radio_off_verified": True,
                  "usb_identity_sha256": IDENTITIES["C"],
                  "firmware": self.firmware("C", "0.1.7")},
            "B": {"result": "PASS", "radio_off_verified": True,
                  "usb_identity_sha256": IDENTITIES["B"]},
        }
        output = self.root / "installation.json"
        with (patch.object(installer, "_receiver_status", side_effect=receiver_status),
              patch.object(installer, "_source_status", return_value=source_receipt),
              patch.object(installer, "_install_image", side_effect=install_image),
              patch.object(installer, "_safe_final", return_value=safe),
              patch.object(installer, "_validate_hardware_map", return_value=PORTS)):
            receipt = installer.install(plan_path, output)

        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual([step["board_alias"] for step in receipt["steps"]], ["A", "C"])
        self.assertEqual(receipt["steps"][0]["other_receiver_status"]["firmware"]["version"], "0.1.5")
        self.assertEqual(receipt["steps"][1]["other_receiver_status"]["firmware"]["version"], "0.1.7")
        self.assertTrue(receipt["all_devices_radio_off_verified"])

    def test_preflight_stops_before_opening_ports_when_no_ch340_is_enumerated(self) -> None:
        output = self.root / "preflight"
        with (patch.object(raw32_preflight, "candidates", return_value=[]),
              patch.object(raw32_preflight, "identify_rawburst_port") as receiver,
              patch.object(raw32_preflight, "operate_tx_fixture") as source):
            with self.assertRaisesRegex(RuntimeError, "not enumerated CH340"):
                raw32_preflight.collect(PORTS, output)
        receiver.assert_not_called()
        source.assert_not_called()
        self.assertFalse(output.exists())

    def test_preflight_preserves_initial_failure_and_records_safe_off_closure(self) -> None:
        output = self.root / "preflight-safe-off"
        bridges = [
            {"port": PORTS[alias], "hardware_id": f"USB VID:PID=1A86:7523 SER={alias}"}
            for alias in "ABC"
        ]

        def raw_info(alias: str) -> dict:
            if alias == "A":
                return {**self.firmware(alias, "0.1.3"), "radio": "rx"}
            if alias == "C":
                return {**self.firmware(alias, "0.1.5"),
                        "serial_baud": 460800, "radio": "off"}
            return {
                "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18",
                "chip": "ESP8266EX", "flash_bytes": 4_194_304,
                "channel": 0, "tx_pll_offset_units": 0, "center_mhz": 0,
                "radio": "off", "tone_gate_off_readback": True,
                "tx_clock_readback": False, "wifi_off_readback": True,
                "shutdown_checks_passed": True,
                "capabilities": "rawburst-window",
            }

        def identify(port: str, baud: int) -> dict:
            alias = next(alias for alias, selected in PORTS.items() if selected == port)
            return raw_info(alias)

        def tx(_port: str, _alias: str, action: str) -> dict:
            return {"result": "PASS", "firmware": raw_info("B"),
                    "radio_off_verified": True, "shutdown_checks_passed": True,
                    "scope": "test"}

        def receiver_off(_port: str, _baud: int) -> dict:
            return {"radio_off_verified": True, "centered": True,
                    "firmware": {"radio": "off"}}

        with (patch.object(raw32_preflight, "candidates", return_value=bridges),
              patch("sdr8266.serialbench.candidates", return_value=bridges),
              patch.object(raw32_preflight, "identify_rawburst_port", side_effect=identify),
              patch.object(raw32_preflight, "operate_tx_fixture", side_effect=tx) as operate,
              patch.object(raw32_preflight, "emergency_rawburst_off", side_effect=receiver_off) as off):
            report = raw32_preflight.collect(PORTS, output)

        self.assertEqual(report["result"], "FAIL")
        self.assertFalse(report["preflight_profiles_passed"])
        self.assertTrue(report["all_devices_radio_off_verified"])
        self.assertEqual(report["failures"].keys(), {"A"})
        self.assertEqual(operate.call_args_list[0].args[2], "status")
        self.assertEqual(operate.call_args_list[1].args[2], "estop")
        self.assertEqual(off.call_count, 2)
        board_a = json.loads((output / "board-a.json").read_text(encoding="utf-8"))
        self.assertEqual(board_a["result"], "FAIL")
        self.assertEqual(board_a["preflight_safe_off"]["result"], "PASS")

    def test_preflight_retries_interrupted_same_board_safe_off_once(self) -> None:
        output = self.root / "preflight-safe-off-retry"
        bridges = [
            {"port": PORTS[alias], "hardware_id": f"USB VID:PID=1A86:7523 SER={alias}"}
            for alias in "ABC"
        ]

        def raw_info(alias: str) -> dict:
            if alias == "A":
                return self.firmware(alias, "0.1.3")
            if alias == "C":
                return {**self.firmware(alias, "0.1.5"), "serial_baud": 460800}
            return {
                "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18",
                "chip": "ESP8266EX", "flash_bytes": 4_194_304,
                "channel": 0, "tx_pll_offset_units": 0, "center_mhz": 0,
                "radio": "off", "tone_gate_off_readback": True,
                "tx_clock_readback": False, "wifi_off_readback": True,
                "shutdown_checks_passed": True,
                "capabilities": "rawburst-window",
            }

        def identify(port: str, baud: int) -> dict:
            alias = next(alias for alias, selected in PORTS.items() if selected == port)
            return raw_info(alias)

        def tx(_port: str, _alias: str, action: str) -> dict:
            return {"result": "PASS", "firmware": raw_info("B"),
                    "radio_off_verified": True, "shutdown_checks_passed": True,
                    "action": action, "scope": "test"}

        def receiver_off(_port: str, _baud: int) -> dict:
            return {"radio_off_verified": True, "centered": True,
                    "firmware": {"radio": "off"}}

        safe_status = receiver_off(PORTS["A"], 115200)
        with (patch.object(raw32_preflight, "candidates", return_value=bridges),
              patch("sdr8266.serialbench.candidates", return_value=bridges),
              patch.object(raw32_preflight, "identify_rawburst_port", side_effect=identify),
              patch.object(raw32_preflight, "operate_tx_fixture", side_effect=tx) as operate,
              patch.object(raw32_preflight, "emergency_rawburst_off",
                           side_effect=[KeyboardInterrupt("test interrupt"),
                                        safe_status, safe_status]) as off):
            report = raw32_preflight.collect(PORTS, output)

        self.assertEqual(report["result"], "FAIL")
        self.assertTrue(report["preflight_profiles_passed"])
        self.assertTrue(report["all_devices_radio_off_verified"])
        self.assertEqual(report["safe_off_interruptions"], ["A"])
        self.assertEqual(off.call_count, 3)  # A retry, then C; B has its own ESTOP.
        self.assertEqual(operate.call_args_list[0].args[2], "status")
        self.assertEqual(operate.call_args_list[1].args[2], "estop")
        board_a = json.loads((output / "board-a.json").read_text(encoding="utf-8"))
        self.assertEqual(board_a["preflight_safe_off"]["result"], "PASS")
        self.assertEqual(
            [attempt["result"] for attempt in board_a["preflight_safe_off"]["attempts"]],
            ["INTERRUPTED", "PASS"],
        )

    def test_hardware_fingerprint_is_stable_and_frozen_port_remap_fails_closed(self) -> None:
        hardware_id = "USB VID:PID=1A86:7523   SER=BOARD-A LOCATION=1-2"
        fingerprint = hardware_id_fingerprint(hardware_id)
        self.assertEqual(fingerprint, hardware_id_fingerprint(
            "  USB VID:PID=1A86:7523 SER=BOARD-A LOCATION=1-2  "))
        with patch("sdr8266.serialbench.candidates", return_value=[{
                "port": "COM21", "hardware_id": hardware_id} ]):
            validate_candidate_fingerprint("COM21", fingerprint)
        with patch("sdr8266.serialbench.candidates", return_value=[{
                "port": "COM22", "hardware_id": hardware_id} ]):
            with self.assertRaisesRegex(RuntimeError, "not one unique enumerated"):
                validate_candidate_fingerprint("COM21", fingerprint)
        with patch("sdr8266.serialbench.candidates", return_value=[{
                "port": "COM21", "hardware_id": "USB VID:PID=1A86:7523 SER=BOARD-C"} ]):
            with self.assertRaisesRegex(RuntimeError, "identity changed"):
                validate_candidate_fingerprint("COM21", fingerprint)

    def _restoration_fixture(self):
        folder = self.root / "evidence" / "physical" / "fixture"
        folder.mkdir(parents=True)
        evidence = folder / "artifacts"
        artifacts = {
            "raw32_target": self.artifact(evidence, "raw32", b"target-image"),
            "restore_A": self.artifact(evidence, "restore-a", b"restore-a-image"),
            "restore_C": self.artifact(evidence, "restore-c", b"restore-c-image"),
        }
        for artifact in artifacts.values():
            artifact["image_file"] = Path(artifact["image_file"]).resolve().relative_to(self.root).as_posix()
            artifact["receipt_file"] = Path(artifact["receipt_file"]).resolve().relative_to(self.root).as_posix()
        map_path = folder / "map.json"
        map_path.write_text(json.dumps({"result": "PASS"}), encoding="utf-8")
        plan = {
            "schema": "sdr8266-raw32-matched-receiver-preregistration/1",
            "result": "NOT-RUN", "preflight_receipts": {},
            "artifacts": artifacts,
            "raw32_map_receipt": {
                "file": map_path.relative_to(self.root).as_posix(),
                "sha256": hashlib.sha256(map_path.read_bytes()).hexdigest().upper(),
            },
            "receivers": {
                "A": {"port_at_preflight": PORTS["A"], "usb_identity_sha256": IDENTITIES["A"]},
                "C": {"port_at_preflight": PORTS["C"], "usb_identity_sha256": IDENTITIES["C"]},
            },
            "source_profile": {"port_at_preflight": PORTS["B"],
                               "usb_identity_sha256": IDENTITIES["B"]},
        }
        prereg = folder / "preregistration.json"
        prereg.write_text(json.dumps(plan), encoding="utf-8")
        prereg_hash = hashlib.sha256(prereg.read_bytes()).hexdigest().upper()
        install = {
            "schema": "sdr8266-raw32-matched-receiver-installation/1",
            "result": "PASS", "preregistration_sha256": prereg_hash,
            "ports": PORTS, "installation_order": ["A", "C"],
            "usb_identity_sha256_by_alias": IDENTITIES,
            "identity_chain_passed": True,
            "all_devices_radio_off_verified": True,
            "status_snapshots": {
                "A": {"port": PORTS["A"], "host_baud": 115200,
                      "usb_identity_sha256": IDENTITIES["A"],
                      "radio_off_verified": True,
                      "firmware": self.firmware("A", "0.1.3")},
                "C": {"port": PORTS["C"], "host_baud": 460800,
                      "usb_identity_sha256": IDENTITIES["C"],
                      "radio_off_verified": True,
                      "firmware": self.firmware("C", "0.1.5")},
                "B": {"port": PORTS["B"],
                      "usb_identity_sha256": IDENTITIES["B"],
                      "radio_off_verified": True,
                      "firmware": {"version": "0.1.18", "radio": "off"}},
            },
            "steps": [
                {"board_alias": "A", "port": PORTS["A"],
                 "usb_identity_sha256": IDENTITIES["A"],
                 "flash": {"image_sha256": artifacts["raw32_target"]["image_sha256"],
                           "readback_sha256": artifacts["raw32_target"]["image_sha256"]},
                 "pre_install_status": {"usb_identity_sha256": IDENTITIES["A"]},
                 "post_install_status": {"usb_identity_sha256": IDENTITIES["A"]},
                 "source_status": {"usb_identity_sha256": IDENTITIES["B"]},
                 "other_receiver_status": {
                     "port": PORTS["C"], "usb_identity_sha256": IDENTITIES["C"],
                     "radio_off_verified": True,
                     "firmware": self.firmware("C", "0.1.5"),
                 }},
                {"board_alias": "C", "port": PORTS["C"],
                 "usb_identity_sha256": IDENTITIES["C"],
                 "flash": {"image_sha256": artifacts["raw32_target"]["image_sha256"],
                           "readback_sha256": artifacts["raw32_target"]["image_sha256"]},
                 "pre_install_status": {"usb_identity_sha256": IDENTITIES["C"]},
                 "post_install_status": {"usb_identity_sha256": IDENTITIES["C"]},
                 "source_status": {"usb_identity_sha256": IDENTITIES["B"]},
                 "other_receiver_status": {
                     "port": PORTS["A"], "usb_identity_sha256": IDENTITIES["A"],
                     "radio_off_verified": True,
                     "firmware": self.firmware("A", "0.1.7"),
                 }},
            ],
        }
        install_path = folder / "installation.json"
        install_path.write_text(json.dumps(install), encoding="utf-8")
        install_hash = hashlib.sha256(install_path.read_bytes()).hexdigest().upper()

        def restored(alias: str, version: str, baud: int) -> dict:
            return {
                "result": "PASS", "board_alias": alias, "port": PORTS[alias],
                "usb_identity_sha256": IDENTITIES[alias],
                "image_sha256": artifacts[f"restore_{alias}"]["image_sha256"],
                "readback_sha256": artifacts[f"restore_{alias}"]["image_sha256"],
                "readback_bytes": artifacts[f"restore_{alias}"]["image_bytes"],
                "write_verify": "PASS",
                "post_restore_status": {
                    **self.firmware(alias, version), "serial_baud": baud,
                },
                "radio_off_verified": True,
                "centered": True,
            }

        restoration_path = folder / "restoration.json"
        run_path = folder / "run-order.json"
        run = {"preregistration_sha256": prereg_hash, "result": "FAIL",
               "usb_identity_sha256_by_alias": IDENTITIES,
               "installation_receipt_file": install_path.relative_to(self.root).as_posix(),
               "installation_receipt_sha256": install_hash}
        run_path.write_text(json.dumps(run), encoding="utf-8")
        run_hash = hashlib.sha256(run_path.read_bytes()).hexdigest().upper()
        final = {
            "A": {"result": "PASS", "radio_off_verified": True,
                  "port": PORTS["A"], "usb_identity_sha256": IDENTITIES["A"],
                  "firmware": self.firmware("A", "0.1.3")},
            "C": {"result": "PASS", "radio_off_verified": True,
                  "port": PORTS["C"], "usb_identity_sha256": IDENTITIES["C"],
                  "firmware": {**self.firmware("C", "0.1.5"), "serial_baud": 460800}},
            "B": {"result": "PASS", "port": PORTS["B"],
                  "usb_identity_sha256": IDENTITIES["B"],
                  "radio_off_verified": True, "shutdown_checks_passed": True,
                  "firmware": {"version": "0.1.18", "radio": "off",
                               "tone_gate_off_readback": True, "tx_clock_readback": False,
                               "wifi_off_readback": True}},
        }
        restoration = {
            "schema": "sdr8266-raw32-matched-receiver-restoration/1",
            "result": "PASS", "preregistration_sha256": prereg_hash,
            "usb_identity_sha256_by_alias": IDENTITIES,
            "installation_receipt_file": install_path.relative_to(self.root).as_posix(),
            "installation_receipt_sha256": install_hash,
            "run_order_file": run_path.relative_to(self.root).as_posix(),
            "run_order_sha256": run_hash,
            "receivers_restored_to_preregistered_profiles": True,
            "all_devices_radio_off_verified": True,
            "restorations": {
                "A": restored("A", "0.1.3", 115200),
                "C": restored("C", "0.1.5", 460800),
            },
            "final_status": final,
        }
        restoration_path.write_text(json.dumps(restoration), encoding="utf-8")
        return prereg, install_path, restoration_path, run_path

    def test_restoration_verifier_keeps_failed_capture_separate_from_safe_closure(self) -> None:
        prereg, installation, restoration, run_order = self._restoration_fixture()
        report = verify_restoration(prereg, installation, restoration, run_order)
        self.assertEqual(report["result"], "PASS")
        self.assertEqual(report["session_safe_off_and_restoration"], "PASS")
        self.assertEqual(report["capture_run_result"], "FAIL")
        self.assertEqual(report["scientific_disposition"], "NOT-QUALIFIED")

    def test_restoration_verifier_rejects_flash_readback_mismatch(self) -> None:
        prereg, installation, restoration, run_order = self._restoration_fixture()
        value = json.loads(restoration.read_text(encoding="utf-8"))
        value["restorations"]["C"]["readback_sha256"] = "0" * 64
        restoration.write_text(json.dumps(value), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Board C restoration"):
            verify_restoration(prereg, installation, restoration, run_order)


if __name__ == "__main__":
    unittest.main()
