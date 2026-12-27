import importlib.util
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "specimens" / "s3-psram-probe" / "gdma-eof-geometry-1052-shared-gap-control"


def load_capture_module():
    raw_path = SPECIMEN / "raw_geometry_analysis.py"
    raw_spec = importlib.util.spec_from_file_location("s3_shared_gap_raw_geometry", raw_path)
    assert raw_spec is not None and raw_spec.loader is not None
    raw_module = importlib.util.module_from_spec(raw_spec)
    raw_spec.loader.exec_module(raw_module)

    previous = sys.modules.get("raw_geometry_analysis")
    sys.modules["raw_geometry_analysis"] = raw_module
    try:
        capture_path = SPECIMEN / "capture_gdma_geometry_1052.py"
        capture_spec = importlib.util.spec_from_file_location("s3_shared_gap_capture", capture_path)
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


def load_summarizer_module():
    summary_path = SPECIMEN / "summarize_idf_cache_split.py"
    summary_spec = importlib.util.spec_from_file_location("s3_shared_gap_summary", summary_path)
    assert summary_spec is not None and summary_spec.loader is not None
    summary_module = importlib.util.module_from_spec(summary_spec)
    summary_spec.loader.exec_module(summary_module)
    return summary_module


summary = load_summarizer_module()


def shared_gap_records(burst=32, domain="psram", second_offset=None, gap_hex=None,
                       base="0x3D000000"):
    geometry = "g28-1024-shared-gap"
    lengths = [28, 1024]
    command_id = 41
    payload = capture.source_payload()
    backing = capture.source_backing_buffer(0)
    offset = ((28 + burst - 1) // burst) * burst
    if second_offset is not None:
        offset = second_offset
    gap_bytes = offset - 28
    base_int = int(base, 16)
    second_address = f"0x{base_int + offset:X}"
    memory = "internal_to_psram" if domain == "psram" else "internal_to_internal"
    external = domain == "psram"
    common = {
        "command_id": command_id,
        "geometry_id": geometry,
        "memory_domain": memory,
        "burst_bytes": burst,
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
        "destination_addresses": [base, second_address],
        "destination_allocation_bases": [base, base],
        "destination_allocation_bytes": [1088, 1088],
        "destination_allocated_bytes": lengths,
        "destination_phase_bytes_by_segment": [0, offset % 64],
        "destination_is_external_ram_by_descriptor": [external, external],
        "shared_allocation_used": True,
        "shared_allocation_base": base,
        "shared_allocation_bytes": 1088,
        "shared_second_segment_offset": offset,
        "shared_gap_bytes": gap_bytes,
        "rx_descriptor_lengths": lengths,
        "eof_index": 1,
        "rx_channel_id": 0,
        "tx_buffer_alignment": 4,
        "rx_buffer_alignment": burst if external else 4,
        "access_ext_mem": external,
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
    source_offset = 0
    for index, length in enumerate(lengths):
        segments.append({
            **common,
            "type": "data",
            "segment_index": index,
            "segment_length": length,
            "destination_phase_bytes": 0 if index == 0 else offset % 64,
            "data_hex": payload[source_offset:source_offset + length].hex().upper(),
        })
        source_offset += length
    if gap_hex is None:
        gap_hex = bytes([capture.SENTINEL_BYTE] * gap_bytes).hex().upper()
    gap = {
        **common,
        "type": "gap",
        "bytes": gap_bytes,
        "data_hex": gap_hex,
    }
    complete = {**common, "type": "complete", "eof_mode": "terminal"}
    return [case, result, *segments, gap, complete]


class SharedGapControlTests(unittest.TestCase):
    def test_matrix_has_nine_conditions_per_burst(self):
        self.assertEqual(len(capture.CONDITIONS), 27)
        for burst in capture.BURST_SIZES:
            rows = [condition for condition in capture.CONDITIONS if condition[2] == burst]
            self.assertEqual(len(rows), 9)
            self.assertIn(("g28-1024-shared-gap", "psram", burst, 0), rows)
            self.assertIn(("g28-1024-shared-gap", "sram", burst, 0), rows)

    def test_shared_gap_layout_passes_for_all_bursts_and_memory_domains(self):
        for burst in capture.BURST_SIZES:
            for domain in ("psram", "sram"):
                with self.subTest(burst=burst, domain=domain):
                    result = capture.analyze_case(
                        domain, "g28-1024-shared-gap", burst, 0, 41,
                        shared_gap_records(burst=burst, domain=domain))
                    self.assertEqual(result["result"], "PASS")
                    self.assertEqual(result["validation_issues"], [])
                    self.assertTrue(result["shared_gap"]["canary_intact"])

    def test_wrong_second_segment_offset_is_rejected(self):
        result = capture.analyze_case(
            "psram", "g28-1024-shared-gap", 32, 0, 41,
            shared_gap_records(burst=32, second_offset=64))
        self.assertEqual(result["result"], "INCONCLUSIVE")
        self.assertTrue(any("backing base and offset" in issue
                            for issue in result["validation_issues"]))

    def test_shared_backing_base_must_be_aligned_and_common(self):
        records = shared_gap_records(base="0x3D000004")
        result = capture.analyze_case(
            "psram", "g28-1024-shared-gap", 32, 0, 41, records)
        self.assertEqual(result["result"], "INCONCLUSIVE")
        self.assertTrue(any("not 64-byte aligned" in issue
                            for issue in result["validation_issues"]))

    def test_modified_gap_canary_is_a_target_failure(self):
        records = shared_gap_records(burst=32, gap_hex="00" * 4)
        result = capture.analyze_case(
            "psram", "g28-1024-shared-gap", 32, 0, 41, records)
        self.assertEqual(result["result"], "FAIL")
        self.assertTrue(any("canary changed" in issue
                            for issue in result["validation_issues"]))

    def test_wrong_gap_record_length_is_inconclusive(self):
        records = shared_gap_records(burst=16, gap_hex="A5" * 3)
        result = capture.analyze_case(
            "psram", "g28-1024-shared-gap", 16, 0, 41, records)
        self.assertEqual(result["result"], "INCONCLUSIVE")
        self.assertTrue(any("gap record has an invalid length" in issue
                            for issue in result["validation_issues"]))

    def test_summary_checks_exact_shared_psram_alignment_byte_pattern(self):
        records = shared_gap_records(burst=32, domain="psram")
        payload = capture.source_payload()
        offset = 32
        gap = next(row for row in records if row["type"] == "gap")
        second = next(row for row in records
                      if row["type"] == "data" and row["segment_index"] == 1)
        gap["data_hex"] = payload[28:offset].hex().upper()
        second["data_hex"] = (payload[offset:] + bytes(offset - 28)).hex().upper()
        analyzed = capture.analyze_case(
            "psram", "g28-1024-shared-gap", 32, 0, 41, records)
        pattern = summary.shared_psram_alignment_pattern(analyzed["case"], records)
        self.assertEqual(pattern["gap_equals_payload_bytes_28_to_offset"], True)
        self.assertEqual(pattern["second_segment_equals_payload_suffix_then_zero_padding"], True)
        self.assertEqual(pattern["zero_padding_bytes"], 4)

        second["data_hex"] = (payload[31:] + bytes(offset - 28 + 1)).hex().upper()
        changed = summary.shared_psram_alignment_pattern(analyzed["case"], records)
        self.assertEqual(changed["second_segment_equals_payload_suffix_then_zero_padding"], False)


if __name__ == "__main__":
    unittest.main()
