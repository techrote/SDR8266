from __future__ import annotations

import contextlib
import hashlib
import io
import json
import tempfile
import unittest
import zlib
from pathlib import Path

from tools.verify_rawburst019snapshot_bytes import AuditError, audit_directory, main


class Rawburst019SnapshotByteAuditTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.payload = b"\x13\xa7\x00\xfe" * 2
        self.count = len(self.payload) // 4
        self.crc = f"{zlib.crc32(self.payload) & 0xFFFFFFFF:08X}"
        self.nonce = "A1B2C3D4"
        self.sequence = "7"
        self.frame = self._frame(self.payload)
        self.ready = (
            f"RAW32READY seq={self.sequence} nonce={self.nonce} count={self.count} "
            "prefill=5AA crc32=F3540FBA lease_ms=1500\n"
        ).encode("ascii")
        self._write_artifacts(self.frame, self.payload, self.ready)
        self._write_receipt()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _frame(self, payload: bytes) -> bytes:
        crc = f"{zlib.crc32(payload) & 0xFFFFFFFF:08x}"
        header = f"RAW32DATA {len(payload) // 4} {crc} 1234 5678\n".encode("ascii")
        trailer = (
            f"RAW32END seq={self.sequence} nonce={self.nonce} changed={len(payload) // 4} "
            f"source_pre_crc32={crc.upper()} source_post_crc32={crc.upper()} "
            f"saved_crc_before_off={crc.upper()} saved_crc_after_off={crc.upper()}\r\n"
        ).encode("ascii")
        return header + payload + trailer

    def _write_artifacts(self, frame: bytes, payload: bytes, ready: bytes) -> None:
        (self.root / "rawburst019snapshot-frame.bin").write_bytes(frame)
        (self.root / "rawburst019snapshot-payload.raw32").write_bytes(payload)
        (self.root / "rawburst019snapshot-ready.txt").write_bytes(ready)

    def _write_receipt(self, *, start_count: int = 1) -> None:
        receipt = {
            "result": "PASS",
            "source_start_sequence_attempt_count": start_count,
            "source_start_command_count": start_count,
            "source_start_command_acknowledged": True,
            "source_recovery_required": False,
            "capture_attempt_started": True,
            "capture_started": True,
            "capture_command_count": 1,
            "capture_go_write_pending": False,
            "capture_profile": {"valid_tx_start_commands_max": 1, "valid_go_commands_max": 1},
            "source_control_gate": {"result": "PASS"},
            "source_control": {
                "source_start_attempted": True,
                "stop_method": "fixed-window-natural-completion",
                "stop": {
                    "stop_ack": "TX_STOPPED reason=rawburst-window-complete radio=off",
                    "final_firmware": {"radio": "off"},
                },
            },
            "capture": {
                "count": self.count,
                "payload_bytes": len(self.payload),
                "payload_sha256": hashlib.sha256(self.payload).hexdigest().upper(),
                "payload_crc32": self.crc,
                "raw_frame_sha256": hashlib.sha256(self.frame).hexdigest().upper(),
                "ready_line_sha256": hashlib.sha256(self.ready).hexdigest().upper(),
                "sequence": int(self.sequence),
                "nonce": self.nonce,
            },
            "pre_install_app_image_readback": {
                "readback_bytes": 100,
                "readback_sha256": "D" * 64,
            },
            "restoration": {
                "readback_bytes": 100,
                "readback_sha256": "D" * 64,
                "readback_sha256_check": "PASS",
                "write_verify": "PASS",
                "restored_profile_verified": True,
            },
            "restore_required": False,
            "all_devices_radio_off_verified": True,
            "final_safe_off_status": {
                alias: {
                    "result": "PASS",
                    "radio_off_verified": True,
                    "firmware": {"radio": "off"},
                }
                for alias in "ABC"
            },
        }
        (self.root / "run-receipt.json").write_text(
            json.dumps(receipt), encoding="utf-8"
        )

    def test_valid_frame_reports_hash_crc_and_opaque_payload_match(self) -> None:
        result = audit_directory(self.root)
        self.assertEqual(result["byte_check_result"], "PASS")
        self.assertEqual(result["byte_checks"]["header"]["count"], self.count)
        self.assertEqual(result["byte_checks"]["payload"]["crc32"], self.crc)
        self.assertTrue(result["byte_checks"]["payload"]["saved_file_equals_frame_payload"])
        self.assertEqual(result["byte_checks"]["frame"]["sha256"], hashlib.sha256(self.frame).hexdigest().upper())
        self.assertEqual(result["receipt_assertions"]["result"], "PASS")
        self.assertEqual(result["payload_interpretation"], "none; payload words were not unpacked or interpreted")

    def test_header_crc_tamper_fails(self) -> None:
        bad_frame = self.frame.replace(self.crc.encode("ascii"), b"00000000", 1)
        self._write_artifacts(bad_frame, self.payload, self.ready)
        with self.assertRaisesRegex(AuditError, "payload CRC32"):
            audit_directory(self.root)

    def test_truncated_payload_fails(self) -> None:
        payload_start = self.frame.find(b"\n") + 1
        self._write_artifacts(self.frame[:payload_start + 3], self.payload, self.ready)
        with self.assertRaisesRegex(AuditError, "truncated"):
            audit_directory(self.root)

    def test_mismatched_saved_payload_fails(self) -> None:
        changed = bytearray(self.payload)
        changed[-1] ^= 0x80
        self._write_artifacts(self.frame, bytes(changed), self.ready)
        with self.assertRaisesRegex(AuditError, "does not exactly match"):
            audit_directory(self.root)

    def test_bad_receipt_count_is_separate_from_byte_pass(self) -> None:
        self._write_receipt(start_count=2)
        result = audit_directory(self.root)
        self.assertEqual(result["byte_check_result"], "PASS")
        self.assertEqual(result["receipt_assertions"]["result"], "FAIL")
        self.assertEqual(
            result["receipt_assertions"]["basis"],
            "Runner receipt assertions only; fields are reported by run-receipt.json and are not independently measured device or RF facts.",
        )

    def test_cli_emits_json_and_zero_on_byte_pass(self) -> None:
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = main([str(self.root)])
        self.assertEqual(status, 0)
        result = json.loads(output.getvalue())
        self.assertEqual(result["byte_check_result"], "PASS")


if __name__ == "__main__":
    unittest.main()
