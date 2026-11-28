import math
import struct
import unittest
import zlib
from bytebang import radio


class RadioModelTests(unittest.TestCase):
    def test_extreme_luminance_and_independent_counts(self):
        original = [[0, 255, 0, 255], [255, 0, 255, 0]]
        packets = radio.encode_frame(original, osr=8, frame_id=19)
        # On-wire fixture independently asserts the actual one-bit payload.
        self.assertEqual(packets[0][-8:-4], b"\x00\xff\x00\xff")
        result = radio.reconstruct(packets, width=4, height=2, frame_id=19)
        self.assertEqual(result.rows, tuple(map(tuple, original)))
        self.assertEqual(result.missing_lines, ())

    def test_fractional_intensity_error_bound(self):
        frame = [list(range(0, 256, 4)) for _ in range(3)]
        packets = radio.encode_frame(frame, osr=16)
        result = radio.reconstruct(packets, width=64, height=3, osr=16)
        for source, recovered in zip(frame, result.rows):
            self.assertTrue(all(abs(a - b) <= 16 for a, b in zip(source, recovered)))

    def test_header_crc_rejection(self):
        packet = bytearray(radio.encode_frame([[0, 255]], osr=8)[0])
        packet[8] ^= 1
        with self.assertRaisesRegex(ValueError, "header CRC"):
            radio.parse_line(bytes(packet))

    def test_payload_crc_is_erasure_not_silent_picture(self):
        packet = bytearray(radio.encode_frame([[0, 255]], osr=8)[0])
        packet[-5] ^= 1
        parsed = radio.parse_line(bytes(packet))
        self.assertFalse(parsed.payload_crc_ok)
        result = radio.reconstruct([bytes(packet)], width=2, height=1)
        self.assertEqual(result.rows, (None,))
        self.assertEqual(result.rejected_payloads, 1)

    def test_missing_reordered_duplicate_and_foreign_rows(self):
        packets = radio.encode_frame([[0], [64], [128], [255]])
        foreign = radio.encode_frame([[0], [64], [128], [255]], frame_id=3)[0]
        result = radio.reconstruct([packets[3], packets[0], packets[0], foreign], width=1, height=4)
        self.assertEqual(result.missing_lines, (1, 2))
        self.assertEqual(result.duplicate_lines, 1)
        self.assertEqual(result.foreign_lines, 1)

    def test_sparse_updates_remain_erasures(self):
        packets = radio.encode_frame([[0], [64], [128], [255]], row_stride=2)
        result = radio.reconstruct(packets, width=1, height=4)
        self.assertEqual(result.missing_lines, (1, 3))

    def test_no_headers_leaves_ber_unknown(self):
        metrics, result = radio.run_experiment([[0, 127, 255]], drop_probability=1)
        self.assertEqual(result.missing_lines, (0,))
        self.assertIsNone(metrics["conditional_payload_ber"])
        self.assertEqual(metrics["conditional_payload_bits_compared"], 0)
        self.assertIsNone(metrics["measured_payload_goodput_bps"])

    def test_noise_is_deterministic_and_detected(self):
        frame = [list(range(64)) for _ in range(30)]
        a, _ = radio.run_experiment(frame, bit_error_probability=0.001, seed=4)
        b, _ = radio.run_experiment(frame, bit_error_probability=0.001, seed=4)
        self.assertEqual(a, b)
        self.assertGreater(a["rejected_headers"] + a["rejected_payloads"], 0)
        self.assertGreater(a["conditional_payload_bits_compared"], 0)

    def test_deadline_schedule_has_no_accumulated_rounding_error(self):
        schedule = radio.rational_write_schedule(8_832_000, writes=10000)
        self.assertEqual(schedule[0], 0)
        self.assertEqual(set(b - a for a, b in zip(schedule, schedule[1:])), {27, 28})
        for n in (1, 2, 10, 9999):
            # Independent rational inequality in integer arithmetic.
            self.assertLessEqual(schedule[n] * 8_832_000, n * 240_000_000)
            self.assertGreater((schedule[n] + 1) * 8_832_000, n * 240_000_000)

    def test_aperture_not_throughput(self):
        result = radio.aperture_budget(requested_symbol_hz=4_416_000, nominal_rx_sample_hz=80_000_000)
        self.assertAlmostEqual(result["nominal_aperture_seconds"], 204.75e-6)
        self.assertAlmostEqual(result["ideal_symbols_in_aperture"], 904.176)
        self.assertIsNone(result["continuous_throughput"])

    def test_am_nyquist_and_analytic_quarter_cycles(self):
        signal = radio.am_envelope_model([0, 1, 0, 1], carrier_hz=1, sample_hz=4)
        for value, expected in zip(signal, (0.5, 0.0, -0.5, 0.0)):
            self.assertAlmostEqual(value, expected)
        with self.assertRaises(ValueError):
            radio.am_envelope_model([0], carrier_hz=2, sample_hz=4)

    def test_invalid_and_resource_bounds(self):
        for frame in ([], [[]], [[256]], [[-1]], [[0], [1, 2]], [[float("nan")]], [[True]]):
            with self.assertRaises(ValueError):
                radio.encode_frame(frame)
        for osr in (0, 65, -1, 1.5, True):
            with self.assertRaises(ValueError):
                radio.encode_frame([[0]], osr=osr)
        for probability in (-0.1, 1.1, math.nan, math.inf):
            with self.assertRaises(ValueError):
                radio.impair_packets([], drop_probability=probability)
        packet = radio.encode_frame([[255]])[0]
        for raw in (packet[:-1], packet + b"x", b"", b"x" * 15):
            with self.assertRaises(ValueError):
                radio.parse_line(raw)

    def test_empty_packet_stream_cannot_evade_resource_budget(self):
        with self.assertRaisesRegex(ValueError, "packet count"):
            radio.reconstruct((b"" for _ in range(4097)), width=1, height=1)
        with self.assertRaisesRegex(ValueError, "packet budget"):
            radio.impair_packets([b""] * 4097)

    def test_padding_and_wrong_version_rejected_even_with_crc(self):
        packet = bytearray(radio.encode_frame([[255]], osr=1)[0])
        packet[-5] |= 1
        packet[-4:] = struct.pack(">I", zlib.crc32(packet[24:-4]))
        with self.assertRaisesRegex(ValueError, "padding"):
            radio.parse_line(bytes(packet))
        packet = bytearray(radio.encode_frame([[255]], osr=8)[0])
        packet[4] = 2
        packet[20:24] = struct.pack(">I", zlib.crc32(packet[:20]))
        with self.assertRaisesRegex(ValueError, "unsupported"):
            radio.parse_line(bytes(packet))


if __name__ == "__main__":
    unittest.main()
