from __future__ import annotations

from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import importlib.util


ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "specimens" / "s3-psram-probe" / "gdma-eof-geometry-1052-tail-continuation"
sys.path.insert(0, str(PROJECT))
sys.path.insert(0, str(ROOT / "specimens" / "s3-spool" / "tools"))
import capture_gdma_geometry_1052 as CAPTURE
import flash_s3_app as FLASH
SUMMARY_SPEC = importlib.util.spec_from_file_location(
    "s3_gdma_tail_continuation_summary", PROJECT / "summarize_tail_continuation.py"
)
assert SUMMARY_SPEC is not None and SUMMARY_SPEC.loader is not None
SUMMARY = importlib.util.module_from_spec(SUMMARY_SPEC)
SUMMARY_SPEC.loader.exec_module(SUMMARY)


class TailContinuationTests(unittest.TestCase):
    def test_tx_extension_rounds_psram_split_cuts_only(self):
        expected = {29: 1055, 30: 1054, 31: 1053, 32: 1052, 33: 1083, 34: 1082}
        for cut, tx_length in expected.items():
            geometry = f"g{cut}-{1052 - cut}"
            self.assertEqual(CAPTURE.tx_descriptor_length_for(geometry, "psram", 32), tx_length)
            self.assertEqual(
                CAPTURE.tx_descriptor_length_for(f"{geometry}-gap64", "psram", 32),
                tx_length,
            )
            self.assertEqual(CAPTURE.tx_descriptor_length_for(geometry, "sram", 32), 1052)
            self.assertEqual(
                CAPTURE.tx_descriptor_length_for(f"{geometry}-gap64", "sram", 32),
                1052,
            )

    def test_all_preregistered_conditions_match_the_extension_rule(self):
        self.assertEqual(len(CAPTURE.CONDITION_MATRIX), 26)
        for row in CAPTURE.CONDITION_MATRIX:
            domain = "psram" if row["memory_domain"] == "psram" else "sram"
            self.assertEqual(
                row["tx_descriptor_length_bytes"],
                CAPTURE.tx_descriptor_length_for(row["geometry_id"], domain, 32),
            )

    def test_capture_firmware_keeps_rx_fixed_and_records_tx_extent(self):
        source = (PROJECT / "main" / "main.c").read_text(encoding="utf-8")
        self.assertIn(".length = active_tx_descriptor_length_bytes", source)
        self.assertIn("rx_buffers[i].length = active_geometry->lengths[i]", source)
        self.assertIn("tx_descriptor_length_bytes", source)
        self.assertIn("GDMA_EOF_GEOMETRY_1052_TAIL_CONTINUATION_V1", source)
        for forbidden in ("esp_wifi_init", "esp_wifi_start", "esp_ieee80211",
                          "esp_wifi_internal_tx"):
            self.assertNotIn(forbidden, source)

    def test_host_analysis_recognizes_marker_only_when_tx_continuation_is_available(self):
        backing = CAPTURE.source_backing_buffer()
        observed = backing[64:64 + CAPTURE.GEOMETRIES["g33-1019"][1]]
        records = [
            {"type": "case", "source_backing_hex": backing.hex(),
             "tx_descriptor_length_bytes": 1083},
            {"type": "data", "segment_index": 1, "data_hex": observed.hex()},
        ]
        result = SUMMARY.source_tail_probe_for("g33-1019", "psram", 32, 0, records)
        self.assertIsNotNone(result)
        self.assertEqual(result["candidate_source_offset"], 64)
        self.assertEqual(result["candidate_tail_span_bytes"], 31)
        self.assertEqual(result["candidate_tail_match_count"], 31)
        self.assertTrue(result["candidate_tail_exact_match"])

    def test_flash_tool_enrolls_candidate_as_radio_off_probe(self):
        mode = FLASH.GDMA_EOF_GEOMETRY_1052_TAIL_CONTINUATION_MODE
        self.assertEqual(
            FLASH.GDMA_PROBE_PROFILES[mode],
            ("s3-gdma-eof-geometry-1052-tail-continuation-0.1.0",
             "GDMA_EOF_GEOMETRY_1052_TAIL_CONTINUATION_V1"),
        )
        self.assertEqual(
            FLASH.GDMA_PROBE_MEMORY_DOMAINS[mode],
            "internal_sram_and_psram_destination",
        )
        self.assertEqual(
            FLASH.verification_commands(mode),
            (("SAFEINFO?", "SAFEINFO "), ("VERSION?", "VERSION "), ("PROBE?", "PROBE ")),
        )
        with patch.object(sys, "argv", [
            "flash_s3_app.py", "--board-id", "S3-A",
            "--board-manifest", "boards.json", "--identity-map", "identity.json",
            "--image", "candidate.bin", "--sha256", "0" * 64,
            "--capability-mode", mode, "--require-current-capability-mode", "baseline",
            "--output", "receipt.json",
        ]):
            args = FLASH.parse_args()
        self.assertEqual(args.capability_mode, mode)


if __name__ == "__main__":
    unittest.main()
