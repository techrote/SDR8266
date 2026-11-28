import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.formats import read_cf32
from sdr8266.interoperability import import_s3_indexed_i8


def write_source(root: Path, raw: bytes, *, gap: bool = False,
                 crc_errors: int = 0) -> tuple[Path, Path, Path]:
    source = root / "iq-indexed.i8"
    source.write_bytes(raw)
    integrity = root / "iq-integrity.json"
    samples = len(raw) // 2
    data = {
        "frames": 1,
        "valid_samples_in_frames": samples - int(gap),
        "crc_errors": crc_errors,
        "invalid_headers": 0,
        "resync_discarded_bytes": 0,
        "missing_frame_sequences": 0,
        "duplicate_frame_sequences": 0,
        "reordered_frame_sequences": 0,
        "sample_gap_events": int(gap),
        "missing_output_samples_between_valid_frames": int(gap),
        "overlapping_output_samples": 0,
        "gap_flag_frames": 0,
        "drop_flag_frames": 0,
        "trailing_unparsed_bytes": 0,
        "finite_boundary_observed": True,
        "start": {
            "input_sample_rate_hz": 128000,
            "output_sample_rate_hz": 1000,
            "decimation": 128,
            "bits_per_component": 8,
            "frequency_mhz": 2433,
        },
        "end": {"status": 0, "frames": 1, "drops": 0},
    }
    integrity.write_text(json.dumps(data), encoding="utf-8")
    erasures = root / "iq-erasures.json"
    erasures.write_text(json.dumps({
        "origin_output_sample_index": 0,
        "erasures": ([{"first_sample": samples - 1, "sample_count": 1}] if gap else []),
    }), encoding="utf-8")
    return source, integrity, erasures


class InteroperabilityTests(unittest.TestCase):
    def test_clean_s3_i_neg_q_converts_to_workbench_cf32(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, integrity, erasures = write_source(root, bytes([64, 32, -128 & 0xFF, -64 & 0xFF]))
            output = root / "capture.cf32"
            receipt = import_s3_indexed_i8(source, integrity, erasures, output)
            iq, metadata = read_cf32(output)
            self.assertAlmostEqual(iq[0].real, 0.5)
            self.assertAlmostEqual(iq[0].imag, -0.25)
            self.assertAlmostEqual(iq[1].real, -1.0)
            self.assertAlmostEqual(iq[1].imag, 0.5)
            self.assertEqual(receipt["sample_count"], 2)
            self.assertEqual(receipt["sample_rate_hz"], 1000)
            self.assertEqual(metadata["source_format"], "signed-int8-interleaved-I,-Q")
            self.assertEqual(metadata["gap_count"], 0)

    def test_gap_indexed_capture_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, integrity, erasures = write_source(root, bytes([1, 2, 3, 4]), gap=True)
            with self.assertRaisesRegex(ValueError, "IQ gaps/drop placeholders"):
                import_s3_indexed_i8(source, integrity, erasures, root / "capture.cf32")

    def test_corrupt_or_incomplete_source_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, integrity, erasures = write_source(root, bytes([1, 2, 3, 4]), crc_errors=1)
            with self.assertRaisesRegex(ValueError, "CRC errors"):
                import_s3_indexed_i8(source, integrity, erasures, root / "capture.cf32")

    def test_odd_byte_input_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, integrity, erasures = write_source(root, bytes([1, 2, 3]))
            with self.assertRaisesRegex(ValueError, "even byte count"):
                import_s3_indexed_i8(source, integrity, erasures, root / "capture.cf32")

    def test_inconsistent_sample_rate_metadata_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, integrity, erasures = write_source(root, bytes([1, 2, 3, 4]))
            metadata = json.loads(integrity.read_text(encoding="utf-8"))
            metadata["start"]["output_sample_rate_hz"] = 999
            integrity.write_text(json.dumps(metadata), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "disagrees with input rate/decimation"):
                import_s3_indexed_i8(source, integrity, erasures, root / "capture.cf32")


if __name__ == "__main__":
    unittest.main()
