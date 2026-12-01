from __future__ import annotations

import hashlib
import json
import math
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from sdr8266.tx021_microblocks import (
    CONDITIONS,
    RAW32_CONVENTION,
    RAW32_CRC_ALGORITHM,
    RAW32_ENCODING,
    RAW32_NORMALIZATION,
    WINDOW_SIZES,
    _schedule_row_sha256,
    analyze_tx021_microblocks,
    q_from_square_sums,
    signed10_sample_square_sums,
)


def _dump_json(path: Path, value: object) -> bytes:
    data = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return data


def _write_fixture(root: Path) -> tuple[Path, Path, list[Path]]:
    run_root = "evidence/physical/fixture/run"
    plan_rel = f"{run_root}/preregistration.json"
    run_rel = f"{run_root}/run-order.json"
    analysis_rel = f"{run_root}/analysis.json"
    receiver_id = "2" * 64
    source_id = "3" * 64
    schedule: list[dict[str, object]] = []
    for block in range(1, 7):
        for position, condition in enumerate(CONDITIONS, start=1):
            sequence = (block - 1) * 3 + position
            schedule.append({
                "sequence": sequence,
                "block": block,
                "permutation": list(CONDITIONS),
                "position_in_block": position,
                "condition_position_in_receiver_block": position,
                "receiver_order_position": 1,
                "receiver_alias": "C",
                "receiver_identity_sha256": receiver_id,
                "condition": condition,
                "prefill": "5AA",
                "nonce": f"{sequence:08X}",
                "payload": f"captures/capture-{sequence:02d}-C-{condition}.raw32",
                "channel": 1,
                "sample_count": 2048,
                "sample_rate_hz_user_supplied": 40_000_000,
                "source_alias": "B",
                "source_identity_sha256": source_id,
            })

    plan = {
        "mission": "SDR8266-RX-001",
        "schema": "sdr8266-tx021-source-state-preregistration/1",
        "result": "NOT-RUN",
        "design": {"sample_count": 2048, "rows": 18, "blocks": 6},
        "outputs": {
            "root": run_root,
            "preregistration": plan_rel,
            "run_order": run_rel,
            "analysis": analysis_rel,
        },
        "schedule": schedule,
    }
    plan_bytes = _dump_json(root / plan_rel, plan)
    plan_sha = hashlib.sha256(plan_bytes).hexdigest().upper()

    run_rows: list[dict[str, object]] = []
    payload_paths: list[Path] = []
    for row in schedule:
        sequence = int(row["sequence"])
        condition = str(row["condition"])
        a = {"source-off": 8, "arm-only": 24, "bounded-active": 96}[condition]
        b = -a // 2
        words = [
            ((index & 0xFFF) << 20)
            | ((b & 0x3FF) << 10)
            | (a & 0x3FF)
            for index in range(2048)
        ]
        payload = struct.pack("<2048I", *words)
        payload_path = root / run_root / str(row["payload"])
        payload_path.parent.mkdir(parents=True, exist_ok=True)
        payload_path.write_bytes(payload)
        payload_paths.append(payload_path)
        payload_rel = f"{run_root}/{row['payload']}"
        sidecar_rel = f"{payload_rel}.capture.json"
        digest = hashlib.sha256(payload).hexdigest().upper()
        crc = f"{zlib.crc32(payload) & 0xFFFFFFFF:08X}"
        row_sha = _schedule_row_sha256(row)
        sidecar = {
            "result": "PASS",
            "tx021_condition": condition,
            "sample_count": 2048,
            "received_sample_count": 2048,
            "payload_bytes": len(payload),
            "encoding": RAW32_ENCODING,
            "normalization": RAW32_NORMALIZATION,
            "complex_convention": RAW32_CONVENTION,
            "payload_crc32_algorithm": RAW32_CRC_ALGORITHM,
            "payload_crc32_actual": crc,
            "payload_crc32_expected": crc,
            "payload_sha256": digest,
            "radio_state_after_capture": "off",
            "overall_condition_result": "PASS",
            "channel": 1,
            "sample_rate_hz_user_supplied": 40_000_000,
            "source_port_usb_identity_sha256": source_id,
            "capture_port_usb_identity_sha256": receiver_id,
            "capture_sequence": sequence,
            "device": {"version": "0.1.9"},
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
            "campaign_row_binding": {
                "schema": "sdr8266-tx021-capture-row-binding/1",
                "preregistration_sha256": plan_sha,
                "global_sequence": sequence,
                "block": int(row["block"]),
                "permutation": row["permutation"],
                "position_in_block": int(row["position_in_block"]),
                "receiver_order_position": 1,
                "receiver_alias": "C",
                "receiver_identity_sha256": receiver_id,
                "source_identity_sha256": source_id,
                "condition": condition,
                "prefill": "5AA",
                "planned_host_nonce": row["nonce"],
                "payload_path": payload_rel,
                "payload_sha256": digest,
                "planned_schedule_row_sha256": row_sha,
                "firmware_capture_sequence": sequence,
                "firmware_sequence_is_separate_from_global_sequence": True,
            },
            "raw32_prepare_go": {
                "ready": {
                    "result": "READY", "sample_count": 2048,
                    "sequence": sequence, "nonce": row["nonce"], "prefill": "5AA",
                },
            },
        }
        sidecar_bytes = _dump_json(root / sidecar_rel, sidecar)
        run_rows.append({
            "sequence": sequence,
            "block": int(row["block"]),
            "condition": condition,
            "permutation": row["permutation"],
            "position_in_block": int(row["position_in_block"]),
            "condition_position_in_receiver_block": int(row["condition_position_in_receiver_block"]),
            "receiver_order_position": 1,
            "receiver_alias": "C",
            "receiver_identity_sha256": receiver_id,
            "source_identity_sha256": source_id,
            "prefill": "5AA",
            "nonce": row["nonce"],
            "payload": payload_rel,
            "capture_sidecar": sidecar_rel,
            "payload_sha256": digest,
            "capture_sidecar_sha256": hashlib.sha256(sidecar_bytes).hexdigest().upper(),
            "planned_schedule_row_sha256": row_sha,
            "result": "PASS",
        })

    run = {
        "schema": "sdr8266-tx021-source-state-run-order/1",
        "result": "PASS",
        "completed_sequence_count": 18,
        "capture_retry_count": 0,
        "all_devices_radio_off_verified": True,
        "restoration_result": "PASS",
        "preregistration_file": plan_rel,
        "preregistration_sha256": plan_sha,
        "captures": run_rows,
    }
    run_bytes = _dump_json(root / run_rel, run)
    run_sha = hashlib.sha256(run_bytes).hexdigest().upper()
    analysis = {
        "created_from_run_order": run_rel,
        "preregistration_sha256": plan_sha,
        "run_order_sha256": run_sha,
        "acquisition_integrity": "PASS",
        "run_execution_result": "PASS",
        "source_state_validation": "PASS",
        "restoration_result": "PASS",
        "result": "PASS",
    }
    _dump_json(root / analysis_rel, analysis)
    return root / plan_rel, root / run_rel, payload_paths


class Tx021MicroblockMathTests(unittest.TestCase):
    def test_signed10_boundaries_ignore_upper_twelve_bits(self) -> None:
        words = [
            (0xABC << 20) | ((511 & 0x3FF) << 10) | (0x200),
            (0x123 << 20) | ((-512 & 0x3FF) << 10) | (511 & 0x3FF),
        ]
        payload = struct.pack("<2I", *words)
        squares = signed10_sample_square_sums(payload, 2)
        self.assertEqual(squares, (511 * 511 + 512 * 512, 511 * 511 + 512 * 512))
        expected = math.sqrt(math.fsum(squares) / 2) / 512.0
        self.assertEqual(q_from_square_sums(squares), expected)

    def test_signed10_parser_rejects_incomplete_raw32(self) -> None:
        with self.assertRaisesRegex(ValueError, "byte length"):
            signed10_sample_square_sums(b"\x00\x00\x00", 1)

    def test_actual_tx021_corpus_produces_fixed_nested_windows(self) -> None:
        root = Path(__file__).resolve().parents[1]
        run_root = Path(
            "evidence/physical/tx021-source-state-20261201/"
            "run-20261201T112958Z-AE1BF552D4F254B4"
        )
        report = analyze_tx021_microblocks(
            run_root / "preregistration.json", run_root / "run-order.json",
            repo_root=root,
        )
        replay = analyze_tx021_microblocks(
            run_root / "preregistration.json", run_root / "run-order.json",
            repo_root=root,
        )
        self.assertEqual(report, replay)
        self.assertEqual(report["integrity_result"], "PASS")
        self.assertEqual(report["scientific_disposition"], "DESCRIPTIVE_ONLY")
        self.assertEqual(report["capture_count"], 18)
        self.assertEqual(report["condition_capture_counts"], {
            "source-off": 6, "arm-only": 6, "bounded-active": 6,
        })
        self.assertEqual([row["window_size_samples"]
                          for row in report["condition_summaries"][:3]],
                         list(WINDOW_SIZES[:1]) * 3)
        counts = {
            row["window_size_samples"]: row["window_count"]
            for row in report["captures"][0]["window_summaries"]
        }
        self.assertEqual(counts, {32: 64, 64: 32, 128: 16, 256: 8})
        self.assertFalse(report["analysis_method"]["window_independence_claim"])
        self.assertEqual(report["analysis_method"]["threshold_classification"], "none")
        self.assertEqual(report["analysis_method"]["threshold_fit"], "none")
        self.assertEqual(report["analysis_method"]["chip_or_symbol_recovery"], "not attempted")
        self.assertEqual(
            report["analysis_method"]["window_sample_range_formula"],
            "window index j uses [j * window_size, (j + 1) * window_size)",
        )
        for capture in report["captures"]:
            for summary in capture["window_summaries"]:
                q_values = summary["window_q_rms_signed10"]
                size = summary["window_size_samples"]
                self.assertEqual(len(q_values), 2048 // size)
                for value in q_values:
                    self.assertGreaterEqual(value, 0.0)

    def test_complete_fixture_reports_capture_level_summaries(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plan, run, _ = _write_fixture(root)
            report = analyze_tx021_microblocks(plan, run, repo_root=root)
        self.assertEqual(report["capture_count"], 18)
        self.assertEqual(len(report["condition_summaries"]), 12)
        for summary in report["condition_summaries"]:
            self.assertEqual(summary["capture_count"], 6)
            self.assertEqual(summary["summary_unit"],
                             "one complete scheduled capture; windows remain nested")
            self.assertEqual(len(summary["capture_level_window_median_q"]["values_by_capture"]), 6)
        active_32 = next(row for row in report["condition_summaries"]
                         if row["condition"] == "bounded-active"
                         and row["window_size_samples"] == 32)
        self.assertAlmostEqual(
            active_32["capture_level_window_median_q"]["median"],
            math.sqrt(96 * 96 + 48 * 48) / 512,
        )

    def test_tampered_payload_hash_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plan, run, payloads = _write_fixture(root)
            payload = payloads[0]
            data = bytearray(payload.read_bytes())
            data[0] ^= 1
            payload.write_bytes(data)
            with self.assertRaisesRegex(ValueError, "payload SHA-256"):
                analyze_tx021_microblocks(plan, run, repo_root=root)

    def test_tampered_run_schedule_binding_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plan, run_path, _ = _write_fixture(root)
            run = json.loads(run_path.read_text(encoding="utf-8"))
            run["captures"][0]["planned_schedule_row_sha256"] = "0" * 64
            run_bytes = _dump_json(run_path, run)
            analysis_path = root / "evidence/physical/fixture/run/analysis.json"
            analysis = json.loads(analysis_path.read_text(encoding="utf-8"))
            analysis["run_order_sha256"] = hashlib.sha256(run_bytes).hexdigest().upper()
            _dump_json(analysis_path, analysis)
            with self.assertRaisesRegex(ValueError, "schedule-row hash"):
                analyze_tx021_microblocks(plan, run_path, repo_root=root)

    def test_tampered_sidecar_link_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plan, run_path, _ = _write_fixture(root)
            run = json.loads(run_path.read_text(encoding="utf-8"))
            sidecar_path = root / run["captures"][0]["capture_sidecar"]
            sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
            sidecar["campaign_row_binding"]["condition"] = "bounded-active"
            _dump_json(sidecar_path, sidecar)
            with self.assertRaisesRegex(ValueError, "sidecar SHA-256"):
                analyze_tx021_microblocks(plan, run_path, repo_root=root)


if __name__ == "__main__":
    unittest.main()
