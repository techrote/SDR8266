"""Decoder and finite-capture host for the receive-only IQ_EST specimen."""

from __future__ import annotations

import hashlib
import json
import re
import signal
import time
from collections import deque
from contextlib import contextmanager
from threading import current_thread, main_thread
from pathlib import Path
from typing import Any, Callable, Mapping

import numpy as np
import serial

from .artifacts import append_suffix
from .formats import write_cf32
from .iqest_raw_replay import capture_cycle_span_from_wire, replay_raw_register_wire
from .protocol import (Frame, FrameParser, KIND_IQ_CF32, KIND_IQ_E4_U32,
                       KIND_IQ_MOMENT_U32X4, KIND_IQ_RAW_REGISTER_U32X3)
from .serialbench import _connect, validate_candidate

RX_RECORD_DTYPE = np.dtype([("cycles", "<u4"), ("i", "<i2"), ("q", "<i2")])
E4_RECORD_DTYPE = np.dtype("<u4")
IQ_MOMENT_RECORD_DTYPE = np.dtype([
    ("word_580", "<u4"), ("word_584", "<u4"),
    ("word_588", "<u4"), ("word_58c", "<u4"),
])
RAW_REGISTER_RECORD_DTYPE = np.dtype([
    ("i_word", "<u4"), ("q_word", "<u4"), ("e4_word", "<u4"),
])
MAX_RX_SAMPLES = 4096
MAX_RAW_REGISTER_OUTPUTS = 64
RAW_REGISTER_RECORDS_PER_FRAME = 42
RAW_REGISTER_MIN_FREE_HEAP = 12 * 1024
RAWREG_ACCEPT_HOST_DEADLINE_NS = 200_000_000
RX_IQ_MOMENT_SAMPLE_STRIDE = 8
MAX_RX_PLL_OFFSET_UNITS = 12
RX_PLL_OFFSET_UNIT_HZ = 1_000_000 / 1024
RX_GAIN_PROFILE_FIXED = "sp8esa-rf0-vga0"
RX_GAIN_PROFILE_AGC = "agc"
RX_GAIN_PROFILES = (RX_GAIN_PROFILE_FIXED, RX_GAIN_PROFILE_AGC)
_RX_BEGIN_V1 = re.compile(
    rb"RX_BEGIN frames=(\d+) sample_count=(\d+) channel=(\d+) k=(\d+) cpu_mhz=(\d+) scale=x64\r?\n"
)
_RX_BEGIN_LOWIF = re.compile(
    rb"RX_BEGIN_LOWIF frames=(\d+) sample_count=(\d+) channel=(\d+) "
    rb"if_requested_hz=(\d+) if_realized_hz=(-?\d+) pll_offset_units=(-?\d+) "
    rb"decimation=(\d+) cpu_mhz=(\d+) scale=relative-i16 "
    rb"e4_count=(\d+) e4_mean_u32=(\d+) e4_min_u32=(\d+) e4_max_u32=(\d+) "
    rb"e4_series_count=(\d+) e4_series_stride=(\d+) iq_frames=(\d+) e4_frames=(\d+)\r?\n"
)
_RX_BEGIN_E4 = re.compile(
    rb"RX_BEGIN frames=(\d+) sample_count=(\d+) channel=(\d+) k=(\d+) cpu_mhz=(\d+) scale=x64 "
    rb"e4_count=(\d+) e4_mean_u32=(\d+) e4_min_u32=(\d+) e4_max_u32=(\d+)\r?\n"
)
_RX_BEGIN_E4_SERIES = re.compile(
    rb"RX_BEGIN frames=(\d+) sample_count=(\d+) channel=(\d+) k=(\d+) cpu_mhz=(\d+) scale=x64 "
    rb"e4_count=(\d+) e4_mean_u32=(\d+) e4_min_u32=(\d+) e4_max_u32=(\d+) "
    rb"e4_series_count=(\d+) e4_series_stride=(\d+) iq_frames=(\d+) e4_frames=(\d+)\r?\n"
)
_RX_BEGIN_DECIMATED_E4_SERIES = re.compile(
    rb"RX_BEGIN frames=(\d+) sample_count=(\d+) channel=(\d+) k=(\d+) cpu_mhz=(\d+) scale=x64 "
    rb"decimation=(\d+) raw_sample_count=(\d+) "
    rb"e4_count=(\d+) e4_mean_u32=(\d+) e4_min_u32=(\d+) e4_max_u32=(\d+) "
    rb"e4_series_count=(\d+) e4_series_stride=(\d+) iq_frames=(\d+) e4_frames=(\d+)\r?\n"
)
_RX_BEGIN_MOMENT_SERIES = re.compile(
    rb"RX_BEGIN frames=(\d+) sample_count=(\d+) channel=(\d+) k=(\d+) cpu_mhz=(\d+) scale=x64 "
    rb"e4_count=(\d+) e4_mean_u32=(\d+) e4_min_u32=(\d+) e4_max_u32=(\d+) "
    rb"e4_series_count=(\d+) e4_series_stride=(\d+) iq_frames=(\d+) e4_frames=(\d+) "
    rb"moment_series_count=(\d+) moment_series_stride=(\d+) moment_frames=(\d+)\r?\n"
)
_RX_BEGIN_DECIMATED_MOMENT_SERIES = re.compile(
    rb"RX_BEGIN frames=(\d+) sample_count=(\d+) channel=(\d+) k=(\d+) cpu_mhz=(\d+) scale=x64 "
    rb"decimation=(\d+) raw_sample_count=(\d+) "
    rb"e4_count=(\d+) e4_mean_u32=(\d+) e4_min_u32=(\d+) e4_max_u32=(\d+) "
    rb"e4_series_count=(\d+) e4_series_stride=(\d+) iq_frames=(\d+) e4_frames=(\d+) "
    rb"moment_series_count=(\d+) moment_series_stride=(\d+) moment_frames=(\d+)\r?\n"
)
_RX_BEGIN_RAWREG = re.compile(
    rb"RX_BEGIN_RAWREG frames=(\d+) sample_count=(\d+) channel=(\d+) k=(\d+) cpu_mhz=(\d+) scale=x64 "
    rb"decimation=(\d+) raw_sample_count=(\d+) "
    rb"e4_count=(\d+) e4_mean_u32=(\d+) e4_min_u32=(\d+) e4_max_u32=(\d+) "
    rb"e4_series_count=(\d+) e4_series_stride=(\d+) iq_frames=(\d+) e4_frames=(\d+) "
    rb"rawreg_count=(\d+) rawreg_frames=(\d+) rawreg_record_bytes=(\d+) "
    rb"rawreg_records_per_frame=(\d+) rawreg_admission_heap=(\d+)\r?\n"
)
_RX_BEGIN_RAWREG_TIMED = re.compile(
    rb"RX_BEGIN_RAWREG frames=(\d+) sample_count=(\d+) channel=(\d+) k=(\d+) cpu_mhz=(\d+) scale=x64 "
    rb"decimation=(\d+) raw_sample_count=(\d+) "
    rb"e4_count=(\d+) e4_mean_u32=(\d+) e4_min_u32=(\d+) e4_max_u32=(\d+) "
    rb"e4_series_count=(\d+) e4_series_stride=(\d+) iq_frames=(\d+) e4_frames=(\d+) "
    rb"rawreg_count=(\d+) rawreg_frames=(\d+) rawreg_record_bytes=(\d+) "
    rb"rawreg_records_per_frame=(\d+) rawreg_command_accept_ccount=(\d+) "
    rb"rawreg_first_iq_ccount=(\d+) rawreg_accept_to_first_iq_cycles=(\d+) "
    rb"rawreg_admission_heap=(\d+)\r?\n"
)
_RX_ACCEPT_RAWREG = re.compile(rb"RX_ACCEPT_RAWREG ccount=(\d+)\r?\n")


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
        if frame.kind in {KIND_IQ_E4_U32, KIND_IQ_MOMENT_U32X4,
                          KIND_IQ_RAW_REGISTER_U32X3}:
            continue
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


def decode_e4_energy_frames(frames: list[Frame],
                            expected_samples: int | None = None,
                            sample_stride: int = 1) -> np.ndarray | None:
    """Decode aligned raw E4 words from kind-3 frames; values are not calibrated power."""
    if sample_stride < 1:
        raise ValueError("E4 sample stride must be positive")
    iq_frames = [frame for frame in frames if frame.kind == KIND_IQ_CF32]
    e4_frames = [frame for frame in frames if frame.kind == KIND_IQ_E4_U32]
    if not e4_frames:
        return None
    if len(iq_frames) != len(e4_frames):
        raise ValueError("IQ and E4 paired frame counts do not match")
    chunks: list[np.ndarray] = []
    for block, (iq_frame, e4_frame) in enumerate(zip(iq_frames, e4_frames)):
        if e4_frame.sequence != ((iq_frame.sequence + 1) & 0xFFFFFFFF):
            raise ValueError("IQ/E4 sequence pairing is inconsistent")
        if iq_frame.device_us != e4_frame.device_us:
            raise ValueError("IQ/E4 paired frame timestamps do not match")
        if len(iq_frame.payload) == 0 or len(iq_frame.payload) % RX_RECORD_DTYPE.itemsize:
            raise ValueError("IQ paired frame has an invalid record count")
        if len(e4_frame.payload) == 0 or len(e4_frame.payload) % E4_RECORD_DTYPE.itemsize:
            raise ValueError("E4 payload is empty or not an integral u32 count")
        iq_records = len(iq_frame.payload) // RX_RECORD_DTYPE.itemsize
        e4_records = len(e4_frame.payload) // E4_RECORD_DTYPE.itemsize
        expected_e4_records = (iq_records + sample_stride - 1) // sample_stride
        if expected_e4_records != e4_records:
            raise ValueError(f"IQ/E4 paired record counts differ in block {block}")
        chunks.append(np.frombuffer(e4_frame.payload, dtype=E4_RECORD_DTYPE))
    energy = np.concatenate(chunks)
    if expected_samples is not None and energy.size != expected_samples:
        raise ValueError(f"received {energy.size} E4 words; expected {expected_samples}")
    return energy


def decode_rx_iq_moment_frames(frames: list[Frame],
                               expected_samples: int | None = None,
                               sample_stride: int = RX_IQ_MOMENT_SAMPLE_STRIDE) -> np.ndarray | None:
    """Decode uninterpreted raw words from 0x60000580..0x6000058C snapshots."""
    if sample_stride < 1:
        raise ValueError("RX_IQ snapshot stride must be positive")
    iq_frames = [frame for frame in frames if frame.kind == KIND_IQ_CF32]
    moment_frames = [frame for frame in frames if frame.kind == KIND_IQ_MOMENT_U32X4]
    if not moment_frames:
        return None
    if len(iq_frames) != len(moment_frames):
        raise ValueError("IQ and RX_IQ snapshot frame counts do not match")
    chunks: list[np.ndarray] = []
    for block, (iq_frame, moment_frame) in enumerate(zip(iq_frames, moment_frames)):
        if moment_frame.sequence != ((iq_frame.sequence + 2) & 0xFFFFFFFF):
            raise ValueError("IQ/RX_IQ snapshot sequence pairing is inconsistent")
        if iq_frame.device_us != moment_frame.device_us:
            raise ValueError("IQ/RX_IQ snapshot frame timestamps do not match")
        if len(iq_frame.payload) == 0 or len(iq_frame.payload) % RX_RECORD_DTYPE.itemsize:
            raise ValueError("IQ paired frame has an invalid record count")
        if (len(moment_frame.payload) == 0
                or len(moment_frame.payload) % IQ_MOMENT_RECORD_DTYPE.itemsize):
            raise ValueError("RX_IQ snapshot payload has an invalid record count")
        iq_records = len(iq_frame.payload) // RX_RECORD_DTYPE.itemsize
        moment_records = len(moment_frame.payload) // IQ_MOMENT_RECORD_DTYPE.itemsize
        expected_records = (iq_records + sample_stride - 1) // sample_stride
        if expected_records != moment_records:
            raise ValueError(f"IQ/RX_IQ snapshot record counts differ in block {block}")
        chunks.append(np.frombuffer(moment_frame.payload, dtype=IQ_MOMENT_RECORD_DTYPE))
    values = np.concatenate(chunks)
    if expected_samples is not None and values.size != expected_samples:
        raise ValueError(f"received {values.size} RX_IQ snapshots; expected {expected_samples}")
    return values


def parse_rx_begin(line: bytes) -> dict[str, Any]:
    """Parse legacy, E4-paired, and raw RX_IQ snapshot capture headers."""
    pll_offset_units: int | None = None
    offset_suffix = re.fullmatch(rb"(.*) pll_offset_units=(-?\d+)\r?\n", line)
    if offset_suffix is not None:
        line = offset_suffix.group(1) + b"\n"
        pll_offset_units = int(offset_suffix.group(2))
    raw_register_timed_match = _RX_BEGIN_RAWREG_TIMED.fullmatch(line)
    raw_register_match = raw_register_timed_match or _RX_BEGIN_RAWREG.fullmatch(line)
    if raw_register_match is not None:
        fields = list(map(int, raw_register_match.groups()))
        (frames, samples, channel, window_k, cpu_mhz, decimation,
         raw_sample_count, e4_count, e4_mean, e4_min, e4_max,
         e4_series_count, e4_stride, iq_frames, e4_frames,
         raw_register_count, raw_register_frames, record_bytes,
         records_per_frame) = fields[:19]
        if raw_register_timed_match is not None:
            accept_ccount, first_iq_ccount, accept_to_first_cycles, admission_heap = fields[19:]
            expected_accept_to_first = (first_iq_ccount - accept_ccount) & 0xFFFFFFFF
            if (accept_ccount > 0xFFFFFFFF or first_iq_ccount > 0xFFFFFFFF
                    or accept_to_first_cycles != expected_accept_to_first
                    or accept_to_first_cycles == 0 or accept_to_first_cycles >= (1 << 31)):
                raise ValueError("RX_BEGIN_RAWREG command-accept CCOUNT fields are inconsistent")
        else:
            admission_heap = fields[19]
            accept_ccount = first_iq_ccount = accept_to_first_cycles = None
        expected_iq_frames = (samples + 63) // 64
        expected_e4_count = (samples + e4_stride - 1) // e4_stride if e4_stride else -1
        expected_raw_register_frames = (
            (raw_sample_count + RAW_REGISTER_RECORDS_PER_FRAME - 1)
            // RAW_REGISTER_RECORDS_PER_FRAME
        )
        if (not 2 <= samples <= MAX_RAW_REGISTER_OUTPUTS
                or not 1 <= channel <= 13 or not 8 <= window_k <= 12
                or cpu_mhz <= 0 or decimation not in (1, 4, 16)
                or raw_sample_count != samples * decimation
                or e4_count != raw_sample_count or e4_min > e4_mean
                or e4_mean > e4_max or e4_stride != 4
                or e4_series_count != expected_e4_count
                or iq_frames != expected_iq_frames
                or e4_frames != expected_iq_frames
                or raw_register_count != raw_sample_count
                or record_bytes != RAW_REGISTER_RECORD_DTYPE.itemsize
                or records_per_frame != RAW_REGISTER_RECORDS_PER_FRAME
                or raw_register_frames != expected_raw_register_frames
                or admission_heap < RAW_REGISTER_MIN_FREE_HEAP
                or frames != iq_frames + e4_frames + raw_register_frames):
            raise ValueError("RX_BEGIN_RAWREG fields are inconsistent")
        return {
            "frames": frames,
            "sample_count": samples,
            "channel": channel,
            "window_k": window_k,
            "cpu_mhz": cpu_mhz,
            "decimation": decimation,
            "raw_sample_count": raw_sample_count,
            "records_per_frame": 64,
            "e4_metrics": {
                "e4_register": "0x600005E4",
                "e4_count": e4_count,
                "e4_mean_raw_u32": e4_mean,
                "e4_min_raw_u32": e4_min,
                "e4_max_raw_u32": e4_max,
                "e4_series_available": True,
                "e4_series_count": e4_series_count,
                "e4_series_stride": e4_stride,
                "sample_decimation": decimation,
                "raw_acquisition_sample_count": raw_sample_count,
                "series_value_processing": f"arithmetic mean of {decimation} raw E4 register reads",
                "e4_scale": "raw 32-bit register values; physical-power calibration not established",
            },
            "moment_series_available": False,
            "moment_series_count": 0,
            "moment_series_stride": None,
            "moment_frames": 0,
            "iq_frames": iq_frames,
            "e4_frames": e4_frames,
            "e4_series_count": e4_series_count,
            "e4_series_stride": e4_stride,
            "raw_register_capture": True,
            "raw_register_count": raw_register_count,
            "raw_register_frames": raw_register_frames,
            "raw_register_record_bytes": record_bytes,
            "raw_register_records_per_frame": records_per_frame,
            "raw_register_admission_heap": admission_heap,
            "rawreg_command_accept_ccount": accept_ccount,
            "rawreg_first_iq_ccount": first_iq_ccount,
            "rawreg_accept_to_first_iq_cycles": accept_to_first_cycles,
            "pll_offset_units": pll_offset_units,
        }
    match_decimated_moments = _RX_BEGIN_DECIMATED_MOMENT_SERIES.fullmatch(line)
    match_moments = _RX_BEGIN_MOMENT_SERIES.fullmatch(line)
    match_decimated = _RX_BEGIN_DECIMATED_E4_SERIES.fullmatch(line)
    match_series = _RX_BEGIN_E4_SERIES.fullmatch(line)
    match_e4 = _RX_BEGIN_E4.fullmatch(line)
    match_v1 = _RX_BEGIN_V1.fullmatch(line)
    match = (match_decimated_moments or match_moments or match_decimated
             or match_series or match_e4 or match_v1)
    if match is None:
        raise ValueError(f"invalid RX_BEGIN line: {line!r}")
    fields = list(map(int, match.groups()))
    result: dict[str, Any] = {
        "frames": fields[0],
        "sample_count": fields[1],
        "channel": fields[2],
        "window_k": fields[3],
        "cpu_mhz": fields[4],
        "decimation": 1,
        "raw_sample_count": fields[1],
        "records_per_frame": 64,
        "e4_metrics": None,
        "moment_series_available": False,
        "moment_series_count": 0,
        "moment_series_stride": None,
        "moment_frames": 0,
        "pll_offset_units": pll_offset_units,
    }
    moment_fields = None
    if match_decimated_moments is not None:
        decimation, raw_sample_count = fields[5:7]
        if (decimation not in (4, 16)
                or raw_sample_count != result["sample_count"] * decimation):
            raise ValueError("RX_BEGIN decimation fields are inconsistent")
        result["decimation"] = decimation
        result["raw_sample_count"] = raw_sample_count
        series_fields = fields[7:15]
        moment_fields = fields[15:18]
    elif match_moments is not None:
        series_fields = fields[5:13]
        moment_fields = fields[13:16]
    elif match_decimated is not None:
        decimation, raw_sample_count = fields[5:7]
        if (decimation not in (4, 16)
                or raw_sample_count != result["sample_count"] * decimation):
            raise ValueError("RX_BEGIN decimation fields are inconsistent")
        result["decimation"] = decimation
        result["raw_sample_count"] = raw_sample_count
        series_fields = fields[7:]
    elif match_series is not None:
        series_fields = fields[5:]
    else:
        series_fields = None
    if series_fields is not None:
        (e4_count, e4_mean, e4_min, e4_max, e4_series_count,
         e4_series_stride, iq_frames, e4_frames) = series_fields
        expected_frames_per_kind = (result["sample_count"] + 63) // 64
        expected_series_count = (
            (result["sample_count"] + e4_series_stride - 1) // e4_series_stride
            if e4_series_stride > 0 else -1
        )
        expected_e4_count = (result["raw_sample_count"] if result["decimation"] > 1
                             else result["sample_count"])
        expected_total_frames = iq_frames + e4_frames
        if moment_fields is not None:
            moment_count, moment_stride, moment_frames = moment_fields
            expected_moment_count = (
                (result["sample_count"] + moment_stride - 1) // moment_stride
                if moment_stride > 0 else -1
            )
            expected_total_frames += moment_frames
            if (moment_count != expected_moment_count
                    or moment_stride != RX_IQ_MOMENT_SAMPLE_STRIDE
                    or moment_frames != expected_frames_per_kind):
                raise ValueError("RX_BEGIN RX_IQ moment series counts are inconsistent")
        if (e4_count != expected_e4_count or e4_min > e4_mean
                or e4_mean > e4_max or e4_series_stride != 4
                or e4_series_count != expected_series_count
                or iq_frames != expected_frames_per_kind
                or e4_frames != expected_frames_per_kind
                or expected_total_frames != result["frames"]):
            raise ValueError("RX_BEGIN E4 series counts are inconsistent")
        result["iq_frames"] = iq_frames
        result["e4_frames"] = e4_frames
        result["e4_series_count"] = e4_series_count
        result["e4_series_stride"] = e4_series_stride
        if moment_fields is not None:
            result["moment_series_available"] = True
            result["moment_series_count"] = moment_count
            result["moment_series_stride"] = moment_stride
            result["moment_frames"] = moment_frames
        result["e4_metrics"] = {
            "e4_register": "0x600005E4",
            "e4_count": e4_count,
            "e4_mean_raw_u32": e4_mean,
            "e4_min_raw_u32": e4_min,
            "e4_max_raw_u32": e4_max,
            "e4_series_available": True,
            "e4_series_count": e4_series_count,
            "e4_series_stride": e4_series_stride,
            "sample_decimation": result["decimation"],
            "raw_acquisition_sample_count": result["raw_sample_count"],
            "series_value_processing": (
                f"arithmetic mean of {result['decimation']} raw E4 register reads"
                if result["decimation"] > 1 else "single raw E4 register read"
            ),
            "e4_scale": "raw 32-bit register values; physical-power calibration not established",
        }
    elif match_e4 is not None:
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
            "e4_series_available": False,
            "e4_scale": "raw 32-bit register aggregate; physical-power calibration not established",
        }
        result["iq_frames"] = result["frames"]
        result["e4_frames"] = 0
        result["e4_series_count"] = 0
        result["e4_series_stride"] = None
    else:
        result["iq_frames"] = result["frames"]
        result["e4_frames"] = 0
        result["e4_series_count"] = 0
        result["e4_series_stride"] = None
    return result


def parse_rx_accept(line: bytes) -> dict[str, int]:
    """Parse the early raw-register command acceptance receipt from v0.2.2."""
    match = _RX_ACCEPT_RAWREG.fullmatch(line)
    if match is None:
        raise ValueError(f"unrecognized RX_ACCEPT_RAWREG line: {line!r}")
    ccount = int(match.group(1))
    if ccount > 0xFFFFFFFF:
        raise ValueError("RX_ACCEPT_RAWREG CCOUNT is outside the uint32 range")
    return {"ccount": ccount}


class _BufferedSerialReader:
    """Buffer bulk serial reads while retaining their host observation times."""

    def __init__(self, ser: serial.Serial, max_read_bytes: int = 1024,
                 poll_interval_s: float = 0.0005,
                 host_clock_ns: Callable[[], int] | None = None) -> None:
        if max_read_bytes < 1 or poll_interval_s <= 0:
            raise ValueError("serial read size and poll interval must be positive")
        self._ser = ser
        self._max_read_bytes = max_read_bytes
        self._poll_interval_s = poll_interval_s
        self._host_clock_ns = host_clock_ns or time.perf_counter_ns
        self._segments: deque[tuple[bytearray, int, int]] = deque()
        self._cursor = 0
        self._capture_pending: tuple[int, int] | None = None
        self._line_pending: tuple[int, int] | None = None

    @property
    def timeout(self) -> float | None:
        return self._ser.timeout

    @timeout.setter
    def timeout(self, value: float | None) -> None:
        self._ser.timeout = value

    @property
    def in_waiting(self) -> int:
        return self._buffered_bytes + int(self._ser.in_waiting)

    @property
    def _buffered_end(self) -> int:
        if not self._segments:
            return 0
        chunk, _observed_ns, start = self._segments[-1]
        return start + len(chunk)

    @property
    def _buffered_bytes(self) -> int:
        return max(0, self._buffered_end - self._cursor)

    def _append_received(self, chunk: bytes) -> None:
        if chunk:
            buffered = bytearray(chunk)
            start = self._buffered_end
            # Publish the bytes before asking for their observation timestamp.
            # If Ctrl+C lands in the clock call, the bytes are still available
            # to the capture interruption handler (timestamp 0 is explicitly
            # incomplete metadata, never an acquisition timestamp).
            self._segments.append((buffered, 0, start))
            self._segments[-1] = (buffered, self._host_clock_ns(), start)

    def _read_serial_into_segments(self, size: int) -> bytes:
        """Defer the default Ctrl+C handler until a returned chunk is buffered."""
        pending_interrupt = False
        previous_handler = None
        handler_installed = False
        if (current_thread() is main_thread()
                and signal.getsignal(signal.SIGINT) is signal.default_int_handler):
            previous_handler = signal.getsignal(signal.SIGINT)

            def remember_interrupt(_signum, _frame) -> None:
                nonlocal pending_interrupt
                pending_interrupt = True

            try:
                signal.signal(signal.SIGINT, remember_interrupt)
                handler_installed = True
            except ValueError:
                # Non-main-thread signal changes are unsupported; the normal
                # exception path still preserves bytes already in segments.
                handler_installed = False
        try:
            chunk = self._ser.read(size)
            self._append_received(chunk)
        finally:
            if handler_installed:
                signal.signal(signal.SIGINT, previous_handler)
        if pending_interrupt:
            raise KeyboardInterrupt
        return chunk

    def _peek(self, start: int, size: int) -> bytes:
        output = bytearray()
        if size <= 0:
            return b""
        end = start + size
        for chunk, _observed_ns, segment_start in self._segments:
            segment_end = segment_start + len(chunk)
            if segment_end <= start:
                continue
            if segment_start >= end:
                break
            offset = max(0, start - segment_start)
            count = min(len(chunk) - offset, end - (segment_start + offset))
            if count > 0:
                output.extend(chunk[offset:offset + count])
        return bytes(output)

    def _consume(self, size: int) -> bytes:
        output = self._peek(self._cursor, size)
        if output:
            self._cursor += len(output)
        return output

    def _read_more(self, deadline: float, wait_for_first_byte: bool) -> bool:
        while time.monotonic() < deadline:
            available = int(self._ser.in_waiting)
            if available > 0:
                chunk = self._read_serial_into_segments(
                    min(available, self._max_read_bytes)
                )
                if chunk:
                    return True
                continue

            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            if not wait_for_first_byte:
                time.sleep(min(self._poll_interval_s, remaining))
                continue

            previous_timeout = self._ser.timeout
            if previous_timeout is not None and float(previous_timeout) <= 0:
                time.sleep(min(self._poll_interval_s, remaining))
                continue
            effective_timeout = (
                remaining if previous_timeout is None
                else min(float(previous_timeout), remaining)
            )
            timeout_changed = effective_timeout != previous_timeout
            if timeout_changed:
                self._ser.timeout = effective_timeout
            try:
                chunk = self._read_serial_into_segments(1)
            finally:
                if timeout_changed:
                    self._ser.timeout = previous_timeout
            if chunk:
                return True
        return False

    def readline_with_host_timestamps(
            self, deadline: float, max_bytes: int = 512,
            retain_until_ack: bool = False,
    ) -> tuple[bytes, int | None, int | None]:
        """Return line and host observations, optionally retaining it until accepted."""
        if max_bytes < 1:
            raise ValueError("serial response line bound must be positive")
        if self._capture_pending is not None or self._line_pending is not None:
            raise RuntimeError("previous buffered serial data is not acknowledged")
        start = self._cursor
        first_byte_read_ns: int | None = None
        while time.monotonic() < deadline:
            raw = bytearray()
            local_cursor = start
            line_complete_ns: int | None = None
            for chunk, observed_ns, segment_start in self._segments:
                offset = max(0, local_cursor - segment_start)
                if offset >= len(chunk):
                    continue
                newline = chunk.find(b"\n", offset)
                count = (newline - offset + 1 if newline >= 0
                         else len(chunk) - offset)
                if len(raw) + count > max_bytes:
                    raise ValueError(
                        f"serial response line exceeded the {max_bytes}-byte bound"
                    )
                if first_byte_read_ns is None and count:
                    first_byte_read_ns = observed_ns
                raw.extend(chunk[offset:offset + count])
                local_cursor += count
                if newline >= 0:
                    line_complete_ns = observed_ns
                    break
            if line_complete_ns is not None:
                result = bytes(raw)
                if retain_until_ack:
                    self._line_pending = (start, start + len(result))
                else:
                    self._cursor = start + len(result)
                return result, first_byte_read_ns, line_complete_ns
            if not self._read_more(deadline, wait_for_first_byte=first_byte_read_ns is None):
                break
        raw = self._peek(start, self._buffered_end - start)
        if retain_until_ack and raw:
            self._line_pending = (start, start + len(raw))
        elif raw:
            self._cursor = start + len(raw)
        return raw, first_byte_read_ns, None

    def pending_line_bytes(self) -> bytes:
        if self._line_pending is None:
            return b""
        start, end = self._line_pending
        return self._peek(start, end - start)

    def acknowledge_line_read(self, size: int) -> None:
        if self._line_pending is None:
            if size == 0:
                return
            raise RuntimeError("no retained serial line is awaiting acknowledgment")
        start, end = self._line_pending
        if size != end - start:
            raise ValueError("line acknowledgment length does not match retained bytes")
        if self._cursor < start:
            self._cursor = start
        if self._cursor < end:
            self._cursor = end
        self._line_pending = None

    def read_capture(self, size: int) -> bytes:
        """Return an uncommitted capture chunk that survives caller interruption."""
        if size <= 0:
            return b""
        if self._capture_pending is not None or self._line_pending is not None:
            raise RuntimeError("previous capture chunk has not been acknowledged")
        while self._buffered_bytes < size:
            available = int(self._ser.in_waiting)
            if available <= 0:
                if self._buffered_bytes == 0:
                    time.sleep(self._poll_interval_s)
                break
            request = min(size - self._buffered_bytes,
                          available, self._max_read_bytes)
            chunk = self._read_serial_into_segments(request)
            if not chunk:
                break
        count = min(size, self._buffered_bytes)
        data = self._peek(self._cursor, count)
        if data:
            self._capture_pending = (self._cursor, self._cursor + len(data))
        return data

    def pending_capture_bytes(self) -> bytes:
        """Return the outstanding transaction without consuming its source bytes."""
        if self._capture_pending is None:
            return b""
        start, end = self._capture_pending
        return self._peek(start, end - start)

    def acknowledge_capture_read(self, size: int) -> None:
        """Commit a retained capture chunk after its caller has persisted it."""
        if self._capture_pending is None:
            if size == 0:
                return
            raise RuntimeError("no retained capture chunk is awaiting acknowledgment")
        start, end = self._capture_pending
        if size != end - start:
            raise ValueError("capture acknowledgment length does not match retained bytes")
        if self._cursor < start:
            self._cursor = start
        if self._cursor < end:
            self._cursor = end
        self._capture_pending = None

    def read(self, size: int) -> bytes:
        """Read ordered bytes, draining any line-reader over-read first."""
        if size <= 0:
            return b""
        if self._capture_pending is not None or self._line_pending is not None:
            raise RuntimeError("cannot perform a committed read while capture bytes are pending")
        start = self._cursor
        output = self._peek(start, size)
        while len(output) < size:
            available = int(self._ser.in_waiting)
            if available <= 0:
                if output:
                    break
                time.sleep(self._poll_interval_s)
                break
            chunk = self._read_serial_into_segments(
                min(size - len(output), available, self._max_read_bytes)
            )
            if not chunk:
                break
            output = self._peek(start, size)
        self._cursor = start + len(output)
        return output


def _readline_with_host_timestamps(reader: _BufferedSerialReader, deadline: float,
                                   max_bytes: int = 512,
                                   retain_until_ack: bool = False,
                                   ) -> tuple[bytes, int | None, int | None]:
    """Read a line while retaining host-side bulk-read observation times."""
    return reader.readline_with_host_timestamps(
        deadline, max_bytes, retain_until_ack=retain_until_ack
    )


def parse_rx_lowif_begin(line: bytes) -> dict[str, Any]:
    """Parse the finite direct-IQ_EST low-IF capture header."""
    match = _RX_BEGIN_LOWIF.fullmatch(line)
    if match is None:
        raise ValueError(f"invalid RX_BEGIN_LOWIF line: {line!r}")
    fields = list(map(int, match.groups()))
    (frames, samples, channel, requested_if, realized_if, pll_offset_units,
     cic_decimation, cpu_mhz, e4_count, e4_mean, e4_min, e4_max,
     e4_series_count, e4_stride, iq_frames, e4_frames) = fields
    expected_frames = (samples + 63) // 64
    expected_e4 = (samples + 3) // 4
    expected_realized_if = (-pll_offset_units * 1000000) // 1024
    if (samples < 64 or samples > MAX_RX_SAMPLES or channel < 1 or channel > 13
            or not 20000 <= requested_if <= 400000
            or not -410 <= pll_offset_units <= -20
            or realized_if != expected_realized_if
            or not 4 <= cic_decimation <= 512 or cpu_mhz <= 0
            or e4_count != samples or e4_min > e4_mean or e4_mean > e4_max
            or e4_series_count != expected_e4 or e4_stride != 4
            or iq_frames != expected_frames or e4_frames != expected_frames
            or frames != iq_frames + e4_frames):
        raise ValueError("RX_BEGIN_LOWIF fields are inconsistent")
    return {
        "frames": frames,
        "sample_count": samples,
        "channel": channel,
        "window_k": 5,
        "cpu_mhz": cpu_mhz,
        "decimation": 1,
        "raw_sample_count": samples,
        "records_per_frame": 64,
        "e4_metrics": {
            "e4_register": "0x600005E4",
            "e4_count": e4_count,
            "e4_mean_raw_u32": e4_mean,
            "e4_min_raw_u32": e4_min,
            "e4_max_raw_u32": e4_max,
            "e4_series_available": True,
            "e4_series_count": e4_series_count,
            "e4_series_stride": e4_stride,
            "sample_decimation": 1,
            "series_value_processing": "single raw E4 register read at each CIC output",
            "e4_scale": "raw 32-bit register values; physical-power calibration not established",
        },
        "e4_series_count": e4_series_count,
        "e4_series_stride": e4_stride,
        "iq_frames": iq_frames,
        "e4_frames": e4_frames,
        "moment_series_available": False,
        "moment_series_count": 0,
        "moment_series_stride": None,
        "moment_frames": 0,
        "pll_offset_units": pll_offset_units,
        "low_if_requested_hz": requested_if,
        "low_if_realized_hz": realized_if,
        "low_if_cic_decimation": cic_decimation,
        "low_if_raw_estimator_calls": samples * cic_decimation + 1,
    }


def parse_rx_prepared(line: str, channel: int, firmware: dict[str, Any],
                      requested_profile: str = RX_GAIN_PROFILE_FIXED,
                      pll_offset_units: int = 0) -> dict[str, Any]:
    """Validate the receiver-on preparation response and its gain readback."""
    prefix = f"RX_PREPARED channel={channel} window_ms=15000 radio=rx-idle"
    offset_supported = firmware.get("rx_pll_offset_supported") is True
    if pll_offset_units != 0 and not offset_supported:
        raise ValueError("receiver firmware does not report fractional-PLL offset support")
    offset_suffix = f" pll_offset_units={pll_offset_units}" if offset_supported else ""
    supported = firmware.get("rx_gain_supported_profiles")
    if supported is not None and requested_profile not in supported:
        raise ValueError(f"receiver firmware does not support gain profile {requested_profile!r}")
    if supported is None and requested_profile != RX_GAIN_PROFILE_FIXED:
        raise ValueError(f"receiver firmware does not report support for gain profile {requested_profile!r}")
    profile = firmware.get("rx_gain_capture_profile")
    if profile is None:
        if requested_profile != RX_GAIN_PROFILE_FIXED or line != prefix + offset_suffix:
            raise ValueError(f"unexpected RX_PREPARED response: {line!r}")
        return {
            "gain_profile": "not-reported",
            "readback_verified": False,
            "pll_offset_units": pll_offset_units if offset_supported else None,
        }
    if requested_profile == RX_GAIN_PROFILE_AGC:
        expected = f"{prefix} gain_profile=agc gain_state=agc readback=1{offset_suffix}"
        if line != expected:
            raise ValueError(f"RX AGC profile was not verified: {line!r}")
        return {
            "gain_profile": RX_GAIN_PROFILE_AGC,
            "gain_state": "agc",
            "readback_verified": True,
            "pll_offset_units": pll_offset_units if offset_supported else None,
        }
    if requested_profile != RX_GAIN_PROFILE_FIXED or profile != RX_GAIN_PROFILE_FIXED:
        raise ValueError(f"receiver firmware cannot verify gain profile {requested_profile!r}")
    rf = firmware.get("rx_gain_capture_rf")
    vga = firmware.get("rx_gain_capture_vga")
    expected = f"{prefix} gain_profile={profile} rf={rf} vga={vga} readback=1{offset_suffix}"
    if line != expected:
        raise ValueError(f"RX gain profile was not verified: {line!r}")
    return {
        "gain_profile": profile,
        "rf_gain_code": int(rf),
        "vga_gain_code": int(vga),
        "readback_verified": True,
        "pll_offset_units": pll_offset_units if offset_supported else None,
    }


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
                if ("rx_gain_state" in info and
                        (info.get("rx_gain_state") != "agc"
                         or info.get("rx_gain_restore_ok") is not True)):
                    raise RuntimeError("RX specimen did not verify the startup AGC/off state")
                return info
    raise TimeoutError("RX specimen identity was not verified; no capture started")


def _read_rx_end(ser: serial.Serial | _BufferedSerialReader, wire: bytearray,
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
        if isinstance(ser, _BufferedSerialReader):
            before = len(wire)
            last = b""
            try:
                last, _first_ns, _complete_ns = ser.readline_with_host_timestamps(
                    deadline, retain_until_ack=True
                )
                if last:
                    wire.extend(last)
                    ser.acknowledge_line_read(len(last))
            except KeyboardInterrupt as interrupt:
                pending = ser.pending_line_bytes()
                appended = max(0, len(wire) - before)
                if pending and appended < len(pending):
                    wire.extend(pending[appended:])
                    ser.acknowledge_line_read(len(pending))
                setattr(interrupt, "receipt_message",
                        "KeyboardInterrupt while reading RX_END")
                setattr(interrupt, "interrupted_read_drain",
                        _drain_interrupted_capture_reader(ser, wire))
                raise
        else:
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
                         parser: FrameParser, error: BaseException) -> None:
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


def _record_attempt_failure(prefix: str | Path, wire: bytearray,
                            parser: FrameParser, error: BaseException,
                            info: Mapping[str, Any] | None,
                            receiver_preparation: Mapping[str, Any] | None,
                            rx_begin_line: str | None,
                            terminal_acknowledged: bool,
                            device_alias: str, channel: int,
                            sample_count: int, window_k: int,
                            decimation: int,
                            firmware_readback_provenance: Mapping[str, Any] | None = None,
                            host_capture_timing: Mapping[str, Any] | None = None,
                            rx_accept_line: str | None = None,
                            receiver_cleanup: Mapping[str, Any] | None = None,
                            capture_request_write_attempted: bool = False,
                            capture_acceptance_state: str = "unknown",
                            rx_begin_received: bool = False,
                            receiver_arm_request_attempted: bool = False) -> None:
    """Persist a diagnostic for failed captures and ambiguous raw-register attempts."""
    _retain_partial_wire(prefix, wire, parser, error)
    wire_path = append_suffix(prefix, ".partial.s26wire")
    wire_bytes = bytes(wire)
    safe_info = ({key: value for key, value in info.items()
                  if key not in {"chip_id", "flash_chip_id"}}
                 if isinstance(info, Mapping) else None)
    receipt = {
        "schema": "sdr8266-rx-capture-attempt-v1",
        "claim_class": "PHYSICAL-CAPTURE-ATTEMPT",
        "result": "INCONCLUSIVE",
        "stage": getattr(error, "stage", "unknown"),
        "capture_started": getattr(error, "capture_started", True),
        "error": getattr(error, "receipt_message", None) or str(error) or type(error).__name__,
        "device_alias": device_alias,
        "channel": channel,
        "requested_samples": sample_count,
        "window_k": window_k,
        "sample_decimation": decimation,
        "device_info": safe_info,
        "firmware_readback_provenance": dict(firmware_readback_provenance)
        if isinstance(firmware_readback_provenance, Mapping) else None,
        "receiver_preparation": dict(receiver_preparation)
        if isinstance(receiver_preparation, Mapping) else None,
        "receiver_arm_request_attempted": bool(receiver_arm_request_attempted),
        "host_capture_timing": dict(host_capture_timing)
        if isinstance(host_capture_timing, Mapping) else None,
        "rx_accept_line": rx_accept_line,
        "capture_request_write_attempted": bool(capture_request_write_attempted),
        "capture_acceptance_state": capture_acceptance_state,
        "rx_begin_received": bool(rx_begin_received),
        "receiver_cleanup": dict(receiver_cleanup)
        if isinstance(receiver_cleanup, Mapping) else None,
        "rx_begin_line": rx_begin_line,
        "terminal_acknowledgment_received": bool(terminal_acknowledged),
        "partial_wire_file": wire_path.name if wire_bytes else None,
        "partial_wire_sha256": hashlib.sha256(wire_bytes).hexdigest() if wire_bytes else None,
        "partial_wire_bytes": len(wire_bytes),
        "interrupted_read_drain": getattr(error, "interrupted_read_drain", None),
        "frame_stats": {
            "valid": parser.stats.frames_ok,
            "crc_errors": parser.stats.crc_errors,
            "malformed": parser.stats.malformed,
            "resync_bytes": parser.stats.resync_bytes,
            "sequence_gaps": parser.stats.sequence_gaps,
            "duplicate_or_reordered": parser.stats.duplicate_or_reordered,
        },
    }
    path = append_suffix(prefix, ".attempt.json")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8", newline="\n")
        setattr(error, "failure_receipt_file", path.name)
    except OSError as write_error:
        setattr(error, "failure_receipt_error", str(write_error))


def _drain_interrupted_capture_reader(
        reader: serial.Serial | _BufferedSerialReader, wire: bytearray,
        max_drain_bytes: int = 16 * 1024 * 1024) -> dict[str, Any]:
    """Append currently buffered receive bytes before an interrupted port closes."""
    wire_start = len(wire)
    drained = 0
    error: str | None = None

    if isinstance(reader, _BufferedSerialReader):
        pending_line = reader.pending_line_bytes()
        if pending_line:
            wire.extend(pending_line)
            reader.acknowledge_line_read(len(pending_line))
        pending_capture = reader.pending_capture_bytes()
        if pending_capture:
            wire.extend(pending_capture)
            reader.acknowledge_capture_read(len(pending_capture))

    while drained < max_drain_bytes:
        try:
            available = int(reader.in_waiting)
        except Exception as exc:
            if isinstance(reader, _BufferedSerialReader) and reader._buffered_bytes:
                available = reader._buffered_bytes
                error = f"serial handle unavailable; draining {available} reader-buffered bytes only: {exc}"
            else:
                error = f"could not inspect buffered serial bytes: {exc}"
                break
        if available <= 0:
            break
        request = min(available, 64 * 1024, max_drain_bytes - drained)
        before = len(wire)
        chunk = b""
        try:
            chunk = (reader.read_capture(request)
                     if isinstance(reader, _BufferedSerialReader)
                     else reader.read(request))
            if not chunk:
                break
            wire.extend(chunk)
            if isinstance(reader, _BufferedSerialReader):
                reader.acknowledge_capture_read(len(chunk))
        except KeyboardInterrupt:
            if isinstance(reader, _BufferedSerialReader):
                pending = reader.pending_capture_bytes()
                appended = max(0, len(wire) - before)
                if pending and appended < len(pending):
                    wire.extend(pending[appended:])
                if pending:
                    reader.acknowledge_capture_read(len(pending))
            elif chunk:
                appended = max(0, len(wire) - before)
                if appended < len(chunk):
                    wire.extend(chunk[appended:])
            error = "a second KeyboardInterrupt interrupted the bounded receive drain"
            break
        except Exception as exc:
            error = f"could not drain buffered serial bytes: {exc}"
            break
        drained += len(chunk)

    try:
        remaining = int(reader.in_waiting)
    except Exception as exc:
        remaining = (reader._buffered_bytes
                     if isinstance(reader, _BufferedSerialReader) else None)
        if error is None:
            error = f"could not verify remaining serial bytes: {exc}"
    limit_reached = drained >= max_drain_bytes and remaining not in (None, 0)
    if limit_reached and error is None:
        error = f"bounded drain stopped with {remaining} serial bytes still available"
    return {
        "result": "PASS" if error is None and remaining == 0 else "PARTIAL",
        "bytes_drained": len(wire) - wire_start,
        "bytes_available_after_drain": remaining,
        "drain_limit_bytes": max_drain_bytes,
        "limit_reached": limit_reached,
        "parser_includes_drained_bytes": False,
        "error": error,
        "claim": (
            "retains bytes already returned to capture_rx plus bytes available from "
            "the host serial reader at interruption handling; it cannot establish "
            "whether bytes still in flight outside host buffers were received"
        ),
    }


@contextmanager
def _capture_interruption_guard(reader_provider: Callable[[], Any], wire: bytearray):
    """Persist buffered capture bytes while the serial handle is still open."""
    try:
        yield
    except KeyboardInterrupt as interrupt:
        if not getattr(interrupt, "interrupted_read_drain", None):
            reader = reader_provider()
            if reader is not None:
                if isinstance(reader, _BufferedSerialReader):
                    pending_line = reader.pending_line_bytes()
                    if pending_line:
                        wire.extend(pending_line)
                        reader.acknowledge_line_read(len(pending_line))
                    pending_capture = reader.pending_capture_bytes()
                    if pending_capture:
                        wire.extend(pending_capture)
                        reader.acknowledge_capture_read(len(pending_capture))
                setattr(interrupt, "interrupted_read_drain",
                        _drain_interrupted_capture_reader(reader, wire))
        raise


def _write_e4_series(prefix: str | Path, values: np.ndarray, sample_rate_hz: float,
                     sample_stride: int, device_alias: str, channel: int,
                     window_k: int, output_sample_count: int,
                     decimation: int = 1, pll_offset_units: int = 0) -> dict[str, Any]:
    """Write a raw E4 sidecar with enough metadata to align it to CF32/IQ records."""
    prefix_path = Path(prefix)
    data_path = append_suffix(prefix_path, ".e4u32")
    sidecar_path = append_suffix(prefix_path, ".e4u32.json")
    little_endian = np.ascontiguousarray(values, dtype=E4_RECORD_DTYPE)
    raw = little_endian.tobytes()
    data_path.write_bytes(raw)
    digest = hashlib.sha256(raw).hexdigest()
    metadata = {
        "format": "SDR8266-E4U32-v1",
        "claim_class": "PHYSICAL",
        "device_alias": device_alias,
        "register": "0x600005E4",
        "endianness": "little",
        "raw_file": data_path.name,
        "raw_sha256": digest,
        "sample_count": int(little_endian.size),
        "iq_sample_stride": int(sample_stride),
        "iq_sample_indices": "0, stride, 2*stride, ...",
        "iq_sample_rate_hz_observed": float(sample_rate_hz),
        "e4_sample_rate_hz_derived": float(sample_rate_hz / sample_stride),
        "sample_decimation": int(decimation),
        "raw_acquisition_sample_count": int(output_sample_count * decimation),
        "raw_register_reads_represented_by_series": int(
            min(little_endian.size * sample_stride, output_sample_count) * decimation
        ),
        "series_value_processing": (
            f"arithmetic mean of {decimation} raw E4 register reads"
            if decimation > 1 else "single raw E4 register read"
        ),
        "estimator_channel": int(channel),
        "estimator_window_k": int(window_k),
        "requested_pll_offset_units": int(pll_offset_units),
        "pll_offset_unit_hz": RX_PLL_OFFSET_UNIT_HZ,
        "paired_iq_file": append_suffix(prefix_path, ".cf32").name,
        "scale": "raw 32-bit register values; not calibrated RF power",
    }
    sidecar_path.write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n",
                            encoding="utf-8", newline="\n")
    metadata_digest = hashlib.sha256(sidecar_path.read_bytes()).hexdigest()
    return {
        "raw_file": data_path.name,
        "metadata_file": sidecar_path.name,
        "raw_sha256": digest,
        "metadata_sha256": metadata_digest,
        "sample_count": int(little_endian.size),
        "sample_stride": int(sample_stride),
        "sample_rate_hz_derived": float(sample_rate_hz / sample_stride),
    }


def _write_rx_iq_moment_series(
    prefix: str | Path, values: np.ndarray, sample_rate_hz: float,
    sample_stride: int, device_alias: str, channel: int, window_k: int,
    output_sample_count: int, decimation: int, pll_offset_units: int,
) -> dict[str, Any]:
    """Write raw register snapshots without asserting their undocumented scale."""
    prefix_path = Path(prefix)
    data_path = append_suffix(prefix_path, ".rxmom4u32")
    sidecar_path = append_suffix(prefix_path, ".rxmom4u32.json")
    records = np.ascontiguousarray(values, dtype=IQ_MOMENT_RECORD_DTYPE)
    raw = records.tobytes()
    data_path.write_bytes(raw)
    digest = hashlib.sha256(raw).hexdigest()
    metadata = {
        "format": "SDR8266-RX-IQ-RAW-U32X4-v1",
        "claim_class": "PHYSICAL",
        "device_alias": device_alias,
        "register_addresses": ["0x60000580", "0x60000584", "0x60000588", "0x6000058C"],
        "field_semantics_verified": False,
        "endianness": "little",
        "raw_file": data_path.name,
        "raw_sha256": digest,
        "sample_count": int(records.size),
        "record_size_bytes": IQ_MOMENT_RECORD_DTYPE.itemsize,
        "iq_sample_stride": int(sample_stride),
        "iq_sample_indices": "0, stride, 2*stride, ...",
        "iq_sample_rate_hz_observed": float(sample_rate_hz),
        "snapshot_rate_hz_derived": float(sample_rate_hz / sample_stride),
        "sample_decimation": int(decimation),
        "raw_acquisition_sample_count": int(output_sample_count * decimation),
        "snapshot_alignment": (
            "four raw register words read after the final IQ_EST window represented by "
            "the selected decimated IQ output record"
        ),
        "estimator_channel": int(channel),
        "estimator_window_k": int(window_k),
        "requested_pll_offset_units": int(pll_offset_units),
        "pll_offset_unit_hz": RX_PLL_OFFSET_UNIT_HZ,
        "paired_iq_file": append_suffix(prefix_path, ".cf32").name,
        "scale": "uninterpreted raw register words; not calibrated power or voltage",
    }
    sidecar_path.write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n",
                            encoding="utf-8", newline="\n")
    metadata_digest = hashlib.sha256(sidecar_path.read_bytes()).hexdigest()
    return {
        "raw_file": data_path.name,
        "metadata_file": sidecar_path.name,
        "raw_sha256": digest,
        "metadata_sha256": metadata_digest,
        "sample_count": int(records.size),
        "sample_stride": int(sample_stride),
        "sample_rate_hz_derived": float(sample_rate_hz / sample_stride),
        "register_addresses": metadata["register_addresses"],
        "field_semantics_verified": False,
    }


def identify_rx(port: str, baud: int = 115200) -> dict[str, Any]:
    """Perform one-shot RX firmware identity and disabled-startup check."""
    if baud not in {115200, 460800}:
        raise ValueError("RX identity baud must be a pinned 115200 or 460800 profile")
    validate_candidate(port)
    with _connect(port, baud, timeout=0.25) as ser:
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


def _post_accept_disarm(port: str) -> dict[str, Any]:
    """Run the explicit DISARM/readback path after an interrupted or failed RX operation."""
    result = disarm_rx(port)
    if (not isinstance(result, Mapping) or result.get("result") != "PASS"
            or result.get("sdk_opmode_readback") != "off"):
        raise RuntimeError("RX DISARM did not positively verify radio-off state")
    return dict(result)


def capture_rx(port: str, device_alias: str, channel: int, sample_count: int,
               window_k: int, owned_source_label: str, output_prefix: str | Path,
               timeout_s: float = 60.0, prepare_receiver: bool = False,
               before_capture: Callable[[], None] | None = None,
               after_capture_request: Callable[[], None] | None = None,
               decimation: int = 1,
               gain_profile: str = RX_GAIN_PROFILE_FIXED,
               pll_offset_units: int = 0,
               capture_moments: bool = False,
               capture_raw_registers: bool = False,
               low_if_hz: int | None = None,
               low_if_decimation: int = 256,
               expected_firmware_version: str | None = None,
               expected_cpu_mhz: int | None = None,
               expected_flash_bytes: int | None = None,
               expected_firmware_sha256: str | None = None,
               firmware_readback_provenance: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Capture finite IQ_EST samples after explicit source label and firmware arm."""
    stage = "host-validation"
    capture_started: bool | None = False
    capture_begin_received_monotonic_ns: int | None = None
    early_accept_ack = (
        capture_raw_registers and expected_firmware_version == "0.2.2-rawreg"
    )
    capture_request_write_attempted = False
    receiver_arm_request_attempted = False
    capture_acceptance_state = "not-attempted"
    rx_begin_received = False
    try:
        if not isinstance(capture_raw_registers, bool):
            raise ValueError("capture_raw_registers must be a boolean")
        minimum_samples = 2 if capture_raw_registers else 64
        maximum_samples = MAX_RAW_REGISTER_OUTPUTS if capture_raw_registers else MAX_RX_SAMPLES
        if not 1 <= channel <= 13 or not minimum_samples <= sample_count <= maximum_samples:
            raise ValueError(
                f"channel must be 1..13 and sample count {minimum_samples}..{maximum_samples}"
            )
        low_if = low_if_hz is not None
        if not low_if and not 8 <= window_k <= 12:
            raise ValueError("window k must be 8..12")
        if low_if and (not isinstance(low_if_hz, int) or isinstance(low_if_hz, bool)
                       or not 20000 <= low_if_hz <= 400000):
            raise ValueError("low-IF frequency must be an integer from 20 kHz to 400 kHz")
        if low_if and (not isinstance(low_if_decimation, int)
                       or isinstance(low_if_decimation, bool)
                       or not 4 <= low_if_decimation <= 512):
            raise ValueError("low-IF CIC decimation must be 4..512")
        if decimation not in (1, 4, 16):
            raise ValueError("sample decimation must be 1, 4, or 16")
        if not isinstance(capture_moments, bool):
            raise ValueError("capture_moments must be a boolean")
        if capture_raw_registers and (capture_moments or low_if):
            raise ValueError("raw-register capture cannot be combined with moments or low-IF")
        if capture_raw_registers and (
                gain_profile != RX_GAIN_PROFILE_FIXED or pll_offset_units != 0):
            raise ValueError("raw-register replay requires fixed gain and centered RX PLL")
        if capture_raw_registers:
            if (expected_firmware_version not in {
                    "0.2.0-rawreg", "0.2.1-rawreg", "0.2.2-rawreg"}
                    or expected_cpu_mhz != 160
                    or expected_flash_bytes != 4 * 1024 * 1024
                    or not isinstance(expected_firmware_sha256, str)
                    or re.fullmatch(r"[0-9A-Fa-f]{64}", expected_firmware_sha256) is None):
                raise ValueError("raw-register capture requires the pinned 160 MHz, 4 MiB candidate identity")
            if not isinstance(firmware_readback_provenance, Mapping):
                raise ValueError("raw-register capture requires a verified flash readback receipt")
            readback_identity = {
                "schema": "sdr8266-iqest-rawreg-flash-v1",
                "result": "PASS",
                "board": "Board C/right Wemos D1 mini",
                "port": port.upper(),
                "chip": "ESP8266EX",
                "firmware_version": expected_firmware_version,
                "cpu_mhz": expected_cpu_mhz,
                "flash_bytes": expected_flash_bytes,
                "image_sha256": expected_firmware_sha256.upper(),
                "readback_sha256": expected_firmware_sha256.upper(),
                "readback_result": "PASS",
                "preflight_result": "PASS",
                "preflight_radio_off": True,
            }
            if any(firmware_readback_provenance.get(key) != value
                   for key, value in readback_identity.items()):
                raise ValueError("flash readback receipt does not match the pinned Board C candidate")
        if low_if and (capture_moments or capture_raw_registers or decimation != 1):
            raise ValueError("low-IF uses CIC decimation and does not support RX_IQ moment capture")
        if gain_profile not in RX_GAIN_PROFILES:
            raise ValueError(f"gain profile must be one of {RX_GAIN_PROFILES}")
        if (not isinstance(pll_offset_units, int) or isinstance(pll_offset_units, bool)
                or abs(pll_offset_units) > MAX_RX_PLL_OFFSET_UNITS):
            raise ValueError(f"PLL offset units must be an integer in -{MAX_RX_PLL_OFFSET_UNITS}..{MAX_RX_PLL_OFFSET_UNITS}")
        if low_if and pll_offset_units != 0:
            raise ValueError("low-IF supplies its own LO offset; do not combine it with a center-offset request")
        label = owned_source_label.strip()
        if not label:
            raise ValueError("an owned, authorized RF source label is required")
        prefix = Path(output_prefix)
        stage = "artifact-preflight"
        for suffix in (".partial.s26wire", ".attempt.json", ".s26wire", ".cf32", ".cf32.json",
                       ".e4u32", ".e4u32.json", ".rxmom4u32",
                       ".rxmom4u32.json", ".capture.json", ".rawreg-replay.json"):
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
    receiver_preparation: dict[str, Any] | None = None
    info: dict[str, Any] = {}
    rx_begin_line: str | None = None
    rx_accept_line: str | None = None
    rx_accept_ccount: int | None = None
    rawreg_accept_ack_received = False
    host_capture_timing: dict[str, Any] = {
        "clock_domain": "host time.perf_counter_ns; serial API and host-read observations",
        "timestamps_are_wire_times": False,
        "frame_transfer_timeout_s": float(timeout_s),
    }
    receiver_cleanup: dict[str, Any] | None = None
    capture_reader: serial.Serial | _BufferedSerialReader | None = None
    end_acknowledged = False
    receiver_prepared = (
        prepare_receiver or gain_profile == RX_GAIN_PROFILE_AGC or pll_offset_units != 0 or low_if
    )

    def safe_receiver_cleanup() -> dict[str, Any] | None:
        if not receiver_arm_request_attempted or end_acknowledged:
            return None
        try:
            return _post_accept_disarm(port)
        except KeyboardInterrupt:
            return {
                "result": "FAIL",
                "error": (
                    "a second KeyboardInterrupt interrupted verified RX DISARM; "
                    "radio-off state is unknown"
                ),
            }
        except Exception as cleanup_error:
            return {"result": "FAIL", "error": str(cleanup_error)}

    try:
        stage = "device-identity"
        with _connect(port, 115200, timeout=0.25) as ser, _capture_interruption_guard(
                lambda: capture_reader, wire):
            info = _rx_info(ser)
            if capture_raw_registers and (
                    info.get("version") != expected_firmware_version
                    or info.get("cpu_mhz") != expected_cpu_mhz
                    or info.get("flash_bytes") != expected_flash_bytes
                    or info.get("chip") != "ESP8266EX"):
                raise ValueError("live INFO does not match the pinned raw-register candidate identity")
            if capture_raw_registers:
                ccount_supported = info.get("rawreg_accept_ccount_supported") is True
                ack_supported = info.get("rawreg_accept_ack_supported") is True
                if expected_firmware_version in {"0.2.1-rawreg", "0.2.2-rawreg"}:
                    if not ccount_supported:
                        raise ValueError("pinned raw-register firmware lacks command-accept CCOUNT support")
                elif (info.get("rawreg_accept_ccount_supported") is not None
                      and info.get("rawreg_accept_ccount_supported") is not False):
                    raise ValueError("raw-register INFO advertises an unpinned command-accept timing capability")
                if expected_firmware_version == "0.2.2-rawreg":
                    if not ack_supported:
                        raise ValueError("raw-register INFO lacks the pinned early-ACK capability")
                elif (info.get("rawreg_accept_ack_supported") is not None
                      and info.get("rawreg_accept_ack_supported") is not False):
                    raise ValueError("raw-register early-ACK capability does not match the pinned firmware profile")
            supported_profiles = info.get("rx_gain_supported_profiles")
            if supported_profiles is None:
                if gain_profile != info.get("rx_gain_capture_profile", RX_GAIN_PROFILE_FIXED):
                    raise ValueError(
                        f"receiver firmware does not report support for gain profile {gain_profile!r}"
                    )
            elif gain_profile not in supported_profiles:
                raise ValueError(
                    f"receiver firmware does not support gain profile {gain_profile!r}"
                )
            if (capture_moments
                    and info.get("rx_iq_moment_registers_supported") is not True):
                raise ValueError(
                    "receiver firmware does not advertise raw RX_IQ moment register capture"
                )
            if capture_raw_registers:
                if info.get("raw_register_capture_supported") is not True:
                    raise ValueError("receiver firmware does not advertise raw-register capture")
                if int(info.get("raw_register_output_limit", 0)) < sample_count:
                    raise ValueError("requested output count exceeds the raw-register firmware bound")
                if int(info.get("raw_register_record_bytes", 0)) != RAW_REGISTER_RECORD_DTYPE.itemsize:
                    raise ValueError("receiver raw-register record size is not the qualified 12-byte format")
                minimum_heap = int(info.get("raw_register_min_free_heap", 0))
                if (minimum_heap < RAW_REGISTER_MIN_FREE_HEAP
                        or int(info.get("heap_free", 0)) < minimum_heap):
                    raise ValueError("receiver free heap is below the raw-register admission threshold")
            if capture_moments:
                moment_sample_limit = int(info.get("max_rx_iq_moment_samples", 0))
                if sample_count > moment_sample_limit:
                    raise ValueError(
                        "requested sample count exceeds the advertised raw RX_IQ moment buffer bound"
                    )
            if low_if:
                if info.get("low_if_capture_supported") is not True:
                    raise ValueError("receiver firmware does not support direct-IQ_EST low-IF capture")
                low_if_offset = -((low_if_hz * 1024 + 500000) // 1000000)
                if abs(low_if_offset) > int(info.get("low_if_offset_max_units", 0)):
                    raise ValueError("requested low-IF exceeds the advertised fractional-PLL range")
                low_if_range = info.get("low_if_decimation_range", [])
                if (not isinstance(low_if_range, list) or len(low_if_range) != 2
                        or not int(low_if_range[0]) <= low_if_decimation <= int(low_if_range[1])):
                    raise ValueError("requested low-IF CIC decimation is outside the advertised range")
            device_max_samples = int(info.get("max_samples", MAX_RX_SAMPLES))
            if sample_count > device_max_samples:
                raise ValueError(
                    f"requested {sample_count} results exceeds this firmware's {device_max_samples}-result bound"
                )
            device_max_decimation = int(info.get("max_decimation", 1))
            if decimation > device_max_decimation:
                raise ValueError(
                    f"requested decimation {decimation} exceeds this firmware's {device_max_decimation}x bound"
                )
            if pll_offset_units != 0:
                supported = info.get("rx_pll_offset_supported") is True
                maximum = int(info.get("rx_pll_offset_max_units", 0))
                if not supported or abs(pll_offset_units) > maximum:
                    raise ValueError(
                        "receiver firmware does not support the requested bounded PLL offset"
                    )
            ser.reset_input_buffer()
            stage = "arm-request"
            if receiver_prepared or pll_offset_units != 0:
                profile_suffix = (
                    f" {gain_profile}"
                    if gain_profile != RX_GAIN_PROFILE_FIXED or pll_offset_units != 0
                    else ""
                )
                pll_suffix = f" {pll_offset_units}" if pll_offset_units != 0 else ""
                receiver_arm_request_attempted = True
                ser.write(f"RX PREPARE {channel}{profile_suffix}{pll_suffix}\n".encode("ascii"))
                arm = ser.readline().decode("ascii", errors="replace").strip()
                try:
                    receiver_preparation = parse_rx_prepared(
                        arm, channel, info, requested_profile=gain_profile,
                        pll_offset_units=pll_offset_units,
                    )
                except ValueError as exc:
                    raise RuntimeError(f"RX prepare rejected: {arm!r}") from exc
            else:
                receiver_arm_request_attempted = True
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
            if low_if:
                command = (f"RX CAPTURE_LOWIF {channel} {sample_count} "
                           f"{low_if_hz} {low_if_decimation}\n")
            elif capture_raw_registers:
                command = (f"RX CAPTURE_RAWREG {channel} {sample_count} "
                           f"{window_k} {decimation}\n")
            else:
                command_name = (
                    "RX CAPTURE_MOMENTS_DECIMATED" if capture_moments and decimation > 1 else
                    "RX CAPTURE_MOMENTS" if capture_moments else
                    "RX CAPTURE_DECIMATED" if decimation > 1 else "RX CAPTURE"
                )
                suffix = f" {decimation}" if decimation > 1 else ""
                if pll_offset_units != 0:
                    suffix += f" {pll_offset_units}"
                command = f"{command_name} {channel} {sample_count} {window_k}{suffix}\n"
            capture_reader = (
                _BufferedSerialReader(ser) if early_accept_ack else ser
            )
            host_capture_timing["capture_request_write_api_start_perf_counter_ns"] = (
                time.perf_counter_ns()
            )
            request_write_started_monotonic = time.monotonic()
            capture_request_write_attempted = True
            capture_acceptance_state = "unknown"
            ser.write(command.encode("ascii"))
            host_capture_timing["capture_request_write_api_return_perf_counter_ns"] = (
                time.perf_counter_ns()
            )
            if after_capture_request is not None:
                stage = "post-capture-request-control"
                # This callback is part of the request-side control path and
                # intentionally remains immediately after the serial write.
                host_capture_timing["after_capture_request_callback_start_perf_counter_ns"] = (
                    time.perf_counter_ns()
                )
                after_capture_request()
                host_capture_timing["after_capture_request_callback_return_perf_counter_ns"] = (
                    time.perf_counter_ns()
                )
            deadline = request_write_started_monotonic + 10.0
            accept_deadline = request_write_started_monotonic + (
                RAWREG_ACCEPT_HOST_DEADLINE_NS / 1_000_000_000
            )
            if early_accept_ack:
                host_capture_timing["acceptance_deadline_ns"] = RAWREG_ACCEPT_HOST_DEADLINE_NS
                host_capture_timing["acceptance_deadline_passed"] = None
            line = b""
            if early_accept_ack:
                line, first_byte_ns, line_complete_ns = _readline_with_host_timestamps(
                    capture_reader, min(deadline, accept_deadline), retain_until_ack=True
                )
                if line:
                    if line.startswith(b"RX_ACCEPT_RAWREG"):
                        rx_accept_line = line.decode("ascii", errors="replace").strip()
                    elif line.startswith((b"RX_BEGIN ", b"RX_BEGIN_RAWREG ",
                                          b"RX_BEGIN_LOWIF ")):
                        rx_begin_line = line.decode("ascii", errors="replace").strip()
                    if (isinstance(capture_reader, _BufferedSerialReader)
                            and capture_reader.pending_line_bytes()):
                        capture_reader.acknowledge_line_read(len(line))
                host_capture_timing["rx_accept_first_byte_read_perf_counter_ns"] = first_byte_ns
                host_capture_timing["rx_accept_line_complete_perf_counter_ns"] = line_complete_ns
                if line_complete_ns is None:
                    host_capture_timing["acceptance_deadline_passed"] = False
                if line.startswith(b"RX_ACCEPT_RAWREG"):
                    rawreg_accept_ack_received = True
                    capture_started = True
                    rx_accept_line = line.decode("ascii", errors="replace").strip()
                if line.startswith(b"RX_ACCEPT_RAWREG ") and line_complete_ns is not None:
                    try:
                        rx_accept_ccount = parse_rx_accept(line)["ccount"]
                    except ValueError as exc:
                        raise RuntimeError(f"invalid RX_ACCEPT_RAWREG response: {line!r}") from exc
                    capture_acceptance_state = "accepted"
                    acceptance_latency_ns = (
                        line_complete_ns
                        - host_capture_timing["capture_request_write_api_start_perf_counter_ns"]
                    )
                    host_capture_timing["capture_request_write_start_to_accept_line_complete_ns"] = (
                        acceptance_latency_ns
                    )
                    host_capture_timing["acceptance_deadline_passed"] = (
                        acceptance_latency_ns <= RAWREG_ACCEPT_HOST_DEADLINE_NS
                    )
                    if acceptance_latency_ns > RAWREG_ACCEPT_HOST_DEADLINE_NS:
                        raise RuntimeError(
                            "RX_ACCEPT_RAWREG line exceeded the frozen 200 ms host receipt gate"
                        )
                    line, first_byte_ns, line_complete_ns = _readline_with_host_timestamps(
                        capture_reader, deadline, retain_until_ack=True
                    )
                    if line:
                        if line.startswith((b"RX_BEGIN ", b"RX_BEGIN_RAWREG ",
                                            b"RX_BEGIN_LOWIF ")):
                            rx_begin_line = line.decode("ascii", errors="replace").strip()
                        if (isinstance(capture_reader, _BufferedSerialReader)
                                and capture_reader.pending_line_bytes()):
                            capture_reader.acknowledge_line_read(len(line))
                    host_capture_timing["rx_begin_first_byte_read_perf_counter_ns"] = first_byte_ns
                    host_capture_timing["rx_begin_line_complete_perf_counter_ns"] = line_complete_ns
                    if line.startswith((b"RX_BEGIN ", b"RX_BEGIN_RAWREG ", b"RX_BEGIN_LOWIF ")):
                        capture_begin_received_monotonic_ns = line_complete_ns
                        rx_begin_received = True
                elif line.startswith(b"RX_BEGIN_RAWREG "):
                    # A completed capture header without the advertised early
                    # acceptance event is a protocol violation, but acquisition
                    # has completed and the radio should already be off.
                    capture_started = True
                    capture_acceptance_state = "accepted"
                    rx_begin_received = True
                    raise RuntimeError("raw-register firmware began capture without RX_ACCEPT_RAWREG")
                elif line.startswith(b"RX_ACCEPT_RAWREG"):
                    raise RuntimeError(f"incomplete RX_ACCEPT_RAWREG response: {line!r}")
            else:
                while time.monotonic() < deadline:
                    line = ser.readline()
                    if (line.startswith(b"RX_BEGIN ") or line.startswith(b"RX_BEGIN_RAWREG ")
                            or line.startswith(b"RX_BEGIN_LOWIF ")
                            or line.startswith(b"ERR ")):
                        if line.startswith((b"RX_BEGIN ", b"RX_BEGIN_RAWREG ", b"RX_BEGIN_LOWIF ")):
                            rx_begin_received = True
                            capture_acceptance_state = "accepted"
                            # Keep this in the same high-resolution host clock domain
                            # as source-association request and return timestamps.
                            capture_begin_received_monotonic_ns = time.perf_counter_ns()
                        break
            if line.startswith(b"ERR "):
                if not rawreg_accept_ack_received:
                    capture_started = False
                    if capture_acceptance_state != "accepted":
                        capture_acceptance_state = "rejected"
                raise RuntimeError(f"RX capture rejected by device: {line!r}")
            if line.startswith((b"RX_BEGIN ", b"RX_BEGIN_RAWREG ")):
                capture_started = True
                stage = "capture-transfer"
            rx_begin_line = line.decode("ascii", errors="replace").strip()
            if early_accept_ack and line.startswith(b"RX_BEGIN_RAWREG "):
                write_start = host_capture_timing.get("capture_request_write_api_start_perf_counter_ns")
                write_return = host_capture_timing.get("capture_request_write_api_return_perf_counter_ns")
                accept_first = host_capture_timing.get("rx_accept_first_byte_read_perf_counter_ns")
                accept_complete = host_capture_timing.get("rx_accept_line_complete_perf_counter_ns")
                begin_first = host_capture_timing.get("rx_begin_first_byte_read_perf_counter_ns")
                begin_complete = host_capture_timing.get("rx_begin_line_complete_perf_counter_ns")
                host_capture_timing.update({
                    "capture_request_write_start_to_accept_first_byte_read_ns": (
                        accept_first - write_start
                        if isinstance(accept_first, int) and isinstance(write_start, int)
                        else None
                    ),
                    "capture_request_write_return_to_accept_first_byte_read_ns": (
                        accept_first - write_return
                        if isinstance(accept_first, int) and isinstance(write_return, int)
                        else None
                    ),
                    "capture_request_write_start_to_accept_line_complete_ns": (
                        accept_complete - write_start
                        if isinstance(accept_complete, int) and isinstance(write_start, int)
                        else None
                    ),
                    "accept_line_complete_to_begin_first_byte_read_ns": (
                        begin_first - accept_complete
                        if isinstance(begin_first, int) and isinstance(accept_complete, int)
                        else None
                    ),
                    "accept_line_complete_to_begin_line_complete_ns": (
                        begin_complete - accept_complete
                        if isinstance(begin_complete, int) and isinstance(accept_complete, int)
                        else None
                    ),
                })
            try:
                begin = parse_rx_lowif_begin(line) if low_if else parse_rx_begin(line)
            except ValueError as exc:
                raise RuntimeError(f"RX capture did not begin: {line!r}") from exc
            if early_accept_ack and begin.get("rawreg_command_accept_ccount") != rx_accept_ccount:
                raise RuntimeError(
                    "RX_BEGIN_RAWREG command-accept CCOUNT does not match RX_ACCEPT_RAWREG"
                )
            expected_frames = begin["frames"]
            announced_samples = begin["sample_count"]
            ch = begin["channel"]
            k = begin["window_k"]
            cpu_mhz = begin["cpu_mhz"]
            e4_metrics = begin["e4_metrics"]
            expected_iq_frames = begin["iq_frames"]
            expected_e4_frames = begin["e4_frames"]
            expected_moment_frames = begin["moment_frames"]
            expected_raw_register_frames = begin.get("raw_register_frames", 0)
            expected_window_k = 5 if low_if else window_k
            expected_decimation = 1 if low_if else decimation
            expected_raw_count = sample_count if low_if else sample_count * decimation
            expected_capture_offset = (
                -((low_if_hz * 1024 + 500000) // 1000000)
                if low_if else pll_offset_units
            )
            if (announced_samples != sample_count or ch != channel or k != expected_window_k
                    or begin["decimation"] != expected_decimation
                    or begin["raw_sample_count"] != expected_raw_count):
                raise RuntimeError("RX_BEGIN settings did not match the request")
            if capture_raw_registers and begin["cpu_mhz"] != expected_cpu_mhz:
                raise RuntimeError("RX_BEGIN clock does not match the pinned 160 MHz candidate")
            if begin["moment_series_available"] != capture_moments:
                raise RuntimeError("RX_BEGIN raw RX_IQ moment series did not match the request")
            if begin.get("raw_register_capture", False) != capture_raw_registers:
                raise RuntimeError("RX_BEGIN raw-register mode did not match the request")
            applied_offset = begin["pll_offset_units"]
            if applied_offset is None:
                applied_offset = 0
            if applied_offset != expected_capture_offset:
                raise RuntimeError(
                    f"RX_BEGIN PLL offset {applied_offset} did not match requested {expected_capture_offset} units"
                )
            if low_if and (begin["low_if_requested_hz"] != low_if_hz
                           or begin["low_if_cic_decimation"] != low_if_decimation):
                raise RuntimeError("RX_BEGIN_LOWIF settings did not match the request")
            expected_iq_bytes = sample_count * RX_RECORD_DTYPE.itemsize
            expected_e4_bytes = begin["e4_series_count"] * E4_RECORD_DTYPE.itemsize
            expected_moment_bytes = (
                begin["moment_series_count"] * IQ_MOMENT_RECORD_DTYPE.itemsize
            )
            expected_raw_register_bytes = (
                begin["raw_register_count"] * RAW_REGISTER_RECORD_DTYPE.itemsize
                if capture_raw_registers else 0
            )
            frame_transfer_start_ns = time.perf_counter_ns()
            host_capture_timing["frame_transfer_start_perf_counter_ns"] = frame_transfer_start_ns
            got_iq_bytes = 0
            got_e4_bytes = 0
            got_moment_bytes = 0
            got_raw_register_bytes = 0
            deadline = time.monotonic() + timeout_s
            while parser.stats.frames_ok < expected_frames and time.monotonic() < deadline:
                chunk = b""
                wire_length_before_read = len(wire)
                try:
                    read_size = max(1, min(4096, capture_reader.in_waiting or 1))
                    chunk = (capture_reader.read_capture(read_size)
                             if isinstance(capture_reader, _BufferedSerialReader)
                             else capture_reader.read(read_size))
                    if chunk:
                        if frame_delivery_start is None:
                            frame_delivery_start = time.perf_counter()
                        wire.extend(chunk)
                        if isinstance(capture_reader, _BufferedSerialReader):
                            capture_reader.acknowledge_capture_read(len(chunk))
                        for frame in parser.feed(chunk):
                            if frame.kind not in {KIND_IQ_CF32, KIND_IQ_E4_U32,
                                                  KIND_IQ_MOMENT_U32X4,
                                                  KIND_IQ_RAW_REGISTER_U32X3}:
                                raise RuntimeError(f"unexpected RX frame type {frame.kind}")
                            if frame.kind == KIND_IQ_MOMENT_U32X4 and not capture_moments:
                                raise RuntimeError("unexpected raw RX_IQ moment frame")
                            if (frame.kind == KIND_IQ_RAW_REGISTER_U32X3
                                    and not capture_raw_registers):
                                raise RuntimeError("unexpected raw IQ_EST register frame")
                            frames.append(frame)
                            if frame.kind == KIND_IQ_CF32:
                                got_iq_bytes += len(frame.payload)
                            elif frame.kind == KIND_IQ_E4_U32:
                                got_e4_bytes += len(frame.payload)
                            else:
                                if frame.kind == KIND_IQ_MOMENT_U32X4:
                                    got_moment_bytes += len(frame.payload)
                                else:
                                    got_raw_register_bytes += len(frame.payload)
                        if parser.stats.frames_ok >= expected_frames:
                            frame_delivery_end = time.perf_counter()
                except KeyboardInterrupt as interrupt:
                    # Preserve the just-returned chunk even if the signal
                    # landed between the serial read and wire append. If the
                    # append completed, length comparison avoids duplication.
                    appended = max(0, len(wire) - wire_length_before_read)
                    if isinstance(capture_reader, _BufferedSerialReader):
                        pending = capture_reader.pending_capture_bytes()
                        if pending and appended < len(pending):
                            wire.extend(pending[appended:])
                        if pending:
                            capture_reader.acknowledge_capture_read(len(pending))
                    elif len(chunk) > appended:
                        wire.extend(chunk[appended:])
                    setattr(interrupt, "receipt_message",
                            "KeyboardInterrupt during raw capture transfer")
                    setattr(interrupt, "interrupted_read_drain",
                            _drain_interrupted_capture_reader(capture_reader, wire))
                    raise
                if not chunk:
                    continue
            frame_transfer_end_ns = time.perf_counter_ns()
            host_capture_timing["frame_transfer_end_perf_counter_ns"] = frame_transfer_end_ns
            frame_transfer_elapsed_s = (
                frame_transfer_end_ns - frame_transfer_start_ns
            ) / 1_000_000_000
            stage = "safe-stop-acknowledgment"
            end_acknowledged, end_line = _read_rx_end(capture_reader, wire)
            capture_host_elapsed_s = time.perf_counter() - capture_host_start
            if wire:
                # Persist the complete receiver wire before the serial handle
                # closes and before any offline decode or sidecar work. A
                # process interruption in finalization can then still replay
                # the received bytes from this clearly partial-named artifact.
                provisional_wire_path = append_suffix(prefix, ".partial.s26wire")
                provisional_wire_path.parent.mkdir(parents=True, exist_ok=True)
                provisional_wire_path.write_bytes(bytes(wire))
    except RxCaptureAttemptError as exc:
        receiver_cleanup = safe_receiver_cleanup()
        if capture_started or receiver_arm_request_attempted:
            _record_attempt_failure(
                output_prefix, wire, parser, exc, info, receiver_preparation,
                rx_begin_line, end_acknowledged, device_alias, channel,
                sample_count, window_k, decimation, firmware_readback_provenance,
                host_capture_timing, rx_accept_line, receiver_cleanup,
                capture_request_write_attempted, capture_acceptance_state,
                rx_begin_received, receiver_arm_request_attempted,
            )
        raise
    except KeyboardInterrupt as exc:
        setattr(exc, "stage", stage)
        setattr(exc, "capture_started", capture_started)
        if not getattr(exc, "receipt_message", None):
            setattr(exc, "receipt_message", "KeyboardInterrupt during RX capture")
        receiver_cleanup = safe_receiver_cleanup()
        if capture_started or receiver_arm_request_attempted:
            _record_attempt_failure(
                output_prefix, wire, parser, exc, info, receiver_preparation,
                rx_begin_line, end_acknowledged, device_alias, channel,
                sample_count, window_k, decimation, firmware_readback_provenance,
                host_capture_timing, rx_accept_line, receiver_cleanup,
                capture_request_write_attempted, capture_acceptance_state,
                rx_begin_received, receiver_arm_request_attempted,
            )
        raise
    except Exception as exc:
        failure = RxCaptureAttemptError(str(exc), stage, capture_started)
        receiver_cleanup = safe_receiver_cleanup()
        if capture_started or receiver_arm_request_attempted:
            _record_attempt_failure(
                output_prefix, wire, parser, failure, info, receiver_preparation,
                rx_begin_line, end_acknowledged, device_alias, channel,
                sample_count, window_k, decimation, firmware_readback_provenance,
                host_capture_timing, rx_accept_line, receiver_cleanup,
                capture_request_write_attempted, capture_acceptance_state,
                rx_begin_received, receiver_arm_request_attempted,
            )
        raise failure from exc
    iq_frames = [frame for frame in frames if frame.kind == KIND_IQ_CF32]
    e4_frames = [frame for frame in frames if frame.kind == KIND_IQ_E4_U32]
    moment_frames = [frame for frame in frames if frame.kind == KIND_IQ_MOMENT_U32X4]
    raw_register_frames = [frame for frame in frames
                           if frame.kind == KIND_IQ_RAW_REGISTER_U32X3]
    if (got_iq_bytes != expected_iq_bytes or got_e4_bytes != expected_e4_bytes
            or got_moment_bytes != expected_moment_bytes
            or got_raw_register_bytes != expected_raw_register_bytes
            or len(iq_frames) != expected_iq_frames
            or len(e4_frames) != expected_e4_frames
            or len(moment_frames) != expected_moment_frames
            or len(raw_register_frames) != expected_raw_register_frames
            or len(frames) != expected_frames):
        failure = RxCaptureAttemptError(
            "RX transfer incomplete: "
            f"IQ {got_iq_bytes}/{expected_iq_bytes} bytes in {len(iq_frames)}/{expected_iq_frames} frames; "
            f"E4 {got_e4_bytes}/{expected_e4_bytes} bytes in {len(e4_frames)}/{expected_e4_frames} frames; "
            f"RX_IQ moments {got_moment_bytes}/{expected_moment_bytes} bytes in "
            f"{len(moment_frames)}/{expected_moment_frames} frames; "
            f"raw registers {got_raw_register_bytes}/{expected_raw_register_bytes} bytes in "
            f"{len(raw_register_frames)}/{expected_raw_register_frames} frames",
            "capture-validation", True)
        setattr(failure, "partial_sample_count", got_iq_bytes // RX_RECORD_DTYPE.itemsize)
        receiver_cleanup = safe_receiver_cleanup()
        _record_attempt_failure(
            output_prefix, wire, parser, failure, info, receiver_preparation,
            rx_begin_line, end_acknowledged, device_alias, channel,
            sample_count, window_k, decimation, firmware_readback_provenance,
            host_capture_timing, rx_accept_line, receiver_cleanup,
            capture_request_write_attempted, capture_acceptance_state,
            rx_begin_received, receiver_arm_request_attempted,
        )
        raise failure
    try:
        iq, cycles, metrics = decode_iq_estimator_frames(frames, cpu_mhz,
                                                         expected_samples=sample_count)
        e4_series = decode_e4_energy_frames(
            frames,
            expected_samples=begin["e4_series_count"] if expected_e4_frames else None,
            sample_stride=begin["e4_series_stride"] or 1,
        )
        if low_if:
            metrics["estimator_code_scale"] = (
                "signed relative i16 CIC output; cf32 = i16/32768; "
                "not calibrated RF amplitude"
            )
        moment_series = decode_rx_iq_moment_frames(
            frames,
            expected_samples=(begin["moment_series_count"]
                              if capture_moments else None),
            sample_stride=begin["moment_series_stride"] or 1,
        )
        raw_register_replay = (
            replay_raw_register_wire(bytes(wire), line, hashlib.sha256(wire).hexdigest())
            if capture_raw_registers else None
        )
        if capture_raw_registers:
            metrics.update(capture_cycle_span_from_wire(
                bytes(wire), line, hashlib.sha256(wire).hexdigest(),
                expected_samples=sample_count,
                expected_cpu_mhz=expected_cpu_mhz or cpu_mhz,
                require_accept_timing=expected_firmware_version in {
                    "0.2.1-rawreg", "0.2.2-rawreg"},
            ))
        metrics["capture_begin_received_monotonic_ns"] = capture_begin_received_monotonic_ns
        metrics["capture_accept_received_monotonic_ns"] = (
            host_capture_timing.get("rx_accept_line_complete_perf_counter_ns")
        )
        metrics["rx_accept_ccount"] = rx_accept_ccount
        metrics["rx_accept_line"] = rx_accept_line
        metrics["capture_acceptance_state"] = capture_acceptance_state
        metrics["rx_begin_received"] = rx_begin_received
        metrics["host_capture_timing"] = dict(host_capture_timing)
        metrics["frame_transfer_elapsed_s"] = frame_transfer_elapsed_s
    except KeyboardInterrupt as exc:
        setattr(exc, "stage", "capture-finalization")
        setattr(exc, "capture_started", True)
        setattr(exc, "receipt_message", "KeyboardInterrupt during offline capture finalization")
        receiver_cleanup = safe_receiver_cleanup()
        _record_attempt_failure(
            output_prefix, wire, parser, exc, info, receiver_preparation,
            rx_begin_line, end_acknowledged, device_alias, channel,
            sample_count, window_k, decimation, firmware_readback_provenance,
            host_capture_timing, rx_accept_line, receiver_cleanup,
            capture_request_write_attempted, capture_acceptance_state,
            rx_begin_received, receiver_arm_request_attempted,
        )
        raise
    except Exception as exc:
        failure = RxCaptureAttemptError(str(exc), "capture-validation", True)
        setattr(failure, "partial_sample_count", got_iq_bytes // RX_RECORD_DTYPE.itemsize)
        receiver_cleanup = safe_receiver_cleanup()
        _record_attempt_failure(
            output_prefix, wire, parser, failure, info, receiver_preparation,
            rx_begin_line, end_acknowledged, device_alias, channel,
            sample_count, window_k, decimation, firmware_readback_provenance,
            host_capture_timing, rx_accept_line, receiver_cleanup,
            capture_request_write_attempted, capture_acceptance_state,
            rx_begin_received, receiver_arm_request_attempted,
        )
        raise failure from exc
    gaps = parser.stats.sequence_gaps
    missing_iq_frames = max(0, expected_iq_frames - len(iq_frames))
    missing_e4_frames = max(0, expected_e4_frames - len(e4_frames))
    dropped_estimate = min(sample_count, missing_iq_frames * begin["records_per_frame"])
    dropped_e4_estimate = min(
        begin["e4_series_count"],
        missing_e4_frames * ((begin["records_per_frame"] +
                              (begin["e4_series_stride"] or 1) - 1) //
                             (begin["e4_series_stride"] or 1)),
    )
    if e4_metrics is not None:
        metrics.update(e4_metrics)
    if e4_series is not None:
        metrics.update({
            "e4_series_sample_count": int(e4_series.size),
            "e4_series_stride": int(begin["e4_series_stride"]),
            "e4_series_min_raw_u32": int(np.min(e4_series)),
            "e4_series_p50_raw_u32": float(np.percentile(e4_series, 50)),
            "e4_series_p95_raw_u32": float(np.percentile(e4_series, 95)),
            "e4_series_max_raw_u32": int(np.max(e4_series)),
            "e4_series_scale": "raw sampled register values; not calibrated RF power",
        })
    if moment_series is not None:
        metrics.update({
            "rx_iq_moment_series_sample_count": int(moment_series.size),
            "rx_iq_moment_series_stride": int(begin["moment_series_stride"]),
            "rx_iq_moment_register_addresses": [
                "0x60000580", "0x60000584", "0x60000588", "0x6000058C",
            ],
            "rx_iq_moment_field_semantics_verified": False,
        })
    expected_bytes = (expected_iq_bytes + expected_e4_bytes + expected_moment_bytes
                      + expected_raw_register_bytes)
    frame_bytes_expected = expected_bytes + expected_frames * 20
    frame_delivery_elapsed_s = (
        frame_delivery_end - frame_delivery_start
        if frame_delivery_start is not None and frame_delivery_end is not None
        else None
    )
    wire_sha = hashlib.sha256(wire).hexdigest()
    wire_path = append_suffix(prefix, ".s26wire")
    wire_path.parent.mkdir(parents=True, exist_ok=True)
    provisional_wire_path = append_suffix(prefix, ".partial.s26wire")
    if provisional_wire_path.is_file():
        provisional_wire_path.replace(wire_path)
    else:
        wire_path.write_bytes(bytes(wire))
    e4_file_metadata = None
    if e4_series is not None:
        try:
            e4_file_metadata = _write_e4_series(
                prefix, e4_series, metrics["sample_rate_hz_observed_median"],
                begin["e4_series_stride"], device_alias, channel, begin["window_k"],
                sample_count, begin["decimation"],
                begin["pll_offset_units"] if begin["pll_offset_units"] is not None else 0,
            )
        except Exception as exc:
            raise RxCaptureAttemptError(str(exc), "artifact-write", True) from exc
    moment_file_metadata = None
    if moment_series is not None:
        try:
            moment_file_metadata = _write_rx_iq_moment_series(
                prefix, moment_series, metrics["sample_rate_hz_observed_median"],
                begin["moment_series_stride"], device_alias, channel, begin["window_k"],
                sample_count, begin["decimation"],
                begin["pll_offset_units"] if begin["pll_offset_units"] is not None else 0,
            )
        except Exception as exc:
            raise RxCaptureAttemptError(str(exc), "artifact-write", True) from exc
    low_if_metadata = ({
        "requested_if_hz": begin["low_if_requested_hz"],
        "realized_if_hz_from_pll_step": begin["low_if_realized_hz"],
        "pll_offset_units": begin["pll_offset_units"],
        "cic_decimation": begin["low_if_cic_decimation"],
        "raw_estimator_calls": begin["low_if_raw_estimator_calls"],
        "estimator_window_samples": 32,
        "estimator_hardware_mode": 0,
        "digital_mixer_phase_source": "ESP8266 cycle counter",
        "dc_correction": "first-order IIR, Q8 state, shift 11",
        "decimator": "two-stage CIC, differential delay 1",
    } if low_if else None)
    metadata: dict[str, Any] = {
        "capture_mode": ("physical-rx-finite-lowif-iq-est" if low_if else
                         "physical-rx-finite-iq-est-raw-register-replay"
                         if capture_raw_registers else
                         "physical-rx-finite-iq-estimator"),
        "claim_class": "PHYSICAL",
        "device_alias": device_alias,
        "port": port.upper(),
        "firmware": {key: value for key, value in info.items()
                     if key not in {"chip_id", "flash_chip_id"}},
        "firmware_identity_expected": ({
            "version": expected_firmware_version,
            "cpu_mhz": expected_cpu_mhz,
            "flash_bytes": expected_flash_bytes,
            "chip": "ESP8266EX",
            "image_sha256": expected_firmware_sha256.upper()
            if expected_firmware_sha256 else None,
        } if capture_raw_registers else None),
        "firmware_readback_provenance": (dict(firmware_readback_provenance)
                                         if firmware_readback_provenance is not None else None),
        "iq_estimator_mode": 0 if low_if else info.get("iq_estimator_mode"),
        "receiver_method": (
            "ESP8266 direct 32-conversion IQ_EST; cycle-counter NCO; DC IIR; two-stage CIC; "
            "not a raw ADC FIFO"
            if low_if else "ESP8266 IQ_EST windowed complex mean; not a raw ADC FIFO"
        ),
        "estimator_channel": channel,
        "estimator_window_k": begin["window_k"],
        "estimator_window_samples": 1 << begin["window_k"],
        "requested_pll_offset_units": expected_capture_offset,
        "reported_pll_offset_units": begin["pll_offset_units"],
        "pll_offset_unit_hz": RX_PLL_OFFSET_UNIT_HZ,
        "requested_pll_offset_hz": expected_capture_offset * RX_PLL_OFFSET_UNIT_HZ,
        "receiver_prepare_pll_offset_units": pll_offset_units,
        "sample_decimation": begin["decimation"],
        "raw_acquisition_sample_count": (
            begin["low_if_raw_estimator_calls"] if low_if
            else sample_count * decimation
        ),
        "estimator_code_scale": (
            "signed relative i16 CIC output; cf32 = i16/32768; not calibrated RF amplitude"
            if low_if else
            "signed estimator i16 = window mean ×64; cf32 = i16/32768; not calibrated RF amplitude"
        ),
        "low_if": low_if_metadata,
        "estimator_energy_metric": e4_metrics,
        "estimator_energy_series": e4_file_metadata,
        "rx_iq_moment_register_series": moment_file_metadata,
        "raw_register_capture": raw_register_replay,
        "owned_source_label": label,
        "receiver_prepared_before_capture": receiver_prepared,
        "receiver_gain_profile_requested": gain_profile,
        "receiver_preparation": receiver_preparation,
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
        "frame_transfer_elapsed_s": frame_transfer_elapsed_s,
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
    generic_integrity_pass = (
            parser.stats.crc_errors == 0 and gaps == 0 and end_acknowledged
            and len(iq_frames) == expected_iq_frames
            and len(e4_frames) == expected_e4_frames
            and len(moment_frames) == expected_moment_frames
            and len(raw_register_frames) == expected_raw_register_frames
            and got_raw_register_bytes == expected_raw_register_bytes
    )
    acquisition_integrity = (
        "PASS" if generic_integrity_pass and
        (not capture_raw_registers or raw_register_replay is not None) else "INCONCLUSIVE"
    )
    capture_result = (
        raw_register_replay["result"]
        if capture_raw_registers and acquisition_integrity == "PASS"
        else "PASS" if generic_integrity_pass else "INCONCLUSIVE"
    )
    receipt = {
        "result": capture_result,
        "acquisition_integrity": acquisition_integrity,
        "claim_class": "PHYSICAL",
        "device_alias": device_alias,
        "port": port.upper(),
        "firmware": {
            key: value for key, value in info.items()
            if key not in {"chip_id", "flash_chip_id"}
        },
        "firmware_identity_expected": ({
            "version": expected_firmware_version,
            "cpu_mhz": expected_cpu_mhz,
            "flash_bytes": expected_flash_bytes,
            "chip": "ESP8266EX",
            "image_sha256": expected_firmware_sha256.upper()
            if expected_firmware_sha256 else None,
        } if capture_raw_registers else None),
        "firmware_readback_provenance": (dict(firmware_readback_provenance)
                                         if firmware_readback_provenance is not None else None),
        "iq_estimator_mode": 0 if low_if else info.get("iq_estimator_mode"),
        "channel": channel,
        "window_k": begin["window_k"],
        "requested_pll_offset_units": expected_capture_offset,
        "reported_pll_offset_units": begin["pll_offset_units"],
        "receiver_prepare_pll_offset_units": pll_offset_units,
        "pll_offset_unit_hz": RX_PLL_OFFSET_UNIT_HZ,
        "requested_samples": sample_count,
        "sample_decimation": begin["decimation"],
        "raw_acquisition_sample_count": (
            begin["low_if_raw_estimator_calls"] if low_if
            else sample_count * decimation
        ),
        "low_if": low_if_metadata,
        "received_samples": int(iq.size),
        "raw_wire_file": wire_path.name,
        "raw_wire_sha256": wire_sha,
        "complex_file": iq_path.name,
        "complex_sha256": hashlib.sha256(iq_path.read_bytes()).hexdigest(),
        "metadata_file": metadata_path.name,
        "metadata_sha256": hashlib.sha256(metadata_path.read_bytes()).hexdigest(),
        "frame_stats": {"expected": expected_frames, "valid": parser.stats.frames_ok,
                         "iq_expected": expected_iq_frames, "iq_valid": len(iq_frames),
                         "e4_expected": expected_e4_frames, "e4_valid": len(e4_frames),
                         "rx_iq_moment_expected": expected_moment_frames,
                         "rx_iq_moment_valid": len(moment_frames),
                         "raw_register_expected": expected_raw_register_frames,
                         "raw_register_valid": len(raw_register_frames),
                         "raw_register_bytes_expected": expected_raw_register_bytes,
                         "raw_register_bytes_received": got_raw_register_bytes,
                         "crc_errors": parser.stats.crc_errors,
                         "sequence_gaps": gaps,
                         "dropped_samples_estimate": dropped_estimate,
                         "dropped_e4_samples_estimate": dropped_e4_estimate},
        "measurements": metrics,
        "e4_series": e4_file_metadata,
        "rx_iq_moment_register_series": moment_file_metadata,
        "owned_source_label": label,
        "rx_begin_line": line.decode("ascii", errors="strict").strip(),
        "raw_register_replay": raw_register_replay,
        "terminal_acknowledgment_received": end_acknowledged,
        "radio_off_before_serial_transfer": True,
        "receiver_prepared_before_capture": receiver_prepared,
        "receiver_gain_profile_requested": gain_profile,
        "receiver_preparation": receiver_preparation,
        "scope": "Finite physical receive capture only; estimator values are not calibrated RF amplitude.",
    }
    if not end_acknowledged:
        receipt["scope"] += " All sample frames were received, but the RX_END protocol line was not verified."
    try:
        append_suffix(prefix, ".capture.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    except Exception as exc:
        raise RxCaptureAttemptError(str(exc), "receipt-write", True) from exc
    return receipt
