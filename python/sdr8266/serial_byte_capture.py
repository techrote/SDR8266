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


@dataclass(frozen=True)
class SerialReadChunk:
    """One bounded ``read(1)`` result and its host-side timing bracket."""

    data: bytes
    requested_bytes: int
    timeout_s_applied: float
    start_monotonic_ns: int
    complete_monotonic_ns: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "data_hex": self.data.hex().upper(),
            "requested_bytes": self.requested_bytes,
            "timeout_s_applied": self.timeout_s_applied,
            "start_monotonic_ns": self.start_monotonic_ns,
            "complete_monotonic_ns": self.complete_monotonic_ns,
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


def capture_serial_line(
    serial_port: Any,
    *,
    timeout_s: float,
    max_bytes: int = 256,
    monotonic_ns: Callable[[], int] = time.monotonic_ns,
) -> SerialLineCapture:
    """Read one bounded response, retaining exact bytes and timeout evidence.

    The serial object must expose a writable pySerial-style ``timeout`` and a
    ``read(size)`` method. Reads are one byte at a time so the function cannot
    consume an unrecorded suffix from the next response. If a nonconforming
    adapter returns multiple bytes anyway, bytes after the line are returned as
    ``trailing_bytes`` rather than discarded.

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
            read_start_ns = monotonic_ns()
            raw = serial_port.read(1)
            read_complete_ns = monotonic_ns()
            if not isinstance(raw, (bytes, bytearray, memoryview)):
                raise TypeError("serial_port.read(1) must return bytes")
            raw = bytes(raw)
            chunks.append(SerialReadChunk(
                data=raw,
                requested_bytes=1,
                timeout_s_applied=applied_timeout,
                start_monotonic_ns=read_start_ns,
                complete_monotonic_ns=read_complete_ns,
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
