from __future__ import annotations

import hashlib
from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "specimens" / "s3-psram-probe" / "gdma-eof-geometry-1052-tail-prefill-controls"
sys.path.insert(0, str(PROJECT))
sys.path.insert(0, str(ROOT / "specimens" / "s3-spool" / "tools"))

import capture_prefill_controls as CAPTURE
import flash_s3_app as FLASH


def synthetic_control_records(operation: str, fill_byte: int,
                              command_id: int) -> list[dict[str, object]]:
    allocation = bytearray([fill_byte]) * CAPTURE.ALLOCATION_BYTES
    zero_offset = 1057 if operation == "CPU_ZERO" else 0
    zero_bytes = 26 if operation == "CPU_ZERO" else 0
    if zero_bytes:
        allocation[zero_offset:zero_offset + zero_bytes] = bytes(zero_bytes)
    common: dict[str, object] = {
        "command_id": command_id,
        "operation": operation,
        "geometry_id": CAPTURE.GEOMETRY_ID,
        "tx_extension_bytes": 5,
        "destination_prefill_byte": fill_byte,
    }
    gap_common = {key: value for key, value in common.items()
                  if key != "destination_prefill_byte"}
    return [
        {
            **common,
            "type": "control",
            "memory_domain": "internal_to_psram",
            "tx_descriptor_length_bytes": 1057,
            "zero_write_offset": zero_offset,
            "zero_write_bytes": zero_bytes,
            "radio_initialized": False,
        },
        {
            **gap_common,
            "type": "gap",
            "memory_domain": "internal_to_psram",
            "bytes": 31,
            "data_hex": (bytes([fill_byte]) * 31).hex(),
        },
        {
            **common,
            "type": "allocation",
            "memory_domain": "internal_to_psram",
            "bytes": CAPTURE.ALLOCATION_BYTES,
            "data_hex": bytes(allocation).hex(),
        },
        {
            **common,
            "type": "control_complete",
            "status": "PASS",
            "detail": "no_dma_control_complete",
            "radio_initialized": False,
        },
    ]


class TailPrefillControlTests(unittest.TestCase):
    def test_matrix_contains_dma_and_both_software_control_arms(self):
        expected = {
            (operation, extension, fill)
            for operation, extension, fill in CAPTURE.CONDITIONS
        }
        self.assertEqual(len(expected), 8)
        self.assertEqual(len(CAPTURE.CONDITION_MATRIX), 8)
        self.assertEqual({(row["operation"], row["tx_extension_bytes"],
                           row["destination_prefill_byte"])
                          for row in CAPTURE.CONDITION_MATRIX}, expected)
        for repeat in range(3):
            self.assertEqual(set(CAPTURE.ordered_conditions(repeat)), expected)

    def test_no_dma_control_preserves_full_canary(self):
        for fill in CAPTURE.PREFILLS:
            with self.subTest(fill=fill):
                result = CAPTURE.analyze_control(
                    "NO_DMA", fill, 11 + fill,
                    synthetic_control_records("NO_DMA", fill, 11 + fill),
                )
                self.assertEqual(result["result"], "PASS")
                self.assertEqual(result["target_result"], "NO_DMA")
                self.assertEqual(result["suffix_prefill_bytes"], 26)
                self.assertEqual(result["suffix_zero_bytes"], 0)
                self.assertEqual(result["allocation_tail_prefill_bytes"], 69)

    def test_cpu_zero_control_writes_only_declared_26_byte_span(self):
        result = CAPTURE.analyze_control(
            "CPU_ZERO", 0x5A, 31,
            synthetic_control_records("CPU_ZERO", 0x5A, 31),
        )
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["target_result"], "CPU_ONLY")
        self.assertEqual(result["zero_write_offset"], 1057)
        self.assertEqual(result["zero_write_bytes"], 26)
        self.assertEqual(result["suffix_zero_bytes"], 26)
        self.assertEqual(result["suffix_prefill_bytes"], 0)
        self.assertEqual(result["allocation_tail_prefill_bytes"], 69)

    def test_dma_full_allocation_hash_is_computed_from_raw_bytes(self):
        raw = [{
            "type": "allocation",
            "bytes": CAPTURE.ALLOCATION_BYTES,
            "data_hex": (bytes([0x5A]) * CAPTURE.ALLOCATION_BYTES).hex(),
        }]
        expected = hashlib.sha256(bytes([0x5A]) * CAPTURE.ALLOCATION_BYTES).hexdigest().upper()
        self.assertEqual(CAPTURE.full_allocation_sha256(raw), expected)

    def test_dma_full_allocation_hash_rejects_missing_or_wrong_sized_data(self):
        self.assertIsNone(CAPTURE.full_allocation_sha256([]))
        self.assertIsNone(CAPTURE.full_allocation_sha256([
            {"type": "allocation", "data_hex": "00"}
        ]))

    def test_control_analyzer_rejects_changed_canary_outside_cpu_write(self):
        records = synthetic_control_records("CPU_ZERO", 0xA5, 41)
        allocation = next(row for row in records if row["type"] == "allocation")
        data = bytearray.fromhex(str(allocation["data_hex"]))
        data[1083] = 0
        allocation["data_hex"] = data.hex()
        result = CAPTURE.analyze_control("CPU_ZERO", 0xA5, 41, records)
        self.assertEqual(result["result"], "INCONCLUSIVE")
        self.assertTrue(any("full allocation" in issue for issue in result["validation_issues"]))

    def test_flash_tool_enrolls_radio_off_profile_and_psram_memory_domain(self):
        self.assertEqual(
            FLASH.GDMA_PROBE_PROFILES[CAPTURE.MODE],
            (CAPTURE.PROFILE, CAPTURE.CAPABILITY),
        )
        self.assertEqual(
            FLASH.GDMA_PROBE_MEMORY_DOMAINS[CAPTURE.MODE],
            "internal_sram_and_psram_destination",
        )
        commands = FLASH.verification_commands(CAPTURE.MODE)
        self.assertEqual(commands[-1], ("PROBE?", "PROBE "))

    def test_candidate_command_surface_has_no_radio_or_tx_control(self):
        firmware = (PROJECT / "main" / "main.c").read_text(encoding="utf-8")
        self.assertIn("GDMA_EOF_GEOMETRY_1052_TAIL_PREFILL_CONTROLS_V1", firmware)
        self.assertIn('"CONTROL "', firmware)
        self.assertIn('puts("SAFEINFO radio=off', firmware)
        self.assertNotIn('"esp_wifi.h"', firmware)
        self.assertNotIn("esp_wifi_start", firmware)


if __name__ == "__main__":
    unittest.main()
