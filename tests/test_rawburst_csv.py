from __future__ import annotations

import csv
import hashlib
import json
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst_csv import CSV_COLUMNS, export_cap20_csv  # noqa: E402
from sdr8266.rawburst_replay import (  # noqa: E402
    CAP20_CONVENTION,
    CAP20_ENCODING,
    CAP20_NORMALIZATION,
)


def _word(code_a: int, code_b: int) -> int:
    return ((code_b & 0x3FF) << 10) | (code_a & 0x3FF)


def _pack_cap20(words: list[int]) -> bytes:
    packed = sum((word & 0xFFFFF) << (20 * index)
                 for index, word in enumerate(words))
    return packed.to_bytes((20 * len(words) + 7) // 8, "little")


class RawBurstCsvExportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.payload_path = self.root / "capture.cap20"
        self.payload = _pack_cap20([_word(-512, 511), _word(7, -13), _word(1, 0)])
        self.payload_path.write_bytes(self.payload)
        self.receipt_path = Path(f"{self.payload_path}.capture.json")
        self.receipt = {
            "result": "PASS",
            "claim_class": "PHYSICAL-FINITE-RAWBURST",
            "device_alias": "Board A",
            "device": {"firmware": "sdr8266-rawburst", "version": "0.1.6",
                       "chip": "ESP8266EX", "cpu_mhz": 80, "chip_id": "private-id"},
            "encoding": CAP20_ENCODING,
            "complex_convention": CAP20_CONVENTION,
            "normalization": CAP20_NORMALIZATION,
            "sample_rate_hz_user_supplied": 40_000_000.0,
            "sample_rate_is_physical_measurement": False,
            "sample_count": 3,
            "payload_bytes": len(self.payload),
            "payload_sha256": hashlib.sha256(self.payload).hexdigest().upper(),
            "payload_crc32_expected": f"{zlib.crc32(self.payload) & 0xFFFFFFFF:08X}",
            "payload_crc32_actual": f"{zlib.crc32(self.payload) & 0xFFFFFFFF:08X}",
            "capture_integrity_gates": {"crc32_match": True, "radio_off": True},
            "capture_end_checks": {"changed": 3, "outside": 0, "guard": 0, "radio_off": 1},
            "radio_state_after_capture": "off",
            "continuity_status": "finite snapshot; clock unmeasured",
            "channel": 1,
            "center_frequency_hz_nominal": 2_412_000_000,
            "frequency_status": "configured center; not calibrated",
            "source_off_control": False,
            "source_pll_offset_units_requested": -6,
            "receiver_pll_offset_units_requested": 0,
            "source_control": {"start": {"version": "0.1.20", "radio": "off",
                                            "chip_id": "private-source-id"}},
        }
        self._write_receipt()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _write_receipt(self) -> None:
        self.receipt_path.write_text(json.dumps(self.receipt), encoding="utf-8")

    def test_exports_signed_codes_normalized_iq_hashes_and_redacted_provenance(self):
        output = self.root / "exports" / "capture.csv"
        result = export_cap20_csv(self.payload_path, output)
        metadata_path = Path(f"{output}.json")
        with output.open("r", encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(tuple(rows[0]), CSV_COLUMNS)
        self.assertEqual(len(rows), 3)
        self.assertEqual([int(row["code_a_signed10"]) for row in rows], [-512, 7, 1])
        self.assertEqual([int(row["code_b_signed10"]) for row in rows], [511, -13, 0])
        self.assertAlmostEqual(float(rows[0]["i_normalized"]), -1.0)
        self.assertAlmostEqual(float(rows[0]["q_normalized"]), -511 / 512)

        companion_bytes = metadata_path.read_bytes()
        companion = json.loads(companion_bytes)
        self.assertEqual(companion["result"], "PASS")
        self.assertEqual(companion["csv"]["rows"], 3)
        self.assertEqual(companion["csv"]["sha256"],
                         hashlib.sha256(output.read_bytes()).hexdigest().upper())
        self.assertEqual(companion["source"]["payload_sha256"],
                         hashlib.sha256(self.payload).hexdigest().upper())
        self.assertIs(companion["sample_rate"]["is_physical_measurement"], False)
        self.assertNotIn("private-id", companion_bytes.decode("utf-8"))
        self.assertNotIn("private-source-id", companion_bytes.decode("utf-8"))
        self.assertEqual(result["sample_count"], 3)

    def test_export_refuses_to_overwrite_either_output_by_default(self):
        output = self.root / "capture.csv"
        result = export_cap20_csv(self.payload_path, output)
        self.assertEqual(result["result"], "PASS")
        with self.assertRaisesRegex(FileExistsError, "already exists"):
            export_cap20_csv(self.payload_path, output)

    def test_failed_crc_and_integrity_gate_stop_before_creating_outputs(self):
        output = self.root / "failed.csv"
        self.receipt["payload_crc32_actual"] = "00000000"
        self._write_receipt()
        with self.assertRaisesRegex(ValueError, "CRC-32"):
            export_cap20_csv(self.payload_path, output)
        self.assertFalse(output.exists())
        self.assertFalse(Path(f"{output}.json").exists())

        self.receipt["payload_crc32_actual"] = self.receipt["payload_crc32_expected"]
        self.receipt["capture_integrity_gates"]["guard_zero"] = False
        self._write_receipt()
        with self.assertRaisesRegex(ValueError, "failed integrity gates"):
            export_cap20_csv(self.payload_path, output)
        self.assertFalse(output.exists())

    def test_modified_capture_is_rejected_by_existing_hash_checked_reader(self):
        output = self.root / "modified.csv"
        self.payload_path.write_bytes(self.payload[:-1] + bytes([self.payload[-1] ^ 1]))
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            export_cap20_csv(self.payload_path, output)
        self.assertFalse(output.exists())

    def test_invalid_extensions_and_source_replacement_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "input must"):
            export_cap20_csv(self.payload_path.with_suffix(".bin"), self.root / "bad.csv")
        with self.assertRaisesRegex(ValueError, "output must"):
            export_cap20_csv(self.payload_path, self.root / "bad.txt")


if __name__ == "__main__":
    unittest.main()
