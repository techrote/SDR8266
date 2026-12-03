from __future__ import annotations

import copy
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

from sdr8266 import rawburst_bank
from sdr8266.raw32_bank_q import BankQError, analyze_bank
from sdr8266.tx021_reference import analyze_raw32_bytes

ROWS = 32
SAMPLES = 64
FIRST_SEQ = 41
NONCE = "A1B2C3D4"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _crc(data: bytes) -> str:
    return f"{zlib.crc32(data) & 0xFFFFFFFF:08X}"


def _fixture(directory: Path) -> tuple[Path, Path, Path, bytes, bytes, dict]:
    payload_path = directory / "bank.raw32"
    metadata_path = directory / "bank.metadata.bin"
    sidecar_path = directory / "bank.bank.json"

    metadata = bytearray()
    decoded_rows = []
    words = []
    for row in range(ROWS):
        start_us = rawburst_bank.BANK_FIRST_US + row * rawburst_bank.BANK_PERIOD_US
        elapsed = 800 + row
        status = rawburst_bank.ROW_STATUS_OK
        metadata.extend(struct.pack("<IIII", start_us, elapsed, status, SAMPLES))
        decoded_rows.append({
            "row": row,
            "start_us": start_us,
            "expected_start_us": start_us,
            "lateness_us": 0,
            "elapsed_cycles": elapsed,
            "status_word": status,
            "changed": SAMPLES,
        })
        for index in range(SAMPLES):
            a = (row * 7 + index * 3) % 181 - 90
            b = (row * 11 + index * 5) % 201 - 100
            words.append((0x123 << 20) | (a & 0x3FF) | ((b & 0x3FF) << 10))
    payload = struct.pack("<2048I", *words)
    metadata_bytes = bytes(metadata)
    payload_path.write_bytes(payload)
    metadata_path.write_bytes(metadata_bytes)

    payload_crc = int(_crc(payload), 16)
    metadata_crc = int(_crc(metadata_bytes), 16)
    prefill_crc = rawburst_bank._expected_prefill_crc32("5AA", 2048, FIRST_SEQ)
    receipt = {
        "schema": "sdr8266-raw32-bank-capture/1",
        "result": "PASS",
        "nonce": NONCE,
        "radio_off_verified": True,
        "bank_profile": {
            "rows": ROWS, "samples_per_row": SAMPLES,
            "metadata_bytes": len(metadata_bytes), "payload_bytes": len(payload),
            "first_us": rawburst_bank.BANK_FIRST_US,
            "period_us": rawburst_bank.BANK_PERIOD_US,
        },
        "initial_info": {"version": "BANK32-0.1.0"},
        "final_info": {"radio": "off"},
        "files": {
            "payload": str(payload_path),
            "metadata": str(metadata_path),
            "receipt": str(sidecar_path),
        },
        "data": {
            "rows": ROWS, "samples": SAMPLES,
            "metadata_bytes": len(metadata_bytes), "payload_bytes": len(payload),
            "metadata_crc32": metadata_crc, "payload_crc32": payload_crc,
            "first_seq": FIRST_SEQ, "prefill": "5AA",
        },
        "ready": {
            "nonce": NONCE, "first_seq": FIRST_SEQ,
            "prefill": "5AA", "prefill_crc32": f"{prefill_crc:08X}",
            "prefill_words": 2048, "prefill_mismatches": 0,
        },
        "start": {
            "nonce": NONCE, "first_seq": FIRST_SEQ,
            "rows": ROWS, "samples": SAMPLES,
            "first_us": rawburst_bank.BANK_FIRST_US,
            "period_us": rawburst_bank.BANK_PERIOD_US,
        },
        "rows": decoded_rows,
        "end": {
            "rows": ROWS, "changed": ROWS * SAMPLES,
            "outside": 0, "guard": 0, "radio_off": 1,
            "prefill_words": 2048, "prefill_mismatches": 0,
            "missed_deadlines": 0, "lease_ok": 1,
            "max_lateness_us": 0, "metadata_start_lateness_us_max": 0,
            "acquisition_us": rawburst_bank.BANK_FIRST_US + (ROWS - 1) * rawburst_bank.BANK_PERIOD_US + 100,
            "prefill_crc32": prefill_crc,
        },
        "integrity": {
            "metadata_crc32": "PASS", "payload_crc32": "PASS",
            "row_count": "PASS", "row_status": "PASS",
            "changed_count": "PASS", "prefill_marker": "PASS",
            "schedule_lateness": "PASS", "firmware_end_gates": "PASS",
        },
        "payload_sha256": _sha(payload),
        "metadata_sha256": _sha(metadata_bytes),
        "payload_crc32_host": _crc(payload),
        "metadata_crc32_host": _crc(metadata_bytes),
    }
    sidecar_path.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    return payload_path, sidecar_path, metadata_path, payload, metadata_bytes, receipt


class Raw32BankQTests(unittest.TestCase):
    def test_full_bank_matches_tx021_integer_reference_and_rows_are_descriptive(self):
        with tempfile.TemporaryDirectory() as temporary:
            payload_path, sidecar_path, metadata_path, payload, _, _ = _fixture(Path(temporary))
            result = analyze_bank(payload_path, sidecar_path, metadata_path)
            reference = analyze_raw32_bytes(payload, sample_count=2048)
            self.assertEqual(result["result"], "PASS")
            self.assertAlmostEqual(result["metric"]["full_bank_q"],
                                   reference["q_rms"], places=15)
            self.assertEqual(len(result["metric"]["row_q_values"]), ROWS)
            for row in range(ROWS):
                row_payload = payload[row * SAMPLES * 4:(row + 1) * SAMPLES * 4]
                row_reference = analyze_raw32_bytes(row_payload, sample_count=SAMPLES)
                self.assertAlmostEqual(result["metric"]["row_q_values"][row]["q_rms"],
                                       row_reference["q_rms"], places=15)
            self.assertFalse(result["metric"]["row_threshold_applied"])
            self.assertEqual(result["scientific_disposition"], "NOT-ASSESSED")

    def test_rejects_short_payload(self):
        with tempfile.TemporaryDirectory() as temporary:
            payload_path, sidecar_path, metadata_path, *_ = _fixture(Path(temporary))
            payload_path.write_bytes(payload_path.read_bytes()[:-4])
            with self.assertRaisesRegex(BankQError, "exactly 8192 bytes"):
                analyze_bank(payload_path, sidecar_path, metadata_path)

    def test_rejects_payload_hash_and_crc_mismatch(self):
        with tempfile.TemporaryDirectory() as temporary:
            payload_path, sidecar_path, metadata_path, *_ = _fixture(Path(temporary))
            mutated = bytearray(payload_path.read_bytes())
            mutated[0] ^= 1
            payload_path.write_bytes(mutated)
            with self.assertRaisesRegex(BankQError, "payload SHA-256"):
                analyze_bank(payload_path, sidecar_path, metadata_path)

        with tempfile.TemporaryDirectory() as temporary:
            payload_path, sidecar_path, metadata_path, *_ = _fixture(Path(temporary))
            sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
            sidecar["payload_crc32_host"] = "00000000"
            sidecar_path.write_text(json.dumps(sidecar), encoding="utf-8")
            with self.assertRaisesRegex(BankQError, "payload CRC-32"):
                analyze_bank(payload_path, sidecar_path, metadata_path)

    def test_rejects_metadata_binary_and_decoded_row_tampering(self):
        with tempfile.TemporaryDirectory() as temporary:
            payload_path, sidecar_path, metadata_path, *_ = _fixture(Path(temporary))
            mutated = bytearray(metadata_path.read_bytes())
            mutated[0] ^= 1
            metadata_path.write_bytes(mutated)
            with self.assertRaisesRegex(BankQError, "metadata SHA-256"):
                analyze_bank(payload_path, sidecar_path, metadata_path)

        with tempfile.TemporaryDirectory() as temporary:
            payload_path, sidecar_path, metadata_path, *_ = _fixture(Path(temporary))
            sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
            sidecar["rows"][7]["start_us"] += 1
            sidecar_path.write_text(json.dumps(sidecar), encoding="utf-8")
            with self.assertRaisesRegex(BankQError, "row metadata.*binary metadata"):
                analyze_bank(payload_path, sidecar_path, metadata_path)

    def test_rejects_sidecar_schema_and_failed_integrity(self):
        with tempfile.TemporaryDirectory() as temporary:
            payload_path, sidecar_path, metadata_path, *_ = _fixture(Path(temporary))
            sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
            sidecar["integrity"]["guard"] = "FAIL"
            sidecar_path.write_text(json.dumps(sidecar), encoding="utf-8")
            with self.assertRaisesRegex(BankQError, "integrity gates"):
                analyze_bank(payload_path, sidecar_path, metadata_path)


if __name__ == "__main__":
    unittest.main()
