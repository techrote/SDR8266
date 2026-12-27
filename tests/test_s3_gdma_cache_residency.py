from __future__ import annotations

import hashlib
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "specimens" / "s3-psram-probe" / "gdma-eof-geometry-1052-cache-residency"
sys.path.insert(0, str(PROJECT))
sys.path.insert(0, str(ROOT / "specimens" / "s3-spool" / "tools"))

import capture_cache_residency as CAPTURE
import compare_cache_residency as COMPARE
import flash_s3_app as FLASH


def snapshot_record(kind: str, command_id: int, fill: int, data: bytes,
                    warm: bool) -> dict[str, object]:
    return {
        "type": kind,
        "command_id": command_id,
        "geometry_id": CAPTURE.GEOMETRY_ID,
        "memory_domain": "psram",
        "operation": "DMA",
        "cache_warm_read": warm,
        "cache_line_bytes": 32,
        "offset_bytes": CAPTURE.TAIL_OFFSET,
        "bytes": CAPTURE.TAIL_BYTES,
        "data_hex": data.hex(),
    }


class CacheResidencyTests(unittest.TestCase):
    def test_matrix_is_fixed_geometry_with_cold_warm_and_controls(self):
        self.assertEqual(len(CAPTURE.CONDITIONS), 8)
        self.assertEqual(len(CAPTURE.CONDITION_MATRIX), 8)
        self.assertEqual({row["operation"] for row in CAPTURE.CONDITION_MATRIX},
                         set(CAPTURE.OPERATIONS))
        self.assertEqual({row["destination_prefill_byte"] for row in CAPTURE.CONDITION_MATRIX},
                         set(CAPTURE.PREFILLS))
        self.assertTrue(all(row["tx_extension_bytes"] == 5
                            and row["cache_window_offset_bytes"] == 1052
                            and row["cache_window_bytes"] == 31
                            for row in CAPTURE.CONDITION_MATRIX))

    def test_warm_dma_snapshot_preserves_stale_canary_before_m2c(self):
        fill = 0xA5
        canary = bytes([fill]) * 31
        post = bytes.fromhex("D0D1D2D3D4") + bytes(26)
        context = {
            "type": "case", "command_id": 5,
            "external_cache_line_bytes": 32,
            "shared_allocation_base": "0x3C030840",
            "cache_warm_read": True,
        }
        records = [
            context,
            snapshot_record("warm_read", 5, fill, canary, True),
            snapshot_record("pre_m2c_snapshot", 5, fill, canary, True),
            snapshot_record("post_m2c_snapshot", 5, fill, post, True),
        ]
        allocation = bytearray([fill]) * CAPTURE.ALLOCATION_BYTES
        allocation[CAPTURE.TAIL_OFFSET:CAPTURE.TAIL_OFFSET + CAPTURE.TAIL_BYTES] = post
        result = CAPTURE.analyze_window("DMA_WARM", fill, 5, records, allocation.hex())
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["pre_m2c_classification"], "stale_prefill")
        self.assertEqual(result["post_m2c_snapshot_hex"], post.hex().upper())

    def test_cold_dma_snapshot_is_compared_to_post_m2c_bytes(self):
        fill = 0x5A
        post = bytes.fromhex("D0D1D2D3D4") + bytes(26)
        context = {
            "type": "case", "command_id": 6,
            "external_cache_line_bytes": 32,
            "shared_allocation_base": "0x3C030840",
            "cache_warm_read": False,
        }
        records = [
            context,
            snapshot_record("pre_m2c_snapshot", 6, fill, post, False),
            snapshot_record("post_m2c_snapshot", 6, fill, post, False),
        ]
        allocation = bytearray([fill]) * CAPTURE.ALLOCATION_BYTES
        allocation[CAPTURE.TAIL_OFFSET:CAPTURE.TAIL_OFFSET + CAPTURE.TAIL_BYTES] = post
        result = CAPTURE.analyze_window("DMA_COLD", fill, 6, records, allocation.hex())
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["pre_m2c_classification"], "matches_post_m2c")
        self.assertIsNone(result["warm_read_hex"])

    def test_control_analyzer_checks_warm_no_dma_and_cpu_zero_spans(self):
        for operation in ("NO_DMA_WARM", "CPU_ZERO_WARM"):
            fill = 0xA5
            base_operation = operation.removesuffix("_WARM")
            allocation = bytearray([fill]) * CAPTURE.ALLOCATION_BYTES
            if base_operation == "CPU_ZERO":
                allocation[1057:1083] = bytes(26)
            common = {
                "command_id": 11, "operation": base_operation,
                "geometry_id": CAPTURE.GEOMETRY_ID,
                "destination_prefill_byte": fill, "tx_extension_bytes": 5,
            }
            records = [
                {**common, "type": "control", "radio_initialized": False,
                 "zero_write_offset": 1057 if base_operation == "CPU_ZERO" else 0,
                 "zero_write_bytes": 26 if base_operation == "CPU_ZERO" else 0},
                {k: v for k, v in common.items() if k != "destination_prefill_byte"}
                | {"type": "gap", "bytes": 31, "data_hex": (bytes([fill]) * 31).hex()},
                {**common, "type": "allocation", "bytes": 1152,
                 "data_hex": bytes(allocation).hex()},
                {**common, "type": "control_complete", "status": "PASS",
                 "radio_initialized": False},
            ]
            result = CAPTURE.analyze_control(operation, fill, 11, records)
            self.assertEqual(result["result"], "PASS")
            self.assertEqual(result["observed_tail_hex"], bytes(allocation[1052:1083]).hex().upper())

    def test_flash_tool_enrolls_profile_and_radio_off_probe(self):
        self.assertEqual(
            FLASH.GDMA_PROBE_PROFILES[CAPTURE.MODE],
            (CAPTURE.PROFILE, CAPTURE.CAPABILITY),
        )
        self.assertEqual(
            FLASH.GDMA_PROBE_MEMORY_DOMAINS[CAPTURE.MODE],
            "internal_sram_and_psram_destination",
        )
        self.assertEqual(FLASH.verification_commands(CAPTURE.MODE)[-1], ("PROBE?", "PROBE "))

    def test_firmware_exposes_only_cache_experiment_commands_and_radio_stays_off(self):
        source = (PROJECT / "main" / "main.c").read_text(encoding="utf-8")
        self.assertIn('"CACHE_RUN "', source)
        self.assertIn('"CACHE_CONTROL "', source)
        self.assertIn('"pre_m2c_snapshot"', source)
        self.assertIn('"post_m2c_snapshot"', source)
        self.assertIn("ESP_CACHE_MSYNC_FLAG_DIR_C2M | ESP_CACHE_MSYNC_FLAG_INVALIDATE", source)
        self.assertNotIn('"esp_wifi.h"', source)
        self.assertNotIn("esp_wifi_start", source)
        self.assertIn("SAFEINFO radio=off", source)

    def test_cross_board_comparator_requires_24_matching_rows(self):
        def receipt(board: str) -> dict[str, object]:
            rows = []
            for operation, extension, fill in CAPTURE.CONDITIONS:
                for repeat in range(1, 4):
                    is_dma = operation.startswith("DMA_")
                    rows.append({
                        "operation": operation, "extension_bytes": extension,
                        "prefill_byte": fill, "repeat": repeat,
                        "result": "FAIL" if is_dma else "PASS",
                        "target_result": "FAIL" if is_dma else
                            "NO_DMA" if operation == "NO_DMA_WARM" else "CPU_ONLY",
                        "full_allocation_sha256": hashlib.sha256(
                            bytes([fill]) * 1152
                        ).hexdigest().upper(),
                        "warm_read_hex": "A5" * 31 if operation != "DMA_COLD" else None,
                        "pre_m2c_snapshot_hex": "5A" * 31,
                        "post_m2c_snapshot_hex": "5A" * 31,
                        "pre_m2c_classification": "matches_post_m2c",
                    })
            return {"board_id": board, "runs": rows,
                    "_file": f"{board}.json", "_sha256": "A" * 64}

        result = COMPARE.compare(receipt("S3-A"), receipt("S3-B"))
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["paired_conditions"], 24)
        self.assertEqual(result["matching_pairs"], 24)

    def test_comparator_rejects_cross_board_snapshot_mismatch(self):
        a = {
            "board_id": "S3-A", "_file": "a.json", "_sha256": "A" * 64,
            "runs": [],
        }
        b = {
            "board_id": "S3-B", "_file": "b.json", "_sha256": "B" * 64,
            "runs": [],
        }
        for operation, extension, fill in CAPTURE.CONDITIONS:
            for repeat in range(1, 4):
                common = {
                    "operation": operation, "extension_bytes": extension,
                    "prefill_byte": fill, "repeat": repeat,
                    "result": "FAIL" if operation.startswith("DMA_") else "PASS",
                    "target_result": "FAIL" if operation.startswith("DMA_") else "NO_DMA",
                    "full_allocation_sha256": "A" * 64,
                    "warm_read_hex": None,
                    "pre_m2c_snapshot_hex": "01",
                    "post_m2c_snapshot_hex": "02",
                    "pre_m2c_classification": "matches_post_m2c",
                }
                a["runs"].append(dict(common))
                row = dict(common)
                if operation == "DMA_WARM" and fill == 0xA5 and repeat == 1:
                    row["pre_m2c_snapshot_hex"] = "FF"
                b["runs"].append(row)
        result = COMPARE.compare(a, b)
        self.assertEqual(result["result"], "INCONCLUSIVE")
        self.assertGreater(len(result["errors"]), 0)


if __name__ == "__main__":
    unittest.main()
