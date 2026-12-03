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
            "prefill=5AA crc32=F3540FBA lease_ms=1500 prefill_words=2048 "
            "prefill_mismatches=0\n"
        ).encode("ascii")
        self._write_artifacts(self.frame, self.payload, self.ready)
        self._write_receipt()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _frame(self, payload: bytes) -> bytes:
        crc = f"{zlib.crc32(payload) & 0xFFFFFFFF:08x}"
        header = f"RAW32DATA {len(payload) // 4} {crc} 1234 5678\n".encode("ascii")
        sequence = int(self.sequence)
        prefill = 0x5AA
        marker = ((prefill & 0x0FFF) << 20) | (0x00050000 ^ ((sequence & 0x0FFF) << 4))

        def crc_words(words: list[int]) -> str:
            value = 0
            for word in words:
                value = zlib.crc32((word & 0xFFFFFFFF).to_bytes(4, "little"), value)
            return f"{value & 0xFFFFFFFF:08X}"

        prefill_crc = crc_words([
            (marker ^ index) & 0xFFFFFFFF for index in range(2048)
        ])
        tail_crc = crc_words([
            (marker ^ index) & 0xFFFFFFFF for index in range(self.count, 2048)
        ])
        guard_crc = crc_words([
            (0xCAFE0000 ^ sequence ^ index) & 0xFFFFFFFF
            for index in range(16)
        ])
        trailer = (
            f"RAW32END seq={self.sequence} nonce={self.nonce} changed={len(payload) // 4} "
            f"outside=0 guard=0 radio_off=1 prefill=5AA prefill_words=2048 "
            f"prefill_mismatches=0 prefill_crc32={prefill_crc} "
            f"source_pre_words={len(payload) // 4} source_pre_mismatches=0 "
            f"source_pre_first=FFFFFFFF source_pre_crc32={crc.upper()} "
            f"source_post_words={len(payload) // 4} source_post_mismatches=0 "
            f"source_post_first=FFFFFFFF source_post_crc32={crc.upper()} "
            f"saved_crc_before_off={crc.upper()} saved_crc_after_off={crc.upper()} "
            f"saved_crc_stable=1 tail_post_words=2046 tail_post_mismatches=0 "
            f"tail_post_first=FFFFFFFF tail_post_crc32={tail_crc} "
            f"guard_post_words=16 guard_post_mismatches=0 "
            f"guard_post_first=FFFFFFFF guard_post_crc32={guard_crc}\r\n"
        ).encode("ascii")
        return header + payload + trailer

    def _lifecycle_frame(self) -> bytes:
        sequence = int(self.sequence)
        prefill = 0x5AA
        marker = ((prefill & 0x0FFF) << 20) | (0x00050000 ^ ((sequence & 0x0FFF) << 4))

        def crc_words(words: list[int]) -> str:
            crc = 0
            for word in words:
                crc = zlib.crc32((word & 0xFFFFFFFF).to_bytes(4, "little"), crc)
            return f"{crc & 0xFFFFFFFF:08X}"

        tail_crc = crc_words([
            (marker ^ index) & 0xFFFFFFFF for index in range(self.count, 2048)
        ])
        guard_crc = crc_words([
            (0xCAFE0000 ^ sequence ^ index) & 0xFFFFFFFF
            for index in range(16)
        ])
        extension = (
            " lifecycle_off_return_uptime_us=3171371"
            " life10_target_us=10000 life10_start_us=15405 life10_end_us=25833 life10_gate=0"
            " life10_prefix_start_us=15405 life10_prefix_end_us=20620"
            f" life10_prefix_words={self.count} life10_prefix_mismatches=0"
            f" life10_prefix_first=FFFFFFFF life10_prefix_crc32={self.crc}"
            " life10_tail_start_us=20621 life10_tail_end_us=25746"
            f" life10_tail_words={2048-self.count} life10_tail_mismatches=0"
            f" life10_tail_first=FFFFFFFF life10_tail_crc32={tail_crc}"
            " life10_guard_start_us=25747 life10_guard_end_us=25832"
            " life10_guard_words=16 life10_guard_mismatches=0"
            f" life10_guard_first=FFFFFFFF life10_guard_crc32={guard_crc}"
            " life100_target_us=100000 life100_start_us=100002"
            " life100_end_us=110428 life100_gate=0"
            " life100_prefix_start_us=100002 life100_prefix_end_us=105213"
            f" life100_prefix_words={self.count} life100_prefix_mismatches=0"
            f" life100_prefix_first=FFFFFFFF life100_prefix_crc32={self.crc}"
            " life100_tail_start_us=105213 life100_tail_end_us=110346"
            f" life100_tail_words={2048-self.count} life100_tail_mismatches=0"
            f" life100_tail_first=FFFFFFFF life100_tail_crc32={tail_crc}"
            " life100_guard_start_us=110346 life100_guard_end_us=110427"
            " life100_guard_words=16 life100_guard_mismatches=0"
            f" life100_guard_first=FFFFFFFF life100_guard_crc32={guard_crc}"
            " lifecycle_gate=0"
        )
        trailer_start = self.frame.find(b"RAW32END")
        trailer_end = self.frame.find(b"\n", trailer_start)
        body_end = trailer_end - 1 if self.frame[trailer_end - 1:trailer_end] == b"\r" else trailer_end
        trailer = self.frame[trailer_start:body_end] + extension.encode("ascii") + b"\r\n"
        return self.frame[:trailer_start] + trailer

    def _write_lifecycle_case(self) -> bytes:
        frame = self._lifecycle_frame()
        self._write_artifacts(frame, self.payload, self.ready)
        self._write_receipt()
        receipt_path = self.root / "run-receipt.json"
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        receipt["result"] = "FAIL"
        receipt["target_profile"] = "lifecycle"
        receipt["capture"]["raw_frame_sha256"] = hashlib.sha256(frame).hexdigest().upper()
        receipt["acquisition_integrity"] = {"result": "PASS"}
        receipt["snapshot_stability"] = {"result": "PASS"}
        receipt["lifecycle_gate"] = {
            "result": "FAIL",
            "failures": [
                "life10_start_outside_window",
                "life10_duration_outside_window",
                "life10_prefix_scan_failed",
                "life10_tail_scan_failed",
                "life10_firmware_gate_failed",
                "life100_duration_outside_window",
                "life100_prefix_scan_failed",
                "life100_tail_scan_failed",
                "life100_firmware_gate_failed",
                "lifecycle_firmware_gate_failed",
            ],
        }
        receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
        return frame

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
                "readback_bytes": 284304,
                "readback_sha256": "9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE",
            },
            "restoration": {
                "readback_bytes": 284304,
                "readback_sha256": "9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE",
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

    def _update_receipt(self, update) -> dict:
        path = self.root / "run-receipt.json"
        receipt = json.loads(path.read_text(encoding="utf-8"))
        update(receipt)
        path.write_text(json.dumps(receipt), encoding="utf-8")
        return receipt

    def test_valid_frame_reports_hash_crc_and_opaque_payload_match(self) -> None:
        result = audit_directory(self.root)
        self.assertEqual(result["byte_check_result"], "PASS")
        self.assertEqual(result["byte_checks"]["header"]["count"], self.count)
        self.assertEqual(result["byte_checks"]["payload"]["crc32"], self.crc)
        self.assertTrue(result["byte_checks"]["payload"]["saved_file_equals_frame_payload"])
        self.assertEqual(result["byte_checks"]["frame"]["sha256"], hashlib.sha256(self.frame).hexdigest().upper())
        self.assertEqual(result["receipt_assertions"]["result"], "PASS")
        self.assertEqual(result["payload_interpretation"], "none; payload words were not unpacked or interpreted")

    def test_lifecycle_extension_separates_stable_values_from_timing_fail(self) -> None:
        self._write_lifecycle_case()
        result = audit_directory(self.root)
        lifecycle = result["lifecycle_check"]
        self.assertEqual(result["byte_check_result"], "PASS")
        self.assertEqual(lifecycle["result"], "FAIL")
        self.assertEqual(lifecycle["value_integrity"]["result"], "PASS")
        self.assertEqual(lifecycle["points"]["life10"]["lateness_us"], 5405)
        self.assertEqual(lifecycle["points"]["life100"]["duration_from_target_us"], 10428)
        self.assertIn("life10_start_outside_window", lifecycle["failures"])
        self.assertEqual(result["receipt_assertions"]["result"], "PASS")
        runner_result = result["receipt_assertions"]["assertions"]["runner_result"]
        self.assertEqual(runner_result, {"result": "PASS", "observed": "FAIL", "expected": "FAIL"})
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

    def test_minimal_ready_and_truncated_end_fields_fail(self) -> None:
        minimal_ready = (
            f"RAW32READY seq={self.sequence} nonce={self.nonce} count={self.count}\n"
        ).encode("ascii")
        self._write_artifacts(self.frame, self.payload, minimal_ready)
        with self.assertRaisesRegex(AuditError, "READY artifact fields differ from protocol"):
            audit_directory(self.root)

        minimal_trailer = (
            f"RAW32END seq={self.sequence} nonce={self.nonce}\n"
        ).encode("ascii")
        frame = self.frame[:self.frame.find(b"RAW32END")] + minimal_trailer
        self._write_artifacts(frame, self.payload, self.ready)
        with self.assertRaisesRegex(AuditError, "frame trailer fields differ from protocol"):
            audit_directory(self.root)

    def test_duplicate_or_reordered_end_fields_fail(self) -> None:
        trailer_start = self.frame.find(b"RAW32END")
        prefix = self.frame[:trailer_start]
        trailer = self.frame[trailer_start:]
        duplicate = trailer.replace(b"seq=7 nonce=", b"seq=7 seq=7 nonce=", 1)
        reordered = trailer.replace(
            f"seq={self.sequence} nonce={self.nonce}".encode("ascii"),
            f"nonce={self.nonce} seq={self.sequence}".encode("ascii"),
            1,
        )

        self._write_artifacts(prefix + duplicate, self.payload, self.ready)
        with self.assertRaisesRegex(AuditError, "duplicate fields"):
            audit_directory(self.root)

        self._write_artifacts(prefix + reordered, self.payload, self.ready)
        with self.assertRaisesRegex(AuditError, "out of protocol order"):
            audit_directory(self.root)

        duplicate_ready = self.ready.replace(b"seq=7 nonce=", b"seq=7 seq=7 nonce=", 1)
        self._write_artifacts(self.frame, self.payload, duplicate_ready)
        with self.assertRaisesRegex(AuditError, "duplicate fields"):
            audit_directory(self.root)

        reordered_ready = self.ready.replace(
            f"seq={self.sequence} nonce={self.nonce}".encode("ascii"),
            f"nonce={self.nonce} seq={self.sequence}".encode("ascii"),
            1,
        )
        self._write_artifacts(self.frame, self.payload, reordered_ready)
        with self.assertRaisesRegex(AuditError, "out of protocol order"):
            audit_directory(self.root)

    def test_stop_ack_substrings_do_not_pass_exact_tokens(self) -> None:
        def update(receipt):
            receipt["source_control"]["stop"]["stop_ack"] = (
                "TX_STOPPED reason=rawburst-window-completed notradio=off"
            )

        self._update_receipt(update)
        result = audit_directory(self.root)
        assertions = result["receipt_assertions"]["assertions"]
        self.assertEqual(result["byte_check_result"], "PASS")
        self.assertEqual(assertions["source_stop_ack_reports_natural_completion"]["result"], "FAIL")
        self.assertEqual(assertions["source_stop_ack_reports_radio_off"]["result"], "FAIL")

    def test_boolean_counter_does_not_match_integer_one(self) -> None:
        self._update_receipt(lambda receipt: receipt.__setitem__("source_start_command_count", True))
        result = audit_directory(self.root)
        self.assertEqual(result["receipt_assertions"]["result"], "FAIL")
        self.assertEqual(
            result["receipt_assertions"]["assertions"]["source_start_command_count"]["result"],
            "FAIL",
        )

    def test_missing_image_readbacks_fail_instead_of_matching_none(self) -> None:
        def update(receipt):
            receipt["pre_install_app_image_readback"].pop("readback_bytes")
            receipt["pre_install_app_image_readback"].pop("readback_sha256")
            receipt["restoration"].pop("readback_bytes")
            receipt["restoration"].pop("readback_sha256")

        self._update_receipt(update)
        result = audit_directory(self.root)
        assertions = result["receipt_assertions"]["assertions"]
        for name in (
            "pre_install_image_bytes_match_pinned_board_a",
            "pre_install_image_sha256_matches_pinned_board_a",
            "restored_image_bytes_match_pinned_board_a",
            "restored_image_sha256_matches_pinned_board_a",
        ):
            with self.subTest(name=name):
                self.assertEqual(assertions[name]["result"], "FAIL")

    def test_wrong_but_matching_original_hash_fails_pinned_identity(self) -> None:
        def update(receipt):
            receipt["pre_install_app_image_readback"]["readback_sha256"] = "D" * 64
            receipt["restoration"]["readback_sha256"] = "D" * 64

        self._update_receipt(update)
        result = audit_directory(self.root)
        assertions = result["receipt_assertions"]["assertions"]
        self.assertEqual(assertions["pre_install_image_sha256_matches_pinned_board_a"]["result"], "FAIL")
        self.assertEqual(assertions["restored_image_sha256_matches_pinned_board_a"]["result"], "FAIL")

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
