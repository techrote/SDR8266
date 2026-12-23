import importlib.util
from pathlib import Path
import struct
import sys
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "specimens/s3-spool/host"))
import envelope as ENV

sys.path.insert(0, str(ROOT / "specimens/s3-psram-probe"))
QUAL_SPEC = importlib.util.spec_from_file_location(
    "s3_psram_qualification", ROOT / "specimens/s3-psram-probe/analyze_qualification.py"
)
QUAL = importlib.util.module_from_spec(QUAL_SPEC)
QUAL_SPEC.loader.exec_module(QUAL)


CAPTURE_ID = "0123456789abcdef0123456789abcdef"
IQS_HEADER = struct.Struct("<4sIQHBBHBB")


def make_iqs_frame(sequence: int, sample_index: int, count: int, decimation: int = 128) -> bytes:
    payload = bytes((sequence + sample_index + i) & 0xFF for i in range(count * 2))
    header = IQS_HEADER.pack(b"IQS1", sequence, sample_index, count, 8, 0, decimation, 73, 7)
    framed = header + payload
    return framed + struct.pack("<I", zlib.crc32(framed) & 0xFFFFFFFF)


def valid_fixture():
    return ENV.encode_fixture([make_iqs_frame(0, 0, 5), make_iqs_frame(1, 5, 3)], capture_id=CAPTURE_ID)


def rewrite_envelope(body: bytes, *, mutate_stream=None, mutate_header=None, mutate_footer=None) -> bytes:
    """Rebuild outer CRCs around malformed inner data so each fault is reached."""
    header_values = list(ENV.HEADER.unpack_from(body))
    stream_size = header_values[7]
    stream = bytearray(body[ENV.HEADER_BYTES:ENV.HEADER_BYTES + stream_size])
    footer_values = list(ENV.FOOTER.unpack_from(body, ENV.HEADER_BYTES + stream_size))
    if mutate_stream:
        mutate_stream(stream)
    if mutate_header:
        mutate_header(header_values)
    if mutate_footer:
        mutate_footer(footer_values)
    header_values[20] = zlib.crc32(stream) & 0xFFFFFFFF
    header_values[21] = 0
    header_prefix = ENV.HEADER.pack(*header_values)[:-4]
    header_values[21] = zlib.crc32(header_prefix) & 0xFFFFFFFF
    header = ENV.HEADER.pack(*header_values)
    footer_values[8] = header_values[20]
    footer_values[9] = 0
    footer_prefix = ENV.FOOTER.pack(*footer_values)[:-4]
    footer_values[9] = zlib.crc32(footer_prefix) & 0xFFFFFFFF
    footer = ENV.FOOTER.pack(*footer_values)
    return header + bytes(stream) + footer


def decoded_fixture(*, lines=None, body=None, expected_id=CAPTURE_ID):
    fixture = valid_fixture() if lines is None or body is None else None
    start, safe, ready, begin, encoded = fixture or (None, None, None, None, None)
    if lines is not None:
        start, safe, ready, begin = lines
    if body is None:
        body = encoded
    return ENV.decode_export(
        start_line=start,
        safeinfo_line=safe,
        readiness_line=ready,
        begin_line=begin,
        body=body,
        expected_capture_id=expected_id,
    )


class SpoolEnvelopeTests(unittest.TestCase):
    def test_frozen_sizes_and_valid_export_matches_existing_iqs_oracle(self):
        start, safe, ready, begin, body = valid_fixture()
        self.assertEqual(ENV.HEADER.size, 88)
        self.assertEqual(ENV.FOOTER.size, 52)
        result = ENV.decode_export(
            start_line=start, safeinfo_line=safe, readiness_line=ready,
            begin_line=begin, body=body, expected_capture_id=CAPTURE_ID,
        )
        self.assertEqual(result.header.capture_id.hex(), CAPTURE_ID)
        self.assertEqual(result.header.frame_count, 2)
        self.assertEqual(result.header.sample_count, 8)
        self.assertEqual(result.header.stream_bytes, len(result.raw_iqs_stream))
        self.assertEqual(QUAL.parse_iqs(result.raw_iqs_stream), [(0, 0, 5), (1, 5, 3)])

    def test_explicit_250k_two_second_profile_validates_its_own_frame_and_header_fields(self):
        profile = ENV.PROFILE_250K_2S
        fixture = ENV.encode_fixture(
            [make_iqs_frame(0, 0, 5, decimation=64)], capture_id=CAPTURE_ID,
            profile=profile, elapsed_us=2_000_031,
        )
        start, safe, ready, begin, body = fixture
        result = ENV.decode_export(
            start_line=start, safeinfo_line=safe, readiness_line=ready,
            begin_line=begin, body=body, expected_capture_id=CAPTURE_ID,
            profile=profile,
        )
        self.assertEqual(profile.expected_samples, 500_000)
        self.assertEqual(profile.output_rate_hz, 250_000)
        self.assertEqual(result.header.duration_ms, 2000)
        self.assertEqual(result.header.decimation, 64)
        self.assertEqual(result.frames[0].decimation, 64)
        with self.assertRaises(ENV.EnvelopeError):
            ENV.decode_export(
                start_line=start, safeinfo_line=safe, readiness_line=ready,
                begin_line=begin, body=body, expected_capture_id=CAPTURE_ID,
            )

    def test_profile_duration_bounds_are_not_interchangeable(self):
        profile = ENV.PROFILE_250K_2S
        start, safe, ready, begin, body = ENV.encode_fixture(
            [make_iqs_frame(0, 0, 5, decimation=64)], capture_id=CAPTURE_ID,
            profile=profile, elapsed_us=2_100_001,
        )
        with self.assertRaisesRegex(ENV.EnvelopeError, "elapsed capture time"):
            ENV.decode_export(
                start_line=start, safeinfo_line=safe, readiness_line=ready,
                begin_line=begin, body=body, expected_capture_id=CAPTURE_ID,
                profile=profile,
            )

    def test_partial_header_stream_footer_and_trailing_bytes_fail(self):
        lines = valid_fixture()[:4]
        body = valid_fixture()[4]
        for damaged in (body[:20], body[:-1], body[:-ENV.FOOTER_BYTES], body + b"x"):
            with self.subTest(size=len(damaged)), self.assertRaises(ENV.EnvelopeError):
                decoded_fixture(lines=lines, body=damaged)

    def test_bad_outer_header_and_footer_crc_fail(self):
        start, safe, ready, begin, body = valid_fixture()
        lines = (start, safe, ready, begin)
        bad_header = bytearray(body)
        bad_header[10] ^= 1
        with self.assertRaisesRegex(ENV.EnvelopeError, "header CRC"):
            decoded_fixture(lines=lines, body=bytes(bad_header))
        bad_footer = bytearray(body)
        bad_footer[-8] ^= 1
        with self.assertRaisesRegex(ENV.EnvelopeError, "footer CRC"):
            decoded_fixture(lines=lines, body=bytes(bad_footer))

    def test_bad_frame_crc_rejected_after_outer_stream_crc_is_rebuilt(self):
        start, safe, ready, begin, body = valid_fixture()
        frame_1_len = 24 + 5 * 2 + 4

        def damage(stream):
            stream[frame_1_len - 1] ^= 0x40

        repaired_outer = rewrite_envelope(body, mutate_stream=damage)
        with self.assertRaisesRegex(ENV.EnvelopeError, "IQS1 frame CRC"):
            decoded_fixture(lines=(start, safe, ready, begin), body=repaired_outer)

    def test_sequence_and_sample_index_gaps_rejected_with_valid_frame_crcs(self):
        start, safe, ready, begin, body = valid_fixture()
        second_frame = 24 + 5 * 2 + 4

        def sequence_gap(stream):
            struct.pack_into("<I", stream, second_frame + 4, 2)
            frame_end = second_frame + 24 + 3 * 2
            struct.pack_into("<I", stream, frame_end, zlib.crc32(stream[second_frame:frame_end]) & 0xFFFFFFFF)

        def index_gap(stream):
            struct.pack_into("<Q", stream, second_frame + 8, 6)
            frame_end = second_frame + 24 + 3 * 2
            struct.pack_into("<I", stream, frame_end, zlib.crc32(stream[second_frame:frame_end]) & 0xFFFFFFFF)

        for mutate in (sequence_gap, index_gap):
            damaged = rewrite_envelope(body, mutate_stream=mutate)
            with self.subTest(mutate=mutate.__name__), self.assertRaisesRegex(ENV.EnvelopeError, "sequence or sample-index"):
                decoded_fixture(lines=(start, safe, ready, begin), body=damaged)

    def test_wrong_start_status_begin_header_or_footer_id_fails(self):
        start, safe, ready, begin, body = valid_fixture()
        other = "f" * 32
        with self.assertRaisesRegex(ENV.EnvelopeError, "start acknowledgment"):
            decoded_fixture(lines=(f"SPOOL CAPTURE_STARTED id={other}", safe, ready, begin), body=body)
        with self.assertRaisesRegex(ENV.EnvelopeError, "READY capture ID"):
            decoded_fixture(lines=(start, safe, ready.replace(CAPTURE_ID, other), begin), body=body)
        with self.assertRaisesRegex(ENV.EnvelopeError, "begin capture ID"):
            decoded_fixture(lines=(start, safe, ready, begin.replace(CAPTURE_ID, other)), body=body)

        bad_header_id = rewrite_envelope(body, mutate_header=lambda values: values.__setitem__(3, bytes.fromhex(other)))
        with self.assertRaisesRegex(ENV.EnvelopeError, "SPH1 capture ID"):
            decoded_fixture(lines=(start, safe, ready, begin), body=bad_header_id)
        bad_footer_id = rewrite_envelope(body, mutate_footer=lambda values: values.__setitem__(3, bytes.fromhex(other)))
        with self.assertRaisesRegex(ENV.EnvelopeError, "SPF1 identity"):
            decoded_fixture(lines=(start, safe, ready, begin), body=bad_footer_id)

    def test_missing_verified_off_or_ready_receipt_fails_before_payload(self):
        start, safe, ready, begin, body = valid_fixture()
        with self.assertRaisesRegex(ENV.EnvelopeError, "SAFEINFO"):
            decoded_fixture(lines=(start, safe.replace("radio=off", "radio=on"), ready, begin), body=body)
        for missing in ("", "SPOOL BUSY id=" + CAPTURE_ID):
            with self.subTest(status=missing), self.assertRaisesRegex(ENV.EnvelopeError, "SPOOL READY"):
                decoded_fixture(lines=(start, safe, missing, begin), body=body)
        with self.assertRaisesRegex(ENV.EnvelopeError, "receiver/radio off"):
            decoded_fixture(lines=(start, safe, ready.replace("rx_off=1", "rx_off=0"), begin), body=body)

    def test_overflow_drop_and_guard_declarations_cannot_be_ready(self):
        for field, value, message in (
            ("overflow", 1, "overflow or dropped"),
            ("dropped", 1, "overflow or dropped"),
            ("guards", 3, "guard checks"),
        ):
            start, safe, ready, begin, body = ENV.encode_fixture(
                [make_iqs_frame(0, 0, 5)], capture_id=CAPTURE_ID,
                **({"overflow_count": value} if field == "overflow" else
                   {"drop_count": value} if field == "dropped" else {"guard_flags": value}),
            )
            with self.subTest(field=field), self.assertRaisesRegex(ENV.EnvelopeError, message):
                decoded_fixture(lines=(start, safe, ready, begin), body=body)

    def test_header_overflow_and_drop_declarations_are_rejected(self):
        start, safe, ready, begin, body = valid_fixture()
        for field_index in (8, 9):
            damaged = rewrite_envelope(body, mutate_header=lambda values, i=field_index: values.__setitem__(i, 1))
            with self.subTest(field_index=field_index), self.assertRaisesRegex(ENV.EnvelopeError, "overflow or dropped"):
                decoded_fixture(lines=(start, safe, ready, begin), body=damaged)

    def test_header_footer_counts_flags_and_transfer_status_must_agree(self):
        start, safe, ready, begin, body = valid_fixture()
        bad_count = rewrite_envelope(body, mutate_header=lambda values: values.__setitem__(5, values[5] + 1))
        with self.assertRaises(ENV.EnvelopeError):
            decoded_fixture(lines=(start, safe, ready, begin), body=bad_count)
        bad_status = rewrite_envelope(body, mutate_header=lambda values: values.__setitem__(4, 0))
        with self.assertRaisesRegex(ENV.EnvelopeError, "status flags"):
            decoded_fixture(lines=(start, safe, ready, begin), body=bad_status)
        bad_guard = rewrite_envelope(body, mutate_header=lambda values: values.__setitem__(19, 1))
        with self.assertRaisesRegex(ENV.EnvelopeError, "guard flags"):
            decoded_fixture(lines=(start, safe, ready, begin), body=bad_guard)
        bad_footer_count = rewrite_envelope(body, mutate_footer=lambda values: values.__setitem__(5, values[5] + 1))
        with self.assertRaisesRegex(ENV.EnvelopeError, "SPF1 identity/count/CRC"):
            decoded_fixture(lines=(start, safe, ready, begin), body=bad_footer_count)
        bad_transfer = rewrite_envelope(body, mutate_footer=lambda values: values.__setitem__(4, 0))
        with self.assertRaisesRegex(ENV.EnvelopeError, "transfer incomplete"):
            decoded_fixture(lines=(start, safe, ready, begin), body=bad_transfer)

    def test_whole_stream_crc_fails_even_when_all_lengths_match(self):
        start, safe, ready, begin, body = valid_fixture()
        damaged = bytearray(body)
        damaged[ENV.HEADER_BYTES + 24] ^= 0x80
        with self.assertRaisesRegex(ENV.EnvelopeError, "whole IQS1 stream CRC"):
            decoded_fixture(lines=(start, safe, ready, begin), body=bytes(damaged))


if __name__ == "__main__":
    unittest.main()
