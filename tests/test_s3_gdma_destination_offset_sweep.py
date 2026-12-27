import importlib.util
from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "specimens" / "s3-psram-probe" / "gdma-eof-geometry-1052-destination-offset-sweep"
BASE_TEST = ROOT / "tests" / "test_s3_gdma_shared_gap_control.py"


def load_fixture_module():
    spec = importlib.util.spec_from_file_location("s3_shared_gap_fixture", BASE_TEST)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


fixture = load_fixture_module()


def load_offset_capture_module():
    raw_path = SPECIMEN / "raw_geometry_analysis.py"
    raw_spec = importlib.util.spec_from_file_location("s3_offset_raw_geometry", raw_path)
    assert raw_spec is not None and raw_spec.loader is not None
    raw_module = importlib.util.module_from_spec(raw_spec)
    raw_spec.loader.exec_module(raw_module)
    previous = sys.modules.get("raw_geometry_analysis")
    sys.modules["raw_geometry_analysis"] = raw_module
    try:
        capture_path = SPECIMEN / "capture_gdma_geometry_1052.py"
        capture_spec = importlib.util.spec_from_file_location("s3_offset_capture", capture_path)
        assert capture_spec is not None and capture_spec.loader is not None
        capture_module = importlib.util.module_from_spec(capture_spec)
        capture_spec.loader.exec_module(capture_module)
        return capture_module
    finally:
        if previous is None:
            sys.modules.pop("raw_geometry_analysis", None)
        else:
            sys.modules["raw_geometry_analysis"] = previous


capture = load_offset_capture_module()


def load_offset_summary_module():
    sys.path.insert(0, str(SPECIMEN))
    sys.path.insert(0, str(ROOT / "specimens" / "s3-spool" / "tools"))
    previous = sys.modules.get("capture_gdma_geometry_1052")
    sys.modules["capture_gdma_geometry_1052"] = capture
    try:
        summary_path = SPECIMEN / "summarize_destination_offset_sweep.py"
        summary_spec = importlib.util.spec_from_file_location("s3_offset_summary", summary_path)
        assert summary_spec is not None and summary_spec.loader is not None
        summary_module = importlib.util.module_from_spec(summary_spec)
        summary_spec.loader.exec_module(summary_module)
        return summary_module
    finally:
        if previous is None:
            sys.modules.pop("capture_gdma_geometry_1052", None)
        else:
            sys.modules["capture_gdma_geometry_1052"] = previous


summary = load_offset_summary_module()


class DestinationOffsetSweepTests(unittest.TestCase):
    def test_shared_backing_extent_is_fixed_for_every_offset_and_domain(self):
        self.assertEqual(capture.SHARED_GAP_BACKING_BYTES, 1152)
        self.assertEqual(capture.SHARED_GAP_BACKING_BYTES % 64, 0)
        self.assertGreaterEqual(
            capture.SHARED_GAP_BACKING_BYTES,
            max(capture.OFFSET_GEOMETRIES.values()) + 1024,
        )

    def test_raw_source_offset_32_signature_is_reported_for_all_destination_offsets(self):
        payload = capture.source_payload()
        for offset in (32, 64, 96):
            geometry = f"g28-1024-gap{offset}"
            gap = payload[28:32] + bytes([capture.SENTINEL_BYTE]) * (offset - 32)
            second = payload[32:] + bytes(4)
            records = [
                {"type": "gap", "data_hex": gap.hex()},
                {"type": "data", "segment_index": 1, "data_hex": second.hex()},
            ]
            with self.subTest(offset=offset):
                pattern = summary.alignment_pattern(geometry, records)
                self.assertIsNotNone(pattern)
                self.assertTrue(pattern["gap_prefix_equals_payload_28_to_32"])
                if offset == 32:
                    self.assertIsNone(pattern["gap_remainder_is_canary"])
                else:
                    self.assertTrue(pattern["gap_remainder_is_canary"])
                self.assertEqual(pattern["logical_expected_source_offset"], 28)
                self.assertEqual(pattern["source_offset_32_match_bytes"], 1020)
                self.assertEqual(pattern["zero_padding_after_source_offset_32_bytes"], 4)
                self.assertTrue(
                    pattern["second_equals_payload_from_source_offset_32_then_zero_padding"]
                )

    def test_preregistered_matrix_has_three_offsets_and_domain_controls(self):
        self.assertEqual(len(capture.CONDITIONS), 10)
        self.assertEqual(set(capture.OFFSET_GEOMETRIES.values()), {32, 64, 96})
        for domain in ("psram", "sram"):
            rows = [item for item in capture.CONDITIONS if item[1] == domain]
            self.assertEqual(len(rows), 5)
            self.assertIn(("g28-1024", domain, 32, 0), rows)
            self.assertIn(("g1052", domain, 32, 0), rows)
            for geometry, offset in capture.OFFSET_GEOMETRIES.items():
                self.assertIn((geometry, domain, 32, 0), rows)
                self.assertEqual(capture.shared_gap_offset_for(geometry, 32), offset)

    def test_each_shared_offset_is_validated_for_psram_and_sram(self):
        for offset in (32, 64, 96):
            geometry = f"g28-1024-gap{offset}"
            allocation_bytes = capture.SHARED_GAP_BACKING_BYTES
            for domain in ("psram", "sram"):
                with self.subTest(offset=offset, domain=domain):
                    records = fixture.shared_gap_records(burst=32, domain=domain,
                                                         second_offset=offset)
                    for record in records:
                        record["geometry_id"] = geometry
                    case = next(row for row in records if row["type"] == "case")
                    case["shared_allocation_bytes"] = allocation_bytes
                    case["destination_allocation_bytes"] = [allocation_bytes, allocation_bytes]
                    case["destination_phase_bytes_by_segment"] = [0, offset % 64]
                    case["destination_addresses"][1] = f"0x{0x3D000000 + offset:X}"
                    for record in records:
                        if record["type"] == "data" and record.get("segment_index") == 1:
                            record["destination_phase_bytes"] = offset % 64
                    result = capture.analyze_case(
                        domain, geometry, 32, 0, 41, records)
                    self.assertEqual(result["result"], "PASS")
                    self.assertEqual(result["validation_issues"], [])
                    self.assertTrue(result["shared_gap"]["canary_intact"])
                    self.assertEqual(result["shared_gap"]["expected_bytes"], offset - 28)


if __name__ == "__main__":
    unittest.main()
