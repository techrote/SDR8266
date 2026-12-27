import importlib.util
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = (ROOT / "specimens" / "s3-psram-probe" /
            "gdma-eof-geometry-1052-phase-sweep")


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    spec.loader.exec_module(module)
    return module


CAPTURE = load_module("s3_gdma_phase_sweep_capture", SPECIMEN / "capture_gdma_geometry_1052.py")
SUMMARY = load_module("s3_gdma_phase_sweep_summary", SPECIMEN / "summarize_gdma_geometry_1052.py")


def records_for(geometry_id="g28-1024", domain="psram", burst_bytes=32,
                phase_bytes=32, command_id=9):
    lengths = list(CAPTURE.GEOMETRIES[geometry_id])
    is_psram = domain == "psram"
    memory_domain = "internal_to_psram" if is_psram else "internal_to_internal"
    owner_mask = (1 << len(lengths)) - 1
    base = 0x3F800000 if is_psram else 0x3FC90000
    bases = [base + index * 0x1000 for index in range(len(lengths))]
    allocations = [((length + phase_bytes + 63) & ~63) if is_psram else 4096
                   for length in lengths]
    visible_sizes = [size - phase_bytes for size in allocations]
    case = {
        "type": "case", "command_id": command_id, "geometry_id": geometry_id,
        "memory_domain": memory_domain, "eof_mode": "terminal",
        "source_address": "0x3FC80000", "source_internal": True,
        "tx_descriptor_head": "0x3FC81000", "rx_descriptor_head": "0x3FC82000",
        "descriptor_lists_internal": True,
        "destination_addresses": [f"0x{address + phase_bytes:X}" for address in bases],
        "destination_allocation_bases": [f"0x{address:X}" for address in bases],
        "destination_allocation_bytes": allocations,
        "destination_allocated_bytes": visible_sizes,
        "destination_phase_bytes": phase_bytes,
        "destination_phase_bytes_by_segment": [phase_bytes] * len(lengths),
        "destination_is_external_ram_by_descriptor": [is_psram] * len(lengths),
        "rx_descriptor_lengths": lengths, "eof_index": len(lengths) - 1,
        "rx_channel_id": 2, "burst_bytes": burst_bytes,
        "tx_buffer_alignment": 4, "rx_buffer_alignment": burst_bytes if is_psram else 4,
        "access_ext_mem": is_psram, "psram_bytes": 2 * 1024 * 1024,
        "radio_initialized": False,
    }
    result = {
        "type": "result", "command_id": command_id, "geometry_id": geometry_id,
        "memory_domain": memory_domain, "eof_mode": "terminal",
        "destination_phase_bytes": phase_bytes, "result": "PASS",
        "repetitions_requested": 1, "repetitions_completed": 1,
        "bytes_per_transfer": CAPTURE.TRANSFER_BYTES, "burst_bytes": burst_bytes,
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
        "rx_owner_cpu_mask_first": owner_mask, "rx_owner_cpu_mask_last": owner_mask,
        "expected_rx_owner_cpu_mask": owner_mask, "rx_owner_cpu_mask_stable": True,
        "owner_mask_confirmation_delay_ticks": 1,
        "tx_owner_cpu": True, "rx_engine_idle": True, "tx_engine_idle": True,
        "timeout": False, "task_elapsed_us": 8, "radio_initialized": False,
    }
    complete = {
        "type": "complete", "command_id": command_id, "geometry_id": geometry_id,
        "memory_domain": memory_domain, "eof_mode": "terminal", "burst_bytes": burst_bytes,
        "destination_phase_bytes": phase_bytes,
    }
    source = CAPTURE.source_payload()
    data = []
    offset = 0
    for index, length in enumerate(lengths):
        data.append({
            "type": "data", "command_id": command_id, "geometry_id": geometry_id,
            "memory_domain": memory_domain, "segment_index": index,
            "segment_length": length, "burst_bytes": burst_bytes,
            "destination_phase_bytes": phase_bytes,
            "data_hex": source[offset:offset + length].hex().upper(),
        })
        offset += length
    return [case, result, *data, complete]


class GdmaGeometry1052PhaseSweepTests(unittest.TestCase):
    def test_matrix_has_five_geometries_and_seventy_domain_burst_phase_conditions(self):
        self.assertEqual(len(CAPTURE.GEOMETRIES), 5)
        self.assertEqual(CAPTURE.BURST_SIZES, (16, 32, 64))
        self.assertEqual(CAPTURE.PHASES_BY_BURST, {16: (0, 16, 32, 48), 32: (0, 32), 64: (0,)})
        self.assertEqual(len(CAPTURE.CONDITIONS), 70)
        self.assertEqual(len(SUMMARY.CONDITIONS), 70)

    def test_raw_capture_validates_requested_phase_and_descriptor_bytes(self):
        records = records_for()
        analyzed = CAPTURE.analyze_case("psram", "g28-1024", 32, 32, 9, records)
        self.assertEqual(analyzed["result"], "PASS")
        self.assertEqual(analyzed["destination_phase_bytes"], 32)
        self.assertEqual([item["matched_expected_bytes"] for item in analyzed["raw_data_segments"]],
                         [28, 1024])

    def test_mismatched_destination_address_phase_is_rejected(self):
        records = records_for(phase_bytes=32)
        records[0]["destination_addresses"][0] = "0x3F800010"
        analyzed = CAPTURE.analyze_case("psram", "g28-1024", 32, 32, 9, records)
        self.assertEqual(analyzed["result"], "INCONCLUSIVE")
        self.assertTrue(any("modulo-64 phase" in issue for issue in analyzed["validation_issues"]))

    def test_capture_command_contains_burst_and_phase_and_correlates_completion(self):
        class FakePort:
            def __init__(self):
                self.written = b""
                self.lines = [
                    b'DMPROBE {"type":"complete","memory_domain":"internal_to_psram",'
                    b'"geometry_id":"g28-1024","command_id":9,"eof_mode":"terminal",'
                    b'"burst_bytes":32,"destination_phase_bytes":16}\r\n',
                    b'DMPROBE {"type":"complete","memory_domain":"internal_to_psram",'
                    b'"geometry_id":"g28-1024","command_id":9,"eof_mode":"terminal",'
                    b'"burst_bytes":32,"destination_phase_bytes":32}\r\n',
                ]

            def write(self, payload):
                self.written = payload
                return len(payload)

            def flush(self):
                pass

            def readline(self):
                return self.lines.pop(0) if self.lines else b""

        port = FakePort()
        records = CAPTURE.capture_case(port, "psram", "g28-1024", 32, 32, 9)
        self.assertEqual(port.written, b"RUN PSRAM 32 32 g28-1024 9\n")
        self.assertEqual(records[-1]["destination_phase_bytes"], 32)
        self.assertNotIn("host_timeout", [row["type"] for row in records])

    def test_summary_gate_and_pairing_keep_destination_phase_in_identity(self):
        records = records_for()
        analyzed = CAPTURE.analyze_case("psram", "g28-1024", 32, 32, 9, records)
        condition = {
            "geometry_id": "g28-1024", "descriptor_lengths": [28, 1024],
            "memory_domain": "psram", "burst_bytes": 32, "destination_phase_bytes": 32,
        }
        run = {
            "result": analyzed["result"], "target_result": analyzed["target_result"],
            "descriptor_lengths": analyzed["descriptor_lengths"], "destination_phase_bytes": 32,
            "command_id": 9, "case": analyzed["case"], "result_record": analyzed["result_record"],
            "completion": analyzed["completion"], "raw_data_segments": analyzed["raw_data_segments"],
            "raw_probe_records": records,
        }
        SUMMARY._validate_run(run, condition, "S3-A")
        boards = {
            board: {"cells": [
                {"geometry_id": "g1052", "memory_domain": "psram", "burst_bytes": 32,
                 "destination_phase_bytes": phase,
                 "raw_segment_observations": [{"repeat": 1, "segment_index": 0,
                                               "sha256": f"{phase:064X}"}]}
                for phase in (0, 32)
            ]}
            for board in ("S3-A", "S3-B")
        }
        comparison = SUMMARY.compare_raw_segment_hashes(boards)
        self.assertEqual(comparison["result"], "MATCH")
        self.assertEqual(comparison["segment_hashes_compared"], 2)

    def test_phase_invariance_groups_require_all_legal_phases(self):
        cells = []
        for burst, phases in CAPTURE.PHASES_BY_BURST.items():
            for phase in phases:
                cells.append({
                    "geometry_id": "g1052", "memory_domain": "psram",
                    "burst_bytes": burst, "destination_phase_bytes": phase,
                    "trial_results": ["PASS"],
                    "raw_segment_observations": [{
                        "repeat": 1, "segment_index": 0, "sha256": "A" * 64,
                    }],
                })
        metrics = SUMMARY.summarize_phase_invariance({"S3-A": {"cells": cells}})["boards"]["S3-A"]
        self.assertEqual(metrics["raw_segment_hashes"]["phase_varied_groups"], 2)
        self.assertEqual(metrics["raw_segment_hashes"]["phase_invariant_groups"], 2)
        self.assertEqual(metrics["raw_segment_hashes"]["single_phase_groups"], 1)
        self.assertEqual(metrics["target_outcomes"]["phase_invariant_groups"], 2)
        self.assertEqual(metrics["target_outcomes"]["phase_dependent_groups"], 0)


if __name__ == "__main__":
    unittest.main()
