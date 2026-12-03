from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import build_uart_sync_diagnostic as builder  # noqa: E402
import preregister_uart_sync_diagnostic as prereg  # noqa: E402


class UartSyncDiagnosticPreregistrationTests(unittest.TestCase):
    def test_both_target_receipts_bind_exact_compile_profiles(self) -> None:
        for baud, receipt_path in prereg.DIAGNOSTIC_RECEIPTS.items():
            with self.subTest(baud=baud):
                target = prereg._validated_target(receipt_path, baud)
                self.assertEqual(target["baud"], baud)
                self.assertEqual(target["serial_format"], "8N1")
                self.assertEqual(target["source_sha256"], prereg._sha256_text(
                    prereg.ROOT / "specimens/uart-sync-diagnostic-0.1.0/src/main.cpp"))
                self.assertEqual(target["platformio_sha256"], prereg._sha256_text(
                    prereg.ROOT / "specimens/uart-sync-diagnostic-0.1.0/platformio.ini"))

    def test_source_hash_ignores_checkout_line_endings(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT / "tests") as directory:
            root = Path(directory)
            lf_path = root / "lf.cpp"
            crlf_path = root / "crlf.cpp"
            lf_path.write_bytes(b"one\ntwo\n")
            crlf_path.write_bytes(b"one\r\ntwo\r\n")
            self.assertEqual(prereg._sha256_text(lf_path), prereg._sha256_text(crlf_path))
            self.assertEqual(builder.sha256_text(lf_path), builder.sha256_text(crlf_path))
            self.assertEqual(prereg._sha256_text(lf_path), builder.sha256_text(lf_path))

    def test_target_receipt_rejects_wrong_cpu_setting_type_or_value(self) -> None:
        source = prereg._read_json(
            prereg.ROOT / prereg.DIAGNOSTIC_RECEIPTS[115_200], "target receipt")
        source["settings"]["cpu_hz"] = 80_000_000
        with tempfile.TemporaryDirectory(dir=ROOT / "tests") as directory:
            receipt_path = Path(directory) / "wrong-cpu-receipt.json"
            receipt_path.write_text(json.dumps(source), encoding="utf-8")
            relative = receipt_path.relative_to(ROOT).as_posix()
            with (mock.patch.dict(prereg.DIAGNOSTIC_RECEIPTS, {115_200: relative}),
                  self.assertRaisesRegex(ValueError, "settings differ")):
                prereg._validated_target(relative, 115_200)

    def test_target_receipt_rejects_wrong_source_binding(self) -> None:
        source = prereg._read_json(
            prereg.ROOT / prereg.DIAGNOSTIC_RECEIPTS[460_800], "target receipt")
        source["source_file"] = "specimens/other/src/main.cpp"
        with tempfile.TemporaryDirectory(dir=ROOT / "tests") as directory:
            receipt_path = Path(directory) / "wrong-source-receipt.json"
            receipt_path.write_text(json.dumps(source), encoding="utf-8")
            relative = receipt_path.relative_to(ROOT).as_posix()
            with (mock.patch.dict(prereg.DIAGNOSTIC_RECEIPTS, {460_800: relative}),
                  self.assertRaisesRegex(ValueError, "exact source")):
                prereg._validated_target(relative, 460_800)

    def test_target_receipt_rejects_retargeted_artifact_and_metadata_aliases(self) -> None:
        original = prereg._read_json(
            prereg.ROOT / prereg.DIAGNOSTIC_RECEIPTS[115_200], "target receipt")
        for field, value in (("artifact_path", "dist/other.bin"),
                             ("firmware_file", "other.bin"),
                             ("sha256", "0" * 64),
                             ("target", {"runtime_baud": 460_800})):
            with self.subTest(field=field):
                source = json.loads(json.dumps(original))
                source[field] = value
                with tempfile.TemporaryDirectory(dir=ROOT / "tests") as directory:
                    receipt_path = Path(directory) / "mismatched-receipt.json"
                    receipt_path.write_text(json.dumps(source), encoding="utf-8")
                    relative = receipt_path.relative_to(ROOT).as_posix()
                    with (mock.patch.dict(prereg.DIAGNOSTIC_RECEIPTS, {115_200: relative}),
                          self.assertRaises(ValueError)):
                        prereg._validated_target(relative, 115_200)


if __name__ == "__main__":
    unittest.main()
