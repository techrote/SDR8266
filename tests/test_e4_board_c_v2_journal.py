from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import e4_board_c_v2_journal as journal_module  # noqa: E402
from sdr8266.e4_board_c_v2_journal import (  # noqa: E402
    EVENT_FILENAME,
    GENESIS_SHA256,
    E4BoardCV2Journal,
    JournalIOError,
    JournalIntegrityError,
    JournalPathError,
    JournalWriterUnavailable,
    verify_journal,
)


BINDINGS = {
    "plan_sha256": "a" * 64,
    "schedule_sha256": "b" * 64,
    "method_sha256": "c" * 64,
}


class E4BoardCV2JournalTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "evidence"
        self.root.mkdir()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _create(self, name: str = "transaction", **kwargs: object) -> E4BoardCV2Journal:
        return E4BoardCV2Journal.create(
            self.root, name, bindings=BINDINGS, **kwargs,
        )

    def test_create_is_exclusive_and_starts_with_empty_event_file(self) -> None:
        writer = self._create()
        try:
            self.assertTrue(writer.transaction_dir.is_dir())
            self.assertEqual(writer.path.name, EVENT_FILENAME)
            self.assertEqual(writer.path.read_bytes(), b"")
            self.assertEqual(writer.sequence, 0)
            self.assertEqual(writer.last_event_sha256, GENESIS_SHA256)
            replay = verify_journal(self.root, "transaction")
            self.assertEqual(replay.events, ())
            self.assertEqual(replay.bindings, {})
            self.assertEqual(replay.last_event_sha256, GENESIS_SHA256)
        finally:
            writer.close()

        original = writer.path.read_bytes()
        with self.assertRaisesRegex(JournalPathError, "already exists"):
            self._create()
        self.assertEqual(writer.path.read_bytes(), original)

    def test_create_rejects_path_escape_absolute_and_symlink_parents(self) -> None:
        for invalid in ("../escape", str(self.root.parent / "absolute"), r"C:\\outside"):
            with self.subTest(path=invalid):
                with self.assertRaises(JournalPathError):
                    self._create(invalid)

        with self.assertRaises(JournalPathError):
            self._create("missing-parent/transaction")

        outside = Path(self.temp.name) / "outside"
        outside.mkdir()
        link = self.root / "linked-parent"
        try:
            link.symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlink creation is unavailable on this host")
        with self.assertRaisesRegex(JournalPathError, "symlink"):
            self._create("linked-parent/transaction")
        self.assertEqual(list(outside.iterdir()), [])

    def test_exclusive_directory_creation_error_fails_closed(self) -> None:
        existing = self.root / "occupied"
        existing.mkdir()
        marker = existing / "keep.txt"
        marker.write_text("untouched", encoding="utf-8")
        with self.assertRaisesRegex(JournalPathError, "already exists"):
            self._create("occupied")
        self.assertEqual(marker.read_text(encoding="utf-8"), "untouched")

    def test_event_append_is_canonical_hash_chained_and_fsynced_before_return(self) -> None:
        syncs: list[int] = []

        def sync(fd: int) -> None:
            syncs.append(fd)
            os.fsync(fd)

        writer = self._create(fsync_fn=sync)
        try:
            self.assertEqual(len(syncs), 1)  # empty-file creation is synced
            first = writer.record({"phase": "preflight", "event": "verified", "board": "Board A"})
            self.assertEqual(len(syncs), 2)
            second = writer.append({
                "phase": "provision", "event": "write_attempt", "board": "Board B",
                "profile": "session", "image_sha256": "d" * 64, "port_locator": "COM12",
            })
            self.assertEqual(len(syncs), 3)
            self.assertEqual(first["sequence"], 1)
            self.assertEqual(first["previous_event_sha256"], GENESIS_SHA256)
            self.assertEqual(second["sequence"], 2)
            self.assertEqual(second["previous_event_sha256"], first["event_sha256"])
            self.assertEqual(writer.sequence, 2)
            self.assertEqual(writer.last_event_sha256, second["event_sha256"])

            lines = writer.path.read_bytes().splitlines(keepends=True)
            self.assertEqual(len(lines), 2)
            for line in lines:
                self.assertTrue(line.endswith(b"\n"))
                parsed = json.loads(line)
                self.assertEqual(
                    json.dumps(parsed, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8") + b"\n",
                    line,
                )
            replay = verify_journal(self.root, "transaction", expected_bindings=BINDINGS)
            self.assertEqual(len(replay.events), 2)
            self.assertEqual(replay.last_event_sha256, second["event_sha256"])
            self.assertEqual(dict(replay.bindings), BINDINGS)
        finally:
            writer.close()

    def test_restore_journal_binds_preparation_receipts_and_event_count(self) -> None:
        bindings = {
            **BINDINGS,
            "preparation_journal_sha256": "d" * 64,
            "preparation_receipt_sha256": "e" * 64,
        }
        writer = E4BoardCV2Journal.create(self.root, "restore", bindings=bindings)
        try:
            record = writer.record({
                "phase": "restore-preflight", "event": "verified", "board": "Board A",
                "preparation_event_count": 14,
            })
            self.assertEqual(record["event"]["preparation_event_count"], 14)
        finally:
            writer.close()

        replay = verify_journal(self.root, "restore", expected_bindings=bindings)
        self.assertEqual(dict(replay.bindings), bindings)
        self.assertEqual(replay.events[0]["event"]["preparation_event_count"], 14)

    def test_preparation_binding_hashes_and_event_count_reject_malformed_values(self) -> None:
        for field in ("preparation_journal_sha256", "preparation_receipt_sha256"):
            for invalid in ("f" * 63, "G" * 64, None):
                with self.subTest(field=field, value=invalid):
                    bindings = {**BINDINGS, field: invalid}
                    with self.assertRaises(JournalIntegrityError):
                        E4BoardCV2Journal.create(self.root, f"bad-{field}", bindings=bindings)
                    self.assertFalse((self.root / f"bad-{field}").exists())

        writer = self._create()
        try:
            for invalid in (-1, True, "14"):
                with self.subTest(preparation_event_count=invalid):
                    with self.assertRaisesRegex(JournalIntegrityError, "nonnegative integer"):
                        writer.append({
                            "phase": "restore-preflight", "event": "verified",
                            "preparation_event_count": invalid,
                        })
            self.assertEqual(writer.sequence, 0)
            self.assertEqual(writer.path.read_bytes(), b"")
        finally:
            writer.close()

    def test_unknown_or_sensitive_event_fields_reject_before_file_mutation(self) -> None:
        writer = self._create()
        try:
            before = writer.path.read_bytes()
            unsafe_events = (
                {"phase": "preflight", "event": "verified", "usb_serial_number": "unique"},
                {"phase": "preflight", "event": "verified", "password": "private"},
                {"phase": "preflight", "event": "verified", "raw_error_message": "driver detail"},
                {"phase": "preflight", "event": "verified", "port_locator": r"USB\VID_1A86&PID_7523"},
            )
            for event in unsafe_events:
                with self.subTest(event=event):
                    with self.assertRaises(JournalIntegrityError):
                        writer.append(event)
                    self.assertEqual(writer.sequence, 0)
                    self.assertEqual(writer.path.read_bytes(), before)
        finally:
            writer.close()

    def test_write_error_poisons_writer_and_prevents_later_appends(self) -> None:
        writer = self._create()
        try:
            with patch.object(journal_module, "_write_all", side_effect=OSError("injected write error")):
                with self.assertRaisesRegex(JournalIOError, "not confirmed durable"):
                    writer.append({"phase": "preflight", "event": "verified"})
            self.assertFalse(writer.healthy)
            self.assertEqual(writer.sequence, 0)
            with self.assertRaises(JournalWriterUnavailable):
                writer.append({"phase": "preflight", "event": "verified"})
        finally:
            writer.close()

    def test_flush_error_poisons_writer_and_prevents_later_appends(self) -> None:
        writer = self._create()
        try:
            with patch.object(journal_module, "_flush_stream", side_effect=OSError("injected flush error")):
                with self.assertRaisesRegex(JournalIOError, "not confirmed durable"):
                    writer.append({"phase": "preflight", "event": "verified"})
            self.assertFalse(writer.healthy)
            with self.assertRaises(JournalWriterUnavailable):
                writer.append({"phase": "preflight", "event": "verified"})
        finally:
            writer.close()

    def test_fsync_error_poisons_writer_and_prevents_later_appends(self) -> None:
        calls = 0

        def sync(fd: int) -> None:
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError("injected fsync error")
            os.fsync(fd)

        writer = self._create(fsync_fn=sync)
        try:
            with self.assertRaisesRegex(JournalIOError, "not confirmed durable"):
                writer.append({"phase": "provision", "event": "write_attempt", "board": "Board B"})
            self.assertEqual(calls, 2)
            self.assertFalse(writer.healthy)
            self.assertEqual(writer.sequence, 0)
            with self.assertRaises(JournalWriterUnavailable):
                writer.append({"phase": "provision", "event": "write_attempt", "board": "Board B"})
        finally:
            writer.close()

    def test_file_creation_and_initial_fsync_errors_do_not_return_a_writer(self) -> None:
        with patch.object(journal_module.os, "open", side_effect=OSError("injected create error")):
            with self.assertRaises(JournalIOError):
                self._create("open-failure")
        self.assertTrue((self.root / "open-failure").is_dir())
        self.assertFalse((self.root / "open-failure" / EVENT_FILENAME).exists())

        def fail_sync(_fd: int) -> None:
            raise OSError("injected initial fsync error")

        with self.assertRaises(JournalIOError):
            self._create("fsync-failure", fsync_fn=fail_sync)
        failed_path = self.root / "fsync-failure" / EVENT_FILENAME
        self.assertTrue(failed_path.is_file())
        self.assertEqual(failed_path.read_bytes(), b"")

    def test_replay_detects_content_hash_chain_order_and_truncation_tampering(self) -> None:
        writer = self._create()
        try:
            writer.append({"phase": "preflight", "event": "verified", "board": "Board A"})
            writer.append({"phase": "provision", "event": "write_attempt", "board": "Board B"})
        finally:
            writer.close()
        original = writer.path.read_bytes()
        lines = original.splitlines(keepends=True)
        self.assertEqual(len(lines), 2)

        first_record = json.loads(lines[0])
        mutated_event = json.loads(lines[0])
        mutated_event["event"]["board"] = "Board C"
        changed_content = (
            json.dumps(mutated_event, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"
            + lines[1]
        )
        changed_hash = original.replace(
            first_record["event_sha256"].encode("ascii"), b"0" * 64, 1,
        )
        reordered = lines[1] + lines[0]
        truncated = original[:-1]
        broken_chain_record = json.loads(lines[1])
        broken_chain_record["previous_event_sha256"] = GENESIS_SHA256
        broken_chain = lines[0] + (
            json.dumps(broken_chain_record, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"
        )
        duplicate_key = b'{"schema":"bad",' + lines[0][1:]

        for label, tampered in (
            ("content", changed_content),
            ("event hash", changed_hash),
            ("order", reordered),
            ("truncation", truncated),
            ("previous link", broken_chain),
            ("duplicate key", duplicate_key),
        ):
            with self.subTest(tamper=label):
                writer.path.write_bytes(tampered)
                with self.assertRaises(JournalIntegrityError):
                    verify_journal(self.root, "transaction")
        writer.path.write_bytes(original)
        verified = verify_journal(self.root, "transaction")
        self.assertEqual(len(verified.events), 2)
        self.assertEqual(
            len(verify_journal(
                self.root, "transaction", expected_event_count=2,
                expected_last_event_sha256=verified.last_event_sha256,
            ).events),
            2,
        )

        # A hash chain alone cannot know that a valid suffix was removed;
        # an independently retained terminal receipt provides that anchor.
        writer.path.write_bytes(lines[0])
        with self.assertRaisesRegex(JournalIntegrityError, "event count differs"):
            verify_journal(
                self.root, "transaction", expected_event_count=2,
                expected_last_event_sha256=verified.last_event_sha256,
            )
        writer.path.write_bytes(original)

    def test_replay_checks_expected_binding_and_rejects_noncanonical_json(self) -> None:
        writer = self._create()
        try:
            writer.append({"phase": "preflight", "event": "verified"})
        finally:
            writer.close()
        with self.assertRaisesRegex(JournalIntegrityError, "expected transaction identity"):
            verify_journal(self.root, "transaction", expected_bindings={
                "plan_sha256": "e" * 64,
                "schedule_sha256": "b" * 64,
            })

        original = writer.path.read_bytes()
        writer.path.write_bytes(original.replace(b'"event":"verified"', b'"event": "verified"', 1))
        with self.assertRaisesRegex(JournalIntegrityError, "canonical JSONL"):
            verify_journal(self.root, "transaction")

    def test_close_is_idempotent_and_closed_writer_cannot_append(self) -> None:
        writer = self._create()
        writer.close()
        writer.close()
        self.assertFalse(writer.healthy)
        with self.assertRaises(JournalWriterUnavailable):
            writer.append({"phase": "preflight", "event": "verified"})


if __name__ == "__main__":
    unittest.main()
