#!/usr/bin/env python3
"""Validate and analyze finite S3 IQS1 captures offline.

The paired spool report validates source-off receipts and analyzes its fixed
signed 8-bit profile. The raw IQS1 path checks framing/CRC and decodes signed
4/8/16-bit complex pairs. Losses fail by default; diagnostic loss mode retains
CRC-valid samples and counters while suppressing PSD for discontinuous data.
Neither path connects to a board or makes calibrated RF claims.
"""
from __future__ import annotations

import argparse
import cmath
import csv
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
from typing import Any, Sequence
import zlib

ROOT = Path(__file__).resolve().parents[2]
SPOOL_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(SPOOL_ROOT / "host"))
import envelope as ENV  # noqa: E402

DEFAULT_CAMPAIGN = Path(
    "evidence/physical/auxiliary/s3-spool-paired-replication-20261205/physical-attempt01"
)
IQS_HEADER = struct.Struct("<4sIQHBBHBB")
ANALYSIS_SCHEMA = "s3-spool-iqs-sample-analysis/1"
FS_COMPONENT = 127


class AnalysisError(RuntimeError):
    """An input artifact or its provenance does not satisfy the analysis gate."""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def load_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise AnalysisError(f"cannot read JSON receipt {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise AnalysisError(f"JSON receipt is not an object: {path}")
    return value


def verified_artifact(directory: Path, name: str, expected_hash: str,
                      expected_bytes: int | None = None) -> bytes:
    if not name or Path(name).name != name:
        raise AnalysisError(f"artifact name must be a plain filename: {name!r}")
    path = directory / name
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise AnalysisError(f"cannot read capture artifact {path}: {exc}") from exc
    if expected_bytes is not None and len(data) != expected_bytes:
        raise AnalysisError(f"artifact byte count mismatch: {path}")
    if sha256(data) != expected_hash.upper():
        raise AnalysisError(f"artifact SHA-256 mismatch: {path}")
    return data


def signed_i8(value: int) -> int:
    return value if value < 0x80 else value - 0x100


def signed_nibble(value: int) -> int:
    value &= 0x0F
    return value if value < 0x08 else value - 0x10


def _iqs_payload_bytes(samples: int, bits: int) -> int:
    if samples <= 0 or bits not in (4, 8, 16):
        raise AnalysisError("IQS1 sample count or component width is invalid")
    return samples * (bits // 4)


def parse_iqs_stream(
    stream: bytes,
    *,
    expected_bits: int | None = None,
    expected_decimation: int | None = None,
    expected_shift: int | None = None,
    allow_loss: bool = False,
) -> tuple[ENV.IQSFrame, ...]:
    """Validate raw IQS1 framing, optionally retaining monotonic streams with gaps."""
    frames: list[ENV.IQSFrame] = []
    offset = 0
    expected_index: int | None = None
    expected_sequence = 0
    profile: tuple[int, int, int] | None = None
    while offset < len(stream):
        if len(stream) - offset < IQS_HEADER.size:
            raise AnalysisError("truncated IQS1 header")
        raw_header = stream[offset:offset + IQS_HEADER.size]
        magic, sequence, sample_index, count, bits, flags, decimation, gain, shift = IQS_HEADER.unpack(raw_header)
        if magic != b"IQS1" or not count or bits not in (4, 8, 16):
            raise AnalysisError("invalid IQS1 frame header")
        payload_bytes = _iqs_payload_bytes(count, bits)
        if payload_bytes > 1024:
            raise AnalysisError("IQS1 payload exceeds the 1,024-byte frame bound")
        frame_bytes = IQS_HEADER.size + payload_bytes + 4
        end = offset + frame_bytes
        if end > len(stream):
            raise AnalysisError("truncated IQS1 payload or CRC")
        if sequence != expected_sequence:
            if not allow_loss or sequence < expected_sequence:
                raise AnalysisError("IQS1 frame sequence is not contiguous from zero")
        if expected_index is None:
            if sample_index and not allow_loss:
                raise AnalysisError("IQS1 first sample index is not zero")
        elif sample_index != expected_index:
            if not allow_loss or sample_index < expected_index:
                raise AnalysisError("IQS1 sample-index discontinuity or overlap")
        if flags & ~0x03:
            raise AnalysisError("IQS1 frame contains reserved flag bits")
        if flags and not allow_loss:
            raise AnalysisError("IQS1 stream declares a gap or dropped frame")
        this_profile = (bits, decimation, shift)
        if profile is not None and this_profile != profile:
            raise AnalysisError("IQS1 profile changes within the stream")
        if expected_bits is not None and bits != expected_bits:
            raise AnalysisError("IQS1 component width does not match the expected profile")
        if expected_decimation is not None and decimation != expected_decimation:
            raise AnalysisError("IQS1 decimation does not match the expected profile")
        if expected_shift is not None and shift != expected_shift:
            raise AnalysisError("IQS1 shift does not match the expected profile")
        expected_crc = struct.unpack_from("<I", stream, end - 4)[0]
        actual_crc = zlib.crc32(stream[offset:end - 4]) & 0xFFFFFFFF
        if actual_crc != expected_crc:
            raise AnalysisError("IQS1 frame CRC mismatch")
        frames.append(ENV.IQSFrame(
            sequence, sample_index, count, bits, flags, decimation, gain, shift,
            stream[offset:end],
        ))
        profile = this_profile
        expected_sequence = sequence + 1
        expected_index = sample_index + count
        offset = end
    if not frames:
        raise AnalysisError("empty IQS1 stream")
    return tuple(frames)


def decode_iqs_samples(
    frames: Sequence[ENV.IQSFrame],
    *,
    expected_bits: int = 8,
    expected_decimation: int = 128,
    expected_shift: int = 7,
    allow_loss: bool = False,
) -> list[complex]:
    """Decode signed interleaved I/Q codes after validating frame order/settings."""
    samples: list[complex] = []
    expected_index: int | None = None
    expected_sequence = 0
    for frame in frames:
        if frame.sequence != expected_sequence:
            if not allow_loss or frame.sequence < expected_sequence:
                raise AnalysisError("IQS1 sequence is out of order or contains a gap")
        if expected_index is None:
            if frame.sample_index and not allow_loss:
                raise AnalysisError("IQS1 first sample index is not zero")
        elif frame.sample_index != expected_index:
            if not allow_loss or frame.sample_index < expected_index:
                raise AnalysisError("IQS1 sample-index discontinuity or overlap")
        if frame.flags & ~0x03 or (frame.flags and not allow_loss):
            raise AnalysisError("IQS1 flags indicate loss or use reserved bits")
        if (frame.bits != expected_bits
                or frame.decimation != expected_decimation or frame.shift != expected_shift):
            raise AnalysisError("IQS1 settings do not match the requested sample profile")
        raw = frame.raw
        if len(raw) < IQS_HEADER.size + 4:
            raise AnalysisError("truncated IQS1 frame bytes")
        magic, sequence, sample_index, count, bits, flags, decimation, _gain, shift = IQS_HEADER.unpack_from(raw)
        if (magic != b"IQS1" or sequence != frame.sequence or sample_index != frame.sample_index
                or count != frame.samples or bits != expected_bits or flags != frame.flags
                or flags & ~0x03 or (flags and not allow_loss)
                or decimation != expected_decimation or shift != expected_shift):
            raise AnalysisError("IQS1 frame bytes disagree with validated frame metadata")
        payload_start = IQS_HEADER.size
        payload_end = payload_start + _iqs_payload_bytes(count, bits)
        if len(raw) != payload_end + 4:
            raise AnalysisError("IQS1 frame byte length does not match its sample count")
        expected_crc = struct.unpack_from("<I", raw, payload_end)[0]
        if zlib.crc32(raw[:payload_end]) & 0xFFFFFFFF != expected_crc:
            raise AnalysisError("IQS1 frame CRC mismatch")
        payload = raw[payload_start:payload_end]
        if bits == 4:
            samples.extend(complex(signed_nibble(byte), signed_nibble(byte >> 4)) for byte in payload)
        elif bits == 8:
            samples.extend(complex(signed_i8(payload[i]), signed_i8(payload[i + 1]))
                           for i in range(0, len(payload), 2))
        else:
            samples.extend(complex(*struct.unpack_from("<hh", payload, i))
                           for i in range(0, len(payload), 4))
        expected_sequence = frame.sequence + 1
        expected_index = sample_index + count
    if not samples:
        raise AnalysisError("capture contains no I/Q pairs")
    return samples


def _radix2_fft(values: list[complex], stages: Sequence[tuple[int, Sequence[complex]]]) -> None:
    """In-place forward radix-2 FFT; negative exponent, no normalization."""
    n = len(values)
    if n < 2 or n & (n - 1):
        raise ValueError("FFT length must be a power of two greater than one")
    j = 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j ^= bit
        if i < j:
            values[i], values[j] = values[j], values[i]
    for length, roots in stages:
        half = length >> 1
        for base in range(0, n, length):
            for offset in range(half):
                even = values[base + offset]
                odd = values[base + offset + half] * roots[offset]
                values[base + offset] = even + odd
                values[base + offset + half] = even - odd


def complex_welch(samples: Sequence[complex], sample_rate_hz: float,
                  fft_size: int = 2048,
                  full_scale_component: int = FS_COMPONENT) -> dict[str, Any]:
    """Return 50%-overlapped Hann Welch power, normalized per FFT bin.

    The mean complex sample is removed independently from each window to keep
    receiver DC offset from dominating nearby bins. Mean I/Q is reported by
    the time-domain statistics separately. Power is in LSB^2 per bin and
    dBFS/bin uses ``full_scale_component`` squared as the digital reference.
    """
    if (sample_rate_hz <= 0 or fft_size < 64 or fft_size & (fft_size - 1)
            or full_scale_component <= 0):
        raise ValueError("sample rate must be positive and FFT size a power of two >= 64")
    hop = fft_size // 2
    windows_count = 1 + (len(samples) - fft_size) // hop
    if windows_count < 1:
        raise ValueError("capture is shorter than one FFT window")
    window = [0.5 - 0.5 * math.cos(2.0 * math.pi * i / (fft_size - 1))
              for i in range(fft_size)]
    window_sum = sum(window)
    normalizer = window_sum * window_sum * windows_count
    stages: list[tuple[int, Sequence[complex]]] = []
    length = 2
    while length <= fft_size:
        half = length // 2
        roots = tuple(cmath.exp(-2j * math.pi * k / length) for k in range(half))
        stages.append((length, roots))
        length <<= 1

    powers = [0.0] * fft_size
    for start in range(0, len(samples) - fft_size + 1, hop):
        block = samples[start:start + fft_size]
        mean_i = sum(value.real for value in block) / fft_size
        mean_q = sum(value.imag for value in block) / fft_size
        transformed = [complex((value.real - mean_i) * weight,
                               (value.imag - mean_q) * weight)
                      for value, weight in zip(block, window)]
        _radix2_fft(transformed, stages)
        for index, value in enumerate(transformed):
            powers[index] += (value.real * value.real + value.imag * value.imag) / normalizer

    dbfs = [10.0 * math.log10(max(power, 1e-300) / (full_scale_component * full_scale_component))
            for power in powers]
    peaks: list[dict[str, float]] = []
    candidates = [i for i in range(1, fft_size)
                  if powers[i] >= powers[(i - 1) % fft_size]
                  and powers[i] >= powers[(i + 1) % fft_size]]
    candidates.sort(key=lambda i: powers[i], reverse=True)
    selected: list[int] = []
    for index in candidates:
        if any(min((index - prior) % fft_size, (prior - index) % fft_size) < 3
               for prior in selected):
            continue
        selected.append(index)
        signed_bin = index if index < fft_size // 2 else index - fft_size
        peaks.append({
            "frequency_hz": signed_bin * sample_rate_hz / fft_size,
            "power_lsb2_per_bin": powers[index],
            "power_dbfs_per_bin": dbfs[index],
        })
        if len(peaks) == 10:
            break
    shifted_order = list(range(fft_size // 2, fft_size)) + list(range(fft_size // 2))
    bins = [{
        "frequency_hz": (index if index < fft_size // 2 else index - fft_size)
                        * sample_rate_hz / fft_size,
        "power_lsb2_per_bin": powers[index],
        "power_dbfs_per_bin": dbfs[index],
    } for index in shifted_order]
    return {
        "method": "complex Hann Welch; 50% overlap; per-window complex mean removed",
        "fft_size": fft_size,
        "hop_size": hop,
        "window_count": windows_count,
        "frequency_resolution_hz": sample_rate_hz / fft_size,
        "normalization": f"LSB^2/bin; dBFS/bin relative to {full_scale_component}^2 component power",
        "top_peaks": peaks,
        "bins_frequency_ordered": bins,
    }


def _entropy(counts: Sequence[int], total: int) -> float:
    return -sum((count / total) * math.log2(count / total)
                for count in counts if count)


def summarize_samples(samples: Sequence[complex], sample_rate_hz: float,
                      fft_size: int = 2048, component_bits: int = 8,
                      include_spectrum: bool = True) -> dict[str, Any]:
    if not samples:
        raise ValueError("samples must not be empty")
    if component_bits not in (4, 8, 16):
        raise ValueError("component width must be 4, 8, or 16 bits")
    min_code = -(1 << (component_bits - 1))
    max_code = (1 << (component_bits - 1)) - 1
    count = len(samples)
    sum_i = sum_q = sum_ii = sum_qq = sum_iq = 0.0
    hist_i = [0] * (1 << component_bits)
    hist_q = [0] * (1 << component_bits)
    rail_i = rail_q = rail_pair = 0
    min_i = min_q = max_code
    max_i = max_q = min_code
    for sample in samples:
        i, q = int(sample.real), int(sample.imag)
        if not min_code <= i <= max_code or not min_code <= q <= max_code:
            raise ValueError(f"sample component is outside signed {component_bits}-bit range")
        sum_i += i
        sum_q += q
        sum_ii += i * i
        sum_qq += q * q
        sum_iq += i * q
        hist_i[i - min_code] += 1
        hist_q[q - min_code] += 1
        at_i_rail = i in (min_code, max_code)
        at_q_rail = q in (min_code, max_code)
        rail_i += at_i_rail
        rail_q += at_q_rail
        rail_pair += at_i_rail or at_q_rail
        min_i, max_i = min(min_i, i), max(max_i, i)
        min_q, max_q = min(min_q, q), max(max_q, q)
    mean_i, mean_q = sum_i / count, sum_q / count
    var_i = max(0.0, sum_ii / count - mean_i * mean_i)
    var_q = max(0.0, sum_qq / count - mean_q * mean_q)
    covariance = sum_iq / count - mean_i * mean_q
    ac_complex_rms = math.sqrt(var_i + var_q)
    dc_magnitude = math.hypot(mean_i, mean_q)
    total_complex_rms = math.sqrt(sum_ii / count + sum_qq / count)
    correlation = covariance / math.sqrt(var_i * var_q) if var_i and var_q else None
    dc_to_ac_db = (20.0 * math.log10(dc_magnitude / ac_complex_rms)
                   if dc_magnitude and ac_complex_rms else None)
    spectrum = (complex_welch(samples, sample_rate_hz, fft_size, max_code)
                if include_spectrum else None)
    return {
        "complex_samples": count,
        "components": {
            "format": f"signed {component_bits}-bit interleaved I then Q; integer LSB units",
            "i_mean_lsb": mean_i,
            "q_mean_lsb": mean_q,
            "i_rms_total_lsb": math.sqrt(sum_ii / count),
            "q_rms_total_lsb": math.sqrt(sum_qq / count),
            "i_rms_ac_lsb": math.sqrt(var_i),
            "q_rms_ac_lsb": math.sqrt(var_q),
            "complex_rms_total_lsb": total_complex_rms,
            "complex_rms_ac_lsb": ac_complex_rms,
            "dc_magnitude_lsb": dc_magnitude,
            "dc_to_ac_ratio_db": dc_to_ac_db,
            "iq_covariance_lsb2": covariance,
            "iq_correlation": correlation,
            "i_to_q_ac_rms_ratio_db": (20.0 * math.log10(math.sqrt(var_i / var_q))
                                        if var_i and var_q else None),
            "i_min_lsb": min_i,
            "i_max_lsb": max_i,
            "q_min_lsb": min_q,
            "q_max_lsb": max_q,
            "i_occupied_codes": sum(value > 0 for value in hist_i),
            "q_occupied_codes": sum(value > 0 for value in hist_q),
            "i_code_entropy_bits": _entropy(hist_i, count),
            "q_code_entropy_bits": _entropy(hist_q, count),
            "i_rail_components": rail_i,
            "q_rail_components": rail_q,
            "rail_component_fraction": (rail_i + rail_q) / (2 * count),
            "rail_pair_count": rail_pair,
            "rail_pair_fraction": rail_pair / count,
        },
        "spectrum": spectrum,
    }


def summarize_iqs_loss(frames: Sequence[ENV.IQSFrame]) -> dict[str, Any]:
    """Count explicit IQS1 losses and exact missing sample-index spans."""
    if not frames:
        raise AnalysisError("empty IQS1 stream")
    sequence_gap_events = missing_sequence_frames = 0
    sample_index_gap_events = known_missing_sample_pairs = 0
    expected_sequence = 0
    expected_index = 0
    gap_flag_frames = drop_flag_frames = 0
    received_samples = 0
    for frame in frames:
        if frame.sequence > expected_sequence:
            sequence_gap_events += 1
            missing_sequence_frames += frame.sequence - expected_sequence
        expected_sequence = frame.sequence + 1
        if frame.sample_index > expected_index:
            sample_index_gap_events += 1
            known_missing_sample_pairs += frame.sample_index - expected_index
        expected_index = frame.sample_index + frame.samples
        gap_flag_frames += int(bool(frame.flags & 0x01))
        drop_flag_frames += int(bool(frame.flags & 0x02))
        received_samples += frame.samples
    loss_detected = bool(
        sequence_gap_events or sample_index_gap_events or gap_flag_frames or drop_flag_frames
    )
    return {
        "gap_free": not loss_detected,
        "sequence_gap_events": sequence_gap_events,
        "missing_sequence_frames": missing_sequence_frames,
        "sample_index_gap_events": sample_index_gap_events,
        "known_missing_sample_pairs": known_missing_sample_pairs,
        "gap_flag_frames": gap_flag_frames,
        "drop_flag_frames": drop_flag_frames,
        "received_sample_pairs": received_samples,
        "logical_end_sample_index_exclusive": expected_index,
    }


def analyze_raw_iqs_bytes(stream: bytes, sample_rate_hz: float,
                          fft_size: int = 2048, *,
                          allow_loss: bool = False) -> dict[str, Any]:
    """Analyze raw IQS1 bytes; loss mode retains valid frames but suppresses unsafe PSD."""
    if sample_rate_hz <= 0:
        raise AnalysisError("configured sample rate must be positive")
    frames = parse_iqs_stream(stream, allow_loss=allow_loss)
    first = frames[0]
    samples = decode_iqs_samples(
        frames,
        expected_bits=first.bits,
        expected_decimation=first.decimation,
        expected_shift=first.shift,
        allow_loss=allow_loss,
    )
    loss = summarize_iqs_loss(frames)
    if loss["known_missing_sample_pairs"] > 0 and not allow_loss:
        raise AnalysisError("IQS1 stream has missing samples")
    metrics = summarize_samples(
        samples, sample_rate_hz, fft_size, first.bits,
        include_spectrum=loss["gap_free"],
    )
    if loss["gap_free"]:
        disposition = "PASS — offline IQS1 framing, decoding and numerical analysis"
    else:
        disposition = (
            "INCONCLUSIVE — IQS1 loss observed; statistics cover received samples and "
            "spectrum omitted to avoid treating gaps as contiguous"
        )
    return {
        "schema": "s3-iqs1-raw-analysis/2",
        "disposition": disposition,
        "input_bytes": len(stream),
        "input_sha256": sha256(stream),
        "configured_complex_sample_rate_hz": sample_rate_hz,
        "component_bits": first.bits,
        "decimation": first.decimation,
        "shift": first.shift,
        "frame_count": len(frames),
        "first_sample_index": frames[0].sample_index,
        "last_sample_index": frames[-1].sample_index + frames[-1].samples - 1,
        "loss_accounting": loss,
        "sample_representation": (
            f"signed {first.bits}-bit interleaved I then Q; two's-complement LSBs"
        ),
        **metrics,
        "evidence_scope": [
            "raw IQS1 frames, settings, sample indexes and CRCs were checked offline",
            "frequency axis uses the supplied configured rate; it is not independently calibrated",
            "digital-code dBFS is relative to the signed component range, not RF dBm",
            "when losses are present, received-sample statistics are retained and PSD is omitted",
            "no receiver sensitivity, RF level, ENOB, or physical acquisition claim follows",
        ],
    }


def _decode_board(campaign_dir: Path, comparison: dict[str, Any], board: dict[str, Any],
                  fft_size: int) -> dict[str, Any]:
    board_id = board.get("board_id")
    if board_id not in ("S3-A", "S3-B"):
        raise AnalysisError(f"unexpected board identity: {board_id!r}")
    if board.get("candidate_install", {}).get("result") != "PASS":
        raise AnalysisError(f"{board_id} candidate install did not pass")
    if board.get("preflight", {}).get("result") != "PASS_PREFLIGHT":
        raise AnalysisError(f"{board_id} baseline preflight did not pass")
    restoration = board.get("restoration", {})
    if (restoration.get("result") != "PASS"
            or restoration.get("final_preflight_result") != "PASS_PREFLIGHT"
            or restoration.get("image_sha256") != comparison.get("baseline_sha256")):
        raise AnalysisError(f"{board_id} was not restored and verified at the baseline")
    capture = board.get("capture", {})
    if (capture.get("result") != "PASS" or capture.get("radio_state") != "verified off after capture and discard"
            or capture.get("overflow_count") != 0 or capture.get("drop_count") != 0
            or capture.get("guard_flags") != 7):
        raise AnalysisError(f"{board_id} capture receipt does not pass the receive-only guards")
    expected_profile = (capture.get("input_rate_hz"), capture.get("decimation"),
                        capture.get("component_bits"), capture.get("shift"))
    if expected_profile != (16_000_000, 128, 8, 7):
        raise AnalysisError(f"{board_id} capture profile is not 16 MHz / 128 / signed 8-bit")
    if capture.get("nominal_output_complex_pairs_per_s") != 125_000:
        raise AnalysisError(f"{board_id} configured output rate does not equal 125 kcomplex-pairs/s")

    capture_dir = campaign_dir / board_id / "capture"
    receipt = load_json(capture_dir / "receipt.json")
    if (receipt.get("schema") != "s3-psram-spool-capture/1" or receipt.get("result") != "PASS"
            or receipt.get("board_id") != board_id
            or receipt.get("candidate_sha256") != comparison.get("candidate_sha256")
            or receipt.get("radio_state") != capture.get("radio_state")
            or receipt.get("after_capture_safeinfo") != ENV.SAFEINFO_LINE
            or receipt.get("final_safeinfo") != ENV.SAFEINFO_LINE):
        raise AnalysisError(f"{board_id} detailed capture receipt identity/safe-state mismatch")
    start_line = next((line for line in receipt.get("capture_lines", [])
                       if line.startswith("SPOOL CAPTURE_STARTED ")), None)
    begin_line = next((line for line in receipt.get("serial_transcript", [])
                       if line.startswith("SPOOL_EXPORT_BEGIN ")), None)
    ready_line = receipt.get("readiness_line")
    if not start_line or not begin_line or not ready_line:
        raise AnalysisError(f"{board_id} capture receipt is missing export handshake lines")

    spool_meta = receipt.get("spool_file", {})
    spool = verified_artifact(capture_dir, spool_meta.get("name", ""),
                              spool_meta.get("sha256", ""), spool_meta.get("bytes"))
    decoded = ENV.decode_export(
        start_line=start_line,
        safeinfo_line=receipt["after_capture_safeinfo"],
        readiness_line=ready_line,
        begin_line=begin_line,
        body=spool,
        expected_capture_id=receipt.get("capture_id", ""),
    )
    iqs_meta = capture.get("iqs_file", {})
    receipt_iqs = receipt.get("iqs_file", {})
    if iqs_meta != {key: receipt_iqs.get(key) for key in ("name", "bytes", "sha256")}:
        raise AnalysisError(f"{board_id} aggregate and detailed IQS metadata disagree")
    iqs = verified_artifact(capture_dir, iqs_meta["name"], iqs_meta["sha256"], iqs_meta["bytes"])
    if iqs != decoded.raw_iqs_stream:
        raise AnalysisError(f"{board_id} standalone IQS1 file differs from decoded spool envelope")
    if (decoded.header.frame_count != capture.get("frames")
            or decoded.header.sample_count != capture.get("complex_samples")
            or decoded.header.stream_bytes != len(iqs)):
        raise AnalysisError(f"{board_id} verified IQS1 counts disagree with comparison receipt")
    samples = decode_iqs_samples(decoded.frames)
    if len(samples) != capture.get("complex_samples"):
        raise AnalysisError(f"{board_id} decoded complex-pair count mismatch")
    rate_hz = capture["input_rate_hz"] / capture["decimation"]
    metrics = summarize_samples(samples, rate_hz, fft_size)
    return {
        "board_id": board_id,
        "port": board.get("port"),
        "capture_id": receipt["capture_id"],
        "capture_sha256": iqs_meta["sha256"],
        "capture_bytes": len(iqs),
        "spool_sha256": spool_meta["sha256"],
        "firmware_sha256": receipt["candidate_sha256"],
        "nominal_complex_sample_rate_hz": rate_hz,
        "center_frequency_mhz": capture["center_mhz"],
        "duration_us": capture["duration_us"],
        "frames": capture["frames"],
        "input_rate_hz": capture["input_rate_hz"],
        "decimation": capture["decimation"],
        "shift": capture["shift"],
        "overflow_count": capture["overflow_count"],
        "drop_count": capture["drop_count"],
        "radio_off_after_discard": receipt["final_safeinfo"] == ENV.SAFEINFO_LINE,
        "capture_window_host": ({
            **receipt["capture_window_host"],
            "interpretation": (
                "host-observed serial transaction interval only; it does not locate exact RF sample edges"
            ),
        } if isinstance(receipt.get("capture_window_host"), dict) else None),
        **metrics,
    }


def host_protocol_overlap_ms(boards: Sequence[dict[str, Any]]) -> float:
    if len(boards) != 2:
        raise AnalysisError("capture overlap requires exactly two board records")
    intervals: list[tuple[int, int]] = []
    clocks: set[str] = set()
    for board in boards:
        window = board.get("capture_window_host")
        if not isinstance(window, dict):
            raise AnalysisError("simultaneous capture receipt is missing host timing")
        clock = window.get("clock")
        start = window.get("capture_started_ack_received_monotonic_ns")
        end = window.get("rxidle_received_monotonic_ns")
        if (not isinstance(clock, str) or type(start) is not int or type(end) is not int
                or start < 0 or end <= start):
            raise AnalysisError("simultaneous capture timing is malformed")
        clocks.add(clock)
        intervals.append((start, end))
    if len(clocks) != 1 or not next(iter(clocks)).startswith("shared host time.perf_counter_ns"):
        raise AnalysisError("capture intervals do not share one host monotonic clock")
    return max(0, min(intervals[0][1], intervals[1][1]) - max(intervals[0][0], intervals[1][0])) / 1_000_000


def capture_pairing(campaign_dir: Path, boards: Sequence[dict[str, Any]]) -> dict[str, Any]:
    path = campaign_dir / "pair-receipt.json"
    if not path.is_file():
        return {
            "mode": "separate_source_off_captures",
            "source_transmitter": "NOT-RUN",
            "rx_window_overlap_ms": None,
            "waveform_alignment": "none",
        }
    pair = load_json(path)
    if (pair.get("schema") != "s3-psram-spool-concurrent-pair/1"
            or pair.get("result") != "PASS"
            or pair.get("source_transmitter") != "NOT-RUN; all TX commands absent"):
        raise AnalysisError("simultaneous pair receipt is not a source-off PASS")
    pair_boards = pair.get("boards")
    if not isinstance(pair_boards, dict) or set(pair_boards) != {"S3-A", "S3-B"}:
        raise AnalysisError("simultaneous pair receipt has an unexpected board set")
    decoded_by_id = {board["board_id"]: board for board in boards}
    for board_id, row in pair_boards.items():
        if (row.get("capture_result") != "PASS"
                or row.get("capture_id") != decoded_by_id[board_id].get("capture_id")):
            raise AnalysisError(f"simultaneous pair receipt does not bind the {board_id} capture")
    measured_overlap = host_protocol_overlap_ms(boards)
    declared_overlap = pair.get("host_protocol_interval_overlap_ms")
    if (not isinstance(declared_overlap, (int, float))
            or abs(float(declared_overlap) - measured_overlap) > 0.01
            or measured_overlap < pair.get("minimum_overlap_required_ms", 4_000)):
        raise AnalysisError("host-observed capture transaction overlap does not validate against receipts")
    return {
        "mode": "simultaneous_source_off",
        "source_transmitter": "NOT-RUN",
        "host_protocol_interval_overlap_ms": round(measured_overlap, 3),
        "firmware_reported_capture_durations_us": {
            board["board_id"]: board["duration_us"] for board in boards
        },
        "waveform_alignment": "serial transaction overlap only; exact RF sample edges, phase and sample indexes are not aligned",
        "pair_receipt_sha256": sha256(path.read_bytes()),
    }


def analyze(campaign_dir: Path, fft_size: int = 2048) -> dict[str, Any]:
    comparison_path = campaign_dir / "comparison.json"
    comparison_bytes = comparison_path.read_bytes()
    comparison = load_json(comparison_path)
    if (comparison.get("schema") != "s3-psram-spool-paired-comparison/1"
            or not str(comparison.get("disposition", "")).startswith("PASS")
            or len(comparison.get("boards", [])) != 2):
        raise AnalysisError("comparison receipt is not a valid paired spool PASS")
    claim_scope = comparison.get("claim_scope", [])
    if (not claim_scope
            or not any("not a matched-waveform comparison" in claim.lower() for claim in claim_scope)
            or not any("calibrated rf measurement" in claim.lower() for claim in claim_scope)):
        raise AnalysisError("comparison scope does not preserve the uncalibrated capture boundary")
    boards = [_decode_board(campaign_dir, comparison, board, fft_size)
              for board in comparison["boards"]]
    if {board["board_id"] for board in boards} != {"S3-A", "S3-B"}:
        raise AnalysisError("paired comparison must contain exactly S3-A and S3-B")
    pairing = capture_pairing(campaign_dir, boards)
    if pairing["mode"] == "simultaneous_source_off":
        disposition = "PASS — offline analysis of two source-off IQS1 records from barrier-released receive transactions"
        pairing_scope = (
            f"The host-observed capture protocol intervals overlapped for "
            f"{pairing['host_protocol_interval_overlap_ms']:.3f} ms; firmware-reported capture durations "
            "were about 4.5 s each. Exact RF sample edges and sample-clock phase were not aligned."
        )
    else:
        disposition = "PASS — offline analysis of two separately captured ambient IQS1 records"
        pairing_scope = "The two ambient records were captured separately and are not a matched-waveform board comparison."
    return {
        "schema": ANALYSIS_SCHEMA,
        "disposition": disposition,
        "input_comparison": campaign_dir.joinpath("comparison.json").relative_to(ROOT).as_posix(),
        "input_comparison_sha256": sha256(comparison_bytes),
        "capture_pairing": pairing,
        "candidate_firmware_sha256": comparison["candidate_sha256"],
        "configured_sample_rate_hz": 125_000,
        "sample_representation": "signed 8-bit interleaved I then Q; two's-complement LSBs",
        "spectrum_note": "complex Hann Welch, 2048-point FFT, 50% overlap; per-window complex mean removed; reported power is per FFT bin",
        "evidence_scope": [
            "offline parsing and numerical analysis of the exact IQS1 files linked by the paired physical receipts",
            pairing_scope,
            "sample clocks, RF phase, and waveform timing are not aligned; simultaneous source-off records are a co-temporal baseline only",
            "125 kcomplex-pairs/s is configured input-rate/decimation, not an independently calibrated sample clock",
            "no absolute RF amplitude, sensitivity, receiver noise figure, or ADC ENOB is inferred",
            "radio was verified off after each capture and after spool discard; both boards restored to the baseline",
        ],
        "boards": boards,
    }


def _fmt(value: float | int | None, digits: int = 4) -> str:
    return "—" if value is None else f"{value:.{digits}f}"


def write_outputs(result: dict[str, Any], output_dir: Path, force: bool = False) -> list[Path]:
    targets = [output_dir / "sample-analysis.json", output_dir / "sample-analysis.md"]
    targets.extend(output_dir / f"{board['board_id']}-spectrum.csv" for board in result["boards"])
    if not force and any(path.exists() for path in targets):
        raise AnalysisError("output exists; pass --force to replace the existing sample-analysis files")
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "sample-analysis.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    lines = [
        "# Paired S3 IQS1 sample analysis",
        "",
        f"- Result: **{result['disposition']}**",
        f"- Input comparison SHA-256: `{result['input_comparison_sha256']}`",
        f"- Firmware SHA-256: `{result['candidate_firmware_sha256']}`",
        f"- Configured sample rate: {result['configured_sample_rate_hz']:,} complex pairs/s",
        f"- Spectrum: {result['spectrum_note']}",
        "",
        "## Time-domain summary",
        "",
        "| Board | Pairs | I mean (LSB) | Q mean (LSB) | I AC RMS | Q AC RMS | Complex AC RMS | DC/AC (dB) | Rail pairs | Occupied I/Q codes |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for board in result["boards"]:
        comp = board["components"]
        lines.append(
            f"| {board['board_id']} | {board['complex_samples']:,} | {_fmt(comp['i_mean_lsb'])} | "
            f"{_fmt(comp['q_mean_lsb'])} | {_fmt(comp['i_rms_ac_lsb'])} | "
            f"{_fmt(comp['q_rms_ac_lsb'])} | {_fmt(comp['complex_rms_ac_lsb'])} | "
            f"{_fmt(comp['dc_to_ac_ratio_db'])} | {comp['rail_pair_count']:,} "
            f"({100*comp['rail_pair_fraction']:.6f}%) | "
            f"{comp['i_occupied_codes']}/{comp['q_occupied_codes']} |"
        )
    lines.extend(["", "## Strongest non-DC spectral peaks", ""])
    for board in result["boards"]:
        spectrum = board["spectrum"]
        lines.append(f"### {board['board_id']}")
        lines.append("")
        lines.append(f"{spectrum['window_count']} windows; bin spacing {spectrum['frequency_resolution_hz']:.3f} Hz.")
        lines.append("")
        lines.append("| Offset (Hz) | dBFS/bin | Power (LSB²/bin) |")
        lines.append("|---:|---:|---:|")
        for peak in spectrum["top_peaks"]:
            lines.append(f"| {peak['frequency_hz']:.3f} | {peak['power_dbfs_per_bin']:.3f} | {peak['power_lsb2_per_bin']:.6g} |")
        lines.append("")
        lines.append(f"Spectrum CSV: [`{board['board_id']}-spectrum.csv`]({board['board_id']}-spectrum.csv).")
        lines.append("")
    lines.extend([
        "## Scope",
        "",
        (f"The two source-off capture protocol intervals had {result['capture_pairing']['host_protocol_interval_overlap_ms']:.3f} ms of host-observed overlap. "
         "Firmware reported approximately 4.5 s per acquisition. CAPTURE_STARTED precedes radio initialization and RXIDLE follows shutdown, so this does not prove exact RF sample-edge overlap. "
         "The sample clocks, RF phase, and waveform timing are not aligned, so this is a co-temporal ambient baseline rather than a matched waveform measurement. "
         "The summary statistics describe the recorded digital codes; they do not isolate board differences. "
         if result["capture_pairing"]["mode"] == "simultaneous_source_off" else
         "The records are separate uncalibrated ambient captures at the same configured receiver channel. Their summary statistics describe these files; differences cannot be attributed to board hardware without matched, repeatable RF input. ")
        + "The nominal output rate is derived from configured 16 MHz input divided by 128 and is not calibrated. The dBFS/bin values use the signed 8-bit component range as a digital normalization and are not RF dBm or sensitivity measurements. Code entropy is not ADC ENOB.",
        "",
    ])
    (output_dir / "sample-analysis.md").write_text("\n".join(lines), encoding="utf-8")
    for board in result["boards"]:
        path = output_dir / f"{board['board_id']}-spectrum.csv"
        with path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=("frequency_hz", "power_lsb2_per_bin", "power_dbfs_per_bin"))
            writer.writeheader()
            for row in board["spectrum"]["bins_frequency_ordered"]:
                writer.writerow({key: f"{row[key]:.12g}" for key in writer.fieldnames})
    return targets


def write_raw_iqs_outputs(result: dict[str, Any], output_dir: Path,
                          force: bool = False) -> list[Path]:
    targets = [
        output_dir / "raw-iqs-analysis.json",
        output_dir / "raw-iqs-analysis.md",
        output_dir / "spectrum.csv",
    ]
    if not force and any(path.exists() for path in targets):
        raise AnalysisError("raw analysis outputs already exist; pass --force to replace them")
    output_dir.mkdir(parents=True, exist_ok=True)
    targets[0].write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    components = result["components"]
    lines = [
        "# Raw IQS1 analysis",
        "",
        f"- Result: **{result['disposition']}**",
        f"- Input bytes: {result['input_bytes']:,}",
        f"- Input SHA-256: `{result['input_sha256']}`",
        f"- Configured complex sample rate: {result['configured_complex_sample_rate_hz']:,.3f} pairs/s",
        f"- Representation: {result['sample_representation']}",
        f"- Decimation / shift: {result['decimation']} / {result['shift']}",
        f"- Frames / complex samples: {result['frame_count']:,} / {result['complex_samples']:,}",
        "",
        "| I mean | Q mean | I AC RMS | Q AC RMS | Complex AC RMS | I/Q occupied codes | Rail pairs |",
        "|---:|---:|---:|---:|---:|---:|---:|",
        (f"| {_fmt(components['i_mean_lsb'])} | {_fmt(components['q_mean_lsb'])} | "
         f"{_fmt(components['i_rms_ac_lsb'])} | {_fmt(components['q_rms_ac_lsb'])} | "
         f"{_fmt(components['complex_rms_ac_lsb'])} | "
         f"{components['i_occupied_codes']}/{components['q_occupied_codes']} | "
         f"{components['rail_pair_count']:,} ({100 * components['rail_pair_fraction']:.4f}%) |"),
        "",
    ]
    loss = result["loss_accounting"]
    lines.extend([
        "## Stream loss accounting",
        "",
        f"- Gap-free: {loss['gap_free']}",
        f"- Sequence gaps / missing frames: {loss['sequence_gap_events']} / {loss['missing_sequence_frames']}",
        f"- Sample-index gaps / known missing pairs: {loss['sample_index_gap_events']} / {loss['known_missing_sample_pairs']}",
        f"- Gap-flag frames / drop-flag frames: {loss['gap_flag_frames']} / {loss['drop_flag_frames']}",
        "",
    ])
    if result["spectrum"] is None:
        lines.extend([
            "## Spectrum",
            "",
            "NOT RUN: discontinuous or loss-flagged samples were not concatenated as a continuous time series.",
        ])
    else:
        lines.extend([
            "## Strongest non-DC spectral peaks",
            "",
            "| Offset (Hz) | dBFS/bin | Power (LSB²/bin) |",
            "|---:|---:|---:|",
        ])
        for peak in result["spectrum"]["top_peaks"]:
            lines.append(
                f"| {peak['frequency_hz']:.3f} | {peak['power_dbfs_per_bin']:.3f} | "
                f"{peak['power_lsb2_per_bin']:.6g} |"
            )
    lines.extend([
        "",
        "## Scope",
        "",
        "The parser checked IQS1 frame lengths, profile consistency, sequence/sample indexes, flags and CRCs. "
        "Time-domain statistics describe received samples; when a sequence/index gap or loss flag is present, "
        "the PSD is omitted to avoid joining noncontiguous samples. "
        "The frequency axis uses the configured rate supplied by the operator; it is not a calibrated sample clock. "
        "Digital dBFS is relative to the signed component code range and is not RF dBm, sensitivity, or ENOB.",
        "",
    ])
    targets[1].write_text("\n".join(lines), encoding="utf-8")
    with targets[2].open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=("frequency_hz", "power_lsb2_per_bin", "power_dbfs_per_bin"))
        writer.writeheader()
        if result["spectrum"] is not None:
            for row in result["spectrum"]["bins_frequency_ordered"]:
                writer.writerow({key: f"{row[key]:.12g}" for key in writer.fieldnames})
    return targets


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-iqs", type=Path,
                        help="analyze a raw concatenated IQS1 capture without its spool envelope")
    parser.add_argument("--sample-rate-hz", type=float,
                        help="configured complex-pair rate for --raw-iqs (not calibrated)")
    parser.add_argument("--allow-loss", action="store_true",
                        help="decode CRC-valid frames despite IQS gaps/drop flags; omit PSD if loss is present")
    parser.add_argument("--campaign-dir", type=Path, default=ROOT / DEFAULT_CAMPAIGN,
                        help="paired replication physical-attempt directory")
    parser.add_argument("--output-dir", type=Path,
                        help="analysis output directory (default: CAMPAIGN_DIR/sample-analysis)")
    parser.add_argument("--fft-size", type=int, default=2048,
                        help="power-of-two Welch FFT size (default: 2048)")
    parser.add_argument("--force", action="store_true", help="replace existing analysis outputs")
    args = parser.parse_args(argv)
    try:
        if args.raw_iqs:
            if args.sample_rate_hz is None:
                parser.error("--raw-iqs requires --sample-rate-hz")
            raw_path = args.raw_iqs.resolve()
            result = analyze_raw_iqs_bytes(
                raw_path.read_bytes(), args.sample_rate_hz, args.fft_size,
                allow_loss=args.allow_loss,
            )
            output_dir = (args.output_dir or raw_path.parent / f"{raw_path.stem}-analysis").resolve()
            output_paths = write_raw_iqs_outputs(result, output_dir, args.force)
        else:
            if args.allow_loss:
                parser.error("--allow-loss is only valid with --raw-iqs")
            if args.sample_rate_hz is not None:
                parser.error("--sample-rate-hz is only valid with --raw-iqs")
            result = analyze(args.campaign_dir.resolve(), args.fft_size)
            output_dir = (args.output_dir or args.campaign_dir / "sample-analysis").resolve()
            output_paths = write_outputs(result, output_dir, args.force)
        for path in output_paths:
            print(path)
    except (AnalysisError, OSError, ValueError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
