from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "specimens" / "s3-psram-probe" / "gdma-eof-geometry-1052-source-tail-discriminator"
sys.path.insert(0, str(PROJECT))
import raw_geometry_analysis as FIXTURE
import capture_gdma_geometry_1052 as CAPTURE
SUMMARY_SPEC = importlib.util.spec_from_file_location(
    "s3_gdma_source_tail_summary", PROJECT / "summarize_source_tail_discriminator.py"
)
assert SUMMARY_SPEC is not None and SUMMARY_SPEC.loader is not None
SUMMARY = importlib.util.module_from_spec(SUMMARY_SPEC)
SUMMARY_SPEC.loader.exec_module(SUMMARY)


class SourceTailDiscriminatorTests(unittest.TestCase):
    def test_source_tail_pattern_is_distinct_and_preregistered(self):
        backing = FIXTURE.source_backing_buffer()
        expected = bytes(0xD0 + (index & 0x1F) for index in range(64))
        self.assertEqual(len(backing), 4096)
        self.assertEqual(backing[1052:1116], expected)
        self.assertEqual(backing[:1052], FIXTURE.source_payload())
        self.assertEqual(FIXTURE.SOURCE_TAIL_TEST_BYTES, 64)
        self.assertEqual(FIXTURE.SOURCE_TAIL_PATTERN_BASE, 0xD0)

    def test_tail_candidate_keeps_unique_radio_off_firmware_identity(self):
        self.assertEqual(
            CAPTURE.PROFILE,
            "s3-gdma-eof-geometry-1052-source-tail-discriminator-0.1.0",
        )
        self.assertEqual(
            CAPTURE.MODE,
            "gdma-eof-geometry-1052-source-tail-discriminator",
        )
        self.assertEqual(
            CAPTURE.CAPABILITY,
            "GDMA_EOF_GEOMETRY_1052_SOURCE_TAIL_DISCRIMINATOR_V1",
        )
        source = (PROJECT / "main" / "main.c").read_text(encoding="utf-8")
        self.assertNotIn("esp_wifi_init", source)
        self.assertNotIn("esp_wifi_start", source)
        self.assertNotIn("esp_ieee80211", source)
        self.assertNotIn("esp_wifi_internal_tx", source)

    def test_shared_cut_fixture_retains_payload_at_expected_source_boundary(self):
        payload = FIXTURE.source_payload()
        geometry = "g33-1019-gap64"
        cut = 33
        gap = payload[cut:64]
        second = payload[64:]
        second += bytes(CAPTURE.GEOMETRIES[geometry][1] - len(second))
        pattern = SUMMARY.pattern_for(geometry, "psram", 32, [
            {"type": "gap", "data_hex": gap.hex()},
            {"type": "data", "segment_index": 1, "data_hex": second.hex()},
        ])
        self.assertIsNotNone(pattern)
        self.assertEqual(pattern["segment2_observed_source_offset_candidate"], 64)
        self.assertTrue(pattern["segment2_matches_predicted_pattern"])

    def test_source_tail_probe_distinguishes_missing_tail_from_fixture(self):
        geometry = "g33-1019"
        backing = FIXTURE.source_backing_buffer()
        payload = FIXTURE.source_payload()
        observed = payload[64:] + bytes(4) + bytes([CAPTURE.SENTINEL_BYTE]) * 27
        records = [
            {"type": "case", "source_backing_hex": backing.hex()},
            {"type": "data", "segment_index": 1, "data_hex": observed.hex()},
        ]
        result = SUMMARY.source_tail_probe_for(geometry, "psram", 32, 0, records)
        self.assertIsNotNone(result)
        self.assertEqual(result["candidate_source_offset"], 64)
        self.assertEqual(result["candidate_tail_span_bytes"], 31)
        self.assertEqual(result["candidate_tail_match_count"], 0)
        self.assertFalse(result["candidate_tail_exact_match"])
        self.assertEqual(result["candidate_tail_observed_hex"], "00000000" + "A5" * 27)

    def test_source_tail_probe_recognizes_a_copied_distinct_tail(self):
        geometry = "g33-1019"
        backing = FIXTURE.source_backing_buffer()
        observed = backing[64:64 + CAPTURE.GEOMETRIES[geometry][1]]
        records = [
            {"type": "case", "source_backing_hex": backing.hex()},
            {"type": "data", "segment_index": 1, "data_hex": observed.hex()},
        ]
        result = SUMMARY.source_tail_probe_for(geometry, "psram", 32, 0, records)
        self.assertIsNotNone(result)
        self.assertEqual(result["candidate_source_offset"], 64)
        self.assertEqual(result["candidate_tail_span_bytes"], 31)
        self.assertEqual(result["candidate_tail_match_count"], 31)
        self.assertTrue(result["candidate_tail_exact_match"])
        self.assertTrue(result["candidate_tail_observed_hex"].startswith("D0D1D2D3"))

    def test_source_tail_probe_rejects_an_unverified_source_backing(self):
        geometry = "g33-1019"
        backing = bytearray(FIXTURE.source_backing_buffer())
        backing[1052] ^= 0xFF
        observed = FIXTURE.source_payload()[64:] + bytes(4) + bytes([CAPTURE.SENTINEL_BYTE]) * 27
        records = [
            {"type": "case", "source_backing_hex": bytes(backing).hex()},
            {"type": "data", "segment_index": 1, "data_hex": observed.hex()},
        ]
        self.assertIsNone(SUMMARY.source_tail_probe_for(geometry, "psram", 32, 0, records))


if __name__ == "__main__":
    unittest.main()
