from __future__ import annotations

import hashlib
import json
import math
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.verify_rawburst019_acqdiag_v2 import (  # noqa: E402
    PLAN_SCHEMA,
    _expected_schedule,
    independent_metrics,
    verify,
)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n",
                    encoding="utf-8")


class AcqdiagV2Fixture:
    """Complete synthetic A/C receipt chain with signed lower-20 sample words."""

    def __init__(self, root: Path) -> None:
        self.base = root
        self.run_dir = self.base / "run"
        self.run_dir.mkdir(parents=True)
        self.ports = {"A": "COM21", "B": "COM24", "C": "COM12"}
        self.identities = {"A": "A" * 64, "B": "B" * 64, "C": "C" * 64}
        self.plan_path = self.base / "preregistration.json"
        self.installation_path = self.base / "installation.json"
        self.order_path = self.run_dir / "run-order.json"
        self.analysis_path = self.run_dir / "analysis.json"
        self.restoration_path = self.base / "restoration.json"
        self.output_paths = {
            "root": self.base.relative_to(ROOT).as_posix(),
            "preregistration": self.plan_path.relative_to(ROOT).as_posix(),
            "installation_checkpoint": self.installation_path.relative_to(ROOT).as_posix(),
            "run_order": self.order_path.relative_to(ROOT).as_posix(),
            "analysis": self.analysis_path.relative_to(ROOT).as_posix(),
            "independent_verification": (self.run_dir / "independent-verification.json")
                .relative_to(ROOT).as_posix(),
            "restoration_checkpoint": self.restoration_path.relative_to(ROOT).as_posix(),
        }
        self.artifact_refs: dict[str, dict[str, Any]] = {}
        for name, specimen, contents in (
                ("rawburst019_target", "rx-rawburst-raw32-prepare-go-0.1.9", b"target"),
                ("restore_A", "rx-rawburst-0.1.3", b"restore-a"),
                ("restore_C", "rx-rawburst-460800-0.1.5", b"restore-c")):
            image = self.base / f"{name}.bin"
            image.write_bytes(contents)
            digest = _sha(image)
            receipt = self.base / f"{name}-build.json"
            _write_json(receipt, {"result": "PASS", "sha256": digest,
                                  "bytes": len(contents), "specimen": specimen,
                                  "image_file": image.relative_to(ROOT).as_posix()})
            self.artifact_refs[name] = {
                "image_file": image.relative_to(ROOT).as_posix(),
                "image_sha256": digest,
                "image_bytes": len(contents),
                "receipt_file": receipt.relative_to(ROOT).as_posix(),
                "receipt_sha256": _sha(receipt),
            }

        profiles = {
            alias: {
                "firmware": "sdr8266-rawburst",
                "version": "0.1.9",
                "cpu_mhz": 80,
                "serial_baud": 115200,
                "serial_format": "8N1",
                "channel": 1,
                "sample_count": 2048,
                "prefill": "0x5AA",
                "receiver_pll_offset_units": 0,
                "capture_encoding": "raw32-le-u32",
            }
            for alias in ("A", "C")
        }
        duration_scope = (
            "firmware commands a 30 ms tone-gate pulse and advertises a 100 ms ESP8266 "
            "SDK timer callback as a software fallback; it is not a hardware-timed "
            "guarantee or an RF-duration measurement")
        self.plan = {
            "schema": PLAN_SCHEMA,
            "mission": "SDR8266-RX-001",
            "result": "NOT-RUN",
            "device_scope": {
                "selected_ports": self.ports,
                "ports_are_locators": True,
                "esp32_s3_operation": False,
                "pico_or_esp8285_operation": False,
            },
            "usb_identity_sha256_by_alias": self.identities,
            "receiver_profiles_during_run": profiles,
            "source_profile": {
                "board_alias": "B", "firmware": "sdr8266-tx-fixed-2412",
                "version": "0.1.18", "cpu_mhz": 80, "serial_baud": 115200,
                "channel": 1, "nominal_channel_center_mhz": 2412, "tone_k": 0,
                "apwr_code": 32, "ask_code": 63, "pll_offset_units": 0,
                "commanded_gate_pulse_ms": 30, "sdk_timer_gate_deadline_ms": 100,
                "duration_scope": duration_scope,
                "maximum_bounded_events": 4,
                "start_disabled": True, "port_at_preflight": self.ports["B"],
                "usb_identity_sha256": self.identities["B"],
            },
            "fixed_analysis": {
                "source_state_validation": {
                    "maximum_explicit_tx_events": 4,
                    "commanded_gate_pulse_ms": 30,
                    "sdk_timer_gate_deadline_ms": 100,
                    "duration_scope": duration_scope,
                    "minimum_host_estimated_go_admission_margin_us": 10_000,
                },
                "content": {
                    "control_rms_floor": 0.001,
                    "minimum_active_to_off_rms_ratio": 3.0,
                },
            },
            "artifacts": self.artifact_refs,
            "schedule": _expected_schedule(),
            "outputs": self.output_paths,
        }
        _write_json(self.plan_path, self.plan)
        self.plan_hash = _sha(self.plan_path)

        self.installation = self._build_installation()
        _write_json(self.installation_path, self.installation)
        self.installation_hash = _sha(self.installation_path)

        self.order = self._build_run_order()
        _write_json(self.order_path, self.order)
        self.order_hash = _sha(self.order_path)

        self.restoration = self._build_restoration()
        _write_json(self.restoration_path, self.restoration)
        self.restoration_hash = _sha(self.restoration_path)

        self.analysis = self._build_analysis()
        _write_json(self.analysis_path, self.analysis)

    @staticmethod
    def _firmware(alias: str, *, target: bool = False) -> dict[str, Any]:
        if alias == "B":
            return {
                "chip": "ESP8266EX", "firmware": "sdr8266-tx-fixed-2412",
                "version": "0.1.18", "cpu_mhz": 80, "flash_bytes": 4_194_304,
                "radio": "off", "channel": 0, "center_mhz": 0,
                "tx_pll_offset_units": 0, "apwr_code": 32, "ask": 63,
                "shutdown_checks_passed": True,
            }
        if target:
            return {
                "chip": "ESP8266EX", "firmware": "sdr8266-rawburst",
                "version": "0.1.9", "cpu_mhz": 80, "flash_bytes": 4_194_304,
                "radio": "off", "serial_baud": 115200,
                "serial_format": "8N1", "rx_pll_offset_units": 0,
                "raw32_encoding": "raw32-le-u32", "raw32_prepare_go": True,
                "raw32_ready_lease_ms": 1500,
            }
        if alias == "A":
            return {
                "chip": "ESP8266EX", "firmware": "sdr8266-rawburst",
                "version": "0.1.3", "cpu_mhz": 80, "flash_bytes": 4_194_304,
                "radio": "off", "rx_pll_offset_units": 0,
            }
        return {
            "chip": "ESP8266EX", "firmware": "sdr8266-rawburst",
            "version": "0.1.5", "cpu_mhz": 160, "flash_bytes": 4_194_304,
            "radio": "off", "serial_baud": 460800, "serial_format": "8N1",
            "rx_pll_offset_units": 0,
        }

    def _status(self, alias: str, *, target: bool = False) -> dict[str, Any]:
        status = {
            "result": "PASS", "device_alias": f"Board {alias}",
            "port": self.ports[alias],
            "usb_identity_sha256": self.identities[alias],
            "radio_off_verified": True,
            "firmware": self._firmware(alias, target=target),
        }
        if alias != "B":
            status["host_baud"] = 460800 if alias == "C" and not target else 115200
        return status

    def _status_map(self, *, target_receivers: bool) -> dict[str, Any]:
        return {alias: self._status(alias, target=(target_receivers and alias in ("A", "C")))
                for alias in ("A", "B", "C")}

    def _flash_step(self, alias: str, digest: str, size: int, *, target: bool,
                    post_restore: bool = False) -> dict[str, Any]:
        artifact = "rawburst019_target" if target else f"restore_{alias}"
        return {
            "sequence": 1 if alias == "A" else 2,
            "board_alias": alias,
            "port": self.ports[alias],
            "usb_identity_sha256": self.identities[alias],
            "result": "PASS",
            "image_file": self.artifact_refs[artifact]["image_file"],
            "image_sha256": digest,
            "flash": {
                "image_file": self.artifact_refs[artifact]["image_file"],
                "image_sha256": digest,
                "readback_sha256": digest,
                "readback_bytes": size,
                "write_verify": "PASS",
                "readback_sha256_check": "PASS",
            },
            ("post_restore_status" if post_restore else "post_install_status"):
                self._status(alias, target=target),
        }

    def _build_installation(self) -> dict[str, Any]:
        target = self.artifact_refs["rawburst019_target"]
        return {
            "schema": "sdr8266-rawburst019-acqdiag-v2-installation/1",
            "mission": self.plan["mission"], "result": "PASS",
            "preregistration_sha256": self.plan_hash,
            "target_image_file": target["image_file"],
            "target_image_sha256": target["image_sha256"],
            "restore_image_sha256_by_alias": {
                "A": self.artifact_refs["restore_A"]["image_sha256"],
                "C": self.artifact_refs["restore_C"]["image_sha256"],
            },
            "ports": self.ports,
            "usb_identity_sha256_by_alias": self.identities,
            "installation_order": ["A", "C"],
            "profiles_verified": ["A", "C"],
            "installed_profiles_verified": True,
            "all_devices_radio_off_verified": True,
            "pre_install_status": self._status_map(target_receivers=False),
            "final_safe_off_status": self._status_map(target_receivers=True),
            "steps": [
                self._flash_step(alias, target["image_sha256"], target["image_bytes"], target=True)
                for alias in ("A", "C")
            ],
        }

    @staticmethod
    def _payload(amplitude_codes: int) -> bytes:
        words = []
        for index in range(2048):
            a = amplitude_codes if index & 1 else -amplitude_codes
            words.append(0xABC00000 | (a & 0x3FF))
        return b"".join(struct.pack("<I", word) for word in words)

    def _capture_result(self, schedule: dict[str, Any], payload_name: str,
                        receipt_name: str, payload: bytes) -> dict[str, Any]:
        run_sequence = schedule["sequence"]
        protocol_sequence = 1
        source_off = schedule["source_mode"] == "source-off"
        payload_sha = hashlib.sha256(payload).hexdigest().upper()
        crc = f"{zlib.crc32(payload) & 0xFFFFFFFF:08X}"
        nonce = f"{run_sequence:08X}"
        prefill = "5AA"
        marker = (int(prefill, 16) << 20) | (0x00050000 ^ ((protocol_sequence & 0xFFF) << 4))
        prefill_crc = 0
        for index in range(2048):
            prefill_crc = zlib.crc32(struct.pack("<I", marker ^ index), prefill_crc)
        prefill_crc_hex = f"{prefill_crc & 0xFFFFFFFF:08X}"
        receiver = schedule["receiver_alias"]
        sidecar: dict[str, Any] = {
            "result": "PASS", "claim_class": "PHYSICAL-FINITE-RAWBURST",
            "capture_sequence": protocol_sequence, "channel": 1,
            "sample_count": 2048, "received_sample_count": 2048,
            "payload_bytes": len(payload), "payload_file": payload_name,
            "receipt_file": receipt_name, "payload_sha256": payload_sha,
            "payload_crc32_expected": crc, "payload_crc32_actual": crc,
            "payload_crc32_algorithm":
                "CRC-32/ISO-HDLC over all four little-endian bytes per sample word",
            "capture_port": self.ports[receiver],
            "capture_port_usb_identity_sha256": self.identities[receiver],
            "source_port_usb_identity_sha256": self.identities["B"],
            "receiver_pll_offset_units_requested": 0,
            "source_pll_offset_units_requested": 0,
            "encoding": "raw32-le-u32", "serial_baud": 115200,
            "serial_format": "8N1", "source_off_control": source_off,
            "source_rf_stimulus_commanded_by_capture_host": not source_off,
            "radio_state_after_capture": "off",
            "device": {
                "chip": "ESP8266EX", "firmware": "sdr8266-rawburst",
                "version": "0.1.9", "cpu_mhz": 80, "flash_bytes": 4_194_304,
                "raw32_capable": True, "raw32_encoding": "raw32-le-u32",
                "raw32_prepare_go": True, "raw32_ready_lease_ms": 1500,
            },
            "capture_end_checks": {"changed": 2048, "guard": 0,
                                   "outside": 0, "radio_off": 1},
            "capture_integrity_gates": {
                "firmware_success_path": True, "crc32_match": True,
                "exact_sample_count": True, "outside_buffer_zero": True,
                "guard_zero": True,
                "target_unwritten_and_overrun_error_gates_passed": True,
                "radio_off": True,
            },
            "receiver_preparation": {
                "result": "READY", "sequence": protocol_sequence, "nonce": nonce,
                "sample_count": 2048, "prefill": prefill,
                "prefill_crc32": prefill_crc_hex,
                "prefill_crc32_host_expected": prefill_crc_hex,
                "prefill_readback_words": 2048,
                "prefill_readback_mismatches": 0,
                "lease_ms": 1500,
            },
            "raw32_prepare_go": {
                "go_attempted": True, "go_write_complete": True,
                "ready": {
                    "result": "READY", "sequence": protocol_sequence,
                    "sample_count": 2048, "prefill": prefill,
                    "prefill_crc32": prefill_crc_hex,
                    "prefill_crc32_host_expected": prefill_crc_hex,
                    "prefill_readback_words": 2048,
                    "prefill_readback_mismatches": 0, "nonce": nonce,
                    "lease_ms": 1500,
                },
                "ready_wire_fields": {
                    "seq": str(protocol_sequence), "nonce": nonce, "count": "2048",
                    "prefill": prefill, "lease_ms": "1500",
                    "prefill_words": "2048", "prefill_mismatches": "0",
                    "crc32": prefill_crc_hex,
                },
                "end_wire_fields": {
                    "seq": str(protocol_sequence), "changed": "2048", "prefill": prefill,
                    "prefill_words": "2048", "prefill_mismatches": "0",
                    "prefill_crc32": prefill_crc_hex,
                    "guard": "0", "outside": "0", "radio_off": "1", "nonce": nonce,
                },
                "trailer_sequence": protocol_sequence, "trailer_nonce": nonce,
                "source_association_scope": "commanded source gate; no shared RF/sample clock",
            },
        }
        if source_off:
            off_firmware = self._firmware("B")
            sidecar["source_state_gate"] = {"result": "PASS"}
            sidecar["source_off_status"] = {
                "radio_off_verified": True,
                "before_receiver_init": off_firmware,
                "after_receiver_prepare": off_firmware,
                "after_capture": {
                    "result": "PASS", "radio_off_verified": True,
                    "firmware": off_firmware,
                },
            }
            sidecar["source_control"] = None
        else:
            sidecar["source_state_gate"] = None
            sidecar["source_off_status"] = None
            sidecar["source_control"] = {
                "start": {
                    "start_ack": "TX_STARTING mode=rawburst-window pulse_ms=30 "
                    "sdk_timer_gate_deadline_ms=100 "
                    "channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 "
                    "measured_rf_power=false",
                    "source_pll_offset_units_requested": 0,
                },
                "capture_gate_check": {
                    "pulse_duration_ms": 30, "tx_active_readback": True,
                    "tone_gate_register_readback": True,
                },
                "capture_gate_go_admission": {
                    "result": "PASS", "estimated_remaining_after_go_line_us": 20_000,
                    "required_remaining_after_go_line_us": 10_000,
                },
                "finish": {
                    "shutdown_checks_passed": True,
                    "pll_offset_center_restore_verified": True,
                    "stop_ack": ("TX_STOPPED reason=rawburst-window-complete "
                                 "tx_mode=rawburst-window"),
                    "final_firmware": {"radio": "off", "shutdown_checks_passed": True},
                },
            }
        return sidecar

    def _build_run_order(self) -> dict[str, Any]:
        rows = []
        for schedule in self.plan["schedule"]:
            sequence = schedule["sequence"]
            name = (f"capture-{sequence:02d}-{schedule['receiver_alias']}-"
                    f"{schedule['source_mode']}.raw32")
            receipt_name = name + ".capture.json"
            amplitude = 40 if schedule["source_mode"] == "bounded-active" else 10
            payload = self._payload(amplitude)
            payload_path = self.run_dir / name
            payload_path.write_bytes(payload)
            sidecar = self._capture_result(schedule, name, receipt_name, payload)
            sidecar_path = self.run_dir / receipt_name
            _write_json(sidecar_path, sidecar)
            alias = schedule["receiver_alias"]
            rows.append({
                **schedule,
                "result": "PASS",
                "receiver_port": self.ports[alias],
                "receiver_usb_identity_sha256": self.identities[alias],
                "source_alias": "B", "source_port": self.ports["B"],
                "source_usb_identity_sha256": self.identities["B"],
                "payload_file": name, "payload_sha256": _sha(payload_path),
                "capture_receipt_file": receipt_name,
                "capture_receipt_sha256": _sha(sidecar_path),
                "capture_result": sidecar,
                "receiver_status_before": self._status(alias, target=True),
                "receiver_status_after": self._status(alias, target=True),
                "source_status_before": self._status("B"),
                "source_status_after": self._status("B"),
            })
        return {
            "schema": "sdr8266-rawburst019-acqdiag-v2-run-order/1",
            "mission": self.plan["mission"], "result": "PASS", "failure": None,
            "preregistration_sha256": self.plan_hash,
            "preregistration_file": self.output_paths["preregistration"],
            "installation_checkpoint_sha256": self.installation_hash,
            "installation_checkpoint_file": self.output_paths["installation_checkpoint"],
            "ports": self.ports,
            "usb_identity_sha256_by_alias": self.identities,
            "target_image_sha256": self.artifact_refs["rawburst019_target"]["image_sha256"],
            "expected_schedule": self.plan["schedule"],
            "captures": rows, "completed_sequence_count": 8,
            "active_event_count": 4, "active_event_attempt_count": 4,
            "active_event_count_scope": (
                "Completed bounded-active capture rows with passing source start/gate/stop "
                "and post-capture off receipts; not independent RF measurement."),
            "protocol_safety_probes": {
                "wrong_nonce_and_expired_lease": {
                    "result": "PASS", "valid_go_sent": False,
                    "source_port_opened": False, "radio_off_verified": True,
                    "wrong_nonce_rejection": {
                        "result": "PASS",
                        "response": "ERR RAW32 GO token-or-lease radio_off=1",
                    },
                    "expired_ready_rejection": {
                        "result": "PASS",
                        "response": "ERR RAW32 GO token-or-lease radio_off=1",
                    },
                },
                "duplicate_consumed_token": {
                    "result": "PASS", "valid_go_sent": False,
                    "radio_off_verified": True,
                    "response": "ERR RAW32 GO token-or-lease radio_off=1",
                },
            },
            "final_status": self._status_map(target_receivers=True),
            "all_devices_radio_off_verified": True,
        }

    def _build_restoration(self) -> dict[str, Any]:
        steps = []
        for alias in ("A", "C"):
            artifact = self.artifact_refs[f"restore_{alias}"]
            step = self._flash_step(alias, artifact["image_sha256"], artifact["image_bytes"],
                                    target=False, post_restore=True)
            steps.append(step)
        return {
            "schema": "sdr8266-rawburst019-acqdiag-v2-restoration/1",
            "mission": self.plan["mission"], "result": "PASS",
            "preregistration_sha256": self.plan_hash,
            "installation_checkpoint_sha256": self.installation_hash,
            "run_order_sha256": self.order_hash,
            "ports": self.ports,
            "usb_identity_sha256_by_alias": self.identities,
            "restoration_order": ["A", "C"],
            "restored_profile_verified_by_alias": {"A": True, "C": True},
            "restored_profile_verified": True,
            "all_devices_radio_off_verified": True,
            "steps": steps,
            "final_safe_off_status": self._status_map(target_receivers=False),
        }

    def _build_analysis(self) -> dict[str, Any]:
        captures = []
        grouped: dict[str, list[dict[str, Any]]] = {}
        for row in self.order["captures"]:
            payload = (self.run_dir / row["payload_file"]).read_bytes()
            item = {key: row[key] for key in
                    ("sequence", "pair_id", "receiver_alias", "source_mode")}
            item["metrics"] = independent_metrics(payload)
            captures.append(item)
            grouped.setdefault(row["pair_id"], []).append(item)
        pair_rows = []
        for pair_id, alias in (("A-P1", "A"), ("C-P1", "C"),
                               ("C-P2", "C"), ("A-P2", "A")):
            members = grouped[pair_id]
            active = next(row for row in members if row["source_mode"] == "bounded-active")
            off = next(row for row in members if row["source_mode"] == "source-off")
            active_rms = active["metrics"]["mean_removed_rms_normalized_code_units"]
            off_rms = off["metrics"]["mean_removed_rms_normalized_code_units"]
            pair_rows.append({
                "pair_id": pair_id, "receiver_alias": alias,
                "active_rms_normalized_code_units": active_rms,
                "source_off_rms_normalized_code_units": off_rms,
                "control_rms_floor_normalized_code_units": 0.001,
                "active_to_off_rms_ratio": active_rms / off_rms,
                "minimum_ratio": 3.0, "result": "PASS",
                "scope": "paired commanded-source-state code-domain AC RMS screen",
            })
        receiver_results = {}
        for alias in ("A", "C"):
            pairs = [row for row in pair_rows if row["receiver_alias"] == alias]
            receiver_results[alias] = {
                "receiver_alias": alias, "pair_count": 2,
                "pair_results": pairs, "result": "PASS",
            }
        return {
            "schema": "sdr8266-rawburst019-acqdiag-v2-analysis/1",
            "analysis_result": "PASS",
            "preregistration_sha256": self.plan_hash,
            "installation_checkpoint_sha256": self.installation_hash,
            "run_order_sha256": self.order_hash,
            "restoration_sha256": self.restoration_hash,
            "capture_count": 8,
            "scientific_disposition": "PASS",
            "gates": {
                "acquisition_integrity": "PASS",
                "source_state_validation": "PASS",
                "per_receiver_code_domain_screen": "PASS",
                "overall_replication": "PASS",
            },
            "captures": captures, "pair_results": pair_rows,
            "receiver_results": receiver_results,
            "no_cross_receiver_averaging": True,
        }

    def paths(self) -> tuple[Path, Path, Path, Path, Path]:
        return (self.order_path, self.analysis_path, self.plan_path,
                self.installation_path, self.restoration_path)

    def refresh_chain(self) -> None:
        _write_json(self.order_path, self.order)
        self.order_hash = _sha(self.order_path)
        self.restoration["run_order_sha256"] = self.order_hash
        _write_json(self.restoration_path, self.restoration)
        self.restoration_hash = _sha(self.restoration_path)
        self.analysis["run_order_sha256"] = self.order_hash
        self.analysis["restoration_sha256"] = self.restoration_hash
        _write_json(self.analysis_path, self.analysis)


class VerifyRawburst019AcqdiagV2Tests(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory(prefix="acqdiag-v2-", dir=ROOT)
        self.fixture = AcqdiagV2Fixture(Path(self._temp.name))

    def tearDown(self) -> None:
        self._temp.cleanup()

    def _verify(self) -> dict[str, Any]:
        return verify(*self.fixture.paths())

    def test_valid_synthetic_chain_and_independent_metrics_pass(self) -> None:
        report = self._verify()
        self.assertEqual(report["result"], "PASS")
        self.assertEqual(report["scientific_disposition"], "PASS")
        self.assertEqual(len(report["capture_results"]), 8)
        self.assertEqual([row["pair_id"] for row in report["pair_results"]],
                         ["A-P1", "C-P1", "C-P2", "A-P2"])
        self.assertEqual(report["receiver_results"]["A"]["result"], "PASS")
        self.assertEqual(report["receiver_results"]["C"]["result"], "PASS")
        self.assertEqual(report["planned_verifier_source_sha256"], None)
        self.assertEqual(len(report["verification_notes"]), 2)
        self.assertEqual(report["verifier_source_file"],
                         "tools/verify_rawburst019_acqdiag_v2.py")
        self.assertEqual(len(report["verifier_source_sha256"]), 64)
        self.assertEqual(report["capture_results"][1]["sequence"], 2)
        self.assertEqual(report["capture_results"][1]["protocol_sequence"], 1)
        self.assertEqual(report["capture_results"][0]["metrics"][
            "mean_removed_rms_normalized_code_units"], 40 / 512)

    def test_rejects_mismatched_boot_local_protocol_sequence(self) -> None:
        row = self.fixture.order["captures"][1]
        sidecar_path = self.fixture.run_dir / row["capture_receipt_file"]
        sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
        sidecar["raw32_prepare_go"]["ready_wire_fields"]["seq"] = "2"
        _write_json(sidecar_path, sidecar)
        row["capture_receipt_sha256"] = _sha(sidecar_path)
        row["capture_result"] = sidecar
        self.fixture.refresh_chain()
        with self.assertRaisesRegex(ValueError, "READY wire seq"):
            self._verify()

    def test_rejects_inconsistent_duplicate_ready_receipt(self) -> None:
        row = self.fixture.order["captures"][1]
        sidecar_path = self.fixture.run_dir / row["capture_receipt_file"]
        sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
        sidecar["receiver_preparation"]["sequence"] = 2
        _write_json(sidecar_path, sidecar)
        row["capture_receipt_sha256"] = _sha(sidecar_path)
        row["capture_result"] = sidecar
        self.fixture.refresh_chain()
        with self.assertRaisesRegex(ValueError, "READY receipt duplication"):
            self._verify()

    def test_rejects_reused_raw32_capture_nonce(self) -> None:
        first = self.fixture.order["captures"][0]
        second = self.fixture.order["captures"][1]
        first_sidecar = json.loads(
            (self.fixture.run_dir / first["capture_receipt_file"]).read_text(encoding="utf-8"))
        second_path = self.fixture.run_dir / second["capture_receipt_file"]
        second_sidecar = json.loads(second_path.read_text(encoding="utf-8"))
        nonce = first_sidecar["raw32_prepare_go"]["ready"]["nonce"]
        second_sidecar["raw32_prepare_go"]["ready"]["nonce"] = nonce
        second_sidecar["raw32_prepare_go"]["ready_wire_fields"]["nonce"] = nonce
        second_sidecar["raw32_prepare_go"]["end_wire_fields"]["nonce"] = nonce
        second_sidecar["raw32_prepare_go"]["trailer_nonce"] = nonce
        second_sidecar["receiver_preparation"]["nonce"] = nonce
        _write_json(second_path, second_sidecar)
        second["capture_receipt_sha256"] = _sha(second_path)
        second["capture_result"] = second_sidecar
        self.fixture.refresh_chain()
        with self.assertRaisesRegex(ValueError, "reuses a RAW32 one-shot nonce"):
            self._verify()

    def test_rejects_build_receipt_bound_to_a_different_image_path(self) -> None:
        receipt_path = self.fixture.base / "rawburst019_target-build.json"
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        receipt["image_file"] = "another-image.bin"
        _write_json(receipt_path, receipt)
        self.fixture.plan["artifacts"]["rawburst019_target"]["receipt_sha256"] = _sha(receipt_path)
        _write_json(self.fixture.plan_path, self.fixture.plan)
        with self.assertRaisesRegex(ValueError, "build receipt image path differs"):
            self._verify()

    def test_rejects_receiver_profile_with_mismatched_explicit_alias(self) -> None:
        self.fixture.plan["receiver_profiles_during_run"]["A"]["board_alias"] = "C"
        _write_json(self.fixture.plan_path, self.fixture.plan)
        with self.assertRaisesRegex(ValueError, "receiver profile board_alias differs"):
            self._verify()

    def test_signed_ten_bit_decode_ignores_opaque_upper_twelve_bits(self) -> None:
        payload = b"".join(
            struct.pack("<I", 0xABC00000 | ((b & 0x3FF) << 10) | (a & 0x3FF))
            for a, b in ((-512, 511), (511, -512)) * 1024
        )
        metrics = independent_metrics(payload)
        self.assertEqual(metrics["sample_count"], 2048)
        self.assertEqual(metrics["mean_removed_rms_normalized_code_units"],
                         math.sqrt(2.0 * (1023.0 / 1024.0) ** 2))

    def test_rejects_absolute_and_parent_traversal_capture_paths(self) -> None:
        for field, bad in (("payload_file", "C:/outside/payload.raw32"),
                           ("payload_file", "../outside/payload.raw32"),
                           ("capture_receipt_file", "subdir/../../outside.json")):
            with self.subTest(field=field, path=bad):
                original = self.fixture.order["captures"][0][field]
                self.fixture.order["captures"][0][field] = bad
                self.fixture.refresh_chain()
                with self.assertRaises(ValueError):
                    self._verify()
                self.fixture.order["captures"][0][field] = original
                self.fixture.refresh_chain()

    def test_rejects_nonfinite_json_overflow(self) -> None:
        text = self.fixture.analysis_path.read_text(encoding="utf-8")
        needle = '"mean_removed_rms_normalized_code_units": 0.078125'
        text = text.replace(needle, '"mean_removed_rms_normalized_code_units": 1e999', 1)
        self.assertIn("1e999", text)
        self.fixture.analysis_path.write_text(text, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "non-finite"):
            self._verify()

    def test_rejects_mismatched_capture_identity(self) -> None:
        self.fixture.order["captures"][0]["receiver_usb_identity_sha256"] = "F" * 64
        self.fixture.refresh_chain()
        with self.assertRaisesRegex(ValueError, "receiver_usb_identity"):
            self._verify()

    def test_rejects_wrong_firmware_profile_before_capture(self) -> None:
        row = self.fixture.order["captures"][0]
        row["receiver_status_before"]["firmware"]["version"] = "0.1.8"
        self.fixture.refresh_chain()
        with self.assertRaisesRegex(ValueError, "firmware version"):
            self._verify()

    def test_rejects_guard_corruption_even_when_receipt_hashes_are_updated(self) -> None:
        row = self.fixture.order["captures"][0]
        sidecar_path = self.fixture.run_dir / row["capture_receipt_file"]
        sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
        sidecar["capture_end_checks"]["guard"] = 1
        _write_json(sidecar_path, sidecar)
        row["capture_receipt_sha256"] = _sha(sidecar_path)
        row["capture_result"] = sidecar
        self.fixture.refresh_chain()
        with self.assertRaisesRegex(ValueError, "end check guard"):
            self._verify()

    def test_rejects_payload_crc_mismatch_even_when_hashes_are_updated(self) -> None:
        row = self.fixture.order["captures"][0]
        sidecar_path = self.fixture.run_dir / row["capture_receipt_file"]
        sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
        sidecar["payload_crc32_actual"] = "00000000"
        _write_json(sidecar_path, sidecar)
        row["capture_receipt_sha256"] = _sha(sidecar_path)
        row["capture_result"] = sidecar
        self.fixture.refresh_chain()
        with self.assertRaisesRegex(ValueError, "payload_crc32_actual"):
            self._verify()

    def test_rejects_bad_prefill_readback_crc(self) -> None:
        row = self.fixture.order["captures"][1]
        sidecar_path = self.fixture.run_dir / row["capture_receipt_file"]
        sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
        sidecar["raw32_prepare_go"]["ready_wire_fields"]["crc32"] = "00000000"
        _write_json(sidecar_path, sidecar)
        row["capture_receipt_sha256"] = _sha(sidecar_path)
        row["capture_result"] = sidecar
        self.fixture.refresh_chain()
        with self.assertRaisesRegex(ValueError, "READY wire crc32"):
            self._verify()

    def test_rejects_false_source_off_status(self) -> None:
        row = self.fixture.order["captures"][1]
        sidecar_path = self.fixture.run_dir / row["capture_receipt_file"]
        sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
        sidecar["source_off_status"]["radio_off_verified"] = False
        _write_json(sidecar_path, sidecar)
        row["capture_receipt_sha256"] = _sha(sidecar_path)
        row["capture_result"] = sidecar
        self.fixture.refresh_chain()
        with self.assertRaisesRegex(ValueError, "source-off status"):
            self._verify()

    def test_rejects_active_source_without_normal_stop(self) -> None:
        row = self.fixture.order["captures"][0]
        sidecar_path = self.fixture.run_dir / row["capture_receipt_file"]
        sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
        sidecar["source_control"]["finish"]["stop_ack"] = (
            "TX_STOPPED reason=emergency tx_mode=rawburst-window")
        _write_json(sidecar_path, sidecar)
        row["capture_receipt_sha256"] = _sha(sidecar_path)
        row["capture_result"] = sidecar
        self.fixture.refresh_chain()
        with self.assertRaisesRegex(ValueError, "TX_STOPPED"):
            self._verify()

    def test_rejects_active_source_without_100ms_timer_fallback_ack(self) -> None:
        row = self.fixture.order["captures"][0]
        sidecar_path = self.fixture.run_dir / row["capture_receipt_file"]
        sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
        sidecar["source_control"]["start"]["start_ack"] = sidecar[
            "source_control"]["start"]["start_ack"].replace(
                "sdk_timer_gate_deadline_ms=100 ", "")
        _write_json(sidecar_path, sidecar)
        row["capture_receipt_sha256"] = _sha(sidecar_path)
        row["capture_result"] = sidecar
        self.fixture.refresh_chain()
        with self.assertRaisesRegex(ValueError, "exact 30 ms start acknowledgement"):
            self._verify()

    def test_rejects_inaccurate_primary_pair_summary(self) -> None:
        self.fixture.analysis["pair_results"][0]["result"] = "FAIL"
        _write_json(self.fixture.analysis_path, self.fixture.analysis)
        with self.assertRaisesRegex(ValueError, "analysis pair 1 result"):
            self._verify()

    def test_rejects_partial_or_inexact_ac_restore(self) -> None:
        self.fixture.restoration["steps"][1]["flash"]["readback_sha256"] = "F" * 64
        self.fixture.refresh_chain()
        with self.assertRaisesRegex(ValueError, "flash readback_sha256"):
            self._verify()

    def test_rejects_false_top_level_restore_profile_flag(self) -> None:
        self.fixture.restoration["restored_profile_verified"] = False
        self.fixture.refresh_chain()
        with self.assertRaisesRegex(ValueError, "restoration result/schema/hash chain"):
            self._verify()

    def test_rejects_final_radio_on_device(self) -> None:
        self.fixture.order["final_status"]["B"]["radio_off_verified"] = False
        self.fixture.refresh_chain()
        with self.assertRaisesRegex(ValueError, "run final status Board B radio-off"):
            self._verify()

    def test_rejects_unsubstantiated_active_event_count(self) -> None:
        self.fixture.order["active_event_count_scope"] = "scheduled active rows; RF confirmed"
        self.fixture.refresh_chain()
        with self.assertRaisesRegex(ValueError, "source event count scope"):
            self._verify()

    def test_rejects_exact_schedule_field_tampering(self) -> None:
        self.fixture.plan["schedule"][0]["source_pll_offset_units"] = 1
        _write_json(self.fixture.plan_path, self.fixture.plan)
        with self.assertRaisesRegex(ValueError, "plan schedule row 1 differs"):
            self._verify()

    def test_rejects_plan_that_omits_sdk_timer_fallback_deadline(self) -> None:
        self.fixture.plan["source_profile"]["sdk_timer_gate_deadline_ms"] = 30
        _write_json(self.fixture.plan_path, self.fixture.plan)
        with self.assertRaisesRegex(ValueError, "source profile sdk_timer_gate_deadline_ms"):
            self._verify()

    def test_rejects_fixed_analysis_with_wrong_sdk_timer_deadline(self) -> None:
        self.fixture.plan["fixed_analysis"]["source_state_validation"][
            "sdk_timer_gate_deadline_ms"] = 30
        _write_json(self.fixture.plan_path, self.fixture.plan)
        with self.assertRaisesRegex(ValueError, "source-state plan sdk_timer_gate_deadline_ms"):
            self._verify()


if __name__ == "__main__":
    unittest.main()
