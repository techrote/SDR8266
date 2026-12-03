from __future__ import annotations

import hashlib
import json
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.raw32_inspector import (
    MAX_CAPTURE_COUNT,
    inspect_raw32_captures,
    validate_report_destination,
)
from sdr8266.rawburst_replay import RAW32_ENCODING, RAW32_NORMALIZATION


class Raw32InspectorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def write_capture(self, name: str, words: list[int], sequence: int = 1) -> Path:
        payload = b"".join(struct.pack("<I", word) for word in words)
        path = self.root / name
        path.write_bytes(payload)
        crc = f"{zlib.crc32(payload) & 0xFFFFFFFF:08X}"
        receipt = {
            "result": "PASS",
            "encoding": RAW32_ENCODING,
            "complex_convention": "I=A/512, Q=-B/512",
            "normalization": RAW32_NORMALIZATION,
            "sample_rate_hz_user_supplied": 40_000_000,
            "sample_rate_is_physical_measurement": False,
            "continuity_status": "finite snapshot; clock unmeasured",
            "radio_state_after_capture": "off",
            "sample_count": len(words),
            "received_sample_count": len(words),
            "capture_sequence": sequence,
            "source_off_control": False,
            "source_rf_stimulus_commanded_by_capture_host": sequence == 2,
            "payload_bytes": len(payload),
            "payload_crc32_expected": crc,
            "payload_crc32_actual": crc,
            "payload_crc32_algorithm": (
                "CRC-32/ISO-HDLC over all four little-endian bytes per sample word"),
            "payload_sha256": hashlib.sha256(payload).hexdigest().upper(),
            "capture_end_checks": {
                "changed": len(words), "outside": 0, "guard": 0, "radio_off": 1,
            },
            "device": {
                "firmware": "sdr8266-rawburst",
                "version": "0.1.7",
                "chip": "ESP8266EX",
                "flash_bytes": 4_194_304,
                "cpu_mhz": 80,
                "capture_map_safe": True,
                "raw32_capable": True,
                "raw32_encoding": RAW32_ENCODING,
            },
        }
        Path(f"{path}.capture.json").write_text(
            json.dumps(receipt, indent=2), encoding="utf-8")
        return path

    def test_word_histogram_bit_planes_and_runs_preserve_little_endian_words(self) -> None:
        path = self.write_capture(
            "words.raw32", [0x00000001, 0x00000001, 0x00000001,
                            0x80000000, 0x7FFFFFFF, 0x00000001])

        report = inspect_raw32_captures([path])
        capture = report["captures"][0]
        words = capture["transport_words"]

        self.assertEqual(capture["sample_count"], 6)
        self.assertEqual(words["byte_order"], "little-endian")
        self.assertEqual(words["distinct_word_count"], 3)
        histogram = {item["word_hex"]: item["count"] for item in words["histogram"]}
        self.assertEqual(histogram["0x00000001"], 4)
        self.assertEqual(histogram["0x80000000"], 1)
        self.assertEqual(histogram["0x7FFFFFFF"], 1)
        planes = {item["bit_index_lsb0"]: item for item in words["bit_planes_lsb_first"]}
        self.assertEqual(planes[0]["set_count"], 5)
        self.assertEqual(planes[0]["transitions_between_adjacent_word_indices"], 2)
        self.assertEqual(planes[31]["set_count"], 1)
        self.assertEqual(planes[31]["transitions_between_adjacent_word_indices"], 2)
        self.assertEqual(words["repeated_word_runs"]["longest_equal_word_run"], 3)
        self.assertEqual(words["repeated_word_runs"]["longest_run_start_word_index"], 0)
        self.assertEqual(words["repeated_word_runs"]["repeated_adjacent_word_pairs"], 2)
        self.assertNotIn("sample_rate_hz", json.dumps(report))
        self.assertNotIn("ADC", json.dumps(report))
        self.assertTrue(all(len(value) == 64
                            for value in report["implementation_sha256"].values()))

    def test_pairwise_metrics_compare_histograms_without_alignment(self) -> None:
        first = self.write_capture("first.raw32", [0x00, 0x01], sequence=1)
        second = self.write_capture("second.raw32", [0x00, 0x00], sequence=2)

        report = inspect_raw32_captures([first, second])
        contrast = report["pairwise_distribution_contrasts"][0]
        self.assertEqual(contrast["capture_a"], "first.raw32")
        self.assertEqual(contrast["capture_b"], "second.raw32")
        self.assertAlmostEqual(contrast["word_distribution_total_variation"], 0.5)
        self.assertFalse(report["thresholds_applied"])
        self.assertTrue(contrast["firmware_profile_matches"])
        self.assertFalse(contrast["declared_capture_condition_flags_match"])

    def test_duplicate_payloads_are_identified_as_nonindependent_files(self) -> None:
        path = self.write_capture("same.raw32", [0x10, 0x20], sequence=1)

        report = inspect_raw32_captures([path, path])

        self.assertEqual(report["duplicate_payload_groups"], [{
            "payload_sha256": hashlib.sha256(path.read_bytes()).hexdigest().upper(),
            "captures": [
                {"capture_index": 0, "payload_file": "same.raw32"},
                {"capture_index": 1, "payload_file": "same.raw32"},
            ],
        }])
        self.assertEqual(report["pairwise_distribution_contrasts"][0][
            "word_distribution_total_variation"], 0.0)

    def test_receipt_hash_and_crc_validation_reject_tampered_payload(self) -> None:
        path = self.write_capture("tampered.raw32", [0x12345678, 0x89ABCDEF])
        path.write_bytes(path.read_bytes()[:-1] + b"\x00")

        with self.assertRaisesRegex(ValueError, "CRC-32"):
            inspect_raw32_captures([path])

    def test_empty_capture_list_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "at least one"):
            inspect_raw32_captures([])

    def test_comparison_count_is_bounded_before_any_capture_is_opened(self) -> None:
        with self.assertRaisesRegex(ValueError, f"at most {MAX_CAPTURE_COUNT}"):
            inspect_raw32_captures([Path("missing.raw32")] * (MAX_CAPTURE_COUNT + 1))

    def test_report_destination_cannot_replace_payload_or_sidecar(self) -> None:
        path = self.write_capture("protected.raw32", [0x10, 0x20])
        original_payload = path.read_bytes()
        sidecar = Path(f"{path}.capture.json")
        original_sidecar = sidecar.read_bytes()

        for protected in (path, sidecar):
            with self.subTest(protected=protected), self.assertRaisesRegex(
                    ValueError, "must not replace"):
                validate_report_destination(protected, [path])

        self.assertEqual(path.read_bytes(), original_payload)
        self.assertEqual(sidecar.read_bytes(), original_sidecar)
        self.assertEqual(validate_report_destination(self.root / "report.json", [path]),
                         (self.root / "report.json").resolve())


if __name__ == "__main__":
    unittest.main()
