from __future__ import annotations

import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.serial_byte_capture import (  # noqa: E402
    BufferedSerialReader,
    capture_serial_line,
)


class FakeClock:
    def __init__(self) -> None:
        self.now_ns = 10_000_000_000

    def __call__(self) -> int:
        return self.now_ns

    def advance(self, duration_ns: int) -> None:
        self.now_ns += duration_ns


class ScriptedSerial:
    """Serial fake with (bytes, delay_ns) reads; None delay uses timeout."""

    def __init__(self, clock: FakeClock, steps: list[tuple[bytes, int | None]],
                 timeout: float | None = 0.25) -> None:
        self.clock = clock
        self.steps = list(steps)
        self.timeout = timeout
        self.timeout_history: list[float | None] = []
        self.read_sizes: list[int] = []
        self.pending = bytearray()

    def read(self, size: int) -> bytes:
        self.read_sizes.append(size)
        self.timeout_history.append(self.timeout)
        if self.pending:
            data = bytes(self.pending[:size])
            del self.pending[:size]
            return data
        if self.steps:
            payload, delay_ns = self.steps.pop(0)
            if delay_ns is None:
                delay_ns = int((self.timeout or 0.0) * 1_000_000_000)
            self.clock.advance(delay_ns)
            data = payload[:size]
            self.pending.extend(payload[size:])
            return data
        self.clock.advance(int((self.timeout or 0.0) * 1_000_000_000))
        return b""


class BurstSerial(ScriptedSerial):
    """Adapter fake that violates read(size)'s size to exercise suffix safety."""

    def read(self, size: int) -> bytes:
        self.read_sizes.append(size)
        self.timeout_history.append(self.timeout)
        payload, delay_ns = self.steps.pop(0)
        self.clock.advance(delay_ns or 0)
        return payload


class AvailableSerial:
    def __init__(self, payload: bytes, timeout: float | None = 0.25) -> None:
        self.payload = bytearray(payload)
        self.timeout = timeout
        self.read_sizes: list[int] = []

    @property
    def in_waiting(self) -> int:
        return len(self.payload)

    def read(self, size: int) -> bytes:
        self.read_sizes.append(size)
        result = bytes(self.payload[:size])
        del self.payload[:size]
        return result


class ErrorAvailableSerial(AvailableSerial):
    def read(self, size: int) -> bytes:
        self.read_sizes.append(size)
        raise OSError("synthetic available-read error")


def _steps(data: bytes, delay_ns: int = 10_000) -> list[tuple[bytes, int | None]]:
    return [(bytes([value]), delay_ns) for value in data]


class SerialByteCaptureTests(unittest.TestCase):
    def test_lf_line_keeps_exact_bytes_and_read_timing(self) -> None:
        clock = FakeClock()
        ser = ScriptedSerial(clock, _steps(b"TX_ARMED center_mhz=2412\n"))

        result = capture_serial_line(ser, timeout_s=1.0, monotonic_ns=clock)

        self.assertEqual(result.data, b"TX_ARMED center_mhz=2412\n")
        self.assertEqual(result.terminator, "LF")
        self.assertEqual(result.completion_reason, "terminator")
        self.assertTrue(result.complete_line)
        self.assertFalse(result.empty_read_observed)
        self.assertEqual(len(result.chunks), len(result.data))
        self.assertTrue(all(chunk.requested_bytes == 1 for chunk in result.chunks))
        self.assertTrue(all(chunk.complete_monotonic_ns >= chunk.start_monotonic_ns
                            for chunk in result.chunks))
        self.assertEqual(ser.timeout, 0.25)
        self.assertEqual(result.to_dict()["raw_bytes_hex"], result.data.hex().upper())

    def test_crlf_fragmented_across_reads_is_classified_exactly(self) -> None:
        clock = FakeClock()
        ser = ScriptedSerial(clock, _steps(b"OK\r\n"))

        result = capture_serial_line(ser, timeout_s=0.5, monotonic_ns=clock)

        self.assertEqual(result.data, b"OK\r\n")
        self.assertEqual(result.terminator, "CRLF")
        self.assertEqual(result.completion_reason, "terminator")
        self.assertEqual(len(result.chunks), 4)

    def test_partial_response_is_preserved_when_port_read_times_out(self) -> None:
        clock = FakeClock()
        ser = ScriptedSerial(clock, _steps(b"TX_ARMED channel=1 center_mhz=24") +
                             [(b"", None)], timeout=0.25)

        result = capture_serial_line(ser, timeout_s=1.0, monotonic_ns=clock)

        self.assertEqual(result.data, b"TX_ARMED channel=1 center_mhz=24")
        self.assertIsNone(result.terminator)
        self.assertEqual(result.completion_reason, "empty-read")
        self.assertTrue(result.empty_read_observed)
        self.assertLess(result.empty_read_monotonic_ns or 0,
                        result.deadline_monotonic_ns)
        self.assertEqual(ser.timeout, 0.25)
        self.assertTrue(all(timeout is not None and timeout <= 0.25
                            for timeout in ser.timeout_history))

    def test_empty_read_at_total_deadline_is_distinguished(self) -> None:
        clock = FakeClock()
        ser = ScriptedSerial(clock, [(b"", None)], timeout=None)

        result = capture_serial_line(ser, timeout_s=0.1, monotonic_ns=clock)

        self.assertEqual(result.completion_reason, "deadline")
        self.assertTrue(result.empty_read_observed)
        self.assertEqual(result.empty_read_monotonic_ns,
                         result.deadline_monotonic_ns)
        self.assertIsNone(ser.timeout)

    def test_empty_response_records_empty_read(self) -> None:
        clock = FakeClock()
        ser = ScriptedSerial(clock, [(b"", 5_000_000)], timeout=0.25)

        result = capture_serial_line(ser, timeout_s=1.0, monotonic_ns=clock)

        self.assertEqual(result.data, b"")
        self.assertEqual(result.completion_reason, "empty-read")
        self.assertTrue(result.empty_read_observed)
        self.assertEqual(len(result.chunks), 1)
        self.assertEqual(result.chunks[0].data, b"")

    def test_maximum_length_stops_without_consuming_more_bytes(self) -> None:
        clock = FakeClock()
        ser = ScriptedSerial(clock, _steps(b"abcdef\n"))

        result = capture_serial_line(ser, timeout_s=1.0, max_bytes=4,
                                     monotonic_ns=clock)

        self.assertEqual(result.data, b"abcd")
        self.assertIsNone(result.terminator)
        self.assertEqual(result.completion_reason, "max-bytes")
        self.assertEqual(len(result.data), 4)
        self.assertEqual(len(ser.read_sizes), 4)
        self.assertEqual(ser.pending, bytearray())
        self.assertEqual(len(ser.steps), 3)

    def test_bare_cr_terminator_is_reported_after_empty_read(self) -> None:
        clock = FakeClock()
        ser = ScriptedSerial(clock, _steps(b"ACK\r") + [(b"", None)])

        result = capture_serial_line(ser, timeout_s=1.0, monotonic_ns=clock)

        self.assertEqual(result.data, b"ACK\r")
        self.assertEqual(result.terminator, "CR")
        self.assertEqual(result.completion_reason, "terminator")
        self.assertTrue(result.empty_read_observed)

    def test_unexpected_suffix_after_bare_cr_is_retained_separately(self) -> None:
        clock = FakeClock()
        ser = BurstSerial(clock, [(b"ACK\rX", 10_000)])

        result = capture_serial_line(ser, timeout_s=1.0, monotonic_ns=clock)

        self.assertEqual(result.data, b"ACK\r")
        self.assertEqual(result.trailing_bytes, b"X")
        self.assertEqual(result.terminator, "CR")
        self.assertEqual(result.completion_reason, "terminator")

    def test_unexpected_suffix_after_crlf_is_retained_separately(self) -> None:
        clock = FakeClock()
        ser = BurstSerial(clock, [(b"ACK\r\nNEXT", 10_000)])

        result = capture_serial_line(ser, timeout_s=1.0, monotonic_ns=clock)

        self.assertEqual(result.data, b"ACK\r\n")
        self.assertEqual(result.trailing_bytes, b"NEXT")
        self.assertEqual(result.terminator, "CRLF")
        self.assertEqual(result.completion_reason, "terminator")

    def test_available_bytes_are_read_as_one_bounded_chunk(self) -> None:
        clock = FakeClock()
        ser = AvailableSerial(b"ACK\r\nNEXT\n")

        result = capture_serial_line(
            ser, timeout_s=1.0, max_bytes=64, read_available=True,
            monotonic_ns=clock)

        self.assertEqual(result.data, b"ACK\r\n")
        self.assertEqual(result.trailing_bytes, b"NEXT\n")
        self.assertEqual(ser.read_sizes, [10])
        self.assertEqual(result.chunks[0].requested_bytes, 10)
        self.assertEqual(result.chunks[0].data, b"ACK\r\nNEXT\n")
        self.assertEqual(result.chunks[0].read_source, "serial")
        self.assertEqual(ser.timeout, 0.25)

    def test_available_mode_falls_back_to_timed_single_byte_read(self) -> None:
        clock = FakeClock()
        ser = AvailableSerial(b"")
        result = capture_serial_line(
            ser, timeout_s=0.1, read_available=True, monotonic_ns=clock)
        self.assertEqual(ser.read_sizes, [1])
        self.assertTrue(result.empty_read_observed)
        self.assertEqual(ser.timeout, 0.25)

    def test_available_mode_partial_timeout_restores_port_timeout(self) -> None:
        clock = FakeClock()
        ser = AvailableSerial(b"partial")
        result = capture_serial_line(
            ser, timeout_s=0.1, max_bytes=32, read_available=True,
            monotonic_ns=clock)
        self.assertEqual(result.data, b"partial")
        self.assertEqual(result.completion_reason, "empty-read")
        self.assertEqual(ser.timeout, 0.25)

    def test_available_mode_read_exception_restores_port_timeout(self) -> None:
        ser = ErrorAvailableSerial(b"")
        with self.assertRaisesRegex(OSError, "synthetic available-read error"):
            capture_serial_line(ser, timeout_s=0.1, read_available=True)
        self.assertEqual(ser.timeout, 0.25)

    def test_available_read_request_is_capped_by_capture_limit(self) -> None:
        ser = AvailableSerial(b"abcdef\n")
        result = capture_serial_line(
            ser, timeout_s=0.1, max_bytes=4, read_available=True)
        self.assertEqual(ser.read_sizes, [4])
        self.assertEqual(result.data, b"abcd")
        self.assertEqual(result.completion_reason, "max-bytes")
        self.assertEqual(ser.payload, bytearray(b"ef\n"))

    def test_buffered_reader_preserves_suffix_for_the_next_line(self) -> None:
        clock = FakeClock()
        underlying = AvailableSerial(b"ACK\r\nNEXT\n")
        reader = BufferedSerialReader(underlying)

        first = capture_serial_line(
            reader, timeout_s=1.0, max_bytes=64, read_available=True,
            monotonic_ns=clock)
        reader.unread(first.trailing_bytes)
        second = capture_serial_line(
            reader, timeout_s=1.0, max_bytes=64, read_available=True,
            monotonic_ns=clock)

        self.assertEqual(first.data, b"ACK\r\n")
        self.assertEqual(first.trailing_bytes, b"NEXT\n")
        self.assertEqual(second.data, b"NEXT\n")
        self.assertEqual(second.terminator, "LF")
        self.assertEqual(second.chunks[0].read_source, "replay-buffer")
        self.assertEqual(underlying.payload, bytearray())

    def test_buffered_reader_enforces_pushback_limit(self) -> None:
        reader = BufferedSerialReader(AvailableSerial(b""), max_buffered_bytes=2)
        with self.assertRaisesRegex(ValueError, "pushback exceeds"):
            reader.unread(b"123")

    def test_invalid_bounds_are_rejected(self) -> None:
        clock = FakeClock()
        ser = ScriptedSerial(clock, [])
        for value in (0, -1, float("inf"), True):
            with self.subTest(timeout_s=value):
                with self.assertRaises(ValueError):
                    capture_serial_line(ser, timeout_s=value, monotonic_ns=clock)
        for value in (0, -1, True, 1.5):
            with self.subTest(max_bytes=value):
                with self.assertRaises(ValueError):
                    capture_serial_line(ser, timeout_s=1.0, max_bytes=value,
                                        monotonic_ns=clock)


if __name__ == "__main__":
    unittest.main()
