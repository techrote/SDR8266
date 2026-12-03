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

from sdr8266.rawburst018_low20 import _ratio, analyze, sample_metrics


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _write_json(path: Path, value: object) -> bytes:
    data = (json.dumps(value, sort_keys=True) + "\n").encode("utf-8")
    path.write_bytes(data)
    return data


def _word(a: int, b: int, upper: int = 3) -> int:
    return ((upper & 0xFFF) << 20) | ((b & 0x3FF) << 10) | (a & 0x3FF)


class Rawburst018Low20PosthocTests(unittest.TestCase):
    def test_signed_lanes_and_upper_histogram(self) -> None:
        payload = struct.pack("<4I", _word(-512, 511), _word(-1, 1),
                              _word(0, 0), _word(512, -512, upper=0xA55))
        metrics = sample_metrics(payload)
        self.assertEqual(metrics["sample_count"], 4)
        self.assertEqual(metrics["component_a_mean_code"], -256.25)
        self.assertEqual(metrics["component_b_mean_code"], 0.0)
        self.assertEqual(metrics["upper12_histogram"], {"0x003": 3, "0xA55": 1})
        self.assertGreater(metrics["lower20_code_norm_rms_normalized"], 0.9)

    def test_rejects_partial_or_empty_word_payload(self) -> None:
        for payload in (b"", b"\0\0\0"):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                sample_metrics(payload)

    def test_validates_hashes_and_reports_posthoc_pairs(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT, prefix=".rawburst018-low20-test-") as temp:
            base = Path(temp)
            run_dir = base / "run"
            run_dir.mkdir()
            plan_path = base / "preregistration.json"
            plan = {
                "schema": "sdr8266-rawburst018-prefill-preregistration/1",
                "result": "NOT-RUN",
                "receivers": {alias: {"usb_identity_sha256": alias * 64}
                              for alias in ("A", "C")},
                "source_profile": {"usb_identity_sha256": "B" * 64},
                "target_image_sha256": "D" * 64,
                "receiver_profile_during_run": {
                    "channel": 1, "cpu_mhz": 80, "firmware": "sdr8266-rawburst",
                    "serial_baud": 115200, "version": "0.1.8",
                },
            }
            captures = []
            sequence = 0
            for block in range(1, 5):
                for alias in ("A", "C"):
                    for prefill in ("0x5AA", "0xA55"):
                        pair_id = f"B{block}-{alias}-{prefill}"
                        for mode in ("bounded-active", "source-off"):
                            sequence += 1
                            # A deterministic code-domain contrast, with no RF interpretation.
                            amplitude = 120 if mode == "bounded-active" else 6
                            payload = b"".join(
                                struct.pack("<I", _word(amplitude if n % 2 else -amplitude, 0))
                                for n in range(2048)
                            )
                            payload_name = f"capture-{sequence:02d}.raw32"
                            side_name = payload_name + ".capture.json"
                            (run_dir / payload_name).write_bytes(payload)
                            source_control = None
                            source_off = mode == "source-off"
                            source_identity = None if source_off else "B" * 64
                            if not source_off:
                                source_control = {
                                    "capture_gate_check": {
                                        "tx_active_readback": True,
                                        "tone_gate_register_readback": True,
                                        "remaining_us_at_firmware_readback": 28000,
                                        "remaining_us_lower_bound_at_host_reply": 24000,
                                    },
                                    "capture_timing": {
                                        "gate_readback_reply_to_capture_command_write_ms": 0.02,
                                    },
                                    "finish": {"shutdown_checks_passed": True},
                                }
                            side = {
                                "result": "PASS", "encoding": "raw32-le-u32",
                                "capture_sequence": sequence, "channel": 1,
                                "serial_baud": 115200,
                                "device": {"firmware": "sdr8266-rawburst",
                                           "version": "0.1.8", "cpu_mhz": 80},
                                "raw32_prefill_requested": prefill,
                                "raw32_prefill_echoed": prefill,
                                "sample_count": 2048, "payload_sha256": _sha(payload),
                                "payload_crc32_expected": f"{zlib.crc32(payload)&0xffffffff:08X}",
                                "payload_crc32_actual": f"{zlib.crc32(payload)&0xffffffff:08X}",
                                "capture_port_usb_identity_sha256": alias * 64,
                                "source_port_usb_identity_sha256": source_identity,
                                "source_off_control": source_off,
                                "prefill_readback": {
                                    "result": "PASS", "firmware_capture_sequence": sequence,
                                },
                                "source_control": source_control,
                                "command_recognition_to_capture_counter_start_cpu_cycles": 1000,
                                "command_recognition_to_capture_counter_start_cpu_mhz_reported": 80,
                            }
                            side_bytes = _write_json(run_dir / side_name, side)
                            captures.append({
                                "sequence": sequence,
                                "capture_sequence": sequence,
                                "result": "PASS", "receiver_alias": alias,
                                "receiver_usb_identity_sha256": alias * 64,
                                "source_alias": "B", "source_usb_identity_sha256": "B" * 64,
                                "capture_encoding": "raw32", "sample_count": 2048,
                                "prefill": prefill, "source_mode": mode,
                                "pair_order": "on-first",
                                "block": block, "pair_id": pair_id,
                                "payload_file": payload_name,
                                "payload_sha256": _sha(payload),
                                "capture_receipt_file": side_name,
                                "capture_receipt_sha256": _sha(side_bytes),
                            })
            plan["schedule"] = [
                {key: row[key] for key in (
                    "sequence", "block", "pair_id", "pair_order", "prefill",
                    "receiver_alias", "source_mode")}
                for row in captures
            ]
            plan_bytes = _write_json(plan_path, plan)
            order = {
                "schema": "sdr8266-rawburst018-prefill-run-order/1",
                "result": "PASS", "completed_sequence_count": 32,
                "all_devices_radio_off_verified": True,
                "preregistration_sha256": _sha(plan_bytes),
                "target_image_sha256": "D" * 64,
                "usb_identity_sha256_by_alias": {"A": "A" * 64, "B": "B" * 64, "C": "C" * 64},
                "expected_schedule": plan["schedule"],
                "captures": captures,
            }
            order_path = run_dir / "run-order.json"
            order_bytes = _write_json(order_path, order)
            registered = {
                "schema": "sdr8266-rawburst018-prefill-analysis/1",
                "result": "PASS", "scientific_disposition": "FAIL",
                "preregistration_sha256": _sha(plan_bytes),
                "run_order_sha256": _sha(order_bytes),
            }
            registered_path = run_dir / "registered-analysis.json"
            _write_json(registered_path, registered)

            report = analyze(plan_path, order_path, registered_path)
            self.assertEqual(report["result"], "PASS")
            self.assertEqual(report["scientific_disposition"], "EXPLORATORY_NOT_CONFIRMATORY")
            self.assertEqual(report["registered_screen_scientific_disposition"], "FAIL")
            self.assertEqual(report["pair_count"], 16)
            self.assertEqual(set(report["analysis_implementation_sha256"]), {"module", "cli"})
            self.assertTrue(all(len(value) == 64 for value in
                                report["analysis_implementation_sha256"].values()))
            self.assertTrue(all(
                row["lower20_code_norm_rms_ratio"] == 20.0 for row in report["pairs"]
            ))
            original_order = json.loads(order_path.read_text(encoding="utf-8"))
            original_registered = json.loads(registered_path.read_text(encoding="utf-8"))
            relabeled_order = json.loads(json.dumps(original_order))
            relabeled_order["captures"][0]["prefill"] = "0xA55"
            order_bytes = _write_json(order_path, relabeled_order)
            relabeled_registered = dict(original_registered, run_order_sha256=_sha(order_bytes))
            _write_json(registered_path, relabeled_registered)
            with self.assertRaisesRegex(ValueError, "differs from frozen schedule"):
                analyze(plan_path, order_path, registered_path)

            sidecar_path = run_dir / original_order["captures"][0]["capture_receipt_file"]
            original_sidecar = sidecar_path.read_bytes()
            bad_sidecar = json.loads(original_sidecar.decode("utf-8"))
            bad_sidecar["raw32_prefill_echoed"] = "0xA55"
            sidecar_bytes = _write_json(sidecar_path, bad_sidecar)
            sidecar_tampered_order = json.loads(json.dumps(original_order))
            sidecar_tampered_order["captures"][0]["capture_receipt_sha256"] = _sha(sidecar_bytes)
            order_bytes = _write_json(order_path, sidecar_tampered_order)
            _write_json(registered_path, dict(original_registered,
                                             run_order_sha256=_sha(order_bytes)))
            with self.assertRaisesRegex(ValueError, "sidecar condition/profile"):
                analyze(plan_path, order_path, registered_path)

            sidecar_path.write_bytes(original_sidecar)
            order_bytes = _write_json(order_path, original_order)
            _write_json(registered_path, dict(original_registered,
                                             run_order_sha256=_sha(order_bytes)))
            payload_path = run_dir / "capture-01.raw32"
            original_payload = payload_path.read_bytes()
            payload_path.write_bytes(bytes([original_payload[0] ^ 1]) + original_payload[1:])
            with self.assertRaisesRegex(ValueError, "payload, sidecar, CRC"):
                analyze(plan_path, order_path, registered_path)

    def test_metrics_accept_one_complete_sample_word(self) -> None:
        metrics = sample_metrics(struct.pack("<I", _word(2, -3)))
        self.assertEqual(metrics["sample_count"], 1)

    def test_rejects_rehashed_condition_relabeling(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT, prefix=".rawburst018-low20-tamper-") as temp:
            base = Path(temp)
            run_dir = base / "run"
            run_dir.mkdir()
            plan_path = base / "preregistration.json"
            order_path = run_dir / "run-order.json"
            registered_path = run_dir / "registered-analysis.json"
            schedule = [
                {"sequence": seq, "block": 1, "pair_id": f"p{seq}",
                 "pair_order": "on-first", "prefill": "0x5AA",
                 "receiver_alias": "A", "source_mode": "bounded-active"}
                for seq in range(1, 33)
            ]
            plan = {
                "schema": "sdr8266-rawburst018-prefill-preregistration/1",
                "result": "NOT-RUN", "schedule": schedule,
                "target_image_sha256": "D" * 64,
            }
            plan_bytes = _write_json(plan_path, plan)
            order = {
                "schema": "sdr8266-rawburst018-prefill-run-order/1",
                "result": "PASS", "completed_sequence_count": 32,
                "all_devices_radio_off_verified": True,
                "preregistration_sha256": _sha(plan_bytes),
                "expected_schedule": [dict(row) for row in schedule],
                "target_image_sha256": "D" * 64,
                "captures": [{} for _ in range(32)],
            }
            order["expected_schedule"][0]["prefill"] = "0xA55"
            order_bytes = _write_json(order_path, order)
            _write_json(registered_path, {
                "schema": "sdr8266-rawburst018-prefill-analysis/1",
                "result": "PASS", "scientific_disposition": "FAIL",
                "preregistration_sha256": _sha(plan_bytes),
                "run_order_sha256": _sha(order_bytes),
            })
            with self.assertRaisesRegex(ValueError, "schedule differs"):
                analyze(plan_path, order_path, registered_path)

    def test_rejects_zero_control_metric_instead_of_clamping(self) -> None:
        with self.assertRaisesRegex(ValueError, "numerical floor"):
            _ratio(0.5, 0.0, "pair-1", "uncentered")


if __name__ == "__main__":
    unittest.main()
