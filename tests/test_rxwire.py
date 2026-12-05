import hashlib
import json
import signal
import struct
import time
import unittest
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.protocol import (Frame, FrameParser, KIND_IQ_CF32,
                              KIND_IQ_E4_U32, KIND_IQ_MOMENT_U32X4,
                              KIND_IQ_RAW_REGISTER_U32X3, KIND_TRANSPORT,
                              encode_frame)
from sdr8266.iqest_register_model import model_register_words
from sdr8266.artifacts import append_suffix
from sdr8266.rxwire import (RX_RECORD_DTYPE, RxCaptureAttemptError,
                            IQ_MOMENT_RECORD_DTYPE,
                            _BufferedSerialReader, _capture_interruption_guard,
                            _read_rx_end, capture_rx, parse_rx_begin,
                            parse_rx_accept,
                            parse_rx_lowif_begin,
                            parse_rx_prepared,
                            decode_e4_energy_frames, decode_iq_estimator_frames,
                            decode_rx_iq_moment_frames)
from sdr8266.rxwire import identify_rx
from sdr8266.rxwire import RAW_REGISTER_RECORD_DTYPE
from tools.replay_iqest_raw_register_capture import replay_capture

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


class RxWireTests(unittest.TestCase):
    def test_identify_rx_uses_only_pinned_baud_profiles(self) -> None:
        class FakeSerial:
            def __enter__(self):
                return self

            def __exit__(self, *_args) -> None:
                pass

        with patch("sdr8266.rxwire.validate_candidate"), patch(
            "sdr8266.rxwire._connect", return_value=FakeSerial()
        ) as connect, patch("sdr8266.rxwire._rx_info", return_value={"radio": "off"}):
            self.assertEqual(identify_rx("COM24", baud=460800), {"radio": "off"})
            self.assertEqual(connect.call_args.args[:2], ("COM24", 460800))
        with self.assertRaisesRegex(ValueError, "pinned 115200 or 460800"):
            identify_rx("COM24", baud=230400)

    def test_buffered_serial_reader_bulk_chunks_keep_host_observation_times_and_suffix(self) -> None:
        class FakeSerial:
            def __init__(self, data: bytes) -> None:
                self.data = bytearray(data)
                self.timeout = 0.25
                self.read_sizes: list[int] = []

            @property
            def in_waiting(self) -> int:
                return len(self.data)

            def read(self, size: int) -> bytes:
                self.read_sizes.append(size)
                result = bytes(self.data[:size])
                del self.data[:size]
                return result

        observed = iter((101, 202, 303))
        fake = FakeSerial(b"BEGIN-XYZ\nTAIL-frame")
        reader = _BufferedSerialReader(
            fake, max_read_bytes=7, host_clock_ns=lambda: next(observed)
        )
        line, first_ns, complete_ns = reader.readline_with_host_timestamps(
            time.monotonic() + 1.0
        )

        self.assertEqual(line, b"BEGIN-XYZ\n")
        self.assertEqual((first_ns, complete_ns), (101, 202))
        self.assertEqual(fake.read_sizes, [7, 7])
        # The second serial read included both the LF and following bytes. They
        # remain queued for binary/next-line parsing in their original order.
        self.assertEqual(reader.read(64), b"TAIL-frame")
        self.assertEqual(fake.read_sizes, [7, 7, 6])

    def test_buffered_serial_reader_keeps_two_lines_and_binary_from_one_chunk(self) -> None:
        class FakeSerial:
            def __init__(self, data: bytes) -> None:
                self.data = bytearray(data)
                self.read_sizes: list[int] = []
                self.timeout = 0.25

            @property
            def in_waiting(self) -> int:
                return len(self.data)

            def read(self, size: int) -> bytes:
                self.read_sizes.append(size)
                result = bytes(self.data[:size])
                del self.data[:size]
                return result

        accept = b"RX_ACCEPT_RAWREG ccount=123\r\n"
        begin = b"RX_BEGIN_RAWREG synthetic\r\n"
        binary = b"\xA5\n\x00\xFFframe\x00"
        fake = FakeSerial(accept + begin + binary)
        reader = _BufferedSerialReader(
            fake, max_read_bytes=len(accept) + len(begin) + len(binary),
            host_clock_ns=lambda: 987654321,
        )

        accept_line, accept_first, accept_complete = (
            reader.readline_with_host_timestamps(time.monotonic() + 1.0)
        )
        begin_line, begin_first, begin_complete = (
            reader.readline_with_host_timestamps(time.monotonic() + 1.0)
        )

        self.assertEqual(accept_line, accept)
        self.assertEqual(begin_line, begin)
        self.assertEqual(
            (accept_first, accept_complete, begin_first, begin_complete),
            (987654321, 987654321, 987654321, 987654321),
        )
        self.assertEqual(reader.read(len(binary)), binary)
        self.assertEqual(fake.read_sizes, [len(accept) + len(begin) + len(binary)])
        self.assertEqual(fake.data, bytearray())

    def test_buffered_capture_peek_survives_interrupt_before_caller_receives_chunk(self) -> None:
        class FakeSerial:
            def __init__(self, data: bytes) -> None:
                self.data = bytearray(data)
                self.timeout = 0.25

            @property
            def in_waiting(self) -> int:
                return len(self.data)

            def read(self, size: int) -> bytes:
                result = bytes(self.data[:size])
                del self.data[:size]
                return result

        payload = b"queued capture bytes"
        reader = _BufferedSerialReader(FakeSerial(payload))
        original = reader.read_capture
        interrupted = False

        def interrupt_after_retention(size: int) -> bytes:
            nonlocal interrupted
            data = original(size)
            if not interrupted:
                interrupted = True
                raise KeyboardInterrupt()
            return data

        with patch.object(reader, "read_capture", side_effect=interrupt_after_retention):
            with self.assertRaises(KeyboardInterrupt):
                reader.read_capture(len(payload))
        self.assertEqual(reader.pending_capture_bytes(), payload)
        reader.acknowledge_capture_read(len(payload))
        self.assertEqual(reader.in_waiting, 0)

    def test_buffered_capture_peek_interrupt_does_not_consume_segments(self) -> None:
        class FakeSerial:
            def __init__(self, data: bytes) -> None:
                self.data = bytearray(data)
                self.timeout = 0.25

            @property
            def in_waiting(self) -> int:
                return len(self.data)

            def read(self, size: int) -> bytes:
                result = bytes(self.data[:size])
                del self.data[:size]
                return result

        payload = b"segment data stays queued"
        reader = _BufferedSerialReader(FakeSerial(payload))
        with patch.object(reader, "_peek", side_effect=KeyboardInterrupt()):
            with self.assertRaises(KeyboardInterrupt):
                reader.read_capture(len(payload))
        self.assertEqual(reader.in_waiting, len(payload))
        self.assertEqual(reader.read_capture(len(payload)), payload)
        reader.acknowledge_capture_read(len(payload))

    def test_serial_ctrl_c_is_deferred_until_read_bytes_are_buffered(self) -> None:
        class FakeSerial:
            def __init__(self, data: bytes) -> None:
                self.data = bytearray(data)
                self.timeout = 0.25
                self.raise_signal = None

            @property
            def in_waiting(self) -> int:
                return len(self.data)

            def read(self, size: int) -> bytes:
                result = bytes(self.data[:size])
                del self.data[:size]
                if self.raise_signal is not None:
                    self.raise_signal(signal.SIGINT, None)
                return result

        payload = b"bytes consumed inside serial.read"
        fake = FakeSerial(payload)
        reader = _BufferedSerialReader(fake)
        installed_handlers = []

        def install_handler(_signum, handler):
            if callable(handler) and handler is not signal.default_int_handler:
                installed_handlers.append(handler)
            return signal.default_int_handler

        fake.raise_signal = lambda *_args: installed_handlers[-1](*_args)
        with patch("sdr8266.rxwire.signal.getsignal",
                   return_value=signal.default_int_handler), patch(
            "sdr8266.rxwire.signal.signal", side_effect=install_handler,
        ):
            with self.assertRaises(KeyboardInterrupt):
                reader.read_capture(len(payload))
        self.assertEqual(reader.in_waiting, len(payload))
        self.assertEqual(reader.read_capture(len(payload)), payload)
        reader.acknowledge_capture_read(len(payload))

    def test_serial_ctrl_c_between_read_return_and_buffer_publication_is_deferred(self) -> None:
        class FakeSerial:
            def __init__(self, data: bytes) -> None:
                self.data = bytearray(data)
                self.timeout = 0.25

            @property
            def in_waiting(self) -> int:
                return len(self.data)

            def read(self, size: int) -> bytes:
                result = bytes(self.data[:size])
                del self.data[:size]
                return result

        payload = b"bytes returned before segment publication"
        reader = _BufferedSerialReader(FakeSerial(payload))
        installed_handlers = []

        def install_handler(_signum, handler):
            if callable(handler) and handler is not signal.default_int_handler:
                installed_handlers.append(handler)
            return signal.default_int_handler

        append_received = reader._append_received

        def interrupt_before_publication(chunk: bytes) -> None:
            # Model Ctrl+C at the bytecode boundary after serial.read() returns
            # and before the reader publishes its consumed bytes.
            installed_handlers[-1](signal.SIGINT, None)
            append_received(chunk)

        with patch("sdr8266.rxwire.signal.getsignal",
                   return_value=signal.default_int_handler), patch(
            "sdr8266.rxwire.signal.signal", side_effect=install_handler,
        ), patch.object(reader, "_append_received",
                        side_effect=interrupt_before_publication):
            with self.assertRaises(KeyboardInterrupt):
                reader.read_capture(len(payload))

        self.assertEqual(reader.in_waiting, len(payload))
        self.assertEqual(reader.read_capture(len(payload)), payload)
        reader.acknowledge_capture_read(len(payload))

    def test_interrupted_accept_read_is_drained_into_partial_wire(self) -> None:
        class FakeSerial:
            def __init__(self, data: bytes) -> None:
                self.data = bytearray(data)
                self.timeout = 0.25
                self.raise_signal = None

            @property
            def in_waiting(self) -> int:
                return len(self.data)

            def read(self, size: int) -> bytes:
                result = bytes(self.data[:size])
                del self.data[:size]
                if self.raise_signal is not None:
                    self.raise_signal(signal.SIGINT, None)
                return result

        line = b"RX_ACCEPT_RAWREG ccount=654321\r\n"
        suffix = b"RX_BEGIN_RAWREG fixture\r\n"
        fake = FakeSerial(line + suffix)
        reader = _BufferedSerialReader(fake, max_read_bytes=len(line + suffix))
        installed_handlers = []

        def install_handler(_signum, handler):
            if callable(handler) and handler is not signal.default_int_handler:
                installed_handlers.append(handler)
            return signal.default_int_handler

        fake.raise_signal = lambda *_args: installed_handlers[-1](*_args)
        partial_wire = bytearray()
        with patch("sdr8266.rxwire.signal.getsignal",
                   return_value=signal.default_int_handler), patch(
            "sdr8266.rxwire.signal.signal", side_effect=install_handler,
        ):
            with self.assertRaises(KeyboardInterrupt):
                with _capture_interruption_guard(lambda: reader, partial_wire):
                    reader.readline_with_host_timestamps(
                        time.monotonic() + 1.0, retain_until_ack=True,
                    )

        self.assertEqual(bytes(partial_wire), line + suffix)
        self.assertEqual(reader.in_waiting, 0)

    def test_buffered_line_remains_queued_until_caller_acknowledges_it(self) -> None:
        class FakeSerial:
            def __init__(self, data: bytes) -> None:
                self.data = bytearray(data)
                self.timeout = 0.25

            @property
            def in_waiting(self) -> int:
                return len(self.data)

            def read(self, size: int) -> bytes:
                result = bytes(self.data[:size])
                del self.data[:size]
                return result

        line = b"RX_ACCEPT_RAWREG ccount=321\r\n"
        binary = b"frame-data"
        reader = _BufferedSerialReader(FakeSerial(line + binary))
        accepted, first_ns, complete_ns = reader.readline_with_host_timestamps(
            time.monotonic() + 1.0, retain_until_ack=True,
        )
        self.assertEqual(accepted, line)
        self.assertIsNotNone(first_ns)
        self.assertIsNotNone(complete_ns)
        self.assertEqual(reader.pending_line_bytes(), line)
        self.assertEqual(reader.in_waiting, len(line) + len(binary))
        reader.acknowledge_line_read(len(line))
        self.assertEqual(reader.read_capture(len(binary)), binary)
        reader.acknowledge_capture_read(len(binary))

    def test_buffered_serial_reader_shortens_first_byte_wait_and_restores_timeout(self) -> None:
        class FakeSerial:
            def __init__(self) -> None:
                self.data = bytearray(b"A\nTAIL")
                self._timeout = 0.25
                self.timeout_set_count = 0
                self.first_read = True
                self.timeout_seen: list[float | None] = []
                self.read_sizes: list[int] = []

            @property
            def timeout(self) -> float:
                return self._timeout

            @timeout.setter
            def timeout(self, value: float) -> None:
                self.timeout_set_count += 1
                self._timeout = value

            @property
            def in_waiting(self) -> int:
                return 0 if self.first_read else len(self.data)

            def read(self, size: int) -> bytes:
                self.read_sizes.append(size)
                self.timeout_seen.append(self.timeout)
                result = bytes(self.data[:size])
                del self.data[:size]
                self.first_read = False
                return result

        fake = FakeSerial()
        reader = _BufferedSerialReader(fake, host_clock_ns=lambda: 444)
        line, first_ns, complete_ns = reader.readline_with_host_timestamps(
            time.monotonic() + 0.05
        )

        self.assertEqual(line, b"A\n")
        self.assertEqual((first_ns, complete_ns), (444, 444))
        self.assertEqual(fake.read_sizes, [1, 5])
        self.assertGreater(fake.timeout_seen[0], 0)
        self.assertLess(fake.timeout_seen[0], 0.25)
        self.assertEqual(fake.timeout_seen[1], 0.25)
        self.assertEqual(fake.timeout, 0.25)
        self.assertEqual(fake.timeout_set_count, 2)
        self.assertEqual(reader.read(64), b"TAIL")

    def test_buffered_serial_reader_does_not_reconfigure_sufficient_timeout(self) -> None:
        class FakeSerial:
            def __init__(self) -> None:
                self.data = bytearray(b"X\n")
                self._timeout = 0.25
                self.timeout_set_count = 0
                self.first_read = True

            @property
            def timeout(self) -> float:
                return self._timeout

            @timeout.setter
            def timeout(self, value: float) -> None:
                self.timeout_set_count += 1
                self._timeout = value

            @property
            def in_waiting(self) -> int:
                return 0 if self.first_read else len(self.data)

            def read(self, size: int) -> bytes:
                result = bytes(self.data[:size])
                del self.data[:size]
                self.first_read = False
                return result

        fake = FakeSerial()
        reader = _BufferedSerialReader(fake, host_clock_ns=lambda: 555)
        line, _first_ns, _complete_ns = reader.readline_with_host_timestamps(
            time.monotonic() + 1.0
        )

        self.assertEqual(line, b"X\n")
        self.assertEqual(fake.timeout_set_count, 0)

    def test_parse_rx_accept_requires_bounded_uint32_and_line_terminator(self) -> None:
        self.assertEqual(parse_rx_accept(b"RX_ACCEPT_RAWREG ccount=4294967295\r\n"),
                         {"ccount": 0xFFFFFFFF})
        for line in (b"RX_ACCEPT_RAWREG ccount=-1\n",
                     b"RX_ACCEPT_RAWREG ccount=4294967296\n",
                     b"RX_ACCEPT_RAWREG ccount=1", b"RX_ACCEPT_RAWREG ccount=x\n"):
            with self.subTest(line=line), self.assertRaises(ValueError):
                parse_rx_accept(line)

    def test_raw_register_capture_rejects_one_output_before_device_validation(self) -> None:
        with tempfile.TemporaryDirectory() as temp, patch(
            "sdr8266.rxwire.validate_candidate"
        ) as validate:
            with self.assertRaisesRegex(RxCaptureAttemptError, "sample count 2..64") as caught:
                capture_rx(
                    "COM24", "Board C", channel=1, sample_count=1, window_k=11,
                    owned_source_label="offline edge validation",
                    output_prefix=Path(temp) / "one-output",
                    capture_raw_registers=True,
                    expected_firmware_version="0.2.0-rawreg",
                    expected_cpu_mhz=160,
                    expected_flash_bytes=4 * 1024 * 1024,
                    expected_firmware_sha256="A" * 64,
                    firmware_readback_provenance=FLASH_PROVENANCE,
                )
            self.assertEqual(caught.exception.stage, "host-validation")
            self.assertIs(caught.exception.capture_started, False)
            validate.assert_not_called()

    def test_capture_rx_raw_registers_command_and_independent_replay(self) -> None:
        raw_i = [((index * 7919) - 200_000) & 0xFFFFFFFF for index in range(64)]
        raw_q = [((100_000 - index * 104729)) & 0xFFFFFFFF for index in range(64)]
        raw_e4 = [((index * 104729) + 17) & 0xFFFFFFFF for index in range(64)]
        modeled = model_register_words(raw_i, raw_q, raw_e4, 11, 1)
        cycles = np.arange(64, dtype=np.uint32) * np.uint32(2240)
        iq_records = np.empty(64, dtype=RX_RECORD_DTYPE)
        iq_records["cycles"] = cycles
        iq_records["i"] = np.asarray([pair[0] for pair in modeled.iq_i16], dtype=np.int16)
        iq_records["q"] = np.asarray([pair[1] for pair in modeled.iq_i16], dtype=np.int16)
        iq_payload = iq_records.tobytes()
        e4_payload = np.asarray(modeled.e4_series_u32, dtype="<u4").tobytes()
        raw_records = np.empty(64, dtype=RAW_REGISTER_RECORD_DTYPE)
        raw_records["i_word"] = raw_i
        raw_records["q_word"] = raw_q
        raw_records["e4_word"] = raw_e4
        raw_bytes = raw_records.tobytes()
        timestamp = int(cycles[0] // 80)
        frames = (
            encode_frame(KIND_IQ_CF32, 0, timestamp, iq_payload),
            encode_frame(KIND_IQ_E4_U32, 1, timestamp, e4_payload),
            encode_frame(KIND_IQ_RAW_REGISTER_U32X3, 2, timestamp, raw_bytes[:42 * 12]),
            encode_frame(KIND_IQ_RAW_REGISTER_U32X3, 3, timestamp, raw_bytes[42 * 12:]),
        )
        begin = (
            f"RX_BEGIN_RAWREG frames=4 sample_count=64 channel=1 k=11 cpu_mhz=160 scale=x64 "
            f"decimation=1 raw_sample_count=64 e4_count=64 "
            f"e4_mean_u32={modeled.e4_raw_mean_u32} e4_min_u32={modeled.e4_raw_min_u32} "
            f"e4_max_u32={modeled.e4_raw_max_u32} e4_series_count=16 e4_series_stride=4 "
            "iq_frames=1 e4_frames=1 rawreg_count=64 rawreg_frames=2 "
            "rawreg_record_bytes=12 rawreg_records_per_frame=42 "
            "rawreg_command_accept_ccount=4294967040 rawreg_first_iq_ccount=0 "
            "rawreg_accept_to_first_iq_cycles=256 "
            "rawreg_admission_heap=20000 pll_offset_units=0\r\n"
        ).encode("ascii")
        info = {
            "type": "hello", "firmware": "sdr8266-rx-iqest", "version": "0.2.1-rawreg",
            "cpu_mhz": 160, "flash_bytes": 4 * 1024 * 1024,
            "iq_estimator_mode": 1, "protocol": 1, "radio": "off", "channel": 0,
            "max_samples": 64, "max_decimation": 16, "heap_free": 20000,
            "raw_register_capture_supported": True, "raw_register_output_limit": 64,
            "raw_register_record_bytes": 12, "raw_register_min_free_heap": 12288,
            "rawreg_accept_ccount_supported": True,
            "rx_gain_capture_profile": "sp8esa-rf0-vga0",
            "rx_gain_supported_profiles": ["sp8esa-rf0-vga0", "agc"],
            "rx_gain_capture_rf": 0, "rx_gain_capture_vga": 0,
            "rx_pll_offset_supported": True, "rx_pll_offset_max_units": 12,
            "chip": "ESP8266EX",
        }

        class FakeSerial:
            def __init__(self) -> None:
                self.lines: list[bytes] = []
                self.binary = bytearray()
                self.commands: list[str] = []
                self.read_sizes: list[int] = []
                self.begin_line = begin
                self.early_ack = False
                self.capture_wire = b"".join(frames) + b"RX_END radio=off\r\n"
                self.hold_rx_end = False
                self.rx_end_pending = bytearray()
                self.interrupt_rx_end = None

            def reset_input_buffer(self) -> None:
                pass

            def write(self, data: bytes) -> int:
                command = data.decode("ascii").strip()
                self.commands.append(command)
                if command == "INFO":
                    self.lines.append(json.dumps(info).encode("ascii") + b"\r\n")
                elif command == "RX PREPARE 1":
                    self.lines.append(
                        b"RX_PREPARED channel=1 window_ms=15000 radio=rx-idle "
                        b"gain_profile=sp8esa-rf0-vga0 rf=0 vga=0 readback=1 "
                        b"pll_offset_units=0\r\n"
                    )
                elif command == "RX ARM OWNED_FIXTURE":
                    self.lines.append(b"RX_ARMED window_ms=15000 fixture_ack=required\r\n")
                elif command == "RX CAPTURE_RAWREG 1 64 11 1":
                    if self.early_ack:
                        capture_wire = self.capture_wire
                        rx_end = b"RX_END radio=off\r\n"
                        if self.hold_rx_end and capture_wire.endswith(rx_end):
                            self.rx_end_pending.extend(rx_end)
                            capture_wire = capture_wire[:-len(rx_end)]
                        self.binary.extend(
                            b"RX_ACCEPT_RAWREG ccount=4294967040\r\n"
                            + self.begin_line + capture_wire
                        )
                    else:
                        self.lines.append(self.begin_line)
                        self.binary.extend(self.capture_wire)
                return len(data)

            def readline(self) -> bytes:
                return self.lines.pop(0) if self.lines else b""

            @property
            def in_waiting(self) -> int:
                return len(self.binary) + (
                    len(self.rx_end_pending) if not self.binary else 0
                )

            def read(self, size: int) -> bytes:
                self.read_sizes.append(size)
                count = min(size, len(self.binary))
                if count:
                    result = bytes(self.binary[:count])
                    del self.binary[:count]
                else:
                    count = min(size, len(self.rx_end_pending))
                    result = bytes(self.rx_end_pending[:count])
                    del self.rx_end_pending[:count]
                    if result and self.interrupt_rx_end is not None:
                        interrupt = self.interrupt_rx_end
                        self.interrupt_rx_end = None
                        interrupt()
                return result

            def __enter__(self):
                return self

            def __exit__(self, *_args) -> None:
                pass

        fake = FakeSerial()

        @contextmanager
        def fake_connect(*_args, **_kwargs):
            yield fake

        build_temp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(build_temp.cleanup)
        build_receipt_path = Path(build_temp.name) / "build.json"
        build_receipt = {
            "schema": "sdr8266-iqest-raw-register-build-v1",
            "result": "PASS", "environment": "rxrawreg160timing", "cpu_mhz": 160,
            "firmware_version": "0.2.1-rawreg",
            "image": {"sha256": "A" * 64, "bytes": 284288},
        }
        build_receipt_path.write_text(json.dumps(build_receipt), encoding="utf-8")

        with tempfile.TemporaryDirectory() as temp:
            flash_path = Path(temp) / "candidate.flash.json"
            flash_receipt = {
                **FLASH_PROVENANCE,
                "firmware_version": "0.2.1-rawreg",
                "image_bytes": 284288,
                "build_receipt_sha256": hashlib.sha256(
                    build_receipt_path.read_bytes()).hexdigest().upper(),
            }
            flash_bytes = (json.dumps(flash_receipt, sort_keys=True, indent=2) + "\n").encode()
            flash_path.write_bytes(flash_bytes)
            flash_provenance = {
                **flash_receipt,
                "flash_receipt_file": flash_path.name,
                "flash_receipt_sha256": hashlib.sha256(flash_bytes).hexdigest().upper(),
                "build_receipt_path": build_receipt_path.relative_to(ROOT).as_posix(),
            }
            prefix = Path(temp) / "rx-raw-registers"
            with patch("sdr8266.rxwire.validate_candidate"), patch(
                "sdr8266.rxwire._connect", side_effect=fake_connect
            ), patch("sdr8266.rxwire.time.perf_counter_ns", return_value=123456789):
                receipt = capture_rx(
                    "COM24", "Board C", channel=1, sample_count=64, window_k=11,
                    owned_source_label="no controlled TX source; raw transform validation",
                    output_prefix=prefix, prepare_receiver=True,
                    capture_raw_registers=True,
                    expected_firmware_version="0.2.1-rawreg",
                    expected_cpu_mhz=160,
                    expected_flash_bytes=4 * 1024 * 1024,
                    expected_firmware_sha256="A" * 64,
                    firmware_readback_provenance=flash_provenance,
                )
            self.assertIn("RX CAPTURE_RAWREG 1 64 11 1", fake.commands)
            self.assertIn("RX PREPARE 1", fake.commands)
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["raw_register_replay"]["result"], "PASS")
            self.assertEqual(
                receipt["measurements"]["capture_begin_received_monotonic_ns"],
                123456789,
            )
            self.assertTrue(receipt["receiver_preparation"]["readback_verified"])
            self.assertEqual(receipt["frame_stats"]["raw_register_bytes_received"], 768)
            replay_path = Path(temp) / "rx-raw-registers.replay.json"
            replay = replay_capture(Path(str(prefix) + ".capture.json"), replay_path)
            self.assertEqual(replay["result"], "PASS")

            # v0.2.2 acknowledges syntax/command acceptance before acquisition;
            # the host callback must run after that line and before RX_BEGIN.
            info.update({"version": "0.2.2-rawreg", "rawreg_accept_ack_supported": True})
            fake.early_ack = True
            fake.begin_line = begin
            build_receipt.update({
                "environment": "rxrawreg160accept",
                "firmware_version": "0.2.2-rawreg",
            })
            build_receipt_path.write_text(json.dumps(build_receipt), encoding="utf-8")
            flash_receipt_v2 = {
                **FLASH_PROVENANCE,
                "firmware_version": "0.2.2-rawreg",
                "image_bytes": 284288,
                "build_receipt_sha256": hashlib.sha256(
                    build_receipt_path.read_bytes()).hexdigest().upper(),
            }
            flash_bytes_v2 = (json.dumps(flash_receipt_v2, sort_keys=True, indent=2)
                              + "\n").encode()
            flash_path.write_bytes(flash_bytes_v2)
            flash_provenance_v2 = {
                **flash_receipt_v2,
                "flash_receipt_file": flash_path.name,
                "flash_receipt_sha256": hashlib.sha256(flash_bytes_v2).hexdigest().upper(),
                "build_receipt_path": build_receipt_path.relative_to(ROOT).as_posix(),
            }
            callback_order: list[bool] = []
            ns_counter = iter(range(1_000_000, 1_000_100))
            v2_prefix = Path(temp) / "rx-raw-registers-v2"
            v2_read_start = len(fake.read_sizes)
            with patch("sdr8266.rxwire.validate_candidate"), patch(
                "sdr8266.rxwire._connect", side_effect=fake_connect
            ), patch("sdr8266.rxwire.time.perf_counter_ns", side_effect=lambda: next(ns_counter)):
                v2_receipt = capture_rx(
                    "COM24", "Board C", channel=1, sample_count=64, window_k=11,
                    owned_source_label="no controlled TX source; early-ACK protocol fixture",
                    output_prefix=v2_prefix, prepare_receiver=True,
                    after_capture_request=lambda: callback_order.append(
                        fake.binary.startswith(b"RX_ACCEPT_RAWREG ccount=")
                    ),
                    capture_raw_registers=True,
                    expected_firmware_version="0.2.2-rawreg",
                    expected_cpu_mhz=160,
                    expected_flash_bytes=4 * 1024 * 1024,
                    expected_firmware_sha256="A" * 64,
                    firmware_readback_provenance=flash_provenance_v2,
                )
            self.assertEqual(callback_order, [True])
            v2_read_sizes = fake.read_sizes[v2_read_start:]
            self.assertLess(len(v2_read_sizes), len(begin))
            self.assertTrue(any(size > 1 for size in v2_read_sizes))
            self.assertEqual(v2_receipt["result"], "PASS")
            self.assertTrue(Path(str(v2_prefix) + ".s26wire").is_file())
            self.assertFalse(Path(str(v2_prefix) + ".partial.s26wire").exists())
            self.assertEqual(v2_receipt["measurements"]["rx_accept_ccount"], 4294967040)
            self.assertEqual(v2_receipt["measurements"]["rx_accept_line"],
                             "RX_ACCEPT_RAWREG ccount=4294967040")
            host_timing = v2_receipt["measurements"]["host_capture_timing"]
            self.assertIsNotNone(host_timing["capture_request_write_api_start_perf_counter_ns"])
            self.assertGreater(
                host_timing["capture_request_write_start_to_accept_line_complete_ns"], 0
            )
            # Both lines may be returned by one bulk host read, in which case
            # their host observation timestamps are equal.
            self.assertGreaterEqual(
                host_timing["accept_line_complete_to_begin_line_complete_ns"], 0
            )
            self.assertEqual(
                v2_receipt["measurements"]["capture_begin_received_monotonic_ns"],
                host_timing["rx_begin_line_complete_perf_counter_ns"],
            )

            # Ctrl+C during the separately received RX_END line must preserve
            # the terminating acknowledgment exactly once and still run RX
            # cleanup before the interrupted capture receipt is written.
            rx_end_prefix = Path(temp) / "rx-raw-registers-interrupted-rx-end"
            expected_rx_end_wire = fake.capture_wire
            fake.hold_rx_end = True
            fake.interrupt_rx_end = lambda: signal.raise_signal(signal.SIGINT)
            with patch("sdr8266.rxwire.validate_candidate"), patch(
                "sdr8266.rxwire._connect", side_effect=fake_connect
            ), patch(
                "sdr8266.rxwire.disarm_rx",
                return_value={"result": "PASS", "sdk_opmode_readback": "off"},
            ) as rx_end_disarm:
                with self.assertRaises(KeyboardInterrupt):
                    capture_rx(
                        "COM24", "Board C", channel=1, sample_count=64, window_k=11,
                        owned_source_label="no controlled TX; RX_END interrupt fixture",
                        output_prefix=rx_end_prefix, prepare_receiver=True,
                        capture_raw_registers=True,
                        expected_firmware_version="0.2.2-rawreg",
                        expected_cpu_mhz=160,
                        expected_flash_bytes=4 * 1024 * 1024,
                        expected_firmware_sha256="A" * 64,
                        firmware_readback_provenance=flash_provenance_v2,
                    )
            rx_end_disarm.assert_called_once_with("COM24")
            rx_end_partial = Path(str(rx_end_prefix) + ".partial.s26wire").read_bytes()
            self.assertEqual(rx_end_partial, expected_rx_end_wire)
            rx_end_attempt = json.loads(
                Path(str(rx_end_prefix) + ".attempt.json").read_text(encoding="utf-8")
            )
            self.assertEqual(rx_end_attempt["partial_wire_bytes"], len(expected_rx_end_wire))
            self.assertEqual(rx_end_attempt["receiver_cleanup"]["result"], "PASS")
            self.assertEqual(rx_end_attempt["interrupted_read_drain"]["result"], "PASS")
            self.assertEqual(
                rx_end_attempt["interrupted_read_drain"]["bytes_drained"],
                len(b"RX_END radio=off\r\n"),
            )
            self.assertEqual(fake.rx_end_pending, bytearray())
            fake.hold_rx_end = False

            # A complete wire is durable before the serial session closes and
            # remains replayable if offline decode is interrupted afterward.
            finalization_prefix = Path(temp) / "rx-raw-registers-interrupted-finalization"
            # The capture's .s26wire format contains binary frames and RX_END;
            # ACK/BEGIN control lines are retained separately in its receipt.
            expected_finalization_wire = fake.capture_wire
            with patch("sdr8266.rxwire.validate_candidate"), patch(
                "sdr8266.rxwire._connect", side_effect=fake_connect
            ), patch(
                "sdr8266.rxwire.decode_iq_estimator_frames",
                side_effect=KeyboardInterrupt(),
            ):
                with self.assertRaises(KeyboardInterrupt):
                    capture_rx(
                        "COM24", "Board C", channel=1, sample_count=64, window_k=11,
                        owned_source_label="no controlled TX; finalization interrupt fixture",
                        output_prefix=finalization_prefix, prepare_receiver=True,
                        capture_raw_registers=True,
                        expected_firmware_version="0.2.2-rawreg",
                        expected_cpu_mhz=160,
                        expected_flash_bytes=4 * 1024 * 1024,
                        expected_firmware_sha256="A" * 64,
                        firmware_readback_provenance=flash_provenance_v2,
                    )
            self.assertEqual(
                Path(str(finalization_prefix) + ".partial.s26wire").read_bytes(),
                expected_finalization_wire,
            )
            finalization_attempt = json.loads(
                Path(str(finalization_prefix) + ".attempt.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(finalization_attempt["stage"], "capture-finalization")
            self.assertEqual(finalization_attempt["partial_wire_bytes"],
                             len(expected_finalization_wire))
            self.assertEqual(finalization_attempt["partial_wire_sha256"],
                             hashlib.sha256(expected_finalization_wire).hexdigest())

            # PREPARE moves the receiver to RX-idle before a capture request is
            # written. A host interrupt in the callback must still DISARM and
            # retain an attempt receipt even though no capture command was sent.
            before_capture_prefix = Path(temp) / "rx-raw-registers-interrupted-after-prepare"
            prior_capture_request_count = fake.commands.count(
                "RX CAPTURE_RAWREG 1 64 11 1"
            )

            # An interrupt after PREPARE consumes its response but before the
            # caller receives it is still an ambiguous armed state. The
            # pre-write flag must cause shutdown and an attempt receipt.
            prepare_read_prefix = Path(temp) / "rx-raw-registers-interrupted-prepare-read"
            base_fake_readline = fake.readline

            def interrupt_after_prepare_response() -> bytes:
                response = base_fake_readline()
                if response.startswith(b"RX_PREPARED "):
                    raise KeyboardInterrupt()
                return response

            with patch("sdr8266.rxwire.validate_candidate"), patch(
                "sdr8266.rxwire._connect", side_effect=fake_connect
            ), patch.object(
                fake, "readline", side_effect=interrupt_after_prepare_response
            ), patch(
                "sdr8266.rxwire.disarm_rx",
                return_value={"result": "PASS", "sdk_opmode_readback": "off"},
            ) as prepare_read_disarm:
                with self.assertRaises(KeyboardInterrupt):
                    capture_rx(
                        "COM24", "Board C", channel=1, sample_count=64, window_k=11,
                        owned_source_label="no controlled TX; prepare response interrupt fixture",
                        output_prefix=prepare_read_prefix, prepare_receiver=True,
                        capture_raw_registers=True,
                        expected_firmware_version="0.2.2-rawreg",
                        expected_cpu_mhz=160,
                        expected_flash_bytes=4 * 1024 * 1024,
                        expected_firmware_sha256="A" * 64,
                        firmware_readback_provenance=flash_provenance_v2,
                    )
            prepare_read_disarm.assert_called_once_with("COM24")
            prepare_read_attempt = json.loads(
                Path(str(prepare_read_prefix) + ".attempt.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertTrue(prepare_read_attempt["receiver_arm_request_attempted"])
            self.assertFalse(prepare_read_attempt["capture_request_write_attempted"])
            self.assertFalse(prepare_read_attempt["capture_started"])
            self.assertEqual(prepare_read_attempt["receiver_cleanup"]["result"], "PASS")
            self.assertEqual(
                fake.commands.count("RX CAPTURE_RAWREG 1 64 11 1"),
                prior_capture_request_count,
            )

            def interrupt_before_capture_request() -> None:
                raise KeyboardInterrupt()

            with patch("sdr8266.rxwire.validate_candidate"), patch(
                "sdr8266.rxwire._connect", side_effect=fake_connect
            ), patch(
                "sdr8266.rxwire.disarm_rx",
                return_value={"result": "PASS", "sdk_opmode_readback": "off"},
            ) as prepare_interrupt_disarm:
                with self.assertRaises(KeyboardInterrupt):
                    capture_rx(
                        "COM24", "Board C", channel=1, sample_count=64, window_k=11,
                        owned_source_label="no controlled TX; post-prepare interrupt fixture",
                        output_prefix=before_capture_prefix, prepare_receiver=True,
                        before_capture=interrupt_before_capture_request,
                        capture_raw_registers=True,
                        expected_firmware_version="0.2.2-rawreg",
                        expected_cpu_mhz=160,
                        expected_flash_bytes=4 * 1024 * 1024,
                        expected_firmware_sha256="A" * 64,
                        firmware_readback_provenance=flash_provenance_v2,
                    )
            prepare_interrupt_disarm.assert_called_once_with("COM24")
            prepare_interrupt_attempt = json.loads(
                Path(str(before_capture_prefix) + ".attempt.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertTrue(prepare_interrupt_attempt["receiver_arm_request_attempted"])
            self.assertFalse(prepare_interrupt_attempt["capture_request_write_attempted"])
            self.assertFalse(prepare_interrupt_attempt["capture_started"])
            self.assertEqual(
                prepare_interrupt_attempt["receiver_cleanup"]["result"], "PASS"
            )
            self.assertEqual(
                fake.commands.count("RX CAPTURE_RAWREG 1 64 11 1"),
                prior_capture_request_count,
            )

            # A second Ctrl+C during DISARM cannot displace the original
            # interrupt before its failure receipt is committed.
            double_interrupt_prefix = Path(temp) / "rx-raw-registers-double-interrupt-cleanup"
            with patch("sdr8266.rxwire.validate_candidate"), patch(
                "sdr8266.rxwire._connect", side_effect=fake_connect
            ), patch(
                "sdr8266.rxwire.disarm_rx", side_effect=KeyboardInterrupt()
            ) as double_interrupt_disarm:
                with self.assertRaises(KeyboardInterrupt):
                    capture_rx(
                        "COM24", "Board C", channel=1, sample_count=64, window_k=11,
                        owned_source_label="no controlled TX; double interrupt fixture",
                        output_prefix=double_interrupt_prefix, prepare_receiver=True,
                        before_capture=interrupt_before_capture_request,
                        capture_raw_registers=True,
                        expected_firmware_version="0.2.2-rawreg",
                        expected_cpu_mhz=160,
                        expected_flash_bytes=4 * 1024 * 1024,
                        expected_firmware_sha256="A" * 64,
                        firmware_readback_provenance=flash_provenance_v2,
                    )
            double_interrupt_disarm.assert_called_once_with("COM24")
            double_interrupt_attempt = json.loads(
                Path(str(double_interrupt_prefix) + ".attempt.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertTrue(double_interrupt_attempt["receiver_arm_request_attempted"])
            self.assertEqual(double_interrupt_attempt["receiver_cleanup"]["result"], "FAIL")
            self.assertIn(
                "second KeyboardInterrupt",
                double_interrupt_attempt["receiver_cleanup"]["error"],
            )

            # Ctrl+C inside the buffered transfer must retain bytes consumed
            # from the reader's private queue as well as bytes still waiting in
            # the serial driver before capture_rx closes the handle.
            interrupted_prefix = Path(temp) / "rx-raw-registers-interrupted"
            interrupted_wire = bytes(range(256)) * 6
            normal_v2_wire = fake.capture_wire
            fake.binary.clear()
            fake.capture_wire = interrupted_wire
            original_fake_read = fake.read
            serial_read_calls = 0

            def interrupt_second_serial_read(size: int) -> bytes:
                nonlocal serial_read_calls
                serial_read_calls += 1
                if serial_read_calls == 2:
                    raise KeyboardInterrupt()
                return original_fake_read(size)

            with patch("sdr8266.rxwire.validate_candidate"), patch(
                "sdr8266.rxwire._connect", side_effect=fake_connect
            ), patch.object(fake, "read", side_effect=interrupt_second_serial_read), patch(
                "sdr8266.rxwire.disarm_rx",
                return_value={"result": "PASS", "sdk_opmode_readback": "off"},
            ) as interrupt_disarm:
                with self.assertRaises(KeyboardInterrupt):
                    capture_rx(
                        "COM24", "Board C", channel=1, sample_count=64, window_k=11,
                        owned_source_label="no controlled TX; interrupted buffered-reader fixture",
                        output_prefix=interrupted_prefix, prepare_receiver=True,
                        capture_raw_registers=True,
                        expected_firmware_version="0.2.2-rawreg",
                        expected_cpu_mhz=160,
                        expected_flash_bytes=4 * 1024 * 1024,
                        expected_firmware_sha256="A" * 64,
                        firmware_readback_provenance=flash_provenance_v2,
                    )
            interrupt_disarm.assert_called_once_with("COM24")
            retained_wire_path = Path(str(interrupted_prefix) + ".partial.s26wire")
            retained_wire = retained_wire_path.read_bytes()
            self.assertEqual(retained_wire, interrupted_wire)
            interrupted_attempt = json.loads(
                Path(str(interrupted_prefix) + ".attempt.json").read_text(encoding="utf-8")
            )
            self.assertEqual(interrupted_attempt["result"], "INCONCLUSIVE")
            self.assertEqual(interrupted_attempt["error"],
                             "KeyboardInterrupt during raw capture transfer")
            self.assertEqual(interrupted_attempt["partial_wire_bytes"], len(interrupted_wire))
            self.assertEqual(interrupted_attempt["partial_wire_sha256"],
                             hashlib.sha256(interrupted_wire).hexdigest())
            self.assertEqual(interrupted_attempt["interrupted_read_drain"]["result"], "PASS")
            self.assertEqual(interrupted_attempt["interrupted_read_drain"]["bytes_drained"],
                             len(interrupted_wire))
            self.assertFalse(fake.binary)
            fake.capture_wire = normal_v2_wire
            fake.binary.clear()

            # Inject Ctrl+C after the retained read has returned to its
            # caller but before the caller can assign the returned bytes.
            # The reader-owned pending span must still be recoverable.
            boundary_prefix = Path(temp) / "rx-raw-registers-interrupted-return"
            boundary_wire = bytes(range(256)) * 3
            fake.capture_wire = boundary_wire
            base_read_capture = _BufferedSerialReader.read_capture
            boundary_interrupt_fired = False

            def interrupt_after_read_capture(reader, size: int) -> bytes:
                nonlocal boundary_interrupt_fired
                data = base_read_capture(reader, size)
                if data and not boundary_interrupt_fired:
                    boundary_interrupt_fired = True
                    raise KeyboardInterrupt()
                return data

            with patch("sdr8266.rxwire.validate_candidate"), patch(
                "sdr8266.rxwire._connect", side_effect=fake_connect
            ), patch.object(
                _BufferedSerialReader, "read_capture", autospec=True,
                side_effect=interrupt_after_read_capture,
            ), patch(
                "sdr8266.rxwire.disarm_rx",
                return_value={"result": "PASS", "sdk_opmode_readback": "off"},
            ) as boundary_disarm:
                with self.assertRaises(KeyboardInterrupt):
                    capture_rx(
                        "COM24", "Board C", channel=1, sample_count=64, window_k=11,
                        owned_source_label="no controlled TX; caller-boundary interrupt fixture",
                        output_prefix=boundary_prefix, prepare_receiver=True,
                        capture_raw_registers=True,
                        expected_firmware_version="0.2.2-rawreg",
                        expected_cpu_mhz=160,
                        expected_flash_bytes=4 * 1024 * 1024,
                        expected_firmware_sha256="A" * 64,
                        firmware_readback_provenance=flash_provenance_v2,
                    )
            boundary_disarm.assert_called_once_with("COM24")
            self.assertTrue(boundary_interrupt_fired)
            self.assertEqual(
                Path(str(boundary_prefix) + ".partial.s26wire").read_bytes(),
                boundary_wire,
            )
            boundary_attempt = json.loads(
                Path(str(boundary_prefix) + ".attempt.json").read_text(encoding="utf-8")
            )
            self.assertEqual(boundary_attempt["partial_wire_bytes"], len(boundary_wire))
            self.assertEqual(boundary_attempt["interrupted_read_drain"]["result"], "PASS")
            fake.capture_wire = normal_v2_wire
            fake.binary.clear()

            # An interrupt before the caller accepts RX_ACCEPT must retain the
            # pending control line and all bytes already buffered behind it.
            line_interrupt_prefix = Path(temp) / "rx-raw-registers-interrupted-accept-line"
            fake.capture_wire = normal_v2_wire
            prior_capture_commands = fake.commands.count("RX CAPTURE_RAWREG 1 64 11 1")
            base_readline = _BufferedSerialReader.readline_with_host_timestamps
            line_interrupt_fired = False

            def interrupt_after_retained_line(
                    reader, deadline: float, max_bytes: int = 512,
                    retain_until_ack: bool = False):
                nonlocal line_interrupt_fired
                result = base_readline(
                    reader, deadline, max_bytes, retain_until_ack=retain_until_ack
                )
                if result[0] and not line_interrupt_fired:
                    line_interrupt_fired = True
                    raise KeyboardInterrupt()
                return result

            with patch("sdr8266.rxwire.validate_candidate"), patch(
                "sdr8266.rxwire._connect", side_effect=fake_connect
            ), patch.object(
                _BufferedSerialReader, "readline_with_host_timestamps", autospec=True,
                side_effect=interrupt_after_retained_line,
            ), patch(
                "sdr8266.rxwire.disarm_rx",
                return_value={"result": "PASS", "sdk_opmode_readback": "off"},
            ) as line_interrupt_disarm:
                with self.assertRaises(KeyboardInterrupt):
                    capture_rx(
                        "COM24", "Board C", channel=1, sample_count=64, window_k=11,
                        owned_source_label="no controlled TX; accept-line interrupt fixture",
                        output_prefix=line_interrupt_prefix, prepare_receiver=True,
                        capture_raw_registers=True,
                        expected_firmware_version="0.2.2-rawreg",
                        expected_cpu_mhz=160,
                        expected_flash_bytes=4 * 1024 * 1024,
                        expected_firmware_sha256="A" * 64,
                        firmware_readback_provenance=flash_provenance_v2,
                    )
            line_interrupt_disarm.assert_called_once_with("COM24")
            self.assertTrue(line_interrupt_fired)
            expected_line_stream = (
                b"RX_ACCEPT_RAWREG ccount=4294967040\r\n"
                + fake.begin_line + normal_v2_wire
            )
            line_partial = Path(str(line_interrupt_prefix) + ".partial.s26wire").read_bytes()
            self.assertEqual(line_partial, expected_line_stream)
            line_attempt = json.loads(
                Path(str(line_interrupt_prefix) + ".attempt.json").read_text(encoding="utf-8")
            )
            self.assertEqual(line_attempt["partial_wire_bytes"], len(expected_line_stream))
            self.assertEqual(line_attempt["interrupted_read_drain"]["result"], "PASS")
            self.assertEqual(fake.commands.count("RX CAPTURE_RAWREG 1 64 11 1"),
                             prior_capture_commands + 1)
            fake.capture_wire = normal_v2_wire
            fake.binary.clear()

            # An unobserved ACK leaves acceptance unknown. Preserve the attempted
            # request and verify the explicit receiver DISARM recovery path.
            unknown_prefix = Path(temp) / "rx-raw-registers-ack-unknown"
            with patch("sdr8266.rxwire.validate_candidate"), patch(
                "sdr8266.rxwire._connect", side_effect=fake_connect
            ), patch("sdr8266.rxwire._readline_with_host_timestamps",
                     return_value=(b"", None, None)), patch(
                "sdr8266.rxwire.disarm_rx",
                return_value={"result": "PASS", "sdk_opmode_readback": "off"},
            ) as disarm:
                with self.assertRaisesRegex(RxCaptureAttemptError, "did not begin"):
                    capture_rx(
                        "COM24", "Board C", channel=1, sample_count=64, window_k=11,
                        owned_source_label="no controlled TX source; missing ACK fixture",
                        output_prefix=unknown_prefix, prepare_receiver=True,
                        capture_raw_registers=True,
                        expected_firmware_version="0.2.2-rawreg",
                        expected_cpu_mhz=160,
                        expected_flash_bytes=4 * 1024 * 1024,
                        expected_firmware_sha256="A" * 64,
                        firmware_readback_provenance=flash_provenance_v2,
                    )
            disarm.assert_called_once_with("COM24")
            unknown_attempt = json.loads(
                Path(str(unknown_prefix) + ".attempt.json").read_text(encoding="utf-8")
            )
            self.assertTrue(unknown_attempt["capture_request_write_attempted"])
            self.assertEqual(unknown_attempt["capture_acceptance_state"], "unknown")
            self.assertFalse(unknown_attempt["rx_begin_received"])
            self.assertEqual(unknown_attempt["receiver_cleanup"]["result"], "PASS")
            fake.binary.clear()

            late_prefix = Path(temp) / "rx-raw-registers-ack-late"
            ns_counter = iter((10_000_000, 10_000_001))
            late_ack = b"RX_ACCEPT_RAWREG ccount=4294967040\r\n"
            with patch("sdr8266.rxwire.validate_candidate"), patch(
                "sdr8266.rxwire._connect", side_effect=fake_connect
            ), patch("sdr8266.rxwire.time.perf_counter_ns", side_effect=lambda: next(ns_counter)), patch(
                "sdr8266.rxwire._readline_with_host_timestamps",
                return_value=(late_ack, 250_000_000, 250_000_001),
            ), patch(
                "sdr8266.rxwire.disarm_rx",
                return_value={"result": "PASS", "sdk_opmode_readback": "off"},
            ) as disarm:
                with self.assertRaisesRegex(RxCaptureAttemptError, "200 ms host receipt gate"):
                    capture_rx(
                        "COM24", "Board C", channel=1, sample_count=64, window_k=11,
                        owned_source_label="no controlled TX source; late ACK fixture",
                        output_prefix=late_prefix, prepare_receiver=True,
                        capture_raw_registers=True,
                        expected_firmware_version="0.2.2-rawreg",
                        expected_cpu_mhz=160,
                        expected_flash_bytes=4 * 1024 * 1024,
                        expected_firmware_sha256="A" * 64,
                        firmware_readback_provenance=flash_provenance_v2,
                    )
            disarm.assert_called_once_with("COM24")
            late_attempt = json.loads(
                Path(str(late_prefix) + ".attempt.json").read_text(encoding="utf-8")
            )
            self.assertFalse(late_attempt["host_capture_timing"]["acceptance_deadline_passed"])
            self.assertEqual(late_attempt["capture_acceptance_state"], "accepted")
            self.assertFalse(late_attempt["rx_begin_received"])
            fake.binary.clear()

            # A disagreement between the early and post-acquisition CCOUNTs is
            # a protocol failure and invokes the existing DISARM/off verifier.
            fake.begin_line = begin.replace(
                b"rawreg_command_accept_ccount=4294967040",
                b"rawreg_command_accept_ccount=4294967041",
            ).replace(
                b"rawreg_accept_to_first_iq_cycles=256",
                b"rawreg_accept_to_first_iq_cycles=255",
            )
            mismatch_prefix = Path(temp) / "rx-raw-registers-ack-mismatch"
            ns_counter = iter(range(2_000_000, 2_000_100))
            with patch("sdr8266.rxwire.validate_candidate"), patch(
                "sdr8266.rxwire._connect", side_effect=fake_connect
            ), patch("sdr8266.rxwire.time.perf_counter_ns", side_effect=lambda: next(ns_counter)), patch(
                "sdr8266.rxwire.disarm_rx",
                return_value={"result": "PASS", "sdk_opmode_readback": "off"},
            ) as disarm:
                with self.assertRaisesRegex(RxCaptureAttemptError, "does not match"):
                    capture_rx(
                        "COM24", "Board C", channel=1, sample_count=64, window_k=11,
                        owned_source_label="no controlled TX source; mismatched ACK fixture",
                        output_prefix=mismatch_prefix, prepare_receiver=True,
                        capture_raw_registers=True,
                        expected_firmware_version="0.2.2-rawreg",
                        expected_cpu_mhz=160,
                        expected_flash_bytes=4 * 1024 * 1024,
                        expected_firmware_sha256="A" * 64,
                        firmware_readback_provenance=flash_provenance_v2,
                    )
            disarm.assert_called_once_with("COM24")
            mismatch_attempt = json.loads(
                Path(str(mismatch_prefix) + ".attempt.json").read_text(encoding="utf-8")
            )
            self.assertEqual(mismatch_attempt["receiver_cleanup"]["result"], "PASS")
            self.assertEqual(mismatch_attempt["rx_accept_line"],
                             "RX_ACCEPT_RAWREG ccount=4294967040")

            # The remaining mismatch/incomplete fixtures intentionally cover
            # the older 0.2.1 protocol without an early ACK.
            info.update({"version": "0.2.1-rawreg"})
            info.pop("rawreg_accept_ack_supported", None)
            fake.early_ack = False
            fake.begin_line = begin
            fake.binary.clear()
            build_receipt.update({
                "environment": "rxrawreg160timing",
                "firmware_version": "0.2.1-rawreg",
            })
            build_receipt_path.write_text(json.dumps(build_receipt), encoding="utf-8")
            flash_path.write_bytes(flash_bytes)

            decoded = FrameParser()
            decoded_frames = decoded.feed(b"".join(frames))
            bad_iq = bytearray(decoded_frames[0].payload)
            cycle, i_code, q_code = struct.unpack_from("<Ihh", bad_iq, 0)
            struct.pack_into("<Ihh", bad_iq, 0, cycle, i_code ^ 1, q_code)
            decoded_frames[0] = Frame(
                decoded_frames[0].kind, decoded_frames[0].sequence,
                decoded_frames[0].device_us, bytes(bad_iq),
            )
            bad_wire = b"".join(encode_frame(
                frame.kind, frame.sequence, frame.device_us, frame.payload
            ) for frame in decoded_frames) + b"RX_END radio=off\r\n"
            fake.capture_wire = bad_wire
            bad_prefix = Path(temp) / "rx-raw-registers-mismatch"
            with patch("sdr8266.rxwire.validate_candidate"), patch(
                "sdr8266.rxwire._connect", side_effect=fake_connect
            ):
                bad_receipt = capture_rx(
                    "COM24", "Board C", channel=1, sample_count=64, window_k=11,
                    owned_source_label="no controlled TX; transform mismatch fixture",
                    output_prefix=bad_prefix, prepare_receiver=True,
                    capture_raw_registers=True,
                    expected_firmware_version="0.2.1-rawreg",
                    expected_cpu_mhz=160,
                    expected_flash_bytes=4 * 1024 * 1024,
                    expected_firmware_sha256="A" * 64,
                    firmware_readback_provenance=flash_provenance,
                )
            self.assertEqual(bad_receipt["result"], "FAIL")
            self.assertEqual(bad_receipt["acquisition_integrity"], "PASS")
            self.assertTrue(Path(str(bad_prefix) + ".s26wire").is_file())
            self.assertTrue(Path(str(bad_prefix) + ".capture.json").is_file())
            bad_replay = replay_capture(
                Path(str(bad_prefix) + ".capture.json"),
                Path(temp) / "rx-raw-registers-mismatch.replay.json",
            )
            self.assertEqual(bad_replay["result"], "FAIL")

            fake.capture_wire = b"".join(frames[:-1])
            incomplete_prefix = Path(temp) / "rx-raw-registers-incomplete"
            with patch("sdr8266.rxwire.validate_candidate"), patch(
                "sdr8266.rxwire._connect", side_effect=fake_connect
            ):
                with self.assertRaisesRegex(RxCaptureAttemptError, "RX transfer incomplete"):
                    capture_rx(
                        "COM24", "Board C", channel=1, sample_count=64, window_k=11,
                        owned_source_label="no controlled TX; incomplete transport fixture",
                        output_prefix=incomplete_prefix, timeout_s=0.01,
                        prepare_receiver=True, capture_raw_registers=True,
                        expected_firmware_version="0.2.1-rawreg",
                        expected_cpu_mhz=160,
                        expected_flash_bytes=4 * 1024 * 1024,
                        expected_firmware_sha256="A" * 64,
                        firmware_readback_provenance=flash_provenance,
                    )
            attempt = json.loads(Path(str(incomplete_prefix) + ".attempt.json").read_text())
            self.assertEqual(attempt["result"], "INCONCLUSIVE")
            self.assertEqual(attempt["rx_begin_line"], begin.decode("ascii").strip())
            self.assertEqual(attempt["device_info"]["version"], "0.2.1-rawreg")
            self.assertTrue(attempt["receiver_preparation"]["readback_verified"])
            self.assertFalse(attempt["terminal_acknowledgment_received"])

    def test_raw_register_capture_preflight_rejects_bad_capability_heap_and_record_size(self) -> None:
        base_info = {
            "type": "hello", "firmware": "sdr8266-rx-iqest", "version": "0.2.0-rawreg",
            "protocol": 1, "radio": "off", "channel": 0, "max_samples": 64,
            "cpu_mhz": 160, "flash_bytes": 4 * 1024 * 1024,
            "max_decimation": 16, "iq_estimator_mode": 1, "heap_free": 16_000,
            "raw_register_capture_supported": True, "raw_register_output_limit": 64,
            "raw_register_record_bytes": 12, "raw_register_min_free_heap": 12_288,
            "rx_gain_capture_profile": "sp8esa-rf0-vga0",
            "rx_gain_supported_profiles": ["sp8esa-rf0-vga0", "agc"],
            "rx_pll_offset_supported": True, "rx_pll_offset_max_units": 12,
            "chip": "ESP8266EX",
        }
        invalid_fields = (
            ("unsupported", "raw_register_capture_supported", False, "does not advertise"),
            ("low-heap", "heap_free", 12_287, "free heap is below"),
            ("wrong-record-size", "raw_register_record_bytes", 8, "record size"),
        )

        class FakeSerial:
            def __init__(self, info: dict[str, object]) -> None:
                self.info = info
                self.lines: list[bytes] = []
                self.commands: list[str] = []

            def reset_input_buffer(self) -> None:
                pass

            def write(self, data: bytes) -> int:
                command = data.decode("ascii").strip()
                self.commands.append(command)
                if command == "INFO":
                    self.lines.append(json.dumps(self.info).encode("ascii") + b"\r\n")
                return len(data)

            def readline(self) -> bytes:
                return self.lines.pop(0) if self.lines else b""

            def __enter__(self):
                return self

            def __exit__(self, *_args) -> None:
                pass

        for label, field, value, error_text in invalid_fields:
            with self.subTest(label=label), tempfile.TemporaryDirectory() as temp:
                info = dict(base_info)
                info[field] = value
                fake = FakeSerial(info)

                @contextmanager
                def fake_connect(*_args, **_kwargs):
                    yield fake

                with patch("sdr8266.rxwire.validate_candidate"), patch(
                    "sdr8266.rxwire._connect", side_effect=fake_connect
                ):
                    with self.assertRaisesRegex(RxCaptureAttemptError, error_text) as caught:
                        capture_rx(
                            "COM24", "Board C", channel=1, sample_count=64,
                            window_k=11, decimation=16,
                            owned_source_label="no controlled TX; ambient RF unclassified",
                            output_prefix=Path(temp) / "rejected",
                            prepare_receiver=True, capture_raw_registers=True,
                            expected_firmware_version="0.2.0-rawreg",
                            expected_cpu_mhz=160,
                            expected_flash_bytes=4 * 1024 * 1024,
                            expected_firmware_sha256="A" * 64,
                            firmware_readback_provenance=FLASH_PROVENANCE,
                        )
                self.assertEqual(caught.exception.stage, "device-identity")
                self.assertIs(caught.exception.capture_started, False)
                self.assertEqual(fake.commands, ["INFO"])

    def test_prepare_acknowledgment_verifies_fixed_gain_and_legacy_mode(self) -> None:
        firmware = {
            "rx_gain_capture_profile": "sp8esa-rf0-vga0",
            "rx_gain_capture_rf": 0,
            "rx_gain_capture_vga": 0,
        }
        response = (
            "RX_PREPARED channel=1 window_ms=15000 radio=rx-idle "
            "gain_profile=sp8esa-rf0-vga0 rf=0 vga=0 readback=1"
        )
        parsed = parse_rx_prepared(response, 1, firmware)
        self.assertEqual(parsed["gain_profile"], "sp8esa-rf0-vga0")
        self.assertTrue(parsed["readback_verified"])
        self.assertIsNone(parsed["pll_offset_units"])
        offset_firmware = {
            **firmware,
            "rx_pll_offset_supported": True,
            "rx_pll_offset_max_units": 12,
        }
        offset_response = response + " pll_offset_units=-4"
        self.assertEqual(
            parse_rx_prepared(offset_response, 1, offset_firmware, pll_offset_units=-4)[
                "pll_offset_units"
            ],
            -4,
        )
        with self.assertRaisesRegex(ValueError, "was not verified"):
            parse_rx_prepared(offset_response, 1, offset_firmware, pll_offset_units=4)
        with self.assertRaisesRegex(ValueError, "does not report fractional-PLL"):
            parse_rx_prepared(response, 1, firmware, pll_offset_units=4)
        with self.assertRaisesRegex(ValueError, "not verified"):
            parse_rx_prepared(response.replace("readback=1", "readback=0"), 1, firmware)
        agc_firmware = {
            **firmware,
            "rx_gain_supported_profiles": ["agc", "sp8esa-rf0-vga0"],
        }
        agc_response = (
            "RX_PREPARED channel=1 window_ms=15000 radio=rx-idle "
            "gain_profile=agc gain_state=agc readback=1"
        )
        self.assertEqual(
            parse_rx_prepared(agc_response, 1, agc_firmware, requested_profile="agc"),
            {"gain_profile": "agc", "gain_state": "agc", "readback_verified": True,
             "pll_offset_units": None},
        )
        with self.assertRaisesRegex(ValueError, "AGC profile was not verified"):
            parse_rx_prepared(
                agc_response.replace("gain_state=agc", "gain_state=fixed"),
                1, agc_firmware, requested_profile="agc",
            )
        with self.assertRaisesRegex(ValueError, "does not report support"):
            parse_rx_prepared(agc_response, 1, firmware, requested_profile="agc")
        self.assertEqual(
            parse_rx_prepared(
                "RX_PREPARED channel=1 window_ms=15000 radio=rx-idle", 1, {},
            ),
            {"gain_profile": "not-reported", "readback_verified": False,
             "pll_offset_units": None},
        )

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

    def make_paired_e4_frames(self, cycles: np.ndarray, i: np.ndarray, q: np.ndarray,
                              e4: np.ndarray, stride: int = 4) -> list[Frame]:
        records = np.empty(cycles.size, dtype=RX_RECORD_DTYPE)
        records["cycles"] = cycles
        records["i"] = i
        records["q"] = q
        frames: list[Frame] = []
        for block, start in enumerate(range(0, len(records), 64)):
            iq_block = records[start:start + 64]
            e4_block = e4[start:start + 64:stride].astype("<u4")
            timestamp = int(iq_block[0]["cycles"] // 80)
            parser = FrameParser()
            frames.extend(parser.feed(encode_frame(
                KIND_IQ_CF32, block * 2, timestamp, iq_block.tobytes())))
            parser = FrameParser()
            frames.extend(parser.feed(encode_frame(
                KIND_IQ_E4_U32, block * 2 + 1, timestamp, e4_block.tobytes())))
        return frames

    def make_paired_moment_frames(self, cycles: np.ndarray, i: np.ndarray, q: np.ndarray,
                                  e4: np.ndarray, moments: np.ndarray,
                                  stride: int = 4, moment_stride: int = 8) -> list[Frame]:
        records = np.empty(cycles.size, dtype=RX_RECORD_DTYPE)
        records["cycles"] = cycles
        records["i"] = i
        records["q"] = q
        frames: list[Frame] = []
        for block, start in enumerate(range(0, len(records), 64)):
            iq_block = records[start:start + 64]
            e4_block = e4[start // stride:(start + len(iq_block) + stride - 1) // stride]
            moment_block = moments[
                start // moment_stride:(start + len(iq_block) + moment_stride - 1) // moment_stride
            ]
            timestamp = int(iq_block[0]["cycles"] // 80)
            sequence = block * 3
            frames.extend(FrameParser().feed(encode_frame(
                KIND_IQ_CF32, sequence, timestamp, iq_block.tobytes())))
            frames.extend(FrameParser().feed(encode_frame(
                KIND_IQ_E4_U32, sequence + 1, timestamp,
                np.asarray(e4_block, dtype="<u4").tobytes())))
            frames.extend(FrameParser().feed(encode_frame(
                KIND_IQ_MOMENT_U32X4, sequence + 2, timestamp,
                np.asarray(moment_block, dtype=IQ_MOMENT_RECORD_DTYPE).tobytes())))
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

    def test_decodes_stride_four_e4_series_paired_with_iq_frames(self) -> None:
        cycles = (np.arange(130, dtype=np.uint64) * 2240).astype(np.uint32)
        i = np.arange(130, dtype=np.int16)
        q = (-i).astype(np.int16)
        e4 = np.arange(130, dtype=np.uint32) * 7
        frames = self.make_paired_e4_frames(cycles, i, q, e4)
        decoded_iq, decoded_cycles, metrics = decode_iq_estimator_frames(
            frames, cpu_mhz=80.0, expected_samples=130)
        decoded_e4 = decode_e4_energy_frames(
            frames, expected_samples=33, sample_stride=4)

        self.assertEqual(decoded_iq.size, 130)
        np.testing.assert_array_equal(decoded_cycles, cycles)
        np.testing.assert_array_equal(decoded_e4, e4[::4])
        self.assertEqual(metrics["sample_count"], 130)

    def test_e4_pair_rejects_sequence_or_timestamp_mismatch(self) -> None:
        cycles = np.arange(64, dtype=np.uint64).astype(np.uint32) * 2240
        i = np.zeros(64, dtype=np.int16)
        q = np.zeros(64, dtype=np.int16)
        e4 = np.arange(64, dtype=np.uint32)
        frames = self.make_paired_e4_frames(cycles, i, q, e4)
        bad_sequence = [frames[0], Frame(KIND_IQ_E4_U32, 4, frames[1].device_us, frames[1].payload)]
        with self.assertRaisesRegex(ValueError, "sequence pairing"):
            decode_e4_energy_frames(bad_sequence, sample_stride=4)
        bad_timestamp = [frames[0], Frame(KIND_IQ_E4_U32, 1, frames[1].device_us + 1, frames[1].payload)]
        with self.assertRaisesRegex(ValueError, "timestamps"):
            decode_e4_energy_frames(bad_timestamp, sample_stride=4)

    def test_decodes_raw_rx_iq_moment_snapshots_and_rejects_bad_pairing(self) -> None:
        cycles = np.arange(64, dtype=np.uint64).astype(np.uint32) * 35840
        i = np.arange(64, dtype=np.int16) - 20
        q = np.arange(64, dtype=np.int16) + 11
        e4 = np.arange(16, dtype=np.uint32) * 13 + 5
        moments = np.zeros(8, dtype=IQ_MOMENT_RECORD_DTYPE)
        for word_index, field in enumerate(IQ_MOMENT_RECORD_DTYPE.names or ()):
            moments[field] = np.arange(8, dtype=np.uint32) + 1000 * (word_index + 1)
        frames = self.make_paired_moment_frames(cycles, i, q, e4, moments)

        decoded = decode_rx_iq_moment_frames(frames, expected_samples=8, sample_stride=8)

        self.assertIsNotNone(decoded)
        np.testing.assert_array_equal(decoded, moments)
        self.assertEqual(
            decode_e4_energy_frames(frames, expected_samples=16, sample_stride=4).size, 16)
        bad_sequence = [frames[0], frames[1], Frame(
            KIND_IQ_MOMENT_U32X4, 9, frames[2].device_us, frames[2].payload)]
        with self.assertRaisesRegex(ValueError, "sequence pairing"):
            decode_rx_iq_moment_frames(bad_sequence, sample_stride=8)
        bad_timestamp = [frames[0], frames[1], Frame(
            KIND_IQ_MOMENT_U32X4, 2, frames[2].device_us + 1, frames[2].payload)]
        with self.assertRaisesRegex(ValueError, "timestamps"):
            decode_rx_iq_moment_frames(bad_timestamp, sample_stride=8)
        with self.assertRaisesRegex(ValueError, "expected 7"):
            decode_rx_iq_moment_frames(frames, expected_samples=7, sample_stride=8)

    def test_rx_begin_parses_raw_moment_series_and_validates_counts(self) -> None:
        parsed = parse_rx_begin(
            b"RX_BEGIN frames=3 sample_count=64 channel=1 k=10 cpu_mhz=80 scale=x64 "
            b"decimation=16 raw_sample_count=1024 e4_count=1024 e4_mean_u32=100 "
            b"e4_min_u32=10 e4_max_u32=190 e4_series_count=16 e4_series_stride=4 "
            b"iq_frames=1 e4_frames=1 moment_series_count=8 "
            b"moment_series_stride=8 moment_frames=1 pll_offset_units=0\r\n"
        )
        self.assertTrue(parsed["moment_series_available"])
        self.assertEqual(parsed["moment_series_count"], 8)
        self.assertEqual(parsed["moment_frames"], 1)
        with self.assertRaisesRegex(ValueError, "moment series counts"):
            parse_rx_begin(
                b"RX_BEGIN frames=3 sample_count=64 channel=1 k=10 cpu_mhz=80 scale=x64 "
                b"decimation=16 raw_sample_count=1024 e4_count=1024 e4_mean_u32=100 "
                b"e4_min_u32=10 e4_max_u32=190 e4_series_count=16 e4_series_stride=4 "
                b"iq_frames=1 e4_frames=1 moment_series_count=7 "
                b"moment_series_stride=8 moment_frames=1\r\n"
            )

    def test_capture_rx_writes_uninterpreted_moment_sidecar(self) -> None:
        cycles = (np.arange(64, dtype=np.uint64) * (16 * 2240)).astype(np.uint32)
        i = np.arange(64, dtype=np.int16) - 12
        q = np.full(64, 3, dtype=np.int16)
        records = np.empty(64, dtype=RX_RECORD_DTYPE)
        records["cycles"] = cycles
        records["i"] = i
        records["q"] = q
        e4 = np.arange(16, dtype=np.uint32) * 17 + 3
        moments = np.zeros(8, dtype=IQ_MOMENT_RECORD_DTYPE)
        for word_index, field in enumerate(IQ_MOMENT_RECORD_DTYPE.names or ()):
            moments[field] = np.arange(8, dtype=np.uint32) + 0x1000 * (word_index + 1)
        timestamp = int(cycles[0] // 80)
        frames = (
            encode_frame(KIND_IQ_CF32, 0, timestamp, records.tobytes()),
            encode_frame(KIND_IQ_E4_U32, 1, timestamp, e4.astype("<u4").tobytes()),
            encode_frame(KIND_IQ_MOMENT_U32X4, 2, timestamp, moments.tobytes()),
        )
        begin = (
            b"RX_BEGIN frames=3 sample_count=64 channel=1 k=10 cpu_mhz=80 scale=x64 "
            b"decimation=16 raw_sample_count=1024 e4_count=1024 e4_mean_u32=100 "
            b"e4_min_u32=3 e4_max_u32=274 e4_series_count=16 e4_series_stride=4 "
            b"iq_frames=1 e4_frames=1 moment_series_count=8 "
            b"moment_series_stride=8 moment_frames=1 pll_offset_units=0\r\n"
        )
        info = {
            "type": "hello", "firmware": "sdr8266-rx-iqest", "version": "0.1.12",
            "iq_estimator_mode": 1,
            "protocol": 1, "radio": "off", "channel": 0, "max_samples": 4096,
            "max_decimation": 16, "max_rx_iq_moment_samples": 2048,
            "rx_gain_capture_profile": "sp8esa-rf0-vga0",
            "rx_gain_supported_profiles": ["agc", "sp8esa-rf0-vga0"],
            "rx_gain_capture_rf": 0, "rx_gain_capture_vga": 0,
            "rx_iq_moment_registers_supported": True,
            "rx_pll_offset_supported": True, "rx_pll_offset_max_units": 12,
            "record_format": "iq-est-i16-iq-v1+e4-u32-stride4-paired-frame-v1",
            "chip": "ESP8266EX",
        }

        class FakeSerial:
            def __init__(self) -> None:
                self.lines: list[bytes] = []
                self.binary = bytearray()
                self.commands: list[str] = []

            def reset_input_buffer(self) -> None:
                pass

            def write(self, data: bytes) -> int:
                command = data.decode("ascii").strip()
                self.commands.append(command)
                if command == "INFO":
                    self.lines.append(json.dumps(info).encode() + b"\r\n")
                elif command == "RX PREPARE 1":
                    self.lines.append(
                        b"RX_PREPARED channel=1 window_ms=15000 radio=rx-idle "
                        b"gain_profile=sp8esa-rf0-vga0 rf=0 vga=0 readback=1 "
                        b"pll_offset_units=0\r\n"
                    )
                elif command == "RX CAPTURE_MOMENTS_DECIMATED 1 64 10 16":
                    self.lines.append(begin)
                    self.binary.extend(b"".join(frames) + b"RX_END radio=off\r\n")
                return len(data)

            def readline(self) -> bytes:
                return self.lines.pop(0) if self.lines else b""

            @property
            def in_waiting(self) -> int:
                return len(self.binary)

            def read(self, size: int) -> bytes:
                count = min(size, len(self.binary))
                result = bytes(self.binary[:count])
                del self.binary[:count]
                return result

            def __enter__(self):
                return self

            def __exit__(self, *_args) -> None:
                pass

        fake = FakeSerial()

        @contextmanager
        def fake_connect(*_args, **_kwargs):
            yield fake

        with tempfile.TemporaryDirectory() as temp:
            prefix = Path(temp) / "rx-moments"
            with patch("sdr8266.rxwire.validate_candidate"), patch(
                "sdr8266.rxwire._connect", side_effect=fake_connect
            ):
                receipt = capture_rx(
                    "COM21", "Board A", channel=1, sample_count=64, window_k=10,
                    owned_source_label="synthetic integration fixture",
                    output_prefix=prefix, prepare_receiver=True, decimation=16,
                    capture_moments=True,
                )
            self.assertIn("RX CAPTURE_MOMENTS_DECIMATED 1 64 10 16", fake.commands)
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["iq_estimator_mode"], 1)
            self.assertEqual(receipt["firmware"]["iq_estimator_mode"], 1)
            cf32_meta_path = Path(str(prefix) + ".cf32.json")
            cf32_meta_raw = cf32_meta_path.read_bytes()
            self.assertNotIn(b"\r\n", cf32_meta_raw)
            self.assertEqual(hashlib.sha256(cf32_meta_raw).hexdigest(),
                             receipt["metadata_sha256"])
            cf32_sidecar = json.loads(cf32_meta_raw)
            self.assertEqual(cf32_sidecar["iq_estimator_mode"], 1)
            self.assertEqual(receipt["frame_stats"]["rx_iq_moment_valid"], 1)
            raw_path = Path(str(prefix) + ".rxmom4u32")
            np.testing.assert_array_equal(
                np.fromfile(raw_path, dtype=IQ_MOMENT_RECORD_DTYPE), moments)
            sidecar = json.loads(Path(str(prefix) + ".rxmom4u32.json").read_text())
            moments_meta_raw = Path(str(prefix) + ".rxmom4u32.json").read_bytes()
            self.assertNotIn(b"\r\n", moments_meta_raw)
            self.assertEqual(hashlib.sha256(moments_meta_raw).hexdigest(),
                             receipt["rx_iq_moment_register_series"]["metadata_sha256"])
            self.assertFalse(sidecar["field_semantics_verified"])
            self.assertEqual(sidecar["register_addresses"], [
                "0x60000580", "0x60000584", "0x60000588", "0x6000058C"])
            self.assertEqual(sidecar["raw_sha256"],
                             receipt["rx_iq_moment_register_series"]["raw_sha256"])
            capture_meta_raw = Path(str(prefix) + ".capture.json").read_bytes()
            self.assertNotIn(b"\r\n", capture_meta_raw)

    def test_capture_rx_writes_verified_e4_sidecar_for_paired_frames(self) -> None:
        cycles = np.arange(64, dtype=np.uint64).astype(np.uint32) * 2240
        i = np.arange(64, dtype=np.int16) - 32
        q = np.full(64, -7, dtype=np.int16)
        e4 = np.arange(64, dtype=np.uint32) * 11
        records = np.empty(64, dtype=RX_RECORD_DTYPE)
        records["cycles"] = cycles
        records["i"] = i
        records["q"] = q
        timestamp = int(cycles[0] // 80)
        payloads = (
            encode_frame(KIND_IQ_CF32, 0, timestamp, records.tobytes()),
            encode_frame(KIND_IQ_E4_U32, 1, timestamp, e4[::4].astype("<u4").tobytes()),
        )
        begin = (
            b"RX_BEGIN frames=2 sample_count=64 channel=13 k=12 cpu_mhz=80 scale=x64 "
            b"e4_count=64 e4_mean_u32=346 e4_min_u32=0 e4_max_u32=693 "
            b"e4_series_count=16 e4_series_stride=4 iq_frames=1 e4_frames=1\r\n"
        )
        info = {
            "type": "hello", "firmware": "sdr8266-rx-iqest", "version": "0.1.4",
            "protocol": 1, "radio": "off", "channel": 0, "max_samples": 4096,
            "record_format": "iq-est-i16-iq-v1+e4-u32-stride4-paired-frame-v1",
            "chip": "ESP8266EX",
        }

        class FakeSerial:
            def __init__(self) -> None:
                self.lines: list[bytes] = []
                self.binary = bytearray()

            def reset_input_buffer(self) -> None:
                pass

            def write(self, data: bytes) -> int:
                command = data.decode("ascii").strip()
                if command == "INFO":
                    self.lines.append(json.dumps(info).encode("utf-8") + b"\r\n")
                elif command == "RX PREPARE 13":
                    self.lines.append(b"RX_PREPARED channel=13 window_ms=15000 radio=rx-idle\r\n")
                elif command.startswith("RX CAPTURE "):
                    self.lines.append(begin)
                    self.binary.extend(b"".join(payloads) + b"RX_END radio=off\r\n")
                return len(data)

            def readline(self) -> bytes:
                return self.lines.pop(0) if self.lines else b""

            @property
            def in_waiting(self) -> int:
                return len(self.binary)

            def read(self, size: int) -> bytes:
                count = min(size, len(self.binary))
                result = bytes(self.binary[:count])
                del self.binary[:count]
                return result

            def __enter__(self):
                return self

            def __exit__(self, *_args) -> None:
                pass

        fake = FakeSerial()

        @contextmanager
        def fake_connect(*_args, **_kwargs):
            yield fake

        with tempfile.TemporaryDirectory() as temp:
            prefix = Path(temp) / "rx-e4-capture"
            with patch("sdr8266.rxwire.validate_candidate"), patch(
                "sdr8266.rxwire._connect", side_effect=fake_connect
            ):
                receipt = capture_rx(
                    "COM21", "Board A", channel=13, sample_count=64, window_k=12,
                    owned_source_label="owned fixture integration test",
                    output_prefix=prefix, prepare_receiver=True,
                )
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["frame_stats"]["iq_valid"], 1)
            self.assertEqual(receipt["frame_stats"]["e4_valid"], 1)
            np.testing.assert_array_equal(
                np.fromfile(str(prefix) + ".e4u32", dtype="<u4"), e4[::4])
            e4_meta = json.loads(Path(str(prefix) + ".e4u32.json").read_text())
            self.assertEqual(e4_meta["sample_count"], 16)
            self.assertEqual(e4_meta["iq_sample_stride"], 4)
            self.assertEqual(e4_meta["raw_sha256"], receipt["e4_series"]["raw_sha256"])

    def test_capture_rx_lowif_requests_mode_and_writes_relative_iq_receipt(self) -> None:
        cycles = (np.arange(64, dtype=np.uint64) * 80000).astype(np.uint32)
        records = np.empty(64, dtype=RX_RECORD_DTYPE)
        records["cycles"] = cycles
        records["i"] = np.arange(64, dtype=np.int16) - 32
        records["q"] = np.full(64, 9, dtype=np.int16)
        e4 = np.arange(64, dtype=np.uint32) * 11
        timestamp = int(cycles[0] // 80)
        payloads = (
            encode_frame(KIND_IQ_CF32, 0, timestamp, records.tobytes()),
            encode_frame(KIND_IQ_E4_U32, 1, timestamp, e4[::4].astype("<u4").tobytes()),
        )
        begin = (
            b"RX_BEGIN_LOWIF frames=2 sample_count=64 channel=1 "
            b"if_requested_hz=100000 if_realized_hz=99609 pll_offset_units=-102 "
            b"decimation=15 cpu_mhz=80 scale=relative-i16 e4_count=64 "
            b"e4_mean_u32=346 e4_min_u32=0 e4_max_u32=693 "
            b"e4_series_count=16 e4_series_stride=4 iq_frames=1 e4_frames=1\r\n"
        )
        info = {
            "type": "hello", "firmware": "sdr8266-rx-iqest", "version": "0.1.13",
            "protocol": 1, "radio": "off", "channel": 0, "chip": "ESP8266EX",
            "max_samples": 4096,
            "max_decimation": 16, "low_if_capture_supported": True,
            "low_if_window_k": 5, "low_if_offset_max_units": 410,
            "low_if_decimation_range": [4, 512],
            "rx_pll_offset_supported": True, "rx_pll_offset_max_units": 12,
            "rx_pll_offset_unit_hz": 976.5625,
            "rx_gain_capture_profile": "sp8esa-rf0-vga0",
            "rx_gain_capture_rf": 0, "rx_gain_capture_vga": 0,
            "rx_gain_supported_profiles": ["agc", "sp8esa-rf0-vga0"],
            "iq_estimator_mode": 1,
        }

        class FakeSerial:
            def __init__(self) -> None:
                self.lines: list[bytes] = []
                self.binary = bytearray()
                self.commands: list[str] = []

            def reset_input_buffer(self) -> None:
                pass

            def write(self, data: bytes) -> int:
                command = data.decode("ascii").strip()
                self.commands.append(command)
                if command == "INFO":
                    self.lines.append(json.dumps(info).encode("utf-8") + b"\r\n")
                elif command == "RX PREPARE 1":
                    self.lines.append(
                        b"RX_PREPARED channel=1 window_ms=15000 radio=rx-idle "
                        b"gain_profile=sp8esa-rf0-vga0 rf=0 vga=0 readback=1 "
                        b"pll_offset_units=0\r\n"
                    )
                elif command == "RX CAPTURE_LOWIF 1 64 100000 15":
                    self.lines.append(begin)
                    self.binary.extend(b"".join(payloads) + b"RX_END radio=off\r\n")
                return len(data)

            def readline(self) -> bytes:
                return self.lines.pop(0) if self.lines else b""

            @property
            def in_waiting(self) -> int:
                return len(self.binary)

            def read(self, size: int) -> bytes:
                count = min(size, len(self.binary))
                result = bytes(self.binary[:count])
                del self.binary[:count]
                return result

            def __enter__(self):
                return self

            def __exit__(self, *_args) -> None:
                pass

        fake = FakeSerial()

        @contextmanager
        def fake_connect(*_args, **_kwargs):
            yield fake

        with tempfile.TemporaryDirectory() as temp:
            prefix = Path(temp) / "rx-lowif"
            with patch("sdr8266.rxwire.validate_candidate"), patch(
                "sdr8266.rxwire._connect", side_effect=fake_connect
            ):
                receipt = capture_rx(
                    "COM21", "Board A", channel=1, sample_count=64, window_k=5,
                    owned_source_label="synthetic low-IF integration fixture",
                    output_prefix=prefix, prepare_receiver=True, decimation=1,
                    low_if_hz=100000, low_if_decimation=15,
                )
            self.assertIn("RX CAPTURE_LOWIF 1 64 100000 15", fake.commands)
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["window_k"], 5)
            self.assertEqual(receipt["requested_pll_offset_units"], -102)
            self.assertEqual(receipt["low_if"]["realized_if_hz_from_pll_step"], 99609)
            capture_meta = json.loads(Path(str(prefix) + ".cf32.json").read_text())
            self.assertEqual(capture_meta["capture_mode"], "physical-rx-finite-lowif-iq-est")
            self.assertEqual(capture_meta["estimator_code_scale"].split(";")[0],
                             "signed relative i16 CIC output")
            np.testing.assert_array_equal(
                np.fromfile(str(prefix) + ".e4u32", dtype="<u4"), e4[::4])

    def test_decimated_capture_requests_the_bounded_device_mode_and_records_raw_count(self) -> None:
        cycles = (np.arange(64, dtype=np.uint64) * (16 * 2240)).astype(np.uint32)
        i = np.arange(64, dtype=np.int16) - 32
        q = np.full(64, 9, dtype=np.int16)
        e4 = np.arange(16, dtype=np.uint32) * 17 + 3
        records = np.empty(64, dtype=RX_RECORD_DTYPE)
        records["cycles"] = cycles
        records["i"] = i
        records["q"] = q
        timestamp = int(cycles[0] // 80)
        payloads = (
            encode_frame(KIND_IQ_CF32, 0, timestamp, records.tobytes()),
            encode_frame(KIND_IQ_E4_U32, 1, timestamp, e4.astype("<u4").tobytes()),
        )
        begin = (
            b"RX_BEGIN frames=2 sample_count=64 channel=1 k=10 cpu_mhz=80 scale=x64 "
            b"decimation=16 raw_sample_count=1024 e4_count=1024 e4_mean_u32=140 "
            b"e4_min_u32=3 e4_max_u32=275 e4_series_count=16 e4_series_stride=4 "
            b"iq_frames=1 e4_frames=1"
        )
        info = {
            "type": "hello", "firmware": "sdr8266-rx-iqest", "version": "0.1.10",
            "protocol": 1, "radio": "off", "channel": 0, "max_samples": 4096,
            "max_decimation": 16,
            "rx_pll_offset_supported": True, "rx_pll_offset_max_units": 12,
            "rx_pll_offset_unit_hz": 976.5625,
            "rx_gain_capture_profile": "sp8esa-rf0-vga0",
            "rx_gain_supported_profiles": ["agc", "sp8esa-rf0-vga0"],
            "rx_gain_capture_rf": 0, "rx_gain_capture_vga": 0,
            "rx_gain_state": "agc", "rx_gain_restore_ok": True,
            "record_format": "iq-est-i16-iq-v1+e4-u32-stride4-paired-frame-v1",
            "chip": "ESP8266EX",
        }

        class FakeSerial:
            def __init__(self) -> None:
                self.lines: list[bytes] = []
                self.binary = bytearray()
                self.commands: list[str] = []

            def reset_input_buffer(self) -> None:
                pass

            def write(self, data: bytes) -> int:
                command = data.decode("ascii").strip()
                self.commands.append(command)
                if command == "INFO":
                    self.lines.append(json.dumps(info).encode("utf-8") + b"\r\n")
                elif command == "RX PREPARE 1 sp8esa-rf0-vga0 4":
                    self.lines.append(
                        b"RX_PREPARED channel=1 window_ms=15000 radio=rx-idle "
                        b"gain_profile=sp8esa-rf0-vga0 rf=0 vga=0 readback=1 pll_offset_units=4\r\n"
                    )
                elif command == "RX PREPARE 1 agc":
                    self.lines.append(
                        b"RX_PREPARED channel=1 window_ms=15000 radio=rx-idle "
                        b"gain_profile=agc gain_state=agc readback=1 pll_offset_units=0\r\n"
                    )
                elif command.startswith("RX CAPTURE_DECIMATED 1 64 10 16"):
                    offset = int(command.rsplit(" ", 1)[1]) if command.count(" ") == 6 else 0
                    self.lines.append(begin + f" pll_offset_units={offset}\r\n".encode("ascii"))
                    self.binary.extend(b"".join(payloads) + b"RX_END radio=off\r\n")
                return len(data)

            def readline(self) -> bytes:
                return self.lines.pop(0) if self.lines else b""

            @property
            def in_waiting(self) -> int:
                return len(self.binary)

            def read(self, size: int) -> bytes:
                count = min(size, len(self.binary))
                result = bytes(self.binary[:count])
                del self.binary[:count]
                return result

            def __enter__(self):
                return self

            def __exit__(self, *_args) -> None:
                pass

        fake = FakeSerial()

        @contextmanager
        def fake_connect(*_args, **_kwargs):
            yield fake

        with tempfile.TemporaryDirectory() as temp:
            prefix = Path(temp) / "rx-decimated"
            callback_state = []
            with patch("sdr8266.rxwire.validate_candidate"), patch(
                "sdr8266.rxwire._connect", side_effect=fake_connect
            ):
                receipt = capture_rx(
                    "COM21", "Board A", channel=1, sample_count=64, window_k=10,
                    owned_source_label="synthetic integration fixture",
                    output_prefix=prefix, prepare_receiver=True, decimation=16,
                    pll_offset_units=4,
                    before_capture=lambda: callback_state.append(
                        (fake.commands[-1], fake.in_waiting)
                    ),
                )
            self.assertIn("RX PREPARE 1 sp8esa-rf0-vga0 4", fake.commands)
            self.assertIn("RX CAPTURE_DECIMATED 1 64 10 16 4", fake.commands)
            self.assertEqual(callback_state[0][0], "RX PREPARE 1 sp8esa-rf0-vga0 4")
            self.assertEqual(callback_state[0][1], 0)
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["firmware"]["version"], "0.1.10")
            self.assertEqual(receipt["requested_pll_offset_units"], 4)
            self.assertEqual(receipt["reported_pll_offset_units"], 4)
            self.assertEqual(receipt["receiver_preparation"], {
                "gain_profile": "sp8esa-rf0-vga0", "rf_gain_code": 0,
                "vga_gain_code": 0, "readback_verified": True,
                "pll_offset_units": 4,
            })
            self.assertEqual(receipt["sample_decimation"], 16)
            self.assertEqual(receipt["raw_acquisition_sample_count"], 1024)
            self.assertAlmostEqual(receipt["measurements"]["sample_rate_hz_observed_median"],
                                   80_000_000 / (16 * 2240))
            sidecar = json.loads(Path(str(prefix) + ".e4u32.json").read_text())
            self.assertEqual(sidecar["raw_acquisition_sample_count"], 1024)
            self.assertEqual(sidecar["requested_pll_offset_units"], 4)
            self.assertEqual(sidecar["raw_register_reads_represented_by_series"], 1024)
            self.assertIn("mean of 16 raw E4", sidecar["series_value_processing"])

            agc_prefix = Path(temp) / "rx-decimated-agc"
            post_request_state = []
            with patch("sdr8266.rxwire.validate_candidate"), patch(
                "sdr8266.rxwire._connect", side_effect=fake_connect
            ):
                agc_receipt = capture_rx(
                    "COM21", "Board A", channel=1, sample_count=64, window_k=10,
                    owned_source_label="synthetic integration fixture",
                    output_prefix=agc_prefix, prepare_receiver=True, decimation=16,
                    gain_profile="agc",
                    after_capture_request=lambda: post_request_state.append(fake.commands[-1]),
                )
            self.assertTrue(post_request_state[0].startswith("RX CAPTURE_DECIMATED 1 64 10 16"))
            self.assertIn("RX PREPARE 1 agc", fake.commands)
            self.assertEqual(agc_receipt["result"], "PASS")
            self.assertEqual(agc_receipt["receiver_gain_profile_requested"], "agc")
            self.assertTrue(agc_receipt["receiver_prepared_before_capture"])
            self.assertEqual(agc_receipt["receiver_preparation"], {
                "gain_profile": "agc", "gain_state": "agc", "readback_verified": True,
                "pll_offset_units": 0,
            })

    def test_decimated_rx_begin_requires_matching_raw_iq_and_e4_counts(self) -> None:
        parsed = parse_rx_begin(
            b"RX_BEGIN frames=4 sample_count=128 channel=1 k=10 cpu_mhz=80 scale=x64 "
            b"decimation=4 raw_sample_count=512 e4_count=512 e4_mean_u32=100 "
            b"e4_min_u32=10 e4_max_u32=190 e4_series_count=32 e4_series_stride=4 "
            b"iq_frames=2 e4_frames=2\r\n"
        )
        self.assertEqual(parsed["decimation"], 4)
        self.assertEqual(parsed["raw_sample_count"], 512)
        self.assertEqual(parsed["e4_metrics"]["e4_count"], 512)
        self.assertIn("mean of 4 raw E4", parsed["e4_metrics"]["series_value_processing"])

        with self.assertRaisesRegex(ValueError, "decimation fields"):
            parse_rx_begin(
                b"RX_BEGIN frames=4 sample_count=128 channel=1 k=10 cpu_mhz=80 scale=x64 "
                b"decimation=4 raw_sample_count=511 e4_count=512 e4_mean_u32=100 "
                b"e4_min_u32=10 e4_max_u32=190 e4_series_count=32 e4_series_stride=4 "
                b"iq_frames=2 e4_frames=2\r\n"
            )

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

    def test_agc_profile_request_fails_before_radio_start_on_legacy_firmware(self) -> None:
        info = {
            "type": "hello", "firmware": "sdr8266-rx-iqest", "version": "0.1.8",
            "protocol": 1, "radio": "off", "max_samples": 4096,
            "rx_gain_capture_profile": "sp8esa-rf0-vga0", "chip": "ESP8266EX",
        }

        class FakeSerial:
            def __init__(self) -> None:
                self.lines: list[bytes] = []
                self.commands: list[str] = []

            def reset_input_buffer(self) -> None:
                pass

            def write(self, data: bytes) -> int:
                command = data.decode("ascii").strip()
                self.commands.append(command)
                if command == "INFO":
                    self.lines.append(json.dumps(info).encode("utf-8") + b"\r\n")
                return len(data)

            def readline(self) -> bytes:
                return self.lines.pop(0) if self.lines else b""

            def __enter__(self):
                return self

            def __exit__(self, *_args) -> None:
                pass

        fake = FakeSerial()

        @contextmanager
        def fake_connect(*_args, **_kwargs):
            yield fake

        with tempfile.TemporaryDirectory() as temp, patch(
            "sdr8266.rxwire.validate_candidate"
        ), patch("sdr8266.rxwire._connect", side_effect=fake_connect):
            with self.assertRaises(RxCaptureAttemptError) as caught:
                capture_rx(
                    "COM21", "Board A", channel=1, sample_count=64, window_k=10,
                    owned_source_label="owned fixture", output_prefix=Path(temp) / "agc-unsupported",
                    gain_profile="agc",
                )
        self.assertEqual(caught.exception.stage, "device-identity")
        self.assertIs(caught.exception.capture_started, False)
        self.assertEqual(fake.commands, ["INFO"])

    def test_existing_artifact_for_dotted_prefix_is_rejected_before_device_validation(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            prefix = Path(temp) / "receiver.rx-0.1.3"
            append_suffix(prefix, ".cf32").write_bytes(b"preserve")
            with patch("sdr8266.rxwire.validate_candidate") as validate:
                with self.assertRaises(RxCaptureAttemptError) as caught:
                    capture_rx(
                        "COM21", "Board A", channel=13, sample_count=64,
                        window_k=8, owned_source_label="owned test source",
                        output_prefix=prefix,
                    )
            self.assertEqual(caught.exception.stage, "artifact-preflight")
            self.assertIs(caught.exception.capture_started, False)
            validate.assert_not_called()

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

    def test_rx_end_line_with_terminator_split_from_final_binary_read(self) -> None:
        class SplitTerminator:
            def readline(self):
                return b"\n"

        wire = bytearray(b"S26B-binary-frame\r\nRX_END radio=off")
        verified, line = _read_rx_end(SplitTerminator(), wire)
        self.assertTrue(verified)
        self.assertEqual(line, "RX_END radio=off")
        self.assertTrue(wire.endswith(b"RX_END radio=off\n"))

    def test_rx_begin_parses_raw_e4_aggregate_and_rejects_inconsistent_counts(self) -> None:
        parsed = parse_rx_begin(
            b"RX_BEGIN frames=64 sample_count=4096 channel=13 k=12 cpu_mhz=80 scale=x64 "
            b"e4_count=4096 e4_mean_u32=200 e4_min_u32=10 e4_max_u32=500\r\n"
        )
        self.assertEqual(parsed["channel"], 13)
        self.assertEqual(parsed["e4_metrics"]["e4_mean_raw_u32"], 200)
        self.assertIn("not established", parsed["e4_metrics"]["e4_scale"])
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            parse_rx_begin(
                b"RX_BEGIN frames=64 sample_count=4096 channel=13 k=12 cpu_mhz=80 scale=x64 "
                b"e4_count=4095 e4_mean_u32=200 e4_min_u32=10 e4_max_u32=500\r\n"
            )

    def test_lowif_header_reports_realized_pll_if_and_validates_series(self) -> None:
        parsed = parse_rx_lowif_begin(
            b"RX_BEGIN_LOWIF frames=4 sample_count=128 channel=1 "
            b"if_requested_hz=100000 if_realized_hz=99609 pll_offset_units=-102 "
            b"decimation=256 cpu_mhz=80 scale=relative-i16 e4_count=128 "
            b"e4_mean_u32=100 e4_min_u32=1 e4_max_u32=200 "
            b"e4_series_count=32 e4_series_stride=4 iq_frames=2 e4_frames=2\r\n"
        )
        self.assertEqual(parsed["window_k"], 5)
        self.assertEqual(parsed["low_if_requested_hz"], 100000)
        self.assertEqual(parsed["low_if_realized_hz"], 99609)
        self.assertEqual(parsed["low_if_cic_decimation"], 256)
        self.assertEqual(parsed["low_if_raw_estimator_calls"], 32769)
        self.assertEqual(parsed["e4_metrics"]["series_value_processing"],
                         "single raw E4 register read at each CIC output")
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            parse_rx_lowif_begin(
                b"RX_BEGIN_LOWIF frames=4 sample_count=128 channel=1 "
                b"if_requested_hz=100000 if_realized_hz=99609 pll_offset_units=-102 "
                b"decimation=256 cpu_mhz=80 scale=relative-i16 e4_count=128 "
                b"e4_mean_u32=100 e4_min_u32=1 e4_max_u32=200 "
                b"e4_series_count=31 e4_series_stride=4 iq_frames=2 e4_frames=2\r\n"
            )

    def test_rx_begin_parses_stride_four_e4_frame_series(self) -> None:
        parsed = parse_rx_begin(
            b"RX_BEGIN frames=128 sample_count=4096 channel=13 k=12 cpu_mhz=80 scale=x64 "
            b"e4_count=4096 e4_mean_u32=200 e4_min_u32=10 e4_max_u32=500 "
            b"e4_series_count=1024 e4_series_stride=4 iq_frames=64 e4_frames=64 "
            b"pll_offset_units=-4\r\n"
        )
        self.assertEqual(parsed["frames"], 128)
        self.assertEqual(parsed["iq_frames"], 64)
        self.assertEqual(parsed["e4_frames"], 64)
        self.assertEqual(parsed["e4_series_count"], 1024)
        self.assertEqual(parsed["e4_series_stride"], 4)
        self.assertEqual(parsed["pll_offset_units"], -4)
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            parse_rx_begin(
                b"RX_BEGIN frames=128 sample_count=4096 channel=13 k=12 cpu_mhz=80 scale=x64 "
                b"e4_count=4096 e4_mean_u32=200 e4_min_u32=10 e4_max_u32=500 "
                b"e4_series_count=1024 e4_series_stride=3 iq_frames=64 e4_frames=64\r\n"
            )

    def test_rx_begin_keeps_legacy_capture_format(self) -> None:
        parsed = parse_rx_begin(
            b"RX_BEGIN frames=16 sample_count=1024 channel=13 k=12 cpu_mhz=80 scale=x64\r\n"
        )
        self.assertIsNone(parsed["e4_metrics"])
        self.assertIsNone(parsed["pll_offset_units"])
        self.assertEqual(parsed["records_per_frame"], 64)


if __name__ == "__main__":
    unittest.main()
