from __future__ import annotations

import ast
import contextlib
import hashlib
import io
import json
import math
import random
import statistics
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "python"))

import analyze_raw32_longcode_pilot_campaign as campaign  # noqa: E402
import verify_raw32_longcode_pilot_reference as reference  # noqa: E402

KNOWN_CODE = "1000110111010100001001011001111"


def _json_bytes(value: object) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _test_schedule(seed: int) -> list[dict[str, object]]:
    rng = random.Random(seed)
    schedule: list[dict[str, object]] = []
    sequence = 0
    for block in range(1, 5):
        conditions = ["source-off", "arm-only", "bounded-active"]
        rng.shuffle(conditions)
        for condition in conditions:
            receivers = ["A", "C"]
            rng.shuffle(receivers)
            for receiver in receivers:
                sequence += 1
                schedule.append({
                    "sequence": sequence, "block": block,
                    "receiver_alias": receiver, "condition": condition,
                    "capture_id": f"LC{sequence:02d}",
                    "row_mapping": "row 0..30 to code chip 0..30; row 31 guard",
                })
    return schedule


def _test_row_q(payload: bytes) -> list[float]:
    values = []
    for row in range(32):
        sum_squares = 0
        for sample in range(64):
            offset = (row * 64 + sample) * 4
            word = int.from_bytes(payload[offset:offset + 4], "little")
            i_value = word & 0x3FF
            q_value = (word >> 10) & 0x3FF
            if i_value >= 0x200:
                i_value -= 0x400
            if q_value >= 0x200:
                q_value -= 0x400
            sum_squares += i_value * i_value + q_value * q_value
        values.append(math.sqrt(sum_squares / 64) / 512)
    return values


def _test_correlation(values: list[float]) -> tuple[float, float]:
    signed = statistics.correlation(values[:31], [int(bit) for bit in KNOWN_CODE])
    return signed, abs(signed)


def _prefill_crc(first_sequence: int) -> int:
    marker = (0x5AA << 20) | (0x00050000 ^ ((first_sequence & 0xFFF) << 4))
    crc = 0
    for index in range(2048):
        crc = zlib.crc32(struct.pack("<I", marker ^ index), crc)
    return crc & 0xFFFFFFFF


def _payload(bits: str, guard_lane: int = -512) -> bytes:
    result = bytearray()
    for row in range(32):
        lane = 256 if row < 31 and bits[row] == "1" else 0
        if row == 31:
            lane = guard_lane
        for sample in range(64):
            opaque = 0xABC
            word = ((opaque & 0xFFF) << 20) | ((0 & 0x3FF) << 10) | (lane & 0x3FF)
            result.extend(word.to_bytes(4, "little"))
    return bytes(result)


def _metadata() -> tuple[bytes, list[dict[str, int]]]:
    binary = bytearray()
    rows: list[dict[str, int]] = []
    for row in range(32):
        expected = 1_000 + row * 100_000
        start = expected + 10
        end = start + 60
        elapsed = 1_400 + row
        status = (65 << 16) | 64
        changed = 64
        binary.extend(struct.pack("<IIIII", start, end, elapsed, status, changed))
        rows.append({
            "row": row,
            "start_us": start,
            "expected_start_us": expected,
            "lateness_us": 10,
            "elapsed_cycles": elapsed,
            "status_word": status,
            "changed": changed,
            "capture_end_us": end,
        })
    return bytes(binary), rows


def _receiver_info() -> dict[str, object]:
    return {
        "firmware": "sdr8266-rawburst",
        "version": "BANK32-0.1.2",
        "chip": "ESP8266EX",
        "cpu_mhz": 80,
        "radio": "off",
        "raw32_bank_capable": True,
        "raw32_bank_rows": 32,
        "raw32_bank_samples_per_row": 64,
        "raw32_bank_first_us": 1_000,
        "raw32_bank_period_us": 100_000,
        "raw32_bank_metadata_bytes": 640,
        "raw32_bank_time_sync": True,
        "raw32_bank_longcode_profile": True,
        "serial_baud": 115200,
        "serial_format": "8N1",
        "rx_pll_offset_units": 0,
    }


def _campaign(directory: Path, *, guard_lane: int = -512
              ) -> tuple[Path, Path, Path, list[dict[str, object]]]:
    schedule = _test_schedule(0x8266)
    receiver_profile = {
        "firmware": "sdr8266-rawburst", "version": "BANK32-0.1.2",
        "cpu_mhz": 80, "baud": 115200, "channel": 1, "center_mhz": 2412,
        "rx_pll_offset_units": 0, "rows": 32, "samples_per_row": 64,
        "rows_0_30_role": "fixed chips 0..30",
        "row_31_role": "guard only; excluded from score",
        "first_row_us": 1_000, "row_period_us": 100_000,
        "maximum_row_lateness_us": 1_000,
    }
    source_profile = {
        "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.21",
        "protocol": 1, "chip": "ESP8266EX",
        "image_sha256": "21C74452627063A7196C37582053A726B266EC0D7051A0D337C2CAAFC0302E6B",
        "channel": 1, "center_mhz": 2412, "tone_k": 0, "apwr_code": 32,
        "profile": "fixed-long-code-pilot", "code_bits": KNOWN_CODE,
        "symbols": 31, "symbol_ms": 100, "total_ms": 3_100,
        "ask_mark": 32, "ask_space": 63, "space_gate": "on", "gate": "ASK",
        "max_symbol_lateness_us": 5_000, "sdk_timer_gate_deadline_ms": 3_300,
        "measured_rf_power": False,
    }
    plan = {
        "schema": reference.PLAN_SCHEMA,
        "result": "NOT-RUN",
        "schedule_seed": "0000000000008266",
        "schedule": schedule,
        "receiver_profile": receiver_profile,
        "source_profile": source_profile,
        "analysis": {
            "threshold": 0.80,
            "alignment_search": False,
            "polarity_search": "absolute value only",
            "guard_row_31_included": False,
            "same_detector_applied_to": list(reference.CONDITIONS),
            "receiver_outcomes": "separate; no pooling",
            "receiver_pass_rule": (
                "all 4 bounded-active scores >=0.80 and all 8 source-off/ARM-only "
                "scores <0.80 for that receiver"),
        },
        "artifacts": {"receiver_target": {"image_sha256":
            "7623135E21CBCD16953AA87D526FA856AE25F3325A30F5F9BA324C334282FB00"}},
    }
    plan_path = directory / "preregistration.json"
    plan_path.write_bytes(_json_bytes(plan))
    plan_hash = _sha(plan_path.read_bytes())
    run_path = directory / "run.json"
    records: list[dict[str, object]] = []
    analysis_rows: list[dict[str, object]] = []
    for expected in schedule:
        sequence = int(expected["sequence"])
        capture_id = str(expected["capture_id"])
        condition = str(expected["condition"])
        code = KNOWN_CODE if condition == "bounded-active" else \
            KNOWN_CODE[1:] + KNOWN_CODE[:1]
        payload = _payload(code, guard_lane=guard_lane)
        metadata, rows = _metadata()
        payload_name = f"bank-{sequence:02d}.raw32"
        metadata_name = f"bank-{sequence:02d}.metadata.bin"
        bank_name = f"bank-{sequence:02d}.bank.json"
        source_name = f"bank-{sequence:02d}.source.json"
        payload_path = directory / payload_name
        metadata_path = directory / metadata_name
        bank_path = directory / bank_name
        source_path = directory / source_name
        payload_path.write_bytes(payload)
        metadata_path.write_bytes(metadata)
        first_sequence = 0xFFFFFFFE
        prefill_crc = _prefill_crc(first_sequence)
        payload_crc = zlib.crc32(payload) & 0xFFFFFFFF
        metadata_crc = zlib.crc32(metadata) & 0xFFFFFFFF
        max_start = rows[-1]["lateness_us"]
        bank_receipt = {
            "schema": reference.BANK_SCHEMA, "result": "PASS", "error": None,
            "go_attempted": True, "radio_off_verified": True, "nonce": "ABCDEF01",
            "host_timing_scope": "serial path; not a shared RF or sample clock",
            "device_timing_scope": "CPU scheduling only",
            "files": {"payload": str(payload_path), "metadata": str(metadata_path),
                      "receipt": str(bank_path)},
            "initial_info": _receiver_info(),
            "final_info": {"chip": "ESP8266EX", "radio": "off"},
            "bank_profile": {
                "version": "BANK32-0.1.2", "time_sync": True,
                "longcode_profile": True, "rows": 32, "samples_per_row": 64,
                "metadata_bytes": 640, "payload_bytes": 8192,
                "first_us": 1_000, "period_us": 100_000,
                "max_row_lateness_us": 1_000,
            },
            "ready": {
                "nonce": "ABCDEF01", "first_seq": first_sequence, "rows": 32,
                "samples": 64, "prefill": "5AA", "prefill_words": 2048,
                "prefill_mismatches": 0, "prefill_crc32": f"{prefill_crc:08X}",
                "lease_ms": 1_500,
            },
            "start": {
                "nonce": "ABCDEF01", "first_seq": first_sequence, "rows": 32,
                "samples": 64, "first_us": 1_000, "period_us": 100_000,
            },
            "data": {
                "first_seq": first_sequence, "rows": 32, "samples": 64,
                "metadata_bytes": 640, "payload_bytes": 8192, "prefill": "5AA",
                "metadata_crc32": f"{metadata_crc:08X}",
                "payload_crc32": f"{payload_crc:08X}",
            },
            "end": {
                "prefill_crc32": prefill_crc, "rows": 32, "changed": 2048,
                "outside": 0, "guard": 0, "radio_off": 1,
                "prefill_words": 2048, "prefill_mismatches": 0,
                "missed_deadlines": 0, "lease_ok": 1,
                "acquisition_us": rows[-1]["start_us"] + 500,
                "max_lateness_us": max_start,
                "metadata_start_lateness_us_max": max_start,
            },
            "rows": rows,
            "metadata_start_lateness_us_max": max_start,
            "integrity": {key: "PASS" for key in (
                "metadata_crc32", "payload_crc32", "row_count", "row_status",
                "changed_count", "prefill_marker", "schedule_lateness", "firmware_end_gates",
            )},
            "payload_sha256": _sha(payload), "metadata_sha256": _sha(metadata),
            "payload_crc32_host": f"{payload_crc:08X}",
            "metadata_crc32_host": f"{metadata_crc:08X}",
        }
        bank_path.write_bytes(_json_bytes(bank_receipt))
        source = {
            "capture_id": capture_id, "sequence": sequence,
            "block": expected["block"], "receiver_alias": expected["receiver_alias"],
            "condition": condition, "schedule_condition": condition,
        }
        source_path.write_bytes(_json_bytes(source))
        paths = {"payload": payload_path, "metadata": metadata_path,
                 "bank_receipt": bank_path, "source_state": source_path}
        record = {
            **expected, "result": "PASS", "capture_result": "PASS",
            "source_state_result": "PASS", "payload_file": payload_name,
            "metadata_file": metadata_name, "bank_receipt_file": bank_name,
            "source_state_file": source_name,
            "artifacts": {name: {"file": path.name, "bytes": path.stat().st_size,
                                 "sha256": _sha(path.read_bytes())}
                          for name, path in paths.items()},
        }
        records.append(record)
        q_values = _test_row_q(payload)
        signed, absolute = _test_correlation(q_values)
        metric = {
            "code_bits": KNOWN_CODE,
            "guard_row": 31, "guard_row_used": False,
            "row_mapping": "rows 0..30 map directly to chips 0..30; no alignment search",
            "threshold": 0.80,
            "score_gate": "ABOVE-THRESHOLD" if absolute is not None and absolute >= 0.8
                else "AT-OR-BELOW-THRESHOLD",
            "signed_correlation": signed,
            "absolute_correlation": absolute,
            "row_q_values": [
                {"row": index, "q_signed10": q,
                 "role": "pilot-chip" if index < 31 else "guard"}
                for index, q in enumerate(q_values)
            ],
        }
        analysis_rows.append({
            "sequence": sequence, "block": expected["block"],
            "receiver_alias": expected["receiver_alias"], "condition": condition,
            "capture_id": capture_id, "result": "PASS", "runner_row_result": "PASS",
            "acquisition_integrity": "PASS", "source_event_eligibility": "PASS",
            "payload_sha256": _sha(payload), "metadata_sha256": _sha(metadata),
            "bank_receipt_sha256": _sha(bank_path.read_bytes()),
            "signed_correlation": signed, "absolute_correlation": absolute,
            "above_fixed_threshold": absolute is not None and absolute >= 0.8,
            "metric": metric,
        })
    run = {
        "schema": reference.RUN_SCHEMA, "result": "CAPTURED_ALL_24",
        "preregistration_sha256": plan_hash, "schedule": schedule,
        "banks": records,
    }
    run_path.write_bytes(_json_bytes(run))
    run_hash = _sha(run_path.read_bytes())
    receiver_results = {}
    for receiver in ("A", "C"):
        receiver_rows = [row for row in analysis_rows
                         if row["receiver_alias"] == receiver]
        cells = {}
        for condition in reference.CONDITIONS:
            selected = [row for row in receiver_rows if row["condition"] == condition]
            scores = [row["absolute_correlation"] for row in selected]
            cells[condition] = {
                "condition": condition, "count": len(scores),
                "scores_absolute_correlation": scores,
                "all_above_or_equal_threshold": (
                    len(scores) == 4 and all(score is not None and score >= 0.80
                                            for score in scores)),
                "all_below_threshold": (
                    len(scores) == 4 and all(score is not None and score < 0.80
                                            for score in scores)),
            }
        active = cells["bounded-active"]["all_above_or_equal_threshold"]
        controls = (cells["source-off"]["all_below_threshold"] and
                    cells["arm-only"]["all_below_threshold"])
        receiver_results[receiver] = {
            "result": "PASS" if active and controls else "FAIL",
            "bank_count": 12, "condition_cells": cells,
            "bounded_active_all_detected": active,
            "source_off_and_arm_only_all_below_threshold": controls,
            "pooled_with_other_receiver": False,
        }
    score_gate = ("PASS" if all(row["result"] == "PASS"
                                for row in receiver_results.values()) else "FAIL")
    analysis = {
        "schema": reference.ANALYSIS_SCHEMA,
        "result": "PASS" if score_gate == "PASS" else "FAIL",
        "preregistration_file": plan_path.relative_to(ROOT).as_posix(),
        "preregistration_sha256": plan_hash,
        "run_file": run_path.relative_to(ROOT).as_posix(), "run_sha256": run_hash,
        "threshold": 0.80,
        "scientific_score_gate": score_gate,
        "source_association": score_gate,
        "restoration_gate": "PASS",
        "receiver_results": receiver_results,
        "fixed_detector": {
            "statistic": "absolute Pearson correlation", "rows_scored": "0..30",
            "row_mapping": "row 0 to chip 0; no alignment search",
            "row_31": "guard only; excluded", "same_detector_all_conditions": True,
        },
        "per_capture": analysis_rows,
    }
    analysis_path = directory / "analysis.json"
    analysis_path.write_bytes(_json_bytes(analysis))
    return plan_path, run_path, analysis_path, analysis_rows


class Raw32LongCodeReferenceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(dir=ROOT / "evidence" / "physical")
        self.directory = Path(self.temporary.name)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_synthetic_known_target_and_decoy_replay_through_cli(self) -> None:
        plan, run, analysis, _ = _campaign(self.directory)
        completed = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "verify_raw32_longcode_pilot_reference.py"),
             "--plan", str(plan), "--run", str(run), "--analysis", str(analysis)],
            cwd=ROOT, capture_output=True, text=True, check=False, timeout=30,
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        report = json.loads(completed.stdout)
        self.assertEqual(report["result"], "PASS")
        self.assertEqual(report["captures_replayed"], 24)
        self.assertTrue(all(row["absolute_correlation"] >= 0.80
                            for row in report["capture_references"]
                            if row["condition"] == "bounded-active"))
        self.assertTrue(all(row["absolute_correlation"] < 0.80
                            for row in report["capture_references"]
                            if row["condition"] != "bounded-active"))
        tree = ast.parse((ROOT / "tools" /
                          "verify_raw32_longcode_pilot_reference.py").read_text(encoding="utf-8"))
        imported_roots = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported_roots.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported_roots.add(node.module.split(".")[0])
        self.assertNotIn("sdr8266", imported_roots)

    def test_campaign_cli_makes_reference_replay_mandatory(self) -> None:
        plan, run, analysis_path, _ = _campaign(self.directory)
        initial_analysis = json.loads(analysis_path.read_text(encoding="utf-8"))
        argv = ["analyze_raw32_longcode_pilot_campaign.py", "--plan", str(plan),
                "--run", str(run)]
        with patch.object(campaign, "analyze", return_value=initial_analysis), \
                patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()):
            result = campaign.main()
        self.assertEqual(result, 0)
        final_analysis = json.loads(analysis_path.read_text(encoding="utf-8"))
        self.assertEqual(final_analysis["independent_reference_replay"]["result"], "PASS")
        self.assertEqual(
            final_analysis["independent_reference_replay"]["captures_replayed"], 24)
        replay = final_analysis["independent_reference_replay"]
        self.assertIn("rows 0..30", replay["verification_scope"])
        not_revalidated = " ".join(replay["not_revalidated_by_this_verifier"])
        self.assertIn("source-event eligibility", not_revalidated)
        self.assertIn("restoration", not_revalidated)

    def test_payload_tamper_is_rejected_independently(self) -> None:
        plan, run, analysis, _ = _campaign(self.directory)
        run_value = json.loads(run.read_text(encoding="utf-8"))
        first = run_value["banks"][0]
        payload = self.directory / first["payload_file"]
        changed = bytearray(payload.read_bytes())
        changed[0] ^= 1
        payload.write_bytes(changed)
        report = reference.verify_campaign(plan, run, analysis)
        self.assertEqual(report["result"], "FAIL")
        self.assertTrue(any("SHA-256" in item.get("error", "") or
                            "manifest" in item.get("error", "")
                            for item in report["errors"]))

    def test_guard_row_adversary_cannot_move_the_fixed_score(self) -> None:
        first_dir = self.directory / "guard-a"
        second_dir = self.directory / "guard-b"
        first_dir.mkdir()
        second_dir.mkdir()
        first = _campaign(first_dir, guard_lane=0)
        second = _campaign(second_dir, guard_lane=-512)
        first_report = reference.verify_campaign(*first[:3])
        second_report = reference.verify_campaign(*second[:3])
        self.assertEqual(first_report["result"], "PASS")
        self.assertEqual(second_report["result"], "PASS")
        self.assertNotEqual(
            first_report["capture_references"][0]["row_q_values"][31],
            second_report["capture_references"][0]["row_q_values"][31],
        )
        for left, right in zip(first_report["capture_references"],
                               second_report["capture_references"]):
            self.assertEqual(left["absolute_correlation"], right["absolute_correlation"])
            self.assertEqual(left["signed_correlation"], right["signed_correlation"])

    def test_signed_ten_bit_lane_boundaries_and_high_bits(self) -> None:
        self.assertEqual(reference.signed10(0x1FF), 511)
        self.assertEqual(reference.signed10(0x200), -512)
        self.assertEqual(reference.signed10(0x3FF), -1)
        payload = bytearray()
        word = ((0xABC << 20) | (0x3FF << 10) | 0x200)
        payload.extend(word.to_bytes(4, "little") * (32 * 64))
        q_values = reference.decode_row_q(bytes(payload))
        expected = math.sqrt(512 * 512 + 1) / 512
        self.assertEqual(len(q_values), 32)
        self.assertAlmostEqual(q_values[0], expected, places=15)

    def test_production_score_mismatch_fails_reference_gate(self) -> None:
        plan, run, analysis, _ = _campaign(self.directory)
        value = json.loads(analysis.read_text(encoding="utf-8"))
        value["per_capture"][0]["absolute_correlation"] = 0.0
        value["per_capture"][0]["metric"]["absolute_correlation"] = 0.0
        analysis.write_bytes(_json_bytes(value))
        report = reference.verify_campaign(plan, run, analysis)
        self.assertEqual(report["result"], "FAIL")
        self.assertTrue(any("correlation" in item.get("error", "")
                            for item in report["errors"]))

    def test_campaign_classification_mismatch_fails_reference_gate(self) -> None:
        plan, run, analysis_path, _ = _campaign(self.directory)
        value = json.loads(analysis_path.read_text(encoding="utf-8"))
        value["scientific_score_gate"] = "FAIL"
        value["source_association"] = "FAIL"
        value["result"] = "FAIL"
        analysis_path.write_bytes(_json_bytes(value))
        report = reference.verify_campaign(plan, run, analysis_path)
        self.assertEqual(report["result"], "FAIL")
        self.assertTrue(any("campaign score/source classification" in item.get("error", "")
                            for item in report["errors"]))


if __name__ == "__main__":
    unittest.main()
