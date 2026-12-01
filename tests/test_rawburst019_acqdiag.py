from __future__ import annotations

import hashlib
import json
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst019_acqdiag import analyze_run_order  # noqa: E402
from sdr8266.rawburst_replay import (  # noqa: E402
    CAP20_CONVENTION,
    RAW32_ENCODING,
    RAW32_NORMALIZATION,
    _raw32_prefill_crc32,
)


def _payload_from_iq(iq: np.ndarray) -> bytes:
    a = np.clip(np.rint(iq.real * 512.0), -512, 511).astype(np.int32)
    b = np.clip(np.rint(-iq.imag * 512.0), -512, 511).astype(np.int32)
    words = ((0x003 << 20) | ((b & 0x3FF) << 10) | (a & 0x3FF))
    return b"".join(struct.pack("<I", int(word)) for word in words)


def _valid_iq(mode: str, offset: int, sequence: int) -> np.ndarray:
    n = np.arange(2048, dtype=np.float64)
    if mode == "bounded-active":
        frequency = 0.025 if offset == 0 else 0.075
        phase = 0.2 + sequence * 0.01
        return (0.30 * np.exp(2j * np.pi * frequency * n + 1j * phase)).astype(np.complex64)
    rng = np.random.default_rng(sequence)
    return (rng.normal(0.0, 0.012, n.size) +
            1j * rng.normal(0.0, 0.012, n.size)).astype(np.complex64)


class Rawburst019AcquisitionDiagnosticTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.captures_dir = self.root / "captures"
        self.captures_dir.mkdir()
        self.run_order = self._make_run_order()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _make_receipt(self, payload: bytes, *, sequence: int,
                      offset: int, mode: str) -> dict[str, object]:
        digest = hashlib.sha256(payload).hexdigest().upper()
        crc = f"{zlib.crc32(payload) & 0xFFFFFFFF:08X}"
        prefill_crc = f"{_raw32_prefill_crc32('5AA', sequence):08X}"
        nonce = f"{sequence:08X}"
        source_off = mode == "source-off"
        receipt: dict[str, object] = {
            "result": "PASS",
            "encoding": RAW32_ENCODING,
            "complex_convention": CAP20_CONVENTION,
            "normalization": RAW32_NORMALIZATION,
            "sample_rate_hz_user_supplied": 40_000_000.0,
            "sample_rate_is_physical_measurement": False,
            "sample_count": 2048,
            "received_sample_count": 2048,
            "payload_bytes": len(payload),
            "payload_sha256": digest,
            "payload_crc32_expected": crc,
            "payload_crc32_actual": crc,
            "payload_crc32_algorithm": (
                "CRC-32/ISO-HDLC over all four little-endian bytes per sample word"),
            "radio_state_after_capture": "off",
            "continuity_status": "finite snapshot; inter-capture gaps and sample clock unmeasured",
            "capture_sequence": sequence,
            "capture_port_usb_identity_sha256": "C" * 64,
            "source_port_usb_identity_sha256": "B" * 64,
            "capture_end_checks": {
                "changed": 2048, "outside": 0, "guard": 0, "radio_off": 1,
            },
            "capture_integrity_gates": {
                "firmware_success_path": True,
                "crc32_match": True,
                "exact_sample_count": True,
                "outside_buffer_zero": True,
                "guard_zero": True,
                "target_unwritten_and_overrun_error_gates_passed": True,
                "radio_off": True,
            },
            "channel": 1,
            "receiver_pll_offset_units_requested": offset,
            "receiver_pll_offset_hardware_readback": False,
            "receiver_pll_center_restore_issued": offset != 0,
            "source_pll_offset_units_requested": 0,
            "source_off_control": source_off,
            "source_rf_stimulus_commanded_by_capture_host": not source_off,
            "device": {
                "firmware": "sdr8266-rawburst",
                "version": "0.1.9",
                "chip": "ESP8266EX",
                "cpu_mhz": 80,
                "serial_baud": 115200,
                "serial_format": "8N1",
                "flash_bytes": 4_194_304,
                "capture_map_safe": True,
                "raw32_capable": True,
                "raw32_encoding": RAW32_ENCODING,
                "raw32_prepare_go": True,
                "raw32_ready_lease_ms": 1500,
            },
            "receiver_preparation": {"prefill": "5AA", "result": "READY"},
            "raw32_prepare_go": {
                "go_attempted": True,
                "go_write_complete": True,
                "ready": {
                    "result": "READY", "sequence": sequence, "nonce": nonce,
                    "prefill": "5AA", "sample_count": 2048,
                    "prefill_crc32": prefill_crc,
                    "prefill_crc32_host_expected": prefill_crc,
                },
                "ready_wire_fields": {
                    "seq": str(sequence), "nonce": nonce, "count": "2048",
                    "prefill": "5AA", "crc32": prefill_crc,
                    "lease_ms": "1500", "prefill_words": "2048",
                    "prefill_mismatches": "0",
                },
                "end_wire_fields": {
                    "seq": str(sequence), "nonce": nonce,
                    "changed": "2048", "outside": "0", "guard": "0",
                    "radio_off": "1", "prefill": "5AA",
                    "prefill_words": "2048", "prefill_mismatches": "0",
                    "prefill_crc32": prefill_crc,
                },
                "trailer_sequence": sequence,
                "trailer_nonce": nonce,
                "source_association_scope": "synthetic test fixture; no RF claim",
            },
        }
        if source_off:
            receipt["source_state_gate"] = {"result": "PASS"}
            receipt["source_off_status"] = {
                "radio_off_verified": True,
                "before_receiver_init": {"radio": "off"},
                "after_receiver_prepare": {"radio": "off"},
                "after_capture": {
                    "result": "PASS", "radio_off_verified": True,
                    "firmware": {"radio": "off"},
                },
            }
        else:
            receipt["source_control"] = {
                "start": {"source_pll_offset_units_requested": 0},
                "capture_gate_check": {
                    "tx_active_readback": True,
                    "tone_gate_register_readback": True,
                },
                "capture_gate_go_admission": {
                    "result": "PASS", "estimated_remaining_after_go_line_us": 22_000,
                },
                "finish": {"shutdown_checks_passed": True},
            }
        return receipt

    def _write_capture(self, *, sequence: int, pair_id: str, offset: int,
                       mode: str, iq: np.ndarray) -> dict[str, object]:
        payload_path = self.captures_dir / f"capture-{sequence:02d}.raw32"
        receipt_path = Path(f"{payload_path}.capture.json")
        payload = _payload_from_iq(iq)
        payload_path.write_bytes(payload)
        receipt = self._make_receipt(payload, sequence=sequence, offset=offset, mode=mode)
        receipt_path.write_text(json.dumps(receipt, sort_keys=True), encoding="utf-8")
        return {
            "receiver_port": "COM12",
            "receiver_usb_identity_sha256": "C" * 64,
            "source_alias": "B",
            "source_port": "COM24",
            "source_usb_identity_sha256": "B" * 64,
            "sequence": sequence,
            "pair_id": pair_id,
            "receiver_alias": "C",
            "receiver_pll_offset_units_requested": offset,
            "source_pll_offset_units_requested": 0,
            "source_mode": mode,
            "payload_file": str(payload_path),
            "payload_sha256": hashlib.sha256(payload).hexdigest().upper(),
            "capture_receipt_file": str(receipt_path),
            "capture_receipt_sha256": hashlib.sha256(receipt_path.read_bytes()).hexdigest().upper(),
        }

    def _make_run_order(self, *, constant_center_active_sequence: int | None = None
                        ) -> dict[str, object]:
        schedule = [
            (0, "C-R0-B1", "bounded-active"),
            (0, "C-R0-B1", "source-off"),
            (12, "C-R12-B1", "source-off"),
            (12, "C-R12-B1", "bounded-active"),
            (0, "C-R0-B2", "source-off"),
            (0, "C-R0-B2", "bounded-active"),
            (12, "C-R12-B2", "bounded-active"),
            (12, "C-R12-B2", "source-off"),
        ]
        captures = []
        expected_schedule = []
        pair_orders = {}
        for _offset, pair_id, mode in schedule:
            pair_orders.setdefault(
                pair_id, "on-first" if mode == "bounded-active" else "off-first")
        for sequence, (offset, pair_id, mode) in enumerate(schedule, start=1):
            iq = _valid_iq(mode, offset, sequence)
            if sequence == constant_center_active_sequence:
                iq = np.full(2048, complex(-0.5, 0.5), dtype=np.complex64)
            block = int(pair_id[-1])
            capture = self._write_capture(
                sequence=sequence, pair_id=pair_id, offset=offset, mode=mode, iq=iq)
            capture.update({
                "block": block, "pair_order": pair_orders[pair_id], "prefill": "0x5AA",
            })
            captures.append(capture)
            expected_schedule.append({
                "sequence": sequence, "pair_id": pair_id, "receiver_alias": "C",
                "receiver_pll_offset_units": offset, "block": block,
                "pair_order": pair_orders[pair_id], "source_mode": mode,
                "prefill": "0x5AA",
            })
        return {
            "schema": "sdr8266-rawburst019-acqdiag-run-order/1",
            "result": "PASS",
            "ports": {"A": "COM21", "B": "COM24", "C": "COM12"},
            "usb_identity_sha256_by_alias": {
                "A": "A" * 64, "B": "B" * 64, "C": "C" * 64,
            },
            "completed_sequence_count": 8,
            "all_devices_radio_off_verified": True,
            "failure": None,
            "protocol_safety_probes": {
                "wrong_nonce_and_expired_token": {
                    "result": "PASS", "valid_go_sent": False,
                },
                "duplicate_consumed_token": {
                    "result": "PASS", "valid_go_sent": False,
                    "radio_off_verified": True,
                },
            },
            "expected_schedule": expected_schedule,
            "captures": captures,
        }

    def _analyze(self, run_order: dict[str, object]) -> dict[str, object]:
        run_order_path = self.root / "run-order.json"
        run_order_path.write_text(json.dumps(run_order), encoding="utf-8")
        return analyze_run_order(run_order, run_order_path=run_order_path)

    def test_dynamic_records_pass_both_pair_screens_and_offset12_consistency(self) -> None:
        report = self._analyze(self.run_order)
        self.assertEqual(report["analysis_result"], "PASS")
        self.assertEqual(report["capture_count"], 8)
        gates = report["gates"]
        self.assertEqual(gates["acquisition_integrity"], "PASS")
        self.assertEqual(gates["source_state_validation"], "PASS")
        self.assertEqual(gates["rf_output_calibration"], "NOT-ASSESSED")
        self.assertEqual(gates["sample_clock_calibration"], "NOT-ASSESSED")
        self.assertEqual(
            gates["offset_plus_12_active_content_consistency_screen"]["result"], "PASS")
        self.assertEqual(gates["commanded_source_state_ac_rms_screen"]["offset_0"]["result"],
                         "PASS")
        self.assertEqual(
            gates["commanded_source_state_ac_rms_screen"]["offset_plus_12"]["result"],
            "PASS")
        active = next(row for row in report["captures"]
                      if row["source_mode"] == "bounded-active")
        self.assertGreater(active["metrics"]["unique_signed_ab_pair_count"], 1)
        self.assertGreater(active["metrics"]["normalized_complex_mean"]["magnitude"], 0)
        self.assertGreater(active["metrics"]["mean_removed_rms_normalized_code_units"], 0)
        self.assertIsInstance(active["metrics"]["phase_slope_cycles_per_sample"], float)

    def test_constant_center_record_is_reported_without_detection_claim(self) -> None:
        run_order = self._make_run_order(constant_center_active_sequence=1)
        report = self._analyze(run_order)
        constant = next(row for row in report["captures"]
                        if row["sequence"] == 1)
        metrics = constant["metrics"]
        self.assertEqual(metrics["unique_signed_ab_pair_count"], 1)
        self.assertEqual(metrics["constant_signed_ab_pair"], [-256, -256])
        self.assertEqual(metrics["normalized_complex_mean"]["real"], -0.5)
        self.assertEqual(metrics["normalized_complex_mean"]["imag"], 0.5)
        self.assertEqual(metrics["mean_removed_rms_normalized_code_units"], 0.0)
        self.assertEqual(metrics["lag1_coherence"], 0.0)
        self.assertIsNone(metrics["phase_slope_cycles_per_sample"])
        self.assertEqual(report["gates"]["acquisition_integrity"], "PASS")
        self.assertIn("not evidence of no RF",
                      report["centered_active_content_summary"]["scope"])

    def test_offset12_consistency_failure_does_not_mask_centered_pair_pass(self) -> None:
        run_order = self._make_run_order()
        for row in run_order["captures"]:
            if (row["receiver_pll_offset_units_requested"] == 12 and
                    row["source_mode"] == "bounded-active"):
                sequence = row["sequence"]
                # Historical +12 null behavior is represented here as constant
                # records; this secondary screen must not gate the centered pairs.
                iq = np.full(2048, complex(0.02, -0.01), dtype=np.complex64)
                row.update(self._write_capture(
                    sequence=sequence, pair_id=row["pair_id"], offset=12,
                    mode="bounded-active", iq=iq))
                row.update({"block": row["block"], "pair_order": row["pair_order"],
                            "prefill": "0x5AA"})
        report = self._analyze(run_order)
        self.assertEqual(
            report["gates"]["offset_plus_12_active_content_consistency_screen"]["result"],
            "FAIL")
        screens = report["gates"]["commanded_source_state_ac_rms_screen"]
        self.assertEqual(screens["offset_0"]["result"], "PASS")
        self.assertEqual(screens["offset_plus_12"]["result"], "FAIL")
        self.assertEqual(report["diagnostic_disposition"],
                         "CENTERED_CODE_AC_SCREEN_ONLY_PASS")

    def test_offset12_control_floor_does_not_mask_centered_pair_pass(self) -> None:
        run_order = self._make_run_order()
        for row in run_order["captures"]:
            if (row["receiver_pll_offset_units_requested"] == 12 and
                    row["source_mode"] == "source-off"):
                sequence = row["sequence"]
                iq = np.full(2048, complex(-0.1, 0.05), dtype=np.complex64)
                row.update(self._write_capture(
                    sequence=sequence, pair_id=row["pair_id"], offset=12,
                    mode="source-off", iq=iq))
                row.update({"block": row["block"], "pair_order": row["pair_order"],
                            "prefill": "0x5AA"})
        report = self._analyze(run_order)
        screens = report["gates"]["commanded_source_state_ac_rms_screen"]
        self.assertEqual(screens["offset_0"]["result"], "PASS")
        self.assertEqual(screens["offset_plus_12"]["result"], "INCONCLUSIVE")
        self.assertEqual(report["diagnostic_disposition"],
                         "CENTERED_CODE_AC_SCREEN_ONLY_PASS")

    def test_receipt_hash_mismatch_fails_before_replay_metrics(self) -> None:
        row = self.run_order["captures"][0]
        row["capture_receipt_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "receipt hash differs"):
            self._analyze(self.run_order)

    def test_capture_rows_must_match_frozen_schedule(self) -> None:
        self.run_order["expected_schedule"][0]["source_mode"] = "source-off"
        with self.assertRaisesRegex(ValueError, "differs from the frozen"):
            self._analyze(self.run_order)

    def test_run_order_must_finish_all_rows_with_all_devices_off(self) -> None:
        self.run_order["all_devices_radio_off_verified"] = False
        with self.assertRaisesRegex(ValueError, "final radio-off PASS"):
            self._analyze(self.run_order)

    def test_malformed_sidecar_is_rejected_by_strict_raw32_replay(self) -> None:
        row = self.run_order["captures"][0]
        receipt_path = Path(row["capture_receipt_file"])
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        receipt["result"] = "FAIL"
        receipt_path.write_text(json.dumps(receipt, sort_keys=True), encoding="utf-8")
        row["capture_receipt_sha256"] = hashlib.sha256(
            receipt_path.read_bytes()).hexdigest().upper()
        with self.assertRaisesRegex(ValueError, "result PASS"):
            self._analyze(self.run_order)

    def test_sidecar_source_condition_must_match_run_order(self) -> None:
        row = self.run_order["captures"][0]
        row["source_mode"] = "source-off"
        with self.assertRaisesRegex(ValueError, "must contain one active and one source-off"):
            self._analyze(self.run_order)


if __name__ == "__main__":
    unittest.main()
