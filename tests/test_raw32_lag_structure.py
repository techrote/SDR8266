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

from sdr8266.raw32_lag_structure import (  # noqa: E402
    MAX_CAPTURE_COUNT,
    MAX_LAG,
    analyze_raw32_lag_structure,
)
from sdr8266.rawburst_replay import RAW32_ENCODING, RAW32_NORMALIZATION  # noqa: E402


class Raw32LagStructureTests(unittest.TestCase):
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

    def test_lag_profiles_find_exact_recurrence_and_bit_changes(self) -> None:
        path = self.write_capture("pattern.raw32", [1, 2, 1, 4, 1])

        report = analyze_raw32_lag_structure([path], max_lag=4)

        self.assertEqual(report["schema"], "sdr8266-raw32-lag-structure/1")
        self.assertEqual(report["scientific_disposition"], "DESCRIPTIVE_ONLY")
        self.assertEqual(report["captures"][0]["payload_sha256"],
                         hashlib.sha256(path.read_bytes()).hexdigest().upper())
        lags = {item["word_lag"]: item for item in report["captures"][0]["lag_profiles"]}
        self.assertEqual(set(lags), {1, 2, 3, 4})
        self.assertEqual(lags[1]["pair_count"], 4)
        self.assertEqual(lags[1]["exact_word_match_count"], 0)
        self.assertEqual(lags[1]["hamming_distance_histogram_bits_0_to_32"][2], 4)
        self.assertEqual(lags[1]["mean_hamming_distance_bits"], 2.0)
        self.assertEqual(lags[1]["bit_change_counts_lsb_first"][:3], [4, 2, 2])
        self.assertEqual(lags[2]["exact_word_match_count"], 2)
        self.assertAlmostEqual(lags[2]["exact_word_match_fraction"], 2 / 3)
        self.assertEqual(lags[2]["hamming_distance_histogram_bits_0_to_32"][0], 2)
        self.assertAlmostEqual(lags[2]["mean_hamming_distance_bits"], 2 / 3)
        self.assertEqual(sum(lags[2]["hamming_distance_histogram_bits_0_to_32"]), 3)
        self.assertEqual(len(report["implementation_sha256"]), 3)

    def test_constant_words_match_at_every_available_lag(self) -> None:
        path = self.write_capture("constant.raw32", [0xABCD0123] * 6)

        report = analyze_raw32_lag_structure([path], max_lag=MAX_LAG)

        lags = report["captures"][0]["lag_profiles"]
        self.assertEqual(len(lags), 5)
        for profile in lags:
            self.assertEqual(profile["exact_word_match_fraction"], 1.0)
            self.assertEqual(profile["mean_hamming_distance_bits"], 0.0)
            self.assertEqual(profile["hamming_distance_histogram_bits_0_to_32"][0],
                             profile["pair_count"])

    def test_single_word_capture_has_no_lagged_pairs(self) -> None:
        path = self.write_capture("one.raw32", [0x89ABCDEF])

        report = analyze_raw32_lag_structure([path])

        self.assertEqual(report["captures"][0]["sample_count"], 1)
        self.assertEqual(report["captures"][0]["lag_profiles"], [])

    def test_tampered_payload_is_rejected_by_capture_integrity_validation(self) -> None:
        path = self.write_capture("tampered.raw32", [1, 2, 3])
        path.write_bytes(path.read_bytes()[:-1] + b"\xFF")

        with self.assertRaisesRegex(ValueError, "CRC-32"):
            analyze_raw32_lag_structure([path])

    def test_input_count_and_lag_bounds_are_enforced(self) -> None:
        with self.assertRaisesRegex(ValueError, "at least one"):
            analyze_raw32_lag_structure([])
        with self.assertRaisesRegex(ValueError, f"at most {MAX_CAPTURE_COUNT}"):
            analyze_raw32_lag_structure([self.root / "missing.raw32"] * (MAX_CAPTURE_COUNT + 1))
        for bad in (0, MAX_LAG + 1, True, 1.5):
            with self.subTest(max_lag=bad), self.assertRaisesRegex(ValueError, "max_lag"):
                analyze_raw32_lag_structure([self.root / "missing.raw32"], bad)

    def test_report_does_not_add_physical_time_or_sample_meaning_claims(self) -> None:
        path = self.write_capture("opaque.raw32", [0, 1, 3, 7])

        serialized = json.dumps(analyze_raw32_lag_structure([path]))

        self.assertNotIn("sample_rate_hz", serialized)
        self.assertNotIn("frequency_hz", serialized)
        self.assertIn("No ADC", serialized)
        self.assertIn("word-index difference", serialized)
        self.assertIn("DESCRIPTIVE_ONLY", serialized)


if __name__ == "__main__":
    unittest.main()
