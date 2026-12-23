"""Versioned host adapter for the isolated ESP8266 raw-register 0.2.3 image."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping

from .artifacts import append_suffix
from .iqest_raw_replay import replay_raw_register_frames
from .protocol import (HEADER, MAGIC, TRAILER, VERSION, Frame, FrameParser,
                       KIND_IQ_CF32, KIND_IQ_E4_U32,
                       KIND_IQ_RAW_REGISTER_U32X3)
from .rxwire import (_rx_info, parse_rx_accept, parse_rx_begin,
                     parse_rx_prepared, RX_GAIN_PROFILE_FIXED)
from .serialbench import _connect, validate_candidate

FIRMWARE_VERSION = "0.2.3-rawreg"
SERIAL_BAUD = 460800
SERIAL_READ_TIMEOUT_S = 0.005
# Five serial read-timeout periods catch output split into later USB-serial reads.
# Output arriving after this bounded quiet window remains outside the live guarantee.
POST_TERMINAL_QUIET_WINDOW_S = 5 * SERIAL_READ_TIMEOUT_S
CPU_MHZ = 160
FLASH_BYTES = 4 * 1024 * 1024
CHANNEL = 1
SAMPLE_COUNT = 64
WINDOW_K = 11
DECIMATION = 16
HOST_GATE_NS = 200_000_000
HEADER_OBSERVATION_TIMEOUT_S = 5.0
TRANSFER_TIMEOUT_S = 5.0
MAX_CONTROL_LINE_BYTES = 4096
MAX_CAPTURE_WIRE_BYTES = 64 * 1024
_U32_MASK = 0xFFFFFFFF
_HALF_U32 = 0x80000000
_RX_END_LEGACY = re.compile(rb"RX_END radio=off\r?\n\Z")
_RX_END_TIMED = re.compile(
    rb"RX_END radio=off timing=ccount-v1 "
    rb"cpu_mhz=(\d+) "
    rb"last_iq_ccount=(\d+) off_entry_ccount=(\d+) "
    rb"off_return_ccount=(\d+) pre_header_ccount=(\d+)\r?\n\Z"
)
_SHA256_RE = re.compile(r"[0-9A-Fa-f]{64}\Z")
ROOT = Path(__file__).resolve().parents[2]
EXPERIMENT_ID = "RXRAWREG-023-RADIOOFF-LOCAL-001"
ATTEMPT_LOCK_SCHEMA = "sdr8266-rxrawreg-023-attempt-lock-v1"
FIXED_OUTPUT_DIRECTORY = ROOT / "evidence/physical/iqest-command-accept-timing-001/rawreg-023-one-shot-001"
FIXED_CAPTURE_PREFIX = FIXED_OUTPUT_DIRECTORY / "capture-001"
ATTEMPT_LOCK_PATH = FIXED_OUTPUT_DIRECTORY / "attempt-lock.json"
BUILD_RECEIPT_PATH = ROOT / "evidence/build/rx-iqest-raw-register-0.2.3-160mhz-diagnostic.json"
ONE_SHOT_FREEZE_PATH = ROOT / "research/iqest-command-accept-timing-001/rawreg-023-one-shot-freeze.json"


class RxRawreg023Error(RuntimeError):
    """A pinned .2.3 capture or receipt validation failed."""


def _reserve_one_shot_attempt(*, port: str, device_alias: str,
                              output_prefix: Path, image_sha256: str,
                              firmware_provenance: Mapping[str, Any],
                              host_provenance: Mapping[str, Any]) -> dict[str, Any]:
    """Create the persistent experiment-wide lock before touching the receiver."""
    required_hashes = {
        "build_receipt_sha256": firmware_provenance.get("build_receipt_sha256"),
        "flash_receipt_sha256": firmware_provenance.get("flash_receipt_sha256"),
        "baseline_preflight_sha256": firmware_provenance.get("identity_preflight_sha256"),
        "rom_identity_receipt_sha256": firmware_provenance.get("rom_identity_receipt_sha256"),
        "plan_sha256": host_provenance.get("plan_sha256"),
        "source_freeze_sha256": host_provenance.get("source_freeze_sha256"),
    }
    if any(not isinstance(value, str) or not _SHA256_RE.fullmatch(value)
           for value in required_hashes.values()):
        raise ValueError("attempt lock provenance lacks a required build/flash/baseline/ROM/plan/freeze hash")
    git_head = host_provenance.get("git_head")
    ci_run_ids = host_provenance.get("hosted_ci_run_ids")
    ci_completed = host_provenance.get("hosted_ci_completed_at_utc_by_run")
    if (not isinstance(git_head, str) or not re.fullmatch(r"[0-9a-f]{40}", git_head)
            or not isinstance(ci_run_ids, dict) or len(ci_run_ids) != 3
            or not isinstance(ci_completed, dict) or len(ci_completed) != 3):
        raise ValueError("attempt lock provenance lacks the exact source head or three hosted-CI run IDs")
    lock_path = ATTEMPT_LOCK_PATH
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    attempt_id = str(uuid.uuid4())
    lock = {
        "schema": ATTEMPT_LOCK_SCHEMA,
        "experiment_id": EXPERIMENT_ID,
        "attempt_id": attempt_id,
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "source_commit": git_head,
        "hosted_ci_run_ids": dict(ci_run_ids),
        "hosted_ci_completed_at_utc_by_run": dict(ci_completed),
        "candidate_image_sha256": image_sha256.upper(),
        **{key: value.upper() for key, value in required_hashes.items()},
        "device_alias": device_alias,
        "port": port.upper(),
        "capture_prefix_basename": output_prefix.name,
        "capture_receipt_name": output_prefix.name + ".capture.json",
        "raw_wire_name": output_prefix.name + ".s26wire",
    }
    raw = (json.dumps(lock, indent=2, sort_keys=True) + "\n").encode("utf-8")
    descriptor = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    # Never remove or replace this file. Even an interrupted/partial reservation
    # consumes the single physical capture attempt and requires restoration.
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    return {
        "schema": ATTEMPT_LOCK_SCHEMA,
        "path": lock_path.name,
        "sha256": hashlib.sha256(raw).hexdigest().upper(),
        "attempt_id": attempt_id,
    }


def _require_live_ci_matches_execution(freeze: dict[str, Any],
                                       live_ci: dict[str, Any],
                                       execution: dict[str, Any]) -> None:
    """Compare live detailed CI with the frozen gate's normalized claims."""
    from .rxrawreg023_freeze import validate_ci_qualification

    git_head = execution.get("git_head")
    if not isinstance(git_head, str):
        raise ValueError("execution provenance lacks the verified Git HEAD")
    normalized_live_ci = validate_ci_qualification(freeze, live_ci, git_head)
    if normalized_live_ci != execution.get("hosted_ci"):
        raise ValueError(
            "verified live hosted-CI core claims differ from the frozen receipt"
        )


def _verify_capture_provenance(*, port: str, build_receipt_path: str | Path,
                               flash_receipt_path: str | Path,
                               one_shot_freeze_path: str | Path,
                               ci_qualification_path: str | Path
                               ) -> tuple[str, dict[str, Any], dict[str, Any]]:
    """Read and verify execution authority at the serial-capable API boundary."""
    build_path = Path(build_receipt_path).resolve()
    flash_path = Path(flash_receipt_path).resolve()
    freeze_path = Path(one_shot_freeze_path).resolve()
    ci_path = Path(ci_qualification_path).resolve()
    if build_path != BUILD_RECEIPT_PATH.resolve():
        raise ValueError("capture requires the pinned RX 0.2.3 build receipt")
    if freeze_path != ONE_SHOT_FREEZE_PATH.resolve():
        raise ValueError("capture requires the committed RXRAWREG-023 source freeze")
    if (flash_path.parent != FIXED_OUTPUT_DIRECTORY.resolve()
            or not flash_path.is_file()):
        raise ValueError("candidate flash receipt must be in the fixed one-shot evidence directory")
    if not ci_path.is_relative_to(ROOT):
        raise ValueError("hosted-CI receipt must be inside this repository")

    from .rxrawreg023_freeze import ci_freeze, verify_execution_prerequisites
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from tools.qualify_rxrawreg023_ci import verify_receipt as verify_live_ci_receipt
    from . import rxrawreg023_finalizer as finalizer

    execution = verify_execution_prerequisites(
        ONE_SHOT_FREEZE_PATH.relative_to(ROOT), ci_path
    )
    live_ci = verify_live_ci_receipt(ci_path, head_sha=execution["git_head"])
    frozen_ci = ci_freeze(ROOT, ONE_SHOT_FREEZE_PATH.relative_to(ROOT))
    _require_live_ci_matches_execution(frozen_ci, live_ci, execution)

    build, build_sha = finalizer._validate_candidate_build(build_path)
    raw_flash, _raw = finalizer._object(flash_path, "candidate flash/readback receipt")
    baseline_path = finalizer._safe_sibling(
        flash_path.parent, raw_flash.get("identity_preflight_file"),
        "Board A/B/C identity/off preflight",
    )
    rom_path = finalizer._safe_sibling(
        flash_path.parent, raw_flash.get("rom_identity_receipt_file"),
        "Board C ROM identity receipt",
    )
    baseline, ports, baseline_sha = finalizer._validate_baseline(baseline_path)
    flash, flash_sha = finalizer._validate_flash(
        flash_path, build_sha, baseline_sha, baseline, ports, rom_path,
    )
    if ports["Board C"] != port.strip().upper():
        raise ValueError("capture port does not match Board C in the verified flash preflight")
    flash_execution = flash.get("host_execution_provenance")
    if not isinstance(flash_execution, dict):
        raise ValueError("candidate flash receipt lacks exact-head hosted-CI provenance")
    for key in (
        "git_head", "source_freeze_sha256", "plan_sha256", "hosted_ci_head_sha",
        "hosted_ci_run_ids", "hosted_ci_completed_at_utc_by_run",
        "hosted_ci_receipt_sha256",
    ):
        if flash_execution.get(key) != execution.get(key):
            raise ValueError(f"candidate flash receipt is not bound to current execution provenance: {key}")

    firmware_provenance = dict(flash)
    firmware_provenance.update({
        "image_sha256": build["image"]["sha256"],
        "image_bytes": build["image"]["bytes"],
        "flash_receipt_file": flash_path.name,
        "flash_receipt_sha256": flash_sha,
        "build_receipt_file": build_path.name,
        "build_receipt_path": build_path.relative_to(ROOT).as_posix(),
        "identity_preflight_file": baseline_path.name,
        "identity_preflight_sha256": baseline_sha,
        "rom_identity_receipt_file": rom_path.name,
        "rom_identity_receipt_sha256": _sha256_path(rom_path),
    })
    host_provenance = {
        **execution,
        "verification_result": "PASS",
        "experiment_id": EXPERIMENT_ID,
    }
    return str(build["image"]["sha256"]), firmware_provenance, host_provenance


def _sha256_path(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _line_bytes(line: bytes | str) -> bytes:
    if isinstance(line, str):
        try:
            return line.encode("ascii")
        except UnicodeEncodeError as exc:
            raise ValueError("RX_END line must be ASCII") from exc
    if not isinstance(line, bytes):
        raise TypeError("RX_END line must be bytes or text")
    return line


def _forward_delta(start: int, end: int, label: str) -> int:
    delta = (end - start) & _U32_MASK
    if delta == 0 or delta >= _HALF_U32:
        raise ValueError(f"RX_END {label} CCOUNT interval is zero or ambiguous/backward")
    return delta


def parse_rx_end_023(line: bytes | str, *, require_timing: bool = False) -> dict[str, Any]:
    """Parse legacy or versioned terminal status; .2.3 callers require timing."""
    raw = _line_bytes(line)
    if _RX_END_LEGACY.fullmatch(raw):
        if require_timing:
            raise ValueError(".2.3 RX_END is missing ccount-v1 timing telemetry")
        return {
            "radio": "off",
            "timing_schema": None,
            "ccount_u32": None,
            "interval_cycles": None,
            "line": raw.decode("ascii").rstrip("\r\n"),
        }
    match = _RX_END_TIMED.fullmatch(raw)
    if match is None:
        raise ValueError(f"invalid raw-register RX_END line: {raw!r}")
    values = [int(value) for value in match.groups()]
    cpu_mhz, *ccounts = values
    if cpu_mhz == 0 or any(value > _U32_MASK for value in ccounts):
        raise ValueError("RX_END CCOUNT value is outside the uint32 range")
    if cpu_mhz > 1000:
        raise ValueError("RX_END reported CPU MHz is outside the supported range")
    last_iq, off_entry, off_return, pre_header = ccounts
    intervals = {
        "last_iq_to_radio_off_entry": _forward_delta(
            last_iq, off_entry, "last-IQ-to-radio-off-entry"),
        "radio_off_call": _forward_delta(off_entry, off_return, "radio-off-call"),
        "radio_off_return_to_pre_header": _forward_delta(
            off_return, pre_header, "radio-off-return-to-pre-header"),
    }
    return {
        "radio": "off",
        "timing_schema": "ccount-v1",
        "reported_cpu_mhz": cpu_mhz,
        "ccount_u32": {
            "last_iq": last_iq,
            "radio_off_entry": off_entry,
            "radio_off_return": off_return,
            "pre_header": pre_header,
        },
        "interval_cycles": intervals,
        "line": raw.decode("ascii").rstrip("\r\n"),
        "clock_domain": "receiver-local modulo-32 CCOUNT; not a shared RF/sample clock",
        "cpu_clock_caveat": (
            "reported CPU MHz is a nominal configured setting; CCOUNT intervals "
            "are not calibrated RF or sample time"
        ),
    }


def extract_rx_end_line(wire: bytes) -> bytes:
    """Return the final terminal line from a binary-frame wire capture."""
    start = wire.rfind(b"RX_END radio=")
    if start < 0:
        raise ValueError("wire does not contain an RX_END line")
    end = wire.find(b"\n", start)
    if end < 0 or end != len(wire) - 1:
        raise ValueError("RX_END line is incomplete or is not the wire terminus")
    line = wire[start:end + 1]
    parse_rx_end_023(line)
    return line


def validate_host_timing(*, write_start_ns: int, write_complete_ns: int,
                         accept_first_byte_ns: int, accept_complete_ns: int,
                         begin_first_byte_ns: int, begin_complete_ns: int) -> dict[str, int]:
    """Apply the fixed host-observation gates without substituting clocks."""
    timing = _measure_host_timing(
        write_start_ns=write_start_ns,
        write_complete_ns=write_complete_ns,
        accept_first_byte_ns=accept_first_byte_ns,
        accept_complete_ns=accept_complete_ns,
        begin_first_byte_ns=begin_first_byte_ns,
        begin_complete_ns=begin_complete_ns,
    )
    if timing["capture_write_start_to_accept_line_complete_ns"] > HOST_GATE_NS:
        raise ValueError("RX_ACCEPT line exceeded the frozen 200 ms host gate")
    if timing["capture_write_complete_to_begin_line_complete_ns"] > HOST_GATE_NS:
        raise ValueError("RX_BEGIN line exceeded the frozen 200 ms post-acquisition host gate")
    return timing


def _measure_host_timing(*, write_start_ns: int, write_complete_ns: int,
                         accept_first_byte_ns: int, accept_complete_ns: int,
                         begin_first_byte_ns: int, begin_complete_ns: int) -> dict[str, int]:
    """Measure complete line observations without deciding the frozen gate."""
    endpoints = (write_start_ns, write_complete_ns, accept_first_byte_ns,
                 accept_complete_ns, begin_first_byte_ns, begin_complete_ns)
    if any(isinstance(value, bool) or not isinstance(value, int) or value <= 0
           for value in endpoints):
        raise ValueError("host timing endpoints must be positive integer perf-counter values")
    if not (write_start_ns <= write_complete_ns <= accept_first_byte_ns
            <= accept_complete_ns <= begin_complete_ns
            and write_complete_ns <= begin_first_byte_ns <= begin_complete_ns
            and accept_first_byte_ns <= begin_first_byte_ns):
        raise ValueError("host timing endpoints are not monotonic")
    accept_elapsed = accept_complete_ns - write_start_ns
    begin_elapsed = begin_complete_ns - write_complete_ns
    return {
        "capture_write_start_to_accept_line_complete_ns": accept_elapsed,
        "capture_write_complete_to_begin_line_complete_ns": begin_elapsed,
        "accept_first_byte_to_line_complete_ns": accept_complete_ns - accept_first_byte_ns,
        "begin_first_byte_to_line_complete_ns": begin_complete_ns - begin_first_byte_ns,
        "max_gate_ns": HOST_GATE_NS,
    }


def validate_device_info_023(info: Mapping[str, Any]) -> dict[str, Any]:
    """Require the isolated image, serial rate, fixed receiver profile and off startup."""
    if not isinstance(info, Mapping):
        raise ValueError("receiver INFO must be a JSON object")
    requirements = {
        "firmware": "sdr8266-rx-iqest",
        "version": FIRMWARE_VERSION,
        "chip": "ESP8266EX",
        "cpu_mhz": CPU_MHZ,
        "flash_bytes": FLASH_BYTES,
        "serial_baud": SERIAL_BAUD,
        "radio": "off",
        "sdk_mode_off_readback": True,
        "raw_register_capture_supported": True,
        "rawreg_accept_ccount_supported": True,
        "rawreg_accept_ack_supported": True,
        "rawreg_latency_diagnostics_supported": True,
        "rx_gain_capture_profile": RX_GAIN_PROFILE_FIXED,
        "rx_gain_state": "agc",
        "rx_gain_restore_ok": True,
    }
    for key, expected in requirements.items():
        if info.get(key) != expected:
            raise ValueError(
                f"live .2.3 INFO field {key!r} is {info.get(key)!r}; expected {expected!r}"
            )
    if int(info.get("raw_register_output_limit", 0)) < SAMPLE_COUNT:
        raise ValueError("live .2.3 INFO raw-register bound is below the fixed capture size")
    if int(info.get("raw_register_record_bytes", 0)) != 12:
        raise ValueError("live .2.3 INFO raw-register record size is not 12 bytes")
    if int(info.get("raw_register_min_free_heap", 0)) < 12 * 1024:
        raise ValueError("live .2.3 INFO runtime heap admission threshold is too small")
    if int(info.get("heap_free", 0)) < int(info["raw_register_min_free_heap"]):
        raise ValueError("live .2.3 INFO free heap is below the raw-register admission threshold")
    return {key: value for key, value in info.items()
            if key not in {"chip_id", "flash_chip_id"}}


def validate_sample_ccount(begin: Mapping[str, Any], frames: list[Frame],
                           accept_ccount: int) -> dict[str, Any]:
    """Check sample-local CCOUNT endpoints and wrap-safe intervals from IQ records."""
    import struct

    iq_frames = [frame for frame in frames if frame.kind == KIND_IQ_CF32]
    if len(iq_frames) != 1 or iq_frames[0].sequence != 0:
        raise ValueError(".2.3 timing requires one sequence-zero IQ frame")
    payload = iq_frames[0].payload
    if len(payload) != SAMPLE_COUNT * 8:
        raise ValueError(".2.3 IQ frame does not hold the fixed 64 timing samples")
    cycles = [record[0] for record in struct.iter_unpack("<Ihh", payload)]
    if len(cycles) != SAMPLE_COUNT:
        raise ValueError(".2.3 IQ frame record count differs from the fixed capture size")
    intervals = [((right - left) & _U32_MASK)
                 for left, right in zip(cycles[:-1], cycles[1:], strict=True)]
    if any(delta == 0 or delta >= _HALF_U32 for delta in intervals):
        raise ValueError("IQ samples contain zero or ambiguous/backward CCOUNT intervals")
    first_delta = (cycles[0] - accept_ccount) & _U32_MASK
    if (begin.get("rawreg_command_accept_ccount") != accept_ccount
            or begin.get("rawreg_first_iq_ccount") != cycles[0]
            or begin.get("rawreg_accept_to_first_iq_cycles") != first_delta
            or first_delta == 0 or first_delta >= _HALF_U32):
        raise ValueError("RX_ACCEPT and RX_BEGIN CCOUNT values disagree with the saved IQ frame")
    return {
        "cpu_mhz_setting": CPU_MHZ,
        "first_iq_ccount_u32": cycles[0],
        "last_iq_ccount_u32": cycles[-1],
        "accept_to_first_iq_cycles": first_delta,
        "sample_interval_count": len(intervals),
        "sample_interval_cycles_min": min(intervals),
        "sample_interval_cycles_max": max(intervals),
        "sample_interval_cycles_sum": sum(intervals),
        "interpretation": "receiver-local CCOUNT only; CPU and RF/sample scales remain uncalibrated",
    }


class _TimedSerialReader:
    """Small bounded line/chunk reader that preserves coalesced frame bytes."""

    def __init__(self, ser: Any, max_read_bytes: int = 4096) -> None:
        self._ser = ser
        self._max_read_bytes = max_read_bytes
        self._buffer = bytearray()
        self._buffer_first_ns: int | None = None

    def _fill(self, deadline: float, *, max_read_bytes: int | None = None) -> bool:
        read_limit = self._max_read_bytes
        if max_read_bytes is not None:
            read_limit = min(read_limit, max_read_bytes)
        while time.monotonic() < deadline:
            waiting = int(getattr(self._ser, "in_waiting", 0) or 0)
            size = min(read_limit, waiting) if waiting else 1
            chunk = self._ser.read(size)
            if chunk:
                observed_ns = time.perf_counter_ns()
                if not self._buffer:
                    self._buffer_first_ns = observed_ns
                self._buffer.extend(chunk)
                return True
            if not waiting:
                time.sleep(min(0.0005, max(0.0, deadline - time.monotonic())))
        return False

    def readline(self, deadline: float) -> tuple[bytes, int, int]:
        line, first_ns, complete_ns, complete, _truncated = self.readline_observation(deadline)
        if not complete or first_ns is None or complete_ns is None:
            raise TimeoutError("timed out waiting for a complete receiver line")
        return line, first_ns, complete_ns

    def readline_observation(self, deadline: float, *,
                             max_line_bytes: int = MAX_CONTROL_LINE_BYTES
                             ) -> tuple[bytes, int | None, int | None, bool, bool]:
        """Observe a bounded line; first-byte time is host read observation, not wire time."""
        while True:
            newline = self._buffer.find(b"\n")
            if newline >= 0:
                if newline + 1 > max_line_bytes:
                    first_ns = self._buffer_first_ns
                    partial = bytes(self._buffer[:max_line_bytes])
                    del self._buffer[:max_line_bytes]
                    return partial, first_ns, None, False, True
                line = bytes(self._buffer[:newline + 1])
                del self._buffer[:newline + 1]
                first_ns = self._buffer_first_ns
                complete_ns = time.perf_counter_ns()
                if not self._buffer:
                    self._buffer_first_ns = None
                return line, first_ns, complete_ns, True, False
            if len(self._buffer) > max_line_bytes:
                first_ns = self._buffer_first_ns
                partial = bytes(self._buffer[:max_line_bytes])
                del self._buffer[:max_line_bytes]
                return partial, first_ns, None, False, True
            # Read control lines byte-by-byte so a coalesced RX_ACCEPT/RX_BEGIN
            # chunk cannot give the second line the first line's host observation time.
            if not self._fill(deadline, max_read_bytes=1):
                first_ns = self._buffer_first_ns
                partial = bytes(self._buffer)
                self._buffer.clear()
                self._buffer_first_ns = None
                return partial, first_ns, None, False, False

    def take_buffer(self, limit: int) -> tuple[bytes, int]:
        """Take at most `limit` already-buffered bytes and report discarded count."""
        count = min(max(0, limit), len(self._buffer))
        result = bytes(self._buffer[:count])
        remaining = len(self._buffer) - count
        del self._buffer[:]
        self._buffer_first_ns = None
        return result, remaining

    def read_chunk(self, deadline: float) -> bytes:
        if not self._buffer and not self._fill(deadline):
            return b""
        count = min(self._max_read_bytes, len(self._buffer))
        chunk = bytes(self._buffer[:count])
        del self._buffer[:count]
        if not self._buffer:
            self._buffer_first_ns = None
        return chunk

    def read_available_chunk(self) -> bytes:
        """Return already available bytes without waiting on the serial timeout."""
        if self._buffer:
            count = min(self._max_read_bytes, len(self._buffer))
            chunk = bytes(self._buffer[:count])
            del self._buffer[:count]
            if not self._buffer:
                self._buffer_first_ns = None
            return chunk
        waiting = int(getattr(self._ser, "in_waiting", 0) or 0)
        if not waiting:
            return b""
        return self._ser.read(min(self._max_read_bytes, waiting))


def _frame_prefix_length(wire: bytes, expected_frames: int) -> int:
    """Return the exact clean S26B prefix length or reject misplaced bytes."""
    offset = 0
    for sequence in range(expected_frames):
        if len(wire) - offset < HEADER.size:
            raise ValueError("wire ends before the complete expected S26B frame prefix")
        magic, version, _kind, frame_sequence, _device_us, payload_len = HEADER.unpack_from(
            wire, offset
        )
        if (magic != MAGIC or version != VERSION or frame_sequence != sequence
                or payload_len > 512):
            raise ValueError("wire contains non-frame bytes or ordering loss before RX_END")
        frame_bytes = HEADER.size + payload_len + TRAILER.size
        if len(wire) - offset < frame_bytes:
            raise ValueError("wire ends inside the expected S26B frame prefix")
        offset += frame_bytes
    strict = FrameParser(max_buffer=max(1 << 20, offset + 1))
    strict.feed(wire[:offset])
    if (strict.stats.frames_ok != expected_frames or strict.buffer
            or strict.stats.crc_errors or strict.stats.malformed
            or strict.stats.resync_bytes or strict.stats.sequence_gaps
            or strict.stats.duplicate_or_reordered):
        raise ValueError("S26B frame prefix contains corruption or non-frame bytes")
    return offset


def _terminal_line_from_stream(reader: _TimedSerialReader, wire: bytearray,
                               expected_frames: int,
                               timeout_s: float = 1.5,
                               on_valid_terminal: Callable[[bytes], None] | None = None
                               ) -> bytes:
    """Read only a framed post-payload status line; never scan binary payload bytes."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        payload_end = _frame_prefix_length(wire, expected_frames)
        tail = bytes(wire[payload_end:])
        if tail:
            if tail.startswith(b"ERR "):
                newline = tail.find(b"\n")
                if newline >= 0:
                    raise RxRawreg023Error(
                        "receiver emitted a framed post-payload error line: "
                        + tail[:newline].decode("ascii", errors="replace")
                    )
                if len(tail) > MAX_CONTROL_LINE_BYTES:
                    raise ValueError("post-payload error line exceeded its bounded size")
            elif tail.startswith(b"RX_END radio="):
                newline = tail.find(b"\n")
                if newline >= 0:
                    line = tail[:newline + 1]
                    parse_rx_end_023(line, require_timing=True)
                    if on_valid_terminal is not None:
                        on_valid_terminal(line)
                    if newline != len(tail) - 1:
                        raise ValueError("bytes follow the terminal .2.3 RX_END line")
                    _require_post_terminal_quiet(reader, wire)
                    return line
                if len(tail) > MAX_CONTROL_LINE_BYTES:
                    raise ValueError("post-payload RX_END line exceeded its bounded size")
            elif (not b"RX_END radio=".startswith(tail)
                  and not b"ERR ".startswith(tail)):
                raise ValueError("post-payload bytes do not begin a known RX_END or ERR line")
        chunk = reader.read_chunk(deadline)
        if chunk:
            if len(wire) + len(chunk) > MAX_CAPTURE_WIRE_BYTES:
                wire.extend(chunk[:MAX_CAPTURE_WIRE_BYTES - len(wire)])
                raise ValueError("post-payload wire exceeded the bounded capture size")
            wire.extend(chunk)
    raise TimeoutError("timed out waiting for the terminal .2.3 RX_END line")


def _require_post_terminal_quiet(reader: _TimedSerialReader, wire: bytearray) -> None:
    """Reject and retain any UART bytes observed for five serial read timeouts."""
    deadline = time.monotonic() + POST_TERMINAL_QUIET_WINDOW_S
    while time.monotonic() < deadline:
        chunk = reader.read_available_chunk()
        if not chunk:
            time.sleep(min(0.0005, max(0.0, deadline - time.monotonic())))
            continue
        remaining = MAX_CAPTURE_WIRE_BYTES - len(wire)
        if remaining > 0:
            wire.extend(chunk[:remaining])
        raise ValueError(
            "bytes arrived after the terminal .2.3 RX_END line during the "
            f"{POST_TERMINAL_QUIET_WINDOW_S * 1000:g} ms quiet window"
        )


def _replay_frames(begin: Mapping[str, Any], frames: list[Frame]) -> dict[str, Any]:
    replay = replay_raw_register_frames(begin, frames)
    if replay.get("result") != "PASS":
        raise ValueError("independent raw-register arithmetic replay failed")
    return replay


def _atomic_json(path: Path, value: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8", newline="\n")
    temp.replace(path)


def _observation_record(raw: bytes, first_ns: int | None, complete_ns: int | None,
                       complete: bool, truncated: bool) -> dict[str, Any]:
    """Retain exact bounded control-line bytes and their host observation times."""
    return {
        "complete": complete,
        "truncated": truncated,
        "raw_bytes_b64": base64.b64encode(raw).decode("ascii"),
        "observed_bytes": len(raw),
        "first_byte_perf_counter_ns": first_ns,
        "line_complete_perf_counter_ns": complete_ns,
        "line_ascii": raw.decode("ascii", errors="replace").rstrip("\r\n")
        if complete else None,
    }


def _exception_record(stage: str, exc: Exception) -> dict[str, str]:
    return {
        "stage": stage,
        "type": type(exc).__name__,
        "message": str(exc)[:512],
        "timed_out": isinstance(exc, TimeoutError),
    }


def _cleanup_failure(stage: str, exc: Exception, message: str) -> dict[str, str]:
    """Keep cleanup diagnostics useful without retaining serial/device details."""
    return {"stage": stage, "type": type(exc).__name__, "message": message}


def _receiver_cleanup_023(port: str) -> dict[str, Any]:
    """Issue one bounded DISARM and require its exact ACK plus fresh INFO/off."""
    receipt: dict[str, Any] = {
        "schema": "sdr8266-rxrawreg-023-receiver-cleanup-v1",
        "result": "IN_PROGRESS",
        "required": True,
        "baud": SERIAL_BAUD,
        "disarm_command": "RX DISARM",
        "disarm_command_attempted": False,
        "disarm_response_result": "NOT-OBSERVED",
        "disarm_response": None,
        "input_buffer_reset_result": "NOT-RUN",
        "info_readback_result": "NOT-RUN",
        "info_status": None,
        "failure": None,
    }
    info_ok = False
    ack_ok = False
    try:
        with _connect(port, SERIAL_BAUD, timeout=0.25) as ser:
            try:
                ser.reset_input_buffer()
            except Exception as exc:
                receipt["input_buffer_reset_result"] = "FAIL"
                receipt["input_buffer_reset_failure"] = _cleanup_failure(
                    "input-buffer reset", exc,
                    "cleanup input buffer could not be reset",
                )
            else:
                receipt["input_buffer_reset_result"] = "PASS"

            receipt["disarm_command_attempted"] = True
            try:
                command = b"RX DISARM\n"
                written = ser.write(command)
                if written != len(command):
                    raise OSError("short serial write")
            except Exception as exc:
                receipt["disarm_response_result"] = "FAIL"
                receipt["failure"] = _cleanup_failure(
                    "RX DISARM write", exc,
                    "the single RX DISARM command did not complete",
                )
            else:
                try:
                    response = ser.readline().decode("ascii", errors="strict").strip()
                    if response == "RX_DISARMED radio=off":
                        receipt["disarm_response"] = response
                        receipt["disarm_response_result"] = "PASS"
                        ack_ok = True
                    else:
                        receipt["disarm_response_result"] = "FAIL"
                        receipt["failure"] = {
                            "stage": "RX DISARM response",
                            "type": "ValueError",
                            "message": "receiver did not return the exact radio-off acknowledgment",
                        }
                except Exception as exc:
                    receipt["disarm_response_result"] = "FAIL"
                    receipt["failure"] = _cleanup_failure(
                        "RX DISARM response", exc,
                        "the exact radio-off acknowledgment was not observed",
                    )

            try:
                info = validate_device_info_023(_rx_info(ser, timeout_s=1.0))
                safe_fields = (
                    "firmware", "version", "chip", "cpu_mhz", "flash_bytes",
                    "serial_baud", "radio", "sdk_mode_off_readback",
                )
                receipt["info_status"] = {key: info.get(key) for key in safe_fields}
                receipt["info_readback_result"] = "PASS"
                info_ok = True
            except Exception as exc:
                receipt["info_readback_result"] = "FAIL"
                if receipt["failure"] is None:
                    receipt["failure"] = _cleanup_failure(
                        "INFO readback", exc,
                        "fresh .2.3 INFO did not verify the receiver radio off",
                    )
    except Exception as exc:
        if receipt["failure"] is None:
            receipt["failure"] = _cleanup_failure(
                "serial connection", exc,
                "receiver cleanup could not open or use the selected serial endpoint",
            )
        if receipt["info_readback_result"] == "NOT-RUN":
            receipt["info_readback_result"] = "FAIL"

    receipt["result"] = "PASS" if ack_ok and info_ok else "FAIL"
    return receipt


def capture_rawreg_023(port: str, device_alias: str, output_prefix: str | Path,
                       owned_source_label: str, *,
                       build_receipt_path: str | Path,
                       flash_receipt_path: str | Path,
                       one_shot_freeze_path: str | Path,
                       ci_qualification_path: str | Path) -> dict[str, Any]:
    """Run one fixed .2.3 capture with a 25 ms post-RX_END quiet check."""
    prefix = Path(output_prefix)
    if prefix.resolve() != FIXED_CAPTURE_PREFIX.resolve():
        raise ValueError(f".2.3 capture output prefix is fixed at {FIXED_CAPTURE_PREFIX}")
    if device_alias != "Board C/right Wemos D1 mini":
        raise ValueError(".2.3 capture receiver identity is fixed to Board C/right Wemos D1 mini")
    expected_image_sha256, provenance, host_provenance = _verify_capture_provenance(
        port=port, build_receipt_path=build_receipt_path,
        flash_receipt_path=flash_receipt_path,
        one_shot_freeze_path=one_shot_freeze_path,
        ci_qualification_path=ci_qualification_path,
    )
    if not _SHA256_RE.fullmatch(expected_image_sha256):
        raise ValueError("verified candidate build lacks a valid image SHA-256")
    ci_run_ids = host_provenance.get("hosted_ci_run_ids")
    wire_path = append_suffix(prefix, ".s26wire")
    receipt_path = append_suffix(prefix, ".capture.json")
    if wire_path.exists() or receipt_path.exists():
        raise FileExistsError(".2.3 capture output already exists; choose a new prefix")

    attempt_lock = _reserve_one_shot_attempt(
        port=port, device_alias=device_alias, output_prefix=prefix,
        image_sha256=expected_image_sha256,
        firmware_provenance=provenance,
        host_provenance=host_provenance,
    )
    validate_candidate(port)
    wire = bytearray()
    parser = FrameParser(max_buffer=1 << 20)
    frames: list[Frame] = []
    info: dict[str, Any] | None = None
    preparation: dict[str, Any] | None = None
    reader: _TimedSerialReader | None = None
    prepare_attempted = False
    command_attempted = False
    command_write_returned = False
    receiver_off_confirmed = False
    stage = "connect"
    failure: dict[str, Any] | None = None
    accept_line: bytes | None = None
    begin_line: bytes | None = None
    terminal_line: bytes | None = None
    post_terminal_quiet_result = "NOT-RUN"
    accept_observation: dict[str, Any] | None = None
    begin_observation: dict[str, Any] | None = None
    accept: dict[str, Any] | None = None
    begin: dict[str, Any] | None = None
    diagnostic: dict[str, Any] | None = None
    sample_timing: dict[str, Any] | None = None
    raw_replay: dict[str, Any] | None = None
    host_timing: dict[str, Any] | None = None
    write_start_ns: int | None = None
    write_complete_ns: int | None = None
    write_start_monotonic: float | None = None
    write_complete_monotonic: float | None = None
    accept_gate = "NOT-OBSERVED"
    begin_gate = "NOT-OBSERVED"
    accept_elapsed_ns: int | None = None
    begin_elapsed_ns: int | None = None
    extra_partial = b""
    extra_partial_discarded = 0
    capture_data_status = "NOT-STARTED"

    def confirm_receiver_off(line: bytes) -> None:
        nonlocal receiver_off_confirmed
        diagnostic = parse_rx_end_023(line, require_timing=True)
        receiver_off_confirmed = diagnostic.get("radio") == "off"

    try:
        with _connect(port, SERIAL_BAUD, timeout=SERIAL_READ_TIMEOUT_S) as ser:
            stage = "INFO"
            info = validate_device_info_023(_rx_info(ser))
            ser.reset_input_buffer()
            reader = _TimedSerialReader(ser)
            stage = "RX_PREPARE"
            prepare_attempted = True
            ser.write(f"RX PREPARE {CHANNEL}\n".encode("ascii"))
            prepare_line, _prepare_first_ns, _prepare_complete_ns = reader.readline(
                time.monotonic() + 2.0
            )
            preparation = parse_rx_prepared(
                prepare_line.decode("ascii", errors="strict").strip(),
                CHANNEL, info, requested_profile=RX_GAIN_PROFILE_FIXED,
            )

            command = (f"RX CAPTURE_RAWREG {CHANNEL} {SAMPLE_COUNT} "
                       f"{WINDOW_K} {DECIMATION}\n").encode("ascii")
            stage = "RX_CAPTURE_RAWREG write"
            command_attempted = True
            write_start_ns = time.perf_counter_ns()
            write_start_monotonic = time.monotonic()
            ser.write(command)
            command_write_returned = True
            write_complete_ns = time.perf_counter_ns()
            write_complete_monotonic = time.monotonic()

            observation_deadline = write_complete_monotonic + HEADER_OBSERVATION_TIMEOUT_S
            stage = "RX_ACCEPT observation"
            (accept_line, accept_first_ns, accept_complete_ns,
             accept_complete, accept_truncated) = reader.readline_observation(
                observation_deadline
            )
            accept_observation = _observation_record(
                accept_line, accept_first_ns, accept_complete_ns,
                accept_complete, accept_truncated,
            )
            if not accept_complete:
                elapsed = max(0, time.perf_counter_ns() - write_start_ns)
                accept_elapsed_ns = elapsed
                accept_gate = "FAIL" if elapsed > HOST_GATE_NS else "NOT-OBSERVED"
                begin_gate = "FAIL" if elapsed > HOST_GATE_NS else "NOT-OBSERVED"
                failure = {
                    "stage": "RX_ACCEPT observation",
                    "type": "TimeoutError",
                    "message": "no complete RX_ACCEPT line arrived before the bounded observation deadline",
                    "timed_out": True,
                }
                extra_partial, extra_partial_discarded = reader.take_buffer(
                    MAX_CAPTURE_WIRE_BYTES
                )
            else:
                accept_elapsed_ns = accept_complete_ns - write_start_ns
                accept_gate = "PASS" if accept_elapsed_ns <= HOST_GATE_NS else "FAIL"
                try:
                    accept = parse_rx_accept(accept_line)
                    if not accept_line.startswith(b"RX_ACCEPT_RAWREG"):
                        raise ValueError(".2.3 response did not begin with RX_ACCEPT_RAWREG")
                except Exception as exc:
                    failure = _exception_record("RX_ACCEPT validation", exc)
                    begin_gate = "FAIL" if accept_elapsed_ns > HOST_GATE_NS else "NOT-OBSERVED"
                else:
                    stage = "RX_BEGIN observation"
                    (begin_line, begin_first_ns, begin_complete_ns,
                     begin_complete, begin_truncated) = reader.readline_observation(
                        observation_deadline
                    )
                    begin_observation = _observation_record(
                        begin_line, begin_first_ns, begin_complete_ns,
                        begin_complete, begin_truncated,
                    )
                    if not begin_complete:
                        elapsed = max(0, time.perf_counter_ns() - write_complete_ns)
                        begin_elapsed_ns = elapsed
                        begin_gate = "FAIL" if elapsed > HOST_GATE_NS else "NOT-OBSERVED"
                        failure = {
                            "stage": "RX_BEGIN observation",
                            "type": "TimeoutError",
                            "message": "no complete RX_BEGIN line arrived before the bounded observation deadline",
                            "timed_out": True,
                        }
                        extra_partial, extra_partial_discarded = reader.take_buffer(
                            MAX_CAPTURE_WIRE_BYTES
                        )
                    else:
                        begin_elapsed_ns = begin_complete_ns - write_complete_ns
                        begin_gate = "PASS" if begin_elapsed_ns <= HOST_GATE_NS else "FAIL"
                        try:
                            if not begin_line.startswith(b"RX_BEGIN_RAWREG "):
                                raise ValueError(
                                    f".2.3 response did not contain RX_BEGIN_RAWREG: {begin_line!r}"
                                )
                            begin = parse_rx_begin(begin_line)
                            if (begin["channel"] != CHANNEL
                                    or begin["sample_count"] != SAMPLE_COUNT
                                    or begin["window_k"] != WINDOW_K
                                    or begin["decimation"] != DECIMATION
                                    or begin["cpu_mhz"] != CPU_MHZ
                                    or begin["pll_offset_units"] != 0
                                    or begin.get("rawreg_command_accept_ccount")
                                    != accept["ccount"]
                                    or begin["frames"] != 27):
                                raise ValueError(
                                    ".2.3 RX_BEGIN fields differ from the fixed profile or ACK"
                                )
                            assert accept_first_ns is not None
                            assert accept_complete_ns is not None
                            assert begin_first_ns is not None
                            assert begin_complete_ns is not None
                            host_timing = _measure_host_timing(
                                write_start_ns=write_start_ns,
                                write_complete_ns=write_complete_ns,
                                accept_first_byte_ns=accept_first_ns,
                                accept_complete_ns=accept_complete_ns,
                                begin_first_byte_ns=begin_first_ns,
                                begin_complete_ns=begin_complete_ns,
                            )
                        except Exception as exc:
                            failure = _exception_record("RX_BEGIN validation", exc)
                        else:
                            stage = "S26B frame transfer"
                            capture_data_status = "INCOMPLETE"
                            transfer_deadline = time.monotonic() + TRANSFER_TIMEOUT_S
                            while (parser.stats.frames_ok < begin["frames"]
                                   and time.monotonic() < transfer_deadline):
                                chunk = reader.read_chunk(transfer_deadline)
                                if not chunk:
                                    continue
                                remaining = MAX_CAPTURE_WIRE_BYTES - len(wire)
                                if remaining <= 0:
                                    failure = {
                                        "stage": stage,
                                        "type": "ValueError",
                                        "message": "capture wire exceeded its bounded size",
                                        "timed_out": False,
                                    }
                                    break
                                wire.extend(chunk[:remaining])
                                bounded_chunk = chunk[:remaining]
                                try:
                                    frame_prefix_end = _frame_prefix_length(
                                        bytes(wire), begin["frames"]
                                    )
                                except ValueError:
                                    # Until a complete clean prefix is available, feed
                                    # every new byte so corruption/resynchronization is
                                    # recorded by the live parser.
                                    parser_input = bounded_chunk
                                else:
                                    prior_wire_bytes = len(wire) - len(bounded_chunk)
                                    parser_input = bounded_chunk[
                                        :max(0, frame_prefix_end - prior_wire_bytes)
                                    ]
                                frames.extend(parser.feed(parser_input))
                                if len(chunk) > remaining:
                                    failure = {
                                        "stage": stage,
                                        "type": "ValueError",
                                        "message": "capture wire exceeded its bounded size",
                                        "timed_out": False,
                                    }
                                    break
                            if failure is None and parser.stats.frames_ok != begin["frames"]:
                                failure = {
                                    "stage": stage,
                                    "type": "TimeoutError",
                                    "message": (
                                        f"frame transfer timed out at "
                                        f"{parser.stats.frames_ok}/{begin['frames']} frames"
                                    ),
                                    "timed_out": True,
                                }
                            if failure is None:
                                stage = "RX_END observation"
                                terminal_line = _terminal_line_from_stream(
                                    reader, wire, begin["frames"],
                                    on_valid_terminal=confirm_receiver_off,
                                )
                                post_terminal_quiet_result = "PASS"
                                diagnostic = parse_rx_end_023(
                                    terminal_line, require_timing=True
                                )
                                receiver_off_confirmed = diagnostic.get("radio") == "off"
                                capture_data_status = "COMPLETE"
                                if diagnostic["reported_cpu_mhz"] != CPU_MHZ:
                                    raise ValueError(
                                        "RX_END CPU MHz differs from live INFO and the pinned build"
                                    )
                                if (parser.stats.crc_errors or parser.stats.sequence_gaps
                                        or parser.stats.duplicate_or_reordered
                                        or parser.stats.malformed
                                        or parser.stats.resync_bytes
                                        or [frame.sequence for frame in frames]
                                        != list(range(begin["frames"]))):
                                    raise ValueError(
                                        ".2.3 S26B frames failed CRC, ordering, or completeness"
                                    )
                                sample_timing = validate_sample_ccount(
                                    begin, frames, accept["ccount"]
                                )
                                if (diagnostic["ccount_u32"]["last_iq"]
                                        != sample_timing["last_iq_ccount_u32"]):
                                    raise ValueError(
                                        "RX_END last-IQ CCOUNT differs from the final IQ record"
                                    )
                                raw_replay = _replay_frames(begin, frames)
    except Exception as exc:
        if (stage == "RX_END observation"
                and ("bytes follow the terminal .2.3 RX_END line" in str(exc)
                     or "bytes arrived after the terminal .2.3 RX_END line" in str(exc))):
            post_terminal_quiet_result = "FAIL"
        if (command_attempted or prepare_attempted) and failure is None:
            failure = _exception_record(stage, exc)
        elif not command_attempted and not prepare_attempted:
            raise

    if not command_attempted and not prepare_attempted:
        raise RuntimeError("capture command was not attempted")
    if reader is not None:
        pending, discarded = reader.take_buffer(MAX_CAPTURE_WIRE_BYTES - len(extra_partial))
        extra_partial += pending
        extra_partial_discarded += discarded

    if prepare_attempted and not receiver_off_confirmed:
        receiver_cleanup = _receiver_cleanup_023(port)
    else:
        receiver_cleanup = {
            "schema": "sdr8266-rxrawreg-023-receiver-cleanup-v1",
            "result": "NOT-REQUIRED",
            "required": False,
            "baud": SERIAL_BAUD,
            "disarm_command": "RX DISARM",
            "disarm_command_attempted": False,
            "disarm_response_result": "NOT-REQUIRED",
            "disarm_response": None,
            "input_buffer_reset_result": "NOT-REQUIRED",
            "info_readback_result": "NOT-REQUIRED",
            "info_status": None,
            "failure": None,
            "reason": (
                "valid RX_END radio=off was confirmed"
                if receiver_off_confirmed else "RX_PREPARE was not attempted"
            ),
        }

    if accept_gate == "NOT-OBSERVED" and write_start_ns is not None:
        elapsed = max(0, time.perf_counter_ns() - write_start_ns)
        if elapsed > HOST_GATE_NS:
            accept_gate = "FAIL"
    if begin_gate == "NOT-OBSERVED" and write_complete_ns is not None:
        elapsed = max(0, time.perf_counter_ns() - write_complete_ns)
        if elapsed > HOST_GATE_NS:
            begin_gate = "FAIL"
            if begin_elapsed_ns is None:
                begin_elapsed_ns = elapsed
    gate_result = (
        "FAIL" if "FAIL" in (accept_gate, begin_gate)
        else "PASS" if accept_gate == begin_gate == "PASS"
        else "INCONCLUSIVE"
    )
    if failure is None and capture_data_status == "COMPLETE" and gate_result == "PASS":
        result = "PASS"
    elif gate_result == "FAIL" or (failure is not None and not failure.get("timed_out")):
        result = "FAIL"
    else:
        result = "INCONCLUSIVE"

    wire_bytes = bytes(wire)
    wire_sha256 = hashlib.sha256(wire_bytes).hexdigest()
    wire_path.parent.mkdir(parents=True, exist_ok=True)
    wire_path.write_bytes(wire_bytes)
    receipt: dict[str, Any] = {
        "schema": "sdr8266-iqest-raw-register-023-capture-v1",
        "result": result,
        "claim_class": "PHYSICAL-CAPTURE",
        "capture_data_status": capture_data_status,
        "failure": failure,
        "device_alias": device_alias,
        "port": port.upper(),
        "firmware": info,
        "firmware_identity_expected": {
            "version": FIRMWARE_VERSION,
            "cpu_mhz": CPU_MHZ,
            "serial_baud": SERIAL_BAUD,
            "flash_bytes": FLASH_BYTES,
            "chip": "ESP8266EX",
            "image_sha256": expected_image_sha256.upper(),
        },
        "firmware_readback_provenance": provenance,
        "attempt_lock": attempt_lock,
        "host_execution_provenance": {
            **host_provenance,
            "execution_counts": {
                "capture_attempts": int(command_attempted),
                "retries": 0,
                "tx_commands": 0,
            },
        },
        "capture_profile": {
            "channel": CHANNEL,
            "sample_count": SAMPLE_COUNT,
            "window_k": WINDOW_K,
            "decimation": DECIMATION,
            "pll_offset_units": 0,
        },
        "owned_source_label": owned_source_label,
        "receiver_preparation": preparation,
        "receiver_cleanup": receiver_cleanup,
        "capture_command_attempted": command_attempted,
        "capture_command_write_returned": command_write_returned,
        "rx_accept_observation": accept_observation,
        "rx_begin_observation": begin_observation,
        "rx_accept_line": accept_line.decode("ascii", errors="replace").strip()
        if accept_observation and accept_observation["complete"] else None,
        "rx_begin_line": begin_line.decode("ascii", errors="replace").strip()
        if begin_observation and begin_observation["complete"] else None,
        "rx_end_line": terminal_line.decode("ascii", errors="replace").strip()
        if terminal_line else None,
        "post_terminal_quiet_check": {
            "window_ns": int(POST_TERMINAL_QUIET_WINDOW_S * 1_000_000_000),
            "result": post_terminal_quiet_result,
            "observed_tail_retention": (
                "appended to raw wire up to the existing 64 KiB capture bound"
            ),
            "scope": (
                f"Rejects and appends bytes observed for "
                f"{POST_TERMINAL_QUIET_WINDOW_S * 1000:g} ms after a valid RX_END. "
                "Bytes arriving after that bounded window are not covered."
            ),
        },
        "host_gate": {
            "limit_ns": HOST_GATE_NS,
            "rx_accept": accept_gate,
            "rx_accept_elapsed_ns": accept_elapsed_ns,
            "rx_begin": begin_gate,
            "rx_begin_elapsed_ns": begin_elapsed_ns,
            "result": gate_result,
            "observation_timeout_s": HEADER_OBSERVATION_TIMEOUT_S,
        },
        "host_timing": host_timing,
        "receiver_sample_timing": sample_timing,
        "raw_register_timing_diagnostic": diagnostic,
        "raw_register_replay": raw_replay,
        "frame_stats": {
            "expected": begin.get("frames") if begin else None,
            "valid": parser.stats.frames_ok,
            "crc_errors": parser.stats.crc_errors,
            "sequence_gaps": parser.stats.sequence_gaps,
            "duplicate_or_reordered": parser.stats.duplicate_or_reordered,
            "malformed": parser.stats.malformed,
            "resync_bytes": parser.stats.resync_bytes,
        },
        "raw_wire_file": wire_path.name,
        "raw_wire_sha256": wire_sha256,
        "raw_wire_bytes": len(wire_bytes),
        "partial_observation_tail_b64": base64.b64encode(extra_partial).decode("ascii"),
        "partial_observation_tail_bytes": len(extra_partial),
        "partial_observation_tail_discarded_bytes": extra_partial_discarded,
        "terminal_acknowledgment_received": terminal_line is not None,
        "radio_off_before_serial_transfer": bool(begin_observation
                                                   and begin_observation["complete"]),
        "scope": (
            "Finite receiver capture with exact application-transform replay. "
            "The 200 ms host gate remains fixed; a late observation fails that gate "
            "but the bounded radio-off payload is still preserved and drained when "
            "RX_BEGIN supplies a valid frame count. RX_END CCOUNT values remain "
            "receiver-local diagnostics, not calibrated RF or sample time."
        ),
    }
    _atomic_json(receipt_path, receipt)
    return receipt


def replay_capture_023(capture_path: str | Path) -> dict[str, Any]:
    """Independently replay a saved .2.3 wire and verify retained terminal telemetry."""
    capture_path = Path(capture_path).resolve()
    receipt = json.loads(capture_path.read_text(encoding="utf-8"))
    if not isinstance(receipt, dict) or receipt.get("schema") != (
            "sdr8266-iqest-raw-register-023-capture-v1"):
        raise ValueError("capture receipt is not the .2.3 raw-register schema")
    identity = receipt.get("firmware_identity_expected")
    if (not isinstance(identity, dict) or identity.get("version") != FIRMWARE_VERSION
            or identity.get("serial_baud") != SERIAL_BAUD
            or identity.get("cpu_mhz") != CPU_MHZ):
        raise ValueError("capture receipt does not bind the .2.3/460800 candidate")
    wire_name = receipt.get("raw_wire_file")
    if not isinstance(wire_name, str) or Path(wire_name).name != wire_name:
        raise ValueError("capture receipt has an unsafe raw wire filename")
    wire_path = capture_path.parent / wire_name
    wire = wire_path.read_bytes()
    wire_sha256 = hashlib.sha256(wire).hexdigest()
    if wire_sha256 != receipt.get("raw_wire_sha256"):
        raise ValueError("raw wire SHA-256 differs from the capture receipt")
    terminal_line = extract_rx_end_line(wire)
    diagnostic = parse_rx_end_023(terminal_line, require_timing=True)
    if diagnostic != receipt.get("raw_register_timing_diagnostic"):
        raise ValueError("terminal CCOUNT telemetry differs from the saved capture receipt")
    begin_line = receipt.get("rx_begin_line")
    if not isinstance(begin_line, str):
        raise ValueError("capture receipt has no RX_BEGIN line")
    begin = parse_rx_begin(begin_line.encode("ascii") + b"\n")
    frame_wire = wire[:wire.rfind(b"RX_END radio=")]
    parser = FrameParser(max_buffer=max(1 << 20, len(frame_wire) + 1))
    frames = parser.feed(frame_wire)
    if (parser.buffer or parser.stats.frames_ok != begin["frames"]
            or parser.stats.crc_errors or parser.stats.sequence_gaps
            or parser.stats.duplicate_or_reordered or parser.stats.malformed
            or parser.stats.resync_bytes
            or [frame.sequence for frame in frames] != list(range(begin["frames"]))):
        raise ValueError("offline .2.3 wire frame integrity gate failed")
    replay = _replay_frames(begin, frames)
    sample_timing = validate_sample_ccount(
        begin, frames, int(begin["rawreg_command_accept_ccount"])
    )
    if diagnostic["ccount_u32"]["last_iq"] != sample_timing["last_iq_ccount_u32"]:
        raise ValueError("offline RX_END last-IQ CCOUNT differs from the IQ frame")
    return {
        "schema": "sdr8266-iqest-raw-register-023-replay-v1",
        "result": "PASS",
        "claim_class": "OFFLINE-REPLAY",
        "capture_receipt_sha256": hashlib.sha256(capture_path.read_bytes()).hexdigest(),
        "raw_wire_sha256": wire_sha256,
        "frame_count": parser.stats.frames_ok,
        "raw_register_replay": replay,
        "receiver_sample_timing": sample_timing,
        "raw_register_timing_diagnostic": diagnostic,
        "scope": "Offline integrity, application-transform replay and device-local timing cross-check only.",
    }
