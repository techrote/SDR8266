import importlib.util
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CAPTURE_PATH = (ROOT / "specimens" / "s3-psram-probe" / "gdma-eof-geometry-1052-cutsweep" /
                "capture_gdma_geometry_1052.py")
SPEC = importlib.util.spec_from_file_location("s3_gdma_geometry_1052_cutsweep_raw_capture", CAPTURE_PATH)
CAPTURE = importlib.util.module_from_spec(SPEC)
assert SPEC is not None and SPEC.loader is not None
SPEC.loader.exec_module(CAPTURE)

FIXTURE_PATH = ROOT / "tests" / "test_s3_gdma_geometry_1052_cutsweep_capture.py"
FIXTURE_SPEC = importlib.util.spec_from_file_location("geometry_1052_cutsweep_capture_fixture", FIXTURE_PATH)
FIXTURE = importlib.util.module_from_spec(FIXTURE_SPEC)
assert FIXTURE_SPEC is not None and FIXTURE_SPEC.loader is not None
FIXTURE_SPEC.loader.exec_module(FIXTURE)


def records_with_raw(geometry_id="g1052", domain="sram", command_id=1):
    records = FIXTURE.records_for(geometry_id, domain, command_id)
    if any(record.get("type") == "data" for record in records):
        return records
    source = bytes(CAPTURE.sample_byte(index) for index in range(CAPTURE.TRANSFER_BYTES))
    raw_records = []
    offset = 0
    for index, length in enumerate(CAPTURE.GEOMETRIES[geometry_id]):
        segment = source[offset:offset + length]
        raw_records.append({
            "type": "data", "command_id": command_id,
            "geometry_id": geometry_id,
            "memory_domain": "internal_to_psram" if domain == "psram" else "internal_to_internal",
            "segment_index": index,
            "segment_length": length, "data_hex": segment.hex().upper(),
        })
        offset += length
    return [*records[:-1], *raw_records, records[-1]]


class GdmaGeometry1052RawCaptureTests(unittest.TestCase):
    def test_all_geometries_and_domains_validate_raw_bytes(self):
        for geometry_id in CAPTURE.GEOMETRIES:
            for domain in ("sram", "psram"):
                with self.subTest(geometry=geometry_id, domain=domain):
                    result = CAPTURE.analyze_case(domain, geometry_id, 11,
                                                  records_with_raw(geometry_id, domain, 11))
                    self.assertEqual(result["result"], "PASS")
                    self.assertEqual(len(result["raw_data_segments"]),
                                     len(CAPTURE.GEOMETRIES[geometry_id]))
                    self.assertTrue(all(segment["matched_expected_bytes"]
                                        == segment["segment_length"]
                                        for segment in result["raw_data_segments"]))

    def test_missing_raw_data_is_inconclusive(self):
        records = [record for record in FIXTURE.records_for("g4-1048", "psram", 2)
                   if record.get("type") != "data"]
        result = CAPTURE.analyze_case("psram", "g4-1048", 2, records)
        self.assertEqual(result["result"], "INCONCLUSIVE")
        self.assertTrue(any("raw-data record" in issue for issue in result["validation_issues"]))

    def test_raw_bytes_are_cross_checked_against_target_segment_counters(self):
        records = records_with_raw("g28-1024", "psram", 3)
        segment = bytearray.fromhex(records[-2]["data_hex"])
        segment[-1] = 0xA5
        records[-2]["data_hex"] = segment.hex().upper()
        result = CAPTURE.analyze_case("psram", "g28-1024", 3, records)
        self.assertEqual(result["result"], "INCONCLUSIVE")
        self.assertTrue(any("counters disagree" in issue for issue in result["validation_issues"]))

    def test_data_command_id_is_correlated(self):
        records = records_with_raw("g31-1021", "sram", 4)
        records[2]["command_id"] = 99
        result = CAPTURE.analyze_case("sram", "g31-1021", 4, records)
        self.assertEqual(result["result"], "INCONCLUSIVE")
        self.assertTrue(any("data command_id" in issue for issue in result["validation_issues"]))

    def test_source_buffer_candidate_can_be_outside_logical_tx_payload(self):
        observed = CAPTURE.source_payload()[32:] + bytes(4)
        payload_offset, payload_matches, _ = CAPTURE.best_prefix_candidate(
            observed, CAPTURE.source_payload())
        buffer_offset, buffer_matches, prefix_bytes = CAPTURE.best_prefix_candidate(
            observed, CAPTURE.source_backing_buffer())
        self.assertEqual(buffer_offset, 32)
        self.assertEqual(buffer_matches, 1024)
        self.assertEqual(prefix_bytes, 32)
        self.assertTrue(payload_offset is None or payload_offset <= 28)
        self.assertLess(payload_matches, buffer_matches)


if __name__ == "__main__":
    unittest.main()
