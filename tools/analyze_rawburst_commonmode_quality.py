#!/usr/bin/env python3
"""Reanalyse cross-common-mode rawburst records with lag and short-FFT diagnostics."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst_offset import _load_capture
from sdr8266.rawburst_quality import DEFAULT_LAGS, summarize_short_record, synthetic_amplitude_controls


def _resolve(value: str | Path) -> Path:
    path = Path(value)
    return path.resolve() if path.is_absolute() else (ROOT / path).resolve()


def _portable(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def _group_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    import numpy as np

    def summarize(key: str) -> dict[str, float]:
        values = np.asarray([float(row[key]) for row in rows], dtype=np.float64)
        median = float(np.median(values))
        return {
            "median": median,
            "mad": float(np.median(np.abs(values - median))),
            "minimum": float(np.min(values)),
            "maximum": float(np.max(values)),
        }

    lag_summary: dict[str, dict[str, float]] = {}
    for lag in DEFAULT_LAGS:
        estimates = [
            next(item for item in row["lag_estimates"] if item["lag_samples"] == lag)
            for row in rows
        ]
        slopes = np.asarray([
            float(item["phase_slope_cycles_per_sample"])
            for item in estimates if item["phase_slope_cycles_per_sample"] is not None
        ], dtype=np.float64)
        median = float(np.median(slopes))
        coherences = [float(item["lag_coherence"]) for item in estimates]
        lag_summary[str(lag)] = {
            "median_slope_cycles_per_sample": median,
            "mad_slope_cycles_per_sample": float(np.median(np.abs(slopes - median))),
            "minimum_coherence": min(coherences),
            "median_coherence": float(np.median(coherences)),
        }

    full_peaks = [row["full_record_spectrum"]["dominant_non_dc_bin_cycles_per_sample"]
                  for row in rows]
    peak_median = float(np.median(full_peaks))
    return {
        "capture_count": len(rows),
        "centered_rms_relative": summarize("centered_rms_relative"),
        "dc_magnitude_relative": summarize("dc_magnitude_relative"),
        "lag_estimates": lag_summary,
        "full_record_spectrum": {
            "median_dominant_non_dc_bin_cycles_per_sample": peak_median,
            "mad_dominant_non_dc_bin_cycles_per_sample": float(
                np.median(np.abs(np.asarray(full_peaks) - peak_median))
            ),
            "median_dominant_bin_power_fraction": float(np.median([
                row["full_record_spectrum"]["dominant_non_dc_bin_power_fraction"]
                for row in rows
            ])),
        },
        "segmented_spectrum": {
            "median_segment_peak_cycles_per_sample": float(np.median([
                row["segmented_spectrum"]["median_dominant_non_dc_bin_cycles_per_sample"]
                for row in rows
            ])),
            "median_within_capture_segment_peak_mad_cycles_per_sample": float(np.median([
                row["segmented_spectrum"]["mad_dominant_non_dc_bin_cycles_per_sample"]
                for row in rows
            ])),
        },
    }


def analyze(run_path: Path, primary_path: Path, output_path: Path) -> dict[str, Any]:
    run_path, primary_path, output_path = (
        Path(run_path).resolve(), Path(primary_path).resolve(), Path(output_path).resolve()
    )
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite exploratory analysis: {output_path}")
    run = json.loads(run_path.read_text(encoding="utf-8"))
    primary = json.loads(primary_path.read_text(encoding="utf-8"))
    experiment = "RAWBURST-CROSS-COMMONMODE-PLUS6-001"
    if (run.get("claim_class") != "PHYSICAL" or run.get("experiment") != experiment or
            run.get("result") != "CAPTURES_COMPLETE_PENDING_ANALYSIS"):
        raise ValueError("run receipt is not a complete cross-common-mode physical capture set")
    if (primary.get("input_claim_class") != "PHYSICAL" or
            primary.get("experiment") != experiment or
            primary.get("capture_integrity_result") != "PASS"):
        raise ValueError("primary analysis is not a passing, hash-checked analysis of this experiment")
    if _resolve(primary["run_receipt_file"]) != run_path:
        raise ValueError("primary analysis links to a different physical run receipt")

    run_rows = sorted(run["sequence"], key=lambda row: int(row["capture_index"]))
    primary_rows = sorted(primary["captures"], key=lambda row: int(row["capture_index"]))
    if len(run_rows) != 60 or len(primary_rows) != len(run_rows):
        raise ValueError("the cross-common-mode analysis must link exactly 60 captures")
    if [(row["capture_index"], row["condition_id"], row["payload_sha256"])
            for row in run_rows] != [
                (row["capture_index"], row["condition_id"], row["payload_sha256"])
                for row in primary_rows
            ]:
        raise ValueError("primary analysis capture identities differ from the run receipt")

    captures: list[dict[str, Any]] = []
    aggregate_hash = hashlib.sha256()
    for run_row, primary_row in zip(run_rows, primary_rows):
        receipt_path = _resolve(run_row["capture_receipt_file"])
        loaded, identity = _load_capture(receipt_path)
        if (identity["payload_sha256"] != run_row["payload_sha256"] or
                identity["payload_sha256"] != primary_row["payload_sha256"]):
            raise ValueError(f"capture identity/hash differs at index {run_row['capture_index']}")
        aggregate_hash.update(bytes.fromhex(identity["payload_sha256"]))
        metrics = summarize_short_record(loaded["iq"])
        captures.append({
            "capture_index": int(run_row["capture_index"]),
            "block_index": int(run_row["block_index"]),
            "condition_id": run_row["condition_id"],
            "payload_sha256": identity["payload_sha256"],
            "primary_lag1_slope_cycles_per_sample": primary_row[
                "phase_slope_cycles_per_sample"
            ],
            **metrics,
        })

    groups: dict[str, list[dict[str, Any]]] = {}
    for capture in captures:
        groups.setdefault(str(capture["condition_id"]), []).append(capture)
    report = {
        "mission": run.get("mission"),
        "experiment": experiment,
        "claim_class": "DERIVED-DESCRIPTIVE",
        "input_claim_class": "PHYSICAL",
        "result": "DESCRIPTIVE_ONLY",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "run_receipt_file": _portable(run_path),
        "primary_analysis_file": _portable(primary_path),
        "receipt_file": _portable(output_path),
        "capture_count": len(captures),
        "capture_payload_hash_chain_sha256": aggregate_hash.hexdigest().upper(),
        "full_record_fft_resolution_cycles_per_sample": 1.0 / 2048.0,
        "segmented_fft_resolution_cycles_per_sample": 1.0 / 512.0,
        "sample_rate_hz_user_supplied": run["sample_rate_hz_user_supplied"],
        "sample_rate_is_physical_measurement": False,
        "synthetic_amplitude_controls": synthetic_amplitude_controls(),
        "groups": {key: _group_summary(rows) for key, rows in groups.items()},
        "captures": captures,
        "interpretation": (
            "This is a post-hoc descriptive cross-check. Multi-lag and segmented FFT estimates are not "
            "independent physical measurements; short record length, mean removal, unknown sample cadence, "
            "source/capture timing and receiver behavior limit interpretation. Synthetic tone controls show "
            "the estimator response under a clean tone-plus-DC model, not the cause of physical observations."
        ),
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-receipt", type=Path, required=True)
    parser.add_argument("--primary-analysis", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = analyze(_resolve(args.run_receipt), _resolve(args.primary_analysis),
                         _resolve(args.output))
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "result": report["result"],
        "capture_count": report["capture_count"],
        "capture_payload_hash_chain_sha256": report["capture_payload_hash_chain_sha256"],
        "output": report["receipt_file"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
