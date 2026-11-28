import unittest
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.protocol import Frame, FrameParser, KIND_IQ_CF32, KIND_TRANSPORT, encode_frame
from sdr8266.rxwire import (RX_RECORD_DTYPE, RxCaptureAttemptError,
                            _read_rx_end, capture_rx,
                            decode_iq_estimator_frames)


class RxWireTests(unittest.TestCase):
    def make_frames(self, cycles: np.ndarray, i: np.ndarray, q: np.ndarray) -> list[Frame]:
        records = np.empty(cycles.size, dtype=RX_RECORD_DTYPE)
        records["cycles"] = cycles
        records["i"] = i
        records["q"] = q
        raw = records.tobytes()
        frames = []
        for sequence, start in enumerate(range(0, len(raw), 64 * RX_RECORD_DTYPE.itemsize)):
            payload = raw[start:start + 64 * RX_RECORD_DTYPE.itemsize]
            frames.extend(FrameParser().feed(encode_frame(KIND_IQ_CF32, sequence, sequence * 100, payload)))
        return frames

    def test_decodes_signed_iq_and_cycle_counter_wrap(self) -> None:
        step = 2240
        cycles = (0xFFFFF000 + np.arange(130, dtype=np.uint64) * step).astype(np.uint32)
        i = np.linspace(-1200, 1200, cycles.size).round().astype(np.int16)
        q = np.full(cycles.size, -900, dtype=np.int16)
        iq, observed_cycles, metrics = decode_iq_estimator_frames(
            self.make_frames(cycles, i, q), cpu_mhz=80.0, expected_samples=130)

        self.assertEqual(observed_cycles[0], cycles[0])
        self.assertAlmostEqual(metrics["sample_rate_hz_observed_median"], 80_000_000 / step)
        self.assertAlmostEqual(iq[0].imag, -900 / 32768.0)
        self.assertEqual(metrics["intervals_invalid"], 0)
        self.assertGreaterEqual(metrics["capture_duration_s_from_cycles"], 0)

    def test_rejects_wrong_kind_and_incomplete_capture(self) -> None:
        frame = Frame(KIND_TRANSPORT, 0, 0, b"\0" * RX_RECORD_DTYPE.itemsize)
        with self.assertRaisesRegex(ValueError, "unexpected frame type"):
            decode_iq_estimator_frames([frame], 80.0)

        cycles = np.arange(4, dtype=np.uint32) * 100
        i = np.zeros(4, dtype=np.int16)
        q = np.zeros(4, dtype=np.int16)
        with self.assertRaisesRegex(ValueError, "expected 5"):
            decode_iq_estimator_frames(self.make_frames(cycles, i, q), 80.0, expected_samples=5)

    def test_invalid_capture_request_reports_that_acquisition_did_not_start(self) -> None:
        with self.assertRaises(RxCaptureAttemptError) as caught:
            capture_rx("COM21", "Board A", channel=0, sample_count=64, window_k=8,
                       owned_source_label="", output_prefix="unused")
        self.assertEqual(caught.exception.stage, "host-validation")
        self.assertIs(caught.exception.capture_started, False)

    def test_rx_end_line_is_recovered_when_coalesced_with_last_binary_read(self) -> None:
        class NoReadNeeded:
            def readline(self):
                raise AssertionError("terminal line was already consumed with the final frame")

        wire = bytearray(b"S26B-binary-frame\r\nRX_END radio=off\r\n")
        verified, line = _read_rx_end(NoReadNeeded(), wire)
        self.assertTrue(verified)
        self.assertEqual(line, "RX_END radio=off")

    def test_rx_end_line_can_arrive_after_the_final_binary_read(self) -> None:
        class DelayedLine:
            def readline(self):
                return b"RX_END radio=off\r\n"

        wire = bytearray(b"S26B-binary-frame")
        verified, line = _read_rx_end(DelayedLine(), wire)
        self.assertTrue(verified)
        self.assertEqual(line, "RX_END radio=off")
        self.assertTrue(wire.endswith(b"RX_END radio=off\r\n"))


if __name__ == "__main__":
    unittest.main()
