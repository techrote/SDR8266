"""Explicit import paths for external, well-described complex-I/Q datasets."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np

from .formats import write_cf32


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def import_s3_indexed_i8(input_path: str | Path,
                         integrity_path: str | Path,
                         erasures_path: str | Path,
                         output_path: str | Path) -> dict[str, Any]:
    """Convert a gap-free S3 indexed signed-I8, I/-Q stream into the workbench CF32 format.

    The S3 capture format uses interleaved signed 8-bit I and negative-Q values.
    This importer converts the second component to conventional positive Q and
    scales both components by 1/128. Indexed files with erasure placeholders are
    rejected so zero-filled host gaps cannot be mistaken for measured RF silence.
    """
    source = Path(input_path)
    integrity_file = Path(integrity_path)
    erasures_file = Path(erasures_path)
    output = Path(output_path)
    if not source.is_file() or not integrity_file.is_file() or not erasures_file.is_file():
        raise FileNotFoundError("input IQ, integrity receipt and erasure receipt must all exist")
    if output.suffix.lower() not in {".cf32", ".cfile", ".iq"}:
        raise ValueError("output must use .cf32, .cfile or .iq")

    integrity = json.loads(integrity_file.read_text(encoding="utf-8"))
    erasures = json.loads(erasures_file.read_text(encoding="utf-8"))
    if integrity.get("finite_boundary_observed") is not True:
        raise ValueError("source capture has no verified finite terminal boundary")
    start = integrity.get("start")
    end = integrity.get("end")
    if not isinstance(start, dict) or not isinstance(end, dict):
        raise ValueError("integrity receipt lacks source start/end metadata")
    if int(start.get("bits_per_component", 0)) != 8:
        raise ValueError("source is not an eight-bit complex IQ capture")
    sample_rate_hz = float(start.get("output_sample_rate_hz", 0))
    if not np.isfinite(sample_rate_hz) or sample_rate_hz <= 0:
        raise ValueError("source output sample rate is missing or invalid")
    input_rate_hz = int(start.get("input_sample_rate_hz", 0))
    decimation = int(start.get("decimation", 0))
    if input_rate_hz <= 0 or decimation <= 0:
        raise ValueError("source input rate and decimation are missing or invalid")
    derived_rate_hz = input_rate_hz / decimation
    if not np.isclose(sample_rate_hz, derived_rate_hz, rtol=1e-6, atol=1e-6):
        raise ValueError("source output sample rate disagrees with input rate/decimation")

    raw = np.fromfile(source, dtype=np.int8)
    if raw.size == 0 or raw.size % 2:
        raise ValueError("indexed I/-Q file must contain a nonempty even byte count")
    sample_count = int(raw.size // 2)
    valid = int(integrity.get("valid_samples_in_frames", -1))
    gap_events = int(integrity.get("sample_gap_events", -1))
    missing = int(integrity.get("missing_output_samples_between_valid_frames", -1))
    drops = int(end.get("drops", -1))
    erasure_events = erasures.get("erasures") if isinstance(erasures, dict) else None
    if not isinstance(erasure_events, list):
        raise ValueError("erasure receipt does not contain an erasures list")
    if (gap_events != 0 or missing != 0 or drops != 0 or erasure_events
            or int(integrity.get("gap_flag_frames", -1)) != 0
            or int(integrity.get("drop_flag_frames", -1)) != 0):
        raise ValueError("source has IQ gaps/drop placeholders; gap-aware import is not supported")
    if valid != sample_count:
        raise ValueError("valid framed sample count does not match the indexed IQ file")
    if int(integrity.get("crc_errors", -1)) != 0:
        raise ValueError("source IQ frames contain CRC errors")
    if int(integrity.get("missing_frame_sequences", -1)) != 0:
        raise ValueError("source IQ stream has missing frame sequences")
    if (int(integrity.get("duplicate_frame_sequences", -1)) != 0
            or int(integrity.get("reordered_frame_sequences", -1)) != 0
            or int(integrity.get("invalid_headers", -1)) != 0
            or int(integrity.get("resync_discarded_bytes", -1)) != 0
            or int(integrity.get("overlapping_output_samples", -1)) != 0):
        raise ValueError("source IQ framing is not clean")
    if int(integrity.get("trailing_unparsed_bytes", -1)) != 0:
        raise ValueError("source IQ stream has trailing unparsed bytes")
    if int(end.get("status", -1)) != 0:
        raise ValueError("source terminal status reports acquisition failure")
    if int(end.get("frames", -1)) != int(integrity.get("frames", -2)):
        raise ValueError("source terminal frame count disagrees with parsed frames")

    values = raw.reshape(-1, 2).astype(np.float32)
    iq = values[:, 0] / 128.0 + 1j * (-values[:, 1] / 128.0)
    metadata: dict[str, Any] = {
        "capture_mode": "external-physical-replay",
        "source_project": "techrote/cyd-diviner PR #7",
        "source_receiver": "ESP32-S3",
        "source_format": "signed-int8-interleaved-I,-Q",
        "source_scale": "each component divided by 128; dimensionless",
        "source_q_conversion": "canonical Q = -stored negative-Q component",
        "source_input_sample_rate_hz": input_rate_hz,
        "source_decimation": decimation,
        "source_bits_per_component": 8,
        "source_frequency_mhz": start.get("frequency_mhz"),
        "source_crc_errors": 0,
        "source_frame_count": int(integrity["frames"]),
        "source_gap_events": 0,
        "source_missing_samples": 0,
        "source_dropped_samples": 0,
        "source_input_file": source.name,
        "source_input_sha256": _sha256(source),
        "source_integrity_sha256": _sha256(integrity_file),
        "source_erasures_sha256": _sha256(erasures_file),
        "gap_count": 0,
        "dropped_samples": 0,
    }
    data_path, metadata_path = write_cf32(output, iq, sample_rate_hz, metadata)
    return {
        "result": "PASS",
        "claim_class": "NATIVE-EXECUTED",
        "input_file": source.name,
        "input_sha256": metadata["source_input_sha256"],
        "integrity_sha256": metadata["source_integrity_sha256"],
        "erasures_sha256": metadata["source_erasures_sha256"],
        "output_file": data_path.name,
        "output_sha256": _sha256(data_path),
        "metadata_file": metadata_path.name,
        "metadata_sha256": _sha256(metadata_path),
        "sample_count": sample_count,
        "sample_rate_hz": sample_rate_hz,
        "duration_s": sample_count / sample_rate_hz,
        "iq_order": "I,Q (negative-Q corrected)",
        "gap_count": 0,
        "dropped_samples": 0,
    }
