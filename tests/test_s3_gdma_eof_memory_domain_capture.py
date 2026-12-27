import importlib.util
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = (ROOT / "specimens" / "s3-psram-probe" / "gdma-eof-memory-domain" /
          "capture_gdma_eof_memory_domain.py")
SPEC = importlib.util.spec_from_file_location("s3_gdma_eof_memory_domain_capture", SCRIPT)
CAPTURE = importlib.util.module_from_spec(SPEC)
assert SPEC is not None and SPEC.loader is not None
SPEC.loader.exec_module(CAPTURE)


def records_for(domain="sram", eof="nonfinal", partial_tail=False):
    psram = domain == "psram"
    domain_name = "internal_to_psram" if psram else "internal_to_internal"
    eof_index = 2 if eof == "final" else 1
    destinations = ([f"0x{0x3F800000 + index * 0x1000:08X}" for index in range(3)]
                    if psram else
                    [f"0x{0x3FC90000 + index * 0x1000:08X}" for index in range(3)])
    matched = [4, 1024, 0] if partial_tail else [4, 1024, 24]
    sentinel = [0, 0, 24] if partial_tail else [0, 0, 0]
    owner_mask = 3 if partial_tail else 7
    case = {
        "type": "case", "memory_domain": domain_name, "eof_mode": eof,
        "source_address": "0x3FC80000", "source_internal": True,
        "tx_descriptor_head": "0x3FC81000", "rx_descriptor_head": "0x3FC82000",
        "descriptor_lists_internal": True,
        "destination_addresses": destinations,
        "destination_is_external_ram": [psram] * 3,
        "rx_descriptor_lengths": [4, 1024, 24], "eof_index": eof_index,
        "rx_channel_id": 2, "tx_buffer_alignment": 4, "rx_buffer_alignment": 4,
        "access_ext_mem": psram, "psram_bytes": 8388608,
        "radio_initialized": False,
    }
    result = {
        "type": "result", "memory_domain": domain_name, "eof_mode": eof,
        "result": "PASS", "repetitions_requested": 1, "repetitions_completed": 1,
        "bytes_per_transfer": 1052, "bytes_accounted_total": 1052,
        "bytes_matched_total": sum(matched), "bytes_sentinel_total": sum(sentinel),
        "bytes_other_total": 0,
        "expected_bytes_total": 1052, "rx_descriptor_lengths": [4, 1024, 24],
        "segment_bytes_matched": matched,
        "segment_bytes_sentinel": sentinel,
        "segment_bytes_other": [0, 0, 0],
        "rx_done_callback_total": 2,
        "rx_eof_total": 1, "tx_eof_total": 1, "rx_error_total": 0,
        "tx_error_total": 0,
        "rx_owner_cpu_mask_first": owner_mask, "rx_owner_cpu_mask_last": owner_mask,
        "rx_owner_cpu_mask_stable": True,
        "tx_owner_cpu": True, "rx_engine_idle": True, "tx_engine_idle": True,
        "timeout": False,
        "task_elapsed_us_per_transfer": {
            "count": 1, "min": 3, "median_lower": 3,
            "p95_nearest_rank": 3, "max": 3,
        },
        "radio_initialized": False,
    }
    complete = {"type": "complete", "memory_domain": domain_name, "eof_mode": eof}
    return [case, result, complete]


class GdmaEofMemoryDomainCaptureTests(unittest.TestCase):
    def test_internal_and_psram_cells_validate(self):
        for domain in ("sram", "psram"):
            for eof in ("nonfinal", "final"):
                with self.subTest(domain=domain, eof=eof):
                    analyzed = CAPTURE.analyze_case(domain, eof, records_for(domain, eof))
                    self.assertEqual(analyzed["result"], "PASS")
                    self.assertEqual(analyzed["validation_issues"], [])

    def test_wrong_destination_domain_is_rejected(self):
        records = records_for("psram", "nonfinal")
        records[0]["destination_is_external_ram"] = [False, False, False]
        analyzed = CAPTURE.analyze_case("psram", "nonfinal", records)
        self.assertEqual(analyzed["result"], "INCONCLUSIVE")
        self.assertTrue(any("destination address classes" in issue
                            for issue in analyzed["validation_issues"]))

    def test_firmware_must_affirm_both_engines_idle(self):
        records = records_for("sram", "final")
        records[1]["tx_engine_idle"] = False
        analyzed = CAPTURE.analyze_case("sram", "final", records)
        self.assertEqual(analyzed["result"], "INCONCLUSIVE")
        self.assertIn("tx_engine_idle was not true", analyzed["validation_issues"])

    def test_partial_eof_transfer_is_accounted_without_claiming_missing_tail(self):
        analyzed = CAPTURE.analyze_case("psram", "nonfinal",
                                        records_for("psram", "nonfinal", partial_tail=True))
        self.assertEqual(analyzed["result"], "PASS")
        record = analyzed["result_record"]
        self.assertEqual(record["bytes_matched_total"], 1028)
        self.assertEqual(record["bytes_sentinel_total"], 24)
        self.assertEqual(record["rx_owner_cpu_mask_last"], 3)

    def test_explicit_target_timeout_remains_a_failure_after_host_timeout(self):
        analyzed = CAPTURE.analyze_case("psram", "nonfinal", [
            {"type": "result", "memory_domain": "internal_to_psram",
             "eof_mode": "nonfinal", "result": "TIMEOUT"},
            {"type": "host_timeout", "command": "RUN PSRAM NONFINAL"},
        ])
        self.assertEqual(analyzed["result"], "FAIL")
        self.assertEqual(analyzed["target_result"], "TIMEOUT")

    def test_command_rejection_is_not_a_trial(self):
        analyzed = CAPTURE.analyze_case("sram", "nonfinal", [
            {"type": "protocol_rejected", "detail": "ERR unsupported_command"},
        ])
        self.assertEqual(analyzed["result"], "NOT-RUN")


if __name__ == "__main__":
    unittest.main()
