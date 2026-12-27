import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "host"))

import protocol
import run as host_run


class FakePort:
    def __init__(self, chunks):
        self.chunks = list(chunks)
        self.read_limits = []

    def read(self, size):
        self.read_limits.append(size)
        return self.chunks.pop(0) if self.chunks else b""


class FakeWritePort:
    def __init__(self, accepted=None, lines=()):
        self.accepted = accepted
        self.lines = list(lines)
        self.writes = []
        self.flushed = False

    def readline(self):
        return self.lines.pop(0) if self.lines else b""

    def write(self, data):
        self.writes.append(data)
        return len(data) if self.accepted is None else self.accepted

    def flush(self):
        self.flushed = True


class ProtocolTests(unittest.TestCase):
    def test_explicit_start_is_one_fixed_control_line(self):
        ready_split = len(host_run.READY_LINE) // 2
        port = FakeWritePort(lines=[host_run.READY_LINE[:ready_split],
                                    host_run.READY_LINE[ready_split:],
                                    host_run.READY_LINE, host_run.BEGIN_LINE])
        accepted, begin_ns = host_run.send_start(port, timeout_s=0.1)
        self.assertEqual(accepted, len(b"START\n"))
        self.assertGreater(begin_ns, 0)
        self.assertEqual(port.writes, [b"START\n"])
        self.assertTrue(port.flushed)

    def test_explicit_start_rejects_a_short_write(self):
        port = FakeWritePort(accepted=2, lines=[host_run.READY_LINE])
        with self.assertRaisesRegex(host_run.StartHandshakeError, "short write") as caught:
            host_run.send_start(port, timeout_s=0.1)
        self.assertEqual(caught.exception.bytes_accepted, 2)

    def test_explicit_start_rejects_unexpected_control_line_without_starting(self):
        port = FakeWritePort(lines=[b"UNKNOWN\n"])
        with self.assertRaisesRegex(host_run.StartHandshakeError, "READY handshake"):
            host_run.send_start(port, timeout_s=0.1)
        self.assertEqual(port.writes, [])

    def test_explicit_start_timeout_does_not_send_command(self):
        port = FakeWritePort()
        with self.assertRaisesRegex(host_run.StartHandshakeError, "READY handshake"):
            host_run.send_start(port, timeout_s=0.01)
        self.assertEqual(port.writes, [])

    def test_fixture_round_trip_and_completion(self):
        raw, payload = protocol.make_fixture()
        header, decoded = protocol.parse_bulk(raw)
        self.assertEqual(decoded, payload)
        completion = protocol.parse_end(protocol.make_end(header), header)
        self.assertEqual(completion["frames_sent"], 3)
        self.assertEqual(completion["wire_bytes"], len(raw))

    def test_rejects_truncation(self):
        raw, _ = protocol.make_fixture()
        with self.assertRaisesRegex(ValueError, "truncated or oversized"):
            protocol.parse_bulk(raw[:-1])

    def test_rejects_bad_frame_sequence(self):
        raw, _ = protocol.make_fixture()
        corrupt = bytearray(raw)
        corrupt[protocol.HEADER.size + 4] = 1
        with self.assertRaisesRegex(ValueError, "sequence"):
            protocol.parse_bulk(bytes(corrupt))

    def test_rejects_crc_corruption(self):
        raw, _ = protocol.make_fixture()
        corrupt = bytearray(raw)
        corrupt[protocol.HEADER.size + 12] ^= 0x80
        with self.assertRaisesRegex(ValueError, "CRC mismatch"):
            protocol.parse_bulk(bytes(corrupt))

    def test_rejects_payload_pattern_change_with_repaired_crc(self):
        raw, _ = protocol.make_fixture()
        corrupt = bytearray(raw)
        data_at = protocol.HEADER.size + protocol.FRAME_HEADER.size
        corrupt[data_at] ^= 1
        _, seq, length, _ = protocol.FRAME_HEADER.unpack_from(corrupt, protocol.HEADER.size)
        crc = protocol.zlib.crc32(corrupt[data_at:data_at + length]) & 0xFFFFFFFF
        protocol.FRAME_HEADER.pack_into(corrupt, protocol.HEADER.size,
                                        protocol.FRAME_MAGIC, seq, length, crc)
        with self.assertRaisesRegex(ValueError, "deterministic payload"):
            protocol.parse_bulk(bytes(corrupt))

    def test_rejects_bad_completion_crc_and_status(self):
        raw, _ = protocol.make_fixture()
        header, _ = protocol.parse_bulk(raw)
        completion = bytearray(protocol.make_end(header))
        completion[-1] ^= 0x40
        with self.assertRaisesRegex(ValueError, "completion receipt CRC"):
            protocol.parse_end(bytes(completion), header)
        with self.assertRaisesRegex(ValueError, "transport failure status"):
            protocol.parse_end(protocol.make_end(header, status=2), header)

    def test_host_reader_accumulates_chunks_and_times_first_byte_once(self):
        expected = (b"x" * 65536) + b"y"
        port = FakePort([b"x" * 65536, b"y"])
        observed = bytearray()
        first_byte_stamps = []
        data = host_run.read_exact(port, len(expected), time.monotonic() + 1, observed,
                                   first_byte_stamps.append, stall_timeout_s=0.01)
        self.assertEqual(data, expected)
        self.assertEqual(observed, data)
        self.assertEqual(len(first_byte_stamps), 1)
        self.assertEqual(port.read_limits, [65536, 1])

    def test_host_reader_fails_closed_on_stall(self):
        port = FakePort([])
        with self.assertRaises(host_run.IncompleteRead) as caught:
            host_run.read_exact(port, 1, time.monotonic() + 1, bytearray(),
                                stall_timeout_s=0.001)
        self.assertTrue(caught.exception.stalled)
        self.assertEqual(caught.exception.received, 0)


if __name__ == "__main__":
    unittest.main()
