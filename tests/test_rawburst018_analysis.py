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

from sdr8266.rawburst018_analysis import (
    REQUIRED_BUILD_FLAGS, REQUIRED_IMPLEMENTATION_FILES,
    TARGET_PLATFORMIO_FILE, TARGET_SOURCE_FILE, analyze,
)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _source_sha(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    return hashlib.sha256(text.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")).hexdigest().upper()


def _tx_status() -> dict[str, object]:
    return {
        "result": "PASS",
        "device_alias": "Board B",
        "port": "COM24",
        "usb_identity_sha256": "B" * 64,
        "radio_off_verified": True,
        "shutdown_checks_passed": True,
        "firmware": {
            "firmware": "sdr8266-tx-fixed-2412",
            "version": "0.1.18",
            "chip": "ESP8266EX",
            "radio": "off",
            "shutdown_checks_passed": True,
            "tone_gate_off_readback": True,
            "pbus_teardown_ok": True,
            "manual_mode_off_readback": True,
            "wifi_off_readback": True,
            "tx_clock_disable_issued": True,
            "tx_clock_readback": False,
        },
    }


class Rawburst018AnalysisTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(dir=ROOT, prefix=".rawburst018-analysis-test-")
        self.root = Path(self.temp.name)
        self.run_dir = self.root / "run-001"
        self.run_dir.mkdir()
        self.plan_path = self.root / "preregistration.json"
        self.order_path = self.run_dir / "run-order.json"
        self.identities = {"A": "A" * 64, "B": "B" * 64, "C": "C" * 64}
        self.ports = {"A": "COM21", "B": "COM24", "C": "COM12"}
        self.plan: dict[str, object] = {
            "schema": "sdr8266-rawburst018-prefill-preregistration/1",
            "result": "NOT-RUN",
            "receivers": {
                alias: {"port_at_preflight": self.ports[alias],
                        "usb_identity_sha256": self.identities[alias]}
                for alias in ("A", "C")
            },
            "source_profile": {
                "port_at_preflight": self.ports["B"],
                "usb_identity_sha256": self.identities["B"],
            },
            "receiver_profile_during_run": {
                "version": "0.1.8", "cpu_mhz": 80, "serial_baud": 115200,
                "channel": 1, "sample_count": 2048,
            },
            "implementation_file_sha256": {
                relative: _source_sha(ROOT / relative)
                for relative in REQUIRED_IMPLEMENTATION_FILES
            },
            "preflight_receipts": {},
            "artifacts": {},
            "raw32_map_receipt": {},
            "fixed_analysis": {
                "pattern_follow_gate": {
                    "pass_min_block_score": 0.90,
                    "no_follow_max_abs_block_score": 0.10,
                    "blocks_required_per_receiver_source_cell": 4,
                    "cell_pass_rule": "all_block_scores_at_or_above_pass_min",
                    "cell_fail_rule": "all_absolute_block_scores_at_or_below_no_follow_max_abs",
                    "otherwise": "INCONCLUSIVE",
                    "overall_pass_rule": "all_four_receiver_source_cells_pass",
                    "overall_fail_rule": "all_four_receiver_source_cells_fail",
                },
            },
        }
        for alias in "ABC":
            preflight_path = self.root / f"preflight-{alias}.json"
            preflight_path.write_text(json.dumps({
                "result": "PASS",
                "device_alias": f"Board {alias}",
                "port": self.ports[alias],
                "usb_identity_sha256": self.identities[alias],
                "radio_off_verified_at_collection_end": True,
            }), encoding="utf-8")
            self.plan["preflight_receipts"][alias] = {
                "file": preflight_path.relative_to(ROOT).as_posix(),
                "sha256": _sha(preflight_path),
            }
        collection_path = self.root / "preflight-collection.json"
        collection_path.write_text(json.dumps({
            "result": "PASS",
            "preflight_profiles_passed": True,
            "all_devices_radio_off_verified": True,
            "selected_ports": self.ports,
            "usb_identity_sha256_by_alias": self.identities,
        }), encoding="utf-8")
        self.plan["preflight_collection_receipt"] = {
            "file": collection_path.relative_to(ROOT).as_posix(),
            "sha256": _sha(collection_path),
        }
        map_path = self.root / "rawburst-map.json"
        map_path.write_text(json.dumps({"result": "PASS", "elf_sha256": "E" * 64}), encoding="utf-8")
        map_hash = _sha(map_path)
        self.plan["raw32_map_receipt"] = {
            "file": map_path.relative_to(ROOT).as_posix(), "sha256": map_hash,
        }
        for label in ("rawburst018_target", "restore_A", "restore_C"):
            image_path = self.root / f"{label}.bin"
            image_bytes = f"fixture:{label}".encode("ascii")
            image_path.write_bytes(image_bytes)
            image_hash = _sha(image_path)
            build_path = self.root / f"{label}.build.json"
            build = {"result": "PASS", "sha256": image_hash, "bytes": len(image_bytes)}
            if label == "rawburst018_target":
                build.update({
                    "specimen": "rx-rawburst-raw32-prefill-0.1.8",
                    "source_file": TARGET_SOURCE_FILE,
                    "source_sha256": self.plan["implementation_file_sha256"][TARGET_SOURCE_FILE],
                    "platformio_file": TARGET_PLATFORMIO_FILE,
                    "platformio_sha256": self.plan["implementation_file_sha256"][TARGET_PLATFORMIO_FILE],
                    "build_flags": list(REQUIRED_BUILD_FLAGS),
                    "linked_map_receipt_sha256": map_hash,
                    "elf_sha256": "E" * 64,
                    "settings": {
                        "cpu_hz": "80000000L", "runtime_serial_baud": "115200",
                        "max_samples": 2048, "raw32_encoding": "raw32-le-u32",
                        "prefill_readback_words": 2048,
                    },
                })
            build_path.write_text(json.dumps(build), encoding="utf-8")
            self.plan["artifacts"][label] = {
                "image_file": image_path.relative_to(ROOT).as_posix(),
                "image_sha256": image_hash,
                "image_bytes": len(image_bytes),
                "receipt_file": build_path.relative_to(ROOT).as_posix(),
                "receipt_sha256": _sha(build_path),
            }
        self.rows: list[dict[str, object]] = []

    def _receiver_status(self, alias: str) -> dict[str, object]:
        return {
            "result": "PASS", "device_alias": f"Board {alias}",
            "port": self.ports[alias],
            "usb_identity_sha256": self.identities[alias],
            "host_baud": 115200, "radio_off_verified": True,
            "firmware": {
                "firmware": "sdr8266-rawburst", "version": "0.1.8",
                "chip": "ESP8266EX", "cpu_mhz": 80,
                "flash_bytes": 4_194_304, "radio": "off", "channel": 0,
                "rx_pll_offset_units": 0, "map_safe": True,
            },
        }

    def tearDown(self) -> None:
        self.temp.cleanup()

    def write_fixture(self, upper_behavior: str = "follow") -> None:
        schedule: list[dict[str, object]] = []
        captures: list[dict[str, object]] = []
        per_receiver_sequence = {"A": 0, "C": 0}
        for block in range(1, 5):
            for alias, prefill in (("A", "0x5AA"), ("A", "0xA55"),
                                   ("C", "0x5AA"), ("C", "0xA55")):
                pair_id = f"B{block}-{alias}-{prefill}"
                order = "on-first" if (block + (0 if alias == "A" else 1) +
                                         (0 if prefill == "0x5AA" else 1)) % 2 else "off-first"
                modes = ["bounded-active", "source-off"] if order == "on-first" else ["source-off", "bounded-active"]
                for mode in modes:
                    sequence = len(schedule) + 1
                    per_receiver_sequence[alias] += 1
                    device_sequence = per_receiver_sequence[alias]
                    entry = {
                        "sequence": sequence,
                        "block": block,
                        "receiver_alias": alias,
                        "prefill": prefill,
                        "source_mode": mode,
                        "pair_id": pair_id,
                        "pair_order": order,
                    }
                    schedule.append(dict(entry))
                    upper = (int(prefill, 16) if upper_behavior == "follow" else 0x003)
                    words = [((upper & 0xFFF) << 20) | (index & 0xFFFFF)
                             for index in range(2048)]
                    payload = b"".join(struct.pack("<I", word) for word in words)
                    payload_name = f"capture-{sequence:02d}.raw32"
                    sidecar_name = f"{payload_name}.capture.json"
                    payload_path = self.run_dir / payload_name
                    sidecar_path = self.run_dir / sidecar_name
                    payload_path.write_bytes(payload)
                    payload_hash = _sha(payload_path)
                    crc = f"{zlib.crc32(payload) & 0xFFFFFFFF:08X}"
                    marker = ((int(prefill, 16) & 0xFFF) << 20) | (
                        0x00050000 ^ ((device_sequence & 0xFFF) << 4))
                    prefill_bytes = b"".join(
                        struct.pack("<I", marker ^ index) for index in range(2048))
                    prefill_crc = f"{zlib.crc32(prefill_bytes) & 0xFFFFFFFF:08X}"
                    if mode == "bounded-active":
                        source_control = {
                            "start": {"start_ack": "TX_STARTING mode=rawburst-window pulse_ms=30"},
                            "capture_gate_check": {
                                "tx_active_readback": True,
                                "tone_gate_register_readback": True,
                            },
                            "finish": {
                                "stop_ack": "TX_STOPPED reason=rawburst-window-complete radio=off shutdown_checks_passed=1",
                                "shutdown_checks_passed": True,
                                "final_firmware": {"radio": "off"},
                            },
                        }
                    else:
                        source_control = None
                    receipt = {
                        "result": "PASS",
                        "encoding": "raw32-le-u32",
                        "capture_port": self.ports[alias],
                        "capture_port_usb_identity_sha256": self.identities[alias],
                        "source_port_usb_identity_sha256": (
                            self.identities["B"] if mode == "bounded-active" else None),
                        "channel": 1,
                        "sample_count": 2048,
                        "received_sample_count": 2048,
                        "serial_baud": 115200,
                        "capture_sequence": device_sequence,
                        "device": {
                            "firmware": "sdr8266-rawburst", "version": "0.1.8",
                            "chip": "ESP8266EX", "cpu_mhz": 80,
                            "flash_bytes": 4_194_304, "capture_map_safe": True,
                            "raw32_capable": True, "raw32_encoding": "raw32-le-u32",
                        },
                        "payload_file": payload_name,
                        "payload_bytes": len(payload),
                        "payload_sha256": payload_hash,
                        "payload_crc32_expected": crc,
                        "payload_crc32_actual": crc,
                        "capture_integrity_gates": {
                            "crc32_match": True, "exact_sample_count": True,
                            "outside_buffer_zero": True, "guard_zero": True,
                            "target_unwritten_and_overrun_error_gates_passed": True,
                            "radio_off": True,
                        },
                        "capture_end_checks": {
                            "changed": 2048, "outside": 0, "guard": 0, "radio_off": 1,
                        },
                        "radio_state_after_capture": "off",
                        "raw32_prefill_requested": prefill,
                        "raw32_prefill_echoed": prefill,
                        "prefill_readback": {
                            "result": "PASS", "words_reported": 2048,
                            "mismatches_reported": 0,
                            "crc32_reported": prefill_crc,
                            "crc32_host_expected": prefill_crc,
                            "firmware_capture_sequence": device_sequence,
                        },
                        "source_off_control": mode == "source-off",
                        "source_rf_stimulus_commanded_by_capture_host": mode == "bounded-active",
                        "source_control": source_control,
                    }
                    sidecar_path.write_text(json.dumps(receipt, sort_keys=True), encoding="utf-8")
                    captures.append({
                        **entry,
                        "result": "PASS",
                        "receiver_port_at_preflight": self.ports[alias],
                        "receiver_usb_identity_sha256": self.identities[alias],
                        "source_alias": "B",
                        "source_port_at_preflight": self.ports["B"],
                        "source_usb_identity_sha256": self.identities["B"],
                        "payload_file": payload_name,
                        "payload_sha256": payload_hash,
                        "capture_receipt_file": sidecar_name,
                        "capture_receipt_sha256": _sha(sidecar_path),
                        "capture_sequence": device_sequence,
                        "receiver_status_before": self._receiver_status(alias),
                        "receiver_status_after": self._receiver_status(alias),
                        "source_status_before": _tx_status(),
                        "source_status_after": _tx_status(),
                    })
        self.plan["schedule"] = schedule
        self.plan_path.write_text(json.dumps(self.plan, sort_keys=True), encoding="utf-8")
        self.rows = captures
        final_status = {
            "A": self._receiver_status("A"),
            "C": self._receiver_status("C"),
            "B": _tx_status(),
        }
        self.order = {
            "schema": "sdr8266-rawburst018-prefill-run-order/1",
            "result": "PASS",
            "preregistration_file": self.plan_path.relative_to(ROOT).as_posix(),
            "preregistration_sha256": _sha(self.plan_path),
            "completed_sequence_count": 32,
            "usb_identity_sha256_by_alias": self.identities,
            "all_devices_radio_off_verified": True,
            "captures": captures,
            "final_status": final_status,
        }
        self.order_path.write_text(json.dumps(self.order, sort_keys=True), encoding="utf-8")

    def test_rechecks_complete_run_and_reports_prefill_follow_pass(self) -> None:
        self.write_fixture("follow")
        report = analyze(self.plan_path, self.order_path)
        self.assertEqual(report["result"], "PASS")
        self.assertEqual(report["scientific_disposition"], "PASS")
        self.assertEqual(report["capture_count"], 32)
        self.assertEqual(report["paired_source_contrast_count"], 16)
        self.assertTrue(all(row["disposition"] == "PASS"
                            for row in report["pattern_follow_gate"]["cells"]))
        self.assertTrue(all(row["upper_word_bits"]["requested_prefill_exact_match_fraction"] == 1.0
                            for row in report["captures"]))
        self.assertTrue(all(row["upper12_histogram_total_variation"] == 0.0
                            for row in report["paired_source_on_off_histogram_tv"]))

    def test_no_following_prefill_fails_only_the_pattern_gate(self) -> None:
        self.write_fixture("constant")
        report = analyze(self.plan_path, self.order_path)
        self.assertEqual(report["result"], "PASS")
        self.assertEqual(report["scientific_disposition"], "FAIL")
        self.assertEqual(report["source_attribution"], "NOT-QUALIFIED; paired histogram distances are descriptive and no inferential source gate was preregistered")
        self.assertTrue(all(row["disposition"] == "FAIL"
                            for row in report["pattern_follow_gate"]["cells"]))

    def test_missing_duplicate_or_crossed_pairs_are_rejected(self) -> None:
        self.write_fixture()
        missing = dict(self.rows[0])
        missing["source_mode"] = self.rows[0]["source_mode"]
        self.order["captures"].pop()
        self.order["completed_sequence_count"] = 31
        self.order_path.write_text(json.dumps(self.order), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "complete 32-capture"):
            analyze(self.plan_path, self.order_path)

        self.write_fixture()
        self.order["captures"][1]["source_mode"] = self.order["captures"][0]["source_mode"]
        self.order_path.write_text(json.dumps(self.order), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "differs from the frozen schedule"):
            analyze(self.plan_path, self.order_path)

    def test_pattern_gate_drift_is_rejected(self) -> None:
        self.write_fixture()
        self.plan["fixed_analysis"]["pattern_follow_gate"]["pass_min_block_score"] = 0.80
        self.plan_path.write_text(json.dumps(self.plan), encoding="utf-8")
        self.order["preregistration_sha256"] = _sha(self.plan_path)
        self.order_path.write_text(json.dumps(self.order), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "pattern-follow gate differs"):
            analyze(self.plan_path, self.order_path)

    def test_tampered_sidecar_and_path_escape_are_rejected(self) -> None:
        self.write_fixture()
        first = self.rows[0]
        sidecar_path = self.run_dir / first["capture_receipt_file"]
        sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
        sidecar["raw32_prefill_echoed"] = "0xA55"
        sidecar_path.write_text(json.dumps(sidecar), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "payload or sidecar hash mismatch"):
            analyze(self.plan_path, self.order_path)

        self.write_fixture()
        self.order["captures"][0]["payload_file"] = "..\\outside.raw32"
        self.order_path.write_text(json.dumps(self.order), encoding="utf-8")
        # The altered run-order is still self-contained, but its row no longer
        # references the pristine capture sidecar and is rejected by the frozen schedule/hash gates.
        with self.assertRaises((ValueError, FileNotFoundError)):
            analyze(self.plan_path, self.order_path)

    def test_prefill_crc_or_source_off_status_failure_is_rejected(self) -> None:
        self.write_fixture()
        first = self.rows[0]
        sidecar_path = self.run_dir / first["capture_receipt_file"]
        receipt = json.loads(sidecar_path.read_text(encoding="utf-8"))
        receipt["prefill_readback"]["crc32_reported"] = "00000000"
        sidecar_path.write_text(json.dumps(receipt), encoding="utf-8")
        first["capture_receipt_sha256"] = _sha(sidecar_path)
        self.order["captures"][0]["capture_receipt_sha256"] = _sha(sidecar_path)
        self.order_path.write_text(json.dumps(self.order), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "pre-arm prefill readback/CRC failed"):
            analyze(self.plan_path, self.order_path)

        self.write_fixture()
        off = next(row for row in self.rows if row["source_mode"] == "source-off")
        off["source_status_before"]["radio_off_verified"] = False
        self.order["captures"] = self.rows
        self.order_path.write_text(json.dumps(self.order), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "before Board B source did not pass"):
            analyze(self.plan_path, self.order_path)

    def test_source_off_sidecar_must_not_claim_source_port_identity(self) -> None:
        self.write_fixture()
        off = next(row for row in self.rows if row["source_mode"] == "source-off")
        sidecar_path = self.run_dir / off["capture_receipt_file"]
        receipt = json.loads(sidecar_path.read_text(encoding="utf-8"))
        self.assertIsNone(receipt["source_port_usb_identity_sha256"])
        receipt["source_port_usb_identity_sha256"] = self.identities["B"]
        sidecar_path.write_text(json.dumps(receipt), encoding="utf-8")
        off["capture_receipt_sha256"] = _sha(sidecar_path)
        self.order["captures"] = self.rows
        self.order_path.write_text(json.dumps(self.order), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "receipt identity/settings differ"):
            analyze(self.plan_path, self.order_path)

    def test_source_status_identity_is_bound_to_board_b(self) -> None:
        self.write_fixture()
        self.rows[0]["source_status_before"]["usb_identity_sha256"] = "F" * 64
        self.order["captures"] = self.rows
        self.order_path.write_text(json.dumps(self.order), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "before Board B source did not pass"):
            analyze(self.plan_path, self.order_path)

    def test_final_status_identity_is_bound_to_each_board(self) -> None:
        self.write_fixture()
        self.order["final_status"]["A"]["usb_identity_sha256"] = "F" * 64
        self.order_path.write_text(json.dumps(self.order), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "final Board A receiver identity"):
            analyze(self.plan_path, self.order_path)

    def test_implementation_manifest_must_be_complete(self) -> None:
        self.write_fixture()
        del self.plan["implementation_file_sha256"][TARGET_SOURCE_FILE]
        self.plan_path.write_text(json.dumps(self.plan, sort_keys=True), encoding="utf-8")
        self.order["preregistration_sha256"] = _sha(self.plan_path)
        self.order_path.write_text(json.dumps(self.order, sort_keys=True), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "complete required implementation hash set"):
            analyze(self.plan_path, self.order_path)

    def test_target_build_receipt_must_match_frozen_firmware_source(self) -> None:
        self.write_fixture()
        target = self.plan["artifacts"]["rawburst018_target"]
        receipt_path = ROOT / target["receipt_file"]
        build = json.loads(receipt_path.read_text(encoding="utf-8"))
        build["source_sha256"] = "F" * 64
        receipt_path.write_text(json.dumps(build, sort_keys=True), encoding="utf-8")
        target["receipt_sha256"] = _sha(receipt_path)
        self.plan_path.write_text(json.dumps(self.plan, sort_keys=True), encoding="utf-8")
        self.order["preregistration_sha256"] = _sha(self.plan_path)
        self.order_path.write_text(json.dumps(self.order, sort_keys=True), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "not bound to the preregistered RAW32 source"):
            analyze(self.plan_path, self.order_path)


if __name__ == "__main__":
    unittest.main()
