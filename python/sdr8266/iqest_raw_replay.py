"""Independent replay gate for bounded ESP8266 IQ_EST raw-register captures."""

from __future__ import annotations

import hashlib
import math
import struct
from typing import Any, Mapping, Sequence

from .iqest_register_model import model_register_words
from .protocol import (Frame, FrameParser, KIND_IQ_CF32, KIND_IQ_E4_U32,
                       KIND_IQ_RAW_REGISTER_U32X3)

_IQ_RECORD = struct.Struct("<Ihh")
_E4_WORD = struct.Struct("<I")
_RAW_REGISTER_RECORD = struct.Struct("<III")
_RAW_REGISTERS_PER_FRAME = 42


def replay_raw_register_frames(begin: Mapping[str, Any],
                               frames: Sequence[Frame]) -> dict[str, Any]:
    """Recompute all application outputs from raw register frame payloads."""
    if begin.get("raw_register_capture") is not True:
        raise ValueError("capture header does not declare raw-register mode")
    expected_frames = int(begin["frames"])
    if len(frames) != expected_frames:
        raise ValueError("received frame count differs from RX_BEGIN_RAWREG")
    if [frame.sequence for frame in frames] != list(range(expected_frames)):
        raise ValueError("frame sequence is missing, duplicated, reordered, or nonzero-based")

    iq_frames = [frame for frame in frames if frame.kind == KIND_IQ_CF32]
    e4_frames = [frame for frame in frames if frame.kind == KIND_IQ_E4_U32]
    raw_frames = [frame for frame in frames if frame.kind == KIND_IQ_RAW_REGISTER_U32X3]
    if any(frame.kind not in {KIND_IQ_CF32, KIND_IQ_E4_U32,
                              KIND_IQ_RAW_REGISTER_U32X3} for frame in frames):
        raise ValueError("raw-register capture contains an unexpected frame kind")
    if (len(iq_frames) != int(begin["iq_frames"])
            or len(e4_frames) != int(begin["e4_frames"])
            or len(raw_frames) != int(begin["raw_register_frames"])):
        raise ValueError("per-kind frame counts differ from RX_BEGIN_RAWREG")
    if len(iq_frames) != 1 or len(e4_frames) != 1:
        raise ValueError("bounded raw-register replay expects one IQ and one E4 frame")
    if (iq_frames[0].sequence != 0 or e4_frames[0].sequence != 1
            or iq_frames[0].device_us != e4_frames[0].device_us):
        raise ValueError("IQ/E4 frame order or timestamp pairing is invalid")

    sample_count = int(begin["sample_count"])
    decimation = int(begin["decimation"])
    raw_count = int(begin["raw_register_count"])
    if raw_count != sample_count * decimation:
        raise ValueError("raw-register count does not match output count and decimation")
    if len(iq_frames[0].payload) != sample_count * _IQ_RECORD.size:
        raise ValueError("IQ frame byte count is inconsistent")
    e4_count = int(begin["e4_series_count"])
    if len(e4_frames[0].payload) != e4_count * _E4_WORD.size:
        raise ValueError("E4 frame byte count is inconsistent")

    expected_raw_frame_count = (raw_count + _RAW_REGISTERS_PER_FRAME - 1) // _RAW_REGISTERS_PER_FRAME
    if len(raw_frames) != expected_raw_frame_count:
        raise ValueError("raw-register frame count is inconsistent")
    raw_payload_parts: list[bytes] = []
    for index, frame in enumerate(raw_frames):
        expected_sequence = 2 + index
        if frame.sequence != expected_sequence:
            raise ValueError("raw-register frame sequence is not contiguous after IQ/E4")
        if (not frame.payload or len(frame.payload) % _RAW_REGISTER_RECORD.size
                or len(frame.payload) > _RAW_REGISTERS_PER_FRAME * _RAW_REGISTER_RECORD.size):
            raise ValueError("raw-register payload size is invalid")
        if index + 1 < len(raw_frames) and len(frame.payload) != (
                _RAW_REGISTERS_PER_FRAME * _RAW_REGISTER_RECORD.size):
            raise ValueError("nonfinal raw-register frame is not full-sized")
        raw_payload_parts.append(frame.payload)
    raw_payload = b"".join(raw_payload_parts)
    if len(raw_payload) != raw_count * _RAW_REGISTER_RECORD.size:
        raise ValueError("raw-register byte count differs from RX_BEGIN_RAWREG")

    raw_i: list[int] = []
    raw_q: list[int] = []
    raw_e4: list[int] = []
    for i_word, q_word, e4_word in _RAW_REGISTER_RECORD.iter_unpack(raw_payload):
        raw_i.append(i_word)
        raw_q.append(q_word)
        raw_e4.append(e4_word)
    modeled = model_register_words(
        raw_i, raw_q, raw_e4, int(begin["window_k"]), decimation
    )

    observed_iq = tuple((i_code, q_code)
                        for _cycles, i_code, q_code in _IQ_RECORD.iter_unpack(iq_frames[0].payload))
    mismatches: list[dict[str, Any]] = []
    iq_mismatch_indices = [index for index, (actual, expected) in
                           enumerate(zip(observed_iq, modeled.iq_i16))
                           if actual != expected]
    if iq_mismatch_indices:
        first = iq_mismatch_indices[0]
        mismatches.append({
            "gate": "iq_application_transform",
            "count": len(iq_mismatch_indices),
            "first_index": first,
            "observed_iq_i16": list(observed_iq[first]),
            "modeled_iq_i16": list(modeled.iq_i16[first]),
        })
    observed_e4 = tuple(value[0] for value in _E4_WORD.iter_unpack(e4_frames[0].payload))
    e4_mismatch_indices = [index for index, (actual, expected) in
                           enumerate(zip(observed_e4, modeled.e4_series_u32))
                           if actual != expected]
    if e4_mismatch_indices:
        first = e4_mismatch_indices[0]
        mismatches.append({
            "gate": "e4_stride_four_application_transform",
            "count": len(e4_mismatch_indices),
            "first_index": first,
            "observed_u32": observed_e4[first],
            "modeled_u32": modeled.e4_series_u32[first],
        })

    summary = begin.get("e4_metrics")
    if not isinstance(summary, Mapping):
        raise ValueError("RX_BEGIN_RAWREG is missing E4 summary fields")
    summary_checks = {
        "e4_count": modeled.e4_raw_count,
        "e4_mean_raw_u32": modeled.e4_raw_mean_u32,
        "e4_min_raw_u32": modeled.e4_raw_min_u32,
        "e4_max_raw_u32": modeled.e4_raw_max_u32,
    }
    summary_mismatches = {
        key: {"observed": int(summary.get(key, -1)), "modeled": value}
        for key, value in summary_checks.items()
        if int(summary.get(key, -1)) != value
    }
    if summary_mismatches:
        mismatches.append({
            "gate": "e4_summary_application_transform",
            "fields": summary_mismatches,
        })

    return {
        "result": "FAIL" if mismatches else "PASS",
        "claim_class": "APPLICATION-TRANSFORM-REPLAY",
        "output_count": sample_count,
        "raw_register_count": raw_count,
        "raw_register_bytes": len(raw_payload),
        "iq_outputs_exact": len(observed_iq),
        "e4_stride_outputs_exact": len(observed_e4),
        "e4_summary_exact": not summary_mismatches,
        "iq_transform_exact": not iq_mismatch_indices,
        "e4_stride_transform_exact": not e4_mismatch_indices,
        "mismatches": mismatches,
        "raw_register_payload_sha256": hashlib.sha256(raw_payload).hexdigest(),
        "scope": (
            "Exact replay of application arithmetic from recorded register words. "
            "Does not establish ROM producer semantics, ADC sample interpretation, "
            "RF calibration, or absolute sample timing."
        ),
    }


def replay_raw_register_wire(wire: bytes, rx_begin_line: bytes,
                             expected_wire_sha256: str | None = None) -> dict[str, Any]:
    """Verify a persisted S26B wire stream before applying the replay gate."""
    if expected_wire_sha256 is not None:
        actual_sha256 = hashlib.sha256(wire).hexdigest()
        if actual_sha256 != expected_wire_sha256.lower():
            raise ValueError("wire SHA-256 differs from capture receipt")
    from .rxwire import parse_rx_begin

    begin = parse_rx_begin(rx_begin_line if rx_begin_line.endswith(b"\n")
                           else rx_begin_line + b"\n")
    terminal_markers = (b"RX_END radio=off\r\n", b"RX_END radio=off\n")
    terminal = next((marker for marker in terminal_markers if wire.endswith(marker)), None)
    if terminal is None:
        raise ValueError("persisted wire does not end with the verified radio-off acknowledgment")
    frame_wire = wire[:-len(terminal)]
    parser = FrameParser(max_buffer=max(1 << 20, len(frame_wire) + 1))
    frames = parser.feed(frame_wire)
    if (parser.buffer or parser.stats.frames_ok != begin["frames"]
            or parser.stats.crc_errors or parser.stats.malformed
            or parser.stats.resync_bytes or parser.stats.sequence_gaps
            or parser.stats.duplicate_or_reordered):
        raise ValueError("persisted wire integrity or frame-count gate failed")
    result = replay_raw_register_frames(begin, frames)
    result["wire_sha256"] = hashlib.sha256(wire).hexdigest()
    result["frames_valid"] = parser.stats.frames_ok
    result["crc_errors"] = parser.stats.crc_errors
    result["sequence_gaps"] = parser.stats.sequence_gaps
    return result


def capture_cycle_span_from_wire(
    wire: bytes,
    rx_begin_line: bytes,
    expected_wire_sha256: str,
    *,
    expected_samples: int = 64,
    expected_cpu_mhz: int = 160,
    require_accept_timing: bool = False,
) -> dict[str, Any]:
    """Independently derive the IQ_EST CCOUNT span from a retained raw wire.

    This intentionally rejects every invalid interval instead of summing only
    the intervals that happen to look plausible.  The result is CPU-local
    application timing, not RF sample-clock calibration.
    """
    if (not isinstance(expected_wire_sha256, str)
            or len(expected_wire_sha256) != 64
            or any(ch not in "0123456789abcdefABCDEF" for ch in expected_wire_sha256)):
        raise ValueError("expected wire SHA-256 must contain 64 hexadecimal characters")
    actual_sha256 = hashlib.sha256(wire).hexdigest()
    if actual_sha256.casefold() != expected_wire_sha256.casefold():
        raise ValueError("wire SHA-256 differs from capture receipt")
    from .rxwire import parse_rx_begin

    begin = parse_rx_begin(
        rx_begin_line if rx_begin_line.endswith(b"\n") else rx_begin_line + b"\n"
    )
    if begin.get("raw_register_capture") is not True:
        raise ValueError("capture header does not declare raw-register mode")
    if begin.get("sample_count") != expected_samples:
        raise ValueError("capture header output count differs from the fixed timing gate")
    cpu_mhz = begin.get("cpu_mhz")
    if cpu_mhz != expected_cpu_mhz:
        raise ValueError("capture header CPU setting differs from the fixed timing gate")

    terminal_markers = (b"RX_END radio=off\r\n", b"RX_END radio=off\n")
    terminal = next((marker for marker in terminal_markers if wire.endswith(marker)), None)
    if terminal is None:
        raise ValueError("persisted wire does not end with the verified radio-off acknowledgment")
    frame_wire = wire[:-len(terminal)]
    parser = FrameParser(max_buffer=max(1 << 20, len(frame_wire) + 1))
    frames = parser.feed(frame_wire)
    if (parser.buffer or parser.stats.frames_ok != begin["frames"]
            or parser.stats.crc_errors or parser.stats.malformed
            or parser.stats.resync_bytes or parser.stats.sequence_gaps
            or parser.stats.duplicate_or_reordered):
        raise ValueError("persisted wire integrity or frame-count gate failed")

    iq_frames = [frame for frame in frames if frame.kind == KIND_IQ_CF32]
    if len(iq_frames) != 1 or iq_frames[0].sequence != 0:
        raise ValueError("persisted wire must contain one sequence-zero IQ_EST frame")
    payload = iq_frames[0].payload
    if len(payload) != expected_samples * _IQ_RECORD.size:
        raise ValueError("persisted IQ_EST frame does not contain exactly the fixed output count")
    cycles = [record[0] for record in _IQ_RECORD.iter_unpack(payload)]
    deltas = [((right - left) & 0xFFFFFFFF)
              for left, right in zip(cycles[:-1], cycles[1:], strict=True)]
    invalid = [delta for delta in deltas if delta == 0 or delta >= (1 << 31)]
    if invalid:
        raise ValueError("persisted IQ_EST wire contains zero or ambiguous/backward CCOUNT intervals")
    if len(deltas) != expected_samples - 1:
        raise ValueError("persisted IQ_EST CCOUNT interval count differs from the fixed output count")
    span_s = sum(deltas) / (cpu_mhz * 1_000_000)
    if not math.isfinite(span_s) or span_s <= 0:
        raise ValueError("persisted IQ_EST CCOUNT span is not positive and finite")
    accept_ccount = begin.get("rawreg_command_accept_ccount")
    first_iq_ccount = begin.get("rawreg_first_iq_ccount")
    reported_accept_delta = begin.get("rawreg_accept_to_first_iq_cycles")
    accept_delta: int | None = None
    accept_elapsed_s: float | None = None
    if accept_ccount is not None or first_iq_ccount is not None or reported_accept_delta is not None:
        if any(isinstance(value, bool) or not isinstance(value, int)
               or not 0 <= value <= 0xFFFFFFFF
               for value in (accept_ccount, first_iq_ccount, reported_accept_delta)):
            raise ValueError("raw-register command-accept CCOUNT fields are incomplete or invalid")
        accept_delta = (cycles[0] - accept_ccount) & 0xFFFFFFFF
        if (first_iq_ccount != cycles[0] or reported_accept_delta != accept_delta
                or accept_delta == 0 or accept_delta >= (1 << 31)):
            raise ValueError("raw-register command-accept CCOUNT fields do not match the saved IQ wire")
        accept_elapsed_s = accept_delta / (cpu_mhz * 1_000_000)
        if not math.isfinite(accept_elapsed_s) or accept_elapsed_s <= 0:
            raise ValueError("raw-register command-accept-to-first-IQ timing is not finite and positive")
    elif require_accept_timing:
        raise ValueError("persisted raw-register header lacks command-accept CCOUNT timing")
    return {
        "cycle_counter_cpu_mhz": cpu_mhz,
        "cycle_counter_u32": [cycles[0], cycles[-1]],
        "cycle_interval_count": len(deltas),
        "cycle_intervals_invalid": 0,
        "capture_duration_s_from_cycles": span_s,
        "command_accept_cycle_counter_u32": accept_ccount,
        "first_iq_cycle_counter_u32": first_iq_ccount,
        "command_accept_to_first_iq_cycles": accept_delta,
        "command_accept_to_first_iq_s_from_cycles": accept_elapsed_s,
        "wire_sha256": actual_sha256,
    }
