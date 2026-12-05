"""Versioned host adapter for the isolated ESP8266 raw-register 0.2.3 image."""

from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any, Mapping

from .artifacts import append_suffix
from .iqest_raw_replay import replay_raw_register_frames
from .protocol import (Frame, FrameParser, KIND_IQ_CF32, KIND_IQ_E4_U32,
                       KIND_IQ_RAW_REGISTER_U32X3)
from .rxwire import (_rx_info, parse_rx_accept, parse_rx_begin,
                     parse_rx_prepared, RX_GAIN_PROFILE_FIXED)
from .serialbench import _connect, validate_candidate

FIRMWARE_VERSION = "0.2.3-rawreg"
SERIAL_BAUD = 460800
CPU_MHZ = 160
FLASH_BYTES = 4 * 1024 * 1024
CHANNEL = 1
SAMPLE_COUNT = 64
WINDOW_K = 11
DECIMATION = 16
HOST_GATE_NS = 200_000_000
TRANSFER_TIMEOUT_S = 5.0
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


class RxRawreg023Error(RuntimeError):
    """A pinned .2.3 capture or receipt validation failed."""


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
    if accept_elapsed > HOST_GATE_NS:
        raise ValueError("RX_ACCEPT line exceeded the frozen 200 ms host gate")
    if begin_elapsed > HOST_GATE_NS:
        raise ValueError("RX_BEGIN line exceeded the frozen 200 ms post-acquisition host gate")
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

    def _fill(self, deadline: float) -> bool:
        while time.monotonic() < deadline:
            waiting = int(getattr(self._ser, "in_waiting", 0) or 0)
            size = min(self._max_read_bytes, waiting) if waiting else 1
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
        while True:
            newline = self._buffer.find(b"\n")
            if newline >= 0:
                line = bytes(self._buffer[:newline + 1])
                del self._buffer[:newline + 1]
                first_ns = self._buffer_first_ns or time.perf_counter_ns()
                complete_ns = time.perf_counter_ns()
                if not self._buffer:
                    self._buffer_first_ns = None
                return line, first_ns, complete_ns
            if not self._fill(deadline):
                raise TimeoutError("timed out waiting for a complete receiver line")

    def read_chunk(self, deadline: float) -> bytes:
        if not self._buffer and not self._fill(deadline):
            return b""
        count = min(self._max_read_bytes, len(self._buffer))
        chunk = bytes(self._buffer[:count])
        del self._buffer[:count]
        if not self._buffer:
            self._buffer_first_ns = None
        return chunk


def _terminal_line_from_stream(reader: _TimedSerialReader, wire: bytearray,
                               timeout_s: float = 1.5) -> bytes:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        start = wire.rfind(b"RX_END radio=")
        if start >= 0:
            end = wire.find(b"\n", start)
            if end >= 0:
                if end != len(wire) - 1:
                    raise ValueError("bytes follow the terminal .2.3 RX_END line")
                line = bytes(wire[start:end + 1])
                parse_rx_end_023(line, require_timing=True)
                return line
        if b"ERR " in wire[-256:]:
            raise RxRawreg023Error("receiver emitted an error after the finite payload")
        chunk = reader.read_chunk(deadline)
        if chunk:
            wire.extend(chunk)
    raise TimeoutError("timed out waiting for the terminal .2.3 RX_END line")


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


def capture_rawreg_023(port: str, device_alias: str, output_prefix: str | Path,
                       expected_image_sha256: str,
                       firmware_readback_provenance: Mapping[str, Any],
                       owned_source_label: str) -> dict[str, Any]:
    """Run one fixed, finite raw-register capture using the .2.3/460800 profile."""
    if not _SHA256_RE.fullmatch(expected_image_sha256):
        raise ValueError("expected .2.3 image SHA-256 must contain 64 hexadecimal digits")
    provenance = dict(firmware_readback_provenance)
    if provenance.get("image_sha256", "").upper() != expected_image_sha256.upper():
        raise ValueError("firmware readback provenance does not bind the expected .2.3 image")
    prefix = Path(output_prefix)
    wire_path = append_suffix(prefix, ".s26wire")
    receipt_path = append_suffix(prefix, ".capture.json")
    if wire_path.exists() or receipt_path.exists():
        raise FileExistsError(".2.3 capture output already exists; choose a new prefix")

    validate_candidate(port)
    wire = bytearray()
    parser = FrameParser(max_buffer=1 << 20)
    frames: list[Frame] = []
    with _connect(port, SERIAL_BAUD, timeout=0.005) as ser:
        info = validate_device_info_023(_rx_info(ser))
        ser.reset_input_buffer()
        reader = _TimedSerialReader(ser)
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
        write_start_ns = time.perf_counter_ns()
        write_start_monotonic = time.monotonic()
        ser.write(command)
        write_complete_ns = time.perf_counter_ns()
        write_complete_monotonic = time.monotonic()

        accept_line, accept_first_ns, accept_complete_ns = reader.readline(
            write_start_monotonic + HOST_GATE_NS / 1_000_000_000
        )
        accept = parse_rx_accept(accept_line)
        if accept_line.startswith(b"RX_ACCEPT_RAWREG") is False:
            raise ValueError(".2.3 response did not begin with RX_ACCEPT_RAWREG")
        if accept_complete_ns - write_start_ns > HOST_GATE_NS:
            raise ValueError("RX_ACCEPT line exceeded the frozen 200 ms host gate")

        begin_line, begin_first_ns, begin_complete_ns = reader.readline(
            write_complete_monotonic + HOST_GATE_NS / 1_000_000_000
        )
        if begin_complete_ns - write_complete_ns > HOST_GATE_NS:
            raise ValueError("RX_BEGIN line exceeded the frozen 200 ms post-acquisition host gate")
        if not begin_line.startswith(b"RX_BEGIN_RAWREG "):
            raise ValueError(f".2.3 response did not contain RX_BEGIN_RAWREG: {begin_line!r}")
        begin = parse_rx_begin(begin_line)
        if (begin["channel"] != CHANNEL or begin["sample_count"] != SAMPLE_COUNT
                or begin["window_k"] != WINDOW_K or begin["decimation"] != DECIMATION
                or begin["cpu_mhz"] != CPU_MHZ or begin["pll_offset_units"] != 0
                or begin.get("rawreg_command_accept_ccount") != accept["ccount"]):
            raise ValueError(".2.3 RX_BEGIN fields differ from the fixed capture profile or ACK")
        host_timing = validate_host_timing(
            write_start_ns=write_start_ns,
            write_complete_ns=write_complete_ns,
            accept_first_byte_ns=accept_first_ns,
            accept_complete_ns=accept_complete_ns,
            begin_first_byte_ns=begin_first_ns,
            begin_complete_ns=begin_complete_ns,
        )

        transfer_deadline = time.monotonic() + TRANSFER_TIMEOUT_S
        while parser.stats.frames_ok < begin["frames"] and time.monotonic() < transfer_deadline:
            chunk = reader.read_chunk(transfer_deadline)
            if not chunk:
                continue
            wire.extend(chunk)
            frames.extend(parser.feed(chunk))
        if parser.stats.frames_ok != begin["frames"]:
            raise TimeoutError(
                f".2.3 transfer ended at {parser.stats.frames_ok}/{begin['frames']} frames"
            )
        terminal_line = _terminal_line_from_stream(reader, wire)
        diagnostic = parse_rx_end_023(terminal_line, require_timing=True)
    if diagnostic["reported_cpu_mhz"] != CPU_MHZ:
        raise ValueError("RX_END reported CPU MHz differs from live INFO and the pinned 160 MHz build")

    if (parser.stats.crc_errors or parser.stats.sequence_gaps
            or parser.stats.duplicate_or_reordered or parser.stats.malformed
            or [frame.sequence for frame in frames] != list(range(begin["frames"]))):
        raise ValueError(".2.3 S26B frames failed CRC, ordering, or completeness checks")
    sample_timing = validate_sample_ccount(begin, frames, accept["ccount"])
    if diagnostic["ccount_u32"]["last_iq"] != sample_timing["last_iq_ccount_u32"]:
        raise ValueError("RX_END last-IQ CCOUNT differs from the final saved IQ record")
    raw_replay = _replay_frames(begin, frames)
    wire_sha256 = hashlib.sha256(wire).hexdigest()
    wire_path.parent.mkdir(parents=True, exist_ok=True)
    wire_path.write_bytes(bytes(wire))
    receipt: dict[str, Any] = {
        "schema": "sdr8266-iqest-raw-register-023-capture-v1",
        "result": "PASS",
        "claim_class": "PHYSICAL-CAPTURE",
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
        "capture_profile": {
            "channel": CHANNEL,
            "sample_count": SAMPLE_COUNT,
            "window_k": WINDOW_K,
            "decimation": DECIMATION,
            "pll_offset_units": 0,
        },
        "owned_source_label": owned_source_label,
        "receiver_preparation": preparation,
        "rx_accept_line": accept_line.decode("ascii").strip(),
        "rx_begin_line": begin_line.decode("ascii").strip(),
        "rx_end_line": terminal_line.decode("ascii").strip(),
        "host_timing": host_timing,
        "receiver_sample_timing": sample_timing,
        "raw_register_timing_diagnostic": diagnostic,
        "raw_register_replay": raw_replay,
        "frame_stats": {
            "expected": begin["frames"],
            "valid": parser.stats.frames_ok,
            "crc_errors": parser.stats.crc_errors,
            "sequence_gaps": parser.stats.sequence_gaps,
            "duplicate_or_reordered": parser.stats.duplicate_or_reordered,
            "malformed": parser.stats.malformed,
            "resync_bytes": parser.stats.resync_bytes,
        },
        "raw_wire_file": wire_path.name,
        "raw_wire_sha256": wire_sha256,
        "raw_wire_bytes": len(wire),
        "terminal_acknowledgment_received": True,
        "radio_off_before_serial_transfer": True,
        "scope": (
            "Finite receiver capture with exact application-transform replay. "
            "RX_END CCOUNT intervals are receiver-local diagnostics; they do not "
            "calibrate RF sample time or absolute RF output. RX_BEGIN remains the "
            "post-acquisition host endpoint and is independently gated at 200 ms."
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
