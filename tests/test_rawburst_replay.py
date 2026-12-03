from __future__ import annotations

import hashlib
import json
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst_replay import (  # noqa: E402
    CAP20_CONVENTION,
    CAP20_ENCODING,
    CAP20_NORMALIZATION,
    read_cap20,
    RAW32_ENCODING,
    RAW32_NORMALIZATION,
    _raw32_prefill_crc32,
    read_raw32,
)


def _pack_cap20(words: list[int]) -> bytes:
    packed = sum((word & 0xFFFFF) << (20 * index)
                 for index, word in enumerate(words))
    return packed.to_bytes((20 * len(words) + 7) // 8, "little")


def _word(i: int, q_code: int) -> int:
    return ((q_code & 0x3FF) << 10) | (i & 0x3FF)


class RawBurstReplayTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.payload_path = self.root / "capture.cap20"
        self.payload = _pack_cap20([_word(-512, 511), _word(7, -13), _word(1, 0)])
        self.payload_path.write_bytes(self.payload)
        self.receipt_path = Path(f"{self.payload_path}.capture.json")
        self.receipt = {
            "result": "PASS",
            "encoding": CAP20_ENCODING,
            "complex_convention": CAP20_CONVENTION,
            "normalization": CAP20_NORMALIZATION,
            "sample_rate_hz_user_supplied": 40_000_000.0,
            "sample_rate_is_physical_measurement": False,
            "sample_count": 3,
            "payload_bytes": len(self.payload),
            "payload_sha256": hashlib.sha256(self.payload).hexdigest().upper(),
            "radio_state_after_capture": "off",
            "continuity_status": "finite snapshot; clock unmeasured",
            "claim_class": "PHYSICAL-FINITE-RAWBURST",
            "center_frequency_hz_nominal": 2_412_000_000,
            "frequency_status": "configured center; not calibrated",
        }
        self.write_receipt()

        self.raw32_path = self.root / "capture.raw32"
        self.raw32_payload = b"".join(struct.pack(
            "<I", (0x5AA << 20) | _word(i, q))
            for i, q in ((-512, 511), (7, -13), (1, 0)))
        self.raw32_path.write_bytes(self.raw32_payload)
        self.raw32_receipt_path = Path(f"{self.raw32_path}.capture.json")
        self.raw32_receipt = {
            "result": "PASS",
            "encoding": RAW32_ENCODING,
            "complex_convention": CAP20_CONVENTION,
            "normalization": RAW32_NORMALIZATION,
            "sample_rate_hz_user_supplied": 40_000_000.0,
            "sample_rate_is_physical_measurement": False,
            "sample_count": 3,
            "payload_bytes": len(self.raw32_payload),
            "payload_crc32_expected": f"{zlib.crc32(self.raw32_payload) & 0xFFFFFFFF:08X}",
            "payload_crc32_actual": f"{zlib.crc32(self.raw32_payload) & 0xFFFFFFFF:08X}",
            "payload_crc32_algorithm": "CRC-32/ISO-HDLC over all four little-endian bytes per sample word",
            "payload_sha256": hashlib.sha256(self.raw32_payload).hexdigest().upper(),
            "radio_state_after_capture": "off",
            "continuity_status": "finite snapshot; clock unmeasured",
            "capture_sequence": 7,
            "received_sample_count": 3,
            "capture_end_checks": {"changed": 3, "outside": 0, "guard": 0, "radio_off": 1},
            "device": {
                "firmware": "sdr8266-rawburst", "version": "0.1.7",
                "chip": "ESP8266EX", "cpu_mhz": 80,
                "flash_bytes": 4_194_304, "capture_map_safe": True,
                "raw32_capable": True, "raw32_encoding": RAW32_ENCODING,
            },
            "claim_class": "PHYSICAL-FINITE-RAWBURST",
            "center_frequency_hz_nominal": 2_412_000_000,
            "frequency_status": "configured center; not calibrated",
        }
        self.write_raw32_receipt()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def write_receipt(self) -> None:
        self.receipt_path.write_text(json.dumps(self.receipt), encoding="utf-8")

    def write_raw32_receipt(self) -> None:
        self.raw32_receipt_path.write_text(
            json.dumps(self.raw32_receipt), encoding="utf-8")

    def test_valid_capture_decodes_and_preserves_unmeasured_metadata(self) -> None:
        iq, metadata = read_cap20(self.payload_path)

        expected = np.asarray([
            complex(-1.0, -511 / 512),
            complex(7 / 512, 13 / 512),
            complex(1 / 512, 0.0),
        ], dtype=np.complex64)
        np.testing.assert_array_equal(iq, expected)
        self.assertEqual(metadata["sample_rate_hz"], 40_000_000.0)
        self.assertIs(metadata["sample_rate_is_physical_measurement"], False)
        self.assertEqual(metadata["sample_rate_basis"],
                         "user-supplied; physical sample clock unmeasured")
        self.assertEqual(metadata["continuity_status"], self.receipt["continuity_status"])
        self.assertEqual(metadata["source_payload_sha256"], self.receipt["payload_sha256"])
        self.assertEqual(metadata["decode"]["padding_bits"], 4)
        self.assertEqual(metadata["source_capture_receipt"], self.receipt)

    def test_missing_receipt_fails_closed(self) -> None:
        self.receipt_path.unlink()
        with self.assertRaisesRegex(ValueError, "receipt is required"):
            read_cap20(self.payload_path)

    def test_non_pass_receipt_fails_closed(self) -> None:
        self.receipt["result"] = "INCONCLUSIVE"
        self.write_receipt()
        with self.assertRaisesRegex(ValueError, "result PASS"):
            read_cap20(self.payload_path)

    def test_wrong_encoding_or_complex_convention_fails_closed(self) -> None:
        for key, value, message in (
            ("encoding", "raw32-le", "encoding"),
            ("complex_convention", "I=A/512, Q=B/512", "convention"),
            ("normalization", "calibrated volts", "normalization"),
        ):
            with self.subTest(field=key):
                original = self.receipt[key]
                self.receipt[key] = value
                self.write_receipt()
                with self.assertRaisesRegex(ValueError, message):
                    read_cap20(self.payload_path)
                self.receipt[key] = original

    def test_count_rate_radio_state_and_continuity_are_validated(self) -> None:
        bad_values = (
            ("sample_count", 0, "sample_count"),
            ("sample_count", True, "sample_count"),
            ("sample_count", 2049, "sample_count"),
            ("sample_rate_hz_user_supplied", float("inf"), "finite and positive"),
            ("sample_rate_is_physical_measurement", True, "unmeasured"),
            ("radio_state_after_capture", "on", "radio-off"),
            ("continuity_status", "", "continuity"),
            ("payload_bytes", len(self.payload) + 1, "payload length"),
        )
        for key, value, message in bad_values:
            with self.subTest(field=key, value=value):
                original = self.receipt[key]
                self.receipt[key] = value
                self.write_receipt()
                with self.assertRaisesRegex(ValueError, message):
                    read_cap20(self.payload_path)
                self.receipt[key] = original

    def test_payload_hash_detects_modified_capture(self) -> None:
        self.payload_path.write_bytes(self.payload[:-1] + bytes([self.payload[-1] ^ 1]))
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            read_cap20(self.payload_path)

    def test_payload_size_must_match_receipt_and_sample_count(self) -> None:
        self.payload_path.write_bytes(self.payload[:-1])
        self.receipt["payload_bytes"] = len(self.payload) - 1
        self.receipt["payload_sha256"] = hashlib.sha256(self.payload[:-1]).hexdigest()
        self.write_receipt()
        with self.assertRaisesRegex(ValueError, "receipt payload length"):
            read_cap20(self.payload_path)

    def test_nonzero_trailing_pad_bits_are_rejected(self) -> None:
        modified = self.payload[:-1] + bytes([self.payload[-1] | 0xF0])
        self.payload_path.write_bytes(modified)
        self.receipt["payload_sha256"] = hashlib.sha256(modified).hexdigest()
        self.write_receipt()
        with self.assertRaisesRegex(ValueError, "pad bits"):
            read_cap20(self.payload_path)

    def test_only_cap20_extension_is_accepted(self) -> None:
        wrong_path = self.root / "capture.bin"
        wrong_path.write_bytes(self.payload)
        with self.assertRaisesRegex(ValueError, r"\.cap20"):
            read_cap20(wrong_path)

    def test_valid_raw32_capture_checks_crc_hash_and_decodes_only_low20(self) -> None:
        iq, metadata = read_raw32(self.raw32_path)
        expected = np.asarray([
            complex(-1.0, -511 / 512),
            complex(7 / 512, 13 / 512),
            complex(1 / 512, 0.0),
        ], dtype=np.complex64)
        np.testing.assert_array_equal(iq, expected)
        self.assertEqual(metadata["capture_sequence"], 7)
        self.assertEqual(metadata["decode"]["pre_capture_sentinel_upper_twelve_bits_match_count"], 3)
        self.assertIn("opaque", metadata["decode"]["upper_word_bits_interpretation"])
        self.assertFalse(metadata["sample_rate_is_physical_measurement"])

    def test_raw32_019_ready_go_capture_replays_with_source_off_receipts(self) -> None:
        prefill_crc = f"{_raw32_prefill_crc32('5AA', 7):08X}"
        self.raw32_receipt["device"].update({
            "version": "0.1.9", "raw32_prepare_go": True,
            "raw32_ready_lease_ms": 1500,
        })
        self.raw32_receipt["source_off_control"] = True
        self.raw32_receipt["source_rf_stimulus_commanded_by_capture_host"] = False
        self.raw32_receipt["source_state_gate"] = {"result": "PASS"}
        self.raw32_receipt["source_off_status"] = {
            "before_receiver_init": {"radio": "off"},
            "after_receiver_prepare": {"radio": "off"},
            "after_capture": {"result": "PASS", "radio_off_verified": True,
                               "firmware": {"radio": "off"}},
            "radio_off_verified": True,
        }
        self.raw32_receipt["raw32_prepare_go"] = {
            "go_attempted": True, "go_write_complete": True,
            "ready": {"result": "READY", "sequence": 7,
                      "nonce": "1234ABCD", "prefill": "5AA",
                      "prefill_crc32": prefill_crc,
                      "prefill_crc32_host_expected": prefill_crc},
            "ready_wire_fields": {
                "seq": "7", "nonce": "1234ABCD", "count": "3",
                "prefill": "5AA", "crc32": prefill_crc, "lease_ms": "1500",
                "prefill_words": "2048", "prefill_mismatches": "0",
            },
            "end_wire_fields": {
                "seq": "7", "nonce": "1234ABCD", "changed": "3",
                "outside": "0", "guard": "0", "radio_off": "1",
                "prefill": "5AA", "prefill_words": "2048",
                "prefill_mismatches": "0", "prefill_crc32": prefill_crc,
            },
            "trailer_sequence": 7, "trailer_nonce": "1234ABCD",
            "source_association_scope": "source-off checked before and after capture",
        }
        self.write_raw32_receipt()
        iq, metadata = read_raw32(self.raw32_path)
        self.assertEqual(iq.size, 3)
        self.assertEqual(metadata["capture_sequence"], 7)
        self.assertEqual(metadata["source_capture_receipt"]["device"]["version"], "0.1.9")

        self.raw32_receipt["raw32_prepare_go"]["end_wire_fields"]["prefill_crc32"] = "00000000"
        self.write_raw32_receipt()
        with self.assertRaisesRegex(ValueError, "one-shot READY/GO token and trailer"):
            read_raw32(self.raw32_path)

        self.raw32_receipt["raw32_prepare_go"]["end_wire_fields"]["prefill_crc32"] = prefill_crc
        self.raw32_receipt["source_state_gate"]["result"] = "FAIL"
        self.write_raw32_receipt()
        with self.assertRaisesRegex(ValueError, "source-off control"):
            read_raw32(self.raw32_path)

    def test_raw32_requires_receipt_and_matching_extension(self) -> None:
        self.raw32_receipt_path.unlink()
        with self.assertRaisesRegex(ValueError, "receipt is required"):
            read_raw32(self.raw32_path)
        wrong_path = self.root / "capture.bin"
        wrong_path.write_bytes(self.raw32_payload)
        with self.assertRaisesRegex(ValueError, r"\.raw32"):
            read_raw32(wrong_path)

    def test_raw32_rejects_bad_crc_hash_size_and_capture_end_checks(self) -> None:
        self.raw32_receipt["payload_crc32_expected"] = "00000000"
        self.raw32_receipt["payload_crc32_actual"] = "00000000"
        self.write_raw32_receipt()
        with self.assertRaisesRegex(ValueError, "CRC-32"):
            read_raw32(self.raw32_path)
        self.raw32_receipt["payload_crc32_expected"] = f"{zlib.crc32(self.raw32_payload) & 0xFFFFFFFF:08X}"
        self.raw32_receipt["payload_crc32_actual"] = self.raw32_receipt["payload_crc32_expected"]

        changed = self.raw32_payload[:-1] + bytes([self.raw32_payload[-1] ^ 1])
        self.raw32_path.write_bytes(changed)
        self.raw32_receipt["payload_crc32_expected"] = f"{zlib.crc32(changed) & 0xFFFFFFFF:08X}"
        self.raw32_receipt["payload_crc32_actual"] = self.raw32_receipt["payload_crc32_expected"]
        self.write_raw32_receipt()
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            read_raw32(self.raw32_path)

        self.raw32_path.write_bytes(self.raw32_payload[:-1])
        with self.assertRaisesRegex(ValueError, "payload length"):
            read_raw32(self.raw32_path)
        self.raw32_path.write_bytes(self.raw32_payload)
        self.raw32_receipt["capture_end_checks"]["guard"] = 1
        self.write_raw32_receipt()
        with self.assertRaisesRegex(ValueError, "capture-end checks"):
            read_raw32(self.raw32_path)


if __name__ == "__main__":
    unittest.main()
