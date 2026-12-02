from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path
import zlib


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst019snapshot import (  # noqa: E402
    END_FIELDS,
    MAX_SAMPLES,
    SnapshotProtocolError,
    parse_capture_frame,
    parse_ready_line,
    prefill_crc32,
)


SEQUENCE = 17
NONCE = 0xDEADBEEF
PREFILL = 0x5AA


def words_crc(words: list[int]) -> int:
    return zlib.crc32(b"".join(struct.pack("<I", word & 0xFFFFFFFF)
                                  for word in words)) & 0xFFFFFFFF


def target_prefill_word(sequence: int, prefill: int, index: int) -> int:
    marker = ((prefill & 0x0FFF) << 20) | (0x00050000 ^ ((sequence & 0x0FFF) << 4))
    return (marker ^ index) & 0xFFFFFFFF


def guard_crc(sequence: int) -> int:
    return words_crc([(0xCAFE0000 ^ sequence ^ index) & 0xFFFFFFFF
                      for index in range(16)])


def ready_line(*, count: int = 4, nonce: int = NONCE,
               sequence: int = SEQUENCE, prefill: int = PREFILL,
               crc: int | None = None, mismatches: int = 0) -> bytes:
    if crc is None:
        crc = prefill_crc32(sequence, prefill)
    return (f"RAW32READY seq={sequence} nonce={nonce:08X} count={count} "
            f"prefill={prefill:03X} crc32={crc:08X} lease_ms=1500 "
            f"prefill_words={MAX_SAMPLES} prefill_mismatches={mismatches}\n").encode("ascii")


def good_end_fields(count: int, payload_crc: int, *, sequence: int = SEQUENCE,
                    nonce: int = NONCE, prefill: int = PREFILL) -> dict[str, int]:
    tail = [target_prefill_word(sequence, prefill, i)
            for i in range(count, MAX_SAMPLES)]
    fields = {
        "seq": sequence,
        "nonce": nonce,
        "changed": count,
        "outside": 0,
        "guard": 0,
        "radio_off": 1,
        "prefill": prefill,
        "prefill_words": MAX_SAMPLES,
        "prefill_mismatches": 0,
        "prefill_crc32": prefill_crc32(sequence, prefill),
        "source_pre_words": count,
        "source_pre_mismatches": 0,
        "source_pre_first": 0xFFFFFFFF,
        "source_pre_crc32": payload_crc,
        "source_post_words": count,
        "source_post_mismatches": 0,
        "source_post_first": 0xFFFFFFFF,
        "source_post_crc32": payload_crc,
        "saved_crc_before_off": payload_crc,
        "saved_crc_after_off": payload_crc,
        "saved_crc_stable": 1,
        "tail_post_words": MAX_SAMPLES - count,
        "tail_post_mismatches": 0,
        "tail_post_first": 0xFFFFFFFF,
        "tail_post_crc32": words_crc(tail),
        "guard_post_words": 16,
        "guard_post_mismatches": 0,
        "guard_post_first": 0xFFFFFFFF,
        "guard_post_crc32": guard_crc(sequence),
    }
    return fields


def capture_frame(*, count: int = 4, words: list[int] | None = None,
                  fields: dict[str, int] | None = None,
                  header_crc: int | None = None) -> bytes:
    if words is None:
        words = [0x12345000 + index for index in range(count)]
    if len(words) != count:
        raise ValueError("fixture word count does not match count")
    payload = b"".join(struct.pack("<I", word & 0xFFFFFFFF) for word in words)
    actual_crc = zlib.crc32(payload) & 0xFFFFFFFF
    if header_crc is None:
        header_crc = actual_crc
    if fields is None:
        fields = good_end_fields(count, actual_crc)
    trailer = "RAW32END " + " ".join(
        f"{name}={fields[name]:08X}" if name in {
            "nonce", "prefill_crc32", "source_pre_first", "source_pre_crc32",
            "source_post_first", "source_post_crc32", "saved_crc_before_off",
            "saved_crc_after_off", "tail_post_first", "tail_post_crc32",
            "guard_post_first", "guard_post_crc32",
        } else f"{name}={fields[name]:03X}" if name == "prefill" else
        f"{name}={fields[name]}"
        for name in END_FIELDS
    ) + "\n"
    header = f"RAW32DATA {count} {header_crc:08x} 600 120\n".encode("ascii")
    return header + payload + trailer.encode("ascii")


def parsed_ready(count: int = 4):
    return parse_ready_line(
        ready_line(count=count), requested_count=count,
        requested_nonce=NONCE, requested_prefill=PREFILL,
    )


class SnapshotHostParserTests(unittest.TestCase):
    def parse(self, frame: bytes, count: int = 4):
        ready = parsed_ready(count)
        return parse_capture_frame(
            frame, ready, go_sequence=SEQUENCE, go_nonce=NONCE,
            expected_count=count,
        )

    def test_ready_record_checks_nonce_count_prefill_and_full_prefill_crc(self) -> None:
        parsed = parsed_ready()
        self.assertEqual(parsed.sequence, SEQUENCE)
        self.assertEqual(parsed.nonce, NONCE)
        self.assertEqual(parsed.count, 4)
        self.assertEqual(parsed.prefill, PREFILL)
        self.assertEqual(parsed.crc32, prefill_crc32(SEQUENCE, PREFILL))

        with self.assertRaisesRegex(SnapshotProtocolError, "ready_nonce_mismatch"):
            parse_ready_line(ready_line(), requested_count=4,
                             requested_nonce=NONCE + 1, requested_prefill=PREFILL)
        with self.assertRaisesRegex(SnapshotProtocolError, "ready_prefill_crc_mismatch"):
            parse_ready_line(ready_line(crc=0), requested_count=4,
                             requested_nonce=NONCE, requested_prefill=PREFILL)
        with self.assertRaisesRegex(SnapshotProtocolError, "ready_prefill_readback_mismatch"):
            parse_ready_line(ready_line(mismatches=1), requested_count=4,
                             requested_nonce=NONCE, requested_prefill=PREFILL)

    def test_exact_transfer_passes_both_independent_gates(self) -> None:
        words = [0x13579000, 0x2468A55A, 0xDEADBEEF, 0xFFFFFFFF]
        result = self.parse(capture_frame(count=4, words=words))
        self.assertEqual(result.payload, b"".join(struct.pack("<I", word) for word in words))
        self.assertEqual(result.data_header.count, 4)
        self.assertEqual(result.acquisition_integrity.result, "PASS")
        self.assertEqual(result.acquisition_integrity.failures, ())
        self.assertEqual(result.snapshot_stability.result, "PASS")
        self.assertEqual(result.snapshot_stability.failures, ())

    def test_snapshot_mismatch_keeps_payload_and_acquisition_pass(self) -> None:
        words = [0x12345000 + index for index in range(4)]
        payload_crc = words_crc(words)
        altered_source = words.copy()
        altered_source[2] ^= 1
        fields = good_end_fields(4, payload_crc)
        fields["source_pre_mismatches"] = 1
        fields["source_pre_first"] = 2
        fields["source_pre_crc32"] = words_crc(altered_source)
        result = self.parse(capture_frame(count=4, words=words, fields=fields))

        self.assertEqual(result.payload, b"".join(struct.pack("<I", word) for word in words))
        self.assertEqual(result.acquisition_integrity.result, "PASS")
        self.assertEqual(result.snapshot_stability.result, "FAIL")
        self.assertIn("source_pre_mismatch", result.snapshot_stability.failures)

    def test_stable_saved_crc_must_also_match_serialized_payload(self) -> None:
        words = [0x12345000 + index for index in range(4)]
        payload_crc = words_crc(words)
        wrong_saved_crc = payload_crc ^ 0x01000000
        fields = good_end_fields(4, payload_crc)
        fields["source_pre_mismatches"] = 1
        fields["source_pre_first"] = 0
        fields["source_pre_crc32"] = wrong_saved_crc
        fields["source_post_mismatches"] = 1
        fields["source_post_first"] = 0
        fields["source_post_crc32"] = wrong_saved_crc
        fields["saved_crc_before_off"] = wrong_saved_crc
        fields["saved_crc_after_off"] = wrong_saved_crc
        fields["saved_crc_stable"] = 1

        result = self.parse(capture_frame(count=4, words=words, fields=fields))
        self.assertEqual(result.payload, b"".join(struct.pack("<I", word) for word in words))
        self.assertEqual(result.acquisition_integrity.result, "PASS")
        self.assertEqual(result.snapshot_stability.result, "FAIL")
        self.assertIn("saved_crc_after_off_differs_from_payload",
                      result.snapshot_stability.failures)
        self.assertNotIn("saved_crc_changed_across_radio_off",
                         result.snapshot_stability.failures)

    def test_payload_crc_and_capture_gates_fail_without_discarding_payload(self) -> None:
        crc_bad = capture_frame(header_crc=0)
        result = self.parse(crc_bad)
        self.assertEqual(len(result.payload), 16)
        self.assertEqual(result.acquisition_integrity.result, "FAIL")
        self.assertIn("payload_crc_mismatch", result.acquisition_integrity.failures)
        self.assertEqual(result.snapshot_stability.result, "PASS")

        fields = good_end_fields(4, words_crc([0x12345000 + i for i in range(4)]))
        fields["outside"] = 1
        result = self.parse(capture_frame(fields=fields))
        self.assertEqual(len(result.payload), 16)
        self.assertEqual(result.acquisition_integrity.result, "FAIL")
        self.assertIn("outside_buffer_nonzero", result.acquisition_integrity.failures)

    def test_ready_go_and_trailer_identity_are_checked(self) -> None:
        with self.assertRaisesRegex(SnapshotProtocolError, "GO sequence/nonce"):
            parse_capture_frame(capture_frame(), parsed_ready(),
                                go_sequence=SEQUENCE + 1, go_nonce=NONCE,
                                expected_count=4)

        fields = good_end_fields(4, words_crc([0x12345000 + i for i in range(4)]))
        fields["nonce"] ^= 1
        result = self.parse(capture_frame(fields=fields))
        self.assertIn("trailer_nonce_mismatch", result.acquisition_integrity.failures)
        valid_frame = capture_frame()
        header_end = valid_frame.index(b"\n") + 1
        self.assertEqual(result.payload, valid_frame[header_end:header_end + 16])

    def test_bad_framing_duplicate_or_missing_trailer_field_is_rejected(self) -> None:
        frame = capture_frame()
        header_end = frame.index(b"\n") + 1
        with self.assertRaisesRegex(SnapshotProtocolError, "truncated RAW32 payload"):
            self.parse(frame[:header_end + 15])
        with self.assertRaisesRegex(SnapshotProtocolError, "extra bytes follow RAW32END"):
            self.parse(frame + b"junk")

        duplicate = frame.replace(b" changed=4", b" changed=4 changed=4")
        with self.assertRaisesRegex(SnapshotProtocolError, "duplicate changed"):
            self.parse(duplicate)
        missing = frame.rsplit(b" guard_post_crc32=", 1)[0] + b"\n"
        with self.assertRaisesRegex(SnapshotProtocolError, "missing=.*guard_post_crc32"):
            self.parse(missing)

    def test_ready_requires_exact_fields_and_protocol_line_ending(self) -> None:
        with self.assertRaisesRegex(SnapshotProtocolError, "fields differ"):
            parse_ready_line(ready_line()[:-1] + b" extra=1\n", requested_count=4,
                             requested_nonce=NONCE, requested_prefill=PREFILL)
        with self.assertRaisesRegex(SnapshotProtocolError, "line terminator"):
            parse_ready_line(ready_line()[:-1], requested_count=4,
                             requested_nonce=NONCE, requested_prefill=PREFILL)

    def test_mismatched_header_count_is_acquisition_failure_with_payload_retained(self) -> None:
        words = [0x12345000 + index for index in range(3)]
        payload_crc = words_crc(words)
        fields = good_end_fields(3, payload_crc)
        result = self.parse(capture_frame(count=3, words=words, fields=fields))
        self.assertEqual(len(result.payload), 12)
        self.assertEqual(result.acquisition_integrity.result, "FAIL")
        self.assertIn("sample_count_mismatch", result.acquisition_integrity.failures)
        self.assertEqual(result.snapshot_stability.result, "PASS")


if __name__ == "__main__":
    unittest.main()
