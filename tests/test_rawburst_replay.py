from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst_replay import (  # noqa: E402
    CAP20_CONVENTION,
    CAP20_ENCODING,
    CAP20_NORMALIZATION,
    read_cap20,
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

    def tearDown(self) -> None:
        self.temp.cleanup()

    def write_receipt(self) -> None:
        self.receipt_path.write_text(json.dumps(self.receipt), encoding="utf-8")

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


if __name__ == "__main__":
    unittest.main()
