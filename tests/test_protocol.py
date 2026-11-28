import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.protocol import FrameParser, KIND_TRANSPORT, encode_frame


class FrameProtocolTests(unittest.TestCase):
    def test_fragmented_stream_and_resynchronization(self):
        one = encode_frame(KIND_TRANSPORT, 7, 1234, bytes(range(100)))
        two = encode_frame(KIND_TRANSPORT, 8, 2234, b"second")
        parser = FrameParser()
        self.assertEqual(parser.feed(b"noise" + one[:9]), [])
        frames = parser.feed(one[9:] + two)
        self.assertEqual([frame.sequence for frame in frames], [7, 8])
        self.assertEqual(frames[0].payload, bytes(range(100)))
        self.assertEqual(parser.stats.frames_ok, 2)
        self.assertGreaterEqual(parser.stats.resync_bytes, 5)

    def test_crc_and_sequence_gaps_are_counted(self):
        bad = bytearray(encode_frame(KIND_TRANSPORT, 1, 10, b"bad"))
        bad[-1] ^= 0x80
        good1 = encode_frame(KIND_TRANSPORT, 2, 20, b"one")
        good2 = encode_frame(KIND_TRANSPORT, 4, 40, b"two")
        parser = FrameParser()
        frames = parser.feed(bytes(bad) + good1 + good2)
        self.assertEqual([frame.sequence for frame in frames], [2, 4])
        self.assertEqual(parser.stats.crc_errors, 1)
        self.assertEqual(parser.stats.sequence_gaps, 1)

    def test_wire_limits_are_enforced(self):
        with self.assertRaises(ValueError):
            encode_frame(1, 0, 0, bytes(513))
        with self.assertRaises(ValueError):
            encode_frame(1, -1, 0, b"")


if __name__ == "__main__":
    unittest.main()
