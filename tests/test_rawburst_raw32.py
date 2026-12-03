from __future__ import annotations

import hashlib
import json
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.append(str(ROOT / "tools"))

from sdr8266.rawburst_raw32 import summarize_raw32_sentinel_batch
from sdr8266.rawburst_replay import RAW32_ENCODING, RAW32_NORMALIZATION
from analyze_raw32_matched_receiver_batch import analyze as analyze_matched_batch
from run_raw32_matched_receiver_batch import _verify_installation
from restore_raw32_matched_receivers import _validate_installation_receipt
from verify_raw32_matched_receiver_batch import verify as verify_matched_batch


SCHEDULE = ["A", "C", "C", "A", "A", "C"]
PORTS = {"A": "COM21", "B": "COM24", "C": "COM12"}
IDENTITIES = {"A": "A" * 64, "B": "B" * 64, "C": "C" * 64}


class Raw32SentinelAnalysisTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def write_capture(self, name: str, upper: int, *, count: int = 8,
                      port: str | None = None, sequence: int = 1,
                      channel: int = 1, baud: int = 115200) -> Path:
        payload = b"".join(struct.pack(
            "<I", (upper << 20) | (((index * 13) & 0x3FF) << 10) | (index & 0x3FF))
            for index in range(count))
        payload_path = self.root / name
        payload_path.write_bytes(payload)
        crc = f"{zlib.crc32(payload) & 0xFFFFFFFF:08X}"
        receipt = {
            "result": "PASS",
            "encoding": RAW32_ENCODING,
            "complex_convention": "I=A/512, Q=-B/512",
            "normalization": RAW32_NORMALIZATION,
            "sample_rate_hz_user_supplied": 40_000_000,
            "sample_rate_is_physical_measurement": False,
            "continuity_status": "finite snapshot; clock unmeasured",
            "radio_state_after_capture": "off",
            "sample_count": count,
            "received_sample_count": count,
            "capture_sequence": sequence,
            "payload_bytes": len(payload),
            "payload_crc32_expected": crc,
            "payload_crc32_actual": crc,
            "payload_crc32_algorithm": "CRC-32/ISO-HDLC over all four little-endian bytes per sample word",
            "payload_sha256": hashlib.sha256(payload).hexdigest().upper(),
            "capture_end_checks": {"changed": count, "outside": 0, "guard": 0, "radio_off": 1},
            "capture_integrity_gates": {"radio_off": True},
            "device": {
                "firmware": "sdr8266-rawburst", "version": "0.1.7",
                "chip": "ESP8266EX", "flash_bytes": 4_194_304,
                "cpu_mhz": 80, "capture_map_safe": True,
                "raw32_capable": True, "raw32_encoding": RAW32_ENCODING,
            },
            "capture_port": port,
            "capture_port_usb_identity_sha256": IDENTITIES["A"] if port == PORTS["A"] else IDENTITIES["C"],
            "source_port_usb_identity_sha256": IDENTITIES["B"],
            "channel": channel,
            "serial_baud": baud,
            "source_control": {
                "start": {"start_ack": "TX_STARTING mode=rawburst-window"},
                "capture_gate_check": {"tone_gate_register_readback": True},
                "finish": {"shutdown_checks_passed": True},
            },
        }
        Path(f"{payload_path}.capture.json").write_text(
            json.dumps(receipt), encoding="utf-8")
        return payload_path

    @staticmethod
    def _firmware(alias: str, version: str, cpu_mhz: int = 80) -> dict:
        return {
            "firmware": "sdr8266-rawburst", "version": version, "cpu_mhz": cpu_mhz,
            "chip": "ESP8266EX", "flash_bytes": 4_194_304, "channel": 0,
            "rx_pll_offset_units": 0, "map_safe": True, "radio": "off",
            "raw32_capable": version == "0.1.7",
            "raw32_encoding": RAW32_ENCODING if version == "0.1.7" else None,
        }

    def make_matched_batch(self):
        map_path = self.root / "map.json"
        map_path.write_text(json.dumps({"result": "PASS"}), encoding="utf-8")
        map_hash = hashlib.sha256(map_path.read_bytes()).hexdigest().upper()
        image_path = self.root / "raw32.bin"
        image_path.write_bytes(b"synthetic-image")
        image_hash = hashlib.sha256(image_path.read_bytes()).hexdigest().upper()
        build_receipt_path = self.root / "raw32-build.json"
        build_receipt_path.write_text(json.dumps({
            "result": "PASS", "image_header_and_checksum": "PASS",
            "sha256": image_hash, "bytes": image_path.stat().st_size,
        }), encoding="utf-8")
        build_receipt_hash = hashlib.sha256(build_receipt_path.read_bytes()).hexdigest().upper()
        preregistration = self.root / "preregistration.json"
        plan = {
            "schema": "sdr8266-raw32-matched-receiver-preregistration/1",
            "balanced_schedule": [{"receiver": alias} for alias in SCHEDULE],
            "interpretation_boundary": "opaque high bits; no calibration",
            "implementation_file_sha256": {},
            "preflight_receipts": {},
            "artifacts": {
                "raw32_target": {
                    "image_file": str(image_path), "image_sha256": image_hash,
                    "receipt_file": str(build_receipt_path),
                    "receipt_sha256": build_receipt_hash,
                },
            },
            "raw32_map_receipt": {"file": str(map_path), "sha256": map_hash},
            "receiver_profile_during_run": {
                "version": "0.1.7", "cpu_mhz": 80, "serial_baud": 115200,
                "channel": 1, "sample_count": 2048,
                "receiver_pll_offset_units": 0,
                "sample_rate_hz_user_supplied": 40_000_000,
            },
            "receivers": {
                "A": {"port_at_preflight": PORTS["A"], "usb_identity_sha256": IDENTITIES["A"]},
                "C": {"port_at_preflight": PORTS["C"], "usb_identity_sha256": IDENTITIES["C"]},
            },
            "source_profile": {"port_at_preflight": PORTS["B"],
                               "usb_identity_sha256": IDENTITIES["B"]},
        }
        preregistration.write_text(json.dumps(plan), encoding="utf-8")

        install_path = self.root / "installation.json"
        target_hash = image_hash
        install = {
            "schema": "sdr8266-raw32-matched-receiver-installation/1",
            "result": "PASS",
            "preregistration_sha256": hashlib.sha256(preregistration.read_bytes()).hexdigest().upper(),
            "ports": PORTS,
            "installation_order": ["A", "C"],
            "usb_identity_sha256_by_alias": IDENTITIES,
            "identity_chain_passed": True,
            "all_devices_radio_off_verified": True,
            "status_snapshots": {
                "A": {"result": "PASS", "device_alias": "Board A",
                      "port": PORTS["A"], "host_baud": 115200,
                      "usb_identity_sha256": IDENTITIES["A"],
                      "radio_off_verified": True,
                      "firmware": self._firmware("A", "0.1.3")},
                "C": {"result": "PASS", "device_alias": "Board C",
                      "port": PORTS["C"], "host_baud": 460800,
                      "usb_identity_sha256": IDENTITIES["C"],
                      "radio_off_verified": True,
                      "firmware": self._firmware("C", "0.1.5", 160)},
                "B": {"result": "PASS", "device_alias": "Board B",
                      "port": PORTS["B"], "usb_identity_sha256": IDENTITIES["B"],
                      "radio_off_verified": True,
                      "firmware": {"version": "0.1.18", "radio": "off"}},
                "final": {
                    "A": {"result": "PASS", "port": PORTS["A"],
                          "usb_identity_sha256": IDENTITIES["A"],
                          "radio_off_verified": True,
                          "firmware": self._firmware("A", "0.1.7")},
                    "C": {"result": "PASS", "port": PORTS["C"],
                          "usb_identity_sha256": IDENTITIES["C"],
                          "radio_off_verified": True,
                          "firmware": self._firmware("C", "0.1.7")},
                    "B": {"result": "PASS", "port": PORTS["B"],
                          "usb_identity_sha256": IDENTITIES["B"],
                          "radio_off_verified": True, "shutdown_checks_passed": True,
                          "firmware": {"version": "0.1.18", "radio": "off",
                                       "tone_gate_off_readback": True,
                                       "tx_clock_readback": False}},
                },
            },
            "steps": [
                {"board_alias": "A", "port": PORTS["A"],
                 "usb_identity_sha256": IDENTITIES["A"],
                 "pre_install_status": {"usb_identity_sha256": IDENTITIES["A"]},
                 "post_install_status": {"usb_identity_sha256": IDENTITIES["A"]},
                 "source_status": {"usb_identity_sha256": IDENTITIES["B"]},
                 "flash": {"image_sha256": target_hash, "readback_sha256": target_hash},
                 "other_receiver_status": {
                     "port": PORTS["C"], "usb_identity_sha256": IDENTITIES["C"],
                     "radio_off_verified": True,
                     "firmware": self._firmware("C", "0.1.5", 160),
                 }},
                {"board_alias": "C", "port": PORTS["C"],
                 "usb_identity_sha256": IDENTITIES["C"],
                 "pre_install_status": {"usb_identity_sha256": IDENTITIES["C"]},
                 "post_install_status": {"usb_identity_sha256": IDENTITIES["C"]},
                 "source_status": {"usb_identity_sha256": IDENTITIES["B"]},
                 "flash": {"image_sha256": target_hash, "readback_sha256": target_hash},
                 "other_receiver_status": {
                     "port": PORTS["A"], "usb_identity_sha256": IDENTITIES["A"],
                     "radio_off_verified": True,
                     "firmware": self._firmware("A", "0.1.7"),
                 }},
            ],
        }
        install_path.write_text(json.dumps(install), encoding="utf-8")

        run_dir = self.root / "run"
        run_dir.mkdir()
        entries = []
        per_board_sequence = {"A": 0, "C": 0}
        for index, alias in enumerate(SCHEDULE, start=1):
            per_board_sequence[alias] += 1
            source_path = self.write_capture(
                f"capture-{index:02d}-{alias}.raw32",
                0x5AA if alias == "A" else 0x123,
                count=2048, port=PORTS[alias], sequence=per_board_sequence[alias])
            target = run_dir / source_path.name
            target.write_bytes(source_path.read_bytes())
            source_sidecar = Path(f"{source_path}.capture.json")
            target_sidecar = Path(f"{target}.capture.json")
            target_sidecar.write_bytes(source_sidecar.read_bytes())
            capture_receipt = json.loads(target_sidecar.read_text(encoding="utf-8"))
            entries.append({
                "sequence": index,
                "receiver_alias": alias,
                "receiver_port_at_preflight": PORTS[alias],
                "receiver_usb_identity_sha256": IDENTITIES[alias],
                "source_alias": "B",
                "source_port_at_preflight": PORTS["B"],
                "source_usb_identity_sha256": IDENTITIES["B"],
                "channel": 1, "sample_count": 2048, "baud": 115200,
                "capture_encoding": "raw32", "result": "PASS",
                "payload_file": target.name,
                "payload_sha256": hashlib.sha256(target.read_bytes()).hexdigest().upper(),
                "capture_receipt_file": target_sidecar.name,
                "capture_receipt_sha256": hashlib.sha256(target_sidecar.read_bytes()).hexdigest().upper(),
                "capture_sequence": capture_receipt["capture_sequence"],
            })
        order = {
            "schema": "sdr8266-raw32-matched-receiver-run-order/1",
            "result": "PASS", "scientific_disposition": "DESCRIPTIVE_ONLY",
            "preregistration_sha256": hashlib.sha256(preregistration.read_bytes()).hexdigest().upper(),
            "raw32_map_receipt_sha256": map_hash,
            "usb_identity_sha256_by_alias": IDENTITIES,
            "installation_receipt_file": str(install_path),
            "installation_receipt_sha256": hashlib.sha256(install_path.read_bytes()).hexdigest().upper(),
            "implementation_file_sha256": {},
            "expected_schedule": SCHEDULE, "completed_schedule": SCHEDULE,
            "captures": entries, "all_devices_radio_off_verified": True,
            "initial_status": {
                "A": {"result": "PASS", "port": PORTS["A"], "usb_identity_sha256": IDENTITIES["A"], "firmware": self._firmware("A", "0.1.7")},
                "C": {"result": "PASS", "port": PORTS["C"], "usb_identity_sha256": IDENTITIES["C"], "firmware": self._firmware("C", "0.1.7")},
                "B": {"result": "PASS", "port": PORTS["B"], "usb_identity_sha256": IDENTITIES["B"], "radio_off_verified": True,
                      "firmware": {"version": "0.1.18", "radio": "off"}},
            },
            "final_status": {
                "A": {"result": "PASS", "port": PORTS["A"], "usb_identity_sha256": IDENTITIES["A"], "firmware": self._firmware("A", "0.1.7")},
                "C": {"result": "PASS", "port": PORTS["C"], "usb_identity_sha256": IDENTITIES["C"], "firmware": self._firmware("C", "0.1.7")},
                "B": {"result": "PASS", "port": PORTS["B"], "usb_identity_sha256": IDENTITIES["B"], "radio_off_verified": True,
                      "shutdown_checks_passed": True,
                      "firmware": {"version": "0.1.18", "radio": "off",
                                   "tone_gate_off_readback": True, "tx_clock_readback": False}},
            },
        }
        run_order = run_dir / "run-order.json"
        run_order.write_text(json.dumps(order), encoding="utf-8")
        return preregistration, install_path, run_order

    def test_batch_reports_per_capture_sentinel_diagnostics_without_threshold(self) -> None:
        first = self.write_capture("first.raw32", 0x5AA)
        second = self.write_capture("second.raw32", 0x123)
        report = summarize_raw32_sentinel_batch([first, second])
        self.assertEqual(report["scientific_disposition"], "DESCRIPTIVE_ONLY")
        self.assertEqual(report["capture_count"], 2)
        self.assertEqual(report["replicate_unit"],
                         "capture; sample words within a capture are not independent replicates")
        self.assertEqual(report["sentinel"]["capture_level_match_fraction_median"], 0.5)
        self.assertFalse(report["sentinel"]["threshold_applied"])
        self.assertEqual(report["captures"][0]["upper_word_bits"]["sentinel_match_count"], 8)
        self.assertEqual(report["captures"][1]["upper_word_bits"]["value_histogram"], [
            {"value_hex": "0x123", "count": 8},
        ])
        self.assertTrue(report["captures"][0]["source_gate_and_stop_verified"])

    def test_identical_payloads_remain_separate_capture_level_replicates(self) -> None:
        first = self.write_capture("first.raw32", 0x5AA)
        second = self.root / "copy.raw32"
        second.write_bytes(first.read_bytes())
        Path(f"{second}.capture.json").write_text(
            Path(f"{first}.capture.json").read_text(encoding="utf-8"), encoding="utf-8")
        report = summarize_raw32_sentinel_batch([first, second])
        self.assertEqual(report["capture_count"], 2)

    def test_matched_analyzer_and_independent_verifier_validate_balanced_receivers(self) -> None:
        preregistration, installation, run_order = self.make_matched_batch()
        plan = json.loads(preregistration.read_text(encoding="utf-8"))
        _verify_installation(installation, preregistration, plan)
        _validate_installation_receipt(
            installation, preregistration, plan,
            json.loads(installation.read_text(encoding="utf-8")))
        analysis = analyze_matched_batch(preregistration, run_order)
        self.assertEqual(analysis["scientific_disposition"], "DESCRIPTIVE_ONLY")
        self.assertEqual(analysis["per_receiver_capture_level_summary"]["A"]["capture_count"], 3)
        analysis_path = run_order.parent / "analysis.json"
        analysis_path.write_text(json.dumps(analysis), encoding="utf-8")
        verification = verify_matched_batch(preregistration, run_order, analysis_path)
        self.assertEqual(verification["result"], "PASS")
        self.assertEqual(verification["capture_count"], 6)
        self.assertEqual(
            verification["per_receiver_capture_level_summary"]["C"]["capture_level_median"],
            0.0)

    def test_analyzer_rejects_wrong_receiver_port_and_settings(self) -> None:
        preregistration, _installation, run_order = self.make_matched_batch()
        order = json.loads(run_order.read_text(encoding="utf-8"))
        order["captures"][0]["receiver_port_at_preflight"] = PORTS["C"]
        order["captures"][1]["channel"] = 2
        run_order.write_text(json.dumps(order), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "preregistered schedule"):
            analyze_matched_batch(preregistration, run_order)

    def test_analyzer_rejects_sidecar_port_swap_even_after_sidecar_hash_update(self) -> None:
        preregistration, _installation, run_order = self.make_matched_batch()
        order = json.loads(run_order.read_text(encoding="utf-8"))
        entry = order["captures"][0]
        sidecar = run_order.parent / entry["capture_receipt_file"]
        receipt = json.loads(sidecar.read_text(encoding="utf-8"))
        receipt["capture_port"] = PORTS["C"]
        sidecar.write_text(json.dumps(receipt), encoding="utf-8")
        entry["capture_receipt_sha256"] = hashlib.sha256(sidecar.read_bytes()).hexdigest().upper()
        run_order.write_text(json.dumps(order), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "capture receipt identity/settings"):
            analyze_matched_batch(preregistration, run_order)

    def test_independent_verifier_rejects_tampered_primary_receiver_summary(self) -> None:
        preregistration, _installation, run_order = self.make_matched_batch()
        analysis = analyze_matched_batch(preregistration, run_order)
        analysis_path = run_order.parent / "analysis.json"
        analysis["per_receiver_capture_level_summary"]["A"]["capture_level_median"] = 0.125
        analysis_path.write_text(json.dumps(analysis), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "per-receiver summary"):
            verify_matched_batch(preregistration, run_order, analysis_path)

    def test_independent_verifier_rejects_tampered_report_provenance(self) -> None:
        preregistration, _installation, run_order = self.make_matched_batch()
        analysis = analyze_matched_batch(preregistration, run_order)
        analysis_path = run_order.parent / "analysis.json"
        analysis["run_order_sha256"] = "0" * 64
        analysis_path.write_text(json.dumps(analysis), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "metadata"):
            verify_matched_batch(preregistration, run_order, analysis_path)

    def test_independent_verifier_without_analysis_rejects_wrong_schedule_sequence(self) -> None:
        preregistration, _installation, run_order = self.make_matched_batch()
        order = json.loads(run_order.read_text(encoding="utf-8"))
        order["captures"][0]["sequence"] = 2
        run_order.write_text(json.dumps(order), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "identity/settings"):
            verify_matched_batch(preregistration, run_order)

    def test_independent_verifier_without_analysis_checks_sidecar_payload_hash_and_size(self) -> None:
        preregistration, _installation, run_order = self.make_matched_batch()
        order = json.loads(run_order.read_text(encoding="utf-8"))
        entry = order["captures"][0]
        sidecar = run_order.parent / entry["capture_receipt_file"]
        receipt = json.loads(sidecar.read_text(encoding="utf-8"))
        receipt["payload_bytes"] += 4
        sidecar.write_text(json.dumps(receipt), encoding="utf-8")
        entry["capture_receipt_sha256"] = hashlib.sha256(sidecar.read_bytes()).hexdigest().upper()
        run_order.write_text(json.dumps(order), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "sidecar payload hash/length"):
            verify_matched_batch(preregistration, run_order)


if __name__ == "__main__":
    unittest.main()
