from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "specimens" / "s3-psram-probe" / "gdma-eof-geometry-1052-boundary-microcut-sweep"
sys.path.insert(0, str(PROJECT))
import capture_gdma_geometry_1052 as CAPTURE

SUMMARY_PATH = PROJECT / "summarize_fixed_offset_cut_sweep.py"
SPEC = importlib.util.spec_from_file_location("s3_gdma_boundary_microcut_summary", SUMMARY_PATH)
SUMMARY = importlib.util.module_from_spec(SPEC)
assert SPEC is not None and SPEC.loader is not None
SPEC.loader.exec_module(SUMMARY)


class BoundaryMicrocutSweepTests(unittest.TestCase):
    def test_raw_hash_metrics_exclude_empty_timeout_pairs(self):
        byte_pair = SUMMARY.compare_raw_segment_hashes(["AA", "BB"], ["AA", "BB"])
        empty_pair = SUMMARY.compare_raw_segment_hashes([], [])
        asymmetric_pair = SUMMARY.compare_raw_segment_hashes(["AA"], [])

        self.assertEqual(byte_pair, {
            "raw_data_available": True,
            "raw_data_presence_equal": True,
            "raw_hashes_equal": True,
        })
        self.assertEqual(empty_pair, {
            "raw_data_available": False,
            "raw_data_presence_equal": True,
            "raw_hashes_equal": False,
        })
        self.assertEqual(asymmetric_pair, {
            "raw_data_available": False,
            "raw_data_presence_equal": False,
            "raw_hashes_equal": False,
        })

        metrics = SUMMARY.raw_pair_metrics([byte_pair, empty_pair])
        self.assertEqual(metrics, {
            "pair_count": 2,
            "raw_data_pair_count": 1,
            "no_raw_data_pair_count": 1,
            "raw_data_presence_mismatch_count": 0,
            "raw_hash_match_count": 1,
        })

    def test_preregistered_matrix_has_every_geometry_in_both_domains(self):
        self.assertEqual(CAPTURE.ANALYZER_VERSION, "boundary-microcut-capture-analyzer-0.1.1")
        self.assertEqual(CAPTURE.BURST_SIZES, (32,))
        self.assertEqual(CAPTURE.FIXED_DESTINATION_OFFSET, 64)
        self.assertEqual(CAPTURE.SHARED_GAP_BACKING_BYTES, 1152)
        self.assertEqual(CAPTURE.FIRST_SEGMENT_CUTS, (29, 30, 31, 32, 33, 34))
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

    def test_target_timeout_is_terminal_and_not_misreported_as_host_timeout(self):
        geometry = "g29-1023-gap64"
        command_id = 77
        result = {
            "type": "result",
            "command_id": command_id,
            "geometry_id": geometry,
            "memory_domain": "internal_to_internal",
            "eof_mode": "terminal",
            "destination_phase_bytes": 0,
            "source_phase_bytes": 0,
            "result": "TIMEOUT",
            "repetitions_requested": 1,
            "repetitions_completed": 0,
            "bytes_per_transfer": CAPTURE.TRANSFER_BYTES,
            "burst_bytes": 32,
            "bytes_accounted_total": 0,
            "expected_bytes_total": 0,
            "bytes_matched_total": 0,
            "bytes_sentinel_total": 0,
            "bytes_other_total": 0,
            "rx_descriptor_lengths": list(CAPTURE.GEOMETRIES[geometry]),
            "rx_done_callback_total": 0,
            "rx_eof_total": 0,
            "tx_eof_total": 0,
            "rx_error_total": 0,
            "tx_error_total": 0,
            "timeout": True,
            "radio_initialized": False,
        }
        line = ("DMPROBE " + json.dumps(result) + "\n").encode("ascii")

        class FakePort:
            def __init__(self):
                self.lines = [line]
                self.writes = []

            def write(self, value):
                self.writes.append(value)

            def flush(self):
                pass

            def readline(self):
                if not self.lines:
                    raise AssertionError("capture waited after receiving terminal TIMEOUT")
                return self.lines.pop(0)

        port = FakePort()
        records = CAPTURE.capture_case(port, "sram", geometry, 32, 0, command_id)
        analysis = CAPTURE.analyze_case("sram", geometry, 32, 0, command_id, records)
        self.assertEqual(port.writes, [b"RUN SRAM 32 0 g29-1023-gap64 77\n"])
        self.assertEqual([record.get("type") for record in records], ["result"])
        self.assertEqual(analysis["result"], "FAIL")
        self.assertEqual(analysis["target_result"], "TIMEOUT")
        self.assertEqual(analysis["validation_issues"], [])
        self.assertEqual(analysis["raw_data_segments"], [])
        self.assertIsNone(analysis["completion"])
        self.assertIsNone(analysis["shared_gap"]["canary_intact"])

    def test_timeout_with_mismatched_descriptor_accounting_is_inconclusive(self):
        geometry = "g30-1022"
        command_id = 78
        record = {
            "type": "result",
            "command_id": command_id,
            "geometry_id": geometry,
            "memory_domain": "internal_to_internal",
            "eof_mode": "terminal",
            "destination_phase_bytes": 0,
            "source_phase_bytes": 0,
            "result": "TIMEOUT",
            "repetitions_requested": 1,
            "repetitions_completed": 0,
            "bytes_per_transfer": CAPTURE.TRANSFER_BYTES,
            "burst_bytes": 32,
            "bytes_accounted_total": 0,
            "expected_bytes_total": 0,
            "bytes_matched_total": 0,
            "bytes_sentinel_total": 0,
            "bytes_other_total": 0,
            "rx_descriptor_lengths": [29, 1023],
            "rx_done_callback_total": 0,
            "rx_eof_total": 0,
            "tx_eof_total": 0,
            "rx_error_total": 0,
            "tx_error_total": 0,
            "timeout": True,
            "radio_initialized": False,
        }
        analysis = CAPTURE.analyze_case("sram", geometry, 32, 0, command_id, [record])
        self.assertEqual(analysis["result"], "INCONCLUSIVE")
        self.assertEqual(analysis["target_result"], "TIMEOUT")
        self.assertTrue(any("rx_descriptor_lengths" in issue
                            for issue in analysis["validation_issues"]))


if __name__ == "__main__":
    unittest.main()
