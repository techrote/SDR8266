import importlib.util
import math
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "specimens" / "s3-spool" / "analyze_iqs_samples.py"
SPEC = importlib.util.spec_from_file_location("s3_spool_iqs_sample_analysis", MODULE_PATH)
ANALYSIS = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
sys.modules[SPEC.name] = ANALYSIS
SPEC.loader.exec_module(ANALYSIS)
FIXTURE_PATH = ROOT / "specimens" / "s3-spool" / "generate_iqs1_fixture.py"
FIXTURE_SPEC = importlib.util.spec_from_file_location("s3_iqs1_fixture_generator", FIXTURE_PATH)
FIXTURE = importlib.util.module_from_spec(FIXTURE_SPEC)
assert FIXTURE_SPEC is not None and FIXTURE_SPEC.loader is not None
sys.modules[FIXTURE_SPEC.name] = FIXTURE
FIXTURE_SPEC.loader.exec_module(FIXTURE)


def make_iqs_frame(bits, sample_pairs, *, sequence=0, sample_index=0, decimation=64,
                   shift=None, flags=0):
    if shift is None:
        shift = max(0, 15 - bits)
    if bits == 4:
        payload = bytes((i & 0x0F) | ((q & 0x0F) << 4) for i, q in sample_pairs)
    elif bits == 8:
        payload = bytes(value & 0xFF for pair in sample_pairs for value in pair)
    elif bits == 16:
        payload = b"".join(struct.pack("<hh", i, q) for i, q in sample_pairs)
    else:
        raise ValueError("unsupported test width")
    header = ANALYSIS.IQS_HEADER.pack(
        b"IQS1", sequence, sample_index, len(sample_pairs), bits, flags, decimation, 73, shift,
    )
    framed = header + payload
    return framed + struct.pack("<I", zlib.crc32(framed) & 0xFFFFFFFF)


class SpoolIQSampleAnalysisTests(unittest.TestCase):
    def test_decodes_signed_interleaved_i_then_q(self):
        payload = bytes((0x80, 0x7F, 0xFF, 0x80, 0x00, 0x01))
        header = ANALYSIS.IQS_HEADER.pack(b"IQS1", 0, 0, 3, 8, 0, 128, 73, 7)
        framed = header + payload
        raw = framed + struct.pack("<I", zlib.crc32(framed) & 0xFFFFFFFF)
        frame = ANALYSIS.ENV.IQSFrame(0, 0, 3, 8, 0, 128, 73, 7, raw)
        self.assertEqual(ANALYSIS.decode_iqs_samples([frame]),
                         [complex(-128, 127), complex(-1, -128), complex(0, 1)])

    def test_raw_iqs1_parser_and_decoder_cover_signed_4_8_and_16_bit_components(self):
        cases = (
            (4, [(-8, -1), (0, 7), (-2, 3)], 11),
            (8, [(-128, 127), (-1, -128), (0, 1)], 7),
            (16, [(-32768, 32767), (-1, -32768), (0, 1)], 0),
        )
        for bits, expected, shift in cases:
            with self.subTest(bits=bits):
                stream = make_iqs_frame(bits, expected)
                frames = ANALYSIS.parse_iqs_stream(
                    stream,
                    expected_bits=bits,
                    expected_decimation=64,
                    expected_shift=shift,
                )
                decoded = ANALYSIS.decode_iqs_samples(
                    frames,
                    expected_bits=bits,
                    expected_decimation=64,
                    expected_shift=shift,
                )
                self.assertEqual(decoded, [complex(i, q) for i, q in expected])

    def test_raw_iqs1_parser_rejects_crc_and_sample_index_gaps(self):
        good = make_iqs_frame(4, [(1, -1)])
        corrupted = bytearray(good)
        corrupted[-1] ^= 1
        with self.assertRaisesRegex(ANALYSIS.AnalysisError, "CRC"):
            ANALYSIS.parse_iqs_stream(bytes(corrupted))
        gap = make_iqs_frame(4, [(1, -1)]) + make_iqs_frame(
            4, [(2, -2)], sequence=1, sample_index=2,
        )
        with self.assertRaisesRegex(ANALYSIS.AnalysisError, "sample-index discontinuity"):
            ANALYSIS.parse_iqs_stream(gap)

    def test_four_bit_summary_uses_four_bit_code_range_and_normalization(self):
        cycle = [complex(-8, 7), complex(7, -8), complex(0, 0), complex(-1, 1)]
        result = ANALYSIS.summarize_samples(cycle * 16, 250_000, fft_size=64, component_bits=4)
        components = result["components"]
        self.assertEqual(components["i_min_lsb"], -8)
        self.assertEqual(components["i_max_lsb"], 7)
        self.assertEqual(components["i_occupied_codes"], 4)
        self.assertEqual(components["q_occupied_codes"], 4)
        self.assertEqual(components["rail_pair_count"], 32)
        self.assertIn("relative to 7^2", result["spectrum"]["normalization"])

    def test_raw_four_bit_analysis_recovers_a_known_positive_tone(self):
        fft_size = 64
        bin_index = 7
        amplitude = 5
        pairs = [
            (round(amplitude * math.cos(2 * math.pi * bin_index * n / fft_size)),
             round(amplitude * math.sin(2 * math.pi * bin_index * n / fft_size)))
            for n in range(fft_size * 4)
        ]
        result = ANALYSIS.analyze_raw_iqs_bytes(
            make_iqs_frame(4, pairs),
            250_000,
            fft_size,
        )
        self.assertEqual(result["component_bits"], 4)
        self.assertEqual(result["complex_samples"], fft_size * 4)
        self.assertEqual(result["spectrum"]["window_count"], 7)
        self.assertAlmostEqual(
            result["spectrum"]["top_peaks"][0]["frequency_hz"],
            bin_index * 250_000 / fft_size,
            delta=1.0,
        )

    def test_raw_analysis_exports_hashed_json_markdown_and_spectrum_csv(self):
        pairs = [(i % 7 - 3, (i * 3) % 7 - 3) for i in range(64)]
        result = ANALYSIS.analyze_raw_iqs_bytes(make_iqs_frame(4, pairs), 62_500, 64)
        with tempfile.TemporaryDirectory() as directory:
            paths = ANALYSIS.write_raw_iqs_outputs(result, Path(directory))
            self.assertEqual([path.name for path in paths], [
                "raw-iqs-analysis.json", "raw-iqs-analysis.md", "spectrum.csv",
            ])
            self.assertIn(result["input_sha256"], paths[0].read_text(encoding="utf-8"))
            self.assertIn("not a calibrated sample clock", paths[1].read_text(encoding="utf-8"))
            self.assertEqual(len(paths[2].read_text(encoding="utf-8").splitlines()), 65)

    def test_reproducible_fixture_generator_round_trips_all_widths(self):
        for bits in (4, 8, 16):
            with self.subTest(bits=bits):
                stream, receipt = FIXTURE.build_iqs1_tone(
                    bits=bits,
                    sample_count=1024,
                    tone_bin=17,
                    fft_size=256,
                    input_rate_hz=16_000_000,
                    decimation=64,
                )
                self.assertEqual(receipt["iqs1_sha256"], ANALYSIS.sha256(stream))
                self.assertEqual(receipt["component_bits"], bits)
                self.assertEqual(receipt["sample_count"], 1024)
                result = ANALYSIS.analyze_raw_iqs_bytes(stream, 250_000, fft_size=256)
                self.assertEqual(result["complex_samples"], 1024)
                self.assertAlmostEqual(
                    result["spectrum"]["top_peaks"][0]["frequency_hz"],
                    receipt["tone_frequency_hz"],
                    delta=1.0,
                )

    def test_welch_finds_a_known_positive_complex_tone(self):
        fft_size = 256
        bin_index = 19
        amplitude = 80
        samples = [amplitude * complex(math.cos(2 * math.pi * bin_index * n / fft_size),
                                       math.sin(2 * math.pi * bin_index * n / fft_size))
                   for n in range(fft_size * 4)]
        result = ANALYSIS.complex_welch(samples, 125_000, fft_size)
        self.assertEqual(result["window_count"], 7)
        self.assertAlmostEqual(result["top_peaks"][0]["frequency_hz"],
                               bin_index * 125_000 / fft_size)
        self.assertAlmostEqual(result["top_peaks"][0]["power_dbfs_per_bin"],
                               20 * math.log10(amplitude / 127), places=5)

    def test_summary_reports_clipping_and_code_occupancy(self):
        cycle = [complex(-128, 127), complex(127, -128), complex(-1, 1), complex(-1, 1)]
        samples = cycle * 16
        result = ANALYSIS.summarize_samples(samples, 125_000, fft_size=64)
        components = result["components"]
        self.assertEqual(components["i_occupied_codes"], 3)
        self.assertEqual(components["q_occupied_codes"], 3)
        self.assertEqual(components["rail_pair_count"], 32)
        self.assertEqual(components["rail_pair_fraction"], 0.5)

    def test_rejects_noncontiguous_decimated_sample_indexes(self):
        def make_frame(sequence, sample_index):
            payload = bytes((0, 0))
            header = ANALYSIS.IQS_HEADER.pack(b"IQS1", sequence, sample_index, 1, 8, 0, 128, 73, 7)
            framed = header + payload
            raw = framed + struct.pack("<I", zlib.crc32(framed) & 0xFFFFFFFF)
            return ANALYSIS.ENV.IQSFrame(sequence, sample_index, 1, 8, 0, 128, 73, 7, raw)
        with self.assertRaisesRegex(ANALYSIS.AnalysisError, "discontinuity"):
            ANALYSIS.decode_iqs_samples([make_frame(0, 0), make_frame(1, 2)])

    def test_allow_loss_decodes_valid_frames_accounts_missing_pairs_and_omits_psd(self):
        stream = b"".join((
            make_iqs_frame(8, [(1, 2), (3, 4)], sequence=0, sample_index=0),
            make_iqs_frame(8, [(5, 6), (7, 8)], sequence=2, sample_index=4, flags=0x03),
        ))
        with self.assertRaisesRegex(ANALYSIS.AnalysisError, "sequence"):
            ANALYSIS.analyze_raw_iqs_bytes(stream, 250_000, fft_size=256)
        result = ANALYSIS.analyze_raw_iqs_bytes(
            stream, 250_000, fft_size=256, allow_loss=True,
        )
        self.assertIn("INCONCLUSIVE", result["disposition"])
        self.assertEqual(result["complex_samples"], 4)
        self.assertEqual(result["loss_accounting"], {
            "gap_free": False,
            "sequence_gap_events": 1,
            "missing_sequence_frames": 1,
            "sample_index_gap_events": 1,
            "known_missing_sample_pairs": 2,
            "gap_flag_frames": 1,
            "drop_flag_frames": 1,
            "received_sample_pairs": 4,
            "logical_end_sample_index_exclusive": 6,
        })
        self.assertIsNone(result["spectrum"])
        with tempfile.TemporaryDirectory() as directory:
            paths = ANALYSIS.write_raw_iqs_outputs(result, Path(directory))
            markdown = paths[1].read_text(encoding="utf-8")
            self.assertIn("known missing pairs: 1 / 2", markdown)
            self.assertIn("Spectrum\n\nNOT RUN", markdown)
            self.assertEqual(paths[2].read_text(encoding="utf-8").splitlines(), [
                "frequency_hz,power_lsb2_per_bin,power_dbfs_per_bin",
            ])

    def test_allow_loss_still_rejects_reserved_flags_and_overlapping_samples(self):
        reserved = make_iqs_frame(8, [(1, 1)], flags=0x04)
        with self.assertRaisesRegex(ANALYSIS.AnalysisError, "reserved"):
            ANALYSIS.parse_iqs_stream(reserved, allow_loss=True)
        overlap = b"".join((
            make_iqs_frame(8, [(1, 1), (2, 2)], sequence=0, sample_index=0),
            make_iqs_frame(8, [(3, 3)], sequence=1, sample_index=1),
        ))
        with self.assertRaisesRegex(ANALYSIS.AnalysisError, "overlap"):
            ANALYSIS.parse_iqs_stream(overlap, allow_loss=True)

    def test_host_protocol_overlap_requires_a_shared_clock(self):
        clock = "shared host time.perf_counter_ns within one process"
        boards = [
            {"capture_window_host": {
                "clock": clock,
                "capture_started_ack_received_monotonic_ns": 1_000_000_000,
                "rxidle_received_monotonic_ns": 5_500_000_000,
            }},
            {"capture_window_host": {
                "clock": clock,
                "capture_started_ack_received_monotonic_ns": 1_010_000_000,
                "rxidle_received_monotonic_ns": 5_510_000_000,
            }},
        ]
        self.assertEqual(ANALYSIS.host_protocol_overlap_ms(boards), 4_490.0)
        boards[1]["capture_window_host"]["clock"] = "unrelated host clock"
        with self.assertRaisesRegex(ANALYSIS.AnalysisError, "share one host monotonic clock"):
            ANALYSIS.host_protocol_overlap_ms(boards)


if __name__ == "__main__":
    unittest.main()
