"""Independent fixed-window replay of the retained TX021 RAW32 captures.

This descriptive study uses the existing TX021 integrity verifier to validate
the frozen plan, run order, capture receipts, payload hashes/CRCs, source-state
receipts and restoration. Window q is then recomputed directly from the raw
bytes with a separate standard-library implementation. Windows are nested
within one scheduled capture and are never treated as independent replicates.
"""

from __future__ import annotations

import hashlib
import json
import math
import statistics
import struct
import subprocess
from pathlib import Path, PurePosixPath
from typing import Any

from sdr8266.tx021_microblocks import analyze_tx021_microblocks


WINDOW_SIZES = (32, 64, 128, 256)
SAMPLE_COUNT = 2048
CONDITIONS = ("source-off", "arm-only", "bounded-active")
DEFAULT_PLAN = Path(
    "evidence/physical/tx021-source-state-20261201/"
    "run-20261201T112958Z-AE1BF552D4F254B4/preregistration.json"
)
DEFAULT_RUN_ORDER = Path(
    "evidence/physical/tx021-source-state-20261201/"
    "run-20261201T112958Z-AE1BF552D4F254B4/run-order.json"
)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _sha256_file(path: Path) -> str:
    return _sha256(path.read_bytes())


def _repo_file(root: Path, value: str, label: str) -> Path:
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = root.joinpath(*PurePosixPath(value.replace("\\", "/")).parts)
    resolved = candidate.resolve()
    try:
        resolved.relative_to(root.resolve())
    except ValueError as exc:
        raise ValueError(f"{label} escapes the repository root") from exc
    if not resolved.is_file():
        raise ValueError(f"{label} does not exist: {value}")
    return resolved


def _signed10(code: int) -> int:
    code &= 0x3FF
    return code - 1024 if code & 0x200 else code


def window_q_values(payload: bytes, window_size: int) -> list[dict[str, float | int]]:
    """Compute signed-10 q in fixed non-overlapping windows of one RAW32 record.

    For window j, the exact sample range is [j*window_size, (j+1)*window_size).
    The upper twelve bits remain opaque. No sample-rate or time interpretation
    is applied.
    """
    if window_size not in WINDOW_SIZES:
        raise ValueError("window size must be one of 32, 64, 128 or 256 words")
    if len(payload) != SAMPLE_COUNT * 4:
        raise ValueError("payload must contain exactly 2,048 little-endian RAW32 words")

    result: list[dict[str, float | int]] = []
    word_iterator = struct.iter_unpack("<I", payload)
    q_codes: list[tuple[int, int]] = []
    for (word,) in word_iterator:
        q_codes.append((_signed10(word), _signed10(word >> 10)))

    for start in range(0, SAMPLE_COUNT, window_size):
        stop = start + window_size
        square_sum = math.fsum(
            float(a * a + b * b) for a, b in q_codes[start:stop]
        )
        q_value = math.sqrt(square_sum / window_size) / 512.0
        result.append({"start_sample": start, "stop_sample_exclusive": stop,
                       "q_rms_signed10": q_value})
    return result


def _summary(values: list[float]) -> dict[str, float | int]:
    if not values or any(not math.isfinite(value) for value in values):
        raise ValueError("cannot summarize an empty or non-finite sequence")
    return {
        "count": len(values),
        "minimum": min(values),
        "median": float(statistics.median(values)),
        "maximum": max(values),
    }


def _capture_window_summaries(captures: list[dict[str, Any]], window_size: int
                              ) -> list[dict[str, Any]]:
    summaries: list[dict[str, Any]] = []
    for capture in captures:
        windows = capture["windows_by_size"][str(window_size)]
        values = [float(item["q_rms_signed10"]) for item in windows]
        summaries.append({
            "sequence": capture["sequence"],
            "block": capture["block"],
            "receiver_alias": capture["receiver_alias"],
            "condition": capture["condition"],
            "window_count_nested": len(windows),
            "window_q_median": float(statistics.median(values)),
            "window_q_minimum": min(values),
            "window_q_maximum": max(values),
            "window_q_population_standard_deviation": float(statistics.pstdev(values)),
        })
    return summaries


def _condition_and_contrast_summaries(captures: list[dict[str, Any]]) -> tuple[
        list[dict[str, Any]], list[dict[str, Any]]]:
    condition_summaries: list[dict[str, Any]] = []
    contrast_summaries: list[dict[str, Any]] = []
    receiver_aliases = sorted({str(row["receiver_alias"]) for row in captures})

    for receiver_alias in receiver_aliases:
        receiver_captures = [row for row in captures
                             if row["receiver_alias"] == receiver_alias]
        for window_size in WINDOW_SIZES:
            by_condition: dict[str, list[dict[str, Any]]] = {}
            for condition in CONDITIONS:
                selected = [row for row in receiver_captures
                            if row["condition"] == condition]
                summaries = _capture_window_summaries(selected, window_size)
                if len(summaries) != 6:
                    raise ValueError(
                        f"{receiver_alias} {condition} requires six complete captures"
                    )
                by_condition[condition] = summaries
                capture_medians = [float(row["window_q_median"])
                                   for row in summaries]
                nested_min = min(float(row["window_q_minimum"]) for row in summaries)
                nested_max = max(float(row["window_q_maximum"]) for row in summaries)
                condition_summaries.append({
                    "receiver_alias": receiver_alias,
                    "condition": condition,
                    "window_size_samples": window_size,
                    "capture_count_independent": len(summaries),
                    "nested_window_count_descriptive": sum(
                        int(row["window_count_nested"]) for row in summaries
                    ),
                    "capture_level_window_median_q": _summary(capture_medians),
                    "capture_level_rows": summaries,
                    "nested_window_q_envelope": {
                        "minimum": nested_min,
                        "maximum": nested_max,
                        "independence_claim": False,
                    },
                    "interpretation": (
                        "capture is the independent unit; nested windows are descriptive"
                    ),
                })

            medians_by_condition = {
                condition: {
                    int(row["block"]): float(row["window_q_median"])
                    for row in rows
                }
                for condition, rows in by_condition.items()
            }
            active_medians = [float(row["window_q_median"])
                              for row in by_condition["bounded-active"]]
            active_nested_min = min(float(row["window_q_minimum"])
                                    for row in by_condition["bounded-active"])
            active_nested_max = max(float(row["window_q_maximum"])
                                    for row in by_condition["bounded-active"])
            for control in ("source-off", "arm-only"):
                control_medians = [float(row["window_q_median"])
                                   for row in by_condition[control]]
                active_minimum = min(active_medians)
                control_maximum = max(control_medians)
                control_nested_min = min(float(row["window_q_minimum"])
                                         for row in by_condition[control])
                control_nested_max = max(float(row["window_q_maximum"])
                                         for row in by_condition[control])
                block_rows = []
                for block in range(1, 7):
                    difference = (
                        medians_by_condition["bounded-active"][block]
                        - medians_by_condition[control][block]
                    )
                    block_rows.append({
                        "block": block,
                        "bounded_active_minus_control_capture_median_q": difference,
                        "positive": difference > 0.0,
                    })
                differences = [float(row[
                    "bounded_active_minus_control_capture_median_q"
                ]) for row in block_rows]
                contrast_summaries.append({
                    "receiver_alias": receiver_alias,
                    "window_size_samples": window_size,
                    "contrast": f"bounded-active minus {control}",
                    "matched_blocks": block_rows,
                    "block_contrast_summary_q": _summary(differences),
                    "positive_blocks": sum(row["positive"] for row in block_rows),
                    "capture_median_envelopes_overlap": not (
                        active_minimum > control_maximum
                        or max(active_medians) < min(control_medians)
                    ),
                    "active_minimum_minus_control_maximum_q": (
                        active_minimum - control_maximum
                    ),
                    "nested_window_envelopes_overlap": not (
                        active_nested_min > control_nested_max
                        or active_nested_max < control_nested_min
                    ),
                    "descriptive_only": True,
                })
    return condition_summaries, contrast_summaries


def _git_context(root: Path) -> dict[str, Any]:
    try:
        head = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=root, check=True,
            capture_output=True, text=True,
        ).stdout.strip()
        status = subprocess.run(
            ["git", "status", "--porcelain"], cwd=root, check=True,
            capture_output=True, text=True,
        ).stdout.splitlines()
    except (OSError, subprocess.CalledProcessError):
        return {"head": None, "working_tree_dirty": None}
    return {"head": head, "working_tree_dirty": bool(status)}


def analyze_tx021_fixed_window_study(
    *, repo_root: str | Path,
    plan_path: str | Path = DEFAULT_PLAN,
    run_order_path: str | Path = DEFAULT_RUN_ORDER,
) -> dict[str, Any]:
    """Integrity-check TX021 then independently replay fixed RAW32 windows."""
    root = Path(repo_root).resolve()
    plan_file = _repo_file(root, str(plan_path), "TX021 preregistration")
    run_file = _repo_file(root, str(run_order_path), "TX021 run-order receipt")
    validated = analyze_tx021_microblocks(
        plan_file, run_file, repo_root=root,
    )
    if validated.get("integrity_result") != "PASS":
        raise ValueError("existing TX021 integrity validation did not pass")
    run_receipt = json.loads(run_file.read_text(encoding="utf-8"))
    run_rows = run_receipt.get("captures")
    if not isinstance(run_rows, list):
        raise ValueError("verified TX021 run order has no capture rows")
    run_by_sequence = {int(row["sequence"]): row for row in run_rows}

    captures: list[dict[str, Any]] = []
    for row in validated["captures"]:
        payload_path = _repo_file(root, row["payload_path"], "TX021 RAW32 payload")
        payload = payload_path.read_bytes()
        payload_sha = _sha256(payload)
        if payload_sha != row["payload_sha256"]:
            raise ValueError("TX021 payload changed after the integrity replay")
        windows_by_size: dict[str, list[dict[str, float | int]]] = {}
        max_reference_difference = 0.0
        for window_size in WINDOW_SIZES:
            observed = window_q_values(payload, window_size)
            reference = next(
                summary for summary in row["window_summaries"]
                if summary["window_size_samples"] == window_size
            )["window_q_rms_signed10"]
            if len(reference) != len(observed):
                raise ValueError("existing q reference window count differs")
            for calculated, expected in zip(observed, reference):
                difference = abs(float(calculated["q_rms_signed10"]) - float(expected))
                max_reference_difference = max(max_reference_difference, difference)
                if not math.isclose(float(calculated["q_rms_signed10"]), float(expected),
                                    rel_tol=2e-14, abs_tol=1e-15):
                    raise ValueError("independent window q differs from existing reference")
            windows_by_size[str(window_size)] = observed
        captures.append({
            "sequence": int(row["sequence"]),
            "block": int(row["block"]),
            "receiver_alias": str(run_by_sequence[int(row["sequence"])]
                                  ["receiver_alias"]),
            "condition": str(row["condition"]),
            "payload_path": row["payload_path"],
            "payload_sha256": payload_sha,
            "sidecar_path": row["sidecar_path"],
            "sidecar_sha256": row["sidecar_sha256"],
            "full_record_q_from_integrity_reference": float(
                row["full_record_q_rms_signed10"]
            ),
            "independent_window_q_max_abs_difference_from_reference": (
                max_reference_difference
            ),
            "windows_by_size": windows_by_size,
        })

    condition_summaries, contrast_summaries = _condition_and_contrast_summaries(captures)
    candidate_evidence = []
    for window_size in WINDOW_SIZES:
        relevant = [row for row in contrast_summaries
                    if row["window_size_samples"] == window_size]
        candidate_evidence.append({
            "window_size_samples": window_size,
            "both_control_capture_median_envelopes_disjoint": all(
                not row["capture_median_envelopes_overlap"] for row in relevant
            ),
            "both_control_nested_window_envelopes_disjoint": all(
                not row["nested_window_envelopes_overlap"] for row in relevant
            ),
            "positive_block_contrasts_by_control": {
                row["contrast"].split(" minus ", 1)[1]: row["positive_blocks"]
                for row in relevant
            },
        })
    for capture in captures:
        del capture["windows_by_size"]

    original_analysis = validated["source_original_analysis"]
    analysis_file = _repo_file(root, original_analysis["path"], "TX021 analysis")
    source_paths = (
        Path(__file__).resolve(),
        root / "tools/analyze_tx021_fixed_window_study.py",
        root / "tests/test_tx021_fixed_window_study.py",
        root / "python/sdr8266/tx021_microblocks.py",
        root / "python/sdr8266/tx021_reference.py",
    )
    source_files = []
    for path in source_paths:
        if not path.is_file():
            raise ValueError(f"required source file is missing: {path}")
        source_files.append({
            "path": path.resolve().relative_to(root).as_posix(),
            "sha256": _sha256_file(path),
        })

    input_files = [{
        "role": "frozen_preregistration",
        "path": plan_file.relative_to(root).as_posix(),
        "sha256": _sha256_file(plan_file),
    }, {
        "role": "completed_run_order",
        "path": run_file.relative_to(root).as_posix(),
        "sha256": _sha256_file(run_file),
    }, {
        "role": "original_TX021_analysis",
        "path": analysis_file.relative_to(root).as_posix(),
        "sha256": _sha256_file(analysis_file),
    }]
    for capture in captures:
        input_files.extend(({
            "role": "raw32_payload",
            "path": capture["payload_path"],
            "sha256": capture["payload_sha256"],
        }, {
            "role": "capture_sidecar",
            "path": capture["sidecar_path"],
            "sha256": capture["sidecar_sha256"],
        }))

    return {
        "schema": "sdr8266-tx021-fixed-window-study/1",
        "result": "PASS",
        "claim_class": "OFFLINE-DERIVED",
        "disposition": "DESCRIPTIVE_ONLY",
        "git_context": _git_context(root),
        "question": (
            "How does the retained Board C TX021 signed-10 code-domain q vary "
            "within fixed 32, 64, 128 and 256-word windows of complete captures?"
        ),
        "input_validation": {
            "result": "PASS",
            "method": (
                "existing TX021 microblock validator checks frozen schedule, "
                "run-order, payload and sidecar hashes/CRC, firmware profile, "
                "source-state receipts, acquisition integrity and restoration"
            ),
            "independent_window_replay": "standard-library struct.iter_unpack('<I'), explicit signed-10 extraction, math.fsum",
            "receiver_aliases": sorted({row["receiver_alias"] for row in captures}),
            "capture_count": len(captures),
            "capture_counts_by_condition": {
                condition: sum(row["condition"] == condition for row in captures)
                for condition in CONDITIONS
            },
            "source_hashes": source_files,
            "input_hashes": input_files,
            "existing_integrity_report": {
                "path": "evidence/derived/raw32-microblocks-tx021-20261201.json",
                "sha256": _sha256_file(
                    root / "evidence/derived/raw32-microblocks-tx021-20261201.json"
                ),
                "role": "independent cross-check for the new direct window replay",
            },
        },
        "metric": {
            "name": "signed-10 code-domain q RMS",
            "formula": "sqrt(mean((A/512)^2 + (B/512)^2))",
            "a_code": "signed low 10 bits of each little-endian RAW32 word",
            "b_code": "signed bits 10..19 of each little-endian RAW32 word",
            "upper_word_bits": "bits 20..31 ignored and remain opaque",
            "window_sizes_samples": list(WINDOW_SIZES),
            "window_alignment": "sample 0 origin; fixed, contiguous, non-overlapping; no remainder",
            "window_sample_range_formula": "window j uses [j*window_size, (j+1)*window_size)",
            "sample_rate": "not used to infer time; supplied sample rate is not calibrated",
            "fixed_q_threshold": "not applied",
            "window_fit_or_classifier": "none",
            "symbol_or_chip_recovery": "not attempted",
        },
        "independence": {
            "independent_unit": "one complete scheduled capture",
            "nested_observations": "window q values are nested within each capture",
            "window_independence_claim": False,
            "receiver_pooling": "none",
            "condition_pooling": "none",
        },
        "captures": captures,
        "condition_summaries": condition_summaries,
        "matched_block_contrasts": contrast_summaries,
        "candidate_window_assessment": {
            "candidate_window_size_samples": 64,
            "descriptive_evidence_by_size": candidate_evidence,
            "candidate_rationale": (
                "descriptive capture-median and nested-window envelopes remain "
                "separated for all tested sizes; 64 words is compatible with "
                "the already smoke-tested BANK32 row width and existing 31x64 "
                "compile-only SRAM layout candidate"
            ),
            "interpretation": (
                "This is a bank-size lead for preregistration, not evidence of "
                "physical time resolution or long-code recovery. The next "
                "31-chip experiment still needs its own fixed controls and "
                "held-out code-recovery gate."
            ),
        },
        "limitations": [
            "TX021 contains six complete Board C captures per condition from one session.",
            "Windows are nested within captures; counts of windows do not increase independent n.",
            "The three conditions are source-off, PHY-prepared ARM-only gate-off, and bounded-active; ARM-only is not verified RF silence.",
            "q is an uncalibrated signed-10 code-domain magnitude, not RF voltage or power.",
            "The q=0.16 whole-record threshold was not applied to these subwindows.",
            "No sample clock, window-to-time map, source/RF edge alignment, ASK symbol recovery, carrier calibration, or spectrum is inferred.",
            "Observed separation under a 30 ms bounded tone does not prove recovery of the 31-chip long-code pilot.",
        ],
    }
