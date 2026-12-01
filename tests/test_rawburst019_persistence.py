from __future__ import annotations

import hashlib
import json
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst019_persistence import (  # noqa: E402
    analyze, segment_persistence, write_report,
)
from sdr8266.rawburst_replay import _raw32_prefill_crc32  # noqa: E402


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")


def _signed10(value: int) -> int:
    return value & 0x3FF


def _payload(*, constant: bool = False) -> bytes:
    words = []
    for index in range(2048):
        if constant:
            a, b = 7, -9
        else:
            a = 12 if index % 2 else -12
            b = 20 if index % 4 < 2 else -20
        words.append(0xABC00000 | (_signed10(b) << 10) | _signed10(a))
    return b"".join(struct.pack("<I", word) for word in words)


def _schedule() -> list[dict[str, Any]]:
    rows = []
    for sequence, pair_id, pair_order, alias, mode, replicate in (
            (1, "A-P1", "active-first", "A", "bounded-active", 1),
            (2, "A-P1", "active-first", "A", "source-off", 1),
            (3, "C-P1", "off-first", "C", "source-off", 1),
            (4, "C-P1", "off-first", "C", "bounded-active", 1),
            (5, "C-P2", "active-first", "C", "bounded-active", 2),
            (6, "C-P2", "active-first", "C", "source-off", 2),
            (7, "A-P2", "off-first", "A", "source-off", 2),
            (8, "A-P2", "off-first", "A", "bounded-active", 2)):
        rows.append({
            "sequence": sequence,
            "pair_id": pair_id,
            "pair_order": pair_order,
            "receiver_alias": alias,
            "source_mode": mode,
            "replicate": replicate,
            "channel": 1,
            "sample_count": 2048,
            "prefill": "0x5AA",
            "receiver_pll_offset_units": 0,
            "source_pll_offset_units": 0,
        })
    return rows


class PersistenceFixture:
    def __init__(self, base: Path) -> None:
        self.base = base
        self.run_dir = base / "run"
        self.run_dir.mkdir(parents=True)
        self.plan_path = base / "preregistration.json"
        self.run_path = self.run_dir / "run-order.json"
        self.analysis_path = self.run_dir / "analysis.json"
        self.schedule = _schedule()
        self.plan = {
            "schema": "sdr8266-rawburst019-acqdiag-v2-preregistration/1",
            "result": "NOT-RUN",
            "outputs": {
                "preregistration": self.plan_path.relative_to(ROOT).as_posix(),
                "run_order": self.run_path.relative_to(ROOT).as_posix(),
                "analysis": self.analysis_path.relative_to(ROOT).as_posix(),
            },
            "schedule": self.schedule,
        }
        _write_json(self.plan_path, self.plan)
        self.plan_hash = _sha(self.plan_path)
        captures = []
        for scheduled in self.schedule:
            sequence = scheduled["sequence"]
            payload_name = f"capture-{sequence:02d}.raw32"
            sidecar_name = payload_name + ".capture.json"
            payload_path = self.run_dir / payload_name
            sidecar_path = self.run_dir / sidecar_name
            payload = _payload(constant=(sequence == 5))
            payload_path.write_bytes(payload)
            source_off = scheduled["source_mode"] == "source-off"
            crc = f"{zlib.crc32(payload) & 0xFFFFFFFF:08X}"
            prefill_crc = f"{_raw32_prefill_crc32('5AA', 1):08X}"
            nonce = f"{sequence:08X}"
            ready = {
                "result": "READY", "sequence": 1, "nonce": nonce,
                "sample_count": 2048, "prefill": "5AA",
                "prefill_crc32": prefill_crc,
                "prefill_crc32_host_expected": prefill_crc,
                "prefill_readback_words": 2048,
                "prefill_readback_mismatches": 0, "lease_ms": 1500,
            }
            sidecar = {
                "result": "PASS",
                "claim_class": "PHYSICAL-FINITE-RAWBURST",
                "encoding": "raw32-le-u32",
                "complex_convention": "I=A/512, Q=-B/512",
                "normalization": (
                    "dimensionless signed 10-bit A/B codes from low 20 word bits; "
                    "upper 12 bits are opaque"),
                "sample_count": 2048, "received_sample_count": 2048,
                "sample_rate_hz_user_supplied": 40_000_000.0,
                "sample_rate_is_physical_measurement": False,
                "payload_bytes": len(payload),
                "payload_file": payload_name, "receipt_file": sidecar_name,
                "payload_sha256": hashlib.sha256(payload).hexdigest().upper(),
                "payload_crc32_expected": crc, "payload_crc32_actual": crc,
                "payload_crc32_algorithm": (
                    "CRC-32/ISO-HDLC over all four little-endian bytes per sample word"),
                "continuity_status": "finite snapshot; inter-capture gaps unmeasured",
                "radio_state_after_capture": "off",
                "capture_sequence": 1,
                "capture_end_checks": {
                    "changed": 2048, "outside": 0, "guard": 0, "radio_off": 1,
                },
                "device": {
                    "firmware": "sdr8266-rawburst", "version": "0.1.9",
                    "chip": "ESP8266EX", "cpu_mhz": 80,
                    "flash_bytes": 4_194_304, "capture_map_safe": True,
                    "raw32_capable": True, "raw32_encoding": "raw32-le-u32",
                    "raw32_prepare_go": True, "raw32_ready_lease_ms": 1500,
                },
                "source_off_control": source_off,
                "source_rf_stimulus_commanded_by_capture_host": not source_off,
                "raw32_prepare_go": {
                    "go_attempted": True, "go_write_complete": True,
                    "ready": ready,
                    "ready_wire_fields": {
                        "seq": "1", "nonce": nonce, "count": "2048",
                        "prefill": "5AA", "crc32": prefill_crc,
                        "lease_ms": "1500", "prefill_words": "2048",
                        "prefill_mismatches": "0",
                    },
                    "end_wire_fields": {
                        "seq": "1", "nonce": nonce, "changed": "2048",
                        "outside": "0", "guard": "0", "radio_off": "1",
                        "prefill": "5AA", "prefill_words": "2048",
                        "prefill_mismatches": "0", "prefill_crc32": prefill_crc,
                    },
                    "trailer_sequence": 1, "trailer_nonce": nonce,
                    "source_association_scope": "bounded protocol receipt only",
                },
            }
            if source_off:
                off = {"radio": "off"}
                sidecar["source_state_gate"] = {"result": "PASS"}
                sidecar["source_off_status"] = {
                    "radio_off_verified": True,
                    "before_receiver_init": off,
                    "after_receiver_prepare": off,
                    "after_capture": {
                        "result": "PASS", "radio_off_verified": True,
                        "firmware": off,
                    },
                }
            else:
                sidecar["source_control"] = {
                    "start": {"start_ack": "bounded"},
                    "capture_gate_check": {
                        "tx_active_readback": True,
                        "tone_gate_register_readback": True,
                    },
                    "capture_gate_go_admission": {
                        "result": "PASS",
                        "estimated_remaining_after_go_line_us": 20_000,
                    },
                    "finish": {"shutdown_checks_passed": True},
                }
            _write_json(sidecar_path, sidecar)
            captures.append({
                **scheduled,
                "result": "PASS",
                "payload_file": payload_name,
                "payload_sha256": _sha(payload_path),
                "capture_receipt_file": sidecar_name,
                "capture_receipt_sha256": _sha(sidecar_path),
                "capture_result": sidecar,
            })
        self.run = {
            "schema": "sdr8266-rawburst019-acqdiag-v2-run-order/1",
            "result": "PASS", "failure": None,
            "preregistration_sha256": self.plan_hash,
            "expected_schedule": self.schedule,
            "captures": captures,
            "completed_sequence_count": 8,
            "all_devices_radio_off_verified": True,
        }
        _write_json(self.run_path, self.run)
        self.run_hash = _sha(self.run_path)
        self.analysis = {
            "schema": "sdr8266-rawburst019-acqdiag-v2-analysis/1",
            "analysis_result": "PASS", "scientific_disposition": "FAIL",
            "preregistration_sha256": self.plan_hash,
            "run_order_sha256": self.run_hash,
        }
        _write_json(self.analysis_path, self.analysis)

    def refresh_chain(self) -> None:
        _write_json(self.run_path, self.run)
        self.run_hash = _sha(self.run_path)
        self.analysis["run_order_sha256"] = self.run_hash
        _write_json(self.analysis_path, self.analysis)


class Rawburst019PersistenceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="raw32-persistence-", dir=ROOT)
        self.fixture = PersistenceFixture(Path(self.temp.name))

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_four_fixed_segments_report_component_code_persistence(self) -> None:
        summary = segment_persistence(_payload(constant=True))
        self.assertEqual(summary["segment_count"], 4)
        self.assertEqual(summary["samples_per_segment"], 512)
        self.assertEqual(summary["constant_segment_count"], 4)
        self.assertTrue(summary["full_capture_lower20_constant"])
        for segment in summary["segments"]:
            self.assertEqual(segment["mean_removed_complex_rms_normalized_code_units"], 0.0)
            self.assertEqual(segment["component_codes"]["A"]["distinct_signed_code_count"], 1)
            self.assertEqual(segment["component_codes"]["B"]["distinct_signed_code_count"], 1)
            self.assertEqual(segment["component_codes"]["A"]["transition_count"], 0)
            self.assertEqual(segment["component_codes"]["B"]["transition_count"], 0)

    def test_bound_report_keeps_pair_source_state_and_scientific_fail_separate(self) -> None:
        report = analyze(self.fixture.plan_path, self.fixture.run_path)
        self.assertEqual(report["result"], "PASS")
        self.assertEqual(report["analysis_completion_result"], "PASS")
        self.assertEqual(report["scientific_disposition"], "FAIL")
        self.assertEqual(report["experiment_scientific_disposition"], "FAIL")
        self.assertFalse(report["segment_policy"]["thresholds_applied"])
        self.assertFalse(report["segment_policy"]["pooled_across_receivers_or_pairs"])
        c_p2 = report["captures"][4]
        self.assertEqual(c_p2["sequence"], 5)
        self.assertEqual(c_p2["pair_id"], "C-P2")
        self.assertEqual(c_p2["receiver_alias"], "C")
        self.assertEqual(c_p2["source_mode"], "bounded-active")
        self.assertEqual(
            c_p2["segment_summary"]["lower20_persistence_description"],
            "constant-lower20-across-all-segments")
        self.assertEqual(report["pair_groups"][2]["captures_by_source_mode"], {
            "bounded-active": 5, "source-off": 6,
        })

    def test_replay_rejects_capture_sidecar_count_tampering_even_when_rebound(self) -> None:
        row = self.fixture.run["captures"][4]
        sidecar_path = self.fixture.run_dir / row["capture_receipt_file"]
        sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
        sidecar["sample_count"] = 2047
        sidecar["received_sample_count"] = 2047
        sidecar["payload_bytes"] = 2047 * 4
        _write_json(sidecar_path, sidecar)
        row["capture_receipt_sha256"] = _sha(sidecar_path)
        row["capture_result"] = sidecar
        self.fixture.refresh_chain()
        with self.assertRaisesRegex(ValueError, "one-shot READY/GO token"):
            analyze(self.fixture.plan_path, self.fixture.run_path)

    def test_rejects_run_order_sidecar_hash_tampering(self) -> None:
        row = self.fixture.run["captures"][0]
        row["capture_receipt_sha256"] = "0" * 64
        self.fixture.refresh_chain()
        with self.assertRaisesRegex(ValueError, "sidecar SHA-256"):
            analyze(self.fixture.plan_path, self.fixture.run_path)

    def test_frozen_physical_c_p2_active_is_constant_across_all_four_windows(self) -> None:
        base = ROOT / "evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201"
        run_dir = base / "run-20261201T061813Z-A0F0EC92CB/run"
        report = analyze(
            base / "run-20261201T061813Z-A0F0EC92CB/preregistration.json",
            run_dir / "run-order.json")
        active = report["captures"][4]["segment_summary"]
        off = report["captures"][5]["segment_summary"]
        self.assertEqual(report["scientific_disposition"], "FAIL")
        self.assertEqual(active["lower20_persistence_description"],
                         "constant-lower20-across-all-segments")
        self.assertEqual(active["constant_segment_count"], 4)
        self.assertEqual(off["constant_segment_count"], 0)
        for segment in active["segments"]:
            self.assertEqual(segment["mean_removed_complex_rms_normalized_code_units"], 0.0)
            for component in ("A", "B"):
                self.assertEqual(
                    segment["component_codes"][component]["distinct_signed_code_count"], 1)
                self.assertEqual(segment["component_codes"][component]["transition_count"], 0)
        self.assertTrue(all(
            segment["mean_removed_complex_rms_normalized_code_units"] > 0.0
            for segment in off["segments"]))

    def test_requires_exact_raw32_payload_size(self) -> None:
        with self.assertRaisesRegex(ValueError, "exactly 8192 RAW32 bytes"):
            segment_persistence(bytes(8191))

    def test_writes_only_the_new_persistence_artifact_once(self) -> None:
        report = analyze(self.fixture.plan_path, self.fixture.run_path)
        output = self.fixture.run_dir / "persistence-analysis.json"
        self.assertEqual(write_report(report, output), output.resolve())
        self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["result"], "PASS")
        with self.assertRaisesRegex(FileExistsError, "refusing to overwrite"):
            write_report(report, output)


if __name__ == "__main__":
    unittest.main()
