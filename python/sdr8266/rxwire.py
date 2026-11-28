"""Decoder and finite-capture host for the receive-only IQ_EST specimen."""

from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any, Callable

import numpy as np
import serial

from .artifacts import append_suffix
from .formats import write_cf32
from .protocol import Frame, FrameParser, KIND_IQ_CF32
from .serialbench import _connect, validate_candidate

RX_RECORD_DTYPE = np.dtype([("cycles", "<u4"), ("i", "<i2"), ("q", "<i2")])
MAX_RX_SAMPLES = 4096
_RX_BEGIN_V1 = re.compile(
    rb"RX_BEGIN frames=(\d+) sample_count=(\d+) channel=(\d+) k=(\d+) cpu_mhz=(\d+) scale=x64\r?\n"
)
_RX_BEGIN_E4 = re.compile(
    rb"RX_BEGIN frames=(\d+) sample_count=(\d+) channel=(\d+) k=(\d+) cpu_mhz=(\d+) scale=x64 "
    rb"e4_count=(\d+) e4_mean_u32=(\d+) e4_min_u32=(\d+) e4_max_u32=(\d+)\r?\n"
)


class RxCaptureAttemptError(RuntimeError):
    """Failure with an honest report of whether acquisition may have started."""

    def __init__(self, message: str, stage: str, capture_started: bool | None):
        super().__init__(message)
        self.stage = stage
        self.capture_started = capture_started


def decode_iq_estimator_frames(frames: list[Frame], cpu_mhz: float,
                               expected_samples: int | None = None) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
    """Decode timestamped signed estimator records and derive observed cadence."""
    if cpu_mhz <= 0:
        raise ValueError("CPU clock must be positive")
    chunks = []
    for frame in frames:
        if frame.kind != KIND_IQ_CF32:
            raise ValueError(f"unexpected frame type {frame.kind}; expected IQ_EST samples")
        if len(frame.payload) == 0 or len(frame.payload) % RX_RECORD_DTYPE.itemsize:
            raise ValueError("IQ_EST payload is empty or not an integral record count")
        chunks.append(np.frombuffer(frame.payload, dtype=RX_RECORD_DTYPE))
    if not chunks:
        raise ValueError("no valid IQ_EST frames were received")
    records = np.concatenate(chunks)
    if expected_samples is not None and records.size != expected_samples:
        raise ValueError(f"received {records.size} samples; expected {expected_samples}")
    cycles = records["cycles"].astype(np.uint64)
    if cycles.size < 2:
        raise ValueError("at least two timestamped samples are required")
    deltas = (cycles[1:] - cycles[:-1]) & 0xFFFFFFFF
    valid = (deltas > 0) & (deltas < (1 << 31))
    good = deltas[valid].astype(np.float64)
    if good.size == 0:
        raise ValueError("no positive cycle-counter intervals were recovered")
    median_cycles = float(np.median(good))
    rate = float(cpu_mhz * 1e6 / median_cycles)
    jitter = (good - median_cycles) / median_cycles
    iq_code = records["i"].astype(np.float64) / 32768.0 + 1j * records["q"].astype(np.float64) / 32768.0
    metrics: dict[str, Any] = {
        "sample_count": int(records.size),
        "sample_rate_hz_observed_median": rate,
        "cycles_per_sample_median": median_cycles,
        "cycles_per_sample_p05": float(np.percentile(good, 5)),
        "cycles_per_sample_p95": float(np.percentile(good, 95)),
        "interval_jitter_rms_fraction": float(np.sqrt(np.mean(jitter ** 2))),
        "intervals_invalid": int(np.count_nonzero(~valid)),
        "capture_duration_s_from_cycles": float(np.sum(good) / (cpu_mhz * 1e6)),
        "raw_i_min": int(np.min(records["i"])),
        "raw_i_max": int(np.max(records["i"])),
        "raw_q_min": int(np.min(records["q"])),
        "raw_q_max": int(np.max(records["q"])),
        "dc_i_estimator_code": float(np.mean(records["i"])),
        "dc_q_estimator_code": float(np.mean(records["q"])),
        "estimator_code_scale": "i16 = signed window mean ×64; cf32 = i16/32768; not calibrated RF amplitude",
    }
    return iq_code.astype(np.complex128), cycles.astype(np.uint32), metrics


def parse_rx_begin(line: bytes) -> dict[str, Any]:
    """Parse both legacy and E4-augmented finite-capture headers."""
    match_e4 = _RX_BEGIN_E4.fullmatch(line)
    match_v1 = _RX_BEGIN_V1.fullmatch(line)
    match = match_e4 or match_v1
    if match is None:
        raise ValueError(f"invalid RX_BEGIN line: {line!r}")
    fields = list(map(int, match.groups()))
    result: dict[str, Any] = {
        "frames": fields[0],
        "sample_count": fields[1],
        "channel": fields[2],
        "window_k": fields[3],
        "cpu_mhz": fields[4],
        "records_per_frame": 64,
        "e4_metrics": None,
    }
    if match_e4 is not None:
        e4_count, e4_mean, e4_min, e4_max = fields[5:]
        if (e4_count != result["sample_count"] or e4_min > e4_mean
                or e4_mean > e4_max):
            raise ValueError("RX_BEGIN E4 statistics are inconsistent")
        result["e4_metrics"] = {
            "e4_register": "0x600005E4",
            "e4_count": e4_count,
            "e4_mean_raw_u32": e4_mean,
            "e4_min_raw_u32": e4_min,
            "e4_max_raw_u32": e4_max,
            "e4_scale": "raw 32-bit register aggregate; physical-power calibration not established",
        }
    return result


def _rx_info(ser: serial.Serial, timeout_s: float = 2.0) -> dict[str, Any]:
    ser.reset_input_buffer()
    for _ in range(3):
        ser.write(b"INFO\n")
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            line = ser.readline()
            try:
                info = json.loads(line.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue
            if info.get("type") in {"hello", "info"} and info.get("firmware") == "sdr8266-rx-iqest":
                if info.get("chip") != "ESP8266EX":
                    raise RuntimeError("RX specimen did not identify as ESP8266EX")
                if info.get("radio") != "off":
                    raise RuntimeError("RX specimen did not report radio=off after startup")
                return info
    raise TimeoutError("RX specimen identity was not verified; no capture started")


def _read_rx_end(ser: serial.Serial, wire: bytearray,
                 timeout_s: float = 1.5) -> tuple[bool, str]:
    """Accept the final line whether it arrived in the last binary read or after it."""
    marker = b"RX_END radio=off"
    raw_wire = bytes(wire)
    for ending in (b"\r\n", b"\n"):
        if raw_wire.endswith(marker + ending):
            return True, marker.decode("ascii")
    deadline = time.monotonic() + timeout_s
    last = b""
    while time.monotonic() < deadline:
        last = ser.readline()
        if not last:
            continue
        wire.extend(last)
        raw_wire = bytes(wire)
        for ending in (b"\r\n", b"\n"):
            if raw_wire.endswith(marker + ending):
                return True, marker.decode("ascii")
        line = last.strip()
        if line.startswith(marker):
            return True, line.decode("ascii", errors="replace")
    return False, last.decode("ascii", errors="replace").strip()


def _retain_partial_wire(prefix: str | Path, wire: bytearray,
                         parser: FrameParser, error: Exception) -> None:
    if not wire:
        return
    path = append_suffix(prefix, ".partial.s26wire")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = bytes(wire)
        path.write_bytes(raw)
        setattr(error, "partial_artifacts", {
            "raw_wire_file": path.name,
            "raw_wire_sha256": hashlib.sha256(raw).hexdigest(),
            "bytes_received": len(raw),
            "frames_valid": parser.stats.frames_ok,
            "crc_errors": parser.stats.crc_errors,
            "sequence_gaps": parser.stats.sequence_gaps,
        })
    except OSError as write_error:
        setattr(error, "partial_artifacts_error", str(write_error))


def identify_rx(port: str) -> dict[str, Any]:
    """Perform one-shot RX firmware identity and disabled-startup check."""
    validate_candidate(port)
    with _connect(port, 115200, timeout=0.25) as ser:
        return _rx_info(ser)


def disarm_rx(port: str, attempts: int = 3) -> dict[str, Any]:
    """Explicitly request RX shutdown, then require firmware and SDK mode readback off."""
    if not 1 <= attempts <= 5:
        raise ValueError("disarm attempts must be in 1..5")
    validate_candidate(port)
    with _connect(port, 115200, timeout=0.25) as ser:
        responses = []
        for _attempt in range(attempts):
            ser.reset_input_buffer()
            ser.write(b"RX DISARM\n")
            response = ser.readline().decode("ascii", errors="replace").strip()
            responses.append(response)
            if response == "RX_DISARMED radio=off":
                info = _rx_info(ser)
                return {
                    "result": "PASS",
                    "responses": responses,
                    "firmware": {key: value for key, value in info.items()
                                 if key not in {"chip_id", "flash_chip_id"}},
                    "sdk_opmode_readback": "off",
                }
        raise RuntimeError(f"RX radio-off was not verified after DISARM attempts: {responses!r}")


def capture_rx(port: str, device_alias: str, channel: int, sample_count: int,
               window_k: int, owned_source_label: str, output_prefix: str | Path,
               timeout_s: float = 60.0, prepare_receiver: bool = False,
               before_capture: Callable[[], None] | None = None) -> dict[str, Any]:
    """Capture finite IQ_EST samples after explicit source label and firmware arm."""
    stage = "host-validation"
    capture_started: bool | None = False
    try:
        if not 1 <= channel <= 13 or not 64 <= sample_count <= MAX_RX_SAMPLES:
            raise ValueError("channel must be 1..13 and sample count 64..4096")
        if not 8 <= window_k <= 12:
            raise ValueError("window k must be 8..12")
        label = owned_source_label.strip()
        if not label:
            raise ValueError("an owned, authorized RF source label is required")
        prefix = Path(output_prefix)
        stage = "artifact-preflight"
        for suffix in (".partial.s26wire", ".s26wire", ".cf32", ".cf32.json", ".capture.json"):
            artifact = append_suffix(prefix, suffix)
            if artifact.exists():
                raise FileExistsError(
                    f"refusing to overwrite existing capture artifact {artifact.name}"
                )
        stage = "device-validation"
        validate_candidate(port)
    except Exception as exc:
        raise RxCaptureAttemptError(str(exc), stage, False) from exc
    parser = FrameParser()
    frames: list[Frame] = []
    wire = bytearray()
    capture_host_start = time.perf_counter()
    frame_delivery_start: float | None = None
    frame_delivery_end: float | None = None
    try:
        stage = "device-identity"
        with _connect(port, 115200, timeout=0.25) as ser:
            info = _rx_info(ser)
            device_max_samples = int(info.get("max_samples", MAX_RX_SAMPLES))
            if sample_count > device_max_samples:
                raise ValueError(
                    f"requested {sample_count} results exceeds this firmware's {device_max_samples}-result bound"
                )
            ser.reset_input_buffer()
            stage = "arm-request"
            if prepare_receiver:
                ser.write(f"RX PREPARE {channel}\n".encode("ascii"))
                arm = ser.readline().decode("ascii", errors="replace").strip()
                expected = f"RX_PREPARED channel={channel} window_ms=15000 radio=rx-idle"
                if arm != expected:
                    raise RuntimeError(f"RX prepare rejected: {arm!r}")
            else:
                ser.write(b"RX ARM OWNED_FIXTURE\n")
                arm = ser.readline().decode("ascii", errors="replace").strip()
                if not arm.startswith("RX_ARMED "):
                    raise RuntimeError(f"RX arm rejected: {arm!r}")
            if before_capture is not None:
                stage = "pre-capture-control"
                before_capture()
            stage = "capture-request"
            # The device may receive all or part of this command even if the
            # host write/response fails, so the state is unknown until RX_BEGIN
            # or an explicit device rejection resolves it.
            capture_started = None
            ser.write(f"RX CAPTURE {channel} {sample_count} {window_k}\n".encode("ascii"))
            deadline = time.monotonic() + 10.0
            line = b""
            while time.monotonic() < deadline:
                line = ser.readline()
                if line.startswith(b"RX_BEGIN ") or line.startswith(b"ERR "):
                    break
            if line.startswith(b"ERR "):
                capture_started = False
                raise RuntimeError(f"RX capture rejected by device: {line!r}")
            if line.startswith(b"RX_BEGIN "):
                capture_started = True
                stage = "capture-transfer"
            try:
                begin = parse_rx_begin(line)
            except ValueError as exc:
                raise RuntimeError(f"RX capture did not begin: {line!r}") from exc
            expected_frames = begin["frames"]
            announced_samples = begin["sample_count"]
            ch = begin["channel"]
            k = begin["window_k"]
            cpu_mhz = begin["cpu_mhz"]
            e4_metrics = begin["e4_metrics"]
            if announced_samples != sample_count or ch != channel or k != window_k:
                raise RuntimeError("RX_BEGIN settings did not match the request")
            expected_bytes = sample_count * RX_RECORD_DTYPE.itemsize
            got_bytes = 0
            deadline = time.monotonic() + timeout_s
            while parser.stats.frames_ok < expected_frames and time.monotonic() < deadline:
                chunk = ser.read(max(1, min(4096, ser.in_waiting or 1)))
                if not chunk:
                    continue
                if frame_delivery_start is None:
                    frame_delivery_start = time.perf_counter()
                wire.extend(chunk)
                for frame in parser.feed(chunk):
                    if frame.kind != KIND_IQ_CF32:
                        raise RuntimeError(f"unexpected RX frame type {frame.kind}")
                    frames.append(frame)
                    got_bytes += len(frame.payload)
                if parser.stats.frames_ok >= expected_frames:
                    frame_delivery_end = time.perf_counter()
            stage = "safe-stop-acknowledgment"
            end_acknowledged, end_line = _read_rx_end(ser, wire)
            capture_host_elapsed_s = time.perf_counter() - capture_host_start
    except RxCaptureAttemptError as exc:
        if capture_started:
            _retain_partial_wire(output_prefix, wire, parser, exc)
        raise
    except Exception as exc:
        failure = RxCaptureAttemptError(str(exc), stage, capture_started)
        if capture_started:
            _retain_partial_wire(output_prefix, wire, parser, failure)
        raise failure from exc
    if got_bytes != expected_bytes or len(frames) != expected_frames:
        failure = RxCaptureAttemptError(
            f"RX transfer incomplete: {got_bytes}/{expected_bytes} record bytes",
            "capture-validation", True)
        setattr(failure, "partial_sample_count", got_bytes // RX_RECORD_DTYPE.itemsize)
        _retain_partial_wire(output_prefix, wire, parser, failure)
        raise failure
    try:
        iq, cycles, metrics = decode_iq_estimator_frames(frames, cpu_mhz,
                                                         expected_samples=sample_count)
    except Exception as exc:
        failure = RxCaptureAttemptError(str(exc), "capture-validation", True)
        setattr(failure, "partial_sample_count", got_bytes // RX_RECORD_DTYPE.itemsize)
        _retain_partial_wire(output_prefix, wire, parser, failure)
        raise failure from exc
    gaps = parser.stats.sequence_gaps
    dropped_estimate = gaps * 64
    if e4_metrics is not None:
        metrics.update(e4_metrics)
    frame_bytes_expected = expected_bytes + expected_frames * 20
    frame_delivery_elapsed_s = (
        frame_delivery_end - frame_delivery_start
        if frame_delivery_start is not None and frame_delivery_end is not None
        else None
    )
    wire_sha = hashlib.sha256(wire).hexdigest()
    wire_path = append_suffix(prefix, ".s26wire")
    wire_path.parent.mkdir(parents=True, exist_ok=True)
    wire_path.write_bytes(bytes(wire))
    metadata: dict[str, Any] = {
        "capture_mode": "physical-rx-finite-iq-estimator",
        "claim_class": "PHYSICAL",
        "device_alias": device_alias,
        "firmware": {key: value for key, value in info.items()
                     if key not in {"chip_id", "flash_chip_id"}},
        "receiver_method": "ESP8266 IQ_EST windowed complex mean; not a raw ADC FIFO",
        "estimator_channel": channel,
        "estimator_window_k": window_k,
        "estimator_window_samples": 1 << window_k,
        "estimator_code_scale": "signed estimator i16 = window mean ×64; cf32 = i16/32768; not calibrated RF amplitude",
        "estimator_energy_metric": e4_metrics,
        "owned_source_label": label,
        "receiver_prepared_before_capture": prepare_receiver,
        "cycle_counter_cpu_mhz": cpu_mhz,
        "cycle_counter_u32": [int(cycles[0]), int(cycles[-1])],
        "wire_file": wire_path.name,
        "wire_sha256": wire_sha,
        "frames_expected": expected_frames,
        "frames_valid": parser.stats.frames_ok,
        "crc_errors": parser.stats.crc_errors,
        "sequence_gaps": gaps,
        "dropped_samples_estimate": dropped_estimate,
        "dropped_samples": dropped_estimate,
        "gap_count": gaps,
        "terminal_acknowledgment_received": end_acknowledged,
        "radio_off_before_serial_transfer": True,
        "capture_command_elapsed_s": capture_host_elapsed_s,
        "expected_framed_stream_bytes": frame_bytes_expected,
        "frame_delivery_elapsed_s": frame_delivery_elapsed_s,
        "frame_delivery_goodput_bps": (
            frame_bytes_expected * 8.0 / frame_delivery_elapsed_s
            if frame_delivery_elapsed_s is not None and frame_delivery_elapsed_s > 0 else None
        ),
        **metrics,
    }
    try:
        iq_path, metadata_path = write_cf32(append_suffix(prefix, ".cf32"), iq,
                                            metrics["sample_rate_hz_observed_median"], metadata)
    except Exception as exc:
        raise RxCaptureAttemptError(str(exc), "artifact-write", True) from exc
    receipt = {
        "result": "PASS" if parser.stats.crc_errors == 0 and gaps == 0 and end_acknowledged else "INCONCLUSIVE",
        "claim_class": "PHYSICAL",
        "device_alias": device_alias,
        "channel": channel,
        "window_k": window_k,
        "requested_samples": sample_count,
        "received_samples": int(iq.size),
        "raw_wire_file": wire_path.name,
        "raw_wire_sha256": wire_sha,
        "complex_file": iq_path.name,
        "metadata_file": metadata_path.name,
        "frame_stats": {"expected": expected_frames, "valid": parser.stats.frames_ok,
                         "crc_errors": parser.stats.crc_errors,
                         "sequence_gaps": gaps, "dropped_samples_estimate": dropped_estimate},
        "measurements": metrics,
        "owned_source_label": label,
        "scope": "Finite physical receive capture only; estimator values are not calibrated RF amplitude.",
    }
    if not end_acknowledged:
        receipt["scope"] += " All sample frames were received, but the RX_END protocol line was not verified."
    try:
        append_suffix(prefix, ".capture.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    except Exception as exc:
        raise RxCaptureAttemptError(str(exc), "receipt-write", True) from exc
    return receipt
