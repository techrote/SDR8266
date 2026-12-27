import importlib.util
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "specimens" / "s3-psram-probe" / "gdma-eof-geometry-1052-idf-cache-split-tail-control"


def load_capture_module():
    raw_path = SPECIMEN / "raw_geometry_analysis.py"
    raw_spec = importlib.util.spec_from_file_location("s3_tail_control_raw_geometry", raw_path)
    assert raw_spec is not None and raw_spec.loader is not None
    raw_module = importlib.util.module_from_spec(raw_spec)
    raw_spec.loader.exec_module(raw_module)

    previous = sys.modules.get("raw_geometry_analysis")
    sys.modules["raw_geometry_analysis"] = raw_module
    try:
        capture_path = SPECIMEN / "capture_gdma_geometry_1052.py"
        capture_spec = importlib.util.spec_from_file_location("s3_tail_control_capture", capture_path)
        assert capture_spec is not None and capture_spec.loader is not None
        capture_module = importlib.util.module_from_spec(capture_spec)
        capture_spec.loader.exec_module(capture_module)
        return capture_module
    finally:
        if previous is None:
            sys.modules.pop("raw_geometry_analysis", None)
        else:
            sys.modules["raw_geometry_analysis"] = previous


capture = load_capture_module()


def raw_psram_tail_records(destination_second="0x3D000400", allocation_bases=None):
    geometry_id = "raw-psram-1024-28"
    lengths = [1024, 28]
    command_id = 41
    payload = capture.source_payload()
    backing = capture.source_backing_buffer(0)
    common = {
        "command_id": command_id,
        "geometry_id": geometry_id,
        "memory_domain": "internal_to_psram",
        "burst_bytes": 32,
        "destination_phase_bytes": 0,
        "source_phase_bytes": 0,
    }
    bases = allocation_bases or ["0x3D000000", destination_second]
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
        "destination_addresses": ["0x3D000000", destination_second],
        "destination_allocation_bases": bases,
        "destination_allocation_bytes": [1024, 64],
        "destination_allocated_bytes": [1024, 64],
        "destination_phase_bytes_by_segment": [0, 0],
        "destination_is_external_ram_by_descriptor": [True, True],
        "rx_descriptor_lengths": lengths,
        "eof_index": 1,
        "rx_channel_id": 0,
        "tx_buffer_alignment": 4,
        "rx_buffer_alignment": 32,
        "access_ext_mem": True,
        "psram_bytes": 2 * 1024 * 1024,
        "cache_split_helper_used": False,
        "external_cache_line_bytes": 32,
        "split_head_length": 0,
        "split_body_length": 0,
        "split_tail_length": 0,
        "split_original_address": "0x0",
        "split_stash_address": "0x0",
        "split_stash_bytes": 0,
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
    complete = {**common, "type": "complete", "eof_mode": "terminal"}
    return [case, result, *segments, complete]


class IdFCacheSplitTailControlTests(unittest.TestCase):
    def test_matrix_has_seven_conditions_for_each_burst(self):
        self.assertEqual(len(capture.CONDITIONS), 21)
        for burst in capture.BURST_SIZES:
            rows = [condition for condition in capture.CONDITIONS if condition[2] == burst]
            self.assertEqual(len(rows), 7)
            self.assertIn(("idf-cache-split", "psram", burst, 0), rows)
            self.assertIn(("raw-psram-1024-28", "psram", burst, 0), rows)
        self.assertEqual(capture.GEOMETRIES["raw-psram-1024-28"], (1024, 28))

    def test_contiguous_all_psram_tail_control_is_accepted(self):
        result = capture.analyze_case(
            "psram", "raw-psram-1024-28", 32, 0, 41, raw_psram_tail_records())
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["validation_issues"], [])
        self.assertEqual([row["matched_expected_bytes"] for row in result["raw_data_segments"]],
                         [1024, 28])

    def test_noncontiguous_second_segment_is_rejected(self):
        result = capture.analyze_case(
            "psram", "raw-psram-1024-28", 32, 0, 41,
            raw_psram_tail_records(destination_second="0x3D000440"))
        self.assertEqual(result["result"], "INCONCLUSIVE")
        self.assertTrue(any("not contiguous at offset 1024" in issue
                            for issue in result["validation_issues"]))

    def test_descriptor_base_mismatch_is_rejected(self):
        result = capture.analyze_case(
            "psram", "raw-psram-1024-28", 32, 0, 41,
            raw_psram_tail_records(allocation_bases=["0x3D000000", "0x3D000440"]))
        self.assertEqual(result["result"], "INCONCLUSIVE")
        self.assertTrue(any("allocation bases do not match descriptor starts" in issue
                            for issue in result["validation_issues"]))


if __name__ == "__main__":
    unittest.main()
