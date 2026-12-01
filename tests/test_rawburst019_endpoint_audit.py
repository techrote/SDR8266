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

from sdr8266.rawburst019_endpoint_audit import (
    Cohort, _audit_cohort, _path, audit_corpus, code_occupancy,
)


def digest(payload):
    return hashlib.sha256(payload).hexdigest().upper()


def pack(pairs, encoding):
    words = [(a & 1023) | ((b & 1023) << 10) for a, b in pairs]
    if encoding == "raw32":
        return b"".join(struct.pack("<I", (0xD8A << 20) | w) for w in words)
    bits = sum(word << (20 * i) for i, word in enumerate(words))
    return bits.to_bytes((len(words) * 20 + 7) // 8, "little")


class EndpointAuditTests(unittest.TestCase):
    def test_inner_and_encoded_endpoints_remain_distinct_in_both_formats(self):
        pairs = [(-256, 255), (-512, 511), (255, -255), (-257, 256), (0, 1)]
        for encoding in ("raw32", "cap20"):
            with self.subTest(encoding=encoding):
                result = code_occupancy(pack(pairs, encoding), len(pairs), encoding)
                self.assertEqual(result["minus_256_by_A_B"], [1, 0])
                self.assertEqual(result["plus_255_by_A_B"], [1, 1])
                self.assertEqual(result["samples_with_both_at_inner_endpoint"], 1)
                self.assertEqual(result["samples_with_either_at_inner_endpoint"], 2)
                self.assertEqual(result["inner_endpoint_components"], 3)
                self.assertEqual(result["encoded_endpoint_components"], 2)
                self.assertEqual(result["outside_inner_interval_components"], 4)
                self.assertEqual(result["components"], 10)

    def _fixture(self, root):
        payload = pack([(255, -256)] * 2048, "raw32")
        crc = f"{zlib.crc32(payload):08X}"
        (root / "data.raw32").write_bytes(payload)
        receipt = {
            "encoding": "raw32-le-u32", "sample_count": 2048, "result": "PASS",
            "payload_sha256": digest(payload), "payload_bytes": len(payload),
            "payload_crc32_actual": crc, "payload_crc32_expected": crc,
            "radio_state_after_capture": "off", "source_off_control": False,
        }
        sidecar = json.dumps(receipt).encode()
        (root / "data.raw32.capture.json").write_bytes(sidecar)
        (root / "plan.json").write_bytes(b"{}")
        row = {"capture_receipt_sha256": digest(sidecar), "payload_file": "data.raw32",
               "capture_receipt_file": "data.raw32.capture.json", "payload_sha256": digest(payload),
               "source_mode": "bounded-active", "receiver_alias": "C", "sequence": 1}
        ledger = {"result": "PASS", "preregistration_file": "plan.json",
                  "preregistration_sha256": digest(b"{}"), "captures": [row]}
        return ledger

    def _write_ledger(self, root, ledger, rows=1):
        data = json.dumps(ledger).encode()
        (root / "ledger.json").write_bytes(data)
        return Cohort("fixture", "ledger.json", digest(data), rows, "raw32")

    def test_rejects_corrupt_payload_sidecar_plan_and_ledger(self):
        for target in ("data.raw32", "data.raw32.capture.json", "plan.json", "ledger.json"):
            with self.subTest(target=target), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                spec = self._write_ledger(root, self._fixture(root))
                result = _audit_cohort(root, spec)
                self.assertEqual(result["source_modes"]["bounded-active"]["capture_rows"], 1)
                self.assertEqual(result["rows"][0]["payload"]["path"], "data.raw32")
                self.assertEqual(result["rows"][0]["capture_receipt"]["path"],
                                 "data.raw32.capture.json")
                path = root / target
                path.write_bytes(path.read_bytes() + b" ")
                with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                    _audit_cohort(root, spec)

    def test_rejects_missing_and_duplicate_rows(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            ledger = self._fixture(root)
            spec = self._write_ledger(root, ledger, rows=2)
            with self.assertRaisesRegex(ValueError, "missing or extra rows"):
                _audit_cohort(root, spec)
            ledger["captures"].append({**ledger["captures"][0], "sequence": 2})
            spec = self._write_ledger(root, ledger, rows=2)
            with self.assertRaisesRegex(ValueError, "repeated path"):
                _audit_cohort(root, spec)

    def test_path_rejects_absolute_and_escaping_references(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with self.assertRaisesRegex(ValueError, "outside evidence root"):
                _path(root, "../outside.json")
            with self.assertRaisesRegex(ValueError, "outside evidence root"):
                _path(root, (root / "absolute.json").as_posix())

    def test_historical_corpus_preserves_failed_runs_and_control_semantics(self):
        result = audit_corpus(ROOT)
        self.assertEqual(result["row_denominator"], 122)
        partial = [c for c in result["cohorts"] if c["preserved_unaccepted_capture"]]
        self.assertEqual([c["parent_run_result"] for c in partial], ["FAIL", "FAIL"])
        ask = result["cohorts"][-1]["source_modes"]
        self.assertEqual(set(ask), {"ask32", "ask63", "ook_off_a", "ook_off_b"})
        self.assertEqual([s["capture_rows"] for s in ask.values()], [12] * 4)


if __name__ == "__main__":
    unittest.main()
