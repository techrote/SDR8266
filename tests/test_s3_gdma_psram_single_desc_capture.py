import importlib.util
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = (ROOT / "specimens" / "s3-psram-probe" / "gdma-eof-memory-domain" /
          "capture_gdma_psram_single_desc.py")
SPEC = importlib.util.spec_from_file_location("s3_gdma_psram_single_desc_capture", SCRIPT)
CAPTURE = importlib.util.module_from_spec(SPEC)
assert SPEC is not None and SPEC.loader is not None
SPEC.loader.exec_module(CAPTURE)


def records_for(domain="sram", burst=16):
    psram = domain == "psram"
    memory_domain = "internal_to_psram" if psram else "internal_to_internal"
    case = {
        "type": "case", "memory_domain": memory_domain, "eof_mode": "final",
        "source_address": "0x3FC80000", "source_internal": True,
        "tx_descriptor_head": "0x3FC81000", "rx_descriptor_head": "0x3FC82000",
        "descriptor_lists_internal": True,
        "destination_address": "0x3F800000" if psram else "0x3FC90000",
        "destination_is_external_ram": psram,
        "rx_descriptor_lengths": [1024], "eof_index": 0,
        "rx_channel_id": 2, "burst_bytes": burst,
        "tx_buffer_alignment": 4, "rx_buffer_alignment": 4,
        "access_ext_mem": psram, "psram_bytes": 8 * 1024 * 1024,
        "radio_initialized": False,
    }
    result = {
        "type": "result", "memory_domain": memory_domain, "eof_mode": "final",
        "result": "PASS", "repetitions_requested": 1, "repetitions_completed": 1,
        "bytes_per_transfer": 1024, "burst_bytes": burst,
        "bytes_accounted_total": 1024, "expected_bytes_total": 1024,
        "bytes_matched_total": 1024, "bytes_sentinel_total": 0,
        "bytes_other_total": 0, "segment_bytes_matched": [1024],
        "segment_bytes_sentinel": [0], "segment_bytes_other": [0],
        "rx_done_callback_total": 1, "rx_eof_total": 1, "tx_eof_total": 1,
        "rx_error_total": 0, "tx_error_total": 0,
        "rx_owner_cpu_mask_first": 1, "rx_owner_cpu_mask_last": 1,
        "rx_owner_cpu_mask_stable": True, "tx_owner_cpu": True,
        "rx_engine_idle": True, "tx_engine_idle": True,
        "timeout": False, "radio_initialized": False,
        "task_elapsed_us_per_transfer": {
            "count": 1, "min": 6, "median_lower": 6,
            "p95_nearest_rank": 6, "max": 6,
        },
    }
    complete = {"type": "complete", "memory_domain": memory_domain,
                "eof_mode": "final", "burst_bytes": burst}
    return [case, result, complete]


class GdmaPsramSingleDescriptorCaptureTests(unittest.TestCase):
    def test_sram_and_psram_cells_validate_at_each_burst(self):
        self.assertEqual(CAPTURE.BURST_SIZES, (16, 32, 64))
        for domain in ("sram", "psram"):
            for burst in CAPTURE.BURST_SIZES:
                with self.subTest(domain=domain, burst=burst):
                    result = CAPTURE.analyze_case(domain, burst, records_for(domain, burst))
                    self.assertEqual(result["result"], "PASS")
                    self.assertEqual(result["validation_issues"], [])

    def test_wrong_destination_domain_is_inconclusive(self):
        records = records_for("psram", 32)
        records[0]["destination_is_external_ram"] = False
        result = CAPTURE.analyze_case("psram", 32, records)
        self.assertEqual(result["result"], "INCONCLUSIVE")
        self.assertTrue(any("destination address class" in issue
                            for issue in result["validation_issues"]))

    def test_psram_data_corruption_is_a_failure(self):
        records = records_for("psram", 64)
        records[1].update({
            "result": "FAIL", "bytes_matched_total": 4,
            "bytes_other_total": 1020, "segment_bytes_matched": [4],
            "segment_bytes_other": [1020],
        })
        result = CAPTURE.analyze_case("psram", 64, records)
        self.assertEqual(result["result"], "FAIL")
        self.assertTrue(any("bytes_matched_total" in issue
                            for issue in result["validation_issues"]))

    def test_missing_engine_idle_evidence_is_inconclusive(self):
        records = records_for("sram", 16)
        records[1]["rx_engine_idle"] = False
        result = CAPTURE.analyze_case("sram", 16, records)
        self.assertEqual(result["result"], "INCONCLUSIVE")
        self.assertIn("rx_engine_idle was not true", result["validation_issues"])

    def test_host_timeout_without_target_result_is_inconclusive(self):
        result = CAPTURE.analyze_case("psram", 16, [{
            "type": "host_timeout", "command": "RUN PSRAM 16",
        }])
        self.assertEqual(result["result"], "INCONCLUSIVE")

    def test_firmware_command_rejection_is_not_run(self):
        result = CAPTURE.analyze_case("sram", 16, [{
            "type": "protocol_rejected", "command": "RUN SRAM 16",
        }])
        self.assertEqual(result["result"], "NOT-RUN")

    def test_correlated_target_setup_error_is_a_failure(self):
        result = CAPTURE.analyze_case("sram", 16, [
            {"type": "error", "where": "rx_alignment_constraints", "error": 258,
             "error_name": "ESP_ERR_INVALID_ARG",
             "memory_domain": "internal_to_internal", "burst_bytes": 16},
            {"type": "complete", "memory_domain": "internal_to_internal",
             "eof_mode": "final", "burst_bytes": 16},
        ])
        self.assertEqual(result["result"], "FAIL")
        self.assertEqual(result["target_error"]["where"], "rx_alignment_constraints")

    def test_case_capture_consumes_error_through_correlated_completion(self):
        class FakePort:
            def __init__(self):
                self.lines = [
                    b'DMPROBE {"type":"error","where":"allocate_rx_channel",'
                    b'"error":258,"error_name":"ESP_ERR_INVALID_ARG",'
                    b'"memory_domain":"internal_to_internal","burst_bytes":16,'
                    b'"radio_initialized":false}\r\n',
                    b'DMPROBE {"type":"complete","memory_domain":"internal_to_internal",'
                    b'"eof_mode":"final","burst_bytes":16}\r\n',
                ]

            def write(self, _payload):
                return len(_payload)

            def flush(self):
                pass

            def readline(self):
                return self.lines.pop(0) if self.lines else b""

        records = CAPTURE.capture_case(FakePort(), "sram", 16)
        self.assertEqual([row["type"] for row in records], ["error", "complete"])


if __name__ == "__main__":
    unittest.main()
