from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.extend((str(ROOT / "tools"), str(ROOT / "python")))

from recover_raw32_legacy_baud import (  # noqa: E402
    _legacy_baud_evidence,
    _validate_run_order,
)
from verify_raw32_legacy_baud_recovery import verify  # noqa: E402

PORTS = {"A": "COM21", "B": "COM24", "C": "COM12"}
IDENTITIES = {"A": "A" * 64, "B": "B" * 64, "C": "C" * 64}


class LegacyBaudRecoveryTests(unittest.TestCase):
    def test_known_a_013_profile_uses_probe_baud_without_faking_firmware_field(self) -> None:
        evidence = _legacy_baud_evidence("A", {"version": "0.1.3"}, {}, 115200)
        self.assertEqual(
            evidence, "UNAVAILABLE_LEGACY_PROFILE; status response received at probe baud")

    def test_reported_baud_must_match_probe(self) -> None:
        self.assertEqual(
            _legacy_baud_evidence("C", {"version": "0.1.5", "serial_baud": 460800},
                                  {"serial_baud": 460800}, 460800),
            "FIRMWARE_REPORTED")
        with self.assertRaisesRegex(ValueError, "firmware-reported"):
            _legacy_baud_evidence("C", {"version": "0.1.5", "serial_baud": 115200},
                                  {"serial_baud": 460800}, 460800)

    def test_absent_baud_is_rejected_outside_known_legacy_profile(self) -> None:
        with self.assertRaisesRegex(ValueError, "no acceptable"):
            _legacy_baud_evidence("C", {"version": "0.1.5"}, {}, 460800)
        with self.assertRaisesRegex(ValueError, "no acceptable"):
            _legacy_baud_evidence("A", {"version": "0.1.3"},
                                  {"serial_baud": 115200}, 115200)

    def test_recovery_admission_requires_complete_frozen_identity_schedule(self) -> None:
        schedule = ["A", "C", "C", "A", "A", "C"]
        implementations = {"source.py": "F" * 64}
        order = {
            "schema": "sdr8266-raw32-matched-receiver-run-order/1",
            "result": "PASS", "usb_identity_sha256_by_alias": IDENTITIES,
            "implementation_file_sha256": implementations,
            "expected_schedule": schedule, "completed_schedule": schedule,
            "captures": [{
                "result": "PASS", "sequence": index, "receiver_alias": alias,
                "receiver_port_at_preflight": PORTS[alias],
                "receiver_usb_identity_sha256": IDENTITIES[alias],
                "source_alias": "B", "source_port_at_preflight": PORTS["B"],
                "source_usb_identity_sha256": IDENTITIES["B"],
                "capture_encoding": "raw32", "sample_count": 2048,
                "source_stop_verified": True,
                "capture_end_checks": {"changed": 2048, "outside": 0,
                                        "guard": 0, "radio_off": 1},
            } for index, alias in enumerate(schedule, start=1)],
        }
        _validate_run_order(order, PORTS, IDENTITIES, implementations)
        wrong_identity = json.loads(json.dumps(order))
        wrong_identity["usb_identity_sha256_by_alias"]["A"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "device map"):
            _validate_run_order(wrong_identity, PORTS, IDENTITIES, implementations)
        incomplete = json.loads(json.dumps(order))
        incomplete["captures"].pop()
        with self.assertRaisesRegex(ValueError, "device map"):
            _validate_run_order(incomplete, PORTS, IDENTITIES, implementations)

    def _fixture(self) -> tuple[Path, Path, Path, Path, Path, Path]:
        temp = tempfile.TemporaryDirectory(dir=ROOT, prefix=".raw32-legacy-baud-test-")
        self.addCleanup(temp.cleanup)
        repo = Path(temp.name)
        evidence = repo / "evidence" / "physical" / "fixture"
        evidence.mkdir(parents=True)
        plan_path = evidence / "preregistration.json"
        image_a = evidence / "restore-a.bin"
        image_c = evidence / "restore-c.bin"
        image_a.write_bytes(b"original-a")
        image_c.write_bytes(b"original-c")

        def digest(path: Path) -> str:
            return hashlib.sha256(path.read_bytes()).hexdigest().upper()

        def artifact(image: Path, name: str) -> dict:
            receipt_path = evidence / f"{name}.json"
            receipt_path.write_text(json.dumps({
                "result": "PASS", "image_header_and_checksum": "PASS",
                "sha256": digest(image), "bytes": image.stat().st_size,
            }), encoding="utf-8")
            return {
                "image_file": image.relative_to(repo).as_posix(),
                "image_sha256": digest(image), "image_bytes": image.stat().st_size,
                "receipt_file": receipt_path.relative_to(repo).as_posix(),
                "receipt_sha256": digest(receipt_path),
            }

        a_artifact = artifact(image_a, "build-a")
        c_artifact = artifact(image_c, "build-c")
        identities = {"A": "A" * 64, "B": "B" * 64, "C": "C" * 64}
        ports = {"A": "COM21", "B": "COM24", "C": "COM12"}
        source_path = evidence / "source.py"
        source_path.write_text("pass\n", encoding="utf-8")
        map_path = evidence / "raw32-map.json"
        map_path.write_text(json.dumps({"result": "PASS"}), encoding="utf-8")
        plan = {
            "schema": "sdr8266-raw32-matched-receiver-preregistration/1",
            "result": "NOT-RUN",
            "implementation_file_sha256": {
                source_path.relative_to(repo).as_posix(): digest(source_path)},
            "preflight_receipts": {},
            "raw32_map_receipt": {
                "file": map_path.relative_to(repo).as_posix(), "sha256": digest(map_path)},
            "receivers": {
                "A": {"usb_identity_sha256": identities["A"],
                      "port_at_preflight": ports["A"]},
                "C": {"usb_identity_sha256": identities["C"],
                      "port_at_preflight": ports["C"]},
            },
            "source_profile": {"usb_identity_sha256": identities["B"],
                               "port_at_preflight": ports["B"]},
            "artifacts": {"restore_A": a_artifact, "restore_C": c_artifact},
        }
        plan_path.write_text(json.dumps(plan), encoding="utf-8")
        prereg_hash = digest(plan_path)
        installation_path = evidence / "installation.json"
        installation_path.write_text(json.dumps({
            "schema": "sdr8266-raw32-matched-receiver-installation/1",
            "result": "PASS", "preregistration_sha256": prereg_hash,
            "usb_identity_sha256_by_alias": identities,
            "ports": ports, "installation_order": ["A", "C"],
            "identity_chain_passed": True, "all_devices_radio_off_verified": True,
        }), encoding="utf-8")
        install_hash = digest(installation_path)
        run_path = evidence / "run-order.json"
        schedule = ["A", "C", "C", "A", "A", "C"]
        run_path.write_text(json.dumps({
            "schema": "sdr8266-raw32-matched-receiver-run-order/1",
            "result": "PASS",
            "preregistration_sha256": prereg_hash,
            "installation_receipt_sha256": install_hash,
            "usb_identity_sha256_by_alias": identities,
            "implementation_file_sha256": plan["implementation_file_sha256"],
            "expected_schedule": schedule, "completed_schedule": schedule,
            "captures": [{
                "result": "PASS", "sequence": index, "receiver_alias": alias,
                "receiver_port_at_preflight": ports[alias],
                "receiver_usb_identity_sha256": identities[alias],
                "source_alias": "B", "source_port_at_preflight": ports["B"],
                "source_usb_identity_sha256": identities["B"],
                "capture_encoding": "raw32", "sample_count": 2048,
                "source_stop_verified": True,
                "capture_end_checks": {"changed": 2048, "outside": 0,
                                        "guard": 0, "radio_off": 1},
            } for index, alias in enumerate(schedule, start=1)],
        }), encoding="utf-8")
        run_hash = digest(run_path)
        failed_path = evidence / "failed-restoration.json"
        failed_path.write_text(json.dumps({
            "schema": "sdr8266-raw32-matched-receiver-restoration/1",
            "result": "FAIL", "preregistration_sha256": prereg_hash,
            "installation_receipt_sha256": install_hash, "run_order_sha256": run_hash,
            "usb_identity_sha256_by_alias": identities,
            "restoration_errors": {"A": {
                "message": "Board A restored firmware/status profile did not pass"}},
            "restorations": {"C": {
                "result": "PASS", "port": ports["C"],
                "usb_identity_sha256": identities["C"],
                "image_sha256": c_artifact["image_sha256"],
                "readback_sha256": c_artifact["image_sha256"],
                "readback_bytes": c_artifact["image_bytes"], "write_verify": "PASS",
                "post_restore_status": {
                    "firmware": "sdr8266-rawburst", "version": "0.1.5",
                    "chip": "ESP8266EX", "flash_bytes": 4_194_304, "cpu_mhz": 160,
                    "serial_baud": 460800, "channel": 0, "rx_pll_offset_units": 0,
                    "map_safe": True, "radio": "off"}}},
        }), encoding="utf-8")
        failed_hash = digest(failed_path)
        info_a = {
            "firmware": "sdr8266-rawburst", "version": "0.1.3",
            "chip": "ESP8266EX", "flash_bytes": 4_194_304, "cpu_mhz": 80,
            "channel": 0, "rx_pll_offset_units": 0, "map_safe": True, "radio": "off",
        }
        recovered = {
            "schema": "sdr8266-raw32-matched-receiver-legacy-baud-recovery/1",
            "result": "PASS", "preregistration_sha256": prereg_hash,
            "implementation_file_sha256": plan["implementation_file_sha256"],
            "installation_receipt_sha256": install_hash,
            "failed_restoration_receipt_sha256": failed_hash,
            "run_order_sha256": run_hash, "usb_identity_sha256_by_alias": identities,
            "recovered_board_A": {
                "result": "PASS", "board_alias": "A", "port": ports["A"],
                "usb_identity_sha256": identities["A"],
                "image_sha256": a_artifact["image_sha256"],
                "readback_sha256": a_artifact["image_sha256"],
                "image_bytes": a_artifact["image_bytes"],
                "readback_bytes": a_artifact["image_bytes"], "write_verify": "PASS",
                "status_probe_baud": 115200, "firmware_serial_baud": None,
                "serial_baud_evidence":
                    "UNAVAILABLE_LEGACY_PROFILE; status response received at probe baud",
                "post_restore_status": info_a,
            },
            "preserved_board_C_restoration": {
                "result": "PASS", "image_sha256": c_artifact["image_sha256"],
                "readback_sha256": c_artifact["image_sha256"],
                "readback_bytes": c_artifact["image_bytes"]},
            "all_devices_radio_off_verified": True,
            "final_status": {
                "A": {"result": "PASS", "port": ports["A"],
                      "usb_identity_sha256": identities["A"], "radio_off_verified": True,
                      "host_baud": 115200,
                      "firmware": {**info_a}},
                "C": {"result": "PASS", "port": ports["C"],
                      "usb_identity_sha256": identities["C"], "radio_off_verified": True,
                      "host_baud": 460800,
                      "firmware": {
                          "firmware": "sdr8266-rawburst", "version": "0.1.5",
                          "chip": "ESP8266EX", "flash_bytes": 4_194_304,
                          "cpu_mhz": 160, "serial_baud": 460800, "channel": 0,
                          "rx_pll_offset_units": 0, "map_safe": True, "radio": "off"}},
                "B": {"result": "PASS", "port": ports["B"],
                      "usb_identity_sha256": identities["B"], "radio_off_verified": True,
                      "shutdown_checks_passed": True,
                      "firmware": {"firmware": "sdr8266-tx-fixed-2412",
                                   "version": "0.1.18", "chip": "ESP8266EX",
                                   "flash_bytes": 4_194_304, "channel": 0,
                                   "center_mhz": 0, "tx_pll_offset_units": 0,
                                   "radio": "off",
                                   "tone_gate_off_readback": True,
                                   "pbus_teardown_ok": True,
                                   "manual_mode_off_readback": True,
                                   "tx_clock_readback": False,
                                   "wifi_off_readback": True}},
            },
        }
        recovery_path = evidence / "recovery.json"
        recovery_path.write_text(json.dumps(recovered), encoding="utf-8")
        return (plan_path, installation_path, failed_path, run_path, recovery_path, repo)

    def test_independent_verifier_accepts_exact_readback_and_honest_legacy_baud(self) -> None:
        plan, installation, failed, run_order, recovery, _repo = self._fixture()
        report = verify(plan, installation, failed, run_order, recovery)
        self.assertEqual(report["result"], "PASS")
        self.assertEqual(report["original_frozen_restoration_procedure"],
                         "FAIL; original receipt preserved")

    def test_independent_verifier_rejects_faked_firmware_baud(self) -> None:
        plan, installation, failed, run_order, recovery, _repo = self._fixture()
        value = json.loads(recovery.read_text(encoding="utf-8"))
        value["recovered_board_A"]["post_restore_status"]["serial_baud"] = 115200
        recovery.write_text(json.dumps(value), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "legacy status"):
            verify(plan, installation, failed, run_order, recovery)


if __name__ == "__main__":
    unittest.main()
