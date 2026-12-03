from __future__ import annotations

import csv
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

from sdr8266.rawburst_raw32_csv import CSV_COLUMNS, export_raw32_csv  # noqa: E402
from sdr8266.rawburst_replay import (  # noqa: E402
    CAP20_CONVENTION,
    RAW32_ENCODING,
    RAW32_NORMALIZATION,
)


def _word(code_a: int, code_b: int, upper: int) -> int:
    return ((upper & 0xFFF) << 20) | ((code_b & 0x3FF) << 10) | (code_a & 0x3FF)


class RawBurstRaw32CsvExportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.payload_path = self.root / "capture.raw32"
        self.words = [
            _word(-512, 511, 0x5AA),
            _word(7, -13, 0x123),
            _word(1, 0, 0x5AA),
        ]
        self.payload = b"".join(struct.pack("<I", word) for word in self.words)
        self.payload_path.write_bytes(self.payload)
        self.receipt_path = Path(f"{self.payload_path}.capture.json")
        crc = f"{zlib.crc32(self.payload) & 0xFFFFFFFF:08X}"
        self.receipt = {
            "result": "PASS",
            "claim_class": "PHYSICAL-FINITE-RAWBURST",
            "device_alias": "Board A",
            "device": {
                "firmware": "sdr8266-rawburst",
                "version": "0.1.7",
                "chip": "ESP8266EX",
                "cpu_mhz": 80,
                "flash_bytes": 4_194_304,
                "capture_map_safe": True,
                "raw32_capable": True,
                "raw32_encoding": RAW32_ENCODING,
                "chip_id": "private-chip-id",
                "flash_chip_id": "private-flash-id",
            },
            "encoding": RAW32_ENCODING,
            "complex_convention": CAP20_CONVENTION,
            "normalization": RAW32_NORMALIZATION,
            "payload_crc32_algorithm": (
                "CRC-32/ISO-HDLC over all four little-endian bytes per sample word"
            ),
            "sample_rate_hz_user_supplied": 40_000_000.0,
            "sample_rate_is_physical_measurement": False,
            "sample_count": len(self.words),
            "received_sample_count": len(self.words),
            "payload_bytes": len(self.payload),
            "payload_sha256": hashlib.sha256(self.payload).hexdigest().upper(),
            "payload_crc32_expected": crc,
            "payload_crc32_actual": crc,
            "capture_end_checks": {
                "changed": len(self.words),
                "outside": 0,
                "guard": 0,
                "radio_off": 1,
            },
            "radio_state_after_capture": "off",
            "continuity_status": "finite snapshot; sample clock unmeasured",
            "capture_sequence": 4,
            "center_frequency_hz_nominal": 2_412_000_000,
            "frequency_status": "configured center; not calibrated",
        }
        self._write_receipt()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _write_receipt(self) -> None:
        self.receipt_path.write_text(json.dumps(self.receipt), encoding="utf-8")

    def test_exports_one_word_per_row_and_binds_payload_and_receipt_hashes(self) -> None:
        output = self.root / "exports" / "capture.csv"
        result = export_raw32_csv(self.payload_path, output)
        with output.open("r", encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(tuple(rows[0]), CSV_COLUMNS)
        self.assertEqual(len(rows), 3)
        self.assertEqual([int(row["sample_index"]) for row in rows], [0, 1, 2])
        self.assertEqual([int(row["raw_word_uint32"]) for row in rows], self.words)
        self.assertEqual([row["raw_word_hex"] for row in rows],
                         [f"0x{word:08X}" for word in self.words])
        self.assertEqual([int(row["code_a_signed10"]) for row in rows], [-512, 7, 1])
        self.assertEqual([int(row["code_b_signed10"]) for row in rows], [511, -13, 0])
        self.assertAlmostEqual(float(rows[0]["i_normalized"]), -1.0)
        self.assertAlmostEqual(float(rows[0]["q_normalized"]), -511 / 512)
        self.assertEqual([int(row["upper_12_bits_value"]) for row in rows],
                         [0x5AA, 0x123, 0x5AA])
        self.assertEqual([row["upper_12_bits_hex"] for row in rows],
                         ["0x5AA", "0x123", "0x5AA"])
        self.assertEqual([row["upper_12_bits_matches_0x5AA"] for row in rows],
                         ["True", "False", "True"])

        metadata_path = Path(f"{output}.json")
        companion_bytes = metadata_path.read_bytes()
        companion = json.loads(companion_bytes)
        self.assertEqual(companion["result"], "PASS")
        self.assertEqual(companion["csv"]["rows"], len(self.words))
        self.assertEqual(companion["csv"]["sha256"],
                         hashlib.sha256(output.read_bytes()).hexdigest().upper())
        self.assertEqual(companion["source"]["payload_sha256"],
                         hashlib.sha256(self.payload).hexdigest().upper())
        self.assertEqual(companion["source"]["capture_receipt_sha256"],
                         hashlib.sha256(self.receipt_path.read_bytes()).hexdigest().upper())
        self.assertEqual(result["source_capture_receipt_sha256"],
                         companion["source"]["capture_receipt_sha256"])
        self.assertIs(companion["sample_rate"]["is_physical_measurement"], False)
        self.assertIn("user-supplied", companion["sample_rate"]["interpretation"])
        self.assertIn("not calibrated RF amplitude", companion["csv"]["normalization"])
        self.assertIn("opaque", companion["csv"]["upper_bits"])
        metadata_text = companion_bytes.decode("utf-8")
        self.assertNotIn("private-chip-id", metadata_text)
        self.assertNotIn("private-flash-id", metadata_text)
        self.assertEqual(result["sample_count"], 3)

    def test_refuses_overwrite_unless_explicitly_enabled(self) -> None:
        output = self.root / "capture.csv"
        export_raw32_csv(self.payload_path, output)
        metadata_path = Path(f"{output}.json")
        original_csv = output.read_bytes()
        original_metadata = metadata_path.read_bytes()
        output.write_bytes(b"manually changed csv")
        metadata_path.write_bytes(b"manually changed json")
        with self.assertRaisesRegex(FileExistsError, "already exists"):
            export_raw32_csv(self.payload_path, output)
        self.assertEqual(output.read_bytes(), b"manually changed csv")
        self.assertEqual(metadata_path.read_bytes(), b"manually changed json")

        export_raw32_csv(self.payload_path, output, overwrite=True)
        self.assertEqual(output.read_bytes(), original_csv)
        self.assertEqual(metadata_path.read_bytes(), original_metadata)

    def test_tampered_receipt_is_rejected_before_outputs_are_created(self) -> None:
        output = self.root / "tampered-receipt.csv"
        self.receipt["payload_crc32_actual"] = "00000000"
        self._write_receipt()
        with self.assertRaisesRegex(ValueError, "CRC-32"):
            export_raw32_csv(self.payload_path, output)
        self.assertFalse(output.exists())
        self.assertFalse(Path(f"{output}.json").exists())

    def test_tampered_payload_is_rejected_before_outputs_are_created(self) -> None:
        output = self.root / "tampered-payload.csv"
        tampered = self.payload[:-1] + bytes([self.payload[-1] ^ 1])
        self.payload_path.write_bytes(tampered)
        with self.assertRaisesRegex(ValueError, "CRC-32|SHA-256"):
            export_raw32_csv(self.payload_path, output)
        self.assertFalse(output.exists())
        self.assertFalse(Path(f"{output}.json").exists())


if __name__ == "__main__":
    unittest.main()
