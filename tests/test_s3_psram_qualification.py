import importlib.util
from pathlib import Path
import struct
import sys
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'specimens/s3-psram-probe'))
SPEC = importlib.util.spec_from_file_location('psram_qualification', ROOT / 'specimens/s3-psram-probe/analyze_qualification.py')
QUAL = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(QUAL)


def frame(sequence=0, index=0, flags=0):
    header = struct.pack('<4sIQHBBHBB', b'IQS1', sequence, index, 3, 8, flags, 128, 0, 7)
    data = header + bytes([1, 2, 3, 4, 5, 6])
    return data + struct.pack('<I', zlib.crc32(data) & 0xffffffff)


class QualificationTests(unittest.TestCase):
    def test_exact_frames_and_partial_last_frame(self):
        self.assertEqual(QUAL.parse_iqs(frame() + frame(1, 3)), [(0, 0, 3), (1, 3, 3)])

    def test_crc_damage_is_rejected(self):
        raw = bytearray(frame())
        raw[QUAL.HEADER.size] ^= 1
        with self.assertRaises(ValueError):
            QUAL.parse_iqs(raw)

    def test_empty_truncated_and_trailing_data_are_rejected(self):
        for raw in [b'', frame()[:-1], frame() + b'X']:
            with self.subTest(size=len(raw)), self.assertRaises(ValueError):
                QUAL.parse_iqs(raw)

    def test_sequence_index_and_device_gap_flags_are_checked(self):
        for raw in [frame() + frame(2, 3), frame() + frame(1, 4), frame(flags=1)]:
            with self.assertRaises(ValueError):
                QUAL.parse_iqs(raw)

    def test_retained_three_run_evidence_replays(self):
        result = QUAL.analyze(ROOT / 'evidence/physical/auxiliary/s3-psram-probe-20261130')
        self.assertEqual(result['result'], 'PASS')
        self.assertEqual(result['total_frames'], 3297)
        self.assertEqual(result['total_samples'], 1687813)


if __name__ == '__main__':
    unittest.main()
