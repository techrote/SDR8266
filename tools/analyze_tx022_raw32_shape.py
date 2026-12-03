#!/usr/bin/env python3
"""Write descriptive shape metrics for every validated TX022 RAW32 capture."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import statistics
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

import analyze_tx022_matched_receivers as tx022_analyzer  # noqa: E402
from preregister_tx021_source_attribution import _read_json, _sha256  # noqa: E402
from preregister_tx022_matched_receivers import RUN_SCHEMA  # noqa: E402
from sdr8266.rawburst import decode_raw32  # noqa: E402
from sdr8266.tx022_shape import summarize_raw32_shape  # noqa: E402


_SUMMARY_FIELDS = (
    "dc_magnitude_normalized_code",
    "mean_removed_ac_rms_normalized_code",
    "full_rms_normalized_code",
    "dc_power_fraction_of_record",
    "lag1_coherence_mean_removed",
    "lag1_coherence_including_dc",
    "phase_slope_cycles_per_sample",
)


def _summarize_group(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not rows:
        raise ValueError("cannot summarize an empty TX022 shape group")
    metrics: dict[str, Any] = {}
    for field in _SUMMARY_FIELDS:
        values = [float(row[field]) for row in rows]
        metrics[field] = {
            "median": float(statistics.median(values)),
            "minimum": min(values),
            "maximum": max(values),
        }
    peak_bins = Counter(
        row["spectrum"]["peak_fft_bin"] for row in rows
        if row["spectrum"]["peak_fft_bin"] is not None)
    near_dc = [float(row["spectrum"]["near_dc_pm2_power_fraction"])
               for row in rows
               if row["spectrum"]["near_dc_pm2_power_fraction"] is not None]
    metrics["spectrum"] = {
        "peak_fft_bin_counts": {str(key): peak_bins[key] for key in sorted(peak_bins)},
        "near_dc_pm2_power_fraction_median": (
            float(statistics.median(near_dc)) if near_dc else None),
        "near_dc_pm2_power_fraction_minimum": min(near_dc) if near_dc else None,
        "near_dc_pm2_power_fraction_maximum": max(near_dc) if near_dc else None,
    }
    return {"row_count": len(rows), "metrics": metrics}


def analyze(run_order_path: Path) -> dict[str, Any]:
    """Validate the frozen TX022 campaign, then compute descriptive shape only."""
    run_path = Path(run_order_path).resolve()
    try:
        run_path.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ValueError("TX022 run-order must be inside this repository") from exc
    run = _read_json(run_path)
    if run.get("schema") != RUN_SCHEMA:
        raise ValueError("unsupported TX022 run-order schema")

    # Reuse the campaign analyzer's full plan, row, integrity, source-state and
    # restoration validation. Its plan-pinned source stays untouched; use a
    # disposable in-repository output because that analyzer requires one.
    with tempfile.TemporaryDirectory(prefix=".tx022-shape-validation-", dir=ROOT) as temp:
        validated = tx022_analyzer.analyze(
            run_path, output_path=Path(temp) / "validated-analysis.json")
    if (validated["result"] != "PASS" or
            validated["run_execution_result"] != "PASS" or
            validated["sample_domain_disposition"] != "PASS" or
            validated["all_devices_radio_off_verified"] is not True or
            validated["restoration_validation"]["result"] != "PASS" or
            any(validated["acquisition_integrity_by_receiver"].get(alias) != "PASS" or
                validated["source_state_validation_by_receiver"].get(alias) != "PASS" or
                validated["receiver_dispositions"].get(alias) != "PASS"
                for alias in "AC")):
        raise ValueError("TX022 integrity, source-state, receiver or restoration gates are not all PASS")

    plan_path = (ROOT / run["preregistration_file"]).resolve()
    plan_path.relative_to(ROOT.resolve())
    records: list[dict[str, Any]] = []
    summaries: dict[str, dict[str, Any]] = {}
    for alias in "AC":
        receiver = validated["receivers"][alias]
        eligible = receiver["analysis_eligible_metrics"]
        if len(eligible) != 12:
            raise ValueError(f"Board {alias} does not have all 12 validated scheduled rows")
        by_condition: dict[str, list[dict[str, Any]]] = {
            "source-off": [], "arm-only": [], "bounded-active": []}
        for metric in sorted(eligible, key=lambda item: int(item["sequence"])):
            if metric.get("integrity_result") != "PASS" or metric.get("source_state_result") != "PASS":
                raise ValueError(f"sequence {metric.get('sequence')} did not pass both required gates")
            condition = metric.get("condition")
            if condition not in by_condition:
                raise ValueError(f"unsupported TX022 condition: {condition!r}")
            payload_rel = metric.get("expected_run_payload_path")
            if not isinstance(payload_rel, str):
                raise ValueError("validated TX022 metric omits its expected payload path")
            payload_path = (ROOT / payload_rel).resolve()
            try:
                payload_path.relative_to(ROOT.resolve())
            except ValueError as exc:
                raise ValueError("TX022 payload path escapes the repository") from exc
            payload = payload_path.read_bytes()
            digest = _sha256(payload_path)
            if digest != metric.get("payload_sha256"):
                raise ValueError(f"sequence {metric['sequence']} payload changed after validation")
            sample_count = int(metric["sample_count"])
            if len(payload) != sample_count * 4:
                raise ValueError(f"sequence {metric['sequence']} payload length differs from sample count")
            iq, decode = decode_raw32(payload, sample_count)
            shape = summarize_raw32_shape(iq)
            record = {
                "sequence": int(metric["sequence"]),
                "receiver_alias": alias,
                "block": int(metric["block"]),
                "condition": condition,
                "payload_file": payload_rel,
                "payload_sha256": digest,
                "payload_crc32": metric["payload_crc32"],
                "sample_count": sample_count,
                "q_rms_from_fixed_analysis": float(metric["q_rms"]),
                "integrity_result": metric["integrity_result"],
                "source_state_result": metric["source_state_result"],
                "upper_word_bits_interpretation": decode[
                    "upper_word_bits_interpretation"],
                **shape,
            }
            records.append(record)
            by_condition[condition].append(record)
        if any(len(by_condition[condition]) != 4 for condition in by_condition):
            raise ValueError(f"Board {alias} does not have four captures in each condition")
        summaries[alias] = {
            condition: _summarize_group(rows)
            for condition, rows in by_condition.items()
        }

    analysis_bytes = json.dumps(validated, indent=2, sort_keys=True, allow_nan=False) + "\n"
    implementation_files = (
        "tools/analyze_tx022_raw32_shape.py",
        "python/sdr8266/tx022_shape.py",
        "python/sdr8266/rawburst.py",
        "python/sdr8266/rawburst_offset.py",
        "tools/analyze_tx022_matched_receivers.py",
    )
    return {
        "schema": "sdr8266-tx022-raw32-shape-analysis/1",
        "result": "PASS",
        "scientific_disposition": "DESCRIPTIVE_ONLY",
        "created_from_run_order": run_path.relative_to(ROOT).as_posix(),
        "run_order_sha256": _sha256(run_path),
        "preregistration_file": plan_path.relative_to(ROOT).as_posix(),
        "preregistration_sha256": _sha256(plan_path),
        "validated_tx022_analysis_sha256": hashlib.sha256(
            analysis_bytes.encode("utf-8")).hexdigest().upper(),
        "implementation": {
            "python_version": platform.python_version(),
            "numpy_version": np.__version__,
            "source_files": [
                {"path": path, "sha256": _sha256(ROOT / path)}
                for path in implementation_files
            ],
        },
        "tx022_validation": {
            "result": "PASS",
            "acquisition_integrity_by_receiver": validated["acquisition_integrity_by_receiver"],
            "source_state_validation_by_receiver": validated["source_state_validation_by_receiver"],
            "receiver_dispositions": validated["receiver_dispositions"],
            "restoration_result": validated["restoration_validation"]["result"],
            "all_devices_radio_off_verified": validated["all_devices_radio_off_verified"],
        },
        "transform": {
            "sample_encoding": "little-endian RAW32; only documented signed 10-bit A/B lanes decoded",
            "complex_convention": "A - jB host convention; generic physical I/Q semantics unproven",
            "upper_word_bits": "bits 20..31 retained as opaque; excluded from metrics",
            "normalization": "signed 10-bit lanes divided by 512; dimensionless code-domain values",
            "sample_count_per_capture": 2048,
            "spectrum": "mean-removed complex FFT with symmetric Hann window",
            "frequency_axis": "cycles/sample only; no Hz scaling",
            "lag1_coherence_mean_removed": "normalized lag-one correlation after arithmetic-mean removal",
            "lag1_coherence_including_dc": "normalized lag-one correlation on raw decoded complex codes, with DC retained",
            "near_dc_region": "FFT bins -2 through +2; exploratory post-hoc summary, no detector threshold",
        },
        "record_count": len(records),
        "group_summaries_by_receiver_and_condition": summaries,
        "records": records,
        "interpretation_limits": [
            "Shape analysis was selected after the fixed-q transfer completed and is descriptive, not a preregistered gate.",
            "The bins -2..+2 summary is exploratory; active peak bins at +/-1 were observed before selecting this region.",
            "Cycles/sample are not calibrated frequency; the nominal sample rate and carrier are uncalibrated.",
            "This does not establish exact RF/sample overlap, RF output power, source causation, or generic complex-I/Q semantics.",
            "A high near-DC share describes these finite decoded lower-20-bit code records only.",
            "The raw word's upper 12 bits remain opaque and are not interpreted as sample extension.",
        ],
    }


def write_report(report: dict[str, Any], output_path: Path) -> Path:
    output = Path(output_path).resolve()
    try:
        output.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ValueError("shape report output must remain inside this repository") from exc
    if output.exists():
        raise FileExistsError(f"refusing to overwrite shape report: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"
    temporary = output.with_name(output.name + ".tmp")
    temporary.write_text(data, encoding="utf-8", newline="\n")
    temporary.replace(output)
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-order", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = analyze(args.run_order)
        output = write_report(report, args.output)
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "result": report["result"],
        "scientific_disposition": report["scientific_disposition"],
        "record_count": report["record_count"],
        "validated_tx022_analysis_sha256": report["validated_tx022_analysis_sha256"],
        "summary": report["group_summaries_by_receiver_and_condition"],
        "output": output.relative_to(ROOT).as_posix(),
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
