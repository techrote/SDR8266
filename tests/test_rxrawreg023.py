from __future__ import annotations

import contextlib
import base64
import hashlib
import json
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT))

from sdr8266.protocol import (KIND_IQ_CF32, KIND_IQ_E4_U32,
                              KIND_IQ_RAW_REGISTER_U32X3, encode_frame)
from sdr8266.rxrawreg023 import (
    CPU_MHZ,
    FIRMWARE_VERSION,
    HOST_GATE_NS,
    POST_TERMINAL_QUIET_WINDOW_S,
    SERIAL_BAUD,
    RxRawreg023Error,
    _TimedSerialReader,
    _terminal_line_from_stream,
    capture_rawreg_023,
    extract_rx_end_line,
    parse_rx_end_023,
    replay_capture_023,
    _require_live_ci_matches_execution,
    validate_device_info_023,
    validate_host_timing,
)
from sdr8266.rxrawreg023_freeze import (
    BRANCH as RXRAWREG023_BRANCH,
    CI_SCHEMA as RXRAWREG023_CI_SCHEMA,
    REQUIRED_RUNS as RXRAWREG023_REQUIRED_RUNS,
    validate_ci_qualification,
)
from sdr8266 import rxrawreg023 as rxrawreg_module
from tools import capture_iqest_raw_registers_023 as capture_tool
from tools import flash_iqest_raw_candidate as flash_tool
from tools import qualify_iqest_raw_register_023_build as build_023

_TEST_HOST_EXECUTION_PROVENANCE = {
    "verification_result": "PASS",
    "experiment_id": "RXRAWREG-023-RADIOOFF-LOCAL-001",
    "git_head": "a" * 40,
    "source_freeze_sha256": "b" * 64,
    "plan_sha256": "c" * 64,
    "hosted_ci_head_sha": "a" * 40,
    "hosted_ci_run_ids": {
        "qualification:push": 101,
        "qualification:pull_request": 102,
        "receiver-inference:pull_request": 103,
    },
    "hosted_ci_completed_at_utc_by_run": {
        "101": "2026-12-05T08:00:30Z",
        "102": "2026-12-05T08:01:30Z",
        "103": "2026-12-05T08:02:30Z",
    },
}
_TEST_FLASH_PROVENANCE = {
    "image_sha256": "A" * 64,
    "image_bytes": 300_000,
    "readback_result": "PASS",
    "build_receipt_sha256": "D" * 64,
    "flash_receipt_sha256": "E" * 64,
    "identity_preflight_sha256": "F" * 64,
    "rom_identity_receipt_sha256": "1" * 64,
}


def _capture_with_test_authority(port: str, alias: str, prefix: Path,
                                image_sha256: str, firmware_provenance: dict,
                                host_provenance: dict, source_label: str) -> dict:
    """Exercise capture I/O with the repository-bound authority verifier stubbed."""
    alias = "Board C/right Wemos D1 mini" if alias == "Board C/right" else alias
    with patch("sdr8266.rxrawreg023.FIXED_CAPTURE_PREFIX", prefix.resolve()), patch(
        "sdr8266.rxrawreg023._verify_capture_provenance",
        return_value=(image_sha256, dict(firmware_provenance), dict(host_provenance)),
    ):
        return capture_rawreg_023(
            port, alias, prefix, source_label,
            build_receipt_path=ROOT / "fixture-build.json",
            flash_receipt_path=ROOT / "fixture-flash.json",
            one_shot_freeze_path=ROOT / "fixture-freeze.json",
            ci_qualification_path=ROOT / "fixture-ci.json",
        )


def _timed_end_line(last_iq: int, off_entry: int, off_return: int,
                    pre_header: int, cpu_mhz: int = CPU_MHZ) -> bytes:
    return (
        f"RX_END radio=off timing=ccount-v1 cpu_mhz={cpu_mhz} "
        f"last_iq_ccount={last_iq} off_entry_ccount={off_entry} "
        f"off_return_ccount={off_return} pre_header_ccount={pre_header}\r\n"
    ).encode("ascii")


def _capture_fixture() -> tuple[dict[str, object], bytes, bytes, bytes]:
    sample_count = 64
    decimation = 16
    first_iq = 0xFFFFFF00
    accept_ccount = (first_iq - 500_000) & 0xFFFFFFFF
    step = 140_000
    cycles = [(first_iq + offset * step) & 0xFFFFFFFF
              for offset in range(sample_count)]
    iq_payload = b"".join(struct.pack("<Ihh", cycle, 0, 0) for cycle in cycles)
    e4_payload = struct.pack("<16I", *([100] * 16))
    raw_payload = struct.pack("<III", 0, 0, 100) * (sample_count * decimation)
    begin_line = (
        "RX_BEGIN_RAWREG frames=27 sample_count=64 channel=1 k=11 cpu_mhz=160 scale=x64 "
        "decimation=16 raw_sample_count=1024 e4_count=1024 e4_mean_u32=100 "
        "e4_min_u32=100 e4_max_u32=100 e4_series_count=16 e4_series_stride=4 "
        "iq_frames=1 e4_frames=1 rawreg_count=1024 rawreg_frames=25 "
        "rawreg_record_bytes=12 rawreg_records_per_frame=42 "
        f"rawreg_command_accept_ccount={accept_ccount} "
        f"rawreg_first_iq_ccount={first_iq} rawreg_accept_to_first_iq_cycles=500000 "
        "rawreg_admission_heap=50000 pll_offset_units=0\n"
    ).encode("ascii")
    frames = [
        encode_frame(KIND_IQ_CF32, 0, 100, iq_payload),
        encode_frame(KIND_IQ_E4_U32, 1, 100, e4_payload),
    ]
    raw_count = sample_count * decimation
    for frame_index in range((raw_count + 41) // 42):
        start = frame_index * 42 * 12
        end = min(raw_count, (frame_index + 1) * 42) * 12
        frames.append(encode_frame(
            KIND_IQ_RAW_REGISTER_U32X3, 2 + frame_index, 100,
            raw_payload[start:end],
        ))
    last_iq = cycles[-1]
    off_entry = (last_iq + 120_000) & 0xFFFFFFFF
    off_return = (off_entry + 16_100_000) & 0xFFFFFFFF
    pre_header = (off_return + 200_000) & 0xFFFFFFFF
    end_line = _timed_end_line(last_iq, off_entry, off_return, pre_header)
    return ({"ccount": accept_ccount}, begin_line, b"".join(frames), end_line)


def _info() -> dict[str, object]:
    return {
        "type": "info",
        "firmware": "sdr8266-rx-iqest",
        "version": FIRMWARE_VERSION,
        "chip": "ESP8266EX",
        "cpu_mhz": CPU_MHZ,
        "flash_bytes": 4 * 1024 * 1024,
        "serial_baud": SERIAL_BAUD,
        "radio": "off",
        "sdk_mode_off_readback": True,
        "raw_register_capture_supported": True,
        "rawreg_accept_ccount_supported": True,
        "rawreg_accept_ack_supported": True,
        "rawreg_latency_diagnostics_supported": True,
        "raw_register_output_limit": 64,
        "raw_register_record_bytes": 12,
        "raw_register_min_free_heap": 12 * 1024,
        "heap_free": 48 * 1024,
        "rx_gain_capture_profile": "sp8esa-rf0-vga0",
        "rx_gain_supported_profiles": ["sp8esa-rf0-vga0", "agc"],
        "rx_gain_capture_rf": 0,
        "rx_gain_capture_vga": 0,
        "rx_gain_state": "agc",
        "rx_gain_restore_ok": True,
        "rx_pll_offset_supported": True,
        "rx_pll_offset_max_units": 12,
        "chip_id": "private-id-must-not-be-retained",
        "flash_chip_id": "private-flash-id-must-not-be-retained",
    }


class _FakeSerial:
    def __init__(self, capture_behavior: str = "normal", *,
                 prepare_behavior: str = "normal",
                 cleanup_behavior: str = "normal") -> None:
        self._stream = bytearray()
        self.commands: list[bytes] = []
        self.timeout = 0.005
        self.capture_behavior = capture_behavior
        self.prepare_behavior = prepare_behavior
        self.cleanup_behavior = cleanup_behavior
        self.capture_write_ns: int | None = None
        self._tail_release_time: float | None = None

    @property
    def in_waiting(self) -> int:
        if (self._tail_release_time is not None
                and time.monotonic() >= self._tail_release_time):
            self._stream.extend(b"DELAYED-TRAILER")
            self._tail_release_time = None
        return len(self._stream)

    def reset_input_buffer(self) -> None:
        self._stream.clear()

    def write(self, data: bytes) -> int:
        self.commands.append(data)
        command = data.strip()
        if command == b"INFO":
            self._stream.extend(json.dumps(_info()).encode("utf-8") + b"\r\n")
        elif command == b"RX PREPARE 1":
            if self.prepare_behavior == "write-error":
                raise OSError("fixture prepare write failure")
            self._stream.extend(
                b"RX_PREPARED channel=1 window_ms=15000 radio=rx-idle "
                b"gain_profile=sp8esa-rf0-vga0 rf=0 vga=0 readback=1 pll_offset_units=0\r\n"
            )
        elif command == b"RX DISARM":
            if self.cleanup_behavior == "write-error":
                raise OSError("fixture cleanup write failure")
            response = (b"RX_DISARMED radio=unknown\r\n"
                        if self.cleanup_behavior == "bad-ack"
                        else b"RX_DISARMED radio=off\r\n")
            self._stream.extend(response)
        elif command == b"RX CAPTURE_RAWREG 1 64 11 16":
            self.capture_write_ns = time.perf_counter_ns()
            accept, begin, frames, end = _capture_fixture()
            accept_line = f"RX_ACCEPT_RAWREG ccount={accept['ccount']}\r\n".encode("ascii")
            if self.capture_behavior == "partial-header":
                self._stream.extend(accept_line + b"RX_BEGIN_RAWREG frames=27 sample_count=64")
            elif self.capture_behavior == "partial-frames":
                self._stream.extend(accept_line + begin + frames[:20])
            else:
                frame_wire = bytes([0]) + frames if self.capture_behavior == "resync" else frames
                trailer = b"TRAILING" if self.capture_behavior == "trailing" else b""
                self._stream.extend(accept_line + begin + frame_wire + end + trailer)
        return len(data)

    def read(self, size: int = 1) -> bytes:
        take = min(size, len(self._stream))
        chunk = bytes(self._stream[:take])
        del self._stream[:take]
        if (self.capture_behavior == "delayed-trailing"
                and b"RX_END radio=off" in chunk):
            self._tail_release_time = time.monotonic() + 0.010
        return chunk

    def readline(self) -> bytes:
        newline = self._stream.find(b"\n")
        if newline < 0:
            return self.read(len(self._stream))
        return self.read(newline + 1)


class RxRawreg023Tests(unittest.TestCase):
    def setUp(self) -> None:
        self._attempt_lock_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._attempt_lock_dir.cleanup)
        lock_path = Path(self._attempt_lock_dir.name) / "attempt-lock.json"
        lock_patch = patch("sdr8266.rxrawreg023.ATTEMPT_LOCK_PATH", lock_path)
        lock_patch.start()
        self.addCleanup(lock_patch.stop)

    def test_rx_end_parser_accepts_wrap_and_keeps_raw_counts_and_nominal_cpu(self) -> None:
        line = _timed_end_line(0xFFFFFF00, 0x00000100, 0x00F42500, 0x00F73240)
        parsed = parse_rx_end_023(line, require_timing=True)
        self.assertEqual(parsed["reported_cpu_mhz"], 160)
        self.assertEqual(parsed["ccount_u32"]["last_iq"], 0xFFFFFF00)
        self.assertEqual(parsed["interval_cycles"]["last_iq_to_radio_off_entry"], 512)
        self.assertEqual(parsed["interval_cycles"]["radio_off_call"], 16_000_000)
        self.assertIn("nominal configured setting", parsed["cpu_clock_caveat"])

    def test_rx_end_legacy_is_optional_but_not_accepted_for_v023(self) -> None:
        parsed = parse_rx_end_023(b"RX_END radio=off\r\n")
        self.assertIsNone(parsed["timing_schema"])
        with self.assertRaisesRegex(ValueError, "missing ccount-v1"):
            parse_rx_end_023(b"RX_END radio=off\r\n", require_timing=True)

    def test_rx_end_parser_rejects_overflow_zero_and_ambiguous_intervals(self) -> None:
        invalid = (
            _timed_end_line(0, 0, 10, 20),
            _timed_end_line(0, 1, 1, 2),
            _timed_end_line(0, 0x80000000, 0x80000001, 0x80000002),
            b"RX_END radio=off timing=ccount-v1 cpu_mhz=160 last_iq_ccount=4294967296 "
            b"off_entry_ccount=1 off_return_ccount=2 pre_header_ccount=3\n",
            _timed_end_line(1, 2, 3, 4, cpu_mhz=0),
        )
        for line in invalid:
            with self.subTest(line=line):
                with self.assertRaises(ValueError):
                    parse_rx_end_023(line, require_timing=True)

    def test_terminal_extractor_keeps_coalesced_diagnostic_line(self) -> None:
        terminal = _timed_end_line(0xFFFFFF00, 0x00000100, 0x00F40100, 0x00F70D40)
        self.assertEqual(extract_rx_end_line(b"binary-frame-tail" + terminal), terminal)
        with self.assertRaisesRegex(ValueError, "terminus"):
            extract_rx_end_line(b"binary" + terminal + b"extra")

    def test_fixed_host_gates_are_exactly_200_ms_and_wrap_independent(self) -> None:
        self.assertEqual(HOST_GATE_NS, 200_000_000)
        timing = validate_host_timing(
            write_start_ns=1_000,
            write_complete_ns=2_000,
            accept_first_byte_ns=3_000,
            accept_complete_ns=200_001_000,
            begin_first_byte_ns=3_000,
            begin_complete_ns=200_002_000,
        )
        self.assertEqual(timing["capture_write_start_to_accept_line_complete_ns"], 200_000_000)
        self.assertEqual(timing["capture_write_complete_to_begin_line_complete_ns"], 200_000_000)
        self.assertEqual(timing["max_gate_ns"], 200_000_000)
        with self.assertRaisesRegex(ValueError, "RX_BEGIN line exceeded"):
            validate_host_timing(
                write_start_ns=1_000,
                write_complete_ns=2_000,
                accept_first_byte_ns=3_000,
                accept_complete_ns=4_000,
                begin_first_byte_ns=3_000,
                begin_complete_ns=200_002_001,
            )
        with self.assertRaises(TypeError):
            validate_host_timing(
                write_start_ns=1, write_complete_ns=2, accept_first_byte_ns=3,
                accept_complete_ns=4, begin_first_byte_ns=5,
                begin_complete_ns=6, max_gate_ns=1,
            )

    def test_control_line_timestamps_do_not_inherit_coalesced_chunk_time(self) -> None:
        serial = _FakeSerial()
        serial._stream.extend(
            b"RX_ACCEPT_RAWREG ccount=1\r\nRX_BEGIN_RAWREG frames=27\r\n"
        )
        reader = _TimedSerialReader(serial)
        deadline = time.monotonic() + 1.0
        accept, _accept_first, accept_complete, accept_done, _accept_truncated = (
            reader.readline_observation(deadline)
        )
        begin, begin_first, _begin_complete, begin_done, _begin_truncated = (
            reader.readline_observation(deadline)
        )
        self.assertTrue(accept_done)
        self.assertTrue(begin_done)
        self.assertTrue(accept.startswith(b"RX_ACCEPT_RAWREG"))
        self.assertTrue(begin.startswith(b"RX_BEGIN_RAWREG"))
        self.assertIsNotNone(accept_complete)
        self.assertIsNotNone(begin_first)
        self.assertGreater(begin_first, accept_complete)

    def test_device_info_requires_023_profile_and_strips_unique_chip_ids(self) -> None:
        safe = validate_device_info_023(_info())
        self.assertEqual(safe["serial_baud"], 460800)
        self.assertNotIn("chip_id", safe)
        self.assertNotIn("flash_chip_id", safe)
        bad = dict(_info(), serial_baud=115200)
        with self.assertRaisesRegex(ValueError, "serial_baud"):
            validate_device_info_023(bad)

    def test_capture_and_offline_replay_retain_terminal_telemetry(self) -> None:
        fake = _FakeSerial()
        open_count = 0

        @contextlib.contextmanager
        def fake_connect(_port: str, baud: int, **_kwargs):
            nonlocal open_count
            open_count += 1
            self.assertEqual(baud, SERIAL_BAUD)
            yield fake

        provenance = dict(_TEST_FLASH_PROVENANCE)
        with tempfile.TemporaryDirectory() as temp:
            prefix = Path(temp) / "rawreg023"
            with patch("sdr8266.rxrawreg023.validate_candidate"), patch(
                "sdr8266.rxrawreg023._connect", side_effect=fake_connect
            ):
                receipt = _capture_with_test_authority(
                    "COM24", "Board C/right", prefix, "A" * 64, provenance,
                    _TEST_HOST_EXECUTION_PROVENANCE,
                    "Board B source-off; no controlled TX",
                )
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(open_count, 1)
            self.assertEqual(receipt["receiver_cleanup"]["result"], "NOT-REQUIRED")
            self.assertNotIn(b"RX DISARM\n", fake.commands)
            self.assertEqual(receipt["post_terminal_quiet_check"]["result"], "PASS")
            self.assertEqual(receipt["host_execution_provenance"]["execution_counts"], {
                "capture_attempts": 1, "retries": 0, "tx_commands": 0,
            })
            self.assertEqual(
                receipt["post_terminal_quiet_check"]["window_ns"],
                int(POST_TERMINAL_QUIET_WINDOW_S * 1_000_000_000),
            )
            self.assertEqual(receipt["firmware_identity_expected"]["serial_baud"], 460800)
            self.assertEqual(receipt["raw_register_timing_diagnostic"]["timing_schema"],
                             "ccount-v1")
            self.assertEqual(receipt["raw_register_timing_diagnostic"]["reported_cpu_mhz"], 160)
            self.assertEqual(receipt["rx_end_line"], extract_rx_end_line(
                Path(str(prefix) + ".s26wire").read_bytes()
            ).decode("ascii").strip())
            self.assertNotIn("chip_id", receipt["firmware"])
            self.assertNotIn("flash_chip_id", receipt["firmware"])
            replay = replay_capture_023(Path(str(prefix) + ".capture.json"))
            self.assertEqual(replay["result"], "PASS")
            self.assertEqual(replay["raw_register_timing_diagnostic"],
                             receipt["raw_register_timing_diagnostic"])
            receipt_path = Path(str(prefix) + ".capture.json")
            parsed_receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            self.assertEqual(parsed_receipt["raw_register_timing_diagnostic"],
                             receipt["raw_register_timing_diagnostic"])

    def test_prepare_failure_disarms_once_and_records_fresh_off_info(self) -> None:
        fake = _FakeSerial(prepare_behavior="write-error")
        open_bauds: list[int] = []

        @contextlib.contextmanager
        def fake_connect(_port: str, baud: int, **_kwargs):
            open_bauds.append(baud)
            yield fake

        with tempfile.TemporaryDirectory() as temp:
            prefix = Path(temp) / "prepare-failure"
            with patch("sdr8266.rxrawreg023.validate_candidate"), patch(
                "sdr8266.rxrawreg023._connect", side_effect=fake_connect
            ):
                receipt = _capture_with_test_authority(
                    "COM24", "Board C/right", prefix, "A" * 64,
                    _TEST_FLASH_PROVENANCE, _TEST_HOST_EXECUTION_PROVENANCE,
                    "Board B source-off",
                )

            cleanup = receipt["receiver_cleanup"]
            self.assertEqual(receipt["result"], "FAIL")
            self.assertEqual(receipt["failure"]["stage"], "RX_PREPARE")
            self.assertFalse(receipt["capture_command_attempted"])
            self.assertEqual(receipt["host_execution_provenance"]["execution_counts"], {
                "capture_attempts": 0, "retries": 0, "tx_commands": 0,
            })
            self.assertEqual(cleanup["result"], "PASS")
            self.assertTrue(cleanup["disarm_command_attempted"])
            self.assertEqual(cleanup["disarm_response"], "RX_DISARMED radio=off")
            self.assertEqual(cleanup["info_readback_result"], "PASS")
            self.assertEqual(cleanup["info_status"]["radio"], "off")
            self.assertEqual(open_bauds, [SERIAL_BAUD, SERIAL_BAUD])
            self.assertEqual(fake.commands.count(b"RX DISARM\n"), 1)
            self.assertNotIn(b"RX CAPTURE_RAWREG 1 64 11 16\n", fake.commands)
            self.assertEqual(Path(str(prefix) + ".s26wire").read_bytes(), b"")
            saved = json.loads(Path(str(prefix) + ".capture.json").read_text())
            self.assertEqual(saved["receiver_cleanup"], cleanup)

    def test_cleanup_failure_is_sanitized_and_does_not_retry_capture(self) -> None:
        fake = _FakeSerial(prepare_behavior="write-error", cleanup_behavior="bad-ack")

        @contextlib.contextmanager
        def fake_connect(_port: str, baud: int, **_kwargs):
            self.assertEqual(baud, SERIAL_BAUD)
            yield fake

        with tempfile.TemporaryDirectory() as temp:
            prefix = Path(temp) / "cleanup-failure"
            with patch("sdr8266.rxrawreg023.validate_candidate"), patch(
                "sdr8266.rxrawreg023._connect", side_effect=fake_connect
            ):
                receipt = _capture_with_test_authority(
                    "COM24", "Board C/right", prefix, "A" * 64,
                    _TEST_FLASH_PROVENANCE, _TEST_HOST_EXECUTION_PROVENANCE,
                    "Board B source-off",
                )

            cleanup = receipt["receiver_cleanup"]
            self.assertEqual(cleanup["result"], "FAIL")
            self.assertEqual(cleanup["disarm_response_result"], "FAIL")
            self.assertIsNone(cleanup["disarm_response"])
            self.assertEqual(cleanup["info_readback_result"], "PASS")
            self.assertEqual(cleanup["failure"]["stage"], "RX DISARM response")
            self.assertEqual(fake.commands.count(b"RX DISARM\n"), 1)
            self.assertEqual(
                fake.commands.count(b"RX CAPTURE_RAWREG 1 64 11 16\n"), 0
            )
            self.assertNotIn("private-id-must-not-be-retained", json.dumps(cleanup))
            self.assertNotIn("private-flash-id-must-not-be-retained", json.dumps(cleanup))

    def test_late_rx_begin_fails_gate_but_drains_frames_and_terminal_diagnostic(self) -> None:
        fake = _FakeSerial()

        @contextlib.contextmanager
        def fake_connect(_port: str, baud: int, **_kwargs):
            self.assertEqual(baud, SERIAL_BAUD)
            yield fake

        def late_line(reader: _TimedSerialReader, deadline: float, *,
                      max_line_bytes: int = 4096):
            line = reader._ser.readline()
            now = time.perf_counter_ns()
            if line.startswith(b"RX_ACCEPT_RAWREG"):
                return line, now, now + 1000, True, False
            if line.startswith(b"RX_BEGIN_RAWREG"):
                assert fake.capture_write_ns is not None
                complete = fake.capture_write_ns + HOST_GATE_NS + 50_000_000
                return line, complete - 1000, complete, True, False
            return line, now, now + 1000, True, False

        with tempfile.TemporaryDirectory() as temp:
            prefix = Path(temp) / "late-rx-begin"
            with patch("sdr8266.rxrawreg023.validate_candidate"), patch(
                "sdr8266.rxrawreg023._connect", side_effect=fake_connect
            ), patch.object(_TimedSerialReader, "readline_observation", late_line):
                receipt = _capture_with_test_authority(
                    "COM24", "Board C/right", prefix, "A" * 64,
                    _TEST_FLASH_PROVENANCE, _TEST_HOST_EXECUTION_PROVENANCE,
                    "Board B source-off",
                )
            self.assertEqual(receipt["result"], "FAIL")
            self.assertEqual(receipt["host_gate"]["rx_begin"], "FAIL")
            self.assertEqual(receipt["capture_data_status"], "COMPLETE")
            self.assertIsNotNone(receipt["rx_begin_line"])
            self.assertTrue(receipt["terminal_acknowledgment_received"])
            self.assertEqual(receipt["raw_register_timing_diagnostic"]["timing_schema"],
                             "ccount-v1")
            self.assertEqual(replay_capture_023(Path(str(prefix) + ".capture.json"))["result"],
                             "PASS")

    def test_partial_rx_begin_timeout_persists_bounded_observation_and_gate_failure(self) -> None:
        fake = _FakeSerial(capture_behavior="partial-header")

        @contextlib.contextmanager
        def fake_connect(_port: str, baud: int, **_kwargs):
            self.assertEqual(baud, SERIAL_BAUD)
            yield fake

        with tempfile.TemporaryDirectory() as temp:
            prefix = Path(temp) / "partial-rx-begin"
            with patch("sdr8266.rxrawreg023.validate_candidate"), patch(
                "sdr8266.rxrawreg023._connect", side_effect=fake_connect
            ), patch("sdr8266.rxrawreg023.HEADER_OBSERVATION_TIMEOUT_S", 0.23):
                receipt = _capture_with_test_authority(
                    "COM24", "Board C/right", prefix, "A" * 64,
                    _TEST_FLASH_PROVENANCE, _TEST_HOST_EXECUTION_PROVENANCE,
                    "Board B source-off",
                )
            self.assertEqual(receipt["result"], "FAIL")
            self.assertEqual(receipt["host_gate"]["rx_begin"], "FAIL")
            self.assertEqual(receipt["capture_data_status"], "NOT-STARTED")
            self.assertFalse(receipt["rx_begin_observation"]["complete"])
            partial = base64.b64decode(receipt["rx_begin_observation"]["raw_bytes_b64"])
            self.assertTrue(partial.startswith(b"RX_BEGIN_RAWREG"))
            self.assertTrue(receipt["failure"]["timed_out"])
            self.assertTrue(Path(str(prefix) + ".s26wire").exists())

    def test_partial_frame_timeout_persists_wire_and_timeout_receipt(self) -> None:
        fake = _FakeSerial(capture_behavior="partial-frames")

        @contextlib.contextmanager
        def fake_connect(_port: str, baud: int, **_kwargs):
            self.assertEqual(baud, SERIAL_BAUD)
            yield fake

        with tempfile.TemporaryDirectory() as temp:
            prefix = Path(temp) / "partial-frames"
            with patch("sdr8266.rxrawreg023.validate_candidate"), patch(
                "sdr8266.rxrawreg023._connect", side_effect=fake_connect
            ), patch("sdr8266.rxrawreg023.TRANSFER_TIMEOUT_S", 0.01):
                receipt = _capture_with_test_authority(
                    "COM24", "Board C/right", prefix, "A" * 64,
                    _TEST_FLASH_PROVENANCE, _TEST_HOST_EXECUTION_PROVENANCE,
                    "Board B source-off",
                )
            self.assertEqual(receipt["result"], "INCONCLUSIVE")
            self.assertEqual(receipt["capture_data_status"], "INCOMPLETE")
            self.assertEqual(receipt["failure"]["stage"], "S26B frame transfer")
            self.assertTrue(receipt["failure"]["timed_out"])
            self.assertEqual(receipt["raw_wire_bytes"], 20)
            self.assertEqual(len(Path(str(prefix) + ".s26wire").read_bytes()), 20)

    def test_terminal_err_detection_ignores_binary_payload_and_reads_framed_status(self) -> None:
        frame = encode_frame(KIND_IQ_CF32, 0, 1, b"binary ERR payload")
        terminal = _timed_end_line(100, 200, 300, 400)
        wire = bytearray(frame + terminal)
        reader = _TimedSerialReader(_FakeSerial())
        self.assertEqual(_terminal_line_from_stream(reader, wire, 1), terminal)

        err_wire = bytearray(frame + b"ERR RX_SHUTDOWN radio=unknown\r\n")
        with self.assertRaises(RxRawreg023Error):
            _terminal_line_from_stream(_TimedSerialReader(_FakeSerial()), err_wire, 1)

        split_error_reader = _FakeSerial()
        split_error_reader._stream.extend(b"RR RX_SHUTDOWN radio=unknown\r\n")
        split_error_wire = bytearray(frame + b"E")
        with self.assertRaises(RxRawreg023Error):
            _terminal_line_from_stream(
                _TimedSerialReader(split_error_reader), split_error_wire, 1
            )

    def test_terminal_without_trailing_bytes_waits_for_fixed_quiet_window(self) -> None:
        frame = encode_frame(KIND_IQ_CF32, 0, 1, b"binary")
        terminal = _timed_end_line(100, 200, 300, 400)
        serial = _FakeSerial()
        serial._stream.extend(terminal)
        wire = bytearray(frame)
        started = time.monotonic()
        observed = _terminal_line_from_stream(_TimedSerialReader(serial), wire, 1)
        elapsed = time.monotonic() - started
        self.assertEqual(observed, terminal)
        self.assertGreaterEqual(elapsed, POST_TERMINAL_QUIET_WINDOW_S)
        self.assertLess(elapsed, POST_TERMINAL_QUIET_WINDOW_S + 0.25)

    def test_terminal_rejects_and_retains_reader_buffer_bytes_after_rx_end(self) -> None:
        frame = encode_frame(KIND_IQ_CF32, 0, 1, b"binary")
        terminal = _timed_end_line(100, 200, 300, 400)
        reader = _TimedSerialReader(_FakeSerial())
        reader._buffer.extend(b"already-buffered-trailer")
        wire = bytearray(frame + terminal)
        with self.assertRaisesRegex(ValueError, "bytes arrived after"):
            _terminal_line_from_stream(reader, wire, 1)
        self.assertTrue(wire.endswith(b"already-buffered-trailer"))
        self.assertFalse(reader._buffer)

    def test_live_capture_rejects_resynchronized_frames_even_if_terminal_is_valid(self) -> None:
        fake = _FakeSerial(capture_behavior="resync")

        @contextlib.contextmanager
        def fake_connect(_port: str, baud: int, **_kwargs):
            self.assertEqual(baud, SERIAL_BAUD)
            yield fake

        terminal = _capture_fixture()[3]
        with tempfile.TemporaryDirectory() as temp:
            prefix = Path(temp) / "resynchronized-capture"
            with patch("sdr8266.rxrawreg023.validate_candidate"), patch(
                "sdr8266.rxrawreg023._connect", side_effect=fake_connect
            ), patch("sdr8266.rxrawreg023._terminal_line_from_stream", return_value=terminal):
                receipt = _capture_with_test_authority(
                    "COM24", "Board C/right", prefix, "A" * 64,
                    _TEST_FLASH_PROVENANCE, _TEST_HOST_EXECUTION_PROVENANCE,
                    "Board B source-off",
                )
            self.assertEqual(receipt["result"], "FAIL")
            self.assertGreater(receipt["frame_stats"]["resync_bytes"], 0)
            self.assertIn("failed CRC", receipt["failure"]["message"])

    def test_live_capture_rejects_trailing_bytes_after_terminal_line(self) -> None:
        fake = _FakeSerial(capture_behavior="trailing")

        @contextlib.contextmanager
        def fake_connect(_port: str, baud: int, **_kwargs):
            self.assertEqual(baud, SERIAL_BAUD)
            yield fake

        with tempfile.TemporaryDirectory() as temp:
            prefix = Path(temp) / "trailing-capture"
            with patch("sdr8266.rxrawreg023.validate_candidate"), patch(
                "sdr8266.rxrawreg023._connect", side_effect=fake_connect
            ):
                receipt = _capture_with_test_authority(
                    "COM24", "Board C/right", prefix, "A" * 64,
                    _TEST_FLASH_PROVENANCE, _TEST_HOST_EXECUTION_PROVENANCE,
                    "Board B source-off",
                )
            self.assertEqual(receipt["result"], "FAIL")
            self.assertIn(b"RX_END radio=off", Path(str(prefix) + ".s26wire").read_bytes())
            self.assertTrue(Path(str(prefix) + ".s26wire").read_bytes().endswith(b"TRAILING"))

    def test_live_capture_rejects_delayed_trailing_bytes_in_later_read(self) -> None:
        fake = _FakeSerial(capture_behavior="delayed-trailing")

        @contextlib.contextmanager
        def fake_connect(_port: str, baud: int, **_kwargs):
            self.assertEqual(baud, SERIAL_BAUD)
            yield fake

        with tempfile.TemporaryDirectory() as temp:
            prefix = Path(temp) / "delayed-trailing-capture"
            with patch("sdr8266.rxrawreg023.validate_candidate"), patch(
                "sdr8266.rxrawreg023._connect", side_effect=fake_connect
            ):
                receipt = _capture_with_test_authority(
                    "COM24", "Board C/right", prefix, "A" * 64,
                    _TEST_FLASH_PROVENANCE, _TEST_HOST_EXECUTION_PROVENANCE,
                    "Board B source-off",
                )
            wire = Path(str(prefix) + ".s26wire").read_bytes()
            self.assertEqual(receipt["result"], "FAIL")
            self.assertIn("bytes arrived after the terminal", receipt["failure"]["message"])
            self.assertEqual(receipt["post_terminal_quiet_check"]["result"], "FAIL")
            self.assertTrue(wire.endswith(b"DELAYED-TRAILER"))

    def test_live_capture_persists_buffered_bytes_after_terminal_and_fails(self) -> None:
        fake = _FakeSerial()
        terminal_reader = _terminal_line_from_stream

        @contextlib.contextmanager
        def fake_connect(_port: str, baud: int, **_kwargs):
            self.assertEqual(baud, SERIAL_BAUD)
            yield fake

        def terminal_with_buffered_trailer(reader, wire, expected_frames, *,
                                           on_valid_terminal=None):
            reader._buffer.extend(b"ALREADY-BUFFERED")
            return terminal_reader(
                reader, wire, expected_frames,
                on_valid_terminal=on_valid_terminal,
            )

        with tempfile.TemporaryDirectory() as temp:
            prefix = Path(temp) / "buffered-trailing-capture"
            with patch("sdr8266.rxrawreg023.validate_candidate"), patch(
                "sdr8266.rxrawreg023._connect", side_effect=fake_connect
            ), patch(
                "sdr8266.rxrawreg023._terminal_line_from_stream",
                side_effect=terminal_with_buffered_trailer,
            ):
                receipt = _capture_with_test_authority(
                    "COM24", "Board C/right", prefix, "A" * 64,
                    _TEST_FLASH_PROVENANCE, _TEST_HOST_EXECUTION_PROVENANCE,
                    "Board B source-off",
                )
            self.assertEqual(receipt["result"], "FAIL")
            self.assertIn("bytes arrived after the terminal", receipt["failure"]["message"])
            self.assertEqual(
                Path(str(prefix) + ".s26wire").read_bytes()[-len(b"ALREADY-BUFFERED"):],
                b"ALREADY-BUFFERED",
            )

    def test_023_rx_begin_source_block_is_identical_to_frozen_022(self) -> None:
        baseline = subprocess.check_output(
            ["git", "show", "c88e388ed7468ea92bc0ad0272cdf4c9ca6cef40:specimens/rx/src/rawreg_main.cpp"],
            cwd=ROOT,
        ).decode("utf-8")
        candidate = (ROOT / "specimens/rx023/src/rawreg023_main.cpp").read_text(encoding="utf-8")

        def block(source: str) -> str:
            capture = source.index("void capture(")
            start = source.index("  if (includeRawRegisters) {", capture)
            end = source.index("  } else if (includeMoments", start)
            return source[start:end]

        self.assertEqual(block(candidate), block(baseline))

    def test_diagnostic_is_emitted_only_after_rx_begin_and_all_raw_frames(self) -> None:
        source = (ROOT / "specimens/rx023/src/rawreg023_main.cpp").read_text(encoding="utf-8")
        capture = source[source.index("void capture("):source.index("bool captureLowIf(")]
        pre_header = capture.index("rawregPreHeaderCcount = ESP.getCycleCount();")
        begin_header = capture.index('Serial.printf("RX_BEGIN_RAWREG frames=%u')
        iq_frame = capture.index("sendFrame(kIqEstimatorKind")
        raw_frame = capture.index("sendFrame(kRawRegisterKind")
        flush = capture.index("  Serial.flush();", raw_frame)
        terminal = capture.index('Serial.printf("RX_END radio=%s timing=ccount-v1')
        self.assertLess(pre_header, begin_header)
        self.assertLess(begin_header, iq_frame)
        self.assertLess(iq_frame, raw_frame)
        self.assertLess(raw_frame, flush)
        self.assertLess(flush, terminal)
        self.assertIn("rawregRadioOffEntryCcount = ESP.getCycleCount();", source)
        self.assertIn("rawregRadioOffReturnCcount = ESP.getCycleCount();", source)

    def test_default_022_platformio_project_cannot_select_023_source(self) -> None:
        legacy_path = ROOT / "specimens/rx/platformio.ini"
        legacy_text = legacy_path.read_text(encoding="utf-8")
        baseline = subprocess.check_output(
            ["git", "show", "c88e388ed7468ea92bc0ad0272cdf4c9ca6cef40:specimens/rx/platformio.ini"],
            cwd=ROOT,
        ).decode("utf-8")
        self.assertEqual(legacy_text, baseline)
        self.assertNotIn("rawreg023_main.cpp", legacy_text)
        self.assertNotIn("SDR_RX_RAWREG_LATENCY_DIAGNOSTICS", legacy_text)
        legacy_env = legacy_text.split("[env:rxrawreg160accept]", 1)[1].split("\n[env:", 1)[0]
        self.assertIn("build_src_filter = -<*> +<rawreg_main.cpp>", legacy_env)
        isolated = (ROOT / "specimens/rx023/platformio.ini").read_text(encoding="utf-8")
        self.assertIn("build_src_filter = -<*> +<rawreg023_main.cpp>", isolated)
        self.assertIn("monitor_speed = 460800", isolated)
        self.assertIn("-D SDR_SERIAL_BAUD=460800", isolated)
        self.assertEqual(flash_tool.EXPECTED_BUILDS["rxrawreg160diag460800"], {
            "cpu_mhz": 160,
            "firmware_version": FIRMWARE_VERSION,
            "serial_baud": 460800,
        })

    def test_both_023_cli_entrypoints_support_direct_help_invocation(self) -> None:
        for relative in (
                "tools/capture_iqest_raw_registers_023.py",
                "tools/replay_iqest_raw_register_capture_023.py"):
            with self.subTest(script=relative):
                result = subprocess.run(
                    [sys.executable, str(ROOT / relative), "--help"],
                    cwd=ROOT, text=True, capture_output=True, check=False, timeout=10,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("usage:", result.stdout.lower())

    def test_023_build_qualifier_binds_isolated_project_and_160_mhz_settings(self) -> None:
        self.assertEqual(build_023.ENVIRONMENT, "rxrawreg160diag460800")
        self.assertEqual(build_023.SERIAL_BAUD, 460800)
        self.assertEqual(build_023.CPU_MHZ, 160)
        self.assertEqual(
            build_023.EXPECTED_IMAGE_SHA256,
            "E6B5AA74F455CA9056CB10F7FA791D1764F308C01B623780255752094C487E88",
        )
        self.assertIn("specimens/rx023/platformio.ini", build_023.SOURCE_PATHS)
        self.assertIn("specimens/rx/platformio.ini", build_023.SOURCE_PATHS)

    def test_023_build_qualifier_rejects_image_hash_drift(self) -> None:
        build_023._validate_pinned_image_sha256(build_023.EXPECTED_IMAGE_SHA256)
        with self.assertRaisesRegex(ValueError, "differs from the prospectively pinned build"):
            build_023._validate_pinned_image_sha256("0" * 64)

    def _detailed_ci_fixture(self) -> tuple[dict, dict, dict]:
        head = "a" * 40
        freeze = {"required_runs": [dict(item) for item in RXRAWREG023_REQUIRED_RUNS]}
        job_names = {
            "SDR8266 qualification": ("firmware", "host-windows"),
            "Receiver inference offline laboratory": (
                "offline (ubuntu-24.04)", "offline (windows-latest)"
            ),
        }
        receipt = {
            "schema": RXRAWREG023_CI_SCHEMA,
            "result": "PASS",
            "head_sha": head,
            "head_branch": RXRAWREG023_BRANCH,
            "pull_request": 32,
            "runs": [],
        }
        for index, expected in enumerate(RXRAWREG023_REQUIRED_RUNS):
            completed = f"2026-12-05T08:0{index}:30.000000Z"
            workflow = expected["workflow"]
            run = {
                **expected,
                "run_id": 101 + index,
                "conclusion": "success",
                "head_sha": head,
                "head_branch": RXRAWREG023_BRANCH,
                "completion_basis": "latest_required_job_completed_at",
                "completed_at_utc": completed,
                "required_jobs": [
                    {
                        "job_id": 1001 + index * 10 + job_index,
                        "name": job_name,
                        "conclusion": "success",
                        "completed_at_utc": completed,
                    }
                    for job_index, job_name in enumerate(job_names[workflow])
                ],
            }
            receipt["runs"].append(run)
        execution = {
            "git_head": head,
            "hosted_ci": validate_ci_qualification(freeze, receipt, head),
        }
        return freeze, receipt, execution

    def test_live_ci_normalization_accepts_detailed_job_completion_receipt(self) -> None:
        freeze, live_ci, execution = self._detailed_ci_fixture()
        self.assertIn("required_jobs", live_ci["runs"][0])
        self.assertEqual(
            live_ci["runs"][0]["completion_basis"],
            "latest_required_job_completed_at",
        )
        self.assertNotIn("schema", execution["hosted_ci"])
        self.assertNotIn("required_jobs", execution["hosted_ci"]["runs"][0])

        _require_live_ci_matches_execution(freeze, live_ci, execution)

    def test_live_ci_normalization_rejects_mismatched_core_run_id(self) -> None:
        freeze, live_ci, execution = self._detailed_ci_fixture()
        live_ci["runs"][0]["run_id"] += 100

        with self.assertRaisesRegex(ValueError, "core claims differ"):
            _require_live_ci_matches_execution(freeze, live_ci, execution)

    def test_capture_api_rejects_forged_provenance_mappings_before_serial(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            prefix = Path(temp) / "capture-001"
            with patch("sdr8266.rxrawreg023.validate_candidate") as validate:
                with patch("sdr8266.rxrawreg023._verify_capture_provenance") as authority:
                    with patch("sdr8266.rxrawreg023.FIXED_CAPTURE_PREFIX", prefix):
                        with self.assertRaises(TypeError):
                            capture_rawreg_023(
                                "COM24", "Board C/right Wemos D1 mini", prefix,
                                "Board B source-off", expected_image_sha256="A" * 64,
                                firmware_readback_provenance=_TEST_FLASH_PROVENANCE,
                                host_execution_provenance=_TEST_HOST_EXECUTION_PROVENANCE,
                            )
                    authority.assert_not_called()
            validate.assert_not_called()
            self.assertFalse((Path(self._attempt_lock_dir.name) / "attempt-lock.json").exists())

    def test_capture_api_rejects_unpinned_receipt_paths_before_serial(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            prefix = Path(temp) / "capture-001"
            with patch("sdr8266.rxrawreg023.FIXED_CAPTURE_PREFIX", prefix), \
                    patch("sdr8266.rxrawreg023.validate_candidate") as validate:
                with self.assertRaisesRegex(ValueError, "pinned RX 0.2.3 build receipt"):
                    capture_rawreg_023(
                        "COM24", "Board C/right Wemos D1 mini", prefix,
                        "Board B source-off", build_receipt_path=ROOT / "forged-build.json",
                        flash_receipt_path=ROOT / "forged-flash.json",
                        one_shot_freeze_path=ROOT / "research/iqest-command-accept-timing-001/rawreg-023-one-shot-freeze.json",
                        ci_qualification_path=ROOT / "forged-ci.json",
                    )
            validate.assert_not_called()
            self.assertFalse((Path(self._attempt_lock_dir.name) / "attempt-lock.json").exists())

    def test_direct_capture_rejects_alternate_prefix_before_lock_or_serial(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            fixed_prefix = root / "capture-001"
            alternate_prefix = root / "alternate"
            with patch("sdr8266.rxrawreg023.FIXED_CAPTURE_PREFIX", fixed_prefix), \
                    patch("sdr8266.rxrawreg023._verify_capture_provenance") as authority, \
                    patch("sdr8266.rxrawreg023.validate_candidate") as validate:
                with self.assertRaisesRegex(ValueError, "output prefix is fixed"):
                    capture_rawreg_023(
                        "COM24", "Board C/right Wemos D1 mini", alternate_prefix,
                        "Board B source off", build_receipt_path=ROOT / "build.json",
                        flash_receipt_path=ROOT / "flash.json",
                        one_shot_freeze_path=ROOT / "freeze.json",
                        ci_qualification_path=ROOT / "ci.json",
                    )
            authority.assert_not_called()
            validate.assert_not_called()
            self.assertFalse((Path(self._attempt_lock_dir.name) / "attempt-lock.json").exists())

    def test_experiment_lock_precedes_receiver_validation_and_is_one_shot(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            fixed_prefix = Path(temp) / "capture-001"
            with patch("sdr8266.rxrawreg023.validate_candidate",
                       side_effect=RuntimeError("test stop before serial access")) as validate:
                with self.assertRaisesRegex(RuntimeError, "test stop before serial access"):
                    _capture_with_test_authority(
                        "COM24", "Board C/right Wemos D1 mini", fixed_prefix,
                        "A" * 64, _TEST_FLASH_PROVENANCE,
                        _TEST_HOST_EXECUTION_PROVENANCE,
                        "Board B source off; no TX commanded",
                    )
                self.assertTrue(
                    (Path(self._attempt_lock_dir.name) / "attempt-lock.json").is_file()
                )
                validate.reset_mock(side_effect=True)
                with self.assertRaises(FileExistsError):
                    _capture_with_test_authority(
                        "COM24", "Board C/right Wemos D1 mini", fixed_prefix,
                        "A" * 64, _TEST_FLASH_PROVENANCE,
                        _TEST_HOST_EXECUTION_PROVENANCE,
                        "Board B source off; no TX commanded",
                    )
                validate.assert_not_called()

    def test_physical_capture_cli_rejects_nonfixed_output_prefix_before_ci_or_serial(self) -> None:
        with self.assertRaisesRegex(ValueError, "output prefix is fixed"):
            capture_tool.run_capture(
                "COM24", ROOT / "arbitrary-capture-prefix", Path("build.json"),
                Path("flash.json"), "Board B source off", Path("freeze.json"),
                Path("ci.json"),
            )

    def test_build_qualifier_rejects_an_elf_outside_the_isolated_target_output(self) -> None:
        with self.assertRaisesRegex(ValueError, "not the isolated .2.3 PlatformIO ELF"):
            build_023._validate_target_elf(Path(__file__))

    def test_build_toolchain_identity_pins_compiler_and_linker_hashes(self) -> None:
        for platform, suffix in (("win32", ".exe"), ("linux", "")):
            with self.subTest(platform=platform), tempfile.TemporaryDirectory() as temp:
                package = Path(temp)
                (package / "bin").mkdir()
                metadata = {
                    "name": build_023.TOOLCHAIN_PACKAGE,
                    "version": build_023.TOOLCHAIN_VERSION,
                }
                (package / "package.json").write_text(json.dumps(metadata), encoding="utf-8")
                binary_names = build_023._toolchain_binary_names(platform)
                for name in binary_names:
                    (package / "bin" / name).write_bytes(name.encode("ascii"))
                with patch.object(build_023.sys, "platform", platform), patch.object(
                        build_023.subprocess, "check_output",
                        return_value=f"{binary_names[0]} (GCC) 10.3.0\n",
                ):
                    identity = build_023._toolchain_identity(package)
                self.assertEqual(
                    identity["package"],
                    "toolchain-xtensa@2.100300.220621",
                )
                self.assertIn(f"xtensa-lx106-elf-g++{suffix}", identity["executable_sha256"])
                self.assertIn(f"xtensa-lx106-elf-gcc{suffix}", identity["executable_sha256"])
                self.assertIn(f"xtensa-lx106-elf-ld{suffix}", identity["executable_sha256"])
                self.assertNotIn(str(package), json.dumps(identity))


if __name__ == "__main__":
    unittest.main()
