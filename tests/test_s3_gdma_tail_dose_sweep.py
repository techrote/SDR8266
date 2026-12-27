from __future__ import annotations

from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import importlib.util


ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "specimens" / "s3-psram-probe" / "gdma-eof-geometry-1052-tail-dose-sweep"
sys.path.insert(0, str(PROJECT))
sys.path.insert(0, str(ROOT / "specimens" / "s3-spool" / "tools"))
import capture_gdma_geometry_1052 as CAPTURE
import flash_s3_app as FLASH
SUMMARY_SPEC = importlib.util.spec_from_file_location(
    "s3_gdma_tail_dose_summary", PROJECT / "summarize_tail_dose_sweep.py"
)
assert SUMMARY_SPEC is not None and SUMMARY_SPEC.loader is not None
SUMMARY = importlib.util.module_from_spec(SUMMARY_SPEC)
SUMMARY_SPEC.loader.exec_module(SUMMARY)


class TailDoseSweepTests(unittest.TestCase):
    def test_condition_matrix_is_fixed_geometry_and_exact_extension_domain(self):
        self.assertEqual(len(CAPTURE.CONDITIONS), 36)
        dose = [row for row in CAPTURE.CONDITIONS if row[1] == "psram"
                and row[0] == CAPTURE.EXTENSION_SWEEP_GEOMETRY]
        self.assertEqual([row[4] for row in dose], list(range(32)))
        self.assertTrue(all(row[2] == 32 and row[3] == 0 for row in dose))
        self.assertEqual(CAPTURE.GEOMETRIES[CAPTURE.EXTENSION_SWEEP_GEOMETRY], (33, 1019))
        self.assertTrue(all(row[4] == 0 for row in CAPTURE.CONDITIONS if row not in dose))

    def test_extension_is_only_allowed_for_shared_psram_cut_33(self):
        for extension in range(32):
            self.assertEqual(
                CAPTURE.tx_descriptor_length_for(
                    CAPTURE.EXTENSION_SWEEP_GEOMETRY, "psram", 32, extension),
                1052 + extension,
            )
        for geometry, domain in (("g33-1019", "psram"),
                                 ("g33-1019-gap64", "sram"),
                                 ("g1052", "psram")):
            with self.assertRaises(ValueError):
                CAPTURE.tx_descriptor_length_for(geometry, domain, 32, 1)
        with self.assertRaises(ValueError):
            CAPTURE.tx_descriptor_length_for("g33-1019-gap64", "psram", 32, 32)

    def test_repeats_counterbalance_extension_order_and_keep_controls(self):
        orders = [CAPTURE.ordered_conditions_for_repeat(index) for index in range(3)]
        dose = lambda rows: [row[4] for row in rows if row[0] == CAPTURE.EXTENSION_SWEEP_GEOMETRY and row[1] == "psram"]
        self.assertEqual(dose(orders[0]),
                         list(range(32)))
        self.assertEqual(dose(orders[1]),
                         list(reversed(range(32))))
        self.assertEqual(set(orders[0]), set(CAPTURE.CONDITIONS))
        self.assertEqual(set(orders[1]), set(CAPTURE.CONDITIONS))
        self.assertEqual(set(orders[2]), set(CAPTURE.CONDITIONS))
        self.assertEqual(len(orders[0]), 36)

    def test_tail_metric_uses_exact_candidate_span_and_independent_fixture(self):
        backing = CAPTURE.source_backing_buffer()
        expected = backing[1052:1083]
        observed_segment = bytearray([0xA5] * 1019)
        observed_segment[988:1019] = expected
        metric = SUMMARY.marker_measurement(observed_segment.hex(), 31)
        self.assertEqual(metric["candidate_source_offset"], 1052)
        self.assertEqual(metric["candidate_segment_offset"], 988)
        self.assertEqual(metric["exact_marker_positions"], 31)
        self.assertEqual(metric["exact_marker_prefix_bytes"], 31)

    def test_suffix_summary_exposes_prefill_transition_at_extension_five(self):
        backing = CAPTURE.source_backing_buffer()
        marker = backing[1052:1083]
        rows = []
        for extension in range(32):
            segment = bytearray([CAPTURE.SENTINEL_BYTE] * 1019)
            tail = bytearray([CAPTURE.SENTINEL_BYTE] * 31)
            tail[:extension] = marker[:extension]
            if extension < 4:
                tail[extension:4] = bytes(4 - extension)
            elif extension >= 5:
                tail[extension:] = bytes(31 - extension)
            segment[988:1019] = tail
            measurement = SUMMARY.marker_measurement(segment.hex(), extension)
            rows.append(measurement)
        rows *= 6
        suffix = SUMMARY.summarize_suffix_behavior(rows)
        self.assertEqual(suffix["last_extension_with_sentinel_bytes"], 4)
        self.assertEqual(suffix["first_extension_without_sentinel_bytes"], 5)
        self.assertEqual(suffix["per_extension"][4]["zero_bytes_after_marker_prefix"], [0])
        self.assertEqual(suffix["per_extension"][4]["sentinel_bytes_after_marker_prefix"], [27])
        self.assertEqual(suffix["per_extension"][5]["zero_bytes_after_marker_prefix"], [26])
        self.assertEqual(suffix["per_extension"][5]["sentinel_bytes_after_marker_prefix"], [0])

    def test_host_command_and_completion_bind_the_requested_extension(self):
        class FakePort:
            def __init__(self):
                self.writes = []
                self.lines = [(
                    b'DMPROBE {"type":"complete","memory_domain":"internal_to_psram",'
                    b'"geometry_id":"g33-1019-gap64","command_id":17,"burst_bytes":32,'
                    b'"tx_descriptor_length_bytes":1059,"tx_extension_bytes":7,'
                    b'"destination_phase_bytes":0,"source_phase_bytes":0}\n'
                )]

            def write(self, value):
                self.writes.append(value)

            def flush(self):
                pass

            def readline(self):
                return self.lines.pop(0) if self.lines else b""

        port = FakePort()
        rows = CAPTURE.capture_case(port, "psram", CAPTURE.EXTENSION_SWEEP_GEOMETRY,
                                    32, 0, 7, 17)
        self.assertEqual(port.writes, [b"RUN PSRAM 32 0 g33-1019-gap64 7 17\n"])
        self.assertEqual(rows[0]["tx_extension_bytes"], 7)

    def test_firmware_keeps_radio_off_and_binds_command_extension(self):
        source = (PROJECT / "main" / "main.c").read_text(encoding="utf-8")
        self.assertIn("tx_extension <= MAX_TX_EXTENSION_BYTES", source)
        self.assertIn("tx_descriptor_length_bytes", source)
        self.assertIn("GDMA_EOF_GEOMETRY_1052_TAIL_DOSE_SWEEP_V1", source)
        for forbidden in ("esp_wifi_init", "esp_wifi_start", "esp_ieee80211",
                          "esp_wifi_internal_tx"):
            self.assertNotIn(forbidden, source)

    def test_flash_tool_enrolls_new_candidate_as_radio_off_probe(self):
        mode = FLASH.GDMA_EOF_GEOMETRY_1052_TAIL_DOSE_SWEEP_MODE
        self.assertEqual(
            FLASH.GDMA_PROBE_PROFILES[mode],
            ("s3-gdma-eof-geometry-1052-tail-dose-sweep-0.1.0",
             "GDMA_EOF_GEOMETRY_1052_TAIL_DOSE_SWEEP_V1"),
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
