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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.append(str(ROOT / "tools"))

from sdr8266 import tx021analysis as analysis  # noqa: E402
from sdr8266.tx021_reference import analyze_raw32_bytes  # noqa: E402
from analyze_tx021_source_attribution import (  # noqa: E402
    _aggregate_campaign_result,
    _validate_current_identity_mapping,
)
from sdr8266.rawburst_replay import (  # noqa: E402
    CAP20_CONVENTION,
    RAW32_ENCODING,
    RAW32_NORMALIZATION,
    _raw32_prefill_crc32,
)

SOURCE_ID = "B" * 64
RECEIVER_ID = "C" * 64
PLAN_SHA = "P" * 64
PERMUTATION = ["source-off", "arm-only", "bounded-active"]


def _signed10(value: int) -> int:
    value &= 0x3FF
    return value - 0x400 if value & 0x200 else value


def _schedule_row_sha(row: dict) -> str:
    return analysis._schedule_row_sha256(row)


def _capture(directory: Path, sequence: int, condition: str, code: int,
             *, source_state_ok: bool = True,
             alternating_sign: bool = False,
             varying_ab_codes: bool = False) -> dict:
    payload_path = directory / f"row-{sequence:02d}.raw32"
    payload_relative = f"captures/row-{sequence:02d}.raw32"
    run_payload = f"evidence/physical/mock/captures/row-{sequence:02d}.raw32"
    nonce = f"{sequence:08X}"
    firmware_sequence = 1000 + sequence
    prefill = "5AA"
    prefill_crc = f"{_raw32_prefill_crc32(prefill, firmware_sequence):08X}"
    samples = []
    for index in range(2048):
        if varying_ab_codes:
            a_span = (index * 37) % 31 - 15
            b_span = (index * 19 + 7) % 31 - 15
            a = code * a_span // 15
            b = code * b_span // 15
        else:
            a = -code if alternating_sign and index % 2 else code
            b = 0
        word = ((int(prefill, 16) << 20) | (a & 0x3FF) | ((b & 0x3FF) << 10))
        samples.append(word)
    blob = struct.pack("<2048I", *samples)
    payload_path.write_bytes(blob)
    payload_sha = hashlib.sha256(blob).hexdigest().upper()
    payload_crc = f"{zlib.crc32(blob) & 0xFFFFFFFF:08X}"

    source_off_before = {
        "result": "PASS", "radio_off_verified": True,
        "firmware": {"radio": "off"},
    }
    after = {"result": "PASS", "radio_off_verified": True,
             "firmware": {"radio": "off"}}
    ready = {
        "result": "READY", "sequence": firmware_sequence, "nonce": nonce,
        "sample_count": 2048, "prefill": prefill,
        "prefill_crc32": prefill_crc,
        "prefill_crc32_host_expected": prefill_crc,
        "prefill_readback_words": 2048,
        "prefill_readback_mismatches": 0,
    }
    ready_wire = {
        "seq": str(firmware_sequence), "nonce": nonce, "count": "2048",
        "prefill": prefill, "crc32": prefill_crc, "lease_ms": "1500",
        "prefill_words": "2048", "prefill_mismatches": "0",
    }
    end_wire = {
        "seq": str(firmware_sequence), "nonce": nonce, "changed": "2048",
        "outside": "0", "guard": "0", "radio_off": "1",
        "prefill": prefill, "prefill_words": "2048",
        "prefill_mismatches": "0", "prefill_crc32": prefill_crc,
    }
    row = {
        "sequence": sequence,
        "block": (sequence - 1) // 3 + 1,
        "permutation": PERMUTATION,
        "position_in_block": (sequence - 1) % 3 + 1,
        "condition_position_in_receiver_block": (sequence - 1) % 3 + 1,
        "receiver_order_position": 1,
        "receiver_alias": "C",
        "receiver_identity_sha256": RECEIVER_ID,
        "source_identity_sha256": SOURCE_ID,
        "condition": condition,
        "prefill": prefill,
        "nonce": nonce,
        "payload": payload_relative,
        "channel": 1,
        "sample_count": 2048,
        "sample_rate_hz_user_supplied": 40_000_000,
        "source_alias": "B",
        "payload_path": payload_path,
        "expected_run_payload_path": run_payload,
        "expected_capture_sidecar_path": run_payload + ".capture.json",
        "expected_failure_path": run_payload + ".failure.json",
        "capture_sidecar_path": Path(f"{payload_path}.capture.json"),
        "failure_receipt_path": Path(f"{payload_path}.failure.json"),
        "preregistration_sha256": PLAN_SHA,
    }
    controls: dict = {}
    receipt: dict = {
        "result": "PASS",
        "overall_condition_result": "PASS" if source_state_ok else "FAIL",
        "tx021_condition": condition,
        "sample_count": 2048, "received_sample_count": 2048,
        "encoding": RAW32_ENCODING,
        "complex_convention": CAP20_CONVENTION,
        "normalization": RAW32_NORMALIZATION,
        "sample_rate_is_physical_measurement": False,
        "sample_rate_hz_user_supplied": 40_000_000,
        "radio_state_after_capture": "off",
        "device": {
            "firmware": "sdr8266-rawburst", "version": "0.1.9",
            "chip": "ESP8266EX", "cpu_mhz": 80, "flash_bytes": 4_194_304,
            "raw32_capable": True, "raw32_encoding": RAW32_ENCODING,
            "raw32_prepare_go": True, "raw32_ready_lease_ms": 1500,
        },
        "source_port_usb_identity_sha256": SOURCE_ID,
        "capture_port_usb_identity_sha256": RECEIVER_ID,
        "capture_end_checks": {"changed": 2048, "outside": 0, "guard": 0, "radio_off": 1},
        "capture_integrity_gates": {
            "firmware_success_path": True, "crc32_match": True,
            "exact_sample_count": True, "outside_buffer_zero": True,
            "guard_zero": True,
            "target_unwritten_and_overrun_error_gates_passed": True,
            "radio_off": True,
        },
        "capture_sequence": firmware_sequence,
        "raw32_prepare_go": {
            "nonce": nonce, "prefill": prefill,
            "ready": ready, "ready_wire_fields": ready_wire,
            "end_wire_fields": end_wire, "go_attempted": True,
            "go_write_complete": True, "trailer_sequence": firmware_sequence,
            "trailer_nonce": nonce,
        },
        "payload_bytes": len(blob),
        "payload_crc32_expected": payload_crc,
        "payload_crc32_actual": payload_crc,
        "payload_sha256": payload_sha,
        "source_post_capture_status": {"result": "PASS", "radio_off_verified": True},
        "tx021_stop_receipt": {"radio_off_verified": source_state_ok},
    }
    if condition == "source-off":
        receipt["source_off_control"] = True
        receipt["source_off_status"] = {
            "radio_off_verified": source_state_ok,
            "before_receiver_init": source_off_before,
            "after_receiver_prepare": {"result": "PASS", "radio_off_verified": True},
            "after_capture": after,
        }
        receipt["source_state_gate"] = {"result": "PASS" if source_state_ok else "FAIL"}
        receipt["tx021_commands"] = []
    elif condition == "arm-only":
        receipt.update({
            "source_arm_commanded_by_capture_host": True,
            "source_rf_stimulus_commanded_by_capture_host": False,
            "tx_start_command_sent": False,
            "tx021_commands": ["TX ARM LOW_POWER_ISM_2412", "TX GATE?", "TX ESTOP"],
            "tx021_arm_ack": "TX_ARMED channel=1",
            "tx021_arm_info_crosscheck": {
                "result": "PASS" if source_state_ok else "FAIL",
                "register_readback_matches_arm_ack": source_state_ok,
                "gate_off_readback": True,
            },
            "tx021_live_gate_readback": {"active": False, "gate": False},
        })
        controls["start"] = {
            "condition": "armed-but-never-started", "tx_start_command_sent": False,
        }
        controls["finish"] = {"radio_off_verified": source_state_ok}
    else:
        receipt.update({
            "source_rf_stimulus_commanded_by_capture_host": True,
            "tx_start_command_sent": True,
            "tx021_commands": ["TX ARM LOW_POWER_ISM_2412", "TX START RAWBURST_WINDOW",
                               "TX GATE?", "TX ESTOP"],
        })
        controls["start"] = {"bounded_pulse_ms": 30}
        controls["capture_gate_check"] = {
            "tx_active_readback": source_state_ok,
            "tone_gate_register_readback": source_state_ok,
        }
        controls["capture_gate_go_admission"] = {
            "result": "PASS" if source_state_ok else "FAIL",
            "estimated_remaining_after_go_line_us": 10_000,
        }
        controls["finish"] = {"radio_off_verified": source_state_ok}
    if condition != "source-off":
        receipt["source_control"] = controls

    schedule_sha = _schedule_row_sha(row)
    receipt["campaign_row_binding"] = {
        "schema": "sdr8266-tx021-capture-row-binding/1",
        "preregistration_sha256": PLAN_SHA,
        "global_sequence": sequence,
        "block": row["block"],
        "permutation": PERMUTATION,
        "position_in_block": row["position_in_block"],
        "receiver_order_position": 1,
        "receiver_alias": "C",
        "receiver_identity_sha256": RECEIVER_ID,
        "source_identity_sha256": SOURCE_ID,
        "condition": condition,
        "prefill": prefill,
        "planned_host_nonce": nonce,
        "payload_path": run_payload,
        "payload_sha256": payload_sha,
        "planned_schedule_row_sha256": schedule_sha,
        "firmware_capture_sequence": firmware_sequence,
        "firmware_sequence_is_separate_from_global_sequence": True,
    }
    sidecar = Path(f"{payload_path}.capture.json")
    sidecar.write_text(json.dumps(receipt), encoding="utf-8")
    run_record = {
        "result": "PASS", "sequence": sequence, "block": row["block"],
        "permutation": PERMUTATION,
        "position_in_block": row["position_in_block"],
        "condition": condition, "receiver_alias": "C",
        "receiver_identity_sha256": RECEIVER_ID, "source_identity_sha256": SOURCE_ID,
        "prefill": prefill, "nonce": nonce,
        "payload": run_payload,
        "capture_sidecar": run_payload + ".capture.json",
        "payload_sha256": payload_sha,
        "capture_sidecar_sha256": hashlib.sha256(sidecar.read_bytes()).hexdigest().upper(),
        "planned_schedule_row_sha256": schedule_sha,
    }
    row["run_record"] = run_record
    return row


class TX021AnalysisTests(unittest.TestCase):
    def _rows(self, directory: Path, *, source_state_ok: bool = True,
              off_code: int = 20, arm_code: int = 30, active_code: int = 200,
              active_alternating: bool = False) -> list[dict]:
        rows = []
        code_by_condition = {
            "source-off": off_code,
            "arm-only": arm_code,
            "bounded-active": active_code,
        }
        conditions = ("source-off", "arm-only", "bounded-active")
        for sequence in range(1, 19):
            condition = conditions[(sequence - 1) % 3]
            rows.append(_capture(
                directory, sequence, condition, code_by_condition[condition],
                source_state_ok=source_state_ok,
                alternating_sign=(condition == "bounded-active" and active_alternating)))
        return rows

    def _analyze(self, rows: list[dict]) -> dict:
        return analysis.analyze_rows(
            rows, expected_source_identity=SOURCE_ID,
            expected_receiver_identity=RECEIVER_ID)

    def test_independent_stdlib_q_matches_declared_expression(self) -> None:
        pairs = [(-512, 511), (-123, 234), (0, 0), (511, -512)]
        words = []
        values = []
        for index in range(2048):
            a, b = pairs[index % len(pairs)]
            words.append(((0x5AA << 20) | ((a & 0x3FF)) | ((b & 0x3FF) << 10)))
            values.append((a / 512.0) ** 2 + (b / 512.0) ** 2)
        blob = struct.pack("<2048I", *words)
        expected = math.sqrt(math.fsum(values) / len(values))
        result = analyze_raw32_bytes(blob)
        self.assertAlmostEqual(result["q_rms"], expected, places=15)
        self.assertEqual(result["payload_sha256"], hashlib.sha256(blob).hexdigest().upper())
        self.assertEqual(result["payload_crc32"], f"{zlib.crc32(blob) & 0xFFFFFFFF:08X}")

    def test_18_varied_integer_rows_match_stdlib_q_and_keep_fixed_classes(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            rows = []
            code_by_condition = {
                "source-off": 20,
                "arm-only": 30,
                "bounded-active": 200,
            }
            conditions = ("source-off", "arm-only", "bounded-active")
            for sequence in range(1, 19):
                condition = conditions[(sequence - 1) % 3]
                rows.append(_capture(
                    Path(temp), sequence, condition, code_by_condition[condition],
                    varying_ab_codes=True))
            report = self._analyze(rows)

        self.assertEqual(report["acquisition_integrity"], "PASS")
        self.assertEqual(report["integrity_valid_row_count"], 18)
        self.assertEqual(report["source_state_validation"], "PASS")
        self.assertEqual(report["analysis_eligible_row_count"], 18)
        self.assertEqual(report["complete_block_count"], 6)
        self.assertEqual(report["primary_detector"]["threshold"], 0.16)
        self.assertEqual(report["primary_detector"]["result"], "PASS")
        self.assertEqual(report["primary_detector"]["classification_counts"], {
            "source-off": 6, "arm-only": 6, "bounded-active": 6,
        })
        self.assertEqual(report["result"], "PASS")
        for metric in report["metrics"]:
            self.assertTrue(math.isclose(
                metric["q_rms"], metric["q_rms_stdlib_reference"],
                rel_tol=1e-12, abs_tol=1e-15),
                f"sequence {metric['sequence']} differs from independent q reference")
            self.assertEqual(metric["reference_threshold_classification"], "PASS")
            self.assertEqual(metric["threshold_classification"], "PASS")
        encoded_report = json.dumps(report, allow_nan=False)
        self.assertTrue(encoded_report)
        for metric_rows in (report["metrics"], report["analysis_eligible_metrics"]):
            for metric in metric_rows:
                self.assertTrue(metric["payload"].startswith("captures/"))
                self.assertNotIn("payload_path", metric)
                self.assertNotIn("capture_sidecar_path", metric)
                self.assertNotIn("failure_receipt_path", metric)

    def test_integrity_valid_payload_with_source_state_failure_keeps_gates_separate(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            rows = self._rows(Path(temp), source_state_ok=True)
            # One complete active receipt has contradictory gate/stop evidence,
            # while its 8,192 payload bytes, hashes and capture protocol remain valid.
            receipt_path = Path(f"{rows[2]['payload_path']}.capture.json")
            receipt = json.loads(receipt_path.read_text())
            receipt["tx021_stop_receipt"]["radio_off_verified"] = False
            receipt["source_control"]["finish"]["radio_off_verified"] = False
            receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
            rows[2]["run_record"]["capture_sidecar_sha256"] = hashlib.sha256(
                receipt_path.read_bytes()).hexdigest().upper()
            report = self._analyze(rows)
        self.assertEqual(report["acquisition_integrity"], "PASS")
        self.assertEqual(report["integrity_valid_row_count"], 18)
        self.assertEqual(report["source_state_validation"], "FAIL")
        self.assertEqual(len(report["source_state_failed_rows"]), 1)
        self.assertEqual(len(report["metrics"]), 18)
        self.assertEqual(report["analysis_eligible_row_count"], 17)
        self.assertEqual(report["primary_detector"]["result"], "INCONCLUSIVE")
        self.assertEqual(report["result"], "INCONCLUSIVE")
        self.assertEqual(report["calibrated_interpretation"], "NOT-CALIBRATED")

    def test_payload_hash_failure_does_not_fail_valid_source_state(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            rows = self._rows(Path(temp))
            payload = rows[0]["payload_path"]
            data = bytearray(payload.read_bytes())
            data[0] ^= 1
            payload.write_bytes(data)
            report = self._analyze(rows)
        self.assertEqual(report["acquisition_integrity"], "FAIL")
        self.assertEqual(report["source_state_validation"], "PASS")
        self.assertEqual(len(report["source_state_failed_rows"]), 0)
        self.assertEqual(len(report["source_state_not_run_rows"]), 0)
        self.assertEqual(len(report["metrics"]), 17)
        self.assertEqual(report["result"], "INCONCLUSIVE")

    def test_descriptive_mean_complex_delta_does_not_gate_primary_q(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            rows = self._rows(Path(temp), off_code=10, arm_code=80,
                              active_code=120, active_alternating=True)
            report = self._analyze(rows)
        self.assertEqual(report["primary_detector"]["result"], "PASS")
        self.assertEqual(report["result"], "PASS")
        self.assertTrue(all(
            block["mean_complex_magnitude"]["bounded_active"] <
            block["mean_complex_magnitude"]["arm_only"]
            for block in report["paired_blocks_descriptive"]))

    def test_same_condition_row_swap_fails_schedule_binding(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            rows = self._rows(Path(temp))
            # Swap complete payload/receipt/run provenance between two OFF rows;
            # condition labels agree, but global sequence bindings do not.
            a, b = rows[0], rows[3]
            a["payload_path"], b["payload_path"] = b["payload_path"], a["payload_path"]
            a["run_record"], b["run_record"] = b["run_record"], a["run_record"]
            a["run_record"]["sequence"], b["run_record"]["sequence"] = 1, 4
            report = self._analyze(rows)
        self.assertEqual(report["acquisition_integrity"], "FAIL")
        self.assertGreaterEqual(len(report["integrity_invalid_rows"]), 2)
        self.assertEqual(report["primary_detector"]["result"], "INCONCLUSIVE")

    def test_missing_run_record_is_not_run_not_integrity_failure(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            rows = self._rows(Path(temp))
            rows[0]["run_record"] = None
            report = self._analyze(rows)
        self.assertEqual(report["acquisition_integrity"], "NOT-RUN")
        self.assertEqual(len(report["integrity_not_run_rows"]), 1)
        self.assertEqual(report["result"], "INCONCLUSIVE")

    def test_readable_failure_receipt_can_pass_source_state_without_integrity(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            rows = self._rows(Path(temp))
            row = rows[0]
            capture_attempt = json.loads(row["capture_sidecar_path"].read_text())
            planned = {key: row[key] for key in analysis.SCHEDULE_FIELDS if key in row}
            failure_path = row["failure_receipt_path"]
            failure = {
                "schema": "sdr8266-tx021-row-failure/1",
                "result": "FAIL",
                "preregistration_sha256": PLAN_SHA,
                "global_sequence": row["sequence"],
                "planned_row": planned,
                "planned_schedule_row_sha256": _schedule_row_sha(row),
                "capture_attempt": capture_attempt,
                "capture_sidecar": row["expected_capture_sidecar_path"],
                "capture_sidecar_sha256": hashlib.sha256(
                    row["capture_sidecar_path"].read_bytes()).hexdigest().upper(),
            }
            failure_path.write_text(json.dumps(failure), encoding="utf-8")
            row["run_record"].update({
                "result": "FAIL",
                "failure_sidecar": row["expected_failure_path"],
                "failure_sidecar_sha256": hashlib.sha256(
                    failure_path.read_bytes()).hexdigest().upper(),
                "capture_sidecar": row["expected_capture_sidecar_path"],
                "capture_sidecar_sha256": failure["capture_sidecar_sha256"],
            })
            report = self._analyze(rows)
        self.assertEqual(report["source_state_validation"], "PASS")
        self.assertEqual(report["acquisition_integrity"], "NOT-RUN")
        self.assertEqual(report["integrity_valid_row_count"], 17)
        self.assertEqual(report["result"], "INCONCLUSIVE")

    def test_failure_attempt_with_wrong_ready_nonce_fails_source_binding(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            rows = self._rows(Path(temp))
            row = rows[0]
            sidecar_path = row["capture_sidecar_path"]
            attempt = json.loads(sidecar_path.read_text())
            attempt["raw32_prepare_go"]["ready_wire_fields"]["nonce"] = "FFFFFFFF"
            sidecar_path.write_text(json.dumps(attempt), encoding="utf-8")
            planned = {key: row[key] for key in analysis.SCHEDULE_FIELDS if key in row}
            failure_path = row["failure_receipt_path"]
            sidecar_hash = hashlib.sha256(sidecar_path.read_bytes()).hexdigest().upper()
            failure = {
                "schema": "sdr8266-tx021-row-failure/1", "result": "FAIL",
                "preregistration_sha256": PLAN_SHA,
                "global_sequence": row["sequence"], "planned_row": planned,
                "planned_schedule_row_sha256": _schedule_row_sha(row),
                "capture_attempt": attempt,
                "capture_sidecar": row["expected_capture_sidecar_path"],
                "capture_sidecar_sha256": sidecar_hash,
            }
            failure_path.write_text(json.dumps(failure), encoding="utf-8")
            row["run_record"].update({
                "result": "FAIL", "failure_sidecar": row["expected_failure_path"],
                "failure_sidecar_sha256": hashlib.sha256(
                    failure_path.read_bytes()).hexdigest().upper(),
                "capture_sidecar": row["expected_capture_sidecar_path"],
                "capture_sidecar_sha256": sidecar_hash,
            })
            report = self._analyze(rows)
        self.assertEqual(report["source_state_validation"], "FAIL")
        self.assertEqual(report["acquisition_integrity"], "NOT-RUN")
        self.assertEqual(report["result"], "INCONCLUSIVE")

    def test_analyzer_accepts_changed_com_locators_but_requires_fingerprint_mapping(self) -> None:
        expected_ids = {"A": "A" * 64, "B": "B" * 64, "C": "C" * 64}
        plan = {"device_scope": {"usb_identity_sha256_by_alias": expected_ids}}
        run = {
            "preregistration_sha256": PLAN_SHA,
            "usb_identity_sha256_by_alias": expected_ids,
            "ports": {"A": "COM31", "B": "COM34", "C": "COM32"},
            "fresh_enumeration": {
                "result": "PASS",
                "matched_ports_by_alias": {"A": "COM31", "B": "COM34", "C": "COM32"},
                "matched_identity_sha256_by_alias": expected_ids,
                "candidates": [
                    {"port": "COM31", "matched_alias": "A", "identity_sha256": "A" * 64},
                    {"port": "COM34", "matched_alias": "B", "identity_sha256": "B" * 64},
                    {"port": "COM32", "matched_alias": "C", "identity_sha256": "C" * 64},
                    {"port": "COM99", "matched_alias": None, "opened": False},
                ],
                "unopened_unmatched_candidates": [{
                    "port": "COM99", "opened": False,
                    "status": "unmatched; left unopened"}],
            },
        }
        _validate_current_identity_mapping(run, plan, PLAN_SHA)
        run["fresh_enumeration"]["candidates"][1]["identity_sha256"] = "D" * 64
        with self.assertRaisesRegex(ValueError, "archived fingerprint"):
            _validate_current_identity_mapping(run, plan, PLAN_SHA)

    def test_restoration_failure_forces_campaign_failure_without_rewriting_detector_result(self) -> None:
        self.assertEqual(_aggregate_campaign_result("INCONCLUSIVE", "PASS", "FAIL"), "FAIL")
        self.assertEqual(_aggregate_campaign_result("PASS", "PASS", "NOT-RUN"), "INCONCLUSIVE")
        self.assertEqual(_aggregate_campaign_result("FAIL", "PASS", "PASS"), "FAIL")


if __name__ == "__main__":
    unittest.main()
