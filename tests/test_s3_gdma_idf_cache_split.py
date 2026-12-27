import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "specimens" / "s3-psram-probe" / "gdma-eof-geometry-1052-idf-cache-split"
sys.path.insert(0, str(SPECIMEN))

import capture_gdma_geometry_1052 as capture  # noqa: E402
from raw_geometry_analysis import source_backing_buffer, source_payload  # noqa: E402


def idf_split_records() -> list[dict]:
    geometry_id = "idf-cache-split"
    lengths = [1024, 28]
    command_id = 31
    payload = source_payload()
    backing = source_backing_buffer(0)
    common = {
        "command_id": command_id,
        "geometry_id": geometry_id,
        "memory_domain": "internal_to_psram",
        "burst_bytes": 32,
        "destination_phase_bytes": 0,
        "source_phase_bytes": 0,
    }
    case = {
        **common,
        "type": "case",
        "eof_mode": "terminal",
        "source_backing_address": "0x3FC90000",
        "source_address": "0x3FC90000",
        "source_phase_mod64": 0,
        "source_backing_bytes": len(backing),
        "source_backing_hex": backing.hex().upper(),
        "source_internal": True,
        "tx_descriptor_head": "0x3FC91000",
        "rx_descriptor_head": "0x3FC92000",
        "descriptor_lists_internal": True,
        "destination_addresses": ["0x3D000000", "0x3FC80000"],
        "destination_allocation_bases": ["0x3D000000", "0x3FC80000"],
        "destination_allocation_bytes": [1088, 64],
        "destination_allocated_bytes": [1088, 64],
        "destination_phase_bytes_by_segment": [0, 0],
        "destination_is_external_ram_by_descriptor": [True, False],
        "rx_descriptor_lengths": lengths,
        "eof_index": 1,
        "rx_channel_id": 0,
        "tx_buffer_alignment": 4,
        "rx_buffer_alignment": 32,
        "access_ext_mem": True,
        "psram_bytes": 2 * 1024 * 1024,
        "cache_split_helper_used": True,
        "external_cache_line_bytes": 32,
        "split_head_length": 0,
        "split_body_length": 1024,
        "split_tail_length": 28,
        "split_original_address": "0x3D000000",
        "split_stash_address": "0x3FC80000",
        "split_stash_bytes": 64,
        "radio_initialized": False,
    }
    result = {
        **common,
        "type": "result",
        "eof_mode": "terminal",
        "result": "PASS",
        "repetitions_requested": 1,
        "repetitions_completed": 1,
        "bytes_per_transfer": 1052,
        "bytes_accounted_total": 1052,
        "expected_bytes_total": 1052,
        "bytes_matched_total": 1052,
        "bytes_sentinel_total": 0,
        "bytes_other_total": 0,
        "segment_bytes_matched": lengths,
        "segment_bytes_sentinel": [0, 0],
        "segment_bytes_other": [0, 0],
        "rx_descriptor_lengths": lengths,
        "rx_done_callback_total": 2,
        "rx_eof_total": 1,
        "tx_eof_total": 1,
        "rx_error_total": 0,
        "tx_error_total": 0,
        "rx_owner_cpu_mask_first": 3,
        "rx_owner_cpu_mask_last": 3,
        "expected_rx_owner_cpu_mask": 3,
        "rx_owner_cpu_mask_stable": True,
        "tx_owner_cpu": True,
        "rx_engine_idle": True,
        "tx_engine_idle": True,
        "timeout": False,
        "task_elapsed_us": 400,
        "radio_initialized": False,
    }
    segments = []
    offset = 0
    for index, length in enumerate(lengths):
        segments.append({
            **common,
            "type": "data",
            "segment_index": index,
            "segment_length": length,
            "data_hex": payload[offset:offset + length].hex().upper(),
        })
        offset += length
    merged = {
        "type": "merged_data",
        "command_id": command_id,
        "geometry_id": geometry_id,
        "memory_domain": "internal_to_psram",
        "burst_bytes": 32,
        "bytes": len(payload),
        "data_hex": payload.hex().upper(),
    }
    complete = {**common, "type": "complete", "eof_mode": "terminal"}
    return [case, result, *segments, merged, complete]


class IdFCacheSplitTests(unittest.TestCase):
    def test_matrix_has_six_conditions_for_each_burst(self):
        self.assertEqual(len(capture.CONDITIONS), 18)
        for burst in capture.BURST_SIZES:
            self.assertEqual(sum(condition[2] == burst for condition in capture.CONDITIONS), 6)
        self.assertEqual(capture.GEOMETRIES["idf-cache-split"], (1024, 28))

    def test_exact_helper_layout_and_merged_payload_are_accepted(self):
        records = idf_split_records()
        result = capture.analyze_case("psram", "idf-cache-split", 32, 0, 31, records)
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["validation_issues"], [])
        self.assertEqual(result["merged_payload"]["matched_expected_bytes"], 1052)
        self.assertEqual([row["segment_length"] for row in result["raw_data_segments"]], [1024, 28])

    def test_post_merge_corruption_is_not_accepted(self):
        records = idf_split_records()
        merged = next(row for row in records if row["type"] == "merged_data")
        damaged = bytearray.fromhex(merged["data_hex"])
        damaged[1030] ^= 1
        merged["data_hex"] = damaged.hex().upper()
        result = capture.analyze_case("psram", "idf-cache-split", 32, 0, 31, records)
        self.assertEqual(result["result"], "INCONCLUSIVE")
        self.assertTrue(any("post-merge PSRAM payload differs" in issue
                            for issue in result["validation_issues"]))

    def test_missing_post_merge_capture_is_not_accepted(self):
        records = [row for row in idf_split_records() if row["type"] != "merged_data"]
        result = capture.analyze_case("psram", "idf-cache-split", 32, 0, 31, records)
        self.assertEqual(result["result"], "INCONCLUSIVE")
        self.assertTrue(any("post-merge payload record" in issue
                            for issue in result["validation_issues"]))


if __name__ == "__main__":
    unittest.main()
