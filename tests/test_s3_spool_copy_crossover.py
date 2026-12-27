"""Offline contract tests for the isolated S3 spool-copy crossover specimen."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "specimens" / "s3-spool-copy-crossover"
sys.path.insert(0, str(PROJECT))

import analyze_copy_crossover as analyzer  # noqa: E402
import fixture  # noqa: E402


def _latency(count: int, value: int) -> dict[str, int]:
    if count == 0:
        return {"count": 0, "median_cycles": 0, "p95_cycles": 0, "max_cycles": 0}
    return {"count": count, "median_cycles": value,
            "p95_cycles": value + 10, "max_cycles": value + 20}


def _path_record(trial: int, position: int, path: str, order: list[str]) -> dict:
    elapsed = 1_200_000 + trial * 100 + position
    dma = path != fixture.PATH_CPU
    batch = path == fixture.PATH_GDMA_BATCH
    count = fixture.FRAME_COUNT
    latency_cycles = {
        "frame_copy": _latency(count if not batch else 0, 100),
        "batch_dma": _latency(fixture.GROUP_COUNT if batch else 0, 2_000),
        "stage_group": _latency(fixture.GROUP_COUNT if batch else 0, 3_000),
        "tail_stage": _latency(3 if batch else 0, 400),
        "tail_cpu": _latency(1 if batch else 0, 4_000),
    }
    return {
        "type": "path_result", "profile": analyzer.PROFILE,
        "trial": trial, "path_order": order, "path_order_index": position,
        "path": path, "radio_initialized": False, "psram_initialized": True,
        "data_bytes": fixture.DATA_BYTES, "full_frames": fixture.FULL_FRAME_COUNT,
        "final_frame_bytes": fixture.FINAL_FRAME_BYTES, "frame_count": fixture.FRAME_COUNT,
        "cpu_mhz": 240, "elapsed_us": elapsed,
        "bytes_per_second": fixture.DATA_BYTES * 1_000_000 // elapsed,
        "fixture_generation_us": 50_000,
        "cpu_copy_count": fixture.FRAME_COUNT if path == fixture.PATH_CPU else (1 if batch else 0),
        "cpu_copy_cycles": 4_000 if batch else (100_000 if path == fixture.PATH_CPU else 0),
        "stage_copy_count": fixture.STAGED_FULL_FRAMES if batch else 0,
        "stage_bytes": fixture.STAGED_FULL_FRAMES * fixture.FRAME_BYTES if batch else 0,
        "stage_copy_cycles": 50_000 if batch else 0,
        "tail_stage_copy_count": 3 if batch else 0,
        "tail_stage_bytes": fixture.TAIL_BYTES if batch else 0,
        "tail_stage_cycles": 1_200 if batch else 0,
        "dma_copy_count": fixture.GROUP_COUNT if batch else (count if dma else 0),
        "dma_burst_bytes": 32 if batch else 0,
        "dma_submission_cycles": 100_000 if dma else 0,
        "dma_callback_latency_cycles": 300_000 if dma else 0,
        "dma_completion_after_return_cycles": 20_000 if dma else 0,
        "dma_completion_after_return_us": 100 if dma else 0,
        "dma_task_wait_us": 50_000 if dma else 0,
        "driver_install_us": 30 if dma else 0,
        "driver_uninstall_us": 20 if dma else 0,
        "internal_free_before": 100_000, "internal_largest_before": 90_000,
        "internal_free_after_install": 95_000 if dma else 100_000,
        "internal_largest_after_install": 85_000 if dma else 90_000,
        "internal_free_after_uninstall": 100_000,
        "psram_free_before": 3_000_000, "psram_largest_before": 2_900_000,
        "psram_free_after": 3_000_000, "psram_largest_after": 2_900_000,
        "content_mismatches": 0, "frame_crc_mismatches": 0,
        "expected_crc32": analyzer.EXPECTED_CRC, "actual_crc32": analyzer.EXPECTED_CRC,
        "crc_match": True, "leading_guard_ok": True, "trailing_guard_ok": True,
        "callbacks_ok": True, "result": "PASS", "latency_cycles": latency_cycles,
    }


def _valid_records() -> list[dict]:
    expected_crc = analyzer.EXPECTED_CRC
    records = [
        {"type": "ready", "profile": analyzer.PROFILE,
         "radio_initialized": False, "psram_initialized": True},
        {"type": "campaign_start", "profile": analyzer.PROFILE,
         "radio_initialized": False, "psram_initialized": True,
         "psram_bytes": 8 * 1024 * 1024, "cpu_frequency_hz": 240_000_000,
         "data_bytes": fixture.DATA_BYTES, "full_frames": fixture.FULL_FRAME_COUNT,
         "final_frame_bytes": fixture.FINAL_FRAME_BYTES, "frame_count": fixture.FRAME_COUNT,
         "group_frames": fixture.GROUP_FRAMES, "group_bytes": fixture.GROUP_BYTES,
         "group_count": fixture.GROUP_COUNT, "tail_bytes": fixture.TAIL_BYTES,
         "expected_crc32": expected_crc, "destination_mod32": 0, "stage_mod32": 0},
    ]
    for trial, order in enumerate(fixture.PATH_ORDERS, start=1):
        records.extend(_path_record(trial, position, path, list(order))
                       for position, path in enumerate(order))
    records.append({"type": "campaign_complete", "profile": analyzer.PROFILE,
                   "radio_initialized": False, "trial_count": 12,
                   "path_result_count": 36, "expected_crc32": expected_crc,
                   "result": "PASS"})
    return records


class CopyCrossoverTests(unittest.TestCase):
    def test_fixture_shape_and_independent_crc_anchor(self) -> None:
        self.assertEqual(fixture.DATA_BYTES, 1_156_004)
        self.assertEqual(fixture.FRAME_COUNT, 1_099)
        self.assertEqual(fixture.GROUP_COUNT, 137)
        self.assertEqual(fixture.TAIL_BYTES, 3_012)
        self.assertEqual(fixture.expected_crc32(), 0xF603DB47)

    def test_valid_counterbalanced_campaign_is_accepted(self) -> None:
        report = analyzer.analyze_records(_valid_records())
        self.assertEqual(report["disposition"], "PASS_RECEIPTS_AND_COPY_INTEGRITY")
        self.assertEqual(report["path_result_count"], 36)
        self.assertEqual(report["counterbalance"][fixture.PATH_GDMA_BATCH], [4, 4, 4])

    def test_incomplete_trial_is_rejected(self) -> None:
        rows = _valid_records()
        rows.remove(next(row for row in rows
                         if row.get("type") == "path_result" and row["trial"] == 4))
        with self.assertRaisesRegex(analyzer.ValidationError, "expected 36 path results"):
            analyzer.analyze_records(rows)

    def test_order_or_radio_state_corruption_is_rejected(self) -> None:
        wrong_order = _valid_records()
        wrong_order[2]["path_order"] = list(reversed(wrong_order[2]["path_order"]))
        with self.assertRaisesRegex(analyzer.ValidationError, "path order differs"):
            analyzer.analyze_records(wrong_order)

        radio_on = _valid_records()
        radio_on[0]["radio_initialized"] = True
        with self.assertRaisesRegex(analyzer.ValidationError, "radio-off state mismatch"):
            analyzer.analyze_records(radio_on)

    def test_device_log_parser_rejects_malformed_copybench_json(self) -> None:
        with self.assertRaisesRegex(analyzer.ValidationError, "malformed COPYBENCH JSON"):
            analyzer.parse_device_log('COPYBENCH {"type":broken}\n')

    def test_build_receipt_detects_source_tampering(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            artifact_dir = root / "specimens" / "test" / "artifacts"
            artifact_dir.mkdir(parents=True)
            source_rel = "specimens/test/README.md"
            source = root / source_rel
            source.parent.mkdir(parents=True, exist_ok=True)
            source.write_text("source-v1\n", encoding="utf-8")
            image = artifact_dir / "candidate.bin"
            image.write_bytes(b"radio-off-candidate")
            digest = hashlib.sha256(source.read_bytes()).hexdigest().upper()
            manifest = f"{source_rel} {digest}\n"
            receipt = {
                "schema": "sdr8266.s3-spool-copy-crossover-build/1",
                "profile": analyzer.PROFILE, "target": "esp32s3",
                "radio_initialization": "absent", "physical_execution": "NOT-RUN",
                "source_files": {source_rel: digest},
                "source_manifest_sha256": hashlib.sha256(manifest.encode()).hexdigest().upper(),
                "image": {"file": image.name, "bytes": image.stat().st_size,
                          "sha256": hashlib.sha256(image.read_bytes()).hexdigest().upper()},
            }
            receipt_path = artifact_dir / "build-receipt.json"
            receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
            self.assertEqual(analyzer.validate_build_receipt(receipt_path)["image_bytes"],
                             len(b"radio-off-candidate"))
            source.write_text("tampered\n", encoding="utf-8")
            with self.assertRaisesRegex(analyzer.ValidationError, "source hash mismatch"):
                analyzer.validate_build_receipt(receipt_path)


if __name__ == "__main__":
    unittest.main()
