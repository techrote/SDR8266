"""Durable, append-only journal for a future Board C v2 transaction.

This module only creates and verifies local files.  It imports no device,
serial, or esptool code and performs no hardware operations.  A journal is
created in a new transaction directory, and every event is flushed and fsynced
before :meth:`E4BoardCV2Journal.append` returns.  Any write/flush/fsync error
poisons the writer because the on-disk tail may be incomplete or durability is
unknown.

The journal is structural evidence, not proof that a claimed physical action
occurred.  Its safe-field allowlist intentionally excludes raw error text,
credentials, USB identifiers, and arbitrary nested data.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath
from typing import Any, BinaryIO, Callable, Mapping


JOURNAL_SCHEMA = "sdr8266-e4-board-c-v2-event-journal-v1"
EVENT_FILENAME = "events.jsonl"
GENESIS_SHA256 = "0" * 64
_HASH_RE = re.compile(r"^[0-9a-f]{64}$")
_CODE_RE = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")
_STATUS_RE = re.compile(r"^[A-Z][A-Z0-9_-]{0,63}$")
_EXCEPTION_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.]{0,79}$")
_PORT_RE = re.compile(r"^COM[1-9][0-9]*$", re.IGNORECASE)
_BOARDS = {"Board A", "Board B", "Board C"}

_BINDING_FIELDS = {
    "plan_sha256",
    "schedule_sha256",
    "method_sha256",
    "candidate_plan_sha256",
    "seed_receipt_sha256",
    "analysis_sha256",
    "generator_sha256",
    "template_sha256",
    "preparation_journal_sha256",
    "preparation_receipt_sha256",
}
_EVENT_STRING_FIELDS = {
    "phase", "event", "board", "profile", "image_sha256", "failure_type",
    "failure_code", "result", "status", "port_locator", "radio_state",
    "plan_sha256", "schedule_sha256", "method_sha256", "candidate_plan_sha256",
    "seed_receipt_sha256", "analysis_sha256", "generator_sha256", "template_sha256",
    "preparation_journal_sha256", "preparation_receipt_sha256",
}
_EVENT_INTEGER_FIELDS = {"tx_window_ms", "tx_start_commands_sent", "preparation_event_count"}
_EVENT_BOOLEAN_FIELDS = {"radio_off_verified", "flash_write_attempted"}
_EVENT_MAP_FIELDS = {"rollback", "final_verification", "errors"}
_ALLOWED_EVENT_FIELDS = (
    _EVENT_STRING_FIELDS | _EVENT_INTEGER_FIELDS | _EVENT_BOOLEAN_FIELDS | _EVENT_MAP_FIELDS
)


class E4BoardCV2JournalError(RuntimeError):
    """Base class for safe journal creation, append, and verification failures."""


class JournalPathError(E4BoardCV2JournalError):
    """The journal path is invalid, escapes its root, or is not exclusive."""


class JournalIntegrityError(E4BoardCV2JournalError):
    """The event file is malformed, noncanonical, or fails hash-chain checks."""


class JournalIOError(E4BoardCV2JournalError):
    """An I/O or durability operation failed; the transaction must stop."""


class JournalWriterUnavailable(E4BoardCV2JournalError):
    """The writer is closed or was poisoned by an earlier I/O failure."""


@dataclass(frozen=True)
class JournalReplay:
    """Verified structural contents of one append-only journal."""

    bindings: Mapping[str, str]
    events: tuple[Mapping[str, Any], ...]
    last_event_sha256: str


def _canonical_json(value: Any) -> bytes:
    try:
        return json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeEncodeError) as exc:
        raise JournalIntegrityError("journal value is not canonical JSON data") from exc


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _parse_object_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _reject_nonfinite(value: str) -> None:
    raise ValueError("non-finite JSON number")


def _safe_bindings(value: Mapping[str, Any]) -> dict[str, str]:
    if not isinstance(value, Mapping):
        raise JournalIntegrityError("journal bindings must be a mapping")
    if not _BINDING_FIELDS.issuperset(value):
        raise JournalIntegrityError("journal bindings contain an unsupported field")
    if "plan_sha256" not in value or "schedule_sha256" not in value:
        raise JournalIntegrityError("journal bindings require plan and schedule SHA-256 values")
    normalized: dict[str, str] = {}
    for key, digest in value.items():
        if not isinstance(key, str) or not isinstance(digest, str) or not _HASH_RE.fullmatch(digest):
            raise JournalIntegrityError("journal bindings must contain lowercase SHA-256 values")
        normalized[key] = digest
    return dict(sorted(normalized.items()))


def _safe_result_map(value: Any, label: str) -> dict[str, str]:
    if not isinstance(value, Mapping) or any(board not in _BOARDS for board in value):
        raise JournalIntegrityError(f"journal {label} must map known board aliases to status codes")
    result: dict[str, str] = {}
    for board, status in value.items():
        if (not isinstance(board, str) or not isinstance(status, str)
                or not (_STATUS_RE.fullmatch(status) or _EXCEPTION_RE.fullmatch(status))):
            raise JournalIntegrityError(f"journal {label} contains an unsafe status value")
        result[board] = status
    return dict(sorted(result.items()))


def _safe_event(value: Mapping[str, Any]) -> dict[str, Any]:
    """Validate and copy a small structured event; reject arbitrary text/IDs."""
    if not isinstance(value, Mapping) or not value:
        raise JournalIntegrityError("journal event must be a nonempty mapping")
    if any(not isinstance(key, str) or key not in _ALLOWED_EVENT_FIELDS for key in value):
        # Strict allowlisting also prevents accidental persistence of USB IDs,
        # credentials, serial numbers, raw exceptions, or unreviewed fields.
        raise JournalIntegrityError("journal event contains an unsupported or sensitive field")
    if not {"phase", "event"}.issubset(value):
        raise JournalIntegrityError("journal event requires phase and event codes")

    normalized: dict[str, Any] = {}
    for key, item in value.items():
        if key in _EVENT_MAP_FIELDS:
            normalized[key] = _safe_result_map(item, key)
            continue
        if key in _EVENT_INTEGER_FIELDS:
            if type(item) is not int or item < 0:
                raise JournalIntegrityError(f"journal {key} must be a nonnegative integer")
            normalized[key] = item
            continue
        if key in _EVENT_BOOLEAN_FIELDS:
            if type(item) is not bool:
                raise JournalIntegrityError(f"journal {key} must be a boolean")
            normalized[key] = item
            continue
        if not isinstance(item, str):
            raise JournalIntegrityError(f"journal {key} must be a string")
        if key in {"phase", "event", "failure_code"}:
            if not _CODE_RE.fullmatch(item):
                raise JournalIntegrityError(f"journal {key} must be a short lowercase code")
        elif key == "board":
            if item not in _BOARDS:
                raise JournalIntegrityError("journal board must be a known Board A/B/C alias")
        elif key == "profile":
            if item not in {"original", "session"}:
                raise JournalIntegrityError("journal profile must be original or session")
        elif key.endswith("_sha256"):
            if not _HASH_RE.fullmatch(item):
                raise JournalIntegrityError(f"journal {key} must be a lowercase SHA-256 value")
        elif key == "failure_type":
            if not _EXCEPTION_RE.fullmatch(item):
                raise JournalIntegrityError("journal failure_type must be an exception type name")
        elif key in {"result", "status"}:
            if not _STATUS_RE.fullmatch(item):
                raise JournalIntegrityError(f"journal {key} must be a short uppercase status code")
        elif key == "port_locator":
            if not _PORT_RE.fullmatch(item):
                raise JournalIntegrityError("journal port_locator must be a COM locator, not a USB identity")
        elif key == "radio_state":
            if item not in {"off", "on", "unknown"}:
                raise JournalIntegrityError("journal radio_state must be off, on, or unknown")
        normalized[key] = item
    return dict(sorted(normalized.items()))


def _checked_root(root: str | Path) -> Path:
    try:
        resolved = Path(root).resolve(strict=True)
    except OSError as exc:
        raise JournalPathError("journal root must be an existing directory") from exc
    if not resolved.is_dir():
        raise JournalPathError("journal root must be an existing directory")
    return resolved


def _relative_parts(transaction_dir: str | Path) -> tuple[str, ...]:
    raw = str(transaction_dir)
    path = Path(transaction_dir)
    windows_path = PureWindowsPath(raw)
    if (not raw or not path.parts or path.is_absolute() or windows_path.is_absolute() or windows_path.drive
            or any(part in {"", ".", ".."} for part in path.parts)):
        raise JournalPathError("transaction directory must be a safe relative path beneath the journal root")
    return tuple(path.parts)


def _resolve_transaction_directory(
    root: str | Path,
    transaction_dir: str | Path,
    *,
    must_exist: bool,
) -> tuple[Path, Path]:
    resolved_root = _checked_root(root)
    parts = _relative_parts(transaction_dir)
    target = resolved_root.joinpath(*parts)

    cursor = resolved_root
    for part in parts[:-1]:
        cursor = cursor / part
        try:
            info = cursor.lstat()
        except OSError as exc:
            raise JournalPathError("transaction parent directories must already exist") from exc
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
            raise JournalPathError("transaction parent path contains a symlink or non-directory")

    try:
        target.resolve(strict=False).relative_to(resolved_root)
    except (OSError, ValueError) as exc:
        raise JournalPathError("transaction directory resolves outside the journal root") from exc

    if must_exist:
        try:
            info = target.lstat()
        except OSError as exc:
            raise JournalPathError("transaction directory does not exist") from exc
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
            raise JournalPathError("transaction path must be a real directory")
    return resolved_root, target


def _flush_stream(stream: BinaryIO) -> None:
    stream.flush()


def _write_all(stream: BinaryIO, payload: bytes) -> None:
    offset = 0
    while offset < len(payload):
        written = stream.write(payload[offset:])
        if type(written) is not int or written <= 0 or written > len(payload) - offset:
            raise OSError("journal write made no valid forward progress")
        offset += written


def _recorded_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _make_event_record(
    *, sequence: int, previous_sha256: str, bindings: Mapping[str, str],
    event: Mapping[str, Any], recorded_utc: str,
) -> dict[str, Any]:
    body = {
        "schema": JOURNAL_SCHEMA,
        "sequence": sequence,
        "previous_event_sha256": previous_sha256,
        "recorded_utc": recorded_utc,
        "bindings": dict(bindings),
        "event": dict(event),
    }
    return {**body, "event_sha256": _sha256(_canonical_json(body))}


class E4BoardCV2Journal:
    """Exclusive file-backed event journal; each append is write-through durable."""

    def __init__(
        self,
        transaction_dir: Path,
        stream: BinaryIO,
        bindings: Mapping[str, str],
        *,
        fsync_fn: Callable[[int], Any] = os.fsync,
    ) -> None:
        self.transaction_dir = transaction_dir
        self.path = transaction_dir / EVENT_FILENAME
        self._stream = stream
        self._bindings = dict(bindings)
        self._fsync_fn = fsync_fn
        self._sequence = 0
        self._last_sha256 = GENESIS_SHA256
        self._failed = False
        self._closed = False
        self._lock = threading.Lock()

    @classmethod
    def create(
        cls,
        evidence_root: str | Path,
        transaction_dir: str | Path,
        *,
        bindings: Mapping[str, Any],
        fsync_fn: Callable[[int], Any] = os.fsync,
    ) -> "E4BoardCV2Journal":
        """Create a new directory and empty ``events.jsonl`` exclusively.

        Parent directories must already exist.  The transaction directory is
        left in place if file creation or its initial fsync fails, so a retry
        cannot silently replace a possibly created receipt artifact.
        """
        normalized_bindings = _safe_bindings(bindings)
        root, directory = _resolve_transaction_directory(
            evidence_root, transaction_dir, must_exist=False,
        )
        del root  # Path validation is complete; the canonical directory is bound below.
        try:
            os.mkdir(directory, 0o700)
        except FileExistsError as exc:
            raise JournalPathError("transaction directory already exists; refusing overwrite") from exc
        except OSError as exc:
            raise JournalIOError("transaction directory could not be created exclusively") from exc

        descriptor: int | None = None
        stream: BinaryIO | None = None
        try:
            if any(directory.iterdir()):
                raise JournalPathError("new transaction directory is not empty")
            flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_EXCL
            if hasattr(os, "O_BINARY"):
                flags |= os.O_BINARY
            if hasattr(os, "O_CLOEXEC"):
                flags |= os.O_CLOEXEC
            descriptor = os.open(directory / EVENT_FILENAME, flags, 0o600)
            # Unbuffered I/O means closing a poisoned writer cannot retry an
            # implicit buffered flush after an uncertain append failure.
            stream = os.fdopen(descriptor, "ab", buffering=0)
            descriptor = None  # ownership transferred to the stream
            _flush_stream(stream)
            fsync_fn(stream.fileno())
        except JournalPathError:
            if stream is not None:
                try:
                    stream.close()
                except Exception:
                    pass
            if descriptor is not None:
                try:
                    os.close(descriptor)
                except OSError:
                    pass
            raise
        except Exception as exc:
            if stream is not None:
                try:
                    stream.close()
                except Exception:
                    pass
            if descriptor is not None:
                try:
                    os.close(descriptor)
                except OSError:
                    pass
            raise JournalIOError("empty journal file could not be created and synced") from exc
        assert stream is not None
        return cls(directory, stream, normalized_bindings, fsync_fn=fsync_fn)

    @property
    def healthy(self) -> bool:
        return not self._failed and not self._closed

    @property
    def sequence(self) -> int:
        return self._sequence

    @property
    def last_event_sha256(self) -> str:
        return self._last_sha256

    def append(self, event: Mapping[str, Any]) -> dict[str, Any]:
        """Append one safe event, fsync it, then return its hash-linked record."""
        normalized = _safe_event(event)
        with self._lock:
            if self._closed or self._failed:
                raise JournalWriterUnavailable("journal writer is closed or failed; no further append is allowed")
            record = _make_event_record(
                sequence=self._sequence + 1,
                previous_sha256=self._last_sha256,
                bindings=self._bindings,
                event=normalized,
                recorded_utc=_recorded_utc(),
            )
            payload = _canonical_json(record) + b"\n"
            try:
                _write_all(self._stream, payload)
                _flush_stream(self._stream)
                self._fsync_fn(self._stream.fileno())
            except Exception as exc:
                self._failed = True
                raise JournalIOError(
                    "journal append was not confirmed durable; stop and inspect the journal tail"
                ) from exc
            self._sequence += 1
            self._last_sha256 = record["event_sha256"]
            return dict(record)

    def record(self, event: Mapping[str, Any]) -> dict[str, Any]:
        """ReceiptSink-compatible spelling for a future physical adapter."""
        return self.append(event)

    def close(self) -> None:
        """Close the stream; a flush/fsync failure poisons and reports the writer."""
        with self._lock:
            if self._closed:
                return
            sync_error: Exception | None = None
            if not self._failed:
                try:
                    _flush_stream(self._stream)
                    self._fsync_fn(self._stream.fileno())
                except Exception as exc:
                    self._failed = True
                    sync_error = exc
            try:
                self._stream.close()
            except Exception as exc:
                self._failed = True
                if sync_error is None:
                    sync_error = exc
            self._closed = True
            if sync_error is not None:
                raise JournalIOError("journal close could not confirm durable state") from sync_error

    def __enter__(self) -> "E4BoardCV2Journal":
        return self

    def __exit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        self.close()


def verify_journal(
    evidence_root: str | Path,
    transaction_dir: str | Path,
    *,
    expected_bindings: Mapping[str, Any] | None = None,
    expected_event_count: int | None = None,
    expected_last_event_sha256: str | None = None,
) -> JournalReplay:
    """Read and verify one root-contained JSONL journal without modifying it.

    When a separately retained completion receipt contains the terminal count
    and hash, pass both as anchors so removal of an otherwise valid trailing
    suffix is detected too.
    """
    if expected_event_count is not None and (
        type(expected_event_count) is not int or expected_event_count < 0
    ):
        raise JournalIntegrityError("expected_event_count must be a nonnegative integer")
    if expected_last_event_sha256 is not None and not _HASH_RE.fullmatch(expected_last_event_sha256):
        raise JournalIntegrityError("expected terminal event identity must be a lowercase SHA-256 value")
    if (expected_event_count is None) != (expected_last_event_sha256 is None):
        raise JournalIntegrityError("terminal replay anchors require both event count and event hash")
    _root, directory = _resolve_transaction_directory(
        evidence_root, transaction_dir, must_exist=True,
    )
    journal_path = directory / EVENT_FILENAME
    try:
        info = journal_path.lstat()
    except OSError as exc:
        raise JournalPathError("journal event file does not exist") from exc
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        raise JournalPathError("journal event path must be a regular file, not a symlink")
    try:
        raw = journal_path.read_bytes()
    except OSError as exc:
        raise JournalIOError("journal event file could not be read") from exc

    expected = _safe_bindings(expected_bindings) if expected_bindings is not None else None
    records: list[dict[str, Any]] = []
    previous_sha256 = GENESIS_SHA256
    bindings: dict[str, str] | None = None
    lines = raw.splitlines(keepends=True)
    for sequence, line in enumerate(lines, start=1):
        if not line.endswith(b"\n") or line.endswith(b"\r\n"):
            raise JournalIntegrityError(f"journal line {sequence} is incomplete or not canonical LF JSONL")
        try:
            record = json.loads(
                line[:-1].decode("utf-8"),
                object_pairs_hook=_parse_object_pairs,
                parse_constant=_reject_nonfinite,
            )
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            raise JournalIntegrityError(f"journal line {sequence} is not valid strict JSON") from exc
        if not isinstance(record, dict):
            raise JournalIntegrityError(f"journal line {sequence} is not an object")
        required_fields = {
            "schema", "sequence", "previous_event_sha256", "recorded_utc",
            "bindings", "event", "event_sha256",
        }
        if set(record) != required_fields or record.get("schema") != JOURNAL_SCHEMA:
            raise JournalIntegrityError(f"journal line {sequence} has an unsupported schema or field set")
        if type(record.get("sequence")) is not int or record["sequence"] != sequence:
            raise JournalIntegrityError(f"journal line {sequence} has a noncontiguous sequence number")
        if record.get("previous_event_sha256") != previous_sha256:
            raise JournalIntegrityError(f"journal line {sequence} breaks the previous-event hash chain")
        record_bindings = _safe_bindings(record.get("bindings"))
        if bindings is None:
            bindings = record_bindings
            if expected is not None and bindings != expected:
                raise JournalIntegrityError("journal bindings differ from the expected transaction identity")
        elif record_bindings != bindings:
            raise JournalIntegrityError(f"journal line {sequence} changes immutable transaction bindings")
        event = _safe_event(record.get("event"))
        if event != record["event"]:
            raise JournalIntegrityError(f"journal line {sequence} event fields are not in canonical form")
        recorded_utc = record.get("recorded_utc")
        if not isinstance(recorded_utc, str) or not re.fullmatch(
            r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z", recorded_utc,
        ):
            raise JournalIntegrityError(f"journal line {sequence} timestamp is not canonical UTC")
        try:
            datetime.fromisoformat(recorded_utc[:-1] + "+00:00")
        except ValueError as exc:
            raise JournalIntegrityError(f"journal line {sequence} timestamp is invalid") from exc

        body = {key: record[key] for key in required_fields if key != "event_sha256"}
        # Hash input uses the same deterministic key order as all emitted JSON.
        calculated = _sha256(_canonical_json(body))
        if record.get("event_sha256") != calculated:
            raise JournalIntegrityError(f"journal line {sequence} event hash does not match its content")
        if _canonical_json(record) + b"\n" != line:
            raise JournalIntegrityError(f"journal line {sequence} is valid JSON but not canonical JSONL")
        previous_sha256 = calculated
        records.append(record)

    if bindings is None:
        if expected is not None:
            raise JournalIntegrityError("empty journal cannot verify expected transaction bindings")
        # An empty file is a valid untouched allocation, but it contains no
        # plan identity and therefore cannot satisfy a caller's expected bind.
        bindings = {}
    if expected_event_count is not None and len(records) != expected_event_count:
        raise JournalIntegrityError("journal event count differs from the terminal receipt anchor")
    if expected_last_event_sha256 is not None and previous_sha256 != expected_last_event_sha256:
        raise JournalIntegrityError("journal terminal hash differs from the completion receipt anchor")
    return JournalReplay(
        bindings=dict(bindings),
        events=tuple(records),
        last_event_sha256=previous_sha256,
    )
