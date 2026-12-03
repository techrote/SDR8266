#!/usr/bin/env python3
"""Analyze the preregistered RAW32 mean-vector and serial-session crossover."""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

from preregister_rawburst019_bootmode import (  # noqa: E402
    SCHEMA as PLAN_SCHEMA,
    validate_schedule,
    validate_plan,
)
from sdr8266.rawburst019_bootmode_analysis import (  # noqa: E402
    decode_rawburst019,
    summarize_active_off_pair,
)
from rawburst019_bootmode_common import (  # noqa: E402
    ANALYSIS_SCHEMA,
    VERIFY_SCHEMA,
    read_json,
    sha256,
    write_checkpoint,
)
from sdr8266.rawburst_replay import read_raw32  # noqa: E402


def _equal(observed: Any, expected: Any, label: str) -> None:
    if observed != expected:
        raise ValueError(f"{label} differs: observed={observed!r}, expected={expected!r}")


def analyze(preregistration: Path, installation_checkpoint: Path,
            run_order_path: Path, restoration_checkpoint: Path,
            independent_verification: Path, output: Path) -> dict[str, Any]:
    preregistration, installation_checkpoint, run_order_path, restoration_checkpoint, independent_verification, output = (
        path.resolve() for path in (
            preregistration, installation_checkpoint, run_order_path,
            restoration_checkpoint, independent_verification, output))
    plan = read_json(preregistration)
    if plan.get("schema") != PLAN_SCHEMA:
        raise ValueError("analysis requires a frozen boot-mode preregistration")
    validate_plan(preregistration, plan)
    expected = {name: (ROOT / plan["outputs"][key]).resolve() for name, key in (
        ("installation", "installation_checkpoint"), ("run", "run_order"),
        ("restoration", "restoration_checkpoint"),
        ("verification", "independent_verification"), ("analysis", "analysis"))}
    if (installation_checkpoint != expected["installation"] or
            run_order_path != expected["run"] or
            restoration_checkpoint != expected["restoration"] or
            independent_verification != expected["verification"] or
            output != expected["analysis"]):
        raise ValueError("analysis input/output paths differ from the frozen plan")

    installation = read_json(installation_checkpoint)
    run = read_json(run_order_path)
    restoration = read_json(restoration_checkpoint)
    verification = read_json(independent_verification)
    plan_hash = sha256(preregistration)
    install_hash = sha256(installation_checkpoint)
    run_hash = sha256(run_order_path)
    restore_hash = sha256(restoration_checkpoint)
    verification_hash = sha256(independent_verification)
    if (installation.get("result") != "PASS" or
            installation.get("preregistration_sha256") != plan_hash or
            run.get("result") != "PASS" or
            run.get("preregistration_sha256") != plan_hash or
            run.get("installation_checkpoint_sha256") != install_hash or
            restoration.get("result") != "PASS" or
            restoration.get("preregistration_sha256") != plan_hash or
            restoration.get("installation_checkpoint_sha256") != install_hash or
            restoration.get("run_order_sha256") != run_hash or
            verification.get("schema") != VERIFY_SCHEMA or
            verification.get("result") != "PASS" or
            verification.get("preregistration_sha256") != plan_hash or
            verification.get("installation_checkpoint_sha256") != install_hash or
            verification.get("run_order_sha256") != run_hash or
            verification.get("restoration_checkpoint_sha256") != restore_hash):
        raise ValueError("analysis inputs are not bound by passing physical and verifier receipts")

    schedule = plan["schedule"]
    validate_schedule(schedule, plan["randomization"]["seed_hex"])
    rows = run.get("captures")
    if not isinstance(rows, list) or len(rows) != len(schedule):
        raise ValueError("run order does not contain the complete frozen capture set")

    capture_summaries: list[dict[str, Any]] = []
    payloads: dict[int, bytes] = {}
    for index, (scheduled, row) in enumerate(zip(schedule, rows), start=1):
        for key, value in scheduled.items():
            _equal(row.get(key), value, f"capture {index} {key}")
        payload_path = run_order_path.parent / row["payload_file"]
        if payload_path.parent.resolve() != run_order_path.parent.resolve() or not payload_path.is_file():
            raise ValueError(f"capture {index} payload path is outside the run or missing")
        payload = payload_path.read_bytes()
        custom = decode_rawburst019(payload, expected_sample_count=2048)
        strict_iq, strict_metadata = read_raw32(payload_path)
        strict_mean = complex(np.mean(strict_iq.astype(np.complex128)))
        custom_mean = custom["normalized_complex_arithmetic_mean"]
        mean_error = abs(strict_mean - complex(custom_mean["real"], custom_mean["imag"]))
        if mean_error > 1e-12:
            raise ValueError(f"capture {index} independent decoder mean differs by {mean_error}")
        strict_centered = strict_iq.astype(np.complex128) - strict_mean
        strict_rms = float(np.sqrt(np.mean(np.abs(strict_centered) ** 2)))
        if abs(strict_rms - custom["mean_removed_complex_rms_normalized"]) > 1e-12:
            raise ValueError(f"capture {index} independent decoder RMS differs")
        _equal(strict_metadata.get("sample_count"), 2048,
               f"capture {index} strict replay sample count")
        payloads[index] = payload
        capture_summaries.append({
            "sequence": index,
            "pair_id": scheduled["pair_id"],
            "receiver_connection_mode": scheduled["receiver_connection_mode"],
            "receiver_connection_session_id": row["receiver_connection_session_id"],
            "receiver_protocol_sequence": row["receiver_protocol_sequence"],
            "source_mode": scheduled["source_mode"],
            "payload_file": payload_path.name,
            "payload_sha256": sha256(payload_path),
            **custom,
            "strict_raw32_replay_mean_match": True,
            "strict_raw32_replay_mean_absolute_error": mean_error,
            "strict_raw32_replay_mean_removed_rms_match": True,
        })

    pair_summaries: list[dict[str, Any]] = []
    by_pair: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in capture_summaries:
        by_pair[row["pair_id"]].append(row)
    for pair_id in dict.fromkeys(row["pair_id"] for row in schedule):
        pair = by_pair[pair_id]
        if len(pair) != 2 or {row["source_mode"] for row in pair} != {
                "bounded-active", "source-off"}:
            raise ValueError(f"pair {pair_id} must have one active and one off capture")
        active_row = next(row for row in pair if row["source_mode"] == "bounded-active")
        off_row = next(row for row in pair if row["source_mode"] == "source-off")
        active_payload = payloads[active_row["sequence"]]
        off_payload = payloads[off_row["sequence"]]
        mean_comparison = summarize_active_off_pair(
            active_payload, off_payload, expected_sample_count=2048)
        mean_gate = mean_comparison["active_minus_source_off_sign"]
        rms_active = active_row["mean_removed_complex_rms_normalized"]
        rms_off = off_row["mean_removed_complex_rms_normalized"]
        pair_summaries.append({
            "pair_id": pair_id,
            "receiver_alias": "C",
            "receiver_connection_mode": active_row["receiver_connection_mode"],
            "pair_order": active_row["pair_order"],
            "active_sequence": active_row["sequence"],
            "source_off_sequence": off_row["sequence"],
            "complex_mean_magnitude_comparison": mean_comparison,
            "mean_magnitude_direction_result": (
                "PASS" if mean_gate > 0 else "FAIL" if mean_gate < 0 else "INCONCLUSIVE"),
            "legacy_mean_removed_rms_comparison": {
                "active_rms_normalized": rms_active,
                "source_off_rms_normalized": rms_off,
                "active_to_source_off_ratio": (rms_active / rms_off if rms_off else None),
                "threshold_applied": False,
            },
            "lower20_constant_record_by_source_mode": {
                "bounded-active": active_row["unique_lower20_sample_code_count"] == 1,
                "source-off": off_row["unique_lower20_sample_code_count"] == 1,
            },
        })

    pair_directions = [row["mean_magnitude_direction_result"] for row in pair_summaries]
    if all(value == "PASS" for value in pair_directions):
        mean_gate_result = "PASS"
    elif any(value == "FAIL" for value in pair_directions):
        mean_gate_result = "FAIL"
    else:
        mean_gate_result = "INCONCLUSIVE"

    by_mode: dict[str, dict[str, Any]] = {}
    for mode in ("fresh-open-per-capture", "persistent-open-session"):
        mode_rows = [row for row in capture_summaries
                     if row["receiver_connection_mode"] == mode]
        state_rows = {
            source_mode: [row for row in mode_rows if row["source_mode"] == source_mode]
            for source_mode in ("bounded-active", "source-off")
        }
        by_mode[mode] = {
            "capture_count": len(mode_rows),
            "constant_lower20_records_by_source_mode": {
                source_mode: sum(row["unique_lower20_sample_code_count"] == 1
                                 for row in source_rows)
                for source_mode, source_rows in state_rows.items()
            },
            "mean_magnitudes_by_source_mode": {
                source_mode: [{
                    "sequence": row["sequence"],
                    "pair_id": row["pair_id"],
                    "value": row["normalized_complex_arithmetic_mean_magnitude"],
                } for row in source_rows]
                for source_mode, source_rows in state_rows.items()
            },
            "distinct_lower20_code_counts_by_source_mode": {
                source_mode: [{"sequence": row["sequence"],
                               "pair_id": row["pair_id"],
                               "count": row["unique_lower20_sample_code_count"]}
                              for row in source_rows]
                for source_mode, source_rows in state_rows.items()
            },
        }
    flat_active_difference = (
        by_mode["fresh-open-per-capture"]["constant_lower20_records_by_source_mode"][
            "bounded-active"] -
        by_mode["persistent-open-session"]["constant_lower20_records_by_source_mode"][
            "bounded-active"])

    report = {
        "schema": ANALYSIS_SCHEMA,
        "analysis_result": "PASS",
        "scientific_disposition": mean_gate_result,
        "scientific_question": plan["scientific_question"],
        "claim_class": "DERIVED-RAW32-BOOTMODE-MEAN-VECTOR-AND-CONSTANT-RECORD",
        "preregistration_file": preregistration.relative_to(ROOT).as_posix(),
        "preregistration_sha256": plan_hash,
        "installation_checkpoint_file": installation_checkpoint.relative_to(ROOT).as_posix(),
        "installation_checkpoint_sha256": install_hash,
        "run_order_file": run_order_path.relative_to(ROOT).as_posix(),
        "run_order_sha256": run_hash,
        "restoration_checkpoint_file": restoration_checkpoint.relative_to(ROOT).as_posix(),
        "restoration_checkpoint_sha256": restore_hash,
        "independent_verification_file": independent_verification.relative_to(ROOT).as_posix(),
        "independent_verification_sha256": verification_hash,
        "decoder": {
            "module": "python/sdr8266/rawburst019_bootmode_analysis.py",
            "module_source_sha256": __import__(
                "hashlib").sha256((ROOT / "python/sdr8266/rawburst019_bootmode_analysis.py")
                                   .read_bytes()).hexdigest().upper(),
            "convention": "I=A/512, Q=-B/512",
            "upper_word_bits": "bits 20..31 are opaque and excluded from the sample vector",
            "strict_replay_mean_rms_independent_crosscheck": "PASS for all eight captures",
        },
        "capture_count": len(capture_summaries),
        "complex_mean_magnitude_gate": {
            "pair_rule": plan["fixed_analysis"]["complex_mean_magnitude"]["pair_rule"],
            "pair_results": [row["mean_magnitude_direction_result"] for row in pair_summaries],
            "result": mean_gate_result,
            "numeric_ratio_threshold_applied": False,
            "statistical_significance_claimed": False,
        },
        "connection_mode_manipulation_check": run.get("connection_manipulation_check"),
        "constant_record_by_connection_mode": by_mode,
        "fresh_minus_persistent_active_constant_record_count": flat_active_difference,
        "constant_record_mode_comparison": {
            "result": "DESCRIPTIVE-NO-SIGNIFICANCE",
            "threshold_or_significance_test_applied": False,
            "replicate_unit": "matched capture pair; words within a capture are not independent trials",
        },
        "pair_results": pair_summaries,
        "captures": capture_summaries,
        "interpretation_boundary": (
            "A paired increase in arithmetic complex-mean magnitude supports only a difference "
            "in finite RAW32 code statistics under the commanded source states. Flatness counts "
            "describe sample content and connection-session behavior but do not identify its cause. "
            "These metrics do not establish calibrated RF amplitude, exact RF/capture overlap, "
            "absolute carrier/sample rate, generic I/Q semantics, sensitivity, spectrum, power, "
            "compliance, or ambient-RF absence."),
    }
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--installation-checkpoint", type=Path, required=True)
    parser.add_argument("--run-order", type=Path, required=True)
    parser.add_argument("--restoration-checkpoint", type=Path, required=True)
    parser.add_argument("--independent-verification", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = analyze(
            args.preregistration, args.installation_checkpoint, args.run_order,
            args.restoration_checkpoint, args.independent_verification, args.output)
        if args.output.exists():
            raise FileExistsError("refusing to overwrite boot-mode analysis receipt")
        write_checkpoint(args.output, report)
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "analysis_result": report["analysis_result"],
        "scientific_disposition": report["scientific_disposition"],
        "mean_magnitude_pairs": report["complex_mean_magnitude_gate"]["pair_results"],
        "constant_records": {
            mode: result["constant_lower20_records_by_source_mode"]
            for mode, result in report["constant_record_by_connection_mode"].items()},
        "output": args.output.resolve().as_posix(),
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
