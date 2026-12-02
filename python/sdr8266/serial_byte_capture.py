"""Bounded, byte-exact capture of one serial response line.

Unlike ``readline()``, this helper records partial timeout reads, exact line
terminators, and host monotonic bounds for each read. It is transport
instrumentation only; callers still validate the response grammar and meaning.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Any, Callable, Literal


Terminator = Literal["CR", "LF", "CRLF"]
CompletionReason = Literal["terminator", "empty-read", "deadline", "max-bytes"]
SERIAL_LINE_CAPTURE_SCHEMA = "sdr8266-serial-line-capture/2"


@dataclass(frozen=True)
class SerialReadChunk:
    """One bounded serial read result and its host-side timing bracket."""

    data: bytes
    requested_bytes: int
    timeout_s_applied: float
    start_monotonic_ns: int
    complete_monotonic_ns: int
    read_source: str = "serial"

    def to_dict(self) -> dict[str, Any]:
        return {
            "data_hex": self.data.hex().upper(),
            "requested_bytes": self.requested_bytes,
            "timeout_s_applied": self.timeout_s_applied,
            "start_monotonic_ns": self.start_monotonic_ns,
            "complete_monotonic_ns": self.complete_monotonic_ns,
            "read_source": self.read_source,
        }


@dataclass(frozen=True)
class SerialLineCapture:
    """Exact bytes read for a line, plus its bounded host timing evidence."""

    data: bytes
    trailing_bytes: bytes
    chunks: tuple[SerialReadChunk, ...]
    terminator: Terminator | None
    completion_reason: CompletionReason
    empty_read_observed: bool
    empty_read_monotonic_ns: int | None
    started_monotonic_ns: int
    completed_monotonic_ns: int
    deadline_monotonic_ns: int
    max_bytes: int

    @property
    def complete_line(self) -> bool:
        return self.terminator is not None and self.completion_reason == "terminator"

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-friendly receipt without decoding or losing raw bytes."""
        return {
            "schema": SERIAL_LINE_CAPTURE_SCHEMA,
            "raw_bytes_hex": self.data.hex().upper(),
            "raw_bytes_length": len(self.data),
            "trailing_bytes_hex": self.trailing_bytes.hex().upper(),
            "terminator": self.terminator,
            "completion_reason": self.completion_reason,
            "empty_read_observed": self.empty_read_observed,
            "empty_read_monotonic_ns": self.empty_read_monotonic_ns,
            "started_monotonic_ns": self.started_monotonic_ns,
            "completed_monotonic_ns": self.completed_monotonic_ns,
            "deadline_monotonic_ns": self.deadline_monotonic_ns,
            "max_bytes": self.max_bytes,
            "chunks": [chunk.to_dict() for chunk in self.chunks],
        }


class BufferedSerialReader:
    """A bounded pushback reader for preserving serial bytes past line ends.

    Available hardware bytes are read from the wrapped pySerial port. Bytes
    returned beyond a line terminator can be pushed back and consumed by the
    next line capture; those reads are marked ``replay-buffer`` because their
    timestamps describe host-side replay, not original byte arrival.
    """

    def __init__(self, serial_port: Any, *, max_buffered_bytes: int = 4096) -> None:
        if not hasattr(serial_port, "read") or not hasattr(serial_port, "timeout"):
            raise TypeError("serial_port must expose writable timeout and read(size)")
        if (not isinstance(max_buffered_bytes, int) or
                isinstance(max_buffered_bytes, bool) or max_buffered_bytes <= 0):
            raise ValueError("max_buffered_bytes must be a positive integer")
        self._serial_port = serial_port
        self._max_buffered_bytes = max_buffered_bytes
        self._pending = bytearray()
        self.last_read_source = "serial"

    @property
    def timeout(self) -> float | None:
        return self._serial_port.timeout

    @timeout.setter
    def timeout(self, value: float | None) -> None:
        self._serial_port.timeout = value

    @property
    def in_waiting(self) -> int:
        return len(self._pending) + self.port_bytes_waiting

    @property
    def port_bytes_waiting(self) -> int:
        underlying = getattr(self._serial_port, "in_waiting", 0)
        if (not isinstance(underlying, int) or isinstance(underlying, bool) or
                underlying < 0):
            raise TypeError("serial_port.in_waiting must be a nonnegative integer")
        return underlying

    @property
    def buffered_bytes(self) -> int:
        return len(self._pending)

    def read(self, size: int) -> bytes:
        if self._pending:
            if not isinstance(size, int) or isinstance(size, bool) or size <= 0:
                raise ValueError("read size must be a positive integer")
            count = min(size, len(self._pending))
            data = bytes(self._pending[:count])
            del self._pending[:count]
            self.last_read_source = "replay-buffer"
            return data
        self.last_read_source = "serial"
        return self._serial_port.read(size)

    def unread(self, data: bytes | bytearray | memoryview) -> None:
        if not isinstance(data, (bytes, bytearray, memoryview)):
            raise TypeError("unread data must be bytes-like")
        value = bytes(data)
        if len(value) + len(self._pending) > self._max_buffered_bytes:
            raise ValueError("pushback exceeds the configured serial buffer bound")
        self._pending[:0] = value


def capture_serial_line(
    serial_port: Any,
    *,
    timeout_s: float,
    max_bytes: int = 256,
    read_available: bool = False,
    monotonic_ns: Callable[[], int] = time.monotonic_ns,
) -> SerialLineCapture:
    """Read one bounded response, retaining exact bytes and timeout evidence.

    The serial object must expose a writable pySerial-style ``timeout`` and a
    ``read(size)`` method. By default reads request one byte, preserving the
    original byte-step behavior. When ``read_available`` is true and the port
    exposes ``in_waiting``, currently buffered bytes are requested as one
    bounded chunk; this avoids a host call per byte while retaining exact bytes
    and host read brackets. Any suffix after the first terminator is returned
    as ``trailing_bytes``. A caller that needs the suffix for its next line
    must buffer it explicitly.

    ``timeout_s`` is the total host deadline. Each blocking read temporarily
    uses the smaller of that remaining budget and the port's original timeout.
    The original timeout is restored even when a read raises.
    """
    if (isinstance(timeout_s, bool) or not isinstance(timeout_s, (int, float)) or
            not math.isfinite(timeout_s) or timeout_s <= 0):
        raise ValueError("timeout_s must be a finite positive number")
    if (not isinstance(max_bytes, int) or isinstance(max_bytes, bool) or
            max_bytes <= 0):
        raise ValueError("max_bytes must be a positive integer")
    if not callable(monotonic_ns):
        raise TypeError("monotonic_ns must be callable")
    if not hasattr(serial_port, "timeout") or not hasattr(serial_port, "read"):
        raise TypeError("serial_port must expose writable timeout and read(size)")
    if not isinstance(read_available, bool):
        raise TypeError("read_available must be a boolean")

    original_timeout = serial_port.timeout
    if original_timeout is not None:
        if (isinstance(original_timeout, bool) or
                not isinstance(original_timeout, (int, float)) or
                not math.isfinite(original_timeout) or original_timeout < 0):
            raise ValueError("serial_port.timeout must be None or finite and nonnegative")

    started_ns = monotonic_ns()
    deadline_ns = started_ns + int(timeout_s * 1_000_000_000)
    data = bytearray()
    trailing = bytearray()
    chunks: list[SerialReadChunk] = []
    terminator: Terminator | None = None
    completion_reason: CompletionReason | None = None
    empty_read_observed = False
    empty_read_ns: int | None = None
    completed_ns = started_ns

    try:
        while completion_reason is None:
            now_ns = monotonic_ns()
            remaining_ns = deadline_ns - now_ns
            if remaining_ns <= 0:
                completion_reason = "deadline"
                completed_ns = now_ns
                break
            if len(data) >= max_bytes:
                completion_reason = "max-bytes"
                completed_ns = now_ns
                break

            remaining_s = remaining_ns / 1_000_000_000
            applied_timeout = (remaining_s if original_timeout is None else
                               min(float(original_timeout), remaining_s))
            serial_port.timeout = applied_timeout
            requested_bytes = 1
            if read_available and hasattr(serial_port, "in_waiting"):
                available = serial_port.in_waiting
                if (not isinstance(available, int) or isinstance(available, bool) or
                        available < 0):
                    raise TypeError("serial_port.in_waiting must be a nonnegative integer")
                if available:
                    requested_bytes = min(available, max_bytes - len(data))
            read_start_ns = monotonic_ns()
            raw = serial_port.read(requested_bytes)
            read_complete_ns = monotonic_ns()
            if not isinstance(raw, (bytes, bytearray, memoryview)):
                raise TypeError("serial_port.read(size) must return bytes")
            raw = bytes(raw)
            chunks.append(SerialReadChunk(
                data=raw,
                requested_bytes=requested_bytes,
                timeout_s_applied=applied_timeout,
                start_monotonic_ns=read_start_ns,
                complete_monotonic_ns=read_complete_ns,
                read_source=getattr(serial_port, "last_read_source", "serial"),
            ))
            completed_ns = read_complete_ns

            if not raw:
                empty_read_observed = True
                empty_read_ns = read_complete_ns
                if data.endswith(b"\r"):
                    terminator = "CR"
                    completion_reason = "terminator"
                elif read_complete_ns >= deadline_ns:
                    completion_reason = "deadline"
                else:
                    completion_reason = "empty-read"
                break

            for index, value in enumerate(raw):
                if data.endswith(b"\r"):
                    if value == 0x0A:
                        data.append(value)
                        terminator = "CRLF"
                        trailing.extend(raw[index + 1:])
                    else:
                        terminator = "CR"
                        trailing.extend(raw[index:])
                    completion_reason = "terminator"
                    break

                data.append(value)
                if value == 0x0A:
                    terminator = "LF"
                    trailing.extend(raw[index + 1:])
                    completion_reason = "terminator"
                    break
                if len(data) >= max_bytes:
                    trailing.extend(raw[index + 1:])
                    completion_reason = "max-bytes"
                    break

    finally:
        serial_port.timeout = original_timeout

    assert completion_reason is not None
    return SerialLineCapture(
        data=bytes(data),
        trailing_bytes=bytes(trailing),
        chunks=tuple(chunks),
        terminator=terminator,
        completion_reason=completion_reason,
        empty_read_observed=empty_read_observed,
        empty_read_monotonic_ns=empty_read_ns,
        started_monotonic_ns=started_ns,
        completed_monotonic_ns=completed_ns,
        deadline_monotonic_ns=deadline_ns,
        max_bytes=max_bytes,
    )
