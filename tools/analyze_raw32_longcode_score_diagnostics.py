#!/usr/bin/env python3
"""Produce bounded, descriptive diagnostics for a verified BANK32 pilot replay.

This tool is post-hoc and does not tune or replace the frozen long-code score
gate. It independently decodes the RAW32 signed-10 lanes, recomputes normalized
row magnitudes, reports code-level contrast, and checks only the fixed integer
row-lag set -2..+2 as a timing sensitivity description.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import struct
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SCHEMA = "sdr8266-raw32-longcode-score-diagnostics/1"
CODE_BITS = "1000110111010100001001011001111"
ROWS = 32
SAMPLES_PER_ROW = 64
PAYLOAD_BYTES = ROWS * SAMPLES_PER_ROW * 4
METADATA_BYTES = ROWS * 20
LAGS = (-2, -1, 0, 1, 2)
THRESHOLD = 0.80
RECEIVERS = ("A", "C")
CONDITIONS = ("source-off", "arm-only", "bounded-active")


class DiagnosticError(ValueError):
    """Raised when the descriptive report inputs do not bind to the frozen run."""


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _json(path: Path, label: str) -> dict[str, Any]:
    def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, item in pairs:
            if key in result:
                raise DiagnosticError(f"{label} contains duplicate JSON key {key!r}")
            result[key] = item
        return result

    value = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    if not isinstance(value, dict):
        raise DiagnosticError(f"{label} must contain a JSON object")
    return value


def _signed10(value: int) -> int:
    lane = value & 0x3FF
    return lane - 0x400 if lane & 0x200 else lane


def decode_q_rows(payload: bytes) -> list[float]:
    """Return per-row signed-10 I/Q RMS magnitudes, normalized by 512 codes."""
    if len(payload) != PAYLOAD_BYTES:
        raise DiagnosticError(f"RAW32 payload length {len(payload)} != {PAYLOAD_BYTES}")
    q_rows: list[float] = []
    for row in range(ROWS):
        sum_squares = 0
        base = row * SAMPLES_PER_ROW * 4
        for sample in range(SAMPLES_PER_ROW):
            word = struct.unpack_from("<I", payload, base + sample * 4)[0]
            i_value = _signed10(word)
            q_value = _signed10(word >> 10)
            sum_squares += i_value * i_value + q_value * q_value
        q_rows.append(math.sqrt(sum_squares / SAMPLES_PER_ROW) / 512.0)
    return q_rows


def _pearson(left: list[float], right: list[float]) -> float | None:
    if len(left) != len(right) or len(left) < 2:
        raise DiagnosticError("Pearson inputs must have equal length >= 2")
    left_mean = statistics.fmean(left)
    right_mean = statistics.fmean(right)
    left_centered = [value - left_mean for value in left]
    right_centered = [value - right_mean for value in right]
    left_ss = math.fsum(value * value for value in left_centered)
    right_ss = math.fsum(value * value for value in right_centered)
    if left_ss == 0.0 or right_ss == 0.0:
        return None
    covariance = math.fsum(a * b for a, b in zip(left_centered, right_centered))
    return covariance / math.sqrt(left_ss * right_ss)


def _code_contrast(q_rows: list[float]) -> dict[str, float | None]:
    scored = q_rows[:31]
    ones = [q for q, bit in zip(scored, CODE_BITS) if bit == "1"]
    zeros = [q for q, bit in zip(scored, CODE_BITS) if bit == "0"]
    mean_ones = statistics.fmean(ones)
    mean_zeros = statistics.fmean(zeros)
    mean_all = statistics.fmean(scored)
    difference = mean_ones - mean_zeros
    normalized = difference / mean_all if mean_all else None
    return {
        "mean_q_code_1": mean_ones,
        "mean_q_code_0": mean_zeros,
        "difference_q_1_minus_0": difference,
        "normalized_difference": normalized,
        "mean_q_rows_0_30": mean_all,
    }


def _fixed_and_lag_scores(q_rows: list[float]) -> dict[str, Any]:
    scored = q_rows[:31]
    code = [1.0 if bit == "1" else 0.0 for bit in CODE_BITS]
    fixed = _pearson(scored, code)
    lag_scores: list[dict[str, Any]] = []
    for lag in LAGS:
        indices = [index for index in range(31) if 0 <= index + lag < 31]
        observed = [scored[index + lag] for index in indices]
        expected = [code[index] for index in indices]
        correlation = _pearson(observed, expected)
        lag_scores.append({"row_lag": lag, "rows_compared": len(indices),
                           "signed_correlation": correlation,
                           "absolute_correlation": (None if correlation is None else abs(correlation))})
    return {
        "fixed_zero_lag_signed_correlation": fixed,
        "fixed_zero_lag_absolute_correlation": None if fixed is None else abs(fixed),
        "bounded_lag_diagnostic_only": lag_scores,
        "bounded_lag_set": list(LAGS),
    }


def _read_capture(run_dir: Path, bank: dict[str, Any]) -> tuple[bytes, bytes]:
    artifacts = bank.get("artifacts")
    if not isinstance(artifacts, dict):
        raise DiagnosticError(f"{bank.get('capture_id')} has no artifact manifest")
    outputs: list[bytes] = []
    for key, filename_field, expected_bytes in (
        ("payload", "payload_file", PAYLOAD_BYTES),
        ("metadata", "metadata_file", METADATA_BYTES),
    ):
        record = artifacts.get(key)
        if not isinstance(record, dict):
            raise DiagnosticError(f"{bank.get('capture_id')} has no {key} manifest")
        filename = bank.get(filename_field)
        if (not isinstance(filename, str) or Path(filename).name != filename or
                filename in {".", ".."} or record.get("file") != filename):
            raise DiagnosticError(f"{bank.get('capture_id')} has unsafe {key} filename")
        path = (run_dir / filename).resolve()
        if path.parent != run_dir.resolve():
            raise DiagnosticError(f"{bank.get('capture_id')} {key} escapes run directory")
        data = path.read_bytes()
        if (len(data) != expected_bytes or record.get("bytes") != len(data) or
                record.get("sha256") != _sha(data)):
            raise DiagnosticError(f"{bank.get('capture_id')} {key} length/hash mismatch")
        outputs.append(data)
    return outputs[0], outputs[1]


def analyze_campaign(plan_path: Path, run_path: Path, analysis_path: Path,
                     replay_path: Path) -> dict[str, Any]:
    plan = _json(plan_path, "plan")
    run = _json(run_path, "run")
    analysis = _json(analysis_path, "analysis")
    replay = _json(replay_path, "score replay")
    run_dir = run_path.resolve().parent

    if plan.get("schema") != "sdr8266-raw32-longcode-pilot-preregistration/1":
        raise DiagnosticError("plan is not the frozen BANK32 long-code pilot")
    if (run.get("schema") != "sdr8266-raw32-longcode-pilot-run/1" or
            analysis.get("schema") != "sdr8266-raw32-longcode-pilot-campaign-analysis/1"):
        raise DiagnosticError("run or analysis schema is not the expected pilot version")
    if replay.get("schema") != "sdr8266-raw32-longcode-pilot-score-replay/2" or replay.get("verifier_result") != "PASS":
        raise DiagnosticError("a passing independent v2 score replay is required")
    if plan.get("result") != "NOT-RUN" or plan.get("schedule") != run.get("schedule"):
        raise DiagnosticError("run schedule differs from the frozen plan")
    if plan.get("source_profile", {}).get("code_bits") != CODE_BITS:
        raise DiagnosticError("plan code differs from the fixed diagnostic code")
    if plan.get("analysis", {}).get("threshold") != THRESHOLD:
        raise DiagnosticError("frozen 0.80 threshold does not match diagnostic input")
    if (replay.get("campaign_result") != analysis.get("result") or
            replay.get("scientific_score_gate") != analysis.get("scientific_score_gate") or
            replay.get("captures_replayed") != 24):
        raise DiagnosticError("score replay does not describe this complete campaign")

    plan_sha = _sha(plan_path.read_bytes())
    run_sha = _sha(run_path.read_bytes())
    analysis_sha = _sha(analysis_path.read_bytes())
    if (replay.get("plan_sha256") != plan_sha or replay.get("run_sha256") != run_sha or
            replay.get("analysis_sha256") != analysis_sha):
        raise DiagnosticError("v2 score replay hashes do not bind to the supplied inputs")

    replay_by_id = {row.get("capture_id"): row for row in replay.get("capture_scores", [])
                    if isinstance(row, dict)}
    analysis_by_id = {row.get("capture_id"): row for row in analysis.get("per_capture", [])
                       if isinstance(row, dict)}
    expected_schedule = plan.get("schedule", [])
    run_banks = run.get("banks", [])
    if (len(run_banks) != 24 or len(replay_by_id) != 24 or len(analysis_by_id) != 24 or
            [row.get("capture_id") for row in run_banks] !=
            [row.get("capture_id") for row in expected_schedule]):
        raise DiagnosticError("all 24 run, replay, and production-analysis records are required")

    capture_diagnostics: list[dict[str, Any]] = []
    for bank, expected_schedule_row in zip(run_banks, expected_schedule):
        capture_id = bank.get("capture_id")
        if capture_id not in replay_by_id or capture_id not in analysis_by_id:
            raise DiagnosticError(f"{capture_id} is absent from replay or production analysis")
        payload, metadata = _read_capture(run_dir, bank)
        q_rows = decode_q_rows(payload)
        fixed = _fixed_and_lag_scores(q_rows)
        contrast = _code_contrast(q_rows)
        if bank.get("condition") != "bounded-active":
            # The code is not transmitted in controls, and the denominator can
            # be near zero. Keep raw code-class differences for description,
            # but do not publish a misleading normalized ratio there.
            contrast["normalized_difference"] = None
        replay_row = replay_by_id[capture_id]
        production_row = analysis_by_id[capture_id]
        for field in ("sequence", "block", "receiver_alias", "condition", "row_mapping"):
            expected = expected_schedule_row.get(field)
            if bank.get(field) != expected or production_row.get(field) != expected:
                raise DiagnosticError(f"{capture_id} {field} differs from frozen schedule")
        for field in ("receiver_alias", "condition"):
            if replay_row.get(field) != expected_schedule_row.get(field):
                raise DiagnosticError(f"{capture_id} replay {field} differs from frozen schedule")
        if replay_row.get("payload_sha256") != _sha(payload):
            raise DiagnosticError(f"{capture_id} payload differs from independent replay")
        if replay_row.get("metadata_sha256") != _sha(metadata):
            raise DiagnosticError(f"{capture_id} metadata differs from independent replay")
        for field, actual in (("signed_correlation", fixed["fixed_zero_lag_signed_correlation"]),
                              ("absolute_correlation", fixed["fixed_zero_lag_absolute_correlation"])):
            expected = production_row.get(field)
            if (actual is None) != (expected is None) or (
                    actual is not None and not math.isclose(actual, float(expected),
                                                            rel_tol=1e-12, abs_tol=1e-12)):
                raise DiagnosticError(f"{capture_id} {field} differs from the frozen score replay")
        if fixed["fixed_zero_lag_absolute_correlation"] != replay_row.get("absolute_correlation"):
            expected = replay_row.get("absolute_correlation")
            actual = fixed["fixed_zero_lag_absolute_correlation"]
            if (actual is None) != (expected is None) or (actual is not None and
                    not math.isclose(actual, float(expected), rel_tol=1e-12, abs_tol=1e-12)):
                raise DiagnosticError(f"{capture_id} diagnostic score differs from v2 replay")
        capture_diagnostics.append({
            "sequence": bank.get("sequence"),
            "capture_id": capture_id,
            "block": bank.get("block"),
            "receiver_alias": bank.get("receiver_alias"),
            "condition": bank.get("condition"),
            "payload_sha256": _sha(payload),
            "metadata_sha256": _sha(metadata),
            **contrast,
            **fixed,
        })

    receiver_summaries: dict[str, Any] = {}
    for receiver in RECEIVERS:
        rows = [row for row in capture_diagnostics if row["receiver_alias"] == receiver]
        by_condition: dict[str, Any] = {}
        for condition in CONDITIONS:
            selected = [row for row in rows if row["condition"] == condition]
            normalized = [row["normalized_difference"] for row in selected
                          if row["normalized_difference"] is not None]
            by_condition[condition] = {
                "capture_count": len(selected),
                "mean_q_rows_0_30": statistics.fmean(row["mean_q_rows_0_30"] for row in selected),
                "mean_q_code_1": statistics.fmean(row["mean_q_code_1"] for row in selected),
                "mean_q_code_0": statistics.fmean(row["mean_q_code_0"] for row in selected),
                "mean_difference_q_1_minus_0": statistics.fmean(
                    row["difference_q_1_minus_0"] for row in selected),
                "mean_normalized_difference_active_only": (
                    statistics.fmean(normalized)
                    if condition == "bounded-active" and normalized else None),
                "fixed_gate_hits": sum(
                    row["fixed_zero_lag_absolute_correlation"] is not None and
                    row["fixed_zero_lag_absolute_correlation"] >= THRESHOLD for row in selected),
            }
        receiver_summaries[receiver] = {
            "captures": len(rows),
            "conditions": by_condition,
            "active_fixed_scores": [
                {"capture_id": row["capture_id"],
                 "absolute_correlation": row["fixed_zero_lag_absolute_correlation"],
                 "lag_scores": row["bounded_lag_diagnostic_only"]}
                for row in rows if row["condition"] == "bounded-active"
            ],
        }

    return {
        "schema": SCHEMA,
        "result": "PASS",
        "disposition": "DESCRIPTIVE-ONLY",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "purpose": "Describe receiver-specific q contrast and bounded row-lag sensitivity after the frozen pilot; do not change or promote its scientific gate.",
        "inputs": {
            "plan_sha256": plan_sha,
            "run_sha256": run_sha,
            "analysis_sha256": analysis_sha,
            "score_replay_v2_sha256": _sha(replay_path.read_bytes()),
            "verifier_source_sha256": replay.get("verifier_source_sha256"),
            "diagnostic_analyzer_source_sha256": _sha(Path(__file__).read_bytes()),
        },
        "scientific_disposition_preserved": {
            "campaign_result": analysis.get("result"),
            "scientific_score_gate": analysis.get("scientific_score_gate"),
            "source_association": analysis.get("source_association"),
            "frozen_threshold": THRESHOLD,
            "threshold_or_classification_changed": False,
        },
        "measurement_definition": {
            "q_rows": "sqrt(mean(I_signed10^2 + Q_signed10^2)) / 512, computed independently per 64-word row",
            "normalized_code_contrast": "(mean q where fixed chip=1 - mean q where fixed chip=0) / mean q over rows 0..30",
            "normalized_code_contrast_reporting": "bounded-active captures only; controls omit the ratio because the pattern was not transmitted and the low mean-q denominator can exaggerate noise",
            "row_lag_diagnostic": "Pearson correlation between q[row + lag] and fixed chip[row], scored rows clipped to valid indices for each lag",
            "lags": list(LAGS),
            "primary_fixed_score_alignment_search": False,
            "interpretation": "normalized sample-code statistics only; not RF power, RF timing, sample rate, sensitivity, or a validated alternative detector",
        },
        "receiver_summaries": receiver_summaries,
        "per_capture": capture_diagnostics,
        "limits": [
            "Post-hoc diagnostics are hypothesis-generating and use the same finite campaign captures.",
            "Bounded row-lag scores are not a replacement detector and do not alter the zero-lag 0.80 gate.",
            "No shared RF/sample clock or calibrated RF output was measured.",
            "This report does not independently validate source acknowledgments or restoration.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--analysis", type=Path, required=True)
    parser.add_argument("--score-replay-v2", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        report = analyze_campaign(args.plan, args.run, args.analysis,
                                  args.score_replay_v2)
        encoded = json.dumps(report, indent=2, sort_keys=True) + "\n"
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(encoded, encoding="utf-8", newline="\n")
        else:
            print(encoded, end="")
        return 0
    except (OSError, UnicodeError, json.JSONDecodeError, DiagnosticError,
            statistics.StatisticsError, ValueError, struct.error) as exc:
        error = {"schema": SCHEMA, "result": "FAIL", "disposition": "UNVERIFIED",
                 "errors": [{"type": type(exc).__name__, "error": str(exc)}]}
        print(json.dumps(error, indent=2, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
