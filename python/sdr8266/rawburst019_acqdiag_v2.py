"""Scientific summaries for the matched Board A/C RAW32 0.1.9 screen.

This v2 analysis keeps receiver outcomes separate. It reports only a small
code-domain active/off RMS screen; it does not claim calibrated RF attribution,
absolute sample timing, or generic complex-I/Q semantics.
"""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Any, Iterable

import numpy as np

EXPECTED_SAMPLE_COUNT = 2048
CONTROL_RMS_FLOOR = 0.001
MIN_ACTIVE_TO_OFF_RMS_RATIO = 3.0
EXPECTED_PAIRS = {
    "A-P1": "A",
    "A-P2": "A",
    "C-P1": "C",
    "C-P2": "C",
}


def capture_metrics(samples: Iterable[complex]) -> dict[str, Any]:
    """Return descriptive normalized-code statistics for one strict RAW32 replay."""
    values = np.asarray(list(samples), dtype=np.complex128)
    if (values.ndim != 1 or values.size != EXPECTED_SAMPLE_COUNT or
            not np.all(np.isfinite(values.real)) or
            not np.all(np.isfinite(values.imag))):
        raise ValueError("v2 diagnostic requires 2048 finite complex samples")

    mean = complex(np.mean(values))
    centered = values - mean
    rms = float(np.sqrt(np.mean(np.abs(centered) ** 2)))
    if not math.isfinite(rms):
        raise ValueError("non-finite normalized code-domain RMS")
    return {
        "sample_count": EXPECTED_SAMPLE_COUNT,
        "normalized_complex_mean": {"real": float(mean.real), "imag": float(mean.imag)},
        "mean_removed_rms_normalized_code_units": rms,
        "low_ac_content_at_control_floor": rms <= CONTROL_RMS_FLOOR,
    }


def _pair_result(pair_id: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    if len(rows) != 2 or {row.get("source_mode") for row in rows} != {
            "bounded-active", "source-off"}:
        raise ValueError(f"{pair_id} must have one active and one source-off row")
    if len({row.get("receiver_alias") for row in rows}) != 1:
        raise ValueError(f"{pair_id} mixes receiver identities")
    receiver = rows[0]["receiver_alias"]
    if EXPECTED_PAIRS.get(pair_id) != receiver:
        raise ValueError(f"{pair_id} does not belong to its registered receiver")

    active = next(row for row in rows if row["source_mode"] == "bounded-active")
    off = next(row for row in rows if row["source_mode"] == "source-off")
    active_rms = active["metrics"]["mean_removed_rms_normalized_code_units"]
    off_rms = off["metrics"]["mean_removed_rms_normalized_code_units"]
    if not all(math.isfinite(value) and value >= 0.0 for value in (active_rms, off_rms)):
        raise ValueError(f"{pair_id} contains an invalid RMS value")

    if off_rms <= CONTROL_RMS_FLOOR:
        ratio, result = None, "INCONCLUSIVE"
    else:
        ratio = active_rms / off_rms
        result = "PASS" if ratio >= MIN_ACTIVE_TO_OFF_RMS_RATIO else "FAIL"
    return {
        "pair_id": pair_id,
        "receiver_alias": receiver,
        "active_rms_normalized_code_units": active_rms,
        "source_off_rms_normalized_code_units": off_rms,
        "control_rms_floor_normalized_code_units": CONTROL_RMS_FLOOR,
        "active_to_off_rms_ratio": ratio,
        "minimum_ratio": MIN_ACTIVE_TO_OFF_RMS_RATIO,
        "result": result,
        "scope": "paired commanded-source-state code-domain AC RMS screen",
    }


def analyze_pair_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Evaluate four preregistered pairs without pooling across receivers."""
    if len(rows) != 8:
        raise ValueError("v2 acquisition diagnostic requires exactly eight capture rows")
    by_pair: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        if row.get("receiver_alias") not in {"A", "C"}:
            raise ValueError("v2 scientific screen accepts only Board A and C receivers")
        mode = row.get("source_mode")
        if mode not in {"bounded-active", "source-off"}:
            raise ValueError("source_mode must be bounded-active or source-off")
        by_pair[row.get("pair_id")].append(row)
    if set(by_pair) != set(EXPECTED_PAIRS):
        raise ValueError("v2 scientific screen requires exactly A-P1/A-P2/C-P1/C-P2")

    pairs = [_pair_result(pair_id, by_pair[pair_id])
             for pair_id in ("A-P1", "C-P1", "C-P2", "A-P2")]
    by_receiver = {
        alias: [row for row in pairs if row["receiver_alias"] == alias]
        for alias in ("A", "C")
    }
    if any(len(pair_rows) != 2 for pair_rows in by_receiver.values()):
        raise ValueError("each receiver must retain exactly two pair outcomes")

    receiver_results: dict[str, dict[str, Any]] = {}
    for alias, pair_rows in by_receiver.items():
        results = [row["result"] for row in pair_rows]
        if "FAIL" in results:
            disposition = "FAIL"
        elif "INCONCLUSIVE" in results:
            disposition = "INCONCLUSIVE"
        else:
            disposition = "PASS"
        receiver_results[alias] = {
            "receiver_alias": alias,
            "pair_count": len(pair_rows),
            "pair_results": pair_rows,
            "result": disposition,
        }

    results = [row["result"] for row in receiver_results.values()]
    if "FAIL" in results:
        overall = "FAIL"
    elif "INCONCLUSIVE" in results:
        overall = "INCONCLUSIVE"
    else:
        overall = "PASS"
    return {
        "schema": "sdr8266-rawburst019-acqdiag-v2-analysis/1",
        "analysis_result": "PASS",
        "scientific_disposition": overall,
        "gates": {
            "acquisition_integrity": "REQUIRES_RUN_RECEIPT_VALIDATION",
            "source_state": "REQUIRES_RUN_RECEIPT_VALIDATION",
            "per_receiver_code_domain_screen": overall,
            "overall_replication": overall,
        },
        "receiver_results": receiver_results,
        "pair_results": pairs,
        "no_cross_receiver_averaging": True,
        "interpretation_boundary": (
            "PASS supports only paired code-domain RMS response on both registered receivers; "
            "it does not establish RF detection/output, absolute frequency or sample rate, "
            "exact RF/capture overlap, or generic complex-I/Q semantics."
        ),
    }
