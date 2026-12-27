import importlib.util
import hashlib
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    spec.loader.exec_module(module)
    return module


FIXTURE = load_module(
    "geometry_1052_cutsweep_raw_capture_test_fixture",
    ROOT / "tests" / "test_s3_gdma_geometry_1052_cutsweep_raw_capture.py",
)
CAPTURE = load_module(
    "s3_gdma_geometry_1052_cutsweep_raw_capture",
    ROOT / "specimens" / "s3-psram-probe" / "gdma-eof-geometry-1052-cutsweep" /
    "capture_gdma_geometry_1052.py",
)
SUMMARY = load_module(
    "s3_gdma_geometry_1052_cutsweep_raw_summary",
    ROOT / "specimens" / "s3-psram-probe" / "gdma-eof-geometry-1052-cutsweep" /
    "summarize_gdma_geometry_1052.py",
)


class GdmaGeometry1052CutSweepRawSummaryTests(unittest.TestCase):
    def condition(self, geometry_id, domain):
        return {
            "geometry_id": geometry_id,
            "descriptor_lengths": list(CAPTURE.GEOMETRIES[geometry_id]),
            "memory_domain": domain,
            "burst_bytes": 32,
        }

    def test_raw_validation_is_preserved_by_summary_gate(self):
        for geometry_id in CAPTURE.GEOMETRIES:
            for domain in ("sram", "psram"):
                with self.subTest(geometry=geometry_id, domain=domain):
                    records = FIXTURE.records_with_raw(geometry_id, domain, 8)
                    analyzed = CAPTURE.analyze_case(domain, geometry_id, 8, records)
                    run = {
                        "result": analyzed["result"],
                        "target_result": analyzed["target_result"],
                        "descriptor_lengths": list(CAPTURE.GEOMETRIES[geometry_id]),
                        "command_id": 8,
                        "case": analyzed["case"],
                        "result_record": analyzed["result_record"],
                        "completion": analyzed["completion"],
                        "raw_data_segments": analyzed["raw_data_segments"],
                    }
                    SUMMARY._validate_run(run, self.condition(geometry_id, domain), "S3-A")

    def test_missing_raw_bytes_cannot_qualify_summary(self):
        records = FIXTURE.records_with_raw("g4-1048", "psram", 9)
        records = [record for record in records if record.get("type") != "data"]
        analyzed = CAPTURE.analyze_case("psram", "g4-1048", 9, records)
        run = {
            "result": "PASS",
            "target_result": "PASS",
            "descriptor_lengths": [4, 1048],
            "command_id": 9,
            "case": analyzed["case"],
            "result_record": analyzed["result_record"],
            "completion": analyzed["completion"],
            "raw_data_segments": analyzed["raw_data_segments"],
        }
        with self.assertRaisesRegex(ValueError, "raw descriptor bytes are missing"):
            SUMMARY._validate_run(run, self.condition("g4-1048", "psram"), "S3-B")

    def test_correlated_target_timeout_without_raw_bytes_is_preserved(self):
        condition = self.condition("g31-1021", "sram")
        target_result = {
            "type": "result",
            "command_id": 31,
            "geometry_id": "g31-1021",
            "memory_domain": "internal_to_internal",
            "rx_descriptor_lengths": [31, 1021],
            "result": "TIMEOUT",
            "timeout": True,
            "rx_done_callback_total": 0,
            "rx_eof_total": 0,
            "tx_eof_total": 0,
            "rx_engine_idle": False,
            "tx_engine_idle": True,
        }
        run = {
            "result": "FAIL",
            "command_id": 31,
            "repeat": 2,
            "raw_probe_records": [target_result],
            "raw_data_segments": [],
        }
        diagnostic = SUMMARY.validate_timeout_without_raw_data(run, condition, "S3-A")
        self.assertEqual(diagnostic["target_result"], "TIMEOUT")
        self.assertEqual(diagnostic["rx_done_callbacks"], 0)
        self.assertFalse(diagnostic["rx_engine_idle"])
        self.assertEqual(diagnostic["classification"],
                         "target-timeout-without-raw-descriptor-data")

    def test_missing_raw_bytes_without_correlated_timeout_is_rejected(self):
        condition = self.condition("g31-1021", "sram")
        run = {
            "result": "FAIL",
            "command_id": 32,
            "raw_probe_records": [],
            "raw_data_segments": [],
        }
        with self.assertRaisesRegex(ValueError, "correlated target result"):
            SUMMARY.validate_timeout_without_raw_data(run, condition, "S3-A")

    def test_independent_summary_finds_offset_32_in_raw_psram_segment(self):
        source = CAPTURE.source_payload()
        observed_segments = [
            source[:28],
            source[32:] + bytes(4),
        ]
        records = []
        stored_segments = []
        offset = 0
        for index, observed in enumerate(observed_segments):
            length = len(observed)
            expected = source[offset:offset + length]
            matched = sum(actual == wanted for actual, wanted in zip(observed, expected))
            sentinel = sum(value == 0xA5 for value in observed)
            records.append({
                "type": "data", "command_id": 12, "geometry_id": "g28-1024",
                "memory_domain": "internal_to_psram", "segment_index": index,
                "segment_length": length, "data_hex": observed.hex().upper(),
            })
            stored_segments.append({
                "segment_index": index, "segment_length": length,
                "sha256": hashlib.sha256(observed).hexdigest().upper(),
                "expected_source_offset": offset, "matched_expected_bytes": matched,
                "sentinel_bytes": sentinel, "other_bytes": length - matched - sentinel,
            })
            offset += length
        run = {
            "command_id": 12, "repeat": 1, "geometry_id": "g28-1024",
            "raw_probe_records": records, "raw_data_segments": stored_segments,
        }
        result = SUMMARY.analyze_raw_segment_observations(
            run, self.condition("g28-1024", "psram"))
        self.assertEqual(result[1]["source_buffer_offset_candidate"], 32)
        self.assertEqual(result[1]["source_buffer_candidate_matched_bytes"], 1024)
        self.assertEqual(result[1]["source_buffer_candidate_prefix_bytes"], 32)


if __name__ == "__main__":
    unittest.main()
