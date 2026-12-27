import importlib.util
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = (ROOT / "specimens" / "s3-psram-probe" / "gdma-eof-geometry-1052-cut32" /
          "capture_gdma_geometry_1052.py")
SPEC = importlib.util.spec_from_file_location("s3_gdma_geometry_1052_cut32_capture", SCRIPT)
CAPTURE = importlib.util.module_from_spec(SPEC)
assert SPEC is not None and SPEC.loader is not None
SPEC.loader.exec_module(CAPTURE)


def records_for(geometry_id="g1052", domain="sram", command_id=1):
    lengths = list(CAPTURE.GEOMETRIES[geometry_id])
    psram = domain == "psram"
    memory_domain = "internal_to_psram" if psram else "internal_to_internal"
    mask = (1 << len(lengths)) - 1
    case = {
        "type": "case", "command_id": command_id, "geometry_id": geometry_id,
        "memory_domain": memory_domain, "eof_mode": "terminal",
        "source_address": "0x3FC80000", "source_internal": True,
        "tx_descriptor_head": "0x3FC81000", "rx_descriptor_head": "0x3FC82000",
        "descriptor_lists_internal": True,
        "destination_addresses": [f"0x{(0x3F800000 if psram else 0x3FC90000) + i * 0x1000:X}"
                                  for i in range(len(lengths))],
        "destination_allocated_bytes": [((length + 63) & ~63) if psram else 4096
                                        for length in lengths],
        "destination_is_external_ram_by_descriptor": [psram] * len(lengths),
        "rx_descriptor_lengths": lengths, "eof_index": len(lengths) - 1,
        "rx_channel_id": 2, "burst_bytes": CAPTURE.BURST_BYTES,
        "tx_buffer_alignment": 4, "rx_buffer_alignment": 4,
        "access_ext_mem": psram, "psram_bytes": 8 * 1024 * 1024,
        "radio_initialized": False,
    }
    result = {
        "type": "result", "command_id": command_id, "geometry_id": geometry_id,
        "memory_domain": memory_domain, "eof_mode": "terminal", "result": "PASS",
        "repetitions_requested": 1, "repetitions_completed": 1,
        "bytes_per_transfer": CAPTURE.TRANSFER_BYTES, "burst_bytes": CAPTURE.BURST_BYTES,
        "bytes_accounted_total": CAPTURE.TRANSFER_BYTES,
        "expected_bytes_total": CAPTURE.TRANSFER_BYTES,
        "bytes_matched_total": CAPTURE.TRANSFER_BYTES,
        "bytes_sentinel_total": 0, "bytes_other_total": 0,
        "segment_bytes_matched": lengths,
        "segment_bytes_sentinel": [0] * len(lengths),
        "segment_bytes_other": [0] * len(lengths),
        "rx_descriptor_lengths": lengths,
        "rx_done_callback_total": len(lengths), "rx_eof_total": 1, "tx_eof_total": 1,
        "rx_error_total": 0, "tx_error_total": 0,
        "rx_owner_cpu_mask_first": mask, "rx_owner_cpu_mask_last": mask,
        "expected_rx_owner_cpu_mask": mask, "rx_owner_cpu_mask_stable": True,
        "owner_mask_confirmation_delay_ticks": 1,
        "tx_owner_cpu": True, "rx_engine_idle": True, "tx_engine_idle": True,
        "timeout": False, "task_elapsed_us": 8, "radio_initialized": False,
    }
    complete = {
        "type": "complete", "command_id": command_id, "geometry_id": geometry_id,
        "memory_domain": memory_domain, "eof_mode": "terminal",
        "burst_bytes": CAPTURE.BURST_BYTES,
    }
    source = CAPTURE.source_payload()
    raw_records = []
    offset = 0
    for segment_index, length in enumerate(lengths):
        raw_records.append({
            "type": "data", "command_id": command_id, "geometry_id": geometry_id,
            "memory_domain": memory_domain, "segment_index": segment_index,
            "segment_length": length, "data_hex": source[offset:offset + length].hex().upper(),
        })
        offset += length
    return [case, result, *raw_records, complete]


class GdmaGeometry1052Cut32CaptureTests(unittest.TestCase):
    def test_all_descriptor_partitions_validate_in_both_memory_domains(self):
        self.assertEqual(len(CAPTURE.CONDITIONS), 12)
        for geometry_id in CAPTURE.GEOMETRIES:
            for domain in ("sram", "psram"):
                with self.subTest(geometry=geometry_id, domain=domain):
                    result = CAPTURE.analyze_case(domain, geometry_id, 19,
                                                  records_for(geometry_id, domain, 19))
                    self.assertEqual(result["result"], "PASS")
                    self.assertEqual(result["validation_issues"], [])

    def test_per_segment_corruption_is_a_failure(self):
        records = records_for("g4-28-1020", "psram", 3)
        records[1].update({
            "result": "FAIL", "bytes_matched_total": 1051, "bytes_other_total": 1,
            "segment_bytes_matched": [4, 28, 1019],
            "segment_bytes_other": [0, 0, 1],
        })
        result = CAPTURE.analyze_case("psram", "g4-28-1020", 3, records)
        self.assertEqual(result["result"], "FAIL")
        self.assertTrue(any("segment_bytes_matched" in issue
                            for issue in result["validation_issues"]))

    def test_incomplete_descriptor_ownership_is_inconclusive(self):
        records = records_for("g4-1048", "sram", 4)
        records[1]["rx_owner_cpu_mask_last"] = 1
        result = CAPTURE.analyze_case("sram", "g4-1048", 4, records)
        self.assertEqual(result["result"], "INCONCLUSIVE")

    def test_command_identifier_mismatch_is_inconclusive(self):
        records = records_for("g28-1024", "psram", 5)
        records[2]["command_id"] = 4
        result = CAPTURE.analyze_case("psram", "g28-1024", 5, records)
        self.assertEqual(result["result"], "INCONCLUSIVE")
        self.assertTrue(any("command_id" in issue for issue in result["validation_issues"]))

    def test_correlated_error_is_consumed_through_matching_completion(self):
        records = [
            {"type": "error", "where": "rx_alignment_constraints", "error": 258,
             "memory_domain": "internal_to_internal", "geometry_id": "g1052",
             "command_id": 6, "burst_bytes": 32},
            {"type": "complete", "memory_domain": "internal_to_internal",
             "geometry_id": "g1052", "command_id": 6,
             "eof_mode": "terminal", "burst_bytes": 32},
        ]
        analyzed = CAPTURE.analyze_case("sram", "g1052", 6, records)
        self.assertEqual(analyzed["result"], "FAIL")

    def test_capture_ignores_unmatched_completion_until_request_id_arrives(self):
        class FakePort:
            def __init__(self):
                self.lines = [
                    b'DMPROBE {"type":"complete","memory_domain":"internal_to_internal",'
                    b'"geometry_id":"g1052","command_id":7,"eof_mode":"terminal",'
                    b'"burst_bytes":32}\r\n',
                    b'DMPROBE {"type":"complete","memory_domain":"internal_to_internal",'
                    b'"geometry_id":"g1052","command_id":8,"eof_mode":"terminal",'
                    b'"burst_bytes":32}\r\n',
                ]

            def write(self, _payload):
                return len(_payload)

            def flush(self):
                pass

            def readline(self):
                return self.lines.pop(0) if self.lines else b""

        records = CAPTURE.capture_case(FakePort(), "sram", "g1052", 8)
        self.assertEqual([row.get("command_id") for row in records], [7, 8])
        self.assertNotIn("host_timeout", [row["type"] for row in records])


if __name__ == "__main__":
    unittest.main()
