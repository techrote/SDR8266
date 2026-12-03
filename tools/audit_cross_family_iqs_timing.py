#!/usr/bin/env python3
"""Audit S3 IQS host-receipt timing and preserve a sample-index sensitivity analysis."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


NS_PER_MS = 1_000_000
SAMPLE_PERIOD_NS = 8_000
SAMPLE_RATE_HZ = 125_000


def _load_analysis_module(repository_root: Path):
    path = repository_root / "tools" / "analyze_cross_family_iqs_tx_pilot.py"
    spec = importlib.util.spec_from_file_location("cross_family_iqs_analysis", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load analysis implementation at {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def _quantile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


def audit_host_timestamps(frames: list[Any]) -> dict[str, Any]:
    """Compare each host inter-completion gap with its next frame's nominal sample span."""
    gaps_ns: list[int] = []
    expected_ns: list[int] = []
    overlaps_ns: list[int] = []
    idle_gaps_ns: list[int] = []
    residuals_ns: list[int] = []
    for frame in frames:
        sample_end = frame.sample_index + frame.count
        residuals_ns.append(frame.host_complete_ns - sample_end * SAMPLE_PERIOD_NS)
    for previous, current in zip(frames, frames[1:]):
        gap = current.host_complete_ns - previous.host_complete_ns
        expected = current.duration_ns
        gaps_ns.append(gap)
        expected_ns.append(expected)
        overlaps_ns.append(max(0, expected - gap))
        idle_gaps_ns.append(max(0, gap - expected))
    if not gaps_ns:
        raise ValueError("at least two IQS frames are required for timing audit")
    median_residual = statistics.median(residuals_ns)
    deviations = [abs(value - median_residual) for value in residuals_ns]
    host_span_ns = frames[-1].host_complete_ns - frames[0].host_complete_ns
    indexed_span_ns = (
        (frames[-1].sample_index + frames[-1].count)
        - (frames[0].sample_index + frames[0].count)
    ) * SAMPLE_PERIOD_NS
    return {
        "frame_count": len(frames),
        "adjacent_frame_pairs": len(gaps_ns),
        "nominal_frame_span_ms_median": statistics.median(expected_ns) / NS_PER_MS,
        "host_completion_gap_ms": {
            "minimum": min(gaps_ns) / NS_PER_MS,
            "median": statistics.median(gaps_ns) / NS_PER_MS,
            "p75": _quantile([v / NS_PER_MS for v in gaps_ns], 0.75),
            "p95": _quantile([v / NS_PER_MS for v in gaps_ns], 0.95),
            "maximum": max(gaps_ns) / NS_PER_MS,
        },
        "shorter_than_next_frame_sample_span": sum(gap < expected for gap, expected in zip(gaps_ns, expected_ns)),
        "longer_than_next_frame_sample_span": sum(gap > expected for gap, expected in zip(gaps_ns, expected_ns)),
        "implied_adjacent_interval_overlap_ms": sum(overlaps_ns) / NS_PER_MS,
        "implied_adjacent_interval_gap_ms": sum(idle_gaps_ns) / NS_PER_MS,
        "host_completion_span_ms": host_span_ns / NS_PER_MS,
        "contiguous_sample_index_span_ms": indexed_span_ns / NS_PER_MS,
        "naive_sample_rate_if_host_span_were_sample_time_hz": (
            ((frames[-1].sample_index + frames[-1].count) - (frames[0].sample_index + frames[0].count))
            / (host_span_ns / 1_000_000_000)
        ),
        "host_minus_nominal_sample_end_residual_ms": {
            "median": median_residual / NS_PER_MS,
            "minimum": min(residuals_ns) / NS_PER_MS,
            "maximum": max(residuals_ns) / NS_PER_MS,
            "range": (max(residuals_ns) - min(residuals_ns)) / NS_PER_MS,
            "median_absolute_deviation": statistics.median(deviations) / NS_PER_MS,
        },
        "constant_lag_can_remove_relative_overlaps": False,
        "interpretation": "Host frame completion times are bursty USB delivery times, not a per-frame sample clock. A shared lag shifts every inferred interval equally and cannot resolve overlap or variable gaps.",
    }


def _interval_union_ms(intervals: list[tuple[int, int]]) -> float:
    if not intervals:
        return 0.0
    ordered = sorted(intervals)
    start, end = ordered[0]
    total = 0
    for next_start, next_end in ordered[1:]:
        if next_start > end:
            total += end - start
            start, end = next_start, next_end
        else:
            end = max(end, next_end)
    total += end - start
    return total / NS_PER_MS


def host_model_selected_window_audit(
    *,
    frames: list[Any],
    preliminary: dict[str, Any],
) -> list[dict[str, Any]]:
    lag_ns = int(round(preliminary["lag_search"]["selected_lag_ms"] * NS_PER_MS))
    by_sequence = {frame.sequence: frame for frame in frames}
    windows: list[dict[str, Any]] = []
    for pair in preliminary["paired_results_at_selected_lag"]:
        for condition in ("off_window", "on_window"):
            row = pair[condition]
            selected = [by_sequence[sequence] for sequence in row["frame_sequences"]]
            intervals = [
                (frame.host_complete_ns - lag_ns - frame.duration_ns,
                 frame.host_complete_ns - lag_ns)
                for frame in selected
            ]
            nominal_ms = sum(frame.duration_ns for frame in selected) / NS_PER_MS
            union_ms = _interval_union_ms(intervals)
            windows.append({
                "pair": pair["pair"],
                "condition": "OFF" if condition == "off_window" else "ON",
                "frame_sequences": row["frame_sequences"],
                "frame_count": len(selected),
                "nominal_sample_duration_ms": nominal_ms,
                "registered_window_ms": 30.0,
                "host_inferred_interval_union_ms": union_ms,
                "host_inferred_overlap_ms": nominal_ms - union_ms,
                "physically_possible_nonoverlap": nominal_ms <= 30.0 and math.isclose(nominal_ms, union_ms, abs_tol=1e-9),
            })
    return windows


def index_sample_sensitivity(
    *,
    analysis_module: Any,
    frames: list[Any],
    run: dict[str, Any],
    preregistration: dict[str, Any],
    origin_mode: str = "receipt_residual",
) -> dict[str, Any]:
    analysis_plan = preregistration["analysis_plan"]
    lag_start_ms, lag_end_ms = analysis_plan["lag_grid"]["range_ms"]
    lag_step_ns = int(round(float(analysis_plan["lag_grid"]["step_ms"]) * NS_PER_MS))
    max_ns = int(float(lag_end_ms) * NS_PER_MS)
    min_ns = int(float(lag_start_ms) * NS_PER_MS)
    lag_grid_ns = list(range(min_ns, max_ns + 1, lag_step_ns))
    if len(lag_grid_ns) != 25 or lag_grid_ns[-1] != 98_304_000:
        raise ValueError("unexpected preregistered lag grid")

    # Each sensitivity uses one shared origin per lag. Frame positions then
    # advance only by sample_index/count, so USB completion bursts cannot
    # create overlapping sample windows.
    residuals_ns = [
        frame.host_complete_ns - (frame.sample_index + frame.count) * SAMPLE_PERIOD_NS
        for frame in frames
    ]
    receipt_anchor_ns = int(statistics.median(residuals_ns))
    if origin_mode not in {"receipt_residual", "config_anchor"}:
        raise ValueError(f"unknown sample-index origin mode: {origin_mode}")
    config_anchor_ns = int(run["iqs_config_ns"])
    pair_events = [pair["events"] for pair in run["pairs"]]
    recorded_orders = tuple(tuple(pair["order"]) for pair in run["pairs"])
    windows_by_lag: dict[int, list[tuple[dict[str, Any], dict[str, Any]]]] = {}
    for lag_ns in lag_grid_ns:
        sample_origin_ns = (
            receipt_anchor_ns - lag_ns
            if origin_mode == "receipt_residual"
            else config_anchor_ns + lag_ns
        )
        per_pair = []
        for events in pair_events:
            per_condition = []
            for event in events:
                start_ns, end_ns, _anchor = analysis_module.event_interval(event)
                selected = []
                for frame in frames:
                    sample_start = sample_origin_ns + frame.sample_index * SAMPLE_PERIOD_NS
                    sample_end = sample_start + frame.count * SAMPLE_PERIOD_NS
                    if sample_start >= start_ns and sample_end <= end_ns:
                        selected.append(frame)
                stats = {
                    "frame_count": len(selected),
                    "frame_sequences": [frame.sequence for frame in selected],
                    "sample_indices": [frame.sample_index for frame in selected],
                    "sample_count": sum(frame.count for frame in selected),
                    "median_frame_power_code2": statistics.median(frame.mean_power_code2 for frame in selected) if selected else None,
                    "mean_frame_power_code2": statistics.mean(frame.mean_power_code2 for frame in selected) if selected else None,
                }
                per_condition.append(stats)
            per_pair.append((per_condition[0], per_condition[1]))
        windows_by_lag[lag_ns] = per_pair

    observed = recorded_orders
    on_off_count = sum(order == ("ON", "OFF") for order in observed)
    search = analysis_module.exact_randomization_search(
        windows_by_lag,
        lag_grid_ns,
        observed,
        minimum_frames=int(analysis_plan["minimum_complete_interior_frames_per_condition_per_pair"]),
        on_off_count=on_off_count,
    )
    selected_lag_ns = int(round(search["selected_lag_ms"] * NS_PER_MS))
    selected_origin_ns = (
        receipt_anchor_ns - selected_lag_ns
        if origin_mode == "receipt_residual"
        else config_anchor_ns + selected_lag_ns
    )
    selected_windows = windows_by_lag[selected_lag_ns]
    pair_results = []
    for index, (first, second) in enumerate(selected_windows):
        order = observed[index]
        by_condition = {order[0]: first, order[1]: second}
        pair_results.append({
            "pair": index + 1,
            "order": list(order),
            "delta_db": search["selected_pair_deltas_db"][index],
            "off_window": by_condition["OFF"],
            "on_window": by_condition["ON"],
        })
    if origin_mode == "receipt_residual":
        timing_model = "Use one shared capture origin per lag, estimated from the median of host_complete_ns minus nominal sample-end time. Frame intervals advance by sample_index/count at 125 kcomplex pairs/s; per-frame host completion timestamps are not used as sample-time coordinates."
        lag_interpretation = "Post-hoc shared capture-origin offset subtracted from a host-receipt residual anchor. Its range/grid reuse the preregistered 0..98.304 ms points, but its meaning differs from the registered per-frame receive-to-sample lag."
    else:
        timing_model = "Use one shared sample-index origin per lag at iqs_config_ns + lag. Frame intervals advance by sample_index/count at 125 kcomplex pairs/s; per-frame host completion timestamps are not used as sample-time coordinates."
        lag_interpretation = "Post-hoc stream-start delay after host receipt of the IQS configuration line. Its range/grid reuse the preregistered 0..98.304 ms points, but its meaning differs from the registered per-frame receive-to-sample lag."
    return {
        "status": "POSTHOC_SENSITIVITY_ONLY_NOT_CONFIRMATORY",
        "origin_mode": origin_mode,
        "timing_model": timing_model,
        "lag_interpretation": lag_interpretation,
        "receipt_anchor_median_ns": receipt_anchor_ns,
        "configuration_line_receipt_ns": config_anchor_ns,
        "selected_lag_ms": search["selected_lag_ms"],
        "sample_origin_ns": selected_origin_ns,
        "eligible_lag_count": search["eligible_lag_count"],
        "full_lag_grid_evaluable": search["lag_grid_complete"],
        "pair_results": pair_results,
        "mean_delta_db": search["selected_mean_delta_db"],
        "median_paired_effect_db": statistics.median(search["selected_pair_deltas_db"]),
        "positive_pairs": sum(delta > 0 for delta in search["selected_pair_deltas_db"]),
        "lag_adjusted_exact_p_sensitivity_only": search["lag_adjusted_exact_p"],
        "permutation_maxima": search["permutation_maxima"],
        "interpretation": "The numerical response remains strong under a physically contiguous sample-index mapping, but this alignment was specified after observing V3 and cannot replace the failed registered analysis. Do not treat its p-value as confirmatory.",
    }


def build_audit(
    *,
    run_receipt_path: Path,
    preregistration_path: Path,
    preliminary_analysis_path: Path,
    replication_receipt_path: Path | None = None,
) -> dict[str, Any]:
    repository_root = Path(__file__).resolve().parents[1]
    analysis_module = _load_analysis_module(repository_root)
    run = json.loads(run_receipt_path.read_text(encoding="utf-8"))
    prereg = json.loads(preregistration_path.read_text(encoding="utf-8"))
    preliminary = json.loads(preliminary_analysis_path.read_text(encoding="utf-8"))
    iqs = run["iqs"]
    raw_path = run_receipt_path.parent / iqs["raw_stream"]
    if sha256_file(raw_path) != iqs.get("raw_stream_sha256"):
        raise ValueError("raw IQS SHA-256 differs from the run receipt")
    frames = analysis_module.parse_iqs_frames(raw_path.read_bytes(), iqs["frames"])
    timing = audit_host_timestamps(frames)
    selected_windows = host_model_selected_window_audit(frames=frames, preliminary=preliminary)
    sensitivity = index_sample_sensitivity(
        analysis_module=analysis_module,
        frames=frames,
        run=run,
        preregistration=prereg,
    )
    config_sensitivity = index_sample_sensitivity(
        analysis_module=analysis_module,
        frames=frames,
        run=run,
        preregistration=prereg,
        origin_mode="config_anchor",
    )
    impossible = timing["shorter_than_next_frame_sample_span"] > 0 or any(
        not window["physically_possible_nonoverlap"] for window in selected_windows
    )
    replication = None
    if replication_receipt_path is not None:
        receipt = json.loads(replication_receipt_path.read_text(encoding="utf-8"))
        if receipt.get("port") != "COM27" or receipt.get("result") != "PASS":
            raise ValueError("independent timing replication is not a passing COM27 receive run")
        artifacts = receipt["artifacts"]
        integrity = receipt["independent_integrity"]
        raw_replication = replication_receipt_path.parent / artifacts["raw_iqs"]
        timing_replication = replication_receipt_path.parent / artifacts["frame_timing_csv"]
        if sha256_file(raw_replication) != integrity.get("raw_stream_sha256"):
            raise ValueError("COM27 raw IQS SHA-256 differs from its receipt")
        replication = {
            "port": "COM27",
            "result": receipt["result"],
            "receipt": replication_receipt_path.as_posix(),
            "receipt_sha256": sha256_file(replication_receipt_path),
            "raw_iqs": raw_replication.as_posix(),
            "raw_iqs_sha256": sha256_file(raw_replication),
            "frame_timing_csv": timing_replication.as_posix(),
            "frame_timing_csv_sha256": sha256_file(timing_replication),
            "integrity": integrity,
            "host_timing": receipt["host_timing"],
            "interpretation": "A second S3 specimen independently reproduces bursty host frame delivery during a continuous sample-index capture; this corroborates the timestamp-model failure but does not locate the buffering stage.",
        }
    return {
        "schema": "sdr8266-cross-family-iqs-timing-audit/1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "overall_disposition": "INCONCLUSIVE",
        "registered_source_attribution": "INCONCLUSIVE_TIMING_MODEL_PHYSICALLY_INCONSISTENT",
        "reason": "The preregistered per-frame host-receipt model produces overlapping inferred sample intervals; a single common lag cannot correct the measured USB delivery burstiness.",
        "inputs": {
            "run_receipt": run_receipt_path.as_posix(),
            "run_receipt_sha256": sha256_file(run_receipt_path),
            "raw_iqs": raw_path.as_posix(),
            "raw_iqs_sha256": sha256_file(raw_path),
            "preregistration_analysis_lock": preregistration_path.as_posix(),
            "preregistration_sha256": sha256_file(preregistration_path),
            "preliminary_host_timestamp_analysis": preliminary_analysis_path.as_posix(),
            "preliminary_analysis_sha256": sha256_file(preliminary_analysis_path),
            "independent_com27_timing_replication": (
                replication_receipt_path.as_posix() if replication_receipt_path is not None else None
            ),
        },
        "registered_host_receipt_model": {
            "status": "INVALID_FOR_SOURCE_ATTRIBUTION",
            "registered_host_model_failure_detected": impossible,
            "preliminary_arithmetic": {
                "selected_lag_ms": preliminary["lag_search"]["selected_lag_ms"],
                "mean_delta_db": preliminary["summary"]["selected_mean_delta_db"],
                "median_delta_db": preliminary["summary"]["median_paired_effect_db"],
                "positive_pairs": preliminary["summary"]["positive_pairs"],
                "lag_adjusted_exact_p": preliminary["summary"]["lag_adjusted_exact_p"],
            },
            "physical_timing_audit": timing,
            "selected_condition_window_audit": selected_windows,
            "inference": "The preliminary +19.34 dB/p=0.10 calculation is preserved as diagnostic arithmetic only. Because inferred frames overlap in host time and some windows contain more nominal sample duration than the entire 30 ms condition, its lag-adjusted test is not physically valid.",
        },
        "sample_index_sensitivity": sensitivity,
        "sample_index_config_anchor_sensitivity": config_sensitivity,
        "independent_host_timing_replication": replication,
        "hardware_and_capture_disposition": {
            "source_off_4500ms_gate": prereg.get("source_off_attempt_v3", {}).get("result"),
            "source_on_pilot": run.get("result"),
            "source_start_writes": run.get("source_start_writes"),
            "potential_source_starts": run.get("potential_source_starts"),
            "source_final_off": run.get("final_source_off"),
            "iqs_result": iqs.get("result"),
            "iqs_frames": iqs.get("frame_count"),
            "iqs_complex_pairs": iqs.get("sample_count"),
            "iqs_device_drops": iqs.get("device_report", {}).get("drops"),
            "final_hardware_safe_off_receipt": "runs/authorized-pilot-v3-20261130T061238Z/final-hardware-status.json",
        },
        "next_valid_experiment": "Create a new preregistration with a contiguous sample-index timeline and one shared capture-origin uncertainty parameter. Require a clean source-off capture and full mock schedule rehearsal before one fresh bounded source-on replication. The V3 pulse authorization does not authorize retries or added pulses under V3.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-receipt", type=Path, required=True)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--preliminary-analysis", type=Path, required=True)
    parser.add_argument("--replication-receipt", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error(f"refusing to overwrite existing audit: {args.output}")
    result = build_audit(
        run_receipt_path=args.run_receipt,
        preregistration_path=args.preregistration,
        preliminary_analysis_path=args.preliminary_analysis,
        replication_receipt_path=args.replication_receipt,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    sensitivity = result["sample_index_sensitivity"]
    config_sensitivity = result["sample_index_config_anchor_sensitivity"]
    print(json.dumps({
        "overall_disposition": result["overall_disposition"],
        "registered_host_model": result["registered_host_receipt_model"]["status"],
        "host_interval_overlaps": result["registered_host_receipt_model"]["physical_timing_audit"]["shorter_than_next_frame_sample_span"],
        "host_timing_pairs": result["registered_host_receipt_model"]["physical_timing_audit"]["adjacent_frame_pairs"],
        "sensitivity_status": sensitivity["status"],
        "sensitivity_lag_ms": sensitivity["selected_lag_ms"],
        "sensitivity_mean_delta_db": sensitivity["mean_delta_db"],
        "sensitivity_median_delta_db": sensitivity["median_paired_effect_db"],
        "sensitivity_p": sensitivity["lag_adjusted_exact_p_sensitivity_only"],
        "config_anchor_sensitivity_lag_ms": config_sensitivity["selected_lag_ms"],
        "config_anchor_sensitivity_mean_delta_db": config_sensitivity["mean_delta_db"],
        "output": args.output.as_posix(),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
