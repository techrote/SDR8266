"""Fixed code-domain analysis for the RAW32 0.1.9 matched-pair screen.

This module intentionally consumes already-integrity-checked capture payloads.
It does not validate serial receipts, establish RF output, or calibrate the
ESP8266 sample clock. The registered endpoint uses paired, mean-removed
lower-20 code-norm RMS ratios only.
"""

from __future__ import annotations

import math
import statistics
import struct
from collections.abc import Mapping, Sequence
from typing import Any

SCHEMA = "sdr8266-rawburst019-ready-go-analysis/1"
EXPECTED_SAMPLE_COUNT = 2048
EXPECTED_CAPTURE_COUNT = 16
EXPECTED_PAIR_COUNT = 8
EXPECTED_RECEIVERS = ("A", "C")
SOURCE_MODES = ("bounded-active", "source-off")
PRIMARY_RATIO_THRESHOLD = 3.0
CONTROL_RMS_FLOOR_NORMALIZED = 1e-3
REQUIRED_IMPLEMENTATION_FILES = frozenset({
    "specimens/rawburst019/src/main.cpp",
    "specimens/rawburst019/platformio.ini",
    "python/sdr8266/rawburst_capture.py",
    "python/sdr8266/rawburst_gates.py",
    "python/sdr8266/rawburst018.py",
    "python/sdr8266/rawburst019.py",
    "python/sdr8266/rawburst019_analysis.py",
    "python/sdr8266/rawburst_replay.py",
    "tools/install_raw32_matched_receivers.py",
    "tools/install_rawburst019_prepare_go_receivers.py",
    "tools/restore_rawburst019_prepare_go_receivers.py",
    "tools/preregister_rawburst019_ready_go.py",
    "tools/run_rawburst019_ready_go.py",
    "tools/analyze_rawburst019_ready_go.py",
    "tools/verify_rawburst019_ready_go.py",
})


def _signed10(value: int) -> int:
    value &= 0x3FF
    return value - 0x400 if value & 0x200 else value


def sample_metrics(payload: bytes, *, expected_count: int = EXPECTED_SAMPLE_COUNT) -> dict[str, Any]:
    """Compute signed lower-20 metrics with the repository's CAP20 convention.

    Bits 0..9 and 10..19 are independently interpreted as signed two's-
    complement 10-bit codes. Both are divided by 512 before the dimensionless
    Euclidean code-norm RMS is computed. Mean removal is per component and per
    capture. No RF units or I/Q meaning are implied.
    """
    if not isinstance(payload, bytes) or not payload or len(payload) % 4:
        raise ValueError("RAW32 payload must be nonempty complete little-endian words")
    if not isinstance(expected_count, int) or isinstance(expected_count, bool) or expected_count <= 0:
        raise ValueError("expected sample count must be a positive integer")
    count = len(payload) // 4
    if count != expected_count:
        raise ValueError(f"RAW32 payload has {count} words; expected {expected_count}")

    words = struct.unpack(f"<{count}I", payload)
    a_values = [_signed10(word) for word in words]
    b_values = [_signed10(word >> 10) for word in words]
    mean_a = math.fsum(a_values) / count
    mean_b = math.fsum(b_values) / count
    norm_scale = 512.0
    centered_power = math.fsum((a - mean_a) ** 2 + (b - mean_b) ** 2
                               for a, b in zip(a_values, b_values)) / count
    uncentered_power = math.fsum(a * a + b * b
                                 for a, b in zip(a_values, b_values)) / count
    return {
        "sample_count": count,
        "component_a_mean_code": mean_a,
        "component_b_mean_code": mean_b,
        "lower20_code_norm_rms_normalized": math.sqrt(uncentered_power) / norm_scale,
        "mean_removed_lower20_code_norm_rms_normalized": math.sqrt(centered_power) / norm_scale,
        "component_a_unique_code_count": len(set(a_values)),
        "component_b_unique_code_count": len(set(b_values)),
    }


def _validate_gate(name: str, value: str) -> str:
    if value not in {"PASS", "FAIL", "INCONCLUSIVE", "NOT-RUN"}:
        raise ValueError(f"{name} must be PASS, FAIL, INCONCLUSIVE, or NOT-RUN")
    return value


def _capture_key(row: Mapping[str, Any], index: int) -> tuple[int, str, str, str]:
    sequence = row.get("sequence")
    pair_id = row.get("pair_id")
    alias = row.get("receiver_alias")
    mode = row.get("source_mode")
    if not isinstance(sequence, int) or isinstance(sequence, bool) or sequence < 1:
        raise ValueError(f"capture {index} sequence must be a positive integer")
    if not isinstance(pair_id, str) or not pair_id.strip():
        raise ValueError(f"capture {sequence} pair_id must be nonempty text")
    if alias not in EXPECTED_RECEIVERS:
        raise ValueError(f"capture {sequence} receiver_alias must be A or C")
    if mode not in SOURCE_MODES:
        raise ValueError(f"capture {sequence} source_mode must be bounded-active or source-off")
    return sequence, pair_id, alias, mode


def analyze(captures: Sequence[Mapping[str, Any]], *,
            acquisition_integrity_gate: str,
            source_command_gate: str) -> dict[str, Any]:
    """Analyze exactly eight 2048-word active/off pairs, four per receiver.

    Each capture mapping supplies ``sequence``, ``pair_id``, ``receiver_alias``,
    ``source_mode`` and byte-valued ``payload``. If optional ``block`` or
    ``prefill`` fields are present, both members of a pair must match.

    The candidate scientific screen passes at a ratio >= 3 in at least 7/8
    pairs, with at least 3/4 such pairs on each receiver. It fails if at most
    4/8 ratios are > 1 or either receiver has at most 1/4 ratios > 1.
    Remaining valid cases are inconclusive.
    PASS is available only when both independent input gates are PASS.
    """
    if not isinstance(captures, Sequence) or isinstance(captures, (str, bytes)):
        raise ValueError("captures must be a sequence of capture mappings")
    integrity = _validate_gate("acquisition_integrity_gate", acquisition_integrity_gate)
    source_gate = _validate_gate("source_command_gate", source_command_gate)
    if len(captures) != EXPECTED_CAPTURE_COUNT:
        raise ValueError(f"screen requires exactly {EXPECTED_CAPTURE_COUNT} captures")

    normalized: dict[int, dict[str, Any]] = {}
    by_pair: dict[str, list[dict[str, Any]]] = {}
    for index, raw in enumerate(captures, start=1):
        if not isinstance(raw, Mapping):
            raise ValueError(f"capture {index} must be a mapping")
        sequence, pair_id, alias, mode = _capture_key(raw, index)
        if sequence in normalized:
            raise ValueError(f"duplicate capture sequence {sequence}")
        metrics = sample_metrics(raw.get("payload"))
        record = {
            "sequence": sequence,
            "pair_id": pair_id,
            "receiver_alias": alias,
            "source_mode": mode,
            "metrics": metrics,
        }
        for optional in ("block", "prefill"):
            if optional in raw:
                record[optional] = raw[optional]
        normalized[sequence] = record
        by_pair.setdefault(pair_id, []).append(record)

    if set(normalized) != set(range(1, EXPECTED_CAPTURE_COUNT + 1)):
        raise ValueError("capture sequences must be exactly 1..16")
    if len(by_pair) != EXPECTED_PAIR_COUNT:
        raise ValueError(f"screen requires exactly {EXPECTED_PAIR_COUNT} matched pairs")

    pairs: list[dict[str, Any]] = []
    for pair_id in sorted(by_pair):
        members = by_pair[pair_id]
        if len(members) != 2 or {row["source_mode"] for row in members} != set(SOURCE_MODES):
            raise ValueError(f"pair {pair_id} must contain exactly one active and one source-off capture")
        active = next(row for row in members if row["source_mode"] == "bounded-active")
        control = next(row for row in members if row["source_mode"] == "source-off")
        if active["receiver_alias"] != control["receiver_alias"]:
            raise ValueError(f"pair {pair_id} changes receiver")
        for optional in ("block", "prefill"):
            if optional in active or optional in control:
                if optional not in active or optional not in control or active[optional] != control[optional]:
                    raise ValueError(f"pair {pair_id} changes or omits its matched {optional}")

        active_rms = active["metrics"]["mean_removed_lower20_code_norm_rms_normalized"]
        control_rms = control["metrics"]["mean_removed_lower20_code_norm_rms_normalized"]
        ratio = None if control_rms <= CONTROL_RMS_FLOOR_NORMALIZED else active_rms / control_rms
        pairs.append({
            "pair_id": pair_id,
            "receiver_alias": active["receiver_alias"],
            "bounded_active_sequence": active["sequence"],
            "source_off_sequence": control["sequence"],
            "bounded_active_mean_removed_lower20_code_norm_rms": active_rms,
            "source_off_mean_removed_lower20_code_norm_rms": control_rms,
            "mean_removed_lower20_code_norm_rms_difference": active_rms - control_rms,
            "mean_removed_lower20_code_norm_rms_ratio": ratio,
            "source_off_denominator_floor_pass": control_rms > CONTROL_RMS_FLOOR_NORMALIZED,
        })

    per_receiver: dict[str, dict[str, Any]] = {}
    for alias in EXPECTED_RECEIVERS:
        selected = [row for row in pairs if row["receiver_alias"] == alias]
        if len(selected) != 4:
            raise ValueError(f"receiver {alias} requires exactly four matched pairs")
        ratios = [row["mean_removed_lower20_code_norm_rms_ratio"] for row in selected]
        valid_ratios = [float(value) for value in ratios if value is not None]
        active_higher_count = sum(value > 1.0 for value in valid_ratios)
        threshold_count = sum(value >= PRIMARY_RATIO_THRESHOLD for value in valid_ratios)
        per_receiver[alias] = {
            "pair_count": len(selected),
            "valid_ratio_count": len(valid_ratios),
            "active_higher_count": active_higher_count,
            "ratio_at_least_3_count": threshold_count,
            "median_ratio": float(statistics.median(valid_ratios)) if valid_ratios else None,
        }

    all_ratios = [row["mean_removed_lower20_code_norm_rms_ratio"] for row in pairs]
    valid_ratios = [float(value) for value in all_ratios if value is not None]
    positive_count = sum(value > 1.0 for value in valid_ratios)
    threshold_count = sum(value >= PRIMARY_RATIO_THRESHOLD for value in valid_ratios)
    all_denominators_valid = len(valid_ratios) == EXPECTED_PAIR_COUNT
    if not all_denominators_valid:
        metric_disposition = "INCONCLUSIVE"
        metric_reason = "at least one source-off RMS is at or below the frozen 1e-3 normalized denominator floor"
    elif (threshold_count >= 7 and
          all(per_receiver[alias]["ratio_at_least_3_count"] >= 3 for alias in EXPECTED_RECEIVERS)):
        metric_disposition = "PASS"
        metric_reason = "at least 7/8 pairs and at least 3/4 pairs per receiver meet the >=3 ratio screen"
    elif (positive_count <= 4 or
          any(per_receiver[alias]["active_higher_count"] <= 1 for alias in EXPECTED_RECEIVERS)):
        metric_disposition = "FAIL"
        metric_reason = "one or more frozen negative response criteria were met"
    else:
        metric_disposition = "INCONCLUSIVE"
        metric_reason = "the data met neither the frozen positive nor negative response criteria"

    gates_pass = integrity == "PASS" and source_gate == "PASS"
    scientific_disposition = metric_disposition if gates_pass else "INCONCLUSIVE"
    if not gates_pass:
        overall_reason = "acquisition-integrity and source-command gates must both pass before scientific disposition"
    else:
        overall_reason = metric_reason

    return {
        "schema": SCHEMA,
        "result": "PASS" if gates_pass else "INCONCLUSIVE",
        "acquisition_integrity_gate": integrity,
        "source_command_gate": source_gate,
        "metric_screen_disposition": metric_disposition,
        "scientific_disposition": scientific_disposition,
        "scientific_reason": overall_reason,
        "capture_count": len(normalized),
        "pair_count": len(pairs),
        "primary_metric": "active/off ratio of mean-removed signed lower20 code-norm RMS, each component normalized by 512",
        "primary_threshold_ratio": PRIMARY_RATIO_THRESHOLD,
        "control_rms_floor_normalized": CONTROL_RMS_FLOOR_NORMALIZED,
        "valid_ratio_count": len(valid_ratios),
        "active_higher_count": positive_count,
        "ratio_at_least_3_count": threshold_count,
        "median_ratio": float(statistics.median(valid_ratios)) if valid_ratios else None,
        "per_receiver": per_receiver,
        "pairs": pairs,
        "interpretation_boundary": (
            "This screen can support only a commanded-source-state-associated difference in the "
            "repository's signed lower-20 code-domain metric when both supplied gates pass. It does "
            "not establish independently measured RF output, RF/sample overlap, calibrated amplitude, "
            "sample rate, or generic complex-I/Q recovery."
        ),
    }
