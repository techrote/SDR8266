import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "specimens" / "s3-psram-probe" / "gdma-eof-geometry-1052-source-phase-sweep"
sys.path.insert(0, str(SPECIMEN))

import capture_gdma_geometry_1052 as capture  # noqa: E402
from raw_geometry_analysis import source_backing_buffer, source_payload  # noqa: E402


def passing_records(source_phase: int = 8) -> list[dict]:
    geometry_id = "g28-1024"
    lengths = [28, 1024]
    command_id = 17
    payload = source_payload()
    backing = source_backing_buffer(source_phase)
    source_base = 0x3FC90000
    source_address = source_base + source_phase
    common = {
        "command_id": command_id,
        "geometry_id": geometry_id,
        "memory_domain": "internal_to_internal",
        "burst_bytes": 32,
        "destination_phase_bytes": 0,
        "source_phase_bytes": source_phase,
    }
    case = {
        **common,
        "type": "case",
        "eof_mode": "terminal",
        "source_backing_address": f"0x{source_base:X}",
        "source_address": f"0x{source_address:X}",
        "source_phase_mod64": source_phase,
        "source_backing_bytes": len(backing),
        "source_backing_hex": backing.hex().upper(),
        "source_internal": True,
        "tx_descriptor_head": "0x3FC91000",
        "rx_descriptor_head": "0x3FC92000",
        "descriptor_lists_internal": True,
        "destination_addresses": ["0x3FC93000", "0x3FC94000"],
        "destination_allocation_bases": ["0x3FC93000", "0x3FC94000"],
        "destination_allocation_bytes": [4096, 4096],
        "destination_allocated_bytes": [4096, 4096],
        "destination_phase_bytes_by_segment": [0, 0],
        "destination_is_external_ram_by_descriptor": [False, False],
        "rx_descriptor_lengths": lengths,
        "eof_index": 1,
        "rx_channel_id": 0,
        "tx_buffer_alignment": 1,
        "rx_buffer_alignment": 4,
        "access_ext_mem": False,
        "psram_bytes": 2 * 1024 * 1024,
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
        "task_elapsed_us": 500,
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
    complete = {**common, "type": "complete", "eof_mode": "terminal"}
    return [case, result, *segments, complete]


class SourcePhaseSweepTests(unittest.TestCase):
    def test_preregistered_matrix_has_four_sampled_phases_per_burst(self):
        self.assertEqual(capture.SOURCE_PHASES_BY_BURST, {
            16: (0, 4, 8, 12), 32: (0, 8, 16, 24), 64: (0, 16, 32, 48),
        })
        self.assertEqual(len(capture.CONDITIONS), 120)
        for _, _, burst, phase in capture.CONDITIONS:
            self.assertIn(phase, capture.SOURCE_PHASES_BY_BURST[burst])

    def test_full_backing_region_keeps_logical_payload_identical_at_each_phase(self):
        payload = source_payload()
        for phase in (0, 4, 8, 12, 16, 24, 32, 48):
            backing = source_backing_buffer(phase)
            self.assertEqual(len(backing), 4096)
            self.assertEqual(backing[phase:phase + len(payload)], payload)

    def test_valid_raw_copy_is_accepted_with_source_phase_and_destination_zero(self):
        records = passing_records(8)
        result = capture.analyze_case("sram", "g28-1024", 32, 8, 17, records)
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["source_phase_bytes"], 8)
        self.assertEqual(result["destination_phase_bytes"], 0)
        self.assertEqual(result["source_backing_region"]["bytes"], 4096)
        self.assertEqual(result["source_backing_region"]["payload_offset"], 8)
        self.assertEqual(result["validation_issues"], [])

    def test_source_pointer_phase_mismatch_is_not_a_pass(self):
        records = passing_records(8)
        records[0]["source_address"] = "0x3FC90004"
        result = capture.analyze_case("sram", "g28-1024", 32, 8, 17, records)
        self.assertEqual(result["result"], "INCONCLUSIVE")
        self.assertTrue(any("source pointer" in issue for issue in result["validation_issues"]))

    def test_corrupt_full_backing_record_is_not_accepted(self):
        records = passing_records(8)
        damaged = bytearray.fromhex(records[0]["source_backing_hex"])
        damaged[2000] ^= 1
        records[0]["source_backing_hex"] = damaged.hex().upper()
        result = capture.analyze_case("sram", "g28-1024", 32, 8, 17, records)
        self.assertEqual(result["result"], "INCONCLUSIVE")
        self.assertTrue(any("backing-region bytes differ" in issue
                            for issue in result["validation_issues"]))


if __name__ == "__main__":
    unittest.main()
