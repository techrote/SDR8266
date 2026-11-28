import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.digital import channel, encode_frame
from sdr8266.formats import write_cf32
from sdr8266.linkreplay import replay_link_capture


class LinkReplayTests(unittest.TestCase):
    def _capture(self, directory: str, iq: np.ndarray,
                 extra_metadata: dict | None = None) -> Path:
        metadata = {
            "capture_mode": "synthetic-bpsk-channel-output",
            "gap_count": 0,
            "dropped_samples": 0,
            "rf_or_hardware_used": False,
        }
        metadata.update(extra_metadata or {})
        path, _ = write_cf32(Path(directory) / "frame.cf32", iq, 24000.0, metadata)
        return path

    def test_capture_replay_verifies_frame_sequence_payload_and_ber(self):
        payload = b"ESP8266 replay fixture"
        sequence = 0x8266
        tx = encode_frame(payload, sequence, samples_per_symbol=8)
        rx = channel(tx, 24000.0, snr_db=35.0, cfo_hz=360.0, phase_rad=1.1,
                     timing_offset_samples=3, seed=8266)
        with tempfile.TemporaryDirectory() as temporary:
            path = self._capture(temporary, rx)
            result = replay_link_capture(path, 8, payload, sequence)

        self.assertEqual(result["result"], "PASS")
        self.assertTrue(result["frame_detected"])
        self.assertTrue(result["crc_valid"])
        self.assertEqual(result["sequence"], sequence)
        self.assertEqual(result["payload_bit_errors"], 0)
        self.assertEqual(result["payload_bit_denominator"], len(payload) * 8)
        self.assertEqual(result["payload_ber"], 0.0)
        self.assertEqual(result["frame_sample_offset"], 3)
        self.assertGreater(result["offered_payload_rate_bps"], 0.0)
        self.assertAlmostEqual(result["crc_valid_payload_goodput_bps"],
                               result["offered_payload_rate_bps"])
        self.assertAlmostEqual(result["estimated_cfo_hz"], 360.0, delta=1.0)
        self.assertFalse(result["rf_or_hardware_used"])

    def test_expected_payload_mismatch_counts_against_explicit_denominator(self):
        payload = b"actual"
        tx = encode_frame(payload, 7, samples_per_symbol=6)
        rx = channel(tx, 24000.0, snr_db=50.0, phase_rad=0.7, seed=21)
        with tempfile.TemporaryDirectory() as temporary:
            path = self._capture(temporary, rx)
            result = replay_link_capture(path, 6, b"actuax", 7)

        self.assertEqual(result["result"], "FAIL")
        self.assertTrue(result["crc_valid"])
        self.assertFalse(result["expected_payload_matches"])
        self.assertEqual(result["payload_bit_denominator"], len(payload) * 8)
        self.assertGreater(result["payload_bit_errors"], 0)
        self.assertEqual(result["payload_bits_unavailable"], 0)

    def test_length_mismatch_reports_unavailable_bits_outside_ber_denominator(self):
        payload = b"actual"
        tx = encode_frame(payload, 8, samples_per_symbol=6)
        rx = channel(tx, 24000.0, snr_db=50.0, seed=22)
        with tempfile.TemporaryDirectory() as temporary:
            path = self._capture(temporary, rx)
            result = replay_link_capture(path, 6, b"actual!", 8)

        self.assertEqual(result["result"], "FAIL")
        self.assertTrue(result["crc_valid"])
        self.assertFalse(result["payload_length_matches"])
        self.assertEqual(result["payload_bit_errors"], 0)
        self.assertEqual(result["payload_bit_denominator"], len(payload) * 8)
        self.assertEqual(result["payload_ber"], 0.0)
        self.assertEqual(result["payload_bits_unavailable"], 8)

    def test_declared_gaps_fail_closed_before_decode(self):
        iq = np.ones(256, dtype=np.complex128)
        with tempfile.TemporaryDirectory() as temporary:
            path = self._capture(temporary, iq, {"gap_count": 1})
            with self.assertRaisesRegex(ValueError, "declared gaps"):
                replay_link_capture(path)

    def test_missing_gap_metadata_is_not_assumed_to_mean_zero(self):
        payload = b"explicit metadata"
        iq = channel(encode_frame(payload, 3, samples_per_symbol=8), 24000.0,
                     snr_db=50.0, seed=9)
        with tempfile.TemporaryDirectory() as temporary:
            path = self._capture(temporary, iq)
            sidecar = path.with_suffix(path.suffix + ".json")
            metadata = json.loads(sidecar.read_text(encoding="utf-8"))
            metadata.pop("gap_count")
            sidecar.write_text(json.dumps(metadata), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "explicitly declare"):
                replay_link_capture(path)

    def test_replay_rejects_nonfinite_sample_rate_and_boolean_sequence(self):
        iq = np.ones(512, dtype=np.complex128)
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "frame.cf32"
            write_cf32(path, iq, float("inf"), {"gap_count": 0, "dropped_samples": 0})
            with self.assertRaisesRegex(ValueError, "sample rate must be finite"):
                replay_link_capture(path)

            finite_path = self._capture(temporary, iq)
            with self.assertRaisesRegex(ValueError, "integer u32"):
                replay_link_capture(finite_path, expected_sequence=True)

    def test_missing_frame_is_a_frame_error_with_payload_bits_unavailable(self):
        payload = b"lost"
        empty = np.zeros(2048, dtype=np.complex128)
        with tempfile.TemporaryDirectory() as temporary:
            path = self._capture(temporary, empty)
            result = replay_link_capture(path, 8, payload, 4)

        self.assertEqual(result["result"], "FAIL")
        self.assertFalse(result["frame_detected"])
        self.assertFalse(result["crc_valid"])
        self.assertEqual(result["frame_error_rate"], 1.0)
        self.assertIsNone(result["payload_bit_errors"])
        self.assertEqual(result["payload_bit_denominator"], 0)
        self.assertIsNone(result["payload_ber"])
        self.assertEqual(result["payload_bits_unavailable"], len(payload) * 8)
        self.assertEqual(result["crc_valid_payload_goodput_bps"], 0.0)


if __name__ == "__main__":
    unittest.main()
