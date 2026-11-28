#!/usr/bin/env python3
"""Replay fixed ASK pilot candidates against saved SDR8266 capture receipts."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.pilot import PILOT_PATTERNS, PILOT_PATTERN_BITS
from sdr8266.txcontrol import _analyze_pilot_metrics


def _relative(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def analyze_receipt(path: Path) -> dict[str, Any]:
    if not path.is_file() or not path.name.endswith(".capture.json"):
        raise ValueError(f"capture receipt must be an existing *.capture.json file: {path}")
    capture = json.loads(path.read_text(encoding="utf-8"))
    prefix = path.with_name(path.name[:-len(".capture.json")])
    _selected, pattern_analyses = _analyze_pilot_metrics(
        prefix, capture, PILOT_PATTERN_BITS,
    )
    return {
        "capture_receipt": _relative(path),
        "capture_result": capture.get("result"),
        "device_alias": capture.get("device_alias"),
        "firmware": capture.get("firmware"),
        "channel": capture.get("channel"),
        "window_k": capture.get("window_k"),
        "sample_count": capture.get("sample_count"),
        "sample_rate_hz_observed_median": capture.get("sample_rate_hz_observed_median"),
        "receiver_gain_profile": capture.get("receiver_gain_profile_requested"),
        "owned_source_label": capture.get("owned_source_label"),
        "frame_stats": capture.get("frame_stats"),
        "e4_series": capture.get("e4_series"),
        "pattern_analyses": pattern_analyses,
    }


def reassess_pilot_link(path: Path) -> dict[str, Any]:
    """Re-score a saved pilot comparison with metric-consistent pair gates."""
    if not path.is_file() or not path.name.endswith(".pilot-link.json"):
        raise ValueError(f"pilot comparison must be an existing *.pilot-link.json file: {path}")
    comparison = json.loads(path.read_text(encoding="utf-8"))
    expected_bits = comparison.get("pilot_pattern_bits", PILOT_PATTERN_BITS)
    if expected_bits not in PILOT_PATTERNS:
        raise ValueError(f"unsupported comparison pattern {expected_bits!r}")

    def read_group(key: str) -> list[dict[str, Any]]:
        references = comparison.get(key)
        if not isinstance(references, list) or not references:
            raise ValueError(f"pilot comparison is missing {key}")
        captures = []
        for reference in references:
            capture_path = Path(reference)
            if not capture_path.is_absolute():
                capture_path = ROOT / capture_path
            captures.append(analyze_receipt(capture_path))
        return captures

    baselines = read_group("baseline_captures")
    active = read_group("active_captures")
    if len(baselines) != len(active):
        raise ValueError("pilot comparison has different baseline and active pair counts")

    alternative_bits = next(bits for bits in PILOT_PATTERNS if bits != expected_bits)
    pair_results = []
    metric_names = sorted(baselines[0]["pattern_analyses"][expected_bits])
    for index, (baseline, active_capture) in enumerate(zip(baselines, active), start=1):
        expected_active = active_capture["pattern_analyses"][expected_bits]
        expected_baseline = baseline["pattern_analyses"][expected_bits]
        alternative_active = active_capture["pattern_analyses"][alternative_bits]
        metric_results = {}
        for name in metric_names:
            active_fit = expected_active[name]
            baseline_fit = expected_baseline[name]
            active_score = float(active_fit["absolute_correlation"])
            baseline_score = float(baseline_fit["absolute_correlation"])
            exploratory = name == "complex_iq_vector_exploratory"
            if exploratory:
                alternative_score = float(
                    active_fit["same_timing_alternative_absolute_correlation"]
                )
            else:
                alternative_score = float(
                    alternative_active[name]["absolute_correlation"]
                )
            detected = (
                not exploratory
                and active_score >= 0.80
                and active_score - baseline_score >= 0.20
                and active_score - alternative_score >= 0.20
            )
            metric_results[name] = {
                "active_absolute_correlation": active_score,
                "baseline_absolute_correlation": baseline_score,
                "active_minus_baseline_correlation": active_score - baseline_score,
                "alternative_pattern_bits": alternative_bits,
                "active_alternative_pattern_correlation": alternative_score,
                "active_minus_alternative_pattern_correlation": active_score - alternative_score,
                "qualification_disposition": (
                    "EXPLORATORY_NOT_QUALIFIED" if exploratory
                    else "QUALIFIED_EXISTING_ENVELOPE_GATE"
                ),
                "pattern_detected": detected,
            }
        pair_results.append({"pair": index, "metric_results": metric_results})

    detection_by_metric = {}
    for name in metric_names:
        if name == "complex_iq_vector_exploratory":
            continue
        outcomes = [pair["metric_results"][name]["pattern_detected"] for pair in pair_results]
        detection_by_metric[name] = {
            "pair_pass_count": sum(outcomes),
            "pair_count": len(outcomes),
            "all_pairs_pass": bool(outcomes) and all(outcomes),
            "result": "PASS" if outcomes and all(outcomes) else "INCONCLUSIVE",
        }

    capture_list = baselines + active
    capture_integrity = all(
        item.get("capture_result") == "PASS"
        and isinstance(item.get("frame_stats"), dict)
        and item["frame_stats"].get("crc_errors") == 0
        and item["frame_stats"].get("sequence_gaps") == 0
        for item in capture_list
    )
    controls = comparison.get("source_controls", [])
    source_stops = bool(controls) and all(item.get("stop_verified") for item in controls)
    pilot_completions = bool(controls) and all(
        item.get("pilot_completion_verified") for item in controls
    )
    all_pairs_detected = any(item["all_pairs_pass"] for item in detection_by_metric.values())
    if not capture_integrity or not source_stops or not pilot_completions:
        result = "FAIL"
    elif all_pairs_detected:
        result = "PASS"
    else:
        result = "INCONCLUSIVE"
    return {
        "claim_class": "DERIVED-ANALYSIS",
        "source_comparison_receipt": _relative(path),
        "recorded_controller_result": comparison.get("result"),
        "result": result,
        "gate_change": (
            "A single qualified metric must pass every matched pair. Pairwise switching among metrics "
            "does not qualify the full comparison."
        ),
        "capture_integrity": "PASS" if capture_integrity else "FAIL",
        "pilot_completion": "PASS" if pilot_completions else "FAIL",
        "source_shutdown_checks": "PASS" if source_stops else "FAIL",
        "pattern_detection_by_metric": detection_by_metric,
        "pair_results": pair_results,
        "baseline_captures": baselines,
        "active_captures": active,
        "scope": (
            "Saved finite IQ_EST/E4 capture replay. E4 raw/metadata hashes and sample counts are checked; "
            "CF32 format, finiteness and sample count are validated. "
            "Complex-vector scores remain exploratory and do not affect the pattern gate; no RF power, "
            "spectrum, sensitivity, bandwidth or compliance measurement is made."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture_receipts", nargs="*", type=Path,
                        help="saved physical capture receipts (*.capture.json)")
    parser.add_argument("--pilot-link", type=Path,
                        help="reassess a saved *.pilot-link.json using metric-consistent pair gates")
    parser.add_argument("--output", type=Path,
                        help="write the derived JSON receipt here (refuses overwrite)")
    args = parser.parse_args()

    if args.pilot_link:
        if args.capture_receipts:
            parser.error("pass either capture receipts or --pilot-link, not both")
        comparison = reassess_pilot_link(args.pilot_link)
        captures = comparison["baseline_captures"] + comparison["active_captures"]
    else:
        if not args.capture_receipts:
            parser.error("provide capture receipts or --pilot-link")
        comparison = None
        captures = [analyze_receipt(path) for path in args.capture_receipts]
    integrity_pass = all(
        item["capture_result"] == "PASS"
        and isinstance(item.get("frame_stats"), dict)
        and item["frame_stats"].get("crc_errors") == 0
        and item["frame_stats"].get("sequence_gaps") == 0
        for item in captures
    )
    receipt = {
        "claim_class": "DERIVED-ANALYSIS",
        "result": (
            comparison["result"] if comparison is not None
            else ("PASS" if integrity_pass else "FAIL")
        ),
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "scored_pattern_bits": list(PILOT_PATTERNS),
        "capture_integrity": "PASS" if integrity_pass else "FAIL",
        "captures": captures,
        "scope": (
            "Offline correlation replay on saved finite complex I/Q, IQ_EST-magnitude and E4 captures. "
            "E4 raw/metadata hashes and sample counts are checked; CF32 format, finiteness and "
            "sample count are validated before analysis. "
            "The complex-vector fit is exploratory and does not affect qualification. "
            "Correlation is a relative envelope fit, not payload decoding or calibrated RF measurement."
        ),
    }
    if comparison is not None:
        receipt["comparison_reassessment"] = comparison
    if args.output:
        if args.output.exists():
            raise FileExistsError(f"refusing to overwrite {args.output}")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        receipt["receipt_file"] = _relative(args.output)
    encoded = json.dumps(receipt, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(encoded, encoding="utf-8")
    print(encoded, end="")
    return 0 if integrity_pass else 2


if __name__ == "__main__":
    raise SystemExit(main())
