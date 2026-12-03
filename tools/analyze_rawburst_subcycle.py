#!/usr/bin/env python3
"""Post-hoc DC/trend/sub-cycle model comparison on one retained CAP20 run."""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst_replay import read_cap20  # noqa: E402
from sdr8266.rawburst_subcycle import (  # noqa: E402
    CV_FOLDS,
    PROFILE_GRID_POINTS,
    SCALAR_GRID_STRIDE,
    fit_subcycle_components,
)


RUN_ID = "esp8266-rx-offset-bracket-20261130/run-001"
EXPECTED_SAMPLE_COUNT = 2048
EXPECTED_CONDITIONS = {"source_on", "source_off"}
IMPLEMENTATION_FILES = (
    "python/sdr8266/rawburst_subcycle.py",
    "tools/analyze_rawburst_subcycle.py",
    "tests/test_rawburst_subcycle.py",
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object in {path}")
    return value


def _capture_input(root: Path, relative: str, label: str) -> Path:
    child = Path(relative)
    if child.is_absolute() or ".." in child.parts:
        raise ValueError(f"{label} must be a local relative path")
    # Existing campaign run-order files store repository-relative paths, while
    # portable one-off run directories may store names relative to themselves.
    for base in (ROOT, root):
        resolved = (base / child).resolve()
        if resolved.is_relative_to(base.resolve()) and resolved.is_file():
            return resolved
    raise FileNotFoundError(f"{label} does not exist as a repository- or run-relative file")


def _median(values: list[float]) -> float | None:
    return statistics.median(values) if values else None


def _summarize_group(rows: list[dict[str, Any]]) -> dict[str, Any]:
    model_names = ("dc_only", "linear_trend", "profiled_subcycle_tone")
    residuals = {name: [row["fit"]["model_comparison"][
        "residual_fraction_of_centered_ac_energy"][name] for row in rows]
        for name in model_names}
    cv_errors = {name: [row["fit"]["held_out_contiguous_block_residuals"][
        "mean_squared_complex_code_error_by_model"][name] for row in rows]
        for name in model_names}
    finite_conditions = [
        row["fit"]["model_comparison"]["profiled_subcycle_tone"][
            "dc_tone_identifiability"]["dc_tone_gram_condition_number"]
        for row in rows
        if row["fit"]["model_comparison"]["profiled_subcycle_tone"][
            "dc_tone_identifiability"]["dc_tone_gram_condition_number"] is not None
    ]
    frequencies_per_record = [
        row["fit"]["model_comparison"]["profiled_subcycle_tone"][
            "frequency_in_cycles_per_record"] for row in rows
    ]
    cv_tone = cv_errors["profiled_subcycle_tone"]
    cv_dc = cv_errors["dc_only"]
    cv_line = cv_errors["linear_trend"]
    ratios_to_dc = [tone / dc for tone, dc in zip(cv_tone, cv_dc) if dc > 0.0]
    ratios_to_line = [tone / line for tone, line in zip(cv_tone, cv_line) if line > 0.0]
    return {
        "capture_count": len(rows),
        "median_full_record_residual_fraction_of_centered_ac_energy": {
            name: _median(values) for name, values in residuals.items()
        },
        "median_held_out_mean_squared_complex_code_error": {
            name: _median(values) for name, values in cv_errors.items()
        },
        "median_held_out_profiled_tone_error_ratio": {
            "to_dc_only": _median(ratios_to_dc),
            "to_linear_trend": _median(ratios_to_line),
        },
        "profiled_tone_frequency_cycles_per_record": {
            "median": _median(frequencies_per_record),
            "minimum": min(frequencies_per_record) if frequencies_per_record else None,
            "maximum": max(frequencies_per_record) if frequencies_per_record else None,
        },
        "profile_edge_limited_capture_count": sum(
            row["fit"]["model_comparison"]["profiled_subcycle_tone"]["edge_limited"]
            for row in rows
        ),
        "median_finite_dc_tone_gram_condition_number": _median(finite_conditions),
    }


def analyze(capture_dir: Path) -> dict[str, Any]:
    run_root = capture_dir.resolve()
    run_order_path = run_root / "run-order.json"
    registered_analysis_path = run_root / "analysis.json"
    if not run_order_path.is_file() or not registered_analysis_path.is_file():
        raise ValueError("capture directory must contain run-order.json and analysis.json")
    run_order = _read_json(run_order_path)
    registered_analysis = _read_json(registered_analysis_path)
    captures = run_order.get("captures")
    schedule = run_order.get("schedule")
    if (run_order.get("schema") != "sdr8266-fixedtx-rxlo-source-control-run/1" or
            not isinstance(captures, list) or len(captures) != 24 or
            not isinstance(schedule, list) or len(schedule) != 24):
        raise ValueError("run-order does not describe the complete registered 24-capture screen")
    if (registered_analysis.get("schema") != "sdr8266-fixedtx-rxlo-source-control-analysis/1" or
            registered_analysis.get("result") != "INCONCLUSIVE" or
            len(registered_analysis.get("captures", [])) != 24):
        raise ValueError("registered analysis is missing or does not preserve the INCONCLUSIVE result")
    if run_order.get("result") != "CAPTURES_COMPLETE_PENDING_ANALYSIS":
        raise ValueError("run-order disposition differs from the retained physical capture batch")

    analysis_by_sequence = {
        item.get("sequence_index"): item for item in registered_analysis["captures"]
    }
    rows: list[dict[str, Any]] = []
    schedule_seen: list[dict[str, Any]] = []
    for index, entry in enumerate(captures, start=1):
        if entry.get("sequence_index") != index or entry.get("result") != "PASS":
            raise ValueError(f"capture {index} is incomplete or out of sequence")
        schedule_entry = schedule[index - 1]
        if (schedule_entry.get("sequence_index") != index or
                schedule_entry.get("condition") not in EXPECTED_CONDITIONS or
                any(entry.get(key) != schedule_entry.get(key) for key in (
                    "sequence_index", "block", "pair_id", "condition",
                    "receiver_pll_offset_units_requested",
                    "relative_tx_to_rx_pll_offset_units_requested"))):
            raise ValueError(f"capture {index} differs from the frozen run-order schedule")
        payload_path = _capture_input(run_root, entry["payload_file"], "payload file")
        receipt_path = _capture_input(run_root, entry["capture_receipt_file"],
                                      "capture receipt")
        if (_sha256(payload_path) != entry.get("payload_sha256") or
                _sha256(receipt_path) != entry.get("capture_receipt_sha256")):
            raise ValueError(f"capture {index} payload/sidecar hash does not match run-order")
        iq, metadata = read_cap20(payload_path)
        receipt = metadata["source_capture_receipt"]
        if (receipt_path != Path(metadata["source_capture_receipt_file"]).resolve() or
                metadata.get("sample_count") != EXPECTED_SAMPLE_COUNT or
                receipt.get("sample_count") != EXPECTED_SAMPLE_COUNT or
                metadata.get("source_payload_sha256") != entry["payload_sha256"]):
            raise ValueError(f"capture {index} CAP20 receipt does not bind the expected record")
        if (receipt.get("capture_encoding") not in (None, "cap20") or
                receipt.get("radio_state_after_capture") != "off"):
            raise ValueError(f"capture {index} is not a finite CAP20 record ending radio-off")
        registered_row = analysis_by_sequence.get(index)
        if (registered_row is None or
                registered_row.get("payload_sha256") != entry["payload_sha256"] or
                registered_row.get("condition") != entry.get("condition") or
                registered_row.get("pair_id") != entry.get("pair_id")):
            raise ValueError(f"capture {index} does not match the registered analysis row")

        fit = fit_subcycle_components(
            iq,
            grid_points=PROFILE_GRID_POINTS,
            cv_folds=CV_FOLDS,
            scalar_grid_stride=SCALAR_GRID_STRIDE,
        )
        rows.append({
            "sequence_index": index,
            "block": entry["block"],
            "pair_id": entry["pair_id"],
            "condition": entry["condition"],
            "receiver_pll_offset_units_requested":
                entry["receiver_pll_offset_units_requested"],
            "relative_tx_to_rx_pll_offset_units_requested":
                entry["relative_tx_to_rx_pll_offset_units_requested"],
            "payload_file": entry["payload_file"],
            "payload_sha256": entry["payload_sha256"],
            "capture_receipt_file": entry["capture_receipt_file"],
            "capture_receipt_sha256": entry["capture_receipt_sha256"],
            "registered_analysis_context": {
                "lag1_coherence": registered_row.get("lag1_coherence"),
                "phase_slope_cycles_per_sample": registered_row.get(
                    "phase_slope_cycles_per_sample"),
                "centered_rms_relative": registered_row.get("centered_rms_relative"),
            },
            "fit": fit,
        })
        schedule_seen.append(schedule_entry)

    if len({row["pair_id"] for row in rows}) != 12:
        raise ValueError("the capture batch does not contain twelve active/off pairs")
    per_condition = {
        condition: _summarize_group([row for row in rows if row["condition"] == condition])
        for condition in ("source_on", "source_off")
    }
    by_offset = {}
    for offset in (-6, 6, 12):
        key = str(offset)
        by_offset[key] = {
            condition: _summarize_group([
                row for row in rows
                if row["condition"] == condition and
                row["receiver_pll_offset_units_requested"] == offset
            ])
            for condition in ("source_on", "source_off")
        }
    pair_summaries = []
    for pair_id in sorted({row["pair_id"] for row in rows}):
        pair = {row["condition"]: row for row in rows if row["pair_id"] == pair_id}
        if set(pair) != EXPECTED_CONDITIONS:
            raise ValueError(f"pair {pair_id} lacks one active/off capture")
        pair_summaries.append({
            "pair_id": pair_id,
            "receiver_pll_offset_units_requested":
                pair["source_on"]["receiver_pll_offset_units_requested"],
            "full_record_residual_fraction_of_centered_ac_energy": {
                condition: pair[condition]["fit"]["model_comparison"][
                    "residual_fraction_of_centered_ac_energy"]["profiled_subcycle_tone"]
                for condition in ("source_on", "source_off")
            },
            "held_out_mean_squared_complex_code_error": {
                condition: pair[condition]["fit"][
                    "held_out_contiguous_block_residuals"][
                        "mean_squared_complex_code_error_by_model"][
                            "profiled_subcycle_tone"]
                for condition in ("source_on", "source_off")
            },
            "edge_limited": {
                condition: pair[condition]["fit"]["model_comparison"][
                    "profiled_subcycle_tone"]["edge_limited"]
                for condition in ("source_on", "source_off")
            },
        })

    implementation_hashes = {
        relative: _sha256(ROOT / relative) for relative in IMPLEMENTATION_FILES
    }
    return {
        "schema": "sdr8266-rawburst-subcycle-model-review/1",
        "claim_class": "DESCRIPTIVE-POSTHOC-FINITE-CAP20-DSP",
        "result": "DESCRIPTIVE",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "hardware_accessed": False,
        "input_run": {
            "run_id": RUN_ID,
            "run_order_file": "run-order.json",
            "run_order_sha256": _sha256(run_order_path),
            "registered_analysis_file": "analysis.json",
            "registered_analysis_sha256": _sha256(registered_analysis_path),
            "registered_result_preserved": registered_analysis["result"],
            "capture_count": len(rows),
            "pair_count": 12,
        },
        "method": {
            "models": [
                "DC-only complex constant",
                "complex intercept plus complex linear trend over the normalized record axis",
                "complex intercept plus profiled signed complex sinusoid over [-1/N, +1/N] cycles/sample",
            ],
            "profile_grid_points": PROFILE_GRID_POINTS,
            "cv_folds": CV_FOLDS,
            "cv_partition": "four equal contiguous held-out blocks; train on the other three blocks",
            "profile_frequency_basis": "cycles per stored sample; full objective curve retained",
            "independent_check": (
                "Python standard-library scalar grid calculation at every eighth point of the full profile"
            ),
            "implementation_file_sha256": implementation_hashes,
        },
        "summary_by_registered_condition": per_condition,
        "summary_by_receiver_offset": by_offset,
        "paired_descriptive_comparisons": pair_summaries,
        "captures": rows,
        "registered_rxlo_result_changed": False,
        "interpretation": (
            "This post-hoc model comparison describes finite CAP20 code records. It adds no decision threshold, "
            "does not revise the registered INCONCLUSIVE near-DC screen, and makes no source-association, "
            "physical-Hz, RF, ADC-rate, calibrated-amplitude, or detection claim."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture-dir", type=Path, required=True,
                        help="run directory containing run-order.json and analysis.json")
    parser.add_argument("--output", type=Path, required=True,
                        help="JSON artifact path; existing files require --replace-output")
    parser.add_argument("--replace-output", action="store_true",
                        help="replace only an existing artifact with this tool's schema")
    args = parser.parse_args()
    capture_dir = args.capture_dir if args.capture_dir.is_absolute() else ROOT / args.capture_dir
    output = args.output if args.output.is_absolute() else ROOT / args.output
    if output.exists():
        if not args.replace_output:
            parser.error(f"refusing to overwrite existing output: {output}")
        try:
            previous = _read_json(output)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            parser.error(f"refusing to replace an unreadable output artifact: {exc}")
        if previous.get("schema") != "sdr8266-rawburst-subcycle-model-review/1":
            parser.error("--replace-output only replaces this analyzer's existing schema")
    try:
        report = analyze(capture_dir)
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(f"rawburst sub-cycle analysis failed: {exc}", file=sys.stderr)
        return 2
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
                      encoding="utf-8", newline="\n")
    on = report["summary_by_registered_condition"]["source_on"]
    off = report["summary_by_registered_condition"]["source_off"]
    print(
        f"{output}: DESCRIPTIVE; tone RSS fraction median "
        f"on={on['median_full_record_residual_fraction_of_centered_ac_energy']['profiled_subcycle_tone']:.6g}, "
        f"off={off['median_full_record_residual_fraction_of_centered_ac_energy']['profiled_subcycle_tone']:.6g}; "
        "registered disposition remains INCONCLUSIVE"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
