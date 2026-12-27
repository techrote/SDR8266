import importlib.util
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "specimens" / "s3-psram-probe" / "gdma-eof-geometry-1052-fixed-offset-burst-sweep"
BASE_TEST = ROOT / "tests" / "test_s3_gdma_shared_gap_control.py"


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


fixture = load_module("fixed_offset_fixture", BASE_TEST)
raw = load_module("fixed_offset_raw_geometry", SPECIMEN / "raw_geometry_analysis.py")
previous_raw = sys.modules.get("raw_geometry_analysis")
sys.modules["raw_geometry_analysis"] = raw
sys.path.insert(0, str(ROOT / "specimens" / "s3-spool" / "tools"))
try:
    capture = load_module("capture_gdma_geometry_1052", SPECIMEN / "capture_gdma_geometry_1052.py")
finally:
    if previous_raw is None:
        sys.modules.pop("raw_geometry_analysis", None)
    else:
        sys.modules["raw_geometry_analysis"] = previous_raw
previous_capture = sys.modules.get("capture_gdma_geometry_1052")
sys.modules["capture_gdma_geometry_1052"] = capture
try:
    summary = load_module("fixed_offset_burst_summary", SPECIMEN / "summarize_fixed_offset_burst_sweep.py")
finally:
    if previous_capture is None:
        sys.modules.pop("capture_gdma_geometry_1052", None)
    else:
        sys.modules["capture_gdma_geometry_1052"] = previous_capture


class FixedOffsetBurstSweepTests(unittest.TestCase):
    def test_preregistered_matrix_holds_offset_and_allocation_constant(self):
        self.assertEqual(capture.BURST_SIZES, (16, 32, 64))
        self.assertEqual(len(capture.CONDITIONS), 18)
        self.assertEqual(capture.SHARED_GAP_BACKING_BYTES, 1152)
        self.assertEqual(capture.OFFSET_GEOMETRIES, {"g28-1024-gap64": 64})
        for burst in capture.BURST_SIZES:
            rows = [row for row in capture.CONDITIONS if row[2] == burst]
            self.assertEqual(len(rows), 6)
            self.assertTrue(all(capture.shared_gap_offset_for(row[0], burst) == 64
                                for row in rows if row[0] == "g28-1024-gap64"))
            self.assertIn(("g28-1024-gap64", "psram", burst, 0), rows)
            self.assertIn(("g28-1024-gap64", "sram", burst, 0), rows)

    def test_sram_shared_control_validates_at_every_burst(self):
        for burst in capture.BURST_SIZES:
            records = fixture.shared_gap_records(burst=burst, domain="sram", second_offset=64)
            for record in records:
                record["geometry_id"] = "g28-1024-gap64"
            case = next(record for record in records if record["type"] == "case")
            case["shared_allocation_bytes"] = capture.SHARED_GAP_BACKING_BYTES
            case["destination_allocation_bytes"] = [capture.SHARED_GAP_BACKING_BYTES] * 2
            analyzed = capture.analyze_case("sram", "g28-1024-gap64", burst, 0, 41, records)
            self.assertEqual(analyzed["result"], "PASS")
            self.assertEqual(analyzed["validation_issues"], [])
            self.assertEqual(analyzed["shared_gap"]["expected_bytes"], 36)
            self.assertTrue(analyzed["shared_gap"]["canary_intact"])

    def test_boundary_pattern_tracks_burst_while_destination_stays_at_64(self):
        payload = capture.source_payload()
        for burst, boundary in ((16, 32), (32, 32), (64, 64)):
            gap_prefix = payload[28:boundary]
            gap = gap_prefix + bytes([capture.SENTINEL_BYTE]) * (36 - len(gap_prefix))
            second = payload[boundary:] + bytes(boundary - 28)
            records = [
                {"type": "gap", "data_hex": gap.hex()},
                {"type": "data", "segment_index": 1, "data_hex": second.hex()},
            ]
            pattern = summary.pattern_for("psram", burst, records)
            with self.subTest(burst=burst):
                self.assertEqual(pattern["fixed_destination_offset"], 64)
                self.assertEqual(pattern["predicted_psram_source_boundary"], boundary)
                self.assertTrue(pattern["gap_prefix_matches_boundary_payload"])
                self.assertTrue(pattern["segment2_matches_expected_burst_boundary_pattern"])
                if boundary == 64:
                    self.assertIsNone(pattern["gap_remainder_canary_intact"])
                else:
                    self.assertTrue(pattern["gap_remainder_canary_intact"])


if __name__ == "__main__":
    unittest.main()
