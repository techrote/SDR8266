"""Offline, hash-checked summaries for sparse ESP8266 RX_IQ register words."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from .askreplay import replay_ask_capture
from .formats import read_cf32
from .rxwire import IQ_MOMENT_RECORD_DTYPE

REGISTER_FIELDS = (
    ("0x60000580", "word_580"),
    ("0x60000584", "word_584"),
    ("0x60000588", "word_588"),
    ("0x6000058C", "word_58c"),
)


def _pearson(left: np.ndarray, right: np.ndarray) -> float | None:
    x = np.asarray(left, dtype=np.float64)
    y = np.asarray(right, dtype=np.float64)
    if x.size != y.size or x.size < 2 or np.std(x) == 0 or np.std(y) == 0:
        return None
    value = float(np.corrcoef(x, y)[0, 1])
    return value if np.isfinite(value) else None


def _capture_path(root: Path, recorded: str) -> Path:
    path = Path(recorded)
    if path.is_absolute():
        return path
    return (root / path).resolve()


def _capture_summary(root: Path, capture_path: Path, role: str) -> dict[str, Any]:
    capture = json.loads(capture_path.read_text(encoding="utf-8"))
    replay = replay_ask_capture(capture_path)
    if replay["capture_integrity"] != "PASS":
        raise ValueError(f"capture integrity failed for {capture_path.name}")
    moment_info = capture.get("rx_iq_moment_register_series")
    e4_info = capture.get("e4_series")
    if not isinstance(moment_info, dict) or not isinstance(e4_info, dict):
        raise ValueError(f"capture lacks paired E4 or RX_IQ moment artifacts: {capture_path.name}")
    if moment_info.get("field_semantics_verified") is not False:
        raise ValueError("RX_IQ raw words must remain marked uninterpreted")
    if moment_info.get("register_addresses") != [address for address, _ in REGISTER_FIELDS]:
        raise ValueError("RX_IQ register addresses do not match the four-word v1 format")

    moment_path = capture_path.parent / moment_info["raw_file"]
    e4_path = capture_path.parent / e4_info["raw_file"]
    moment = np.fromfile(moment_path, dtype=IQ_MOMENT_RECORD_DTYPE)
    e4 = np.fromfile(e4_path, dtype="<u4")
    iq, iq_metadata = read_cf32(capture_path.parent / capture["complex_file"])
    stride = int(moment_info["sample_stride"])
    e4_stride = int(e4_info["sample_stride"])
    if stride <= 0 or e4_stride <= 0 or stride % e4_stride:
        raise ValueError("moment and E4 strides are not aligned")
    if moment.size != int(moment_info["sample_count"]):
        raise ValueError("RX_IQ raw-word record count does not match its receipt")
    if e4.size != int(e4_info["sample_count"]):
        raise ValueError("E4 record count does not match its receipt")
    indices = np.arange(moment.size, dtype=np.int64) * stride
    if indices.size and int(indices[-1]) >= iq.size:
        raise ValueError("RX_IQ snapshot sample index exceeds the CF32 capture")
    e4_indices = indices // e4_stride
    if e4_indices.size and int(e4_indices[-1]) >= e4.size:
        raise ValueError("RX_IQ snapshot sample index exceeds the E4 series")
    aligned_e4 = e4[e4_indices].astype(np.float64)
    aligned_iq_power = np.abs(iq[indices]) ** 2

    field_summaries: dict[str, Any] = {}
    correlations: dict[str, Any] = {}
    for address, field in REGISTER_FIELDS:
        values = moment[field].astype(np.float64)
        field_summaries[address] = {
            "minimum_raw_u32": int(np.min(values)) if values.size else None,
            "median_raw_u32": float(np.median(values)) if values.size else None,
            "mean_raw_u32": float(np.mean(values)) if values.size else None,
            "standard_deviation_raw_u32": float(np.std(values)) if values.size else None,
            "maximum_raw_u32": int(np.max(values)) if values.size else None,
            "unique_values": int(np.unique(values).size),
        }
        correlations[address] = {
            "pearson_r_with_aligned_E4_raw": _pearson(values, aligned_e4),
            "pearson_r_with_aligned_CF32_magnitude_squared": _pearson(
                values, aligned_iq_power),
        }

    return {
        "role": role,
        "capture_receipt": capture_path.relative_to(root).as_posix(),
        "ask_replay_result": replay["result"],
        "capture_integrity": replay["capture_integrity"],
        "frame_decode": replay["fixed_frame_decoding"],
        "sample_count": int(iq.size),
        "iq_sample_rate_hz": float(iq_metadata["sample_rate_hz"]),
        "moment_sample_count": int(moment.size),
        "moment_iq_sample_stride": stride,
        "moment_sample_rate_hz_derived": float(
            iq_metadata["sample_rate_hz"] / stride),
        "e4_sample_count": int(e4.size),
        "e4_iq_sample_stride": e4_stride,
        "raw_word_summaries": field_summaries,
        "aligned_correlations": correlations,
    }


def analyze_rx_iq_moments(link_receipt_path: str | Path) -> dict[str, Any]:
    """Summarize captured raw words while validating every referenced payload hash."""
    root = Path(__file__).resolve().parents[2]
    link_path = Path(link_receipt_path)
    if not link_path.is_absolute():
        link_path = root / link_path
    link_path = link_path.resolve()
    link = json.loads(link_path.read_text(encoding="utf-8"))
    if link.get("claim_class") != "PHYSICAL" or link.get("result") != "PASS":
        raise ValueError("RX_IQ moment analysis requires a passing PHYSICAL link receipt")
    if link.get("capture_rx_iq_moment_registers") is not True:
        raise ValueError("link receipt does not record opt-in RX_IQ moment capture")
    baseline_paths = link.get("baseline_captures")
    active_paths = link.get("active_captures")
    if (not isinstance(baseline_paths, list) or not baseline_paths
            or not isinstance(active_paths, list) or len(active_paths) != len(baseline_paths)):
        raise ValueError("link receipt baseline/active capture pairing is incomplete")

    pairs = []
    for index, (baseline_name, active_name) in enumerate(
            zip(baseline_paths, active_paths), start=1):
        baseline_path = _capture_path(root, baseline_name)
        active_path = _capture_path(root, active_name)
        baseline = _capture_summary(root, baseline_path, "radio-off baseline")
        active = _capture_summary(root, active_path, "active TX")
        median_deltas = {}
        for address, _field in REGISTER_FIELDS:
            median_deltas[address] = (
                active["raw_word_summaries"][address]["median_raw_u32"]
                - baseline["raw_word_summaries"][address]["median_raw_u32"]
            )
        pairs.append({
            "pair_index": index,
            "baseline": baseline,
            "active": active,
            "active_minus_baseline_median_raw_u32": median_deltas,
        })

    return {
        "schema": "sdr8266-rx-iq-moment-analysis-v1",
        "claim_class": "OFFLINE-REPLAY",
        "result": "PASS",
        "hardware_accessed": False,
        "source_link_receipt": link_path.relative_to(root).as_posix(),
        "source_link_result": link["result"],
        "receiver_firmware": link.get("receiver_firmware"),
        "transmitter_firmware": link.get("source_firmware"),
        "register_addresses": [address for address, _ in REGISTER_FIELDS],
        "field_semantics_verified": False,
        "interpretation": (
            "Raw words are summarized and aligned with the separately recorded E4 and CF32 streams. "
            "Correlation and distribution statistics are descriptive only; register meaning, scale, "
            "calibration and receiver performance are not inferred."
        ),
        "pairs": pairs,
    }
