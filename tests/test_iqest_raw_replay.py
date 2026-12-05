from __future__ import annotations

import hashlib
import json
import struct
import tempfile
import unittest
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.iqest_raw_replay import (
    capture_cycle_span_from_wire, replay_raw_register_frames, replay_raw_register_wire,
)
from sdr8266.iqest_register_model import model_register_words
from sdr8266.protocol import (Frame, KIND_IQ_CF32, KIND_IQ_E4_U32,
                              KIND_IQ_RAW_REGISTER_U32X3, encode_frame)
from sdr8266.rxwire import parse_rx_begin
from tools.replay_iqest_raw_register_capture import replay_capture
from tools.capture_iqest_raw_registers import run_capture

FLASH_PROVENANCE = {
    "schema": "sdr8266-iqest-rawreg-flash-v1",
    "result": "PASS",
    "board": "Board C/right Wemos D1 mini",
    "port": "COM24",
    "chip": "ESP8266EX",
    "firmware_version": "0.2.0-rawreg",
    "cpu_mhz": 160,
    "flash_bytes": 4 * 1024 * 1024,
    "image_sha256": "A" * 64,
    "readback_sha256": "A" * 64,
    "readback_result": "PASS",
    "preflight_result": "PASS",
    "preflight_radio_off": True,
}


class RawRegisterReplayTests(unittest.TestCase):
    def setUp(self) -> None:
        self.build_directory = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(self.build_directory.cleanup)
        self.build_receipt_path = Path(self.build_directory.name) / "build.json"
        self.build_receipt_path.write_text(json.dumps({
            "schema": "sdr8266-iqest-raw-register-build-v1",
            "result": "PASS", "environment": "rxrawreg160", "cpu_mhz": 160,
            "firmware_version": "0.2.0-rawreg",
            "image": {"sha256": "A" * 64, "bytes": 284288},
        }, sort_keys=True, indent=2) + "\n", encoding="utf-8")
        self.sample_count = 64
        self.decimation = 16
        self.window_k = 11
        raw_i: list[int] = []
        raw_q: list[int] = []
        raw_e4: list[int] = []
        for index in range(self.sample_count * self.decimation):
            i_signed = ((index * 7919) % 1_600_000_001) - 800_000_000
            q_signed = ((index * 104729 + 3301) % 1_400_000_003) - 700_000_001
            raw_i.append(i_signed & 0xFFFFFFFF)
            raw_q.append(q_signed & 0xFFFFFFFF)
            raw_e4.append((index * 104729 + 0x12345678) & 0xFFFFFFFF)
        self.raw_i = raw_i
        self.raw_q = raw_q
        self.raw_e4 = raw_e4
        self.modeled = model_register_words(
            raw_i, raw_q, raw_e4, self.window_k, self.decimation
        )
        raw_count = len(raw_i)
        raw_frame_count = (raw_count + 41) // 42
        self.begin_line = (
            f"RX_BEGIN_RAWREG frames={2 + raw_frame_count} sample_count=64 channel=1 "
            f"k={self.window_k} cpu_mhz=160 scale=x64 decimation=16 "
            f"raw_sample_count={raw_count} e4_count={raw_count} "
            f"e4_mean_u32={self.modeled.e4_raw_mean_u32} "
            f"e4_min_u32={self.modeled.e4_raw_min_u32} "
            f"e4_max_u32={self.modeled.e4_raw_max_u32} "
            f"e4_series_count={len(self.modeled.e4_series_u32)} e4_series_stride=4 "
            f"iq_frames=1 e4_frames=1 rawreg_count={raw_count} "
            f"rawreg_frames={raw_frame_count} rawreg_record_bytes=12 "
            f"rawreg_records_per_frame=42 rawreg_admission_heap=20000 "
            "pll_offset_units=0\r\n"
        ).encode("ascii")
        self.begin = parse_rx_begin(self.begin_line)
        self.frames = self._make_frames()

    def _write_flash_provenance(self, directory: Path,
                                firmware_version: str = "0.2.0-rawreg") -> dict[str, object]:
        receipt_path = directory / "sample.flash.json"
        receipt = {
            **FLASH_PROVENANCE,
            "image_bytes": 284288,
            "firmware_version": firmware_version,
            "build_receipt_file": self.build_receipt_path.name,
            "build_receipt_sha256": hashlib.sha256(
                self.build_receipt_path.read_bytes()).hexdigest().upper(),
        }
        receipt_bytes = (json.dumps(receipt, sort_keys=True, indent=2) + "\n").encode("utf-8")
        receipt_path.write_bytes(receipt_bytes)
        return {
            **receipt,
            "flash_receipt_file": receipt_path.name,
            "flash_receipt_sha256": hashlib.sha256(receipt_bytes).hexdigest().upper(),
            "build_receipt_path": self.build_receipt_path.relative_to(ROOT).as_posix(),
        }

    def _write_accept_capture(self, directory: Path, *, ack_ccount: int = 0xFFFFFF00,
                              host_ack_ns: int = 1_000_000) -> Path:
        self.build_receipt_path.write_text(json.dumps({
            "schema": "sdr8266-iqest-raw-register-build-v1",
            "result": "PASS", "environment": "rxrawreg160accept", "cpu_mhz": 160,
            "firmware_version": "0.2.2-rawreg",
            "image": {"sha256": "A" * 64, "bytes": 284288},
        }, sort_keys=True, indent=2) + "\n", encoding="utf-8")
        flash = self._write_flash_provenance(
            directory, firmware_version="0.2.2-rawreg"
        )
        begin_line = self._timed_begin_line(ack_ccount, 0)
        wire = (b"".join(encode_frame(frame.kind, frame.sequence,
                                      frame.device_us, frame.payload)
                          for frame in self.frames)
                + b"RX_END radio=off\r\n")
        wire_path = directory / "sample.s26wire"
        wire_path.write_bytes(wire)
        capture_path = directory / "sample.capture.json"
        write_start = 10_000_000
        accept_end = write_start + host_ack_ns
        begin_end = accept_end + 1_000_000
        capture_path.write_text(json.dumps({
            "result": "PASS",
            "acquisition_integrity": "PASS",
            "raw_register_replay": {"result": "PASS"},
            "firmware_identity_expected": {
                "version": "0.2.2-rawreg", "cpu_mhz": 160,
                "flash_bytes": 4 * 1024 * 1024, "chip": "ESP8266EX",
                "image_sha256": "A" * 64,
            },
            "firmware_readback_provenance": flash,
            "port": "COM24",
            "firmware": {},
            "raw_wire_file": wire_path.name,
            "raw_wire_sha256": hashlib.sha256(wire).hexdigest(),
            "rx_begin_line": begin_line.decode("ascii").strip(),
            "terminal_acknowledgment_received": True,
            "radio_off_before_serial_transfer": True,
            "measurements": {
                "capture_acceptance_state": "accepted",
                "rx_begin_received": True,
                "rx_accept_line": f"RX_ACCEPT_RAWREG ccount={ack_ccount}",
                "rx_accept_ccount": ack_ccount,
                "host_capture_timing": {
                    "clock_domain": "host time.perf_counter_ns; serial API and host-read observations",
                    "timestamps_are_wire_times": False,
                    "capture_request_write_api_start_perf_counter_ns": write_start,
                    "rx_accept_line_complete_perf_counter_ns": accept_end,
                    "capture_request_write_start_to_accept_line_complete_ns": host_ack_ns,
                    "acceptance_deadline_passed": host_ack_ns <= 200_000_000,
                    "rx_begin_line_complete_perf_counter_ns": begin_end,
                    "accept_line_complete_to_begin_line_complete_ns": 1_000_000,
                },
            },
        }, sort_keys=True, indent=2) + "\n", encoding="utf-8")
        return capture_path

    def test_v022_independent_replay_checks_early_ack_and_wire_ccount(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            directory = Path(temp)
            capture_path = self._write_accept_capture(directory)
            result = replay_capture(capture_path, directory / "pass.replay.json")
            self.assertEqual(result["result"], "PASS")
            self.assertEqual(result["cycle_timing"]["command_accept_cycle_counter_u32"],
                             0xFFFFFF00)
            self.assertEqual(result["acceptance_timing"]["host_write_start_to_ack_line_complete_ns"],
                             1_000_000)
            self.assertTrue(result["acceptance_timing"]["header_ccount_matches_ack"])

            capture = json.loads(capture_path.read_text(encoding="utf-8"))
            capture["measurements"]["rx_accept_line"] = "RX_ACCEPT_RAWREG ccount=4294967039"
            capture["measurements"]["rx_accept_ccount"] = 0xFFFFFF00
            capture_path.write_text(json.dumps(capture), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "does not match the saved capture header/wire"):
                replay_capture(capture_path, directory / "mismatch.replay.json")

    def test_v022_replay_rejects_late_host_ack_and_missing_ack(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            directory = Path(temp)
            capture_path = self._write_accept_capture(directory, host_ack_ns=200_000_001)
            with self.assertRaisesRegex(ValueError, "200 ms gate"):
                replay_capture(capture_path, directory / "late.replay.json")
            capture_path = self._write_accept_capture(directory, host_ack_ns=1_000_000)
            capture = json.loads(capture_path.read_text(encoding="utf-8"))
            capture["measurements"]["rx_accept_line"] = None
            capture_path.write_text(json.dumps(capture), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "lacks a complete RX_ACCEPT_RAWREG"):
                replay_capture(capture_path, directory / "missing.replay.json")

    def test_v022_replay_rejects_conflicting_ack_locations(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            directory = Path(temp)
            capture_path = self._write_accept_capture(directory)
            capture = json.loads(capture_path.read_text(encoding="utf-8"))
            capture["rx_accept_line"] = "RX_ACCEPT_RAWREG ccount=1"
            capture_path.write_text(json.dumps(capture), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "top-level and measured"):
                replay_capture(capture_path, directory / "conflict.replay.json")

    def _make_frames(self) -> list[Frame]:
        iq_payload = b"".join(
            struct.pack("<Ihh", index * 100, i_code, q_code)
            for index, (i_code, q_code) in enumerate(self.modeled.iq_i16)
        )
        e4_payload = b"".join(
            struct.pack("<I", value) for value in self.modeled.e4_series_u32
        )
        frames = [
            Frame(KIND_IQ_CF32, 0, 1234, iq_payload),
            Frame(KIND_IQ_E4_U32, 1, 1234, e4_payload),
        ]
        raw_records = b"".join(
            struct.pack("<III", i_word, q_word, e4_word)
            for i_word, q_word, e4_word in zip(self.raw_i, self.raw_q, self.raw_e4)
        )
        payload_bytes = 42 * 12
        raw_frame_count = (len(self.raw_i) + 41) // 42
        for index in range(raw_frame_count):
            payload = raw_records[index * payload_bytes:(index + 1) * payload_bytes]
            frames.append(Frame(KIND_IQ_RAW_REGISTER_U32X3, index + 2, 1234, payload))
        return frames

    def _timed_begin_line(self, accept_ccount: int, first_iq_ccount: int,
                          reported_delta: int | None = None) -> bytes:
        delta = ((first_iq_ccount - accept_ccount) & 0xFFFFFFFF
                 if reported_delta is None else reported_delta)
        legacy = b"rawreg_records_per_frame=42 rawreg_admission_heap=20000"
        timed = (
            f"rawreg_records_per_frame=42 rawreg_command_accept_ccount={accept_ccount} "
            f"rawreg_first_iq_ccount={first_iq_ccount} "
            f"rawreg_accept_to_first_iq_cycles={delta} rawreg_admission_heap=20000"
        ).encode("ascii")
        if legacy not in self.begin_line:
            raise AssertionError("legacy raw-register header fixture changed")
        return self.begin_line.replace(legacy, timed)

    def test_exact_application_transform_replays_across_raw_group_boundaries(self) -> None:
        result = replay_raw_register_frames(self.begin, self.frames)
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["raw_register_count"], 1024)
        self.assertEqual(result["iq_outputs_exact"], 64)
        self.assertEqual(result["e4_stride_outputs_exact"], 16)
        self.assertEqual(len(self.frames[2].payload) // 12, 42)
        self.assertEqual(42 % self.decimation, 10)

    def test_iq_mismatch_is_a_reproducible_scientific_fail(self) -> None:
        frames = list(self.frames)
        first = bytearray(frames[0].payload)
        cycles, i_code, q_code = struct.unpack_from("<Ihh", first, 0)
        struct.pack_into("<Ihh", first, 0, cycles, i_code ^ 1, q_code)
        frames[0] = Frame(frames[0].kind, frames[0].sequence,
                          frames[0].device_us, bytes(first))
        result = replay_raw_register_frames(self.begin, frames)
        self.assertEqual(result["result"], "FAIL")
        self.assertFalse(result["iq_transform_exact"])
        self.assertEqual(result["mismatches"][0]["gate"], "iq_application_transform")
        self.assertEqual(result["mismatches"][0]["first_index"], 0)

    def test_e4_mismatch_is_a_reproducible_scientific_fail(self) -> None:
        frames = list(self.frames)
        first = bytearray(frames[1].payload)
        value, = struct.unpack_from("<I", first, 0)
        struct.pack_into("<I", first, 0, value ^ 1)
        frames[1] = Frame(frames[1].kind, frames[1].sequence,
                          frames[1].device_us, bytes(first))
        result = replay_raw_register_frames(self.begin, frames)
        self.assertEqual(result["result"], "FAIL")
        self.assertFalse(result["e4_stride_transform_exact"])
        self.assertEqual(result["mismatches"][0]["gate"],
                         "e4_stride_four_application_transform")

    def test_e4_summary_mismatch_is_a_reproducible_scientific_fail(self) -> None:
        begin = dict(self.begin)
        begin["e4_metrics"] = dict(self.begin["e4_metrics"])
        begin["e4_metrics"]["e4_mean_raw_u32"] += 1
        result = replay_raw_register_frames(begin, self.frames)
        self.assertEqual(result["result"], "FAIL")
        self.assertFalse(result["e4_summary_exact"])
        self.assertEqual(result["mismatches"][0]["gate"],
                         "e4_summary_application_transform")

    def test_frame_gap_and_short_interior_raw_frame_are_rejected(self) -> None:
        frames = list(self.frames)
        frames[3] = Frame(frames[3].kind, frames[3].sequence + 1,
                          frames[3].device_us, frames[3].payload)
        with self.assertRaisesRegex(ValueError, "sequence"):
            replay_raw_register_frames(self.begin, frames)

        frames = list(self.frames)
        frames[2] = Frame(frames[2].kind, frames[2].sequence,
                          frames[2].device_us, frames[2].payload[:-12])
        with self.assertRaisesRegex(ValueError, "nonfinal"):
            replay_raw_register_frames(self.begin, frames)

    def test_header_rejects_wrong_raw_frame_count_or_heap_admission(self) -> None:
        bad_frames = self.begin_line.replace(b"rawreg_frames=25", b"rawreg_frames=24")
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            parse_rx_begin(bad_frames)
        bad_heap = self.begin_line.replace(b"rawreg_admission_heap=20000",
                                           b"rawreg_admission_heap=11999")
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            parse_rx_begin(bad_heap)
        bad_one_output = self.begin_line.replace(b"sample_count=64", b"sample_count=1")
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            parse_rx_begin(bad_one_output)

    def test_persisted_wire_cli_replays_independently_and_binds_hashes(self) -> None:
        wire = (b"".join(encode_frame(frame.kind, frame.sequence,
                                       frame.device_us, frame.payload)
                          for frame in self.frames)
                + b"RX_END radio=off\r\n")
        replay_raw_register_wire(wire, self.begin_line, hashlib.sha256(wire).hexdigest())
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            capture_path = directory / "sample.capture.json"
            wire_path = directory / "sample.s26wire"
            output_path = directory / "sample.rawreg-replay.json"
            wire_path.write_bytes(wire)
            provenance = self._write_flash_provenance(directory)
            capture_path.write_text(json.dumps({
                "result": "PASS",
                "acquisition_integrity": "PASS",
                "raw_register_replay": {"result": "PASS"},
                "firmware_identity_expected": {
                    "version": "0.2.0-rawreg", "cpu_mhz": 160,
                    "flash_bytes": 4 * 1024 * 1024, "chip": "ESP8266EX",
                    "image_sha256": "A" * 64,
                },
                "firmware_readback_provenance": provenance,
                "port": "COM24",
                "firmware": {},
                "raw_wire_file": wire_path.name,
                "raw_wire_sha256": hashlib.sha256(wire).hexdigest(),
                "rx_begin_line": self.begin_line.decode("ascii").strip(),
                "terminal_acknowledgment_received": True,
                "radio_off_before_serial_transfer": True,
            }), encoding="utf-8")
            result = replay_capture(capture_path, output_path)
            self.assertEqual(result["result"], "PASS")
            self.assertEqual(json.loads(output_path.read_text(encoding="utf-8"))["frames_valid"],
                             len(self.frames))

            capture = json.loads(capture_path.read_text(encoding="utf-8"))
            capture["terminal_acknowledgment_received"] = False
            capture_path.write_text(json.dumps(capture), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "radio-off acknowledgment"):
                replay_capture(capture_path, output_path)

            capture["terminal_acknowledgment_received"] = True
            capture["radio_off_before_serial_transfer"] = False
            capture_path.write_text(json.dumps(capture), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "radio-off before serial transfer"):
                replay_capture(capture_path, output_path)

    def test_cycle_span_is_recomputed_from_raw_wire_and_accepts_u32_wrap(self) -> None:
        def wire_for_cycles(cycles: list[int]) -> bytes:
            frames = list(self.frames)
            iq = bytearray(frames[0].payload)
            for index, cycle in enumerate(cycles):
                _old_cycle, i_code, q_code = struct.unpack_from("<Ihh", iq, index * 8)
                struct.pack_into("<Ihh", iq, index * 8, cycle, i_code, q_code)
            frames[0] = Frame(frames[0].kind, frames[0].sequence,
                              frames[0].device_us, bytes(iq))
            return (b"".join(encode_frame(frame.kind, frame.sequence,
                                           frame.device_us, frame.payload)
                              for frame in frames)
                    + b"RX_END radio=off\r\n")

        cycles = [(0xFFFFFF00 + 100 * index) & 0xFFFFFFFF for index in range(64)]
        wire = wire_for_cycles(cycles)
        result = capture_cycle_span_from_wire(
            wire, self.begin_line, hashlib.sha256(wire).hexdigest(),
        )
        self.assertEqual(result["cycle_counter_u32"], [cycles[0], cycles[-1]])
        self.assertEqual(result["cycle_interval_count"], 63)
        self.assertEqual(result["cycle_intervals_invalid"], 0)
        self.assertAlmostEqual(result["capture_duration_s_from_cycles"], 6300 / 160_000_000)

        duplicate = list(cycles)
        duplicate[1] = duplicate[0]
        bad_wire = wire_for_cycles(duplicate)
        with self.assertRaisesRegex(ValueError, "zero or ambiguous"):
            capture_cycle_span_from_wire(
                bad_wire, self.begin_line, hashlib.sha256(bad_wire).hexdigest(),
            )

        backward = list(cycles)
        backward[1] = (backward[0] - 1) & 0xFFFFFFFF
        bad_wire = wire_for_cycles(backward)
        with self.assertRaisesRegex(ValueError, "zero or ambiguous"):
            capture_cycle_span_from_wire(
                bad_wire, self.begin_line, hashlib.sha256(bad_wire).hexdigest(),
            )

    def test_cycle_span_binds_cpu_count_and_wire_hash(self) -> None:
        wire = (b"".join(encode_frame(frame.kind, frame.sequence,
                                      frame.device_us, frame.payload)
                         for frame in self.frames)
                + b"RX_END radio=off\r\n")
        digest = hashlib.sha256(wire).hexdigest()
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            capture_cycle_span_from_wire(wire, self.begin_line, "0" * 64)
        with self.assertRaisesRegex(ValueError, "CPU setting"):
            capture_cycle_span_from_wire(
                wire, self.begin_line, digest, expected_cpu_mhz=80,
            )
        with self.assertRaisesRegex(ValueError, "output count"):
            capture_cycle_span_from_wire(
                wire, self.begin_line, digest, expected_samples=32,
            )

    def test_timed_header_and_saved_wire_verify_wrapped_acceptance_ccount(self) -> None:
        frames = list(self.frames)
        cycles = [(0x100 + 100 * index) & 0xFFFFFFFF for index in range(64)]
        iq = bytearray(frames[0].payload)
        for index, cycle in enumerate(cycles):
            _old_cycle, i_code, q_code = struct.unpack_from("<Ihh", iq, index * 8)
            struct.pack_into("<Ihh", iq, index * 8, cycle, i_code, q_code)
        frames[0] = Frame(frames[0].kind, frames[0].sequence,
                          frames[0].device_us, bytes(iq))
        wire = (b"".join(encode_frame(frame.kind, frame.sequence,
                                      frame.device_us, frame.payload)
                         for frame in frames)
                + b"RX_END radio=off\r\n")
        begin_line = self._timed_begin_line(0xFFFFFFF0, cycles[0])
        parsed = parse_rx_begin(begin_line)
        self.assertEqual(parsed["rawreg_command_accept_ccount"], 0xFFFFFFF0)
        self.assertEqual(parsed["rawreg_first_iq_ccount"], cycles[0])
        self.assertEqual(parsed["rawreg_accept_to_first_iq_cycles"], 272)
        result = capture_cycle_span_from_wire(
            wire, begin_line, hashlib.sha256(wire).hexdigest(),
            require_accept_timing=True,
        )
        self.assertEqual(result["command_accept_to_first_iq_cycles"], 272)
        self.assertAlmostEqual(result["command_accept_to_first_iq_s_from_cycles"],
                               272 / 160_000_000)

    def test_timed_header_rejects_zero_half_wrap_and_inconsistent_acceptance_fields(self) -> None:
        invalid = (
            (0, 0, 0),
            (0x80000000, 0, 0x80000000),
            (0xFFFFFF00, 0, 257),
        )
        for accept, first, delta in invalid:
            with self.subTest(accept=accept, first=first, delta=delta):
                with self.assertRaisesRegex(ValueError, "command-accept CCOUNT"):
                    parse_rx_begin(self._timed_begin_line(accept, first, delta))

        wire = (b"".join(encode_frame(frame.kind, frame.sequence,
                                      frame.device_us, frame.payload)
                         for frame in self.frames)
                + b"RX_END radio=off\r\n")
        digest = hashlib.sha256(wire).hexdigest()
        with self.assertRaisesRegex(ValueError, "lacks command-accept"):
            capture_cycle_span_from_wire(
                wire, self.begin_line, digest, require_accept_timing=True,
            )
        forged_first = self._timed_begin_line(0xFFFFFF00, 1)
        with self.assertRaisesRegex(ValueError, "do not match the saved IQ wire"):
            capture_cycle_span_from_wire(
                wire, forged_first, digest, require_accept_timing=True,
            )

    def test_complete_mismatching_wire_writes_an_independent_fail_receipt(self) -> None:
        frames = list(self.frames)
        payload = bytearray(frames[0].payload)
        cycles, i_code, q_code = struct.unpack_from("<Ihh", payload, 0)
        struct.pack_into("<Ihh", payload, 0, cycles, i_code ^ 1, q_code)
        frames[0] = Frame(frames[0].kind, frames[0].sequence,
                          frames[0].device_us, bytes(payload))
        wire = (b"".join(encode_frame(frame.kind, frame.sequence,
                                      frame.device_us, frame.payload)
                         for frame in frames)
                + b"RX_END radio=off\r\n")
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            capture_path = directory / "mismatch.capture.json"
            wire_path = directory / "mismatch.s26wire"
            output_path = directory / "mismatch.rawreg-replay.json"
            wire_path.write_bytes(wire)
            provenance = self._write_flash_provenance(directory)
            capture_path.write_text(json.dumps({
                "result": "FAIL",
                "acquisition_integrity": "PASS",
                "raw_register_replay": {"result": "FAIL"},
                "firmware_identity_expected": {
                    "version": "0.2.0-rawreg", "cpu_mhz": 160,
                    "flash_bytes": 4 * 1024 * 1024, "chip": "ESP8266EX",
                    "image_sha256": "A" * 64,
                },
                "firmware_readback_provenance": provenance,
                "port": "COM24",
                "firmware": {},
                "raw_wire_file": wire_path.name,
                "raw_wire_sha256": hashlib.sha256(wire).hexdigest(),
                "rx_begin_line": self.begin_line.decode("ascii").strip(),
                "terminal_acknowledgment_received": True,
                "radio_off_before_serial_transfer": True,
            }), encoding="utf-8")
            result = replay_capture(capture_path, output_path)
            self.assertEqual(result["result"], "FAIL")
            self.assertTrue(result["capture_time_offline_agreement"])
            self.assertEqual(result["mismatches"][0]["gate"],
                             "iq_application_transform")
            saved = json.loads(output_path.read_text(encoding="utf-8"))
            self.assertEqual(saved["result"], "FAIL")

    def test_capture_cli_uses_the_frozen_profile_and_explicit_preparation(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            root = Path(temp)
            flash_path = root / "flash.json"
            provenance = self._write_flash_provenance(root)
            flash_path.write_text(json.dumps({key: value for key, value in provenance.items()
                                              if key not in {"flash_receipt_file",
                                                             "flash_receipt_sha256",
                                                             "build_receipt_path"}},
                                             sort_keys=True, indent=2) + "\n",
                                   encoding="utf-8")
            with patch("tools.capture_iqest_raw_registers.capture_rx",
                       return_value={"result": "PASS"}) as capture:
                result = run_capture("COM24", root / "bounded-test-prefix",
                                     self.build_receipt_path, flash_path, timeout_s=5.0)
            self.assertEqual(result["result"], "PASS")
            options = capture.call_args.kwargs
            self.assertEqual(options["channel"], 1)
            self.assertEqual(options["sample_count"], 64)
            self.assertEqual(options["window_k"], 11)
            self.assertEqual(options["decimation"], 16)
            self.assertEqual(options["pll_offset_units"], 0)
            self.assertIs(options["prepare_receiver"], True)
            self.assertIs(options["capture_raw_registers"], True)
            self.assertEqual(options["expected_cpu_mhz"], 160)
            self.assertEqual(options["expected_flash_bytes"], 4 * 1024 * 1024)
            self.assertEqual(options["expected_firmware_sha256"], "A" * 64)
            self.assertEqual(options["port"], "COM24")
            self.assertEqual(options["timeout_s"], 5.0)

    def test_capture_timeout_is_finite_and_bounded(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            root = Path(temp)
            _provenance = self._write_flash_provenance(root)
            flash_path = root / "sample.flash.json"
            flash_data = json.loads(flash_path.read_text(encoding="utf-8"))
            flash_data.pop("flash_receipt_file", None)
            flash_data.pop("flash_receipt_sha256", None)
            flash_data.pop("build_receipt_path", None)
            flash_path.write_text(json.dumps(flash_data), encoding="utf-8")
            for value in (0.0, float("nan"), float("inf"), 60.1, True):
                with self.subTest(timeout_s=value), self.assertRaisesRegex(ValueError, "timeout"):
                    run_capture("COM24", root / f"prefix-{str(value)}",
                                self.build_receipt_path, flash_path, timeout_s=value)


if __name__ == "__main__":
    unittest.main()
