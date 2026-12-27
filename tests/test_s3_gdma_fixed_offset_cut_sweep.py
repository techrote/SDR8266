from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "specimens" / "s3-psram-probe" / "gdma-eof-geometry-1052-fixed-offset-cut-sweep"
sys.path.insert(0, str(PROJECT))
import capture_gdma_geometry_1052 as CAPTURE

SUMMARY_PATH = PROJECT / "summarize_fixed_offset_cut_sweep.py"
SPEC = importlib.util.spec_from_file_location("s3_gdma_fixed_offset_cut_summary", SUMMARY_PATH)
SUMMARY = importlib.util.module_from_spec(SPEC)
assert SPEC is not None and SPEC.loader is not None
SPEC.loader.exec_module(SUMMARY)


class FixedOffsetDescriptorCutSweepTests(unittest.TestCase):
    def test_preregistered_matrix_has_every_geometry_in_both_domains(self):
        self.assertEqual(CAPTURE.BURST_SIZES, (32,))
        self.assertEqual(CAPTURE.FIXED_DESTINATION_OFFSET, 64)
        self.assertEqual(CAPTURE.SHARED_GAP_BACKING_BYTES, 1152)
        self.assertEqual(CAPTURE.FIRST_SEGMENT_CUTS, (24, 28, 32, 33, 36, 40))
        self.assertEqual(len(CAPTURE.GEOMETRIES), 13)
        self.assertEqual(len(CAPTURE.CONDITIONS), 26)
        for cut in CAPTURE.FIRST_SEGMENT_CUTS:
            second = CAPTURE.TRANSFER_BYTES - cut
            self.assertEqual(CAPTURE.GEOMETRIES[f"g{cut}-{second}"], (cut, second))
            self.assertEqual(CAPTURE.GEOMETRIES[f"g{cut}-{second}-gap64"], (cut, second))

    def test_shared_psram_fixture_tracks_next_burst_boundary(self):
        payload = CAPTURE.source_payload()
        for cut in CAPTURE.FIRST_SEGMENT_CUTS:
            geometry = f"g{cut}-{CAPTURE.TRANSFER_BYTES - cut}-gap64"
            boundary = ((cut + 31) // 32) * 32
            gap = payload[cut:boundary] + bytes([CAPTURE.SENTINEL_BYTE]) * (64 - boundary)
            second = payload[boundary:]
            second += bytes(CAPTURE.GEOMETRIES[geometry][1] - len(second))
            pattern = SUMMARY.pattern_for(geometry, "psram", 32, [
                {"type": "gap", "data_hex": gap.hex()},
                {"type": "data", "segment_index": 1, "data_hex": second.hex()},
            ])
            self.assertIsNotNone(pattern)
            self.assertEqual(pattern["predicted_psram_source_boundary"], boundary)
            self.assertEqual(pattern["segment2_observed_source_offset_candidate"], boundary)
            self.assertTrue(pattern["segment2_matches_predicted_pattern"])
            self.assertTrue(pattern["gap_prefix_matches_predicted_payload"])
            expected_remainder = 64 - boundary
            self.assertEqual(
                pattern["gap_remainder_canary_intact"],
                True if expected_remainder else None,
            )

    def test_shared_sram_fixture_preserves_gap_and_uses_sequential_source(self):
        payload = CAPTURE.source_payload()
        for cut in CAPTURE.FIRST_SEGMENT_CUTS:
            geometry = f"g{cut}-{CAPTURE.TRANSFER_BYTES - cut}-gap64"
            second = payload[cut:]
            second += bytes(CAPTURE.GEOMETRIES[geometry][1] - len(second))
            pattern = SUMMARY.pattern_for(geometry, "sram", 32, [
                {"type": "gap", "data_hex": bytes([CAPTURE.SENTINEL_BYTE] * (64 - cut)).hex()},
                {"type": "data", "segment_index": 1, "data_hex": second.hex()},
            ])
            self.assertIsNotNone(pattern)
            self.assertEqual(pattern["segment2_expected_source_offset"], cut)
            self.assertEqual(pattern["segment2_observed_source_offset_candidate"], cut)
            self.assertTrue(pattern["segment2_matches_predicted_pattern"])
            self.assertTrue(pattern["whole_gap_canary_intact"])


if __name__ == "__main__":
    unittest.main()
