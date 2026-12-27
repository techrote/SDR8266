from __future__ import annotations

from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "specimens" / "s3-psram-probe" / "gdma-eof-geometry-1052-tail-prefill-crossover"
sys.path.insert(0, str(PROJECT))
sys.path.insert(0, str(ROOT / "specimens" / "s3-spool" / "tools"))

import capture_prefill_crossover as CAPTURE
import flash_s3_app as FLASH
from raw_geometry_analysis import source_backing_buffer


def synthetic_records(extension: int, fill_byte: int, command_id: int,
                      corrupt_allocation: bool = False) -> list[dict[str, object]]:
    source = source_backing_buffer()
    marker = source[CAPTURE.MARKER_OFFSET:CAPTURE.MARKER_OFFSET + CAPTURE.MARKER_LENGTH]
    first = bytes((index * 7) & 0xFF for index in range(CAPTURE.RX_LENGTHS[0]))
    gap = bytes([0xCC]) * 31
    second = bytearray([fill_byte]) * CAPTURE.RX_LENGTHS[1]
    second[CAPTURE.MARKER_DESTINATION_OFFSET:] = (
        marker[:extension] + bytes([fill_byte]) * (CAPTURE.MARKER_LENGTH - extension)
    )
    allocation = bytearray([fill_byte]) * CAPTURE.DESTINATION_ALLOCATION_BYTES
    allocation[:33] = first
    allocation[33:64] = gap
    allocation[64:1083] = second
    if corrupt_allocation:
        allocation[64] ^= 0x01

    common: dict[str, object] = {
        "command_id": command_id,
        "geometry_id": CAPTURE.GEOMETRY_ID,
        "memory_domain": "internal_to_psram",
        "tx_extension_bytes": extension,
    }
    return [
        {
            **common,
            "type": "case",
            "tx_descriptor_length_bytes": CAPTURE.TRANSFER_BYTES + extension,
            "radio_initialized": False,
            "source_backing_hex": source.hex(),
        },
        {
            **common,
            "type": "result",
            "bytes_per_transfer": CAPTURE.TRANSFER_BYTES,
            "radio_initialized": False,
            "result": "FAIL",
        },
        {
            **common,
            "type": "complete",
            "tx_descriptor_length_bytes": CAPTURE.TRANSFER_BYTES + extension,
        },
        {
            **common,
            "type": "data",
            "segment_index": 0,
            "data_hex": first.hex(),
        },
        {
            **common,
            "type": "data",
            "segment_index": 1,
            "data_hex": bytes(second).hex(),
        },
        {
            **common,
            "type": "gap",
            "data_hex": gap.hex(),
        },
        {
            **common,
            "type": "allocation",
            "bytes": CAPTURE.DESTINATION_ALLOCATION_BYTES,
            "destination_prefill_byte": fill_byte,
            "data_hex": bytes(allocation).hex(),
        },
    ]


class TailPrefillCrossoverTests(unittest.TestCase):
    def test_condition_matrix_is_the_eight_extension_and_canary_pairs(self):
        expected = {(extension, fill) for extension in (0, 4, 5, 31)
                    for fill in (0xA5, 0x5A)}
        observed = {(row["tx_extension_bytes"], row["destination_prefill_byte"])
                    for row in CAPTURE.CONDITION_MATRIX}
        self.assertEqual(observed, expected)
        self.assertEqual(len(CAPTURE.CONDITION_MATRIX), 8)
        for repeat in range(3):
            order = CAPTURE.ordered_conditions(repeat)
            self.assertEqual(set(order), expected)
            self.assertEqual(len(order), 8)

    def test_descriptor_length_and_shared_geometry_are_fixed(self):
        self.assertEqual(CAPTURE.RX_LENGTHS, (33, 1019))
        self.assertEqual(CAPTURE.TRANSFER_BYTES, 1052)
        self.assertEqual(CAPTURE.DESTINATION_OFFSET, 64)
        self.assertEqual(CAPTURE.DESTINATION_ALLOCATION_BYTES, 1152)
        self.assertEqual(
            [row["tx_descriptor_length_bytes"] for row in CAPTURE.CONDITION_MATRIX
             if row["tx_extension_bytes"] == 5],
            [1057, 1057],
        )

    def test_analyzer_measures_suffix_against_changed_prefill(self):
        extension, fill_byte, command_id = 5, 0x5A, 17
        result = CAPTURE.analyze_run(
            extension, fill_byte, command_id,
            synthetic_records(extension, fill_byte, command_id),
        )
        self.assertEqual(result["validation_issues"], [])
        self.assertEqual(result["result"], "FAIL")
        self.assertEqual(result["target_result"], "FAIL")
        self.assertEqual(result["exact_marker_prefix_bytes"], extension)
        self.assertEqual(result["suffix_prefill_bytes"], CAPTURE.MARKER_LENGTH - extension)
        self.assertEqual(result["allocation_tail_prefill_bytes"], 1152 - 1083)

    def test_zero_extension_and_full_extension_boundaries(self):
        for extension in (0, 31):
            with self.subTest(extension=extension):
                result = CAPTURE.analyze_run(
                    extension, 0xA5, 18 + extension,
                    synthetic_records(extension, 0xA5, 18 + extension),
                )
                self.assertEqual(result["validation_issues"], [])
                self.assertEqual(result["exact_marker_prefix_bytes"], extension)
                self.assertEqual(result["suffix_prefill_bytes"], 31 - extension)

    def test_inconsistent_full_allocation_is_inconclusive(self):
        extension, fill_byte, command_id = 4, 0xA5, 23
        result = CAPTURE.analyze_run(
            extension, fill_byte, command_id,
            synthetic_records(extension, fill_byte, command_id, corrupt_allocation=True),
        )
        self.assertEqual(result["target_result"], "FAIL")
        self.assertEqual(result["result"], "INCONCLUSIVE")
        self.assertTrue(any("allocation bytes 64:1083" in issue
                            for issue in result["validation_issues"]))

    def test_flash_tool_binds_candidate_profile_and_psram_capability(self):
        self.assertEqual(
            FLASH.GDMA_PROBE_PROFILES[CAPTURE.MODE],
            (CAPTURE.PROFILE, CAPTURE.CAPABILITY),
        )
        self.assertEqual(
            FLASH.GDMA_PROBE_MEMORY_DOMAINS[CAPTURE.MODE],
            "internal_sram_and_psram_destination",
        )

    def test_candidate_firmware_keeps_radio_off_and_emits_full_allocation(self):
        firmware = (PROJECT / "main" / "main.c").read_text(encoding="utf-8")
        self.assertIn(r'\"radio_initialized\":false', firmware)
        self.assertIn("print_shared_allocation(memory_domain, command_id)", firmware)
        self.assertIn("active_prefill_byte", firmware)
        self.assertIn("destination_prefill_byte", firmware)


if __name__ == "__main__":
    unittest.main()
